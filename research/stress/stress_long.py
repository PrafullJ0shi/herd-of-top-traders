"""Batch D, part 2: the funding half of the lead on ALL the candle and funding history we can get (HYPE since Dec 2024, SOL since Aug 2024).
No herd here: wallet fills only go back about five weeks, so the herd half cannot be tested on the long history. Same costs, real funding, 2x leverage.
Every variant here is counted. Writes research/stress/stress_long.json."""
from __future__ import annotations
import json, math, sys
from bisect import bisect_right
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "long")); sys.path.insert(0, str(HERE.parents[0] / "edge"))
import long_lab as LL
import stats as S

H4 = LL.H4; DAYMS = 86_400_000
FEE0, SLIP0 = LL.FEE, dict(LL.SLIP)


def load(coin):
    d = LL.load(coin)
    f = json.load(open(LL.RAW / f"{coin}_funding.json"))
    ft = np.array([int(x["time"]) for x in f], np.int64); fr = np.array([float(x["fundingRate"]) for x in f])
    d["ft"], d["fr"] = ft, fr
    return d


def extreme(d, pct):
    """The live rule's funding test: current hourly rate against the previous 168 hourly points, at the bar close."""
    n = len(d["t"]); out = np.zeros(n, int)
    for i in range(n):
        j = bisect_right(d["ft"], int(d["t"][i]) + H4) - 1
        if j >= 168:
            h = d["fr"][j - 168:j]; lo, hi = np.percentile(h, pct), np.percentile(h, 100 - pct); r = d["fr"][j]
            out[i] = 1 if (r >= hi and r > 0) else (-1 if (r <= lo and r < 0) else 0)
    return out


def run(d, coin, pct, hold, fee=1.0, slip=1.0, ext=None, lev=None):
    LL.FEE = FEE0 * fee; LL.SLIP[coin] = SLIP0[coin] * slip
    if lev: LL.LEV = lev
    e = ext if ext is not None else extreme(d, pct)
    s = LL.hold(-e, hold)                     # fade: crowded longs pay -> short
    r = LL.returns(d, s, coin)
    LL.FEE = FEE0; LL.SLIP[coin] = SLIP0[coin]; LL.LEV = 2.0
    return s, r


def window_stats(r, a, b):
    x = r[a:b]
    return {"growth": float(100 * np.prod(1 + x)), "sharpe": LL.stats(x)["sharpe"]}


def main():
    D = {c: load(c) for c in ("HYPE", "SOL")}
    ext = {(c, p): extreme(D[c], p) for c in D for p in (5, 10, 15, 20)}
    rows, series = [], {}
    for c in D:
        for p in (5, 10, 15, 20):
            for h in (6, 12, 18):
                s, r = run(D[c], c, p, h, ext=ext[(c, p)])
                st = LL.stats(r)
                nbar = len(r); blocks = [window_stats(r, a, min(a + 360, nbar)) for a in range(0, nbar - 180, 360)]
                rows.append({"coin": c, "pct": p, "hold": h, "growth": st["growth"], "sharpe": st["sharpe"], "maxdd": st["maxdd"], "trades": LL.trades(s),
                             "blocks_pos": int(sum(b["growth"] > 100 for b in blocks)), "blocks": len(blocks), "block_growth": [b["growth"] for b in blocks],
                             "last39d": window_stats(r, nbar - 39 * 6, nbar), "before_last39d": window_stats(r, 0, nbar - 39 * 6),
                             "first_half": window_stats(r, 0, nbar // 2), "second_half": window_stats(r, nbar // 2, nbar)})
                series[(c, p, h)] = r
    # costs at the live setting (10/90, 24h)
    costs = []
    for c in D:
        for fee, slip in ((1, 1), (2, 1), (3, 1), (1, 3), (1, 5), (2, 3)):
            s, r = run(D[c], c, 10, 6, fee=fee, slip=slip, ext=ext[(c, 10)])
            costs.append({"coin": c, "fee": fee, "slip": slip, "growth": LL.stats(r)["growth"], "sharpe": LL.stats(r)["sharpe"]})
    # leverage and placebo (random entry bars, same count, same hold, same side mix) at the live setting
    rng = np.random.default_rng(11); plc = {}
    for c in D:
        d = D[c]; e = ext[(c, 10)]; s0, r0 = run(d, c, 10, 6, ext=e); sh0 = LL.stats(r0)["sharpe"]
        idx = np.where(e != 0)[0]; shs = []
        for _ in range(500):
            ee = np.zeros(len(e), int)
            pick = rng.choice(np.arange(168, len(e)), size=len(idx), replace=False)
            ee[pick] = e[rng.permutation(idx)]       # same count and side mix, random bars
            _, r = run(d, c, 10, 6, ext=ee); shs.append(LL.stats(r)["sharpe"])
        shs = np.array(shs); plc[c] = {"actual_sharpe": sh0, "random_median": float(np.median(shs)), "random_p95": float(np.percentile(shs, 95)), "p_random_ge_actual": float((shs >= sh0).mean()), "signal_bars": int(len(idx))}
    # reality check across every variant here (pooled HYPE+SOL daily-ish, 4h bars) and a studentised version
    L = min(len(series[(c, 10, 6)]) for c in D)
    cols = []
    for p in (5, 10, 15, 20):
        for h in (6, 12, 18):
            cols.append(0.5 * series[("HYPE", p, h)][-L:] + 0.5 * series[("SOL", p, h)][-L:])
    M = np.array(cols).T
    K = M.shape[1]; sd = M.std(0)
    out = {"rows": rows, "costs": costs, "placebo": plc, "n_variants": len(rows) + len(costs) + 2,
           "reality_pooled": {"n_series": K, "p": S.reality_check(M, n_boot=1000, block=18), "p_student": None},
           "window": {"bars_4h": {c: int(len(D[c]["t"])) for c in D}, "first_ms": {c: int(D[c]["t"][0]) for c in D}, "last_ms": int(D["HYPE"]["t"][-1])},
           "live_setting_pooled": {"growth": float(100 * np.prod(1 + series[("HYPE", 10, 6)][-L:] * 0.5 + series[("SOL", 10, 6)][-L:] * 0.5)), "sharpe": LL.stats(0.5 * series[("HYPE", 10, 6)][-L:] + 0.5 * series[("SOL", 10, 6)][-L:])["sharpe"]}}
    (HERE / "stress_long.json").write_text(json.dumps(out, indent=1, default=float))
    for r in rows:
        if r["pct"] == 10: print(r["coin"], r["pct"], r["hold"], round(r["growth"]), round(r["sharpe"], 2), r["trades"], f"{r['blocks_pos']}/{r['blocks']}", "1st", round(r["first_half"]["growth"]), "2nd", round(r["second_half"]["growth"]), "last39", round(r["last39d"]["growth"]), "before", round(r["before_last39d"]["growth"]))
    print(plc); print(out["reality_pooled"], out["live_setting_pooled"])
    for x in costs: print(x)


if __name__ == "__main__":
    main()
