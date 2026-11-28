"""Better ML on the long history: 4 coins x ~5000 4h bars, ~45 features, triple-barrier labels, purged expanding walk-forward,
logistic + gradient boosting + ensemble, direct and meta-labelled (funding fade, 30-bar momentum) targets.
Trades only when P(win) beats break-even by a margin; risk 1% of equity per trade, one open trade per coin, real costs.
Writes research/long/ml_long.json. Run with the ml venv (lightgbm, sklearn)."""
from __future__ import annotations
import json, math, sys, warnings
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "edge"))
import long_lab as LL
import stats as S
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb
warnings.filterwarnings("ignore")
TP, SL, HZ = 2.0, 1.5, 18
RISK = 0.01
MARGINS = (0.0, 0.03, 0.06)
COINS = LL.COINS


def feats(d, coin, peers):
    c, o, h, l = d["c"], d["o"], d["h"], d["l"]; n = len(c); t = d["t"]
    raw = json.load(open(LL.RAW / f"{coin}_4h.json")); v = np.array([float(x["v"]) for x in raw])
    F = {}
    ret = d["ret"]
    for k in (1, 2, 3, 6, 12, 30, 60):
        F[f"roc{k}"] = np.concatenate([np.full(k, np.nan), c[k:] / c[:-k] - 1])
    for k in (5, 10, 20, 30, 60):
        m = np.full(n, np.nan)
        for i in range(k, n): m[i] = c[i - k:i].mean()
        F[f"ma{k}"] = m / c
    for k in (10, 20, 60):
        s_ = np.full(n, np.nan)
        for i in range(k, n): s_[i] = ret[i - k + 1:i + 1].std()
        F[f"std{k}"] = s_
    F["rng"] = (h - l) / o; F["body"] = (c - o) / o; F["upw"] = (h - np.maximum(c, o)) / o; F["low"] = (np.minimum(c, o) - l) / o
    F["pos_in_bar"] = (c - l) / np.maximum(h - l, 1e-12)
    F["er"] = d["er"]; F["rsi14"] = LL.rsi(c, 14); F["rsi2"] = LL.rsi(c, 2)
    z20 = np.full(n, np.nan); dpos = np.full(n, np.nan)
    for i in range(20, n):
        w = c[i - 20:i]; z20[i] = (c[i] - w.mean()) / max(1e-12, w.std())
        hi, lo = h[i - 20:i].max(), l[i - 20:i].min(); dpos[i] = (c[i] - lo) / max(1e-12, hi - lo)
    F["z20"] = z20; F["donch_pos"] = dpos
    vm = np.full(n, np.nan)
    for i in range(20, n): vm[i] = v[i] / max(1e-9, v[i - 20:i].mean())
    F["vol_ratio"] = vm
    F["f24"] = d["f24"]; F["fz"] = d["fz"]
    f7 = np.full(n, np.nan)
    for i in range(42, n):
        if not np.isnan(d["f24"][i]) and not np.isnan(d["f24"][i - 42]): f7[i] = d["f24"][i] - d["f24"][i - 42]
    F["f_chg7d"] = f7
    for nm, p in peers.items():
        if nm == coin: continue
        F[f"{nm.lower()}_r1"] = p["r1"]; F[f"{nm.lower()}_r6"] = p["r6"]
        F[f"gap_{nm.lower()}1"] = F["roc1"] - p["r1"]
    F["hour"] = ((t // 3600_000) % 24).astype(float); F["dow"] = (((t // 86400000) + 3) % 7).astype(float)
    F["slot"] = F["dow"] * 6 + (F["hour"] // 4)
    names = list(F); X = np.stack([F[k] for k in names], 1)
    return names, X


def barriers(d, coin):
    """Triple barrier from the next bar on. Returns R_long, R_short (net of costs, ATR units), end index."""
    c, h, l = d["c"], d["h"], d["l"]; n = len(c)
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.concatenate([[c[0]], c[:-1]])), np.abs(l - np.concatenate([[c[0]], c[:-1]]))))
    atr = np.full(n, np.nan)
    for i in range(14, n): atr[i] = tr[i - 13:i + 1].mean()
    cost = 2 * (LL.FEE + LL.SLIP[coin])
    RL = np.full(n, np.nan); RS = np.full(n, np.nan); END = np.zeros(n, int)
    for i in range(14, n - 1):
        a = atr[i]; e = c[i]; end = min(n - 1, i + HZ)
        for side, arr in ((1, RL), (-1, RS)):
            tp, sl = e + side * TP * a, e - side * SL * a; r = None
            for j in range(i + 1, end + 1):
                hit_sl = (l[j] <= sl) if side == 1 else (h[j] >= sl)
                hit_tp = (h[j] >= tp) if side == 1 else (l[j] <= tp)
                if hit_sl: r = -SL; break
                if hit_tp: r = TP; break
            if r is None: r = side * (c[end] - e) / a
            # funding paid over the holding bars
            fund_cost = side * d["fund"][i + 1:end + 1].sum() * e / a
            arr[i] = r - cost * e / a - fund_cost
        END[i] = end
    return atr, RL, RS, END


def primary(d, name):
    z = np.nan_to_num(d["fz"])
    if name == "fund": return np.where(z >= 1.5, -1, np.where(z <= -1.5, 1, 0))
    n = 30; c = d["c"]; s = np.zeros(len(c), int); s[n:] = np.sign(c[n:] / c[:-n] - 1); return s


def fit_pred(kind, Xtr, ytr, Xte):
    med = np.nanmedian(Xtr, 0); med = np.where(np.isnan(med), 0, med)
    if kind == "logit":
        A = np.where(np.isnan(Xtr), med, Xtr); B = np.where(np.isnan(Xte), med, Xte)
        sc = StandardScaler().fit(A); m = LogisticRegression(C=0.05, max_iter=400).fit(sc.transform(A), ytr)
        return m.predict_proba(sc.transform(B))[:, 1], np.abs(m.coef_[0])
    m = lgb.LGBMClassifier(n_estimators=120, max_depth=3, learning_rate=0.04, num_leaves=7, subsample=0.7, subsample_freq=1,
                           colsample_bytree=0.7, min_child_samples=60, reg_lambda=8.0, verbose=-1, random_state=0).fit(Xtr, ytr)
    return m.predict_proba(Xte)[:, 1], m.booster_.feature_importance("gain")


def main():
    D = {c: LL.load(c) for c in COINS}
    peers = {c: {"r1": D[c]["ret"], "r6": np.concatenate([np.full(6, np.nan), D[c]["c"][6:] / D[c]["c"][:-6] - 1])} for c in COINS}
    # align peers by timestamp to each coin's clock
    for c in COINS:
        for nm in COINS:
            if nm == c: continue
            m1 = dict(zip(D[nm]["t"], peers[nm]["r1"])); m6 = dict(zip(D[nm]["t"], peers[nm]["r6"]))
            peers.setdefault(f"_{c}", {})[nm] = {"r1": np.array([m1.get(int(t), np.nan) for t in D[c]["t"]]), "r6": np.array([m6.get(int(t), np.nan) for t in D[c]["t"]])}
    rows = []; names = None
    for ci, c in enumerate(COINS):
        d = D[c]; names, X = feats(d, c, peers[f"_{c}"] | {c: None})
        atr, RL, RS, END = barriers(d, c)
        for i in range(70, len(d["c"]) - HZ - 1):
            if np.isnan(RL[i]) or np.isnan(X[i]).sum() > 12: continue
            rows.append((c, i, int(d["t"][i]), int(d["t"][END[i]]), RL[i], RS[i], atr[i] / d["c"][i], int(primary(d, "fund")[i]) if False else 0))
    # tabulate
    coin_ix = np.array([COINS.index(r[0]) for r in rows]); idx_i = np.array([r[1] for r in rows]); tt = np.array([r[2] for r in rows]); te = np.array([r[3] for r in rows])
    RL = np.array([r[4] for r in rows]); RS = np.array([r[5] for r in rows])
    Xall = np.vstack([feats(D[c], c, peers[f"_{c}"] | {c: None})[1][[r[1] for r in rows if r[0] == c]] for c in COINS])
    # rows were appended coin by coin in COINS order, so Xall lines up
    P = {nm: np.concatenate([primary(D[c], nm)[[r[1] for r in rows if r[0] == c]] for c in COINS]) for nm in ("fund", "mom")}
    Xc = np.hstack([Xall, np.eye(len(COINS))[coin_ix][:, :3]])
    fn = names + ["is_hype", "is_sol", "is_btc"]
    starts = np.arange(LL.OOS_START, tt.max(), 60 * 86400_000)
    EMB = HZ * LL.H4
    variants = {}
    def add(vn, side_pick, pr):
        variants.setdefault(vn, {"rets": [], "t": [], "coin": [], "auc": []})
    imps = {"gbm": np.zeros(len(fn)), "logit": np.zeros(len(fn))}
    for bi, a in enumerate(starts):
        b = a + 60 * 86400_000
        te_m = (tt >= a) & (tt < b); tr_m = te < a - EMB
        if te_m.sum() < 50 or tr_m.sum() < 800: continue
        for mode in ("dir", "meta_fund", "meta_mom"):
            if mode == "dir":
                targets = {1: (RL > 0).astype(int), -1: (RS > 0).astype(int)}
                p = {}
                for kind in ("logit", "gbm"):
                    pl, im1 = fit_pred(kind, Xc[tr_m], targets[1][tr_m], Xc[te_m]); ps, im2 = fit_pred(kind, Xc[tr_m], targets[-1][tr_m], Xc[te_m])
                    p[kind] = (pl, ps); imps[kind] += (im1 + im2) / (im1.sum() + im2.sum() + 1e-12) * 1.0
                p["ens"] = ((p["logit"][0] + p["gbm"][0]) / 2, (p["logit"][1] + p["gbm"][1]) / 2)
                for kind in ("logit", "gbm", "ens"):
                    pl, ps = p[kind]
                    for mg in MARGINS:
                        vn = f"dir|{kind}|m{mg}"; V = variants.setdefault(vn, {"tr": []})
                        be = 0.5 * 0 + SL / (TP + SL)
                        side = np.where((pl >= ps) & (pl > be + mg + 0.03), 1, np.where((ps > pl) & (ps > be + mg + 0.03), -1, 0))
                        R = np.where(side == 1, RL[te_m], np.where(side == -1, RS[te_m], np.nan))
                        V["tr"].append((tt[te_m], te[te_m], coin_ix[te_m], side, R, p[kind][0] if False else None))
                        variants[vn].setdefault("auc", []).append((float(roc_auc_score((RL[te_m] > 0).astype(int), pl)) if (RL[te_m] > 0).std() > 0 else None,
                                                                  float(roc_auc_score((RS[te_m] > 0).astype(int), ps)) if (RS[te_m] > 0).std() > 0 else None))
            else:
                pr = P["fund" if mode == "meta_fund" else "mom"]
                R_pr = np.where(pr == 1, RL, np.where(pr == -1, RS, np.nan)); y = (R_pr > 0).astype(int)
                mtr = tr_m & (pr != 0); mte = te_m & (pr != 0)
                if mtr.sum() < 150 or mte.sum() < 15: continue
                for kind in ("logit", "gbm", "ens"):
                    if kind == "ens":
                        pp = (pk["logit"] + pk["gbm"]) / 2
                    else:
                        pp, _ = fit_pred(kind, Xc[mtr], y[mtr], Xc[mte]); pk = locals().get("pk", {}); pk[kind] = pp
                    for mg in MARGINS:
                        vn = f"{mode}|{kind}|m{mg}"; V = variants.setdefault(vn, {"tr": []})
                        keep = pp > SL / (TP + SL) + mg + 0.03
                        side = np.where(keep, pr[mte], 0)
                        V["tr"].append((tt[mte], te[mte], coin_ix[mte], side, R_pr[mte], None))
                        variants[vn].setdefault("auc", []).append((float(roc_auc_score(y[mte], pp)) if y[mte].std() > 0 else None, None))
                pk = {}
    # equity simulation per variant: sequential, one open trade per coin, 1% risk per 1R(SL)
    out = {"params": {"tp_atr": TP, "sl_atr": SL, "horizon_bars": HZ, "risk": RISK, "margins": list(MARGINS), "features": len(fn), "rows": int(len(rows))},
           "variants": {}, "top_features": {}}
    daily = {}
    for vn0, V in [(k, v) for k, v in variants.items() for _ in (0, 1)][0::1]:
        pass
    items = [(vn, V, 0) for vn, V in variants.items()] + [(vn + "|cap1", V, 1) for vn, V in variants.items()]
    for vn, V, capk in items:
        ev = []
        for (t_, te_, ci, side, R, _) in V["tr"]:
            for k in range(len(t_)):
                if side[k] != 0 and not np.isnan(R[k]): ev.append((int(t_[k]), int(te_[k]), int(ci[k]), float(R[k])))
        ev.sort()
        if capk:      # at most one trade per coin per UTC day: the first signal of the day that clears the threshold
            seen = set(); ev2 = []
            for e_ in ev:
                k_ = (e_[2], e_[0] // 86400_000)
                if k_ in seen: continue
                seen.add(k_); ev2.append(e_)
            ev = ev2
        busy = {}; eqs = {"HYPE+SOL": [], "BTC+ETH": []}; day = {}; taken = []
        for (t0, t1, ci, R) in ev:
            if busy.get(ci, 0) > t0: continue
            busy[ci] = t1; ret = RISK * R / SL; taken.append((t1, ci, ret))
        taken.sort()
        def grow(sel): 
            x = [r for (_, ci, r) in taken if COINS[ci] in sel]; return float(100 * np.prod([1 + r / len(sel) for r in x])) if x else 100.0, len(x), x
        g1, n1, x1 = grow(("HYPE", "SOL")); g2, n2, x2 = grow(("BTC", "ETH"))
        aucs = [a for a, _ in V.get("auc", []) if a is not None]; aucs2 = [b for _, b in V.get("auc", []) if b is not None]
        rr = np.array(x1) if x1 else np.array([0.0])
        out["variants"][vn] = {"growth_hype_sol": g1, "n_hype_sol": n1, "growth_btc_eth": g2, "n_btc_eth": n2,
                               "mean_trade_pct": float(rr.mean() * 100), "trades_per_day": n1 / 2 / max(1, (int(tt.max()) - LL.OOS_START) / 86400_000), "win": float((rr > 0).mean()), "auc_long_or_meta": float(np.mean(aucs)) if aucs else None,
                               "boot_p": S.boot_p_mean_gt0(rr) if len(rr) > 8 else None}
        # per-day series for the reality check (HYPE+SOL)
        T0, T1 = LL.OOS_START, int(tt.max()); nd = (T1 - T0) // 86400_000 + 1; ds = np.zeros(nd)
        for (t1, ci, r) in taken:
            if COINS[ci] in ("HYPE", "SOL") and t1 >= T0: ds[min(nd - 1, (t1 - T0) // 86400_000)] += r / 2
        daily[vn] = ds
    names_v = list(daily); Dm = np.stack([daily[n] for n in names_v], 1)
    rc = S.reality_check(Dm, n_boot=1000, block=5)
    per = Dm.mean(0) / np.maximum(Dm.std(0), 1e-12); kb = int(np.argmax(per)); x = Dm[:, kb]
    sk = float(((x - x.mean()) ** 3).mean() / max(1e-12, x.std() ** 3)); ku = float(((x - x.mean()) ** 4).mean() / max(1e-12, x.std() ** 4))
    out["reality"] = {"n_variants": len(names_v), "reality_check_p": rc, "best": names_v[kb], "best_daily_sharpe": float(per[kb] * math.sqrt(365)),
                      "dsr_best": S.dsr(float(per[kb]), Dm.shape[0], len(names_v), sk, ku, sr_var=float(per.var(ddof=1))), "days": int(Dm.shape[0])}
    for kind in ("gbm", "logit"):
        im = imps[kind] / max(1e-12, imps[kind].sum()); order = np.argsort(-im)[:10]
        out["top_features"][kind] = [{"feature": fn[i], "share": float(im[i])} for i in order]
    ranked = sorted(out["variants"], key=lambda k: -out["variants"][k]["growth_hype_sol"])
    out["top"] = ranked[:10]
    (HERE / "ml_long.json").write_text(json.dumps(out, default=float))
    print(out["params"], out["reality"])
    for k in ranked[:10]:
        v = out["variants"][k]; print(k, round(v["growth_hype_sol"], 1), v["n_hype_sol"], "BTC/ETH", round(v["growth_btc_eth"], 1), v["n_btc_eth"], "win", round(v["win"], 2), "auc", v["auc_long_or_meta"] and round(v["auc_long_or_meta"], 3), "p", v["boot_p"] and round(v["boot_p"], 3))
    print(out["top_features"])
    aucs = [v["auc_long_or_meta"] for v in out["variants"].values() if v["auc_long_or_meta"]]; print("AUC range", min(aucs), max(aucs))


if __name__ == "__main__":
    main()
