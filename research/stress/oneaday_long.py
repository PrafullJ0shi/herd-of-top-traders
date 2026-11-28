"""The hunt for a real edge under the hard rule: AT MOST ONE trade per UTC day per coin, or none.
All the history there is (HYPE since Dec 2024, SOL since Aug 2024, BTC and ETH as cross-checks), 4h bars, real funding, fees and slippage,
stop and target barriers with a 24 to 48 hour time limit, 2% of equity risked per trade, notional capped at 3x.
Families not tried before in this form: volatility-squeeze breakout, prior-day high/low sweep reversal, big-bar continuation and reversal,
RSI extremes, funding-extreme fade (the lead, without the herd) and funding-extreme fade gated by trend. Every variant is counted.
Selection is walk-forward only: expanding window, 60-day blocks, pick the best training Sharpe, trade the next block.
Writes research/stress/oneaday_long.json."""
from __future__ import annotations
import itertools, json, math, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "research" / "long")); sys.path.insert(0, str(ROOT / "research" / "edge")); sys.path.insert(0, str(ROOT))
import long_lab as LL
import stats as S
from app.bars import atr
from stress_herd import rc_student

H4 = LL.H4
FEE = 0.00045
SLIP = LL.SLIP
RISK, NTL_CAP = 0.02, 3.0
BLOCK = 60 * 6; MIN_TRAIN = 150 * 6; BARS_Y = 6 * 365


def prep(coin):
    d = LL.load(coin)
    bars = {k: d[k] for k in ("t", "o", "h", "l", "c")}
    d["atr"] = atr(bars)
    t = d["t"]; day = t // 86_400_000
    d["day"] = day
    ph = np.full(len(t), np.nan); pl = np.full(len(t), np.nan)
    for i in range(len(t)):
        m = day == day[i] - 1
        if m.any(): ph[i], pl[i] = d["h"][m].max(), d["l"][m].min()
    d["pdh"], d["pdl"] = ph, pl
    c = d["c"]; n = len(c)
    sd = np.full(n, np.nan); bw = np.full(n, np.nan)
    for i in range(20, n):
        w = c[i - 19:i + 1]; bw[i] = 4 * w.std() / w.mean()
    bwp = np.full(n, np.nan)
    for i in range(110, n):
        h = bw[i - 90:i]; bwp[i] = (h < bw[i]).mean()
    d["bwp"] = bwp
    d["don_hi"] = np.array([d["h"][max(0, i - 20):i].max() if i > 20 else np.nan for i in range(n)])
    d["don_lo"] = np.array([d["l"][max(0, i - 20):i].min() if i > 20 else np.nan for i in range(n)])
    d["rsi"] = LL.rsi(c, 14)
    d["bar_atr"] = np.where(d["atr"] > 0, (c - d["o"]) / d["atr"], np.nan)
    e20, e60 = LL.ema(c, 20), LL.ema(c, 60); d["trend"] = np.where(e20 > e60, 1, -1)
    return d


def signals(d, fam, p):
    n = len(d["c"]); s = np.zeros(n, int); c = d["c"]
    if fam == "squeeze":
        thr, = p
        ok = d["bwp"] < thr
        s = np.where(ok & (c > d["don_hi"]), 1, np.where(ok & (c < d["don_lo"]), -1, 0))
    elif fam == "sweep":
        thr, = p                                         # sweep prior-day extreme by thr ATR and close back inside: fade it
        s = np.where((d["h"] > d["pdh"] + thr * d["atr"]) & (c < d["pdh"]), -1, np.where((d["l"] < d["pdl"] - thr * d["atr"]) & (c > d["pdl"]), 1, 0))
    elif fam in ("bigbar_cont", "bigbar_rev"):
        k, = p; sg = np.where(np.abs(d["bar_atr"]) >= k, np.sign(d["bar_atr"]), 0).astype(int)
        s = sg if fam == "bigbar_cont" else -sg
    elif fam == "rsi":
        lo, = p; s = np.where(d["rsi"] <= lo, 1, np.where(d["rsi"] >= 100 - lo, -1, 0))
    elif fam in ("fundfade", "fundfade_trend", "fundfade_chop"):
        thr, = p; z = np.nan_to_num(d["fz"]); e = np.where(z >= thr, -1, np.where(z <= -thr, 1, 0))
        if fam == "fundfade_trend": e = np.where(e == d["trend"], e, 0)      # fade only in the direction of the trend
        if fam == "fundfade_chop": e = np.where(np.nan_to_num(d["er"], nan=1) < 0.30, e, 0)
        s = e
    return np.nan_to_num(s).astype(int)


def simulate(d, coin, sig, stop, tp, hold, fee=1.0, slip=1.0):
    """At most one trade a UTC day: the first signal bar of the day that finds us flat. Entry at the next open."""
    n = len(d["c"]); r = np.zeros(n); trades = []
    used_day = {}; free = 0
    for i in range(n - 2):
        if sig[i] == 0 or i + 1 < free or np.isnan(d["atr"][i]): continue
        if used_day.get(int(d["day"][i + 1]), 0) >= 1: continue
        s = int(sig[i]); a = d["atr"][i]; e0 = d["o"][i + 1]; sl_frac = stop * a / e0
        if sl_frac <= 0 or sl_frac > 0.5: continue
        ntl = min(NTL_CAP, RISK / sl_frac); entry = e0 * (1 + s * SLIP[coin] * slip)
        sl = entry * (1 - s * sl_frac); tpx = entry * (1 + s * tp * sl_frac)
        ex = None; j = i + 1
        for j in range(i + 1, min(n, i + 1 + hold)):
            lo, hi = d["l"][j], d["h"][j]
            if (s > 0 and lo <= sl) or (s < 0 and hi >= sl): ex = sl; why = "sl"; break
            if (s > 0 and hi >= tpx) or (s < 0 and lo <= tpx): ex = tpx; why = "tp"; break
        else:
            j = min(n, i + 1 + hold) - 1; ex = d["c"][j]; why = "time"
        ex_adj = ex * (1 - s * SLIP[coin] * slip)
        fund = d["fund"][i + 1:j + 1].sum()
        pnl = ntl * (s * (ex_adj - entry) / entry) - ntl * 2 * FEE * fee - ntl * s * fund
        r[j] += pnl; trades.append((i + 1, j, pnl, why)); used_day[int(d["day"][i + 1])] = 1; free = j + 1
    return r, trades


def sharpe_days(r, t):
    day = (t // 86_400_000); u, inv = np.unique(day, return_inverse=True); dd = np.bincount(inv, weights=r)
    return float(dd.mean() / dd.std() * math.sqrt(365)) if dd.std() > 0 else 0.0, dd


def main():
    D = {c: prep(c) for c in ("HYPE", "SOL", "BTC", "ETH")}
    for c, d in D.items():
        # funding z-score only exists for coins with funding history; BTC/ETH loaded the same way
        pass
    G = []
    for st, tp, hold in itertools.product((1.5, 2.5), (2.0, 3.0), (6, 12)):
        for fam, params in (("squeeze", [(0.15,), (0.30,)]), ("sweep", [(0.0,), (0.5,)]), ("bigbar_cont", [(1.5,), (2.5,)]), ("bigbar_rev", [(1.5,), (2.5,)]),
                            ("rsi", [(25,), (30,)]), ("fundfade", [(1.5,), (2.0,)]), ("fundfade_trend", [(1.5,), (2.0,)]), ("fundfade_chop", [(1.5,), (2.0,)])):
            for p in params: G.append((fam, p, st, tp, hold))
    names = [f"{f}{p}|sl{s}|tp{t}|h{h * 4}h" for f, p, s, t, h in G]
    R = {c: {} for c in D}; TR = {}
    for (f, p, st, tp, h), nm in zip(G, names):
        for c in D:
            sg = signals(D[c], f, p); r, tr = simulate(D[c], c, sg, st, tp, h); R[c][nm] = r; TR[(c, nm)] = tr
    # pooled HYPE+SOL series aligned on the common calendar (last L 4h bars)
    L = min(len(R["HYPE"][names[0]]), len(R["SOL"][names[0]])); tH = D["HYPE"]["t"][-L:]
    M = np.array([0.5 * R["HYPE"][nm][-L:] + 0.5 * R["SOL"][nm][-L:] for nm in names]).T
    oos0 = int(np.searchsorted(tH, LL.OOS_START))
    tbl = []
    for k, nm in enumerate(names):
        sh_all, _ = sharpe_days(M[:, k], tH); sh_tr, _ = sharpe_days(M[:oos0, k], tH[:oos0]); sh_te, _ = sharpe_days(M[oos0:, k], tH[oos0:])
        nt = len(TR[("HYPE", nm)]) + len(TR[("SOL", nm)])
        tbl.append({"name": nm, "family": G[k][0], "sharpe_all": sh_all, "sharpe_train": sh_tr, "sharpe_test": sh_te, "trades": nt, "growth_all": float(100 * np.prod(1 + M[:, k])),
                    "growth_test": float(100 * np.prod(1 + M[oos0:, k])), "win": float(np.mean([x[2] > 0 for c in ("HYPE", "SOL") for x in TR[(c, nm)]])) if nt else None,
                    "tpd": nt / (L / 6) / 2})
    # walk forward: expanding, 60-day blocks
    chain, picks, pick_ret = 1.0, [], []
    start = MIN_TRAIN
    rng = np.random.default_rng(3); rand_chain = []
    for a in range(start, L - 6, BLOCK):
        b = min(L, a + BLOCK)
        trs = [sharpe_days(M[:a, k], tH[:a])[0] if sum(1 for _ in TR[("HYPE", names[k])]) >= 20 else -9 for k in range(len(names))]
        k = int(np.argmax(trs)); picks.append({"block_start_ms": int(tH[a]), "pick": names[k], "train_sharpe": trs[k]})
        seg = M[a:b, k]; pick_ret.append(seg); chain *= float(np.prod(1 + seg))
    pr = np.concatenate(pick_ret) if pick_ret else np.zeros(1)
    for _ in range(500):
        g = 1.0
        for a in range(start, L - 6, BLOCK):
            b = min(L, a + BLOCK); k = int(rng.integers(len(names))); g *= float(np.prod(1 + M[a:b, k]))
        rand_chain.append(g * 100)
    # reality check on the whole pooled set (daily series), studentised and raw, plus DSR of the best by Sharpe
    u, inv = np.unique(tH // 86_400_000, return_inverse=True)
    Dd = np.array([np.bincount(inv, weights=M[:, k]) for k in range(M.shape[1])]).T
    rc_raw, rc_st = S.reality_check(Dd, n_boot=1000), rc_student(Dd, n_boot=1000)
    sh = np.array([Dd[:, k].mean() / Dd[:, k].std() if Dd[:, k].std() > 0 else 0 for k in range(Dd.shape[1])]); ib = int(np.argmax(sh)); x = Dd[:, ib]
    sk = float(((x - x.mean()) ** 3).mean() / max(1e-12, x.std() ** 3)); ku = float(((x - x.mean()) ** 4).mean() / max(1e-12, x.std() ** 4))
    dsr = S.dsr(float(sh[ib]), Dd.shape[0], Dd.shape[1], sk, ku, sr_var=float(sh.var(ddof=1)))
    best = tbl[ib]
    # best-by-training-Sharpe candidate: judged on the test period, costs doubled, and on BTC/ETH
    cand = max(tbl, key=lambda r: r["sharpe_train"] if r["trades"] >= 40 else -9)
    k = names.index(cand["name"]); G_ = G[k]
    cx = {}
    for fee, slip in ((1, 1), (2, 1), (2, 3)):
        rr = []
        for c in ("HYPE", "SOL"):
            r, _ = simulate(D[c], c, signals(D[c], G_[0], G_[1]), G_[2], G_[3], G_[4], fee, slip); rr.append(r[-L:])
        pooled = 0.5 * rr[0] + 0.5 * rr[1]; cx[f"fee{fee}_slip{slip}"] = {"growth_all": float(100 * np.prod(1 + pooled)), "growth_test": float(100 * np.prod(1 + pooled[oos0:])), "sharpe_test": sharpe_days(pooled[oos0:], tH[oos0:])[0]}
    xc = {}
    for c in ("BTC", "ETH"):
        r, tr = simulate(D[c], c, signals(D[c], G_[0], G_[1]), G_[2], G_[3], G_[4]); xc[c] = {"growth": float(100 * np.prod(1 + r)), "trades": len(tr), "sharpe": sharpe_days(r, D[c]["t"])[0]}
    # by family: best test Sharpe and median
    fam = {}
    for f in sorted({r["family"] for r in tbl}):
        rows = [r for r in tbl if r["family"] == f]
        fam[f] = {"n": len(rows), "median_sharpe_all": float(np.median([r["sharpe_all"] for r in rows])), "best_sharpe_all": max(r["sharpe_all"] for r in rows), "median_sharpe_test": float(np.median([r["sharpe_test"] for r in rows])),
                  "share_positive_test": float(np.mean([r["sharpe_test"] > 0 for r in rows])), "trades_median": float(np.median([r["trades"] for r in rows]))}
    out = {"n_variants": len(names), "days": float(L / 6), "oos_from_ms": LL.OOS_START, "table": tbl, "families": fam, "walk_forward": {"blocks": len(picks), "picks": picks, "growth": float(chain * 100), "random_pick_median": float(np.median(rand_chain)),
           "random_p05": float(np.percentile(rand_chain, 5)), "random_p95": float(np.percentile(rand_chain, 95)), "share_random_ge_pick": float(np.mean(np.array(rand_chain) >= chain * 100))},
           "reality": {"p_raw": rc_raw, "p_studentised": rc_st, "dsr_best": dsr, "best_by_sharpe": best["name"], "best_sharpe": float(sh[ib])},
           "candidate_by_training": {**cand, "costs": cx, "btc_eth": xc}}
    (HERE / "oneaday_long.json").write_text(json.dumps(out, indent=1, default=float))
    print("variants", len(names), "days", L / 6, "WF growth", round(chain * 100, 1), "rand median", round(float(np.median(rand_chain)), 1), "p05/95", round(float(np.percentile(rand_chain, 5)), 1), round(float(np.percentile(rand_chain, 95)), 1))
    print("RC", rc_raw, rc_st, "dsr", dsr, "best", best["name"], round(best["sharpe_all"], 2), "train", round(best["sharpe_train"], 2), "test", round(best["sharpe_test"], 2))
    for f, v in fam.items(): print(f, {k: round(x, 2) for k, x in v.items()})
    print("candidate", cand["name"], round(cand["sharpe_train"], 2), round(cand["sharpe_test"], 2), cand["trades"], cx, xc)


if __name__ == "__main__":
    main()
