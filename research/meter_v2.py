"""Meter v2: the 10 extra inputs of docs/meter-v2-prereg.md, their history, and the single preregistered v2 backtest.

  python -m research.meter_v2 --history    build point-in-time histories (herd positions, flow, liquidations) -> data/wf/meter_v2_hist.npz
  python -m research.meter_v2 --backtest   the preregistered v1 vs v2 backtest -> data/meter_v2_backtest.json
  python -m research.meter_v2 --tf-live    one TimesFM forecast per coin for the current hour -> data/meter_tf_live.json
research/meter.py reads the live inputs from here. Paper / untested, not advice, unless a variant passes the preregistered rule.
"""
from __future__ import annotations
import argparse, asyncio, datetime as dt, json, math, os, subprocess, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from research import meter as M1

COINS = M1.COINS; H = M1.H; M15 = M1.M15; clip = M1.clip; usd = M1.usd
PREREG = "docs/meter-v2-prereg.md"
NAMES = {"ofi_1h": "Order flow, last hour", "liq_flush": "Liquidation flush (fade)", "timesfm_4h": "TimesFM 4h forecast", "funding_z": "Funding crowding z (contrarian)",
         "scalp_trigger": "Herd scalp trigger", "top_ranked": "Top-ranked traders, count", "herd_flow_4h": "Smart-money flow, 4h", "book_imbalance": "Order book depth",
         "premium": "Mark premium vs its day (contrarian)", "liq_magnet": "Liquidation map pull"}
ORDER = list(NAMES)
TESTABLE = {"ofi_1h": "yes", "liq_flush": "yes (no live feed)", "timesfm_4h": "yes", "funding_z": "yes", "scalp_trigger": "yes", "top_ranked": "proxy (point-in-time herd rank)",
            "herd_flow_4h": "proxy (herd position changes)"}
V1_PROXY = {"persistent_size": "proxy (point-in-time herd positions)", "verified_size": "proxy (point-in-time herd positions)",
            "fresh_60m": "proxy (point-in-time herd positions)", "large_60m": "proxy (point-in-time herd positions)"}
HIST = ROOT / "data/wf/meter_v2_hist.npz"; TF_LIVE = ROOT / "data/meter_tf_live.json"
N_TRIALS = 7


# -------------------------------------------------------------------- formulas (shared by live and backtest)
def ofi_input(tb, ts):
    g = tb + ts; return None if g <= 0 else clip(((tb - ts) / g) / 0.25)


def flush_input(ll, ls, ql, qs):
    """ll / ls = USD of long / short positions liquidated in the last hour; ql / qs = their 99th percentile over the previous 7 days."""
    tl = ll >= ql and ll >= 50_000; ts_ = ls >= qs and ls >= 50_000
    if tl and ts_: return 1.0 if ll >= ls else -1.0
    return 1.0 if tl else -1.0 if ts_ else None


def tf_input(r, atr_pct):
    if r is None or atr_pct is None or not np.isfinite(r) or not np.isfinite(atr_pct) or atr_pct <= 0: return None
    return clip(r / (2 * atr_pct))


def funding_z_input(fr: np.ndarray, j: int):
    if j < 743: return None
    cs = np.concatenate([[0.0], np.cumsum(fr[:j + 1])]); f24 = (cs[24:] - cs[:-24]) / 24   # f24[m] = mean of fr[m .. m+23]
    cur = f24[j - 23]; w = f24[j - 23 - 720:j - 23]; sd = w.std(ddof=1)
    return None if sd <= 0 else clip(-((cur - w.mean()) / sd) / 2)


def net_gross_input(net, gross, floor):
    return None if gross < floor else clip(net / gross)


def magnet_input(mark, long_cl, short_cl):
    S = sum(x["ntl"] for x in short_cl if mark < x["px"] <= mark * 1.05); L = sum(x["ntl"] for x in long_cl if mark * 0.95 <= x["px"] < mark)
    return (None if S + L < 1_000_000 else clip((S - L) / (S + L))), S, L


def scalp_dir(trg, i, d):
    return any(not np.isnan(trg[v][d][j]) for v in trg for j in range(max(0, i - 3), i + 1))


def weights_fit(X: dict, fwd: np.ndarray, mask: np.ndarray):
    """Track-record weights on training hours only (docs/meter-v2-prereg.md, v2-TR)."""
    w = {}
    for k, x in X.items():
        m = mask & ~np.isnan(x) & (np.abs(np.nan_to_num(x)) >= 0.1) & ~np.isnan(fwd) & (fwd != 0); n = int(m.sum())
        if n < 200: w[k] = 0.0; continue
        hit = float(np.mean(np.sign(x[m]) == np.sign(fwd[m]))); se = 1.96 * 0.5 / math.sqrt(n / 24)
        w[k] = 2 * (hit - 0.5) if abs(hit - 0.5) >= se else 0.0
    return w


def combine_w(vals: dict, w: dict, hi_vol: bool):
    have = {k: v for k, v in vals.items() if v is not None and w.get(k, 0) != 0}
    den = sum(abs(w[k]) for k in have)
    if not have or den == 0: return 0.0, {}
    m = M1.REGIME_MULT if hi_vol else 1.0; cb = {k: 100 * w[k] * v / den * m for k, v in have.items()}
    return float(sum(cb.values())), cb


# -------------------------------------------------------------------- history
def build_history():
    import duckdb, pandas as pd
    import research.wf_run as W, research.scalp as S
    t0 = time.time(); Mk = W.market(None)
    con = duckdb.connect(str(W.W / "wf.duckdb"), read_only=True); con.execute("set memory_limit='6GB'"); con.execute("set threads=6")
    KA = -16
    df = con.execute(f"""with g as (select m.t, m.a, m.r, m.pers, c.coin, k.k, cast(m.t as bigint) * 96 + k.k - 1 bq
                          from mem m, (values ('HYPE'), ('SOL')) c(coin), range({KA}, 96) k(k))
        select g.t, g.coin, g.r, g.pers, g.k, coalesce(p.pos_last, f.sp0, 0.0) pos from g asof left join posf p on g.a = p.a and g.coin = p.coin and g.bq >= p.b
        left join first_ f on f.a = g.a and f.coin = g.coin""").fetchnumpy(); con.close()
    print("positions read", len(df["t"]), f"{time.time() - t0:.0f}s", flush=True)
    D = W.dn(W.DAY1) - W.dn(W.DAY0) + 1; NK = 96 - KA; TOP = W.TOP
    P = np.full((D, 2, TOP, NK), np.nan, np.float32); PE = np.zeros((D, TOP), bool)
    di = df["t"] - W.dn(W.DAY0); ok = (di >= 0) & (di < D)
    P[di[ok], np.where(df["coin"][ok] == "HYPE", 0, 1), df["r"][ok] - 1, df["k"][ok] - KA] = df["pos"][ok]
    PE[di[ok], df["r"][ok] - 1] = df["pers"][ok]; del df
    FL = pd.concat([pd.read_parquet(p) for p in sorted((W.W / "flow").glob("*.parquet"))]); B = np.load(W.W / "scalp_bias.npz"); out = {}
    for ci, c in enumerate(COINS):
        c15 = Mk[c]["c15"]; b0 = Mk[c]["b0"]; n = len(c15)
        o, h, l, cl = (np.array([x[k] for x in c15], float) for k in "ohlc")
        A = {k: np.full(n, np.nan) for k in ("persistent_size", "verified_size", "fresh_60m", "large_60m", "top_ranked", "herd_flow_4h", "ofi_1h", "liq_flush", "scalp_trigger")}
        for d_ in range(D):
            day = W.dn(W.DAY0) + d_; ks = np.arange(1, 96); idx = day * 96 + ks - 1 - b0
            if idx.min() < 0 or idx.max() >= n: continue
            pr = cl[np.clip(day * 96 + np.arange(KA, 96) - 1 - b0, 0, n - 1)]
            pos = P[d_, ci].astype(np.float64); usdp = pos * pr[None, :]
            usdp = np.where(np.abs(usdp) < W.DUST, np.where(np.isnan(usdp), np.nan, 0.0), usdp); pe = PE[d_]
            col = ks - KA
            for j, (i, cc) in enumerate(zip(idx, col)):
                u = usdp[:, cc]; v = ~np.isnan(u)
                for key, sel in (("persistent_size", v & pe), ("verified_size", v)):
                    lo = u[sel & (u > 0)].sum(); sh = -u[sel & (u < 0)].sum(); x = M1.size_input(lo, sh); A[key][i] = np.nan if x is None else x
                rk = v[:30] & (u[:30] != 0); x = M1.count_input(float(np.mean(u[:30][rk] > 0)) if rk.sum() else None, int(rk.sum())); A["top_ranked"][i] = np.nan if x is None else x
                win = usdp[:, cc - 4:cc + 1]; prev, cur = win[:, :-1], win[:, 1:]; opn = (prev == 0) & (cur != 0) & ~np.isnan(prev) & ~np.isnan(cur)
                ou = np.where(opn, cur, 0.0).ravel(); ou = ou[ou != 0]
                for key, uu in (("fresh_60m", ou), ("large_60m", ou[np.abs(ou) >= 100_000])):
                    g = np.abs(uu).sum(); A[key][i] = clip(uu.sum() / g) if g > 0 else np.nan
                dp = (pos[:, cc] - pos[:, cc - 16]) * pr[cc]; dp = dp[~np.isnan(dp)]; x = net_gross_input(dp.sum(), np.abs(dp).sum(), 50_000); A["herd_flow_4h"][i] = np.nan if x is None else x
        f = FL[FL.coin == c].groupby("b")[["tb", "ts", "ll", "ls"]].sum().reindex(np.arange(b0, b0 + n), fill_value=np.nan)
        have = f["tb"].notna().to_numpy(); f = f.fillna(0.0)
        tb, ts = f["tb"].rolling(4).sum().to_numpy(), f["ts"].rolling(4).sum().to_numpy(); full4 = pd.Series(have.astype(float)).rolling(4).sum().to_numpy() == 4
        Ll, Ls = f["ll"].rolling(4).sum(), f["ls"].rolling(4).sum()
        qL = Ll.shift(1).rolling(672, min_periods=672).quantile(0.99).to_numpy(); qS = Ls.shift(1).rolling(672, min_periods=672).quantile(0.99).to_numpy(); Ll, Ls = Ll.to_numpy(), Ls.to_numpy()
        for i in range(n):
            if full4[i]:
                x = ofi_input(tb[i], ts[i]); A["ofi_1h"][i] = np.nan if x is None else x
                if not np.isnan(qL[i]): x = flush_input(Ll[i], Ls[i], qL[i], qS[i]); A["liq_flush"][i] = np.nan if x is None else x
        trg, _ = S.build_triggers(o, h, l, cl); pp, nvp = B[f"{c}_pp"], B[f"{c}_nvp"]
        for i in range(min(n, len(pp))):
            if nvp[i] < 3 or np.isnan(pp[i]) or not (pp[i] >= 0.70 or pp[i] <= 0.30): continue
            d = 1 if pp[i] >= 0.70 else -1; A["scalp_trigger"][i] = d if scalp_dir(trg, i, d) else np.nan
        out[c] = A; print(c, {k: int(np.sum(~np.isnan(v))) for k, v in A.items()}, f"{time.time() - t0:.0f}s", flush=True)
    np.savez(HIST, **{f"{c}__{k}": v for c in COINS for k, v in out[c].items()})
    print("saved", HIST, f"{time.time() - t0:.0f}s")


# -------------------------------------------------------------------- backtest
V1_KEYS = list(M1.TESTABLE); V2_KEYS = V1_KEYS + list(V1_PROXY) + list(TESTABLE)


def bt_inputs():
    D = M1.backtest_inputs(); Z = np.load(HIST)
    for c in COINS:
        dd = D[c]; dec = dd["dec"]; t = dd["t"]; hc = dd["c"][dec]
        for k in list(V1_PROXY) + ["top_ranked", "herd_flow_4h", "ofi_1h", "liq_flush", "scalp_trigger"]:
            a = Z[f"{c}__{k}"]; x = np.full(len(dec), np.nan); ok = dec < len(a); x[ok] = a[dec[ok]]; dd["X"][k] = x
        tfa = np.load(ROOT / f"data/wf/tf_{c}.npy"); tmap = dict(zip(tfa[:, 0].astype(np.int64).tolist(), tfa[:, 1].tolist()))
        ap = dd["atr1h"] / hc; T = t[dec] + M15
        dd["X"]["timesfm_4h"] = np.array([np.nan if (v := tf_input(tmap.get(int(T_ // H)), ap[n])) is None else v for n, T_ in enumerate(T)])
        ft, fr = dd["ft"], dd["fr"]; fz = np.full(len(dec), np.nan)
        for n, T_ in enumerate(T):
            j = int(np.searchsorted(ft, T_, side="right") - 1); v = funding_z_input(fr, j) if j >= 0 else None; fz[n] = np.nan if v is None else v
        dd["X"]["funding_z"] = fz
    return D


def scores_w(X, hi, keys, wts=None):
    n = len(hi); s = np.zeros(n); k = np.zeros(n, int)
    for i in range(n):
        vals = {key: (None if np.isnan(X[key][i]) else float(X[key][i])) for key in keys}
        w = wts[i] if wts is not None else None
        if w is None and wts is not None: continue
        s[i], cb = (M1.combine(vals, bool(hi[i])) if wts is None else combine_w(vals, w, bool(hi[i]))); k[i] = len(cb)
    return s, k


def _daily(tr, d0ms, nd):
    ser = np.zeros(nd)
    for x in tr:
        di = int((x["t"] - d0ms) // 86_400_000)
        if 0 <= di < nd: ser[di] += x["R"]
    return ser


def backtest():
    import research.wf_run as W, research.fastbt as F
    t0 = time.time(); D = bt_inputs(); day0 = dt.datetime.combine(W.DAY0, dt.time(), dt.timezone.utc); nd = (W.DAY1 - W.DAY0).days + 1
    d0ms = int(day0.timestamp() * 1000); hold_day = int(round(nd * 0.6)); hold_ms = d0ms + hold_day * 86_400_000; end_ms = d0ms + nd * 86_400_000
    for c in COINS:
        T = D[c]["t"][D[c]["dec"]] + M15; m = (T >= d0ms) & (T < end_ms)
        D[c]["dec"] = D[c]["dec"][m]; D[c]["X"] = {k: v[m] for k, v in D[c]["X"].items()}; D[c]["hi"] = D[c]["hi"][m]; D[c]["atr1h"] = D[c]["atr1h"][m]
        cc = D[c]["c"][D[c]["dec"]]; fwd = np.full(len(cc), np.nan); fwd[:-24] = cc[24:] / cc[:-24] - 1; D[c]["fwd"] = fwd; D[c]["T"] = D[c]["t"][D[c]["dec"]] + M15
    # walk-forward weights for v2-TR: one fit per holdout month on hours ending 2 days before the month starts
    months = []; m0 = dt.date(2026, 7, 7)
    while True:
        ms = int(dt.datetime.combine(m0, dt.time(), dt.timezone.utc).timestamp() * 1000)
        if ms >= end_ms: break
        nxt = (m0.replace(day=1) + dt.timedelta(days=32)).replace(day=1); months.append((m0, ms, min(int(dt.datetime.combine(nxt, dt.time(), dt.timezone.utc).timestamp() * 1000), end_ms))); m0 = nxt
    fits = []
    for m0, ms, me in months:
        Xp = {k: np.concatenate([D[c]["X"][k] for c in COINS]) for k in V2_KEYS}; fw = np.concatenate([D[c]["fwd"] for c in COINS])
        mask = np.concatenate([D[c]["T"] < ms - 2 * 86_400_000 for c in COINS])
        fits.append({"month_from": m0.isoformat(), "train_to": dt.datetime.fromtimestamp((ms - 2 * 86_400_000) / 1000, dt.timezone.utc).date().isoformat(),
                     "weights": {k: round(v, 4) for k, v in weights_fit(Xp, fw, mask).items()}, "_ms": ms, "_me": me})
    S = {}
    for c in COINS:
        dd = D[c]; S[("v1", c)] = scores_w(dd["X"], dd["hi"], V1_KEYS); S[("v2eq", c)] = scores_w(dd["X"], dd["hi"], V2_KEYS)
        wts = [None] * len(dd["T"])
        for f in fits:
            for n in np.nonzero((dd["T"] >= f["_ms"]) & (dd["T"] < f["_me"]))[0]: wts[n] = f["weights"]
        S[("v2tr", c)] = scores_w(dd["X"], dd["hi"], V2_KEYS, wts)
    runs = [("v1-30", "v1", 30), ("v1-20", "v1", 20), ("v1-40", "v1", 40), ("v2-EQ-30", "v2eq", 30), ("v2-EQ-20", "v2eq", 20), ("v2-EQ-40", "v2eq", 40), ("v2-TR-30", "v2tr", 30)]
    res, daily, TR = {}, {}, {}
    for name, sc, thr in runs:
        tr = [x for c in COINS for x in M1.run_trades(c, D[c], S[(sc, c)][0], thr)]; tr.sort(key=lambda x: x["t"]); TR[name] = tr
        daily[name] = _daily(tr, d0ms, nd); ho = [x for x in tr if x["t"] >= hold_ms]
        thirds = np.array_split(np.arange(nd), 3)
        res[name] = {"all": M1.summ(tr), "reference": M1.summ([x for x in tr if x["t"] < hold_ms]), "holdout": M1.summ(ho), "by_coin": {c: M1.summ([x for x in tr if x["coin"] == c]) for c in COINS},
                     "thirds_R": [round(float(daily[name][ix].sum()), 2) for ix in thirds]}
    hd = hold_day
    sr = {k: (float(s.mean() / s.std(ddof=1)) if s.std() > 0 else 0.0) for k, s in daily.items()}
    sr["v2-TR-30"] = float(daily["v2-TR-30"][hd:].mean() / daily["v2-TR-30"][hd:].std(ddof=1)) if daily["v2-TR-30"][hd:].std() > 0 else 0.0
    rc = F.reality_check(np.column_stack([daily[k] for k, _, _ in runs]), reps=5000, block=5.0); rc["best_variant"] = runs[rc["best"]][0] if rc.get("best") is not None else None
    rng = np.random.default_rng(17); checks = {}
    for name, sc, thr in (("v1-30", "v1", 30), ("v2-EQ-30", "v2eq", 30), ("v2-TR-30", "v2tr", 30)):
        tr = TR[name]; on_ho = name == "v2-TR-30"; base = [x for x in tr if x["t"] >= hold_ms] if on_ho else tr
        ent = {c: [x["n"] for x in base if x["coin"] == c] for c in COINS}
        ctl = [sum(x["R"] for c in COINS for x in M1.run_trades(c, D[c], S[(sc, c)][0], thr, rng=rng, entries=ent[c])) for _ in range(500)]
        q95 = float(np.percentile(ctl, 95)); tot = float(sum(x["R"] for x in base))
        hoR = [x["R"] for x in tr if x["t"] >= hold_ms]; bp = M1.boot_p(hoR); ser = daily[name][hd:] if on_ho else daily[name]
        d_ = M1.dsr(ser, list(sr.values()))
        crit = {"holdout_expectancy_gt_0": bool(len(hoR) and np.mean(hoR) > 0), "holdout_trades_ge_30": len(hoR) >= 30, "holdout_boot_p_lt_0.05": bp is not None and bp < 0.05,
                "beats_random_direction_p95": tot > q95, "dsr_ge_0.95": d_ is not None and d_ >= 0.95, "reality_check_p_lt_0.05": rc.get("p") is not None and rc["p"] < 0.05}
        checks[name] = {"criteria": crit, "passed_count": int(sum(crit.values())), "passed": all(crit.values()), "holdout_boot_p": None if bp is None else round(bp, 4),
                        "dsr": None if d_ is None else round(d_, 4), "random_direction": {"runs": 500, "on": "holdout entries" if on_ho else "all entries", "total_R": round(tot, 2),
                        "p95_total_R": round(q95, 2), "mean_total_R": round(float(np.mean(ctl)), 2)}}
    info = {}
    for key in V2_KEYS:
        agree = []; cover = []; ag_ho = []
        for c in COINS:
            dd = D[c]; x = dd["X"][key]; fwd = dd["fwd"]; m = (~np.isnan(x)) & (np.abs(np.nan_to_num(x)) >= 0.1) & (~np.isnan(fwd)) & (fwd != 0)
            agree += list(np.sign(x[m]) == np.sign(fwd[m])); ag_ho += list(np.sign(x[m & (dd["T"] >= hold_ms)]) == np.sign(fwd[m & (dd["T"] >= hold_ms)])); cover.append(float(np.mean(~np.isnan(x))))
        nm = M1.NAMES.get(key) or NAMES[key]
        info[key] = {"name": nm, "hit_24h": round(float(np.mean(agree)), 3) if agree else None, "hit_24h_holdout": round(float(np.mean(ag_ho)), 3) if ag_ho else None, "n_hours": len(agree),
                     "coverage": round(float(np.mean(cover)), 3), "history": M1.TESTABLE.get(key) or V1_PROXY.get(key) or TESTABLE[key], "in": "v1 and v2" if key in V1_KEYS else "v2"}
    pick = None
    if checks["v2-TR-30"]["passed"] and (not checks["v2-EQ-30"]["passed"] or (res["v2-TR-30"]["holdout"].get("expectancy_R", -9) > res["v2-EQ-30"]["holdout"].get("expectancy_R", -9))): pick = "v2-TR-30"
    elif checks["v2-EQ-30"]["passed"]: pick = "v2-EQ-30"
    live_v = pick or "v1-30"
    for f in fits: f.pop("_ms"); f.pop("_me")
    out = {"built_at_unix": time.time(), "built_at_ist": M1.ist(time.time() * 1000), "prereg": PREREG, "period": [W.DAY0.isoformat(), W.DAY1.isoformat()], "days": nd,
           "holdout_from": (day0 + dt.timedelta(days=hold_day)).date().isoformat(), "variants": res, "checks": checks, "daily_sharpe": {k: round(v, 4) for k, v in sr.items()},
           "reality_check": rc, "trials": N_TRIALS, "tr_weights": fits, "input_info": info,
           "inputs_tested_v2": [info[k]["name"] for k in V2_KEYS], "inputs_not_testable_v2": [M1.NAMES[k] for k in M1.ORDER if k not in V2_KEYS] + [NAMES[k] for k in ORDER if k not in V2_KEYS],
           "costs": "0.045% taker fee on entry and every exit, slippage 0.03% HYPE / 0.02% SOL each side, funding while open",
           "live_version": live_v,
           "verdict": (f"{pick} passes the preregistered rule and scores the live meter, still as a paper signal until the live scorecard agrees." if pick else
                       "Neither v2 variant passes the preregistered rule, so v1 stays the live score. v2 is shown as an untested shadow reading. No edge is claimed."),
           "seconds": round(time.time() - t0, 1)}
    (ROOT / "data/meter_v2_backtest.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("checks", "reality_check", "live_version", "verdict", "seconds")}, indent=1))
    for k, v in res.items(): print(k, v["all"].get("trades"), v["all"].get("hit_rate"), v["all"].get("expectancy_R"), "| holdout", v["holdout"].get("trades"), v["holdout"].get("hit_rate"), v["holdout"].get("expectancy_R"), v["thirds_R"])


# -------------------------------------------------------------------- live
def _jsonl_tail(p: Path, n=4000):
    if not p.exists(): return []
    out = []
    for x in p.read_text().splitlines()[-n:]:
        try: out.append(json.loads(x))
        except ValueError: continue
    return out


def _last_buckets(rows, coin, now, k):
    """the k most recent completed 15-minute buckets for a coin, or None if any is missing or not covered"""
    last = now // M15 - 1; by = {int(r["b"]): r for r in rows if r.get("coin") == coin}
    sel = [by.get(b) for b in range(last - k + 1, last + 1)]
    if any(r is None or not r.get("covered") for r in sel):
        sel = [by.get(b) for b in range(last - k, last)]           # the newest bucket may not be written yet
        if any(r is None or not r.get("covered") for r in sel): return None
    return sel


def tf_live():
    import torch, timesfm
    from app.hl_client import HyperliquidClient
    from app.rate_limit import WeightBucket
    now = int(time.time() * 1000)
    async def get():
        out = {}
        async with HyperliquidClient() as cl:
            cl.bucket = WeightBucket(capacity=300, refill_per_minute=300)
            for c in COINS: out[c] = await cl.candles(c, "15m", now - 7 * 86_400_000, now)
        return out
    raw = asyncio.run(get()); torch.set_num_threads(4)
    model = timesfm.TimesFM_2p5_200M_torch.from_pretrained("google/timesfm-2.5-200m-pytorch")
    model.compile(timesfm.ForecastConfig(max_context=512, max_horizon=16, normalize_inputs=True, use_continuous_quantile_head=True, force_flip_invariance=True,
                                         infer_is_positive=True, fix_quantile_crossing=True, per_core_batch_size=32))
    res = {}
    for c in COINS:
        rows = sorted({int(x["t"]): x for x in raw[c]}.values(), key=lambda x: x["t"]); rows = [x for x in rows if int(x["t"]) + M15 <= now]
        cl = np.array([float(x["c"]) for x in rows])
        if len(cl) < 512: continue
        p, _ = model.forecast(horizon=16, inputs=[cl[-512:].astype(np.float64)])
        res[c] = {"hour": int((int(rows[-1]["t"]) + M15) // H), "bar_close_ms": int(rows[-1]["t"]) + M15, "r": float(p[0, 15] / cl[-1] - 1)}
    TF_LIVE.write_text(json.dumps({"built_unix": time.time(), "coins": res}, indent=1))


def _tf_value(coin, now):
    d = json.loads(TF_LIVE.read_text()) if TF_LIVE.exists() else {}
    r = (d.get("coins") or {}).get(coin)
    fresh = r is not None and now - r["bar_close_ms"] <= 75 * 60_000
    lock = ROOT / "data/.meter_tf.lock"
    if (r is None or now - r["bar_close_ms"] >= 60 * 60_000) and not (lock.exists() and time.time() - lock.stat().st_mtime < 900):
        try:
            lock.touch(); subprocess.Popen([sys.executable, "-m", "research.meter_v2", "--tf-live"], cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError: pass
    return (r["r"], r["bar_close_ms"]) if fresh else (None, None)


def live_inputs(coin, sn, mk, mkt, now, atr):
    """the 10 v2 inputs, live. mkt = research.meter._market()[coin]; atr = ATR14(1h) at the mark."""
    v, why = {}, {}
    rows = _jsonl_tail(ROOT / "data/ofx_forward/flow.jsonl"); sel = _last_buckets(rows, coin, now, 4)
    if sel:
        tb = sum(r["tb"] for r in sel); ts = sum(r["ts"] for r in sel); v["ofi_1h"] = ofi_input(tb, ts)
        why["ofi_1h"] = f"takers bought {usd(tb)} and sold {usd(ts)} in the last hour"
    else: v["ofi_1h"] = None; why["ofi_1h"] = "the trade-flow collector missed part of the last hour"
    v["liq_flush"] = None; why["liq_flush"] = "no live liquidation feed (backtest only)"
    r, tms = _tf_value(coin, now); v["timesfm_4h"] = tf_input(r, atr / mk) if r is not None else None
    why["timesfm_4h"] = (f"forecast {100 * r:+.2f}% over the next 4h (made {M1.ist(tms)})" if v["timesfm_4h"] is not None else "no forecast for this hour yet (it runs once an hour)")
    f = sorted((int(x["time"]), float(x["fundingRate"])) for x in mkt["fund"]); fr = np.array([x[1] for x in f])
    v["funding_z"] = funding_z_input(fr, len(fr) - 1) if len(fr) else None
    why["funding_z"] = (f"24h average funding is {-2 * v['funding_z']:+.1f} sd from its 30-day norm" + (" (capped)" if abs(v["funding_z"]) >= 1 else "")) if v["funding_z"] is not None else "under 31 days of funding history"
    import research.scalp as S
    t15, h15, l15, c15 = M1._arr(mkt["15m"], now, M15); o15 = np.array([float(x["o"]) for x in sorted({int(x["t"]): x for x in mkt["15m"]}.values(), key=lambda x: x["t"]) if int(x["t"]) + M15 <= now])
    g = (sn["coins"][coin].get("persistent") or {}); pl, nv = g.get("p_long"), g.get("voters") or 0
    if pl is not None and nv >= 3 and (pl >= 0.70 or pl <= 0.30) and len(c15) > 60:
        d = 1 if pl >= 0.70 else -1; trg, _ = S.build_triggers(o15, h15, l15, c15); hit = scalp_dir(trg, len(c15) - 1, d)
        v["scalp_trigger"] = float(d) if hit else None
        why["scalp_trigger"] = f"persistent traders {100 * pl:.0f}% long; " + ("a 15-minute scalp trigger fired their way in the last hour" if hit else "no scalp trigger their way in the last hour")
    else: v["scalp_trigger"] = None; why["scalp_trigger"] = "persistent traders are not 70% on one side"
    tp = json.loads((ROOT / "data/trader_pnl.json").read_text()) if (ROOT / "data/trader_pnl.json").exists() else {}
    st = json.loads((ROOT / "data/fastbt_cache/signals_state.json").read_text()) if (ROOT / "data/fastbt_cache/signals_state.json").exists() else {}
    top = sorted([w for w in tp.get("wallets", []) if w.get("score") is not None], key=lambda w: -w["score"])[:30]
    pos = st.get("pos") or {}; idx = {(a[:6], a[-4:]): p for a, p in pos.items()}
    held = [idx[(w["a"][:6], w["a"][-4:])].get(coin, 0.0) for w in top if (w["a"][:6], w["a"][-4:]) in idx]; held = [x for x in held if abs(x) >= 100]
    nl = sum(1 for x in held if x > 0); v["top_ranked"] = M1.count_input(nl / len(held) if held else None, len(held))
    why["top_ranked"] = f"{nl} long / {len(held) - nl} short among the 30 best-scored traders who hold {coin}" if v["top_ranked"] is not None else "fewer than 3 of the 30 best-scored traders hold it"
    rows = _jsonl_tail(ROOT / "data/feat_forward/flow.jsonl"); sel = _last_buckets(rows, coin, now, 16)
    if sel:
        b_ = sum(r["vb"] + r["pb"] for r in sel); s_ = sum(r["vs"] + r["ps"] for r in sel); v["herd_flow_4h"] = net_gross_input(b_ - s_, b_ + s_, 50_000)
        why["herd_flow_4h"] = f"tracked traders bought {usd(b_)} and sold {usd(s_)} in 4h" + ("" if v["herd_flow_4h"] is not None else " (under $50k)")
    else: v["herd_flow_4h"] = None; why["herd_flow_4h"] = "the wallet-flow collector missed part of the last 4h"
    snaps = [r for r in _jsonl_tail(ROOT / "data/feat_forward/snap.jsonl", 6000) if r.get("coin") == coin]
    last = snaps[-1] if snaps else None
    if last and now - last["t"] <= 10 * 60_000 and (last.get("bid_usd") or 0) + (last.get("ask_usd") or 0) > 0:
        b_, a_ = last["bid_usd"], last["ask_usd"]; v["book_imbalance"] = clip(((b_ - a_) / (b_ + a_)) / 0.5)
        why["book_imbalance"] = f"{usd(b_)} of bids vs {usd(a_)} of asks within 0.3%"
    else: v["book_imbalance"] = None; why["book_imbalance"] = "no fresh order-book snapshot"
    prev = [r["premium"] for r in snaps if last and last["t"] - 24 * H <= r["t"] < last["t"] and r.get("premium") is not None]
    if last and now - last["t"] <= 10 * 60_000 and last.get("premium") is not None and prev and last["t"] - min(r["t"] for r in snaps if r["t"] >= last["t"] - 24 * H) >= 12 * H:
        med = float(np.median(prev)); v["premium"] = clip(-(last["premium"] - med) / 0.0005)
        why["premium"] = f"premium {100 * last['premium']:+.3f}% vs a 24h median of {100 * med:+.3f}%"
    else: v["premium"] = None; why["premium"] = "under 12h of premium snapshots"
    lq = json.loads((ROOT / "data/liquidity.json").read_text()) if (ROOT / "data/liquidity.json").exists() else {}
    lm = ((lq.get("coins") or {}).get(coin) or {}).get("liq_map") or {}
    if lm and now - int(lq.get("updated_ms") or 0) <= 30 * 60_000:
        x, S_, L_ = magnet_input(mk, lm.get("long", []), lm.get("short", [])); v["liq_magnet"] = x
        why["liq_magnet"] = f"{usd(S_)} of short liquidations within 5% above vs {usd(L_)} of long liquidations within 5% below" + ("" if x is not None else " (under $1M)")
    else: v["liq_magnet"] = None; why["liq_magnet"] = "liquidation map is older than 30 minutes"
    return v, why


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--history", action="store_true"); ap.add_argument("--backtest", action="store_true"); ap.add_argument("--tf-live", action="store_true")
    a = ap.parse_args()
    if a.history: build_history()
    elif a.backtest: backtest()
    elif a.tf_live: tf_live()
