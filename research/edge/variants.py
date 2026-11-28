"""Strategy variants through the full trade simulator (stops, targets, fees, funding, liquidation).

N variants are pre-declared below. Everything is judged out of sample; the winner is picked on the first
half only. A walk-forward (3 expanding folds), White's reality check and a deflated Sharpe ratio are reported
because trying N variants and keeping the best one inflates the result.
"""
from __future__ import annotations
import itertools, json, math, pickle, random, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab as LB
import panel as PN
import stats as S
E = LB.E
DAY = E.DAY
TFS = ["30m", "1h", "4h"]
RISK = 0.01   # 1% of equity risked per trade when sizing by risk
E.VARIANT_SPECS["hold"] = {"label": "Long hold", "tps": [], "be": False, "trail": True}
EXITS = {"full": dict(spec="full", sl_atr=E.SL_ATR, hold=E.MAX_HOLD_BARS),
         "hold": dict(spec="hold", sl_atr=2.0, hold=30)}
GATES = ("none", "strong", "flip", "trend")
COHORTS = ("raw", "clean", "roi_raw", "roi_clean", "real")
DIRS = ("follow", "fade")


def variants():
    v = [dict(name=f"{c}/{d}/{g}/{x}", cohort=c, dir=d, gate=g, exit=x) for c, d, g, x in
         itertools.product(COHORTS, DIRS, GATES, EXITS)]
    v += [dict(name=f"trend_only/{x}", cohort=None, dir="follow", gate="trend_only", exit=x) for x in EXITS]
    return v


def gated_decisions(L, herd, minv, coin, tf, gate, lo, hi):
    m = L.mk[coin]
    E.MIN_VOTERS = minv
    bars, A, dec = E.decision_list(m, tf, herd[coin]["p"], herd[coin]["nv"], L.grid, lo, hi)
    c = bars["c"]; e10, e30 = PN.ema(c, 10), PN.ema(c, 30)
    tfms = E.TF_MS[tf]
    gidx = {int(t): i for i, t in enumerate(L.grid)}
    out, prev = [], 0
    for bi, ie, s in dec:
        p = herd[coin]["p"][gidx[int(bars["t"][bi] + tfms)]]
        trend = 1 if e10[bi] > e30[bi] else -1
        raw = s
        if gate == "trend_only":
            s = trend
        elif s != 0:
            if gate == "strong" and not (p >= 0.75 or p <= 0.25): s = 0
            elif gate == "flip" and raw == prev: s = 0
            elif gate == "trend" and s != trend: s = 0
        prev = raw
        out.append((bi, ie, s))
    return bars, A, out


def run_cell(L, herd, minv, coin, tf, var, lo, hi):
    ex = EXITS[var["exit"]]
    E.SL_ATR, E.MAX_HOLD_BARS = ex["sl_atr"], ex["hold"]
    bars, A, dec = gated_decisions(L, herd, minv, coin, tf, var["gate"], lo, hi)
    mode = "fade" if var["dir"] == "fade" else "follow"
    tr = E.run_strategy(L.mk[coin], tf, bars, A, dec, ex["spec"], mode=mode)
    E.SL_ATR, E.MAX_HOLD_BARS = EXITS["full"]["sl_atr"], EXITS["full"]["hold"]
    return tr


def rets(tr, coin, L, sizing):
    out = []
    liq = L.mk[coin].liq_dist
    for t in tr:
        if sizing == "x10":
            out.append(t.ret); continue
        lev = min(E.LEVERAGE, RISK / max(t.R, 1e-6))
        pn = (-liq - t.fee_frac) if t.liquidated else t.ret / E.LEVERAGE
        out.append(max(-1.0, pn * lev))
    return np.array(out)


def growth(r):
    return float(np.prod(1 + r)) if len(r) else 1.0


def main():
    t0 = time.time()
    L = LB.Lab()
    d = pickle.load(open("/tmp/lab_cache.pkl", "rb"))
    herds = {"raw": (d["hr"], 5), "clean": (d["hc"], 3), "roi_raw": (d["hrr"], 5), "roi_clean": (d["hrc"], 3), "real": (d["hl"], 3)}
    herds[None] = (d["hr"], 5)
    V = variants()
    t_lo, t_mid, t_hi = L.t_lo, L.t_mid, L.t_hi
    q1 = t_lo + ((t_mid - t_lo) // 2 // DAY) * DAY
    q3 = t_mid + ((t_hi - t_mid) // 2 // DAY) * DAY
    segs = {"S1": (t_lo, q1), "S2": (q1, t_mid), "S3": (t_mid, q3), "S4": (q3, t_hi)}
    print("variants", len(V), "segments", {k: round((b - a) / DAY, 1) for k, (a, b) in segs.items()}, flush=True)
    cells = [(c, tf) for tf in TFS for c in L.mk]
    res = {}
    daily = {}
    for vi, var in enumerate(V):
        herd, minv = herds[var["cohort"]]
        rec = {"var": var, "cells": {}}
        dser = np.zeros(int(math.ceil((t_hi - t_lo) / DAY)) + 1)
        for coin, tf in cells:
            key = f"{coin}|{tf}"
            segdat = {}
            for sname, (a, b) in segs.items():
                tr = run_cell(L, herd, minv, coin, tf, var, a, b)
                r1, rx = rets(tr, coin, L, "r1"), rets(tr, coin, L, "x10")
                segdat[sname] = {"n": len(tr), "r1": r1.tolist(), "x10": rx.tolist(), "t_out": [t.t_out for t in tr]}
                for t, rr in zip(tr, r1):
                    di = int((t.t_out - t_lo) // DAY)
                    if 0 <= di < len(dser): dser[di] += rr / len(cells)
            rec["cells"][key] = segdat
        daily[var["name"]] = dser
        res[var["name"]] = rec
        if vi % 6 == 0:
            print(vi, var["name"], round(time.time() - t0), "s", flush=True)
    pickle.dump({"res": res, "daily": daily, "segs": segs}, open("/tmp/variants.pkl", "wb"))
    print("sim done", round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    main()
