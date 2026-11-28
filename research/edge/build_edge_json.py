"""Merge the research outputs into site/data/edge.json (what the Edge tab and the Live playbook read)."""
from __future__ import annotations
import collections, json, math, pickle, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lab as LB
import variants as VR
from run_edge import clean
E, Q = LB.E, LB.Q
COHS = ("raw", "clean", "roi_raw", "roi_clean", "real")


def main():
    L = LB.Lab()
    d = pickle.load(open("/tmp/lab_cache.pkl", "rb"))
    sc = d["sc"]
    steps = len(next(iter(sc.values()))[0])
    reasons_final = collections.Counter()
    reasons_mean = collections.Counter()
    covered_mean = 0.0
    pass_counts, cov_counts = [], []
    for k in range(steps):
        p = c = 0
        for ok, s, rs in sc.values():
            if rs[k] == -2: continue
            c += 1
            if rs[k] == -1: p += 1
            else: reasons_mean[Q.REASONS[rs[k]]] += 1
        pass_counts.append(p); cov_counts.append(c)
    for ok, s, rs in sc.values():
        r = rs[-1]
        if r == -2: continue
        reasons_final["passed" if r == -1 else Q.REASONS[r]] += 1
    n_cov = sum(reasons_final.values())
    # hedged among otherwise-passing wallets (HYPE and SOL held in opposite directions with similar size) at the final step
    t_end = int(L.grid[-1])
    hedged = 0; passing = 0
    for w in L.wallets:
        ok, s, rs = sc[w.addr]
        if rs[-1] != -1: continue
        passing += 1
        px = {}
        for coin, m in L.mk.items():
            px[coin] = float(m.c[-1])
        if Q.hedged_now({c: (w.tapes[c].at(t_end) or 0.0) for c in L.mk}, px): hedged += 1
    qb = {"covered_at_end": n_cov, "reasons_at_end": dict(reasons_final), "pass_share_mean": float(np.mean(np.array(pass_counts) / np.maximum(1, np.array(cov_counts)))),
          "pass_count_pctl": [float(np.percentile(pass_counts, q)) for q in (10, 50, 90)], "hedged_among_passing_at_end": hedged,
          "passing_at_end": passing, "linked_wallets": len(L.link_at),
          "mean_reason_share": {k: v / max(1, sum(reasons_mean.values()) + sum(pass_counts)) for k, v in reasons_mean.items()}}
    es = json.load(open(HERE / "edge_states.json"))
    ev = json.load(open(HERE / "edge_variants.json"))
    why = json.load(open(HERE.parent / "why" / "why.json"))
    # raw vs clean, same exits, whole window
    vp = pickle.load(open("/tmp/variants.pkl", "rb"))
    res = vp["res"]
    def whole(nm, sizing):
        out = {}
        for k, rec in res[nm]["cells"].items():
            r = np.array(sum((rec[s][sizing] for s in ("S1", "S2", "S3", "S4")), []))
            ro = np.array(sum((rec[s][sizing] for s in ("S3", "S4")), []))
            out[k] = {"n": int(len(r)), "usd": float(100 * np.prod(1 + r)) if len(r) else 100.0,
                      "oos_usd": float(100 * np.prod(1 + ro)) if len(ro) else 100.0, "n_oos": int(len(ro)),
                      "win": float((r > 0).mean()) if len(r) else None}
        return out
    cmp = {c: {"x10": whole(f"{c}/follow/none/full", "x10"), "r1": whole(f"{c}/follow/none/full", "r1"),
               "fade_r1": whole(f"{c}/fade/none/full", "r1")} for c in COHS}
    # slim variants table (drop nothing important: per-cell OOS $100 for every variant)
    slim = []
    for r in ev["table"]:
        slim.append({k: r[k] for k in ("name", "cohort", "dir", "gate", "exit", "is_lg", "oos_lg", "oos_lg_x10", "n_oos", "cells")})
    ev2 = {k: v for k, v in ev.items() if k != "table"}
    ev2["table"] = slim
    out = {"states": {c: {"min_voters": es["cohorts"][c]["min_voters"], "tfs": es["cohorts"][c]["tfs"],
                          "breakeven": es["cohorts"][c]["breakeven"], "features": es["cohorts"][c]["features"],
                          "logit": es["cohorts"][c]["logit"], "regime": es["cohorts"][c]["regime"],
                          "multiple_testing": es["cohorts"][c]["multiple_testing"]} for c in COHS},
           "window": es["window"], "params": es["params"], "variants": ev2, "why": why, "quality_backtest": qb, "raw_vs_clean": cmp}
    for c_ in ("raw", "roi_raw", "roi_clean", "real"):
        for tf, v in out["states"][c_]["tfs"].items():
            v["states"] = {"base": v["states"]["base"]}
    for c in COHS:
        for tf, v in out["states"][c]["tfs"].items():
            for kind in list(v["states"]):
                for coin, tab in v["states"][kind].items():
                    for key, cell in tab.items():
                        for kk in ("follow_is", "fade_is"):
                            if kk in cell and cell[kk]:
                                cell[kk] = {a: cell[kk][a] for a in ("n", "net", "hit")}
    out["roi"] = json.loads((HERE.parent / "roi" / "roi.json").read_text())
    v2 = json.loads((HERE.parent / "v2" / "v2.json").read_text())
    out["v2"] = v2
    ml = json.loads((HERE.parent / "ml" / "ml.json").read_text())
    for r in ml["table"]: r.pop("trades", None)
    ml["shap"] = json.loads((HERE.parent / "ml" / "shap.json").read_text())
    ml["crosscheck"] = json.loads((HERE.parent / "crosscheck" / "crosscheck.json").read_text())
    out["ml"] = ml
    LD = HERE.parent / "long"
    if (LD / "long.json").exists():
        lj = json.loads((LD / "long.json").read_text()); mj = json.loads((LD / "ml_long.json").read_text()); pj = json.loads((LD / "pairs.json").read_text())
        out["long"] = {"long": lj, "ml": mj, "pairs": pj}
    SD = HERE.parent / "stress"
    if (SD / "stress_herd.json").exists():
        sh = json.loads((SD / "stress_herd.json").read_text()); sl = json.loads((SD / "stress_long.json").read_text())
        groups = {}
        for r in sh["rows"]:
            g = groups.setdefault(r["group"], {"min": None, "max": None, "n": 0})
            g["n"] += 1
            if g["min"] is None or r["oos_lg"] < g["min"]["oos_lg"]: g["min"] = {"label": r["label"], "oos_lg": r["oos_lg"], "cells_up": r["cells_up"]}
            if g["max"] is None or r["oos_lg"] > g["max"]["oos_lg"]: g["max"] = {"label": r["label"], "oos_lg": r["oos_lg"], "cells_up": r["cells_up"]}
        lr = {c: next(x for x in sl["rows"] if x["coin"] == c and x["pct"] == 10 and x["hold"] == 6) for c in ("HYPE", "SOL")}
        out["stress"] = {"n_variants": sh["reality"]["n_new"] + len(sl["rows"]) + len(sl["costs"]), "base": sh["base"], "groups": groups, "boot": {k: v for k, v in sh["boot"].items() if k != "per_cell_trade_bootstrap"},
                         "placebo": sh["placebo"], "reality": sh["reality"], "days_oos": sh["days_oos"], "days_all": sh["days_all"],
                         "long": {c: {k: lr[c][k] for k in ("growth", "sharpe", "trades", "last39d", "before_last39d")} for c in lr}, "long_placebo": sl["placebo"], "long_reality_p": sl["reality_pooled"]["p"]}
    # cohort comparison: the same pre-declared v1 rule (follow, no gate, single exit) at 1% risk, second half only
    cc = {}
    for c in COHS:
        cells = cmp[c]["r1"]
        lg = float(np.mean([math.log(max(1e-6, v["oos_usd"] / 100)) for v in cells.values()]))
        cc[c] = {"min_voters": es["cohorts"][c]["min_voters"], "n_bars": {tf: v["n"] for tf, v in es["cohorts"][c]["tfs"].items()}, "oos_usd": {k: v["oos_usd"] for k, v in cells.items()},
                 "n_oos": {k: v["n_oos"] for k, v in cells.items()}, "oos_log_growth": lg,
                 "fade_oos_usd": {k: v["oos_usd"] for k, v in cmp[c]["fade_r1"].items()}, "multiple_testing": es["cohorts"][c]["multiple_testing"]}
    out["cohort_compare"] = {"cohorts": cc, "default": "real", "best_oos": max(cc, key=lambda c: cc[c]["oos_log_growth"])}
    # tradable check of every feature that survived the rank-correlation test: trade the sign the IC points to, cost included
    import panel as PN, analyze as AN, stats as S
    leads = []
    FE = {"lean": lambda r: r["p"] - 0.5, "count_lean": lambda r: r["pc"] - 0.5, "size_lean": lambda r: r["size"] - 0.5, "lean_change": lambda r: r["dp"], "trend_ema": lambda r: r["trend"]}
    for cn, hrd, mv in (("clean", d["hc"], 3), ("raw", d["hr"], 5), ("roi_raw", d["hrr"], 5), ("roi_clean", d["hrc"], 3), ("real", d["hl"], 3)):
        for tf in ("30m", "1h", "4h"):
            for e in es["cohorts"][cn]["features"][tf]:
                if not e.get("bh_sig") or e["feature"] not in FE: continue
                rows = PN.build(L, hrd, e["coin"], tf, mv)
                rows = [r for r in rows if r["coin"] == e["coin"] and FE[e["feature"]](r) == FE[e["feature"]](r)]
                sgn = 1.0 if e["ic"] > 0 else -1.0
                rec = {"cohort": cn, "tf": tf, "coin": e["coin"], "feature": e["feature"], "ic": e["ic"], "p_adj": e.get("p_bh"), "n_bars": len(rows)}
                for nm, sel in (("is", [r for r in rows if not r["oos"]]), ("oos", [r for r in rows if r["oos"]])):
                    g = np.array([sgn * np.sign(FE[e["feature"]](r)) * r["fwd"] for r in sel])
                    c = AN.cost_of(e["coin"])
                    rec[nm] = {"n": len(g), "gross": float(g.mean()) if len(g) else None, "net": float(g.mean() - c) if len(g) else None, "cost": c, "hit_net": float(((g - c) > 0).mean()) if len(g) else None}
                leads.append(rec)
    out["leads"] = leads
    txt = json.dumps(clean(out), separators=(",", ":"))
    (HERE / "edge.json").write_text(txt)
    (HERE.parents[1] / "site" / "data").mkdir(exist_ok=True, parents=True)
    (HERE.parents[1] / "site" / "data" / "edge.json").write_text(txt)
    print(len(txt) // 1024, "KB", json.dumps(qb)[:900])
    print({c: {k: round(v["usd"], 1) for k, v in cmp[c]["x10"].items()} for c in cmp})


if __name__ == "__main__":
    main()
