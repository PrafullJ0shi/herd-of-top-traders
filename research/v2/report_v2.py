"""Summarise /tmp/v2.pkl into research/v2/v2.json: IS-picked variant, OOS per cell, walk-forward, reality check, DSR, baselines."""
from __future__ import annotations
import json, math, pickle, random, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "edge"))
import stats as S
import lab as LB
import sim as SM
import signals as SG
import run_v2 as RV
E = LB.E
DAY = E.DAY


def clean(o):
    if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if (math.isnan(o) or math.isinf(o)) else float(o)
    if isinstance(o, np.integer): return int(o)
    if isinstance(o, np.bool_): return bool(o)
    return o


def seg_of(t, segs):
    for k, (a, b) in segs.items():
        if a <= t < b: return k
    return None


def growth(rs):
    g = 1.0
    for r in rs: g *= max(1e-6, 1 + r)
    return g


def cell_rets(rec, key, segs, want):
    return [t["ret"] for t in rec["cells"][key] if seg_of(t["t_in"], segs) in want]


def pooled_lg(rec, segs, want):
    return float(np.mean([math.log(growth(cell_rets(rec, k, segs, want))) for k in rec["cells"]]))


def n_trades(rec, segs, want):
    return sum(len(cell_rets(rec, k, segs, want)) for k in rec["cells"])


def trade_stats(rs):
    rs = np.array(rs)
    if not len(rs): return {"n": 0}
    w, l = rs[rs > 0], rs[rs <= 0]
    return {"n": int(len(rs)), "win": float((rs > 0).mean()), "mean": float(rs.mean()),
            "avg_win": float(w.mean()) if len(w) else None, "avg_loss": float(l.mean()) if len(l) else None,
            "payoff": float(w.mean() / -l.mean()) if len(w) and len(l) and l.mean() < 0 else None}


def main():
    d = pickle.load(open("/tmp/v2.pkl", "rb"))
    res, daily, segs, MG = d["res"], d["daily"], d["segs"], d["mgt"]
    old = pickle.load(open("/tmp/variants.pkl", "rb"))
    IS, OOS = ("S1", "S2"), ("S3", "S4")
    cands = [n for n, r in res.items() if not r["var"]["bench"]]
    bench = [n for n, r in res.items() if r["var"]["bench"]]
    n_old = len(old["res"])
    N_all = len(cands) + n_old
    table = []
    for nm, r in res.items():
        row = {"name": nm, **r["var"], "is_lg": pooled_lg(r, segs, IS), "oos_lg": pooled_lg(r, segs, OOS),
               "n_is": n_trades(r, segs, IS), "n_oos": n_trades(r, segs, OOS)}
        oo = [x for k in r["cells"] for x in cell_rets(r, k, segs, OOS)]
        row["oos_mean"] = float(np.mean(oo)) if oo else None
        row["oos_win"] = float((np.array(oo) > 0).mean()) if oo else None
        table.append(row)
    T = {r["name"]: r for r in table}
    elig = [n for n in cands if T[n]["n_is"] >= 30 and T[n]["n_oos"] >= 15]
    pick = max(elig, key=lambda n: T[n]["is_lg"])
    # persistence: does a good first half predict a good second half?
    xs = np.array([T[n]["is_lg"] for n in elig]); ys = np.array([T[n]["oos_lg"] for n in elig])
    persist = {"n": len(elig), "spearman_is_oos": S.spearman(xs, ys),
               "n_is_pos": int((xs > 0).sum()), "n_is_pos_oos_pos": int(((xs > 0) & (ys > 0)).sum()),
               "n_oos_pos": int((ys > 0).sum())}
    # ---- walk forward, 3 expanding folds
    order = ["S1", "S2", "S3", "S4"]
    wf, chained = [], {k: 1.0 for k in res[pick]["cells"]}
    for k in range(1, 4):
        tr_s, te = tuple(order[:k]), (order[k],)
        el = [n for n in cands if n_trades(res[n], segs, tr_s) >= 15]
        pk = max(el, key=lambda n: pooled_lg(res[n], segs, tr_s))
        for ck in chained: chained[ck] *= growth(cell_rets(res[pk], ck, segs, te))
        wf.append({"train": list(tr_s), "test": te[0], "picked": pk, "train_lg": pooled_lg(res[pk], segs, tr_s),
                   "test_lg": pooled_lg(res[pk], segs, te), "n_test": n_trades(res[pk], segs, te)})
    # ---- reality check / DSR across everything tried (new + earlier 34), daily pooled series
    D = np.array([daily[n] for n in cands] + [old["daily"][n] for n in old["daily"]]).T
    rc = S.reality_check(D)
    sh = np.array([D[:, i].mean() / D[:, i].std() if D[:, i].std() > 0 else 0.0 for i in range(D.shape[1])])
    ib = int(np.argmax(sh)); x = D[:, ib]
    sk = float(((x - x.mean()) ** 3).mean() / max(1e-12, x.std() ** 3)); ku = float(((x - x.mean()) ** 4).mean() / max(1e-12, x.std() ** 4))
    dsr_best = S.dsr(float(sh[ib]), D.shape[0], D.shape[1], sk, ku, sr_var=float(sh.var(ddof=1)))
    names_all = cands + list(old["daily"])
    # DSR of the IS-picked variant itself
    ip = cands.index(pick); xp = D[:, ip]
    skp = float(((xp - xp.mean()) ** 3).mean() / max(1e-12, xp.std() ** 3)); kup = float(((xp - xp.mean()) ** 4).mean() / max(1e-12, xp.std() ** 4))
    dsr_pick = S.dsr(float(sh[ip]), D.shape[0], D.shape[1], skp, kup, sr_var=float(sh.var(ddof=1)))
    closest = max(elig, key=lambda n: T[n]["oos_lg"])
    ic = cands.index(closest); xc = D[:, ic]
    skc = float(((xc - xc.mean()) ** 3).mean() / max(1e-12, xc.std() ** 3)); kuc = float(((xc - xc.mean()) ** 4).mean() / max(1e-12, xc.std() ** 4))
    dsr_closest = S.dsr(float(sh[ic]), D.shape[0], D.shape[1], skc, kuc, sr_var=float(sh.var(ddof=1)))
    # ---- per cell OOS for chosen variants; random-direction and drift baselines
    L = LB.Lab(); pk = pickle.load(open("/tmp/lab_cache.pkl", "rb"))
    herds = {"pc": (pk["hc"], 3), "rc": (pk["hrc"], 3), "rr": (pk["hrr"], 5), "rl": (pk["hl"], 3), "raw": (pk["hr"], 5)}
    t_lo, t_hi = L.t_lo, L.t_hi
    feats = {}
    for coin, m in L.mk.items():
        for tf in RV.TFS:
            bars = E.tf_bars(m, tf); A = E.atr(bars)
            feats[(coin, tf)] = (bars, A, SG.Feat(L, herds, coin, tf, E.TF_MS[tf], bars, A))
    a_oos, b_oos = segs["S3"][0], segs["S4"][1]

    def detail(nm):
        r = res[nm]; v = r["var"]; out = {"name": nm, "sig": v["sig"], "mgt": v["mgt"], "params": MG[v["mgt"]], "cells": {}}
        rng = random.Random(7)
        for (coin, tf), (bars, A, F) in feats.items():
            key = f"{coin}|{tf}"
            trs = [t for t in r["cells"][key] if seg_of(t["t_in"], segs) in OOS]
            cell = {"oos_usd": 100 * growth([t["ret"] for t in trs]), "is_usd": 100 * growth(cell_rets(r, key, segs, IS)),
                    "stats": trade_stats([t["ret"] for t in trs]), "max_dd": None}
            # equity path and drawdown for the OOS trades
            eq, peak, dd = 1.0, 1.0, 0.0
            for t in sorted(trs, key=lambda t: t["t_out"]):
                eq *= 1 + t["ret"]; peak = max(peak, eq); dd = max(dd, 1 - eq / peak)
            cell["max_dd"] = dd
            cell["fees_usd"] = float(sum(t["fees"] for t in trs))
            cell["trades_per_day"] = len(trs) / max(1e-9, (b_oos - a_oos) / 86_400_000)
            cell["reasons"] = {}
            for t in trs: cell["reasons"][t["reason"]] = cell["reasons"].get(t["reason"], 0) + 1
            cell["median_fills"] = float(np.median([t["fills"] for t in trs])) if trs else None
            cell["median_hold_min"] = float(np.median([t["hold_min"] for t in trs])) if trs else None
            # baselines at the same entry bars: random direction x100, always short, always long
            cand = [(bi, dd_) for bi, dd_ in SG.candidates(SG.sig(F, v["sig"]))]
            P = MG[v["mgt"]]; m = L.mk[coin]
            gs = []
            for _ in range(100):
                cr = [(bi, rng.choice((-1, 1))) for bi, _d in cand]
                tr2 = [t for t in SM.run_signal(m, bars, A, cr, P, t_lo, t_hi, E.TF_MS[tf], cap=v.get("cap", 0), conv=(lambda bi, d, F=F: SG.conviction(F, bi, d))) if a_oos <= t["t_in"] < b_oos]
                gs.append(100 * growth([t["ret"] for t in tr2]))
            cell["random"] = {"median": float(np.median(gs)), "p05": float(np.percentile(gs, 5)), "p95": float(np.percentile(gs, 95))}
            for tag, dr in (("always_short", -1), ("always_long", 1)):
                cr = [(bi, dr) for bi, _d in cand]
                tr2 = [t for t in SM.run_signal(m, bars, A, cr, P, t_lo, t_hi, E.TF_MS[tf], cap=v.get("cap", 0), conv=(lambda bi, d, F=F: SG.conviction(F, bi, d))) if a_oos <= t["t_in"] < b_oos]
                cell[tag] = 100 * growth([t["ret"] for t in tr2])
            i0, i1 = int(np.searchsorted(m.t, a_oos)), int(np.searchsorted(m.t, b_oos))
            cell["coin_move"] = float(m.c[i1 - 1] / m.o[i0] - 1)
            out["cells"][key] = cell
        allr = [t["ret"] for k in r["cells"] for t in r["cells"][k] if seg_of(t["t_in"], segs) in OOS]
        out["pooled"] = trade_stats(allr)
        dirs = [t["d"] for k in r["cells"] for t in r["cells"][k] if seg_of(t["t_in"], segs) in OOS]
        out["short_share"] = float(np.mean([x < 0 for x in dirs])) if dirs else None
        out["pooled_ci"] = S.boot_ci_mean(np.array(allr)) if len(allr) > 5 else None
        out["pooled_p"] = S.boot_p_mean_gt0(np.array(allr)) if len(allr) > 5 else None
        out["oos_lg"] = T[nm]["oos_lg"]; out["is_lg"] = T[nm]["is_lg"]
        # best and worst OOS trade for the worked example
        flat = [(k, t) for k in r["cells"] for t in r["cells"][k] if seg_of(t["t_in"], segs) in OOS]
        if flat:
            kb, tb = max(flat, key=lambda x: x[1]["ret"]); kw, tw = min(flat, key=lambda x: x[1]["ret"])
            out["example_best"] = {"cell": kb, **tb}; out["example_worst"] = {"cell": kw, **tw}
        return out

    # the winner-profile template, fixed in advance: 5-tranche maker scale-in, wide stop, trail, 24h hold, 1% risk
    template = {"aplus_pnl_clean": "aplus:pc|scale5", "aplus_roi_clean": "aplus:rc|scale5", "strong_pnl_clean": "strong:pc|scale5",
                "follow_pnl_clean": "follow:pc|scale5",
                "aplus_real": "aplus:rl|scale5", "strong_real": "strong:rl|scale5", "follow_real": "follow:rl|scale5"}
    # trade-frequency caps: for each cap class, the variant with the best FIRST-HALF growth (same rule as the main pick), judged on the second half
    cap_pick = {}
    for ck in (0, 1, 2, "tier"):
        els = [n for n in elig if res[n]["var"].get("cap", 0) == ck]
        if els: cap_pick[f"cap{ck}"] = max(els, key=lambda n: T[n]["is_lg"])
    cap_close = {f"cap{ck}": max([n for n in elig if res[n]["var"].get("cap", 0) == ck], key=lambda n: T[n]["oos_lg"]) for ck in (0, 1, 2, "tier")}
    template.update({f"pickcap_{k}": v for k, v in cap_pick.items()}); template.update({f"closecap_{k}": v for k, v in cap_close.items()})
    chosen = {"picked": pick, "closest_oos": closest, **template}
    det = {}
    for nm in dict.fromkeys(chosen.values()):
        det[nm] = detail(nm)
    # benchmarks (drift) with the picked variant's management, whole OOS
    bm = {}
    for b in bench:
        r = res[b]
        if r["var"]["mgt"] == res[pick]["var"]["mgt"]:
            bm[b] = {"oos_usd": {k: 100 * growth(cell_rets(r, k, segs, OOS)) for k in r["cells"]}, "n_oos": n_trades(r, segs, OOS)}
    # signal x management OOS grid (mean trade % of equity) for the site
    grid = {s: {m: {"n": T[f"{s}|{m}"]["n_oos"], "mean": T[f"{s}|{m}"]["oos_mean"], "oos_lg": T[f"{s}|{m}"]["oos_lg"], "is_lg": T[f"{s}|{m}"]["is_lg"]} for m in MG}
            for s in RV.SIGS + RV.BENCH}
    p_pick = det[pick]["pooled_p"]
    beats_rand = sum(1 for c in det[pick]["cells"].values() if c["oos_usd"] > c["random"]["p95"])
    beats_drift = sum(1 for c in det[pick]["cells"].values() if c["oos_usd"] > max(c["always_short"], c["always_long"]))
    verdict = {"oos_positive": det[pick]["oos_lg"] > 0, "boot_p": p_pick, "reality_check_p": rc, "dsr_picked": dsr_pick, "dsr_closest": dsr_closest, "closest_boot_p": det[closest]["pooled_p"], "closest_is_lg": T[closest]["is_lg"], "closest_oos_lg": T[closest]["oos_lg"],
               "cells_beating_random_p95": beats_rand, "cells_beating_drift": beats_drift,
               "passes": bool(det[pick]["oos_lg"] > 0 and p_pick is not None and p_pick < 0.05 and rc < 0.10 and dsr_pick > 0.95 and beats_rand >= 4 and beats_drift >= 4)}
    out = {"n_variants_new": len(cands), "n_variants_old": n_old, "n_variants_total": N_all, "n_bench": len(bench),
           "segments": {k: [a, b] for k, (a, b) in segs.items()}, "pick": pick, "table": table, "persistence": persist,
           "walk_forward": wf, "walk_forward_usd": {k: 100 * v for k, v in chained.items()},
           "reality_check_p": rc, "dsr_best": dsr_best, "best_sharpe_name": names_all[ib], "best_daily_sharpe": float(sh[ib]),
           "detail": det, "chosen": chosen, "bench": bm, "grid": grid, "verdict": verdict, "mgt": MG, "sigs": RV.SIGS, "days": int(D.shape[0])}
    oos_days = (b_oos - a_oos) / 86_400_000
    out["cap_grid"] = {s_: {m_: {c_: {"oos_lg": T[nm_]["oos_lg"], "n": T[nm_]["n_oos"], "tpd": T[nm_]["n_oos"] / (6 * oos_days)}
                                for c_ in (0, 1, 2, "tier") for nm_ in [f"{s_}|{m_}" + (f"|cap{c_}" if c_ in (1, 2) else "|tier" if c_ == "tier" else "")]}
                           for m_ in ("narrow", "scale3_2")} for s_ in ("follow:pc", "strong:pc", "aplus:pc", "follow:rl", "fund:", "fundH:pc", "fundH:rl")}
    out["oos_days"] = oos_days
    out["cap_pick"] = cap_pick; out["cap_closest"] = cap_close
    out["cap_table"] = {f"cap{ck}": {"n_variants": sum(1 for n in cands if res[n]["var"].get("cap", 0) == ck),
                                     "n_positive_oos": sum(1 for n in elig if res[n]["var"].get("cap", 0) == ck and T[n]["oos_lg"] > 0),
                                     "n_eligible": sum(1 for n in elig if res[n]["var"].get("cap", 0) == ck),
                                     "median_oos_lg": float(np.median([T[n]["oos_lg"] for n in elig if res[n]["var"].get("cap", 0) == ck]))} for ck in (0, 1, 2, "tier")}
    (HERE / "v2.json").write_text(json.dumps(clean(out)))
    print("variants", len(cands), "+old", n_old, "pick", pick, "IS", round(T[pick]["is_lg"], 3), "OOS", round(T[pick]["oos_lg"], 3), "n_oos", T[pick]["n_oos"])
    print("persistence", persist)
    print("RC", rc, "DSR best", dsr_best, out["best_sharpe_name"], "DSR pick", dsr_pick)
    print("WF", [(w["picked"], round(w["test_lg"], 3)) for w in wf], {k: round(v, 1) for k, v in out["walk_forward_usd"].items()})
    for nm, dd in det.items():
        print(nm, "OOS $:", {k: round(c["oos_usd"], 1) for k, c in dd["cells"].items()}, "pooled", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in dd["pooled"].items()}, "p", dd["pooled_p"])
    print("closest:", closest, round(T[closest]["oos_lg"], 3), "verdict", verdict)
    srt = sorted(table, key=lambda r: -r["oos_lg"])
    print("top OOS", [(r["name"], round(r["oos_lg"], 3), r["n_oos"]) for r in srt[:8] if not r["bench"]])
    print("bench", {b: {k: round(v) for k, v in bm[b]["oos_usd"].items()} for b in bm})


if __name__ == "__main__":
    main()
