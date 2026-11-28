"""Run every pre-declared Herd v2 variant. Writes /tmp/v2.pkl. Counts every variant tried."""
from __future__ import annotations
import itertools, math, pickle, sys, time
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "edge"))
import lab as LB
import sim as SM
import signals as SG
E = LB.E
DAY = E.DAY
TFS = ["30m", "1h", "4h"]
HOLD = 96   # 24 hours of 15m candles: the winners' middle-half hold runs from 27 minutes to about a day
MGT = {
    "narrow":   dict(n=1, gap=0.0, maker=False, stop=1.0, act=1.0, trail=1.0, hold=12 * 4, risk=0.01),
    "wide":     dict(n=1, gap=0.0, maker=False, stop=3.0, act=2.0, trail=3.0, hold=HOLD, risk=0.01),
    "wide_mk":  dict(n=1, gap=0.0, maker=True,  stop=3.0, act=2.0, trail=3.0, hold=HOLD, risk=0.01),
    "scale3":   dict(n=3, gap=0.5, maker=True,  stop=3.0, act=2.0, trail=3.0, hold=HOLD, risk=0.01),
    "scale5":   dict(n=5, gap=0.3, maker=True,  stop=3.0, act=2.0, trail=3.0, hold=HOLD, risk=0.01),
    "scale3_2": dict(n=3, gap=0.5, maker=True,  stop=3.0, act=2.0, trail=3.0, hold=HOLD, risk=0.02),
}
SIGS = ["follow:pc", "strong:pc", "aplus:pc", "follow:rc", "strong:rc", "aplus:rc", "aplus:rr", "aplus:raw",
        "fade_strong:pc", "fade_strong:rc", "follow:rl", "strong:rl", "aplus:rl",
        "fund5:", "fund5:pc", "fundH:pc", "fundH:rl", "fundH:rc", "fundH5:pc", "fundHchop:pc", "fundHtrend:pc", "sz:pc", "sz_trend:pc", "sz_fade:pc", "tshort:", "tshort_er:", "casc25:", "btclag:", "btcfade:", "sess:",
        "ema:", "ema:pc", "ema:rc", "donch:", "donch:pc", "donch:rc", "fund:", "fund:pc", "casc:", "casc:pc"]


BENCH = ["const:short", "const:long"]   # drift benchmarks: enter whenever flat, herd ignored. Not counted as candidate variants.


CAPS = (0, 1, 2, "tier")   # trades per UTC day per coin and timeframe: 0 = uncapped, else the first 1 or 2 signals taken that day


def variants():
    v = [dict(name=f"{s}|{m}", sig=s, mgt=m, bench=s in BENCH, cap=0) for s, m in itertools.product(SIGS + BENCH, MGT)]
    v += [dict(name=f"{s}|{m}|" + (f"cap{c}" if c != "tier" else "tier"), sig=s, mgt=m, bench=False, cap=c) for s, m, c in itertools.product(SIGS, MGT, CAPS[1:])]
    return v


def main():
    t0 = time.time()
    L = LB.Lab()
    d = pickle.load(open("/tmp/lab_cache.pkl", "rb"))
    herds = {"pc": (d["hc"], 3), "rc": (d["hrc"], 3), "rr": (d["hrr"], 5), "rl": (d["hl"], 3), "raw": (d["hr"], 5)}
    t_lo, t_mid, t_hi = L.t_lo, L.t_mid, L.t_hi
    q1 = t_lo + ((t_mid - t_lo) // 2 // DAY) * DAY
    q3 = t_mid + ((t_hi - t_mid) // 2 // DAY) * DAY
    segs = {"S1": (t_lo, q1), "S2": (q1, t_mid), "S3": (t_mid, q3), "S4": (q3, t_hi)}
    feats = {}
    for coin, m in L.mk.items():
        for tf in TFS:
            bars = E.tf_bars(m, tf); A = E.atr(bars)
            feats[(coin, tf)] = (bars, A, SG.Feat(L, herds, coin, tf, E.TF_MS[tf], bars, A))
    V = variants()
    print("variants", len(V), flush=True)
    res = {}
    daily = {}
    T = int(math.ceil((t_hi - t_lo) / DAY)) + 1
    for vi, v in enumerate(V):
        P = MGT[v["mgt"]]
        rec = {"var": v, "cells": {}}
        dser = np.zeros(T)
        for (coin, tf), (bars, A, F) in feats.items():
            cand = SG.candidates(SG.sig(F, v["sig"]), every=v["bench"])
            tr = SM.run_signal(L.mk[coin], bars, A, cand, P, t_lo, t_hi, E.TF_MS[tf], cap=v["cap"], conv=(lambda bi, d, F=F: SG.conviction(F, bi, d)))
            rec["cells"][f"{coin}|{tf}"] = tr
            for t in tr:
                di = int((t["t_out"] - t_lo) // DAY)
                if 0 <= di < T: dser[di] += t["ret"] / len(feats)
        res[v["name"]] = rec; daily[v["name"]] = dser
        if vi % 20 == 0: print(vi, v["name"], round(time.time() - t0), "s", flush=True)
    pickle.dump({"res": res, "daily": daily, "segs": segs, "mgt": MGT}, open("/tmp/v2.pkl", "wb"))
    print("done", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
