"""Purged walk-forward training and evaluation of the pattern-mining models. Writes research/ml/ml.json.

Models: L2 logistic regression (sklearn) and a small LightGBM (depth 3, 80 trees, strong regularisation).
Targets: triple-barrier win (net of costs) for a long, for a short, or for the primary signal's side (meta-labelling).
CV: 6 equal time blocks; test blocks 3..6; training rows must have FINISHED (label end time) at least `EMBARGO` before the test block starts
(purge of overlapping labels plus an embargo); the model never sees the future. Trade only when P(win) beats the break-even win rate by a margin,
size with quarter-Kelly capped at 2% risk, 10x leverage cap.
"""
from __future__ import annotations
import itertools, json, math, pickle, random, sys, warnings
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "edge"))
import stats as S
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, log_loss
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb
warnings.filterwarnings("ignore")
DAY = 86_400_000
EMBARGO = 3_600_000
MARGINS = (0.0, 0.03, 0.06)
KELLY_F, RISK_CAP, LEV = 0.25, 0.02, 10.0
PRIMARIES = ("herd_follow_clean", "herd_follow_pnl_raw", "funding_fade", "ema_trend")
MODELS = ("logit", "gbm")


def load():
    return pickle.load(open("/tmp/ml_ds.pkl", "rb"))


def primary_side(D, name):
    n = D["names"]; X = D["X"]; ix = {k: i for i, k in enumerate(n)}
    if name == "herd_follow_clean":
        p = X[:, ix["p_pc"]]; return np.where(np.isnan(p), 0, np.where(p >= 0.6, 1, np.where(p <= 0.4, -1, 0)))
    if name == "herd_follow_pnl_raw":
        p = X[:, ix["p_pr"]]; return np.where(np.isnan(p), 0, np.where(p >= 0.6, 1, np.where(p <= 0.4, -1, 0)))
    if name == "funding_fade":
        return -X[:, ix["fund_ext"]].astype(int)
    if name == "ema_trend":
        return X[:, ix["trend"]].astype(int)
    raise KeyError(name)


def fit_predict(kind, Xtr, ytr, Xte, seed=0):
    """Return (p_test, importance dict-ish vector, fitted)."""
    if kind == "logit":
        med = np.nanmedian(Xtr, axis=0); med = np.where(np.isnan(med), 0.0, med)
        A = np.where(np.isnan(Xtr), med, Xtr); B = np.where(np.isnan(Xte), med, Xte)
        sc = StandardScaler().fit(A)
        clf = LogisticRegression(C=0.05, max_iter=500, class_weight=None).fit(sc.transform(A), ytr)
        return clf.predict_proba(sc.transform(B))[:, 1], np.abs(clf.coef_[0]), (clf, sc, med)
    clf = lgb.LGBMClassifier(n_estimators=80, learning_rate=0.05, max_depth=3, num_leaves=6, min_child_samples=40, subsample=0.8, subsample_freq=1,
                             colsample_bytree=0.7, reg_lambda=5.0, random_state=seed, n_jobs=1, verbose=-1)
    clf.fit(Xtr, ytr)
    return clf.predict_proba(Xte)[:, 1], clf.booster_.feature_importance("gain"), clf


def growth(rs):
    g = 1.0
    for r in rs: g *= max(1e-6, 1 + r)
    return g


def main():
    D = load(); names = D["names"]; X = D["X"]; t = D["t"]; n = len(t)
    t_lo, t_hi = D["t_lo"], D["t_hi"]
    edges = np.linspace(t_lo, t_hi, 7).astype(np.int64)
    blocks = [(int(edges[i]), int(edges[i + 1])) for i in range(6)]
    yL, yS = (D["rL"] > 0).astype(int), (D["rS"] > 0).astype(int)
    t_end = np.maximum(D["tL"], D["tS"])
    blk = np.searchsorted(edges[1:-1], t, side="right")           # block index 0..5 for each row
    ix = {k: i for i, k in enumerate(names)}
    # break-even win probability per row, from the TRAINING fold's average net win and loss in R, computed fold by fold
    results = {}     # variant name -> per-row arrays of p (nan outside oos) etc
    imps = {}
    variants = []
    for kind in MODELS:
        variants.append(("dir", None, kind))
        for pm in PRIMARIES: variants.append(("meta", pm, kind))
    pred = {}        # (type, primary, kind) -> dict(pL, pS, pM)
    for typ, pm, kind in variants:
        key = (typ, pm, kind)
        pL = np.full(n, np.nan); pS = np.full(n, np.nan)
        side = primary_side(D, pm) if pm else None
        W = {}
        for k in range(2, 6):
            ts0, ts1 = blocks[k]
            tr = (t_end <= ts0 - EMBARGO) & (t < ts0)
            te = (blk == k)
            if typ == "dir":
                if tr.sum() < 200: continue
                p1, im1, f1 = fit_predict(kind, X[tr], yL[tr], X[te], seed=k)
                p2, im2, f2 = fit_predict(kind, X[tr], yS[tr], X[te], seed=k)
                pL[te], pS[te] = p1, p2
                imps.setdefault(key, []).append((im1, im2))
                W[k] = {"wL": float(D["rL"][tr & (yL == 1)].mean()), "lL": float(-D["rL"][tr & (yL == 0)].mean()),
                        "wS": float(D["rS"][tr & (yS == 1)].mean()), "lS": float(-D["rS"][tr & (yS == 0)].mean())}
            else:
                sg = side
                tr_m = tr & (sg != 0); te_m = te & (sg != 0)
                if tr_m.sum() < 60 or te_m.sum() == 0: continue
                def aug(M, s):
                    cols = ["p_pc", "dp1_pc", "roc1", "roc6", "trend", "fund", "btc_ret1", "er20"]
                    ex = np.column_stack([M[:, ix[c]] * s for c in cols] + [s])
                    return np.column_stack([M, ex])
                ytr = np.where(sg[tr_m] > 0, yL[tr_m], yS[tr_m])
                p, im, f = fit_predict(kind, aug(X[tr_m], sg[tr_m]), ytr, aug(X[te_m], sg[te_m]), seed=k)
                pL[te_m] = p      # for meta, pL holds P(win of the primary side)
                imps.setdefault(key, []).append((im, None))
                rr_ = np.where(sg[tr_m] > 0, D["rL"][tr_m], D["rS"][tr_m])
                W[k] = {"wL": float(rr_[ytr == 1].mean()) if (ytr == 1).any() else 1.0, "lL": float(-rr_[ytr == 0].mean()) if (ytr == 0).any() else 1.0}
        pred[key] = {"pL": pL, "pS": pS, "W": W}
    # ---- trading simulation per (coin, tf) cell on the out-of-sample rows
    cells = [(c, tf) for c in ("HYPE", "SOL") for tf in ("30m", "1h", "4h")]
    def simulate(key, margin, rng=None, mode="model", fixed_risk=None, trade_times=None):
        pr = pred[key]; typ = key[0]; side = primary_side(D, key[1]) if key[1] else None
        out = {c: [] for c in cells}
        for (coin, tf) in cells:
            idx = np.where((D["coin"] == coin) & (D["tf"] == tf) & (blk >= 2))[0]
            idx = idx[np.argsort(t[idx])]
            free = 0
            for i in idx:
                if t[i] < free: continue
                k = int(blk[i]); w = pr["W"].get(k)
                if mode == "model":
                    if w is None: continue
                    if typ == "dir":
                        pl, ps = pr["pL"][i], pr["pS"][i]
                        if np.isnan(pl) or np.isnan(ps): continue
                        be_l = w["lL"] / (w["wL"] + w["lL"]); be_s = w["lS"] / (w["wS"] + w["lS"])
                        el, es = pl - be_l, ps - be_s
                        if max(el, es) < margin: continue
                        d_ = 1 if el >= es else -1
                        p_, b_ = (pl, w["wL"] / w["lL"]) if d_ > 0 else (ps, w["wS"] / w["lS"])
                    else:
                        p_ = pr["pL"][i]
                        if np.isnan(p_) or side[i] == 0: continue
                        be = w["lL"] / (w["wL"] + w["lL"])
                        if p_ - be < margin: continue
                        d_ = int(side[i]); b_ = w["wL"] / w["lL"]
                    kelly = p_ - (1 - p_) / b_
                    risk = min(RISK_CAP, KELLY_F * kelly)
                    if risk <= 0: continue
                else:
                    risk, d_ = fixed_risk, trade_times[(coin, tf)][int(i)] if False else None
                    continue
                risk = min(risk, LEV * D["sl_frac"][i])
                R = D["rL"][i] if d_ > 0 else D["rS"][i]
                tout = D["tL"][i] if d_ > 0 else D["tS"][i]
                out[(coin, tf)].append({"t": int(t[i]), "t_out": int(tout), "ret": float(risk * R), "R": float(R), "risk": float(risk), "d": d_, "p": float(p_), "i": int(i)})
                free = tout
        return out
    def stats_of(tr_by_cell, blocks_sel):
        res = {"cells": {}}
        allr, allR = [], []
        for c, trs in tr_by_cell.items():
            trs = [x for x in trs if blk[x["i"]] in blocks_sel]
            rs = [x["ret"] for x in trs]
            res["cells"][f"{c[0]}|{c[1]}"] = {"n": len(trs), "usd": 100 * growth(rs), "win": float(np.mean([x["R"] > 0 for x in trs])) if trs else None}
            allr += rs; allR += [x["R"] for x in trs]
        res["n"] = len(allr); res["mean_ret"] = float(np.mean(allr)) if allr else None; res["mean_R"] = float(np.mean(allR)) if allR else None
        res["win"] = float(np.mean(np.array(allR) > 0)) if allR else None
        return res
    out = {"params": D["params"], "blocks": blocks, "embargo_h": EMBARGO / 3.6e6, "n_rows": int(n), "features": names, "variants": [], "auc": {}, "importance": {}}
    # AUC / log-loss on OOS rows (direction models and meta)
    table = []
    daily = {}
    T = int(math.ceil((t_hi - t_lo) / DAY)) + 1
    for key in pred:
        typ, pm, kind = key
        pr = pred[key]
        for margin in MARGINS:
            nm = f"{typ}:{pm or 'both'}:{kind}:m{margin:.2f}"
            tr = simulate(key, margin)
            row = {"name": nm, "type": typ, "primary": pm, "model": kind, "margin": margin}
            for label, sel in (("B3B4", (2, 3)), ("B5B6", (4, 5)), ("all", (2, 3, 4, 5))):
                row[label] = stats_of(tr, sel)
            ds = np.zeros(T)
            for c, trs in tr.items():
                for x in trs:
                    di = int((x["t_out"] - t_lo) // DAY)
                    if 0 <= di < T: ds[di] += x["ret"] / len(cells)
            daily[nm] = ds
            row["trades"] = {f"{c[0]}|{c[1]}": trs for c, trs in tr.items()} if (margin == 0.03) else None
            table.append(row)
        # discrimination
        mask = blk >= 2
        if typ == "dir":
            m_ = mask & ~np.isnan(pr["pL"])
            aucs = {}
            for tfn in (None, "30m", "1h", "4h"):
                mm = m_ & ((D["tf"] == tfn) if tfn else True)
                if mm.sum() > 50 and len(set(yL[mm])) > 1 and len(set(yS[mm])) > 1:
                    aucs[tfn or "all"] = {"long": float(roc_auc_score(yL[mm], pr["pL"][mm])), "short": float(roc_auc_score(yS[mm], pr["pS"][mm])), "n": int(mm.sum()),
                                           "base_long": float(yL[mm].mean()), "base_short": float(yS[mm].mean())}
            out["auc"][f"dir:{kind}"] = aucs
        else:
            sg = primary_side(D, pm); m_ = mask & (sg != 0) & ~np.isnan(pr["pL"])
            y = np.where(sg > 0, yL, yS)
            aucs = {}
            for tfn in (None, "30m", "1h", "4h"):
                mm = m_ & ((D["tf"] == tfn) if tfn else True)
                if mm.sum() > 40 and len(set(y[mm])) > 1:
                    aucs[tfn or "all"] = {"auc": float(roc_auc_score(y[mm], pr["pL"][mm])), "n": int(mm.sum()), "base_win": float(y[mm].mean())}
            out["auc"][f"meta:{pm}:{kind}"] = aucs
    # importance (mean over folds)
    for key, lst in imps.items():
        typ, pm, kind = key
        names_ = names if typ == "dir" else names + [f"{c}*side" for c in ("p_pc", "dp1_pc", "roc1", "roc6", "trend", "fund", "btc_ret1", "er20")] + ["side"]
        for si, tag in ((0, "long" if typ == "dir" else "win"), (1, "short")):
            vs = [x[si] for x in lst if x[si] is not None]
            if not vs: continue
            m_ = np.mean([v / max(v.sum(), 1e-12) for v in vs], axis=0)
            top = np.argsort(-m_)[:12]
            out["importance"][f"{typ}:{pm or 'both'}:{kind}:{tag}"] = [{"feature": names_[i], "share": float(m_[i])} for i in top]
    out["table"] = table
    # ---- baselines on the same trades: random side, always-short, always-long, same entry bars and risk
    base = {}
    rng = random.Random(11)
    for row in table:
        if row["margin"] != 0.03 or row["trades"] is None: continue
        nm = row["name"]; res_c = {}
        for cell, trs in row["trades"].items():
            trs = [x for x in trs if blk[x["i"]] >= 2]
            if not trs: continue
            gs = []
            for _ in range(100):
                rs = []
                for x in trs:
                    d_ = rng.choice((-1, 1)); R = D["rL"][x["i"]] if d_ > 0 else D["rS"][x["i"]]
                    rs.append(x["risk"] * R)
                gs.append(100 * growth(rs))
            res_c[cell] = {"random_median": float(np.median(gs)), "random_p05": float(np.percentile(gs, 5)), "random_p95": float(np.percentile(gs, 95)),
                           "always_short": 100 * growth([x["risk"] * D["rS"][x["i"]] for x in trs]), "always_long": 100 * growth([x["risk"] * D["rL"][x["i"]] for x in trs]),
                           "model": 100 * growth([x["ret"] for x in trs])}
        base[nm] = res_c
    out["baselines"] = base
    # reality check and deflated Sharpe over every variant tried so far (new ML variants + all earlier ones)
    old1 = pickle.load(open("/tmp/variants.pkl", "rb"))["daily"]
    old2 = pickle.load(open("/tmp/v2.pkl", "rb"))["daily"]
    v2c = [k for k, v in pickle.load(open("/tmp/v2.pkl", "rb"))["res"].items() if not v["var"]["bench"]]
    cols = [daily[k] for k in daily] + [old1[k] for k in old1] + [old2[k] for k in v2c]
    Dm = np.array(cols).T
    # restrict to the days that ML variants could trade (blocks 3..6) so that zero-padded days do not flatter or hurt
    d0 = int((blocks[2][0] - t_lo) // DAY)
    Dm = Dm[d0:]
    rc = S.reality_check(Dm)
    sh = np.array([Dm[:, i].mean() / Dm[:, i].std() if Dm[:, i].std() > 0 else 0.0 for i in range(Dm.shape[1])])
    ib = int(np.argmax(sh[:len(daily)])); x = Dm[:, ib]
    sk = float(((x - x.mean()) ** 3).mean() / max(1e-12, x.std() ** 3)); ku = float(((x - x.mean()) ** 4).mean() / max(1e-12, x.std() ** 4))
    out["robust"] = {"n_ml_variants": len(daily), "n_variants_total_all_passes": Dm.shape[1], "reality_check_p": rc,
                     "best_ml_by_daily_sharpe": list(daily)[ib], "best_daily_sharpe": float(sh[ib]),
                     "dsr_best_ml": S.dsr(float(sh[ib]), Dm.shape[0], Dm.shape[1], sk, ku, sr_var=float(sh.var(ddof=1))), "days": int(Dm.shape[0])}
    # two-stage honest pick: choose on blocks 3-4, judge on blocks 5-6
    cand = [r for r in table if r["B3B4"]["n"] >= 15]
    if cand:
        pick = max(cand, key=lambda r: (r["B3B4"]["mean_ret"] or -1))
        out["two_stage"] = {"picked": pick["name"], "b34": pick["B3B4"], "b56": pick["B5B6"]}
    pickle.dump({"pred": {str(k): v for k, v in pred.items()}}, open("/tmp/ml_pred.pkl", "wb"))
    (HERE / "ml.json").write_text(json.dumps(clean(out)))
    srt = sorted(table, key=lambda r: -(r["all"]["mean_ret"] or -9))
    print("variants", len(table), "robust", out["robust"])
    for r in srt[:8]:
        print(r["name"], "n", r["all"]["n"], "mean%", round((r["all"]["mean_ret"] or 0) * 100, 3), "win", r["all"]["win"], "cells", {k: round(v["usd"], 1) for k, v in r["all"]["cells"].items()})
    print("two-stage", out.get("two_stage", {}).get("picked"), {k: (out["two_stage"][k]["n"], out["two_stage"][k]["mean_ret"]) for k in ("b34", "b56")} if "two_stage" in out else None)
    print("AUC", json.dumps(out["auc"])[:1500])


def clean(o):
    if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if (math.isnan(o) or math.isinf(o)) else float(o)
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, np.bool_): return bool(o)
    return o


if __name__ == "__main__":
    main()
