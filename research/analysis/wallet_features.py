"""Per-wallet feature table for every scored wallet (stage C decided: real_human, probable, C_fail).

Sources, all public: fastscan.sqlite (official month PnL, ROI, equity, verdict), the stage-C quality cache (live 30-day
fill statistics), Hydromancer Reservoir fills on Hugging Face (30 days, 19 Oct to 17 Nov 2026: trips, hold time, maker
share, coin mix, long/short bias), the Reservoir daily PnL file (365 days to 17 Nov 2026: 30/90/365-day net PnL and
quarterly persistence) and the clearinghouse cache (current notional / equity = leverage now).
Writes data/analysis/wallet_features.parquet. Run: .venv/bin/python -m research.analysis.wallet_features
"""
from __future__ import annotations
import json, sqlite3, time
from pathlib import Path
import duckdb, pandas as pd, numpy as np

ROOT = Path(__file__).resolve().parents[2]; U = ROOT / "data/universe"; OUT = ROOT / "data/analysis"; OUT.mkdir(parents=True, exist_ok=True)


def scored() -> pd.DataFrame:
    c = sqlite3.connect(f"file:{U}/fastscan.sqlite?mode=ro", uri=True, timeout=120)
    df = pd.read_sql("select address, sources, status, equity, pnl_month, flow, roi, mean_av, pnl30d, hp, q, nreason, hreason from wallets "
                     "where status in ('real_human','probable','C_fail')", c)
    c.close(); return df


def quality(df: pd.DataFrame) -> pd.DataFrame:
    q = json.loads((U / "state/quality.json").read_text()); rows = []
    for a in df.address:
        v = q.get(a)
        if not v or not v.get("stats"): continue
        s = v["stats"]; h = v.get("human") or {}
        rows.append(dict(address=a, q_total=s.get("total"), q_fills=s.get("n_fills"), q_active_days=s.get("active_days"), q_pos_day=s.get("pos_day_share"),
                         q_sharpe=s.get("sharpe"), q_pf=s.get("pf"), q_hour_win=s.get("win_rate"), q_dd=s.get("dd"), q_top_share=s.get("top_share"),
                         q_maker=v.get("maker"), q_buy_share=h.get("buy_share"), q_src=v.get("src", "api")))
    return df.merge(pd.DataFrame(rows), on="address", how="left")


def leverage(df: pd.DataFrame) -> pd.DataFrame:
    c = sqlite3.connect(f"file:{U}/state/ch_cache.sqlite?mode=ro", uri=True); m = {}
    for a, p in c.execute("select address, payload from ch"):
        try:
            d = json.loads(p); e = float(d.get("equity") or 0); n = float(d.get("ntl_total") or 0)
            m[a] = (e, n / e if e > 0 else None)
        except Exception: pass
    df["eq_now"] = df.address.map(lambda a: (m.get(a) or (None, None))[0]); df["lev_now"] = df.address.map(lambda a: (m.get(a) or (None, None))[1]); return df


def hf(df: pd.DataFrame) -> pd.DataFrame:
    con = duckdb.connect(); con.execute("set memory_limit='4GB'; set threads=6")
    con.register("sc", df[["address"]])
    con.execute("create table addrs as select distinct lower(address) a from sc")
    # daily net (all coins, after fees), 365 days to 17 Nov 2026
    con.execute(f"""create table dd as select d.a, d.d, d.net from '{U}/hf_year_daily.parquet' d join addrs x using (a)""")
    win = con.execute("""select a,
        sum(case when d > date '2026-10-18' then net end) net30, count(case when d > date '2026-10-18' then 1 end) days30,
        sum(case when d > date '2026-08-19' then net end) net90, count(case when d > date '2026-08-19' then 1 end) days90,
        sum(net) net365, count(*) days365, min(d) first_d,
        sum(case when d <= date '2026-02-16' then net end) q1, sum(case when d > date '2026-02-16' and d <= date '2026-05-18' then net end) q2,
        sum(case when d > date '2026-05-18' and d <= date '2026-08-17' then net end) q3, sum(case when d > date '2026-08-17' then net end) q4,
        sum(case when d > date '2026-09-17' and d <= date '2026-10-18' then net end) m_prev,
        avg((net > 0)::int) green365, stddev_samp(net) sd365
        from dd group by a""").df()
    # trips from 30 days of fills: a trip starts when the position leaves zero (or flips) and ends when it returns to zero
    con.execute(f"""create table f as select lower(address) a, coin, timestamp ts, trade_id, price::double px, size::double sz, side, start_position::double sp,
        realized_pnl::double rp, fee::double fee, crossed, direction from read_parquet('{ROOT}/data/hf/fills_*.parquet') where lower(address) in (select a from addrs)""")
    nf = con.execute("select count(*) from f").fetchone()[0]; print("fills", nf, flush=True)
    con.execute("""create table f2 as select *, sp + case when side='buy' then sz else -sz end ep,
        (abs(sp) < 1e-9 or sign(sp) * sign(sp + case when side='buy' then sz else -sz end) < 0)::int newtrip from f""")
    con.execute("create table f3 as select *, sum(newtrip) over (partition by a, coin order by ts, trade_id rows unbounded preceding) tid from f2")
    trips = con.execute("""create table trips as select a, coin, tid, min(ts) t0, max(ts) t1, sum(rp - fee) pnl, max(abs(ep) * px) max_ntl,
        arg_max(ep, ts) last_ep, arg_min(sign(ep), ts) dir, sum(case when not crossed and abs(ep) > abs(sp) then 1 else 0 end) maker_add,
        sum(case when abs(ep) > abs(sp) then 1 else 0 end) adds from f3 where tid > 0 group by a, coin, tid""")
    con.execute("""create or replace table trips as select *, (abs(last_ep) < 1e-9 or tid < max(tid) over (partition by a, coin))::int is_closed from trips""")
    fz = con.execute("""select a, count(*) n_fills30, avg((not crossed)::int) maker_share, sum(px * sz) vol30,
        sum(case when coin in ('HYPE','SOL') then px*sz else 0 end) / nullif(sum(px*sz),0) hypesol_share,
        sum(case when coin in ('BTC','ETH') then px*sz else 0 end) / nullif(sum(px*sz),0) btceth_share,
        sum(case when direction='Open Long' then px*sz else 0 end) / nullif(sum(case when direction in ('Open Long','Open Short') then px*sz else 0 end),0) long_open_share,
        count(distinct coin) n_coins, count(distinct date_trunc('day', ts)) fill_days from f group by a""").df()
    top = con.execute("""select a, arg_max(coin, v) top_coin, max(v) / sum(v) top_coin_share from (select a, coin, sum(px*sz) v from f group by a, coin) group by a""").df()
    tz = con.execute("""select a, count(*) trips, count(case when is_closed = 1 then 1 end) closed,
        median(case when is_closed = 1 then epoch(t1 - t0) / 3600.0 end) hold_med_h,
        avg(case when is_closed = 1 then (pnl > 0)::int end) trip_win, median(max_ntl) trip_ntl_med, max(max_ntl) trip_ntl_max,
        avg(case when dir > 0 then 1.0 else 0.0 end) long_trip_share, sum(case when is_closed = 1 then pnl end) closed_pnl,
        avg(case when is_closed = 1 and pnl > 0 then pnl end) avg_win, avg(case when is_closed = 1 and pnl < 0 then pnl end) avg_loss
        from trips group by a""").df()
    liq = con.execute("select a, count(*) liq_fills from f where direction like 'Liquidated%' group by a").df()
    out = df.merge(win, left_on="address", right_on="a", how="left").drop(columns="a")
    for t in (fz, top, tz, liq): out = out.merge(t, left_on="address", right_on="a", how="left").drop(columns="a")
    con.close(); return out


def main():
    t = time.time(); df = scored(); print("scored", len(df), df.status.value_counts().to_dict(), flush=True)
    df = leverage(quality(df)); df = hf(df)
    df["lev_hist"] = df.trip_ntl_max / df.eq_now.where(df.eq_now > 0)
    df.to_parquet(OUT / "wallet_features.parquet", index=False); print("done", len(df), f"{time.time()-t:.0f}s")


if __name__ == "__main__":
    main()
