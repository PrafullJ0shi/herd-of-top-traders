"""Test 2 of docs/backtest-candidates-prereg.md: forward ledger of the live herd's P(long) and voters, and the single replay on 28 Feb 2027.

  python -m research.cand_forward --log        append the latest herd reading (called by scripts/signals_loop.sh)
  python -m research.cand_forward --evaluate   single replay of HYPE 1h and SOL 1d with the Backtest engine on live candles; refuses before 28 Feb 2027 00:00 UTC
"""
from __future__ import annotations
import argparse, asyncio, datetime as dt, json, random, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
OUT = ROOT / "data/cand_forward"; LEDGER = OUT / "herd_series.jsonl"; EVAL_AT = int(dt.datetime(2027, 2, 28, tzinfo=dt.timezone.utc).timestamp() * 1000)


def log() -> None:
    OUT.mkdir(parents=True, exist_ok=True); h = json.loads((ROOT / "data/herd.json").read_text()); t = int(h["built_at_unix"] * 1000)
    have = {json.loads(x)["t"] for x in LEDGER.read_text().splitlines() if x.strip()} if LEDGER.exists() else set()
    if t in have: return
    rows = []
    for c in ("HYPE", "SOL"):
        w = ((h.get("assets") or {}).get(c, {}).get("windows_real") or {}).get("now") or {}
        rows.append({"coin": c, "p_long": w.get("p_long"), "voters": w.get("n_voters")})
    with LEDGER.open("a") as f: f.write(json.dumps({"t": t, "herd_version": h.get("herd_version", 1), "rows": rows}) + "\n")


def evaluate() -> None:
    f = OUT / "result.json"
    if f.exists(): sys.exit("Already evaluated once; not rerunning.")
    if time.time() * 1000 < EVAL_AT: sys.exit("Not before 28 Feb 2027 00:00 UTC (preregistered single replay).")
    import research.backtest.engine as E
    from research.ofx_forward import api
    from research.cand_wf import market
    led = [json.loads(x) for x in LEDGER.read_text().splitlines() if x.strip()]; t_lo = ((led[0]["t"] // E.DAY) + 1) * E.DAY; t_hi = (EVAL_AT // E.H1) * E.H1
    M = asyncio.run(api(t_lo - 10 * E.DAY, EVAL_AT)); mk = market({c: {"c15": M[c]["c15"], "fund": M[c]["fund"], "b0": M[c]["b0"]} for c in M}); grid = np.arange(t_lo, t_hi + 1, E.M15, dtype=np.int64); res = {}
    for coin, tf in (("HYPE", "1h"), ("SOL", "1d")):
        p = np.full(len(grid), np.nan); nv = np.zeros(len(grid), int); j = 0; last = None
        for i, t in enumerate(grid):                                              # last reading at or before each grid time, no older than 1 hour
            while j < len(led) and led[j]["t"] <= t: last = led[j]; j += 1
            if last and t - last["t"] <= E.H1:
                r = next(x for x in last["rows"] if x["coin"] == coin)
                if r["p_long"] is not None: p[i] = r["p_long"]; nv[i] = r["voters"] or 0
        bars, A, d = E.decision_list(mk[coin], tf, p, nv, grid, t_lo, t_hi, E.CAP_P_LONG, E.CAP_P_SHORT); span = (t_hi - t_lo) / E.DAY
        tr = E.run_strategy(mk[coin], tf, bars, A, d, "single", daily_cap=E.DAILY_CAP); st = E.stats_from_trades(tr, span); rng = random.Random(1234)
        rr = np.array([E.stats_from_trades(E.run_strategy(mk[coin], tf, bars, A, d, "single", mode="random", rng=rng, daily_cap=E.DAILY_CAP), span)["total_return"] for _ in range(2000)])
        pv = float(((rr >= st["total_return"]).sum() + 1) / 2001)
        crit = {"trades_ge_30": st["n"] >= 30, "return_positive": st["total_return"] > 0, "random_direction_p_lt_0.00625": pv < 0.05 / 8}
        res[f"{coin} {tf}"] = {"trades": st["n"], "total_return": st["total_return"], "random_direction_p": pv, "criteria": crit, "passed": all(crit.values()), "not_enough_trades": st["n"] < 30}
    out = {"prereg": "docs/backtest-candidates-prereg.md", "evaluated_at_unix": time.time(), "candidates": res}; f.write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--log", action="store_true"); ap.add_argument("--evaluate", action="store_true"); a = ap.parse_args()
    log() if a.log else evaluate() if a.evaluate else None


if __name__ == "__main__":
    main()
