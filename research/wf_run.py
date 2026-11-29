"""Walk-forward of the live call on a point-in-time herd (docs/fastbt-walkforward-prereg.md). Variants and rules are frozen there.

  python -m research.wf_run --funding        fetch hourly funding for HYPE and SOL (API, once)
  python -m research.wf_run                  select herds, rebuild positions, replay the 12 variants, write data/wf_results.json
"""
from __future__ import annotations
import argparse, asyncio, datetime as dt, json, sys, time
from pathlib import Path
import duckdb, numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import research.fastbt as F
from research.fastbt_ideas import accuracy, dd

W = ROOT / "data/wf"; COINS = ("HYPE", "SOL"); K0, K1 = -3, 96            # grid steps per day: T_k = day start + k x 15 min
TOP, DUST = 150, 100.0
VARIANTS = ["CL", "CS", "RA", "E2", "E3", "E2F", "E3F", "PV", "PVF", "H7", "H7X", "H7P"]
DAY0 = dt.date(2025, 12, 18); DAY1 = dt.date(2026, 11, 17)


def dn(d: dt.date) -> int:
    return (d - dt.date(1970, 1, 1)).days


async def fetch_funding() -> None:
    from app.hl_client import HyperliquidClient
    out = {}
    async with HyperliquidClient() as cl:
        for c in COINS:
            rows = {}; t = F.ts("2025-11-10"); end = F.ts("2026-11-19")
            while t < end:
                page = await cl.funding_history(c, t, end)
                if not page: break
                for x in page: rows[int(x["time"])] = float(x["fundingRate"])
                nt = max(rows) + 1
                if nt <= t or len(page) < 500: break
                t = nt
            out[c] = sorted(rows.items()); print(c, len(rows), flush=True)
    (W / "funding.json").write_text(json.dumps(out))


def build_herds(con) -> None:
    hours = ", ".join(f"sum(h{i})" for i in range(24))
    con.execute(f"create or replace table daily as select a, cast(regexp_extract(filename, '(\\d{{4}}-\\d{{2}}-\\d{{2}})', 1) as date) dday, n, net, buys, taker, {', '.join('h'+str(i) for i in range(24))} from read_parquet('{W}/daily/*.parquet', filename=true)")
    con.execute("alter table daily add column dn integer"); con.execute("update daily set dn = cast(epoch(dday) / 86400 as integer)")
    greatest = "greatest(" + ", ".join(f"sum(h{i})" for i in range(24)) + ")"
    con.execute("create or replace table stat (t integer, a ubigint, nd bigint, n bigint, net double, buys bigint, mn double, sd double, green double, topn bigint)")
    for t in range(dn(DAY0), dn(DAY1) + 1):                                   # one pass per trading day over its 30 prior days only
        con.execute(f"""insert into stat select {t}, a, count(*), sum(n), sum(net), sum(buys), avg(net), stddev_samp(net), avg((net > 0)::int), {greatest}
                        from daily where dn >= {t - 30} and dn < {t} group by a having sum(net) >= 1000 and count(*) >= 10""")
    con.execute(f"""create or replace table ranked as
      select t, a, row_number() over (partition by t order by tstat desc) r from (
        select t, a, mn / (sd / sqrt(nd)) tstat from stat
        where nd >= 10 and n / nd <= 1000 and (n / nd <= 300 or (net / n >= 1 and not (buys / n between 0.45 and 0.55)))
          and topn / n <= 0.70 and net >= 1000 and green >= 0.5 and sd > 0 and mn / (sd / sqrt(nd)) >= 2.0)""")
    con.execute("create or replace table mem (t integer, a ubigint, r integer, pers boolean)")
    for t in range(dn(DAY0), dn(DAY1) + 1):
        con.execute(f"""insert into mem select r.t, r.a, cast(r.r as integer), coalesce(p.net7, 0) > 0 from (select * from ranked where t = {t} and r <= {TOP}) r
                        left join (select a, sum(net) net7 from daily where dn >= {t - 7} and dn < {t} group by a) p on p.a = r.a""")


def positions(con) -> tuple[np.ndarray, np.ndarray]:
    con.execute(f"create or replace table posf as select * from read_parquet('{W}/pos/*.parquet') where a in (select distinct a from mem)")
    con.execute("create or replace table first_ as select a, coin, arg_min(sp_first, b) sp0, min(b) b0 from posf group by a, coin")
    con.execute(f"""create or replace table grid as select m.t, m.a, m.r, c.coin, g.k, cast(m.t as bigint) * 96 + g.k - 1 bq from mem m, (values ('HYPE'), ('SOL')) c(coin), range({K0}, {K1}) g(k)""")
    df = con.execute("""select g.t, g.coin, g.r, g.k, coalesce(p.pos_last, f.sp0, 0.0) pos from grid g asof left join posf p on g.a = p.a and g.coin = p.coin and g.bq >= p.b
                        left join first_ f on f.a = g.a and f.coin = g.coin""").fetchnumpy()
    D = dn(DAY1) - dn(DAY0) + 1; P = np.full((D, 2, TOP, K1 - K0), np.nan, np.float32)
    P[df["t"] - dn(DAY0), np.where(df["coin"] == "HYPE", 0, 1), df["r"] - 1, df["k"] - K0] = df["pos"]
    pm = con.execute("select t, r, pers from mem").fetchnumpy(); PE = np.zeros((D, TOP), bool); PE[pm["t"] - dn(DAY0), pm["r"] - 1] = pm["pers"]
    return P, PE


def market(con) -> dict:
    cs = pd.concat([pd.read_parquet(p) for p in sorted((W / "candles").glob("*.parquet"))]); fund = json.loads((W / "funding.json").read_text()); M = {}
    for c in COINS:
        x = cs[cs.coin == c].drop_duplicates("b").set_index("b").sort_index(); full = np.arange(x.index.min(), x.index.max() + 1)
        x = x.reindex(full); x["c"] = x["c"].ffill(); 
        for k in "ohl": x[k] = x[k].fillna(x["c"])
        M[c] = {"c15": [{"t": int(b) * 900000, "o": o, "h": h, "l": l, "c": cc} for b, o, h, l, cc in zip(full, x["o"], x["h"], x["l"], x["c"])], "fund": [[int(t), r] for t, r in fund[c]], "b0": int(full[0])}
    return M


def signals(P, PE, M) -> dict:
    D = P.shape[0]; out = {v: {c: [] for c in COINS} for v in VARIANTS}; stats = {"members": [], "persistent": [], "voters": []}
    for ci, c in enumerate(COINS):
        b0 = M[c]["b0"]; cl = np.array([x["c"] for x in M[c]["c15"]]); f = np.array(M[c]["fund"]); ft, fr = f[:, 0].astype(np.int64), f[:, 1]
        for di in range(D):
            day = dn(DAY0) + di; ks = np.arange(1, 96); b = day * 96 + ks - 1; idx = b - b0
            if idx.min() < 0 or idx.max() >= len(cl): continue
            px = cl[idx]; pos = P[di, ci].astype(np.float64); pe = PE[di]
            pr = cl[np.clip((day * 96 + (np.arange(K0, K1)) - 1) - b0, 0, len(cl) - 1)]
            pos = np.where(np.abs(pos) * pr[None, :] < DUST, np.where(np.isnan(pos), np.nan, 0.0), pos)
            valid = ~np.isnan(pos); hold = valid & (pos != 0)
            prev = np.concatenate([np.full((TOP, 1), np.nan), pos[:, :-1]], 1); opn = np.where((prev == 0) & (pos != 0) & valid, np.sign(pos), 0)
            def trail(x): c_ = np.cumsum(np.concatenate([np.zeros((TOP, 1)), x], 1), 1); return c_[:, 4:] - c_[:, :-4]
            ol = trail((opn > 0).astype(float)) > 0; os_ = trail((opn < 0).astype(float)) > 0               # opened in the trailing 4 steps (columns 3..98 -> decisions k = 0..95)
            sel = slice(4, None)                                                                              # decision k = 1..95 sits at column k - K0 = k + 3
            col = ks - K0
            nl = (ol[:, col - 3]).sum(0); ns = (os_[:, col - 3]).sum(0)
            nv = hold[:, col].sum(0); lg = (pos[:, col] > 0).sum(0); p = np.where(nv > 0, lg / np.maximum(nv, 1), np.nan)
            nvp = (hold[:, col] & pe[:, None]).sum(0); pp = np.where(nvp > 0, ((pos[:, col] > 0) & pe[:, None]).sum(0) / np.maximum(nvp, 1), np.nan)
            T = (b + 1) * 900000; fz = F.funding_state(ft, fr, T); hs = np.where(p > 0.5, 1, np.where(p < 0.5, -1, 0)); split = (nv >= 3) & (p > .4) & (p < .6); skip = (fz != 0) | split
            cp = lambda K: np.where((nl >= K) & (ns == 0), 1, np.where((ns >= K) & (nl == 0), -1, 0))
            d = {"CL": np.ones(95, int), "CS": -np.ones(95, int), "RA": np.where((fz != 0) & (nv >= 3) & (hs == fz), -fz, 0), "E2": cp(2), "E3": cp(3),
                 "PV": np.where((nvp >= 2) & (pp >= .6), 1, np.where((nvp >= 2) & (pp <= .4), -1, 0))}
            h7 = np.where((nv >= 5) & (p >= .7), 1, np.where((nv >= 5) & (p <= .3), -1, 0)); d["H7"], d["H7X"] = h7, -h7
            d["H7P"] = np.where((nvp >= 3) & (pp >= .7), 1, np.where((nvp >= 3) & (pp <= .3), -1, 0))
            for v in ("E2", "E3", "PV"): d[v + "F"] = np.where(skip, 0, d[v])
            if ci == 0: stats["members"].append(int((~np.isnan(pos[:, 3])).sum())); stats["persistent"].append(int(pe.sum())); stats["voters"].append(float(np.nanmean(nv)))
            for v in VARIANTS:
                nz = np.nonzero(d[v])[0]
                if len(nz):
                    j = nz[0]; out[v][c].append((int(idx[j]), int(d[v][j]), float(p[j]) if not np.isnan(p[j]) else np.nan, int(nv[j])))
    return out, stats


def run() -> dict:
    t0 = time.time(); con = duckdb.connect(str(W / "wf.duckdb")); con.execute("set memory_limit='7GB'"); con.execute("set threads=6")
    build_herds(con); P, PE = positions(con); M = market(con); S, stats = signals(P, PE, M); con.close()
    D = dn(DAY1) - dn(DAY0) + 1; days = np.arange(dn(DAY0), dn(DAY1) + 1); t1, t2 = 111, 223
    sig = {(v, c): pd.DataFrame(S[v][c], columns=["i", "d", "p", "nv"]) for v in VARIANTS for c in COINS}
    trades = {(v, c): F.simulate(c, M, sig[v, c]) for v in VARIANTS for c in COINS}
    res, cols = {}, []
    for v in VARIANTS:
        allp = pd.concat([trades[v, c] for c in COINS], ignore_index=True); ser = sum(F.daily_series(trades[v, c], days) for c in COINS); cols.append(ser)
        r = {"summary": F.summarize(allp), "by_coin": {c: F.summarize(trades[v, c]) for c in COINS}, "max_drawdown_usd": round(dd(ser), 2),
             "thirds_usd": [round(float(ser[:t1].sum()), 2), round(float(ser[t1:t2].sum()), 2), round(float(ser[t2:].sum()), 2)],
             "accuracy": accuracy({c: sig[v, c] for c in COINS}, M)}
        res[v] = r
    Sx = np.column_stack(cols); rc = F.reality_check(Sx, block=5.0); best = VARIANTS[rc["best"]] if rc.get("best") is not None else None; rc["best_variant"] = best; rc.pop("best", None)
    bv = res.get(best or "", {})
    crit = {"p_lt_0.05": rc["p"] is not None and rc["p"] < 0.05, "mean_positive_after_costs": (bv.get("summary", {}).get("mean_usd") or 0) > 0, "filled_ge_30": (bv.get("summary", {}).get("filled") or 0) >= 30,
            "latest_third_positive": (bv.get("thirds_usd", [0, 0, 0])[2] > 0) if bv else False}
    out = {"built_at_unix": time.time(), "prereg": "docs/fastbt-walkforward-prereg.md", "period": [DAY0.isoformat(), DAY1.isoformat()], "days": D,
           "herd": {"avg_members": round(float(np.mean(stats["members"])), 1), "avg_persistent": round(float(np.mean(stats["persistent"])), 1), "avg_voters_hype": round(float(np.mean(stats["voters"])), 1)},
           "variants": res, "reality_check": rc, "pass_rule": {"best_variant": best, **crit, "passed": all(crit.values())}, "seconds": round(time.time() - t0, 1)}
    out["verdict"] = (f"{best} passes the preregistered walk-forward rule; it is added as a forward paper rule (WF-{best}-v1), not as a proven edge." if out["pass_rule"]["passed"] else "No variant passes the preregistered walk-forward rule. Nothing is added; FHF, BBC and FZE stay frozen.")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--funding", action="store_true"); a = ap.parse_args()
    if a.funding: asyncio.run(fetch_funding()); return
    out = run(); print(json.dumps({k: v for k, v in out.items() if k != "variants"}, indent=1))
    print(f"{'var':5s} {'sig':>4s} {'fill':>4s} {'void%':>6s} {'win%':>5s} {'mean$':>7s} {'total$':>8s} {'maxDD':>7s} {'thirds':>26s} | hit 1h/4h/24h (n, p_perm)")
    for v, r in out["variants"].items():
        s = r["summary"]; ac = r["accuracy"]; g = lambda h: f"{ac[h].get('hit_rate')}({ac[h].get('n')},{ac[h].get('p_perm')})" if ac[h].get("n") else "-"
        print(f"{v:5s} {s['signals']:4d} {s['filled']:4d} {str(s['void_rate']):>6s} {str(s['win_rate']):>5s} {str(s['mean_usd']):>7s} {s['total_usd']:8.2f} {r['max_drawdown_usd']:7.2f} {str(r['thirds_usd']):>26s} | {g('1h')} {g('4h')} {g('24h')}")
    (ROOT / "data/wf_results.json").write_text(json.dumps(out, indent=1)); (ROOT / "site/data/wf_results.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
