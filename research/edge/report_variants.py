"""Aggregate variants.pkl into edge_variants.json: OOS tables, walk-forward, reality check, deflated Sharpe."""
from __future__ import annotations
import json, math, pickle, random, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats as S
import variants as VR
import lab as LB
E = LB.E
HERE = Path(__file__).resolve().parent
TFS = VR.TFS


def clean(o):
    if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if (math.isnan(o) or math.isinf(o)) else float(o)
    if isinstance(o, np.integer): return int(o)
    return o


def cell_r(rec, key, segs, sizing):
    out = []
    for s in segs:
        out += rec["cells"][key][s][sizing]
    return np.array(out)


def pooled_lg(rec, segs, sizing="r1"):
    ks = list(rec["cells"])
    return float(np.mean([math.log(max(1e-6, VR.growth(cell_r(rec, k, segs, sizing)))) for k in ks]))


def main():
    d = pickle.load(open("/tmp/variants.pkl", "rb"))
    res, daily, segs = d["res"], d["daily"], d["segs"]
    names = list(res)
    N = len(names)
    IS, OOS = ("S1", "S2"), ("S3", "S4")
    table = []
    for nm in names:
        rec = res[nm]
        row = {"name": nm, **rec["var"], "is_lg": pooled_lg(rec, IS), "oos_lg": pooled_lg(rec, OOS),
               "oos_lg_x10": pooled_lg(rec, OOS, "x10"), "is_lg_x10": pooled_lg(rec, IS, "x10"), "cells": {}}
        n_oos = 0
        for k in rec["cells"]:
            ro, rx = cell_r(rec, k, OOS, "r1"), cell_r(rec, k, OOS, "x10")
            ri = cell_r(rec, k, IS, "r1")
            row["cells"][k] = {"n_oos": len(ro), "oos_usd": 100 * VR.growth(ro), "oos_usd_x10": 100 * VR.growth(rx),
                               "is_usd": 100 * VR.growth(ri), "n_is": len(ri),
                               "oos_win": float((ro > 0).mean()) if len(ro) else None}
            n_oos += len(ro)
        row["n_oos"] = n_oos
        table.append(row)
    best = max(table, key=lambda r: r["is_lg"])
    print("best by IS:", best["name"], round(best["is_lg"], 3), "OOS lg", round(best["oos_lg"], 3))
    # ---- walk-forward
    order = ["S1", "S2", "S3", "S4"]
    wf = []
    chained = {k: 1.0 for k in res[names[0]]["cells"]}
    for k in range(1, 4):
        tr_segs, te = tuple(order[:k]), order[k]
        pick = max(names, key=lambda nm: pooled_lg(res[nm], tr_segs))
        te_lg = pooled_lg(res[pick], (te,))
        for ck in chained:
            chained[ck] *= VR.growth(cell_r(res[pick], ck, (te,), "r1"))
        wf.append({"train": list(tr_segs), "test": te, "picked": pick, "train_lg": pooled_lg(res[pick], tr_segs), "test_lg": te_lg})
    wf_usd = {k: 100 * v for k, v in chained.items()}
    # ---- reality check and deflated Sharpe on daily pooled series
    T = len(next(iter(daily.values())))
    D = np.array([daily[nm] for nm in names]).T
    rc = S.reality_check(D)
    sh = np.array([D[:, i].mean() / D[:, i].std() if D[:, i].std() > 0 else 0.0 for i in range(N)])
    ibest = int(np.argmax(sh))
    x = D[:, ibest]
    sk = float(((x - x.mean()) ** 3).mean() / max(1e-12, x.std() ** 3)); ku = float(((x - x.mean()) ** 4).mean() / max(1e-12, x.std() ** 4))
    dsr = S.dsr(float(sh[ibest]), T, N, sk, ku, sr_var=float(sh.var(ddof=1)))
    # ---- random-direction benchmark for the IS-picked variant, out of sample
    L = LB.Lab()
    pk = pickle.load(open("/tmp/lab_cache.pkl", "rb"))
    herds = {"raw": (pk["hr"], 5), "clean": (pk["hc"], 3), "roi_raw": (pk["hrr"], 5), "roi_clean": (pk["hrc"], 3), "real": (pk["hl"], 3), None: (pk["hr"], 5)}
    var = best; herd, minv = herds[var["cohort"]]
    rng = random.Random(5)
    a, b = segs["S3"][0], segs["S4"][1]
    rand = {}
    for coin in L.mk:
        for tf in TFS:
            ex = VR.EXITS[var["exit"]]
            E.SL_ATR, E.MAX_HOLD_BARS = ex["sl_atr"], ex["hold"]
            bars, A, dec = VR.gated_decisions(L, herd, minv, coin, tf, var["gate"], a, b)
            gs = []
            for _ in range(100):
                tr = E.run_strategy(L.mk[coin], tf, bars, A, dec, ex["spec"], mode="random", rng=rng)
                gs.append(100 * VR.growth(VR.rets(tr, coin, L, "r1")))
            drift = {}
            for md in ("always_short", "always_long"):
                tr = E.run_strategy(L.mk[coin], tf, bars, A, dec, ex["spec"], mode=md)
                drift[md] = 100 * VR.growth(VR.rets(tr, coin, L, "r1"))
            E.SL_ATR, E.MAX_HOLD_BARS = VR.EXITS["full"]["sl_atr"], VR.EXITS["full"]["hold"]
            m = L.mk[coin]
            i0, i1 = int(np.searchsorted(m.t, a)), int(np.searchsorted(m.t, b))
            rand[f"{coin}|{tf}"] = {"median": float(np.median(gs)), "p05": float(np.percentile(gs, 5)), "p95": float(np.percentile(gs, 95)),
                                    "always_short": drift["always_short"], "always_long": drift["always_long"],
                                    "coin_move": float(m.c[i1 - 1] / m.o[i0] - 1)}
    # ---- bootstrap CI of the picked variant's OOS mean trade return
    rr = np.concatenate([cell_r(res[best["name"]], k, OOS, "r1") for k in res[best["name"]]["cells"]])
    ci = S.boot_ci_mean(rr)
    out = {"n_variants": N, "segments": {k: [a, b] for k, (a, b) in segs.items()}, "risk_per_trade": VR.RISK,
           "table": table, "best_by_is": best["name"], "walk_forward": wf, "walk_forward_usd": wf_usd,
           "reality_check_p": rc, "dsr": dsr, "best_daily_sharpe": float(sh[ibest]), "best_daily_name": names[ibest],
           "random_oos": rand, "picked_oos_trade_mean_ci": ci, "picked_oos_trades": int(len(rr)), "days": T}
    (HERE / "edge_variants.json").write_text(json.dumps(clean(out)))
    srt = sorted(table, key=lambda r: -r["oos_lg"])
    print("N", N, "RC p", rc, "DSR", dsr, "best daily", names[ibest], round(float(sh[ibest]), 3))
    print("top OOS:", [(r["name"], round(r["oos_lg"], 3), r["n_oos"]) for r in srt[:6]])
    print("worst OOS:", [(r["name"], round(r["oos_lg"], 3)) for r in srt[-3:]])
    print("WF", [(w["picked"], round(w["test_lg"], 3)) for w in wf], {k: round(v, 1) for k, v in wf_usd.items()})
    print("picked OOS usd", {k: (round(v["oos_usd"], 1), v["n_oos"]) for k, v in best["cells"].items()}, "ci", ci)


if __name__ == "__main__":
    main()
