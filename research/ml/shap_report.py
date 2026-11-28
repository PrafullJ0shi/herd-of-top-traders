"""Which features drive the models, and in which direction (SHAP for the LightGBM, standardised coefficients for the logit).
Models are fit on rows that finished before the last test block and explained on that block (so nothing here sees the future)."""
from __future__ import annotations
import json, pickle, sys, warnings
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train_eval as TE
import shap
warnings.filterwarnings("ignore")


def main():
    D = TE.load(); X = D["X"]; names = D["names"]; t = D["t"]
    edges = np.linspace(D["t_lo"], D["t_hi"], 7).astype(np.int64)
    blk = np.searchsorted(edges[1:-1], t, side="right")
    t_end = np.maximum(D["tL"], D["tS"])
    yL, yS = (D["rL"] > 0).astype(int), (D["rS"] > 0).astype(int)
    out = {}
    k = 5
    tr = (t_end <= edges[k] - TE.EMBARGO) & (t < edges[k]); te = blk == k
    for tag, y in (("long_wins", yL), ("short_wins", yS)):
        p, imp, clf = TE.fit_predict("gbm", X[tr], y[tr], X[te], seed=k)
        ex = shap.TreeExplainer(clf)
        sv = ex.shap_values(X[te])
        sv = sv[1] if isinstance(sv, list) else sv
        ma = np.abs(sv).mean(0)
        rows = []
        for i in np.argsort(-ma)[:12]:
            v = X[te][:, i]; ok = ~np.isnan(v)
            corr = float(np.corrcoef(v[ok], sv[ok, i])[0, 1]) if ok.sum() > 20 and np.std(v[ok]) > 0 and np.std(sv[ok, i]) > 0 else None
            rows.append({"feature": names[i], "mean_abs_shap": float(ma[i]), "direction_corr": corr})
        # logit coefficients
        pl, im, (clf2, sc, med) = TE.fit_predict("logit", X[tr], y[tr], X[te], seed=k)
        co = clf2.coef_[0]
        lrows = [{"feature": names[i], "coef_std": float(co[i])} for i in np.argsort(-np.abs(co))[:10]]
        out[tag] = {"n_train": int(tr.sum()), "n_explained": int(te.sum()), "shap": rows, "logit": lrows}
    # simple one-feature facts: win rate of a SHORT and of a LONG by herd-lean tercile (all rows with a clean herd, whole window)
    ix = {n: i for i, n in enumerate(names)}
    p = X[:, ix["p_pc"]]; ok = ~np.isnan(p)
    facts = {}
    for lo, hi, nm in ((0, 0.4, "herd short-leaning (<0.40)"), (0.4, 0.6, "herd split (0.40-0.60)"), (0.6, 1.01, "herd long-leaning (>=0.60)")):
        m = ok & (p >= lo) & (p < hi)
        facts[nm] = {"n": int(m.sum()), "long_wins": float(yL[m].mean()), "short_wins": float(yS[m].mean()),
                     "long_net_R": float(D["rL"][m].mean()), "short_net_R": float(D["rS"][m].mean())}
    out["herd_lean_facts"] = facts
    out["base"] = {"long_wins": float(yL.mean()), "short_wins": float(yS.mean()), "n": int(len(yL))}
    (HERE / "shap.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1)[:3500])


if __name__ == "__main__":
    main()
