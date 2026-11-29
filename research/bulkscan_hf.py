"""Bulk scan of EVERY Hyperliquid perp wallet from public daily fill files (Hydromancer 'Reservoir', CC BY 4.0, on Hugging Face, no AWS account).

  python -m research.bulkscan_hf --days 30        download the last N days (resumable, parallel) and aggregate with DuckDB, vectorised

Per wallet over the window: fills, active days, notional, taker share, realised PnL after fees, share of green days, a t-statistic of daily PnL,
hour-of-day entropy, buy share. Hard rejects mirror the scored model and only target clear bot or market-maker signatures:
fills/day over 1,000, fills/day over 300 with under $1 edge per fill, fills/day over 300 with a 45-55% buy share, and a scheduled bot
(5+ active days with entropy <= 0.15 or one hour over 70% of fills). Limit-order (maker) use is NEVER a reject and never a penalty.
Outputs: data/universe/hf_scan.json (summary and top candidates), data/universe/hf_addrs.txt (every wallet seen, for the fastscan universe),
data/universe/hf_candidates.csv (the ranked candidate list, which fastscan reads as stage C priority)."""
from __future__ import annotations
import argparse, datetime as dt, json, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
HF = ROOT / "data/hf"
OUT = ROOT / "data/universe"
URL = "https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir/resolve/main/fills_perp/hyperliquid/fills_perp_hyperliquid_{d}.parquet"


def fetch(day: str) -> str:
    p = HF / f"fills_{day}.parquet"
    if p.exists() and p.stat().st_size > 1_000_000:
        return "have"
    r = subprocess.run(["curl", "-sfL", "-o", str(p) + ".part", URL.format(d=day)])
    if r.returncode == 0:
        Path(str(p) + ".part").rename(p); return "got"
    Path(str(p) + ".part").unlink(missing_ok=True); return "missing"


SQL = """
with f as (
  select address, cast(timestamp as date) d, hour(timestamp) h, cast(price*size as double) ntl, cast(realized_pnl as double) pnl, cast(fee as double) fee,
         crossed, side = 'buy' as buy
  from read_parquet([{glob}])
),
day as (select address, d, count(*) n, sum(pnl - fee) net from f group by 1, 2),
dstat as (select address, count(*) ndays, sum(n) fills, sum(net) net, avg(net) mn, stddev_samp(net) sd, avg((net > 0)::int) green from day group by 1),
hr as (select address, h, count(*) c from f group by 1, 2),
hent as (select address, -sum((c / t) * ln(c / t)) / ln(24) ent, max(c / t) top from (select *, sum(c) over (partition by address) t from hr) group by 1),
agg as (select address, sum(ntl) vol, avg(crossed::int) taker, avg(buy::int) buy, avg(pnl - fee) edge from f group by 1)
select a.address, d.ndays, d.fills, d.fills / d.ndays fpd, a.vol, a.taker, a.buy, a.edge, d.net, d.green,
       case when d.sd > 0 then d.mn / (d.sd / sqrt(d.ndays)) else null end tstat, h.ent, h.top
from agg a join dstat d using (address) join hent h using (address)
"""


def latest() -> str:
    """Newest day published in the Hugging Face repo (the listing is public)."""
    import httpx
    try:
        r = httpx.get("https://huggingface.co/api/datasets/Hydromancer/hyperliquid-reservoir/tree/main/fills_perp/hyperliquid", timeout=60).json()
        return max(x["path"].rsplit("_", 1)[1][:10] for x in r if x["path"].endswith(".parquet"))
    except Exception:  # noqa: BLE001
        return "2026-11-17"


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--days", type=int, default=30); ap.add_argument("--end", default="auto"); a = ap.parse_args()
    HF.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    end = dt.date.fromisoformat(latest() if a.end == "auto" else a.end); days = [(end - dt.timedelta(days=i)).isoformat() for i in range(a.days)]
    t0 = time.time()
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(fetch, days))
    t1 = time.time()
    have = [d for d, r in zip(days, res) if r != "missing"]
    glob = [str(HF / f"fills_{d}.parquet") for d in have]
    con = duckdb.connect(); con.execute("set threads to 8")
    rows = con.execute(SQL.format(glob=", ".join("'" + g + "'" for g in glob))).fetchall()
    t2 = time.time()
    cols = ["address", "days", "fills", "fpd", "vol", "taker", "buy", "edge", "net", "green", "tstat", "ent", "top"]
    W = [dict(zip(cols, r)) for r in rows]
    (OUT / "hf_addrs.txt").write_text("\n".join(w["address"] for w in W))
    def reject(w):
        if w["fpd"] > 1000: return "mm_fill_rate"
        if w["fpd"] > 300 and abs(w["edge"] or 0) < 1: return "mm_tiny_edge"
        if w["fpd"] > 300 and 0.45 <= w["buy"] <= 0.55: return "mm_two_sided"
        if w["days"] >= 5 and ((w["ent"] or 1) <= 0.15 or (w["top"] or 0) > 0.7): return "scheduled_bot"
        return None
    rej, cand = {}, []
    for w in W:
        r = reject(w)
        if r: rej[r] = rej.get(r, 0) + 1; continue
        if w["days"] >= 5 and w["net"] > 0 and (w["green"] or 0) >= 0.55 and w["vol"] >= 50_000 and (w["tstat"] or 0) > 1.0:
            cand.append(w)
    cand.sort(key=lambda w: -(w["tstat"] or 0))
    with open(OUT / "hf_candidates.csv", "w") as fh:
        fh.write("address,days,fills,vol,net,green,tstat\n")
        for w in cand[:20000]:
            fh.write(f"{w['address']},{w['days']},{w['fills']},{w['vol']:.0f},{w['net']:.0f},{w['green']:.3f},{w['tstat']:.2f}\n")
    summ = {"source": "Hydromancer/hyperliquid-reservoir (Hugging Face, CC BY 4.0)", "days": len(have), "from": have[-1], "to": have[0], "wallets": len(W),
            "fills": int(sum(w["fills"] for w in W)), "seconds_download": round(t1 - t0, 1), "seconds_aggregate": round(t2 - t1, 1), "rejected": rej,
            "candidates": len(cand), "net_positive": sum(1 for w in W if w["net"] > 0),
            "top": [{"a": f"{w['address'][:6]}…{w['address'][-4:]}", "days": w["days"], "vol": round(w["vol"]), "net": round(w["net"]), "green": round(w["green"], 2), "t": round(w["tstat"], 2)} for w in cand[:20]],
            "updated_unix": time.time()}
    (OUT / "hf_scan.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({k: v for k, v in summ.items() if k != "top"}, indent=1))


if __name__ == "__main__":
    main()
