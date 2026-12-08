"""Meter: one BUY / SELL / NEUTRAL reading per coin from every input we have. Rules are frozen in docs/meter-prereg.md.

  python -m research.meter              live reading -> data/meter.json and site/data/meter.json, plus the live scorecard (data/meter_log.json)
  python -m research.meter --backtest   the preregistered backtest on the inputs that have history -> data/meter_backtest.json
Paper / untested, not advice, unless the backtest passes the preregistered rule.
"""
from __future__ import annotations
import argparse, asyncio, datetime as dt, json, math, re, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))

COINS = ("HYPE", "SOL"); H = 3_600_000; M15 = 900_000; IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
BUY, SELL = 30.0, -30.0; REGIME_PCT, REGIME_MULT = 0.80, 0.75
FEE_T = 0.00045; SLIP = {"HYPE": 0.0003, "SOL": 0.0002}; HOLD_BARS = 192; COOLDOWN_BARS = 16
MAXLEV = {"HYPE": 10.0, "SOL": 20.0}
LABEL_UNTESTED = "paper / untested, not advice"
PREREG = "docs/meter-prereg.md"
NAMES = {
    "persistent_count": "Persistent traders, count", "persistent_size": "Persistent traders, size", "verified_count": "Verified traders, count",
    "verified_size": "Verified traders, size", "live_count": "Live herd, count", "live_size": "Live herd, size", "fresh_60m": "Fresh entries, last 60 min",
    "large_60m": "Entries of $100k+, last 60 min", "herd_pnl": "Herd entry vs mark", "stop_cluster": "Stop cluster near the mark", "funding": "Funding (contrarian)",
    "oi_flow": "Open interest flow", "liq_skew": "Liquidation skew (contrarian)", "trend_1h": "Trend 1h", "trend_4h": "Trend 4h", "public_wallets": "Named public wallets"}
ORDER = list(NAMES)
TESTABLE = {"persistent_count": "yes", "verified_count": "proxy (all tracked top wallets)", "funding": "yes", "oi_flow": "yes, to 31 Jul 2026", "liq_skew": "yes (no live feed)",
            "trend_1h": "yes", "trend_4h": "yes"}


def clip(x, a=-1.0, b=1.0): return float(min(max(x, a), b))
def ist(ms): return dt.datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b, %H:%M IST")
def px(x): return f"{x:,.2f}" if abs(x) >= 10 else f"{x:.3f}"
def usd(x):
    a = abs(x); return f"${a / 1e6:.2f}M" if a >= 1e6 else f"${a / 1e3:.0f}k" if a >= 1e3 else f"${a:.0f}"


# -------------------------------------------------------------------- the formulas (shared by live and backtest)
def count_input(p_long, voters):
    return None if p_long is None or (voters or 0) < 3 else clip(2 * p_long - 1)


def size_input(long_usd, short_usd):
    g = (long_usd or 0) + (short_usd or 0); return None if g < 50_000 else clip(((long_usd or 0) - (short_usd or 0)) / g)


def funding_input(fr: np.ndarray, j: int):
    """fr = hourly funding records; j = index of the latest one. Contrarian: high percentile -> short."""
    if j < 168: return None
    w = fr[j - 168:j]; cur = fr[j]; pct = (np.sum(w < cur) + 0.5 * np.sum(w == cur)) / 168.0
    return clip(-(2 * pct - 1))


def oi_input(oi_now, oi_prev, ret24):
    if not oi_now or not oi_prev or oi_prev <= 0 or ret24 is None or ret24 == 0: return None
    return clip(math.copysign(1.0, ret24) * clip((oi_now / oi_prev - 1) / 0.05))


def liq_input(long_liq, short_liq):
    t = long_liq + short_liq; return None if t < 100_000 else clip((long_liq - short_liq) / t)


def ema(x, span):
    a = 2 / (span + 1); out = np.empty(len(x)); out[0] = x[0]
    for i in range(1, len(x)): out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def atr14(h, l, c):
    pc = np.concatenate([[c[0]], c[:-1]]); tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    a = np.full(len(c), np.nan); cs = np.cumsum(tr)
    if len(c) > 14: a[13:] = (cs[13:] - np.concatenate([[0], cs[:-14]])) / 14
    return a


def trend_series(h, l, c):
    e20, e50, a = ema(c, 20), ema(c, 50), atr14(h, l, c); out = np.full(len(c), np.nan)
    ok = (np.arange(len(c)) >= 60) & (np.nan_to_num(a) > 0); out[ok] = np.clip((e20[ok] - e50[ok]) / a[ok] / 2, -1, 1); return out, a


def regime_high(atr_pct: np.ndarray, i: int):
    w = atr_pct[max(0, i - 720):i]; w = w[~np.isnan(w)]
    return bool(len(w) >= 200 and atr_pct[i] > np.percentile(w, 100 * REGIME_PCT))


def combine(vals: dict, hi_vol: bool):
    have = {k: v for k, v in vals.items() if v is not None}
    if not have: return 0.0, {}
    m = REGIME_MULT if hi_vol else 1.0; n = len(have)
    contrib = {k: 100 * v / n * m for k, v in have.items()}
    return float(sum(contrib.values())), contrib


def label(score): return "BUY" if score >= BUY else "SELL" if score <= SELL else "NEUTRAL"


def stop_frac(coin, atr, price):
    liq = 1 / 10 - 1 / (2 * MAXLEV[coin]); return min(3 * atr / price, 0.6 * liq)


# -------------------------------------------------------------------- trade simulation (same for backtest and the live scorecard)
def sim(coin, d, entry_mid, sd_frac, t, h, l, c, i0, ft, fr, hold=HOLD_BARS):
    """Enter at entry_mid (+slippage) at the close of bar i0. Stop checked first in every bar (conservative). R after fees, slippage and funding."""
    slip = SLIP[coin]; e = entry_mid * (1 + d * slip); sd = sd_frac * e; stop = e - d * sd; tp1 = e + d * 2 * sd; tp2 = e + d * 4 * sd
    legs = []; stage = 0; cur_stop = stop; end = min(i0 + hold, len(c) - 1); exit_k = None
    for k in range(i0 + 1, end + 1):
        if (d > 0 and l[k] <= cur_stop) or (d < 0 and h[k] >= cur_stop):
            legs.append((1.0 if stage == 0 else 0.5, cur_stop, k, "stop" if stage == 0 else "entry")); exit_k = k; break
        if stage == 0 and ((d > 0 and h[k] >= tp1) or (d < 0 and l[k] <= tp1)):
            legs.append((0.5, tp1, k, "tp1")); stage = 1; cur_stop = e
            if (d > 0 and h[k] >= tp2) or (d < 0 and l[k] <= tp2): legs.append((0.5, tp2, k, "tp2")); exit_k = k; break
            continue
        if stage == 1 and ((d > 0 and h[k] >= tp2) or (d < 0 and l[k] <= tp2)): legs.append((0.5, tp2, k, "tp2")); exit_k = k; break
    if exit_k is None:
        if i0 + hold > len(c) - 1: return {"complete": False, "stage": stage}
        legs.append((1.0 if stage == 0 else 0.5, c[end], end, "time")); exit_k = end
    ret = -FEE_T; fund = 0.0; t0 = t[i0] + M15
    for frac, p, k, kind in legs:
        xp = p * (1 - d * slip); ret += frac * (d * (xp - e) / e - FEE_T)
        j0, j1 = np.searchsorted(ft, t0, side="right"), np.searchsorted(ft, t[k] + M15, side="right"); fund += frac * d * float(np.sum(fr[j0:j1]))
    ret -= fund
    return {"complete": True, "R": float(ret / sd_frac), "ret": float(ret), "exit": legs[-1][3], "tp1": stage >= 1, "exit_k": int(exit_k),
            "entry": float(e), "stop": float(stop), "tp1_px": float(tp1), "tp2_px": float(tp2), "funding": float(fund)}


# -------------------------------------------------------------------- backtest
def _liq_hourly():
    import duckdb
    cache = ROOT / "data/wf/meter_liq.parquet"
    if cache.exists(): return duckdb.sql(f"select * from read_parquet('{cache}')").df()
    g = str(ROOT / "data/research_sources/raw/liq/liquidations/*.parquet")
    df = duckdb.sql(f"""select coin, cast(epoch(timestamp) * 1000 as bigint) // {H} as hr,
        sum(case when direction = 'Close Long' then cast(price as double) * cast(size as double) else 0 end) long_liq,
        sum(case when direction = 'Close Short' then cast(price as double) * cast(size as double) else 0 end) short_liq
        from read_parquet('{g}') where coin in ('HYPE', 'SOL') and is_liquidation and (dex is null or dex = 'hyperliquid') group by 1, 2 order by 1, 2""").df()
    df.to_parquet(cache); return df


def _oi_series(coin):
    import duckdb
    g = str(ROOT / "data/research_sources/raw/oi_*.parquet")
    r = duckdb.sql(f"""select cast(epoch(timestamp) * 1000 as bigint) t, open_interest oi from read_parquet('{g}') where coin = '{coin}'
        and (dex is null or dex = '' or dex = 'hyperliquid') and open_interest > 0 order by 1""").fetchnumpy()
    return r["t"].astype(np.int64), r["oi"].astype(float)


def backtest_inputs():
    """Point-in-time testable inputs on every hourly decision bar (the close of each hour)."""
    import research.wf_run as W
    M = W.market(None); B = np.load(W.W / "scalp_bias.npz"); LQ = _liq_hourly(); out = {}
    for coin in COINS:
        c15 = M[coin]["c15"]; t = np.array([x["t"] for x in c15], np.int64); o, h, l, c = (np.array([x[k] for x in c15], float) for k in "ohlc")
        f = np.array(M[coin]["fund"]); ft, fr = f[:, 0].astype(np.int64), f[:, 1]
        dec = np.nonzero(((t + M15) % H) == 0)[0]; dec = dec[dec >= 3]
        hh = np.array([h[i - 3:i + 1].max() for i in dec]); hl = np.array([l[i - 3:i + 1].min() for i in dec]); hc = c[dec]
        tr1, a1 = trend_series(hh, hl, hc); atr_pct = a1 / hc
        q = np.nonzero(((t + M15) % (4 * H)) == 0)[0]; q = q[q >= 15]
        qh = np.array([h[i - 15:i + 1].max() for i in q]); ql = np.array([l[i - 15:i + 1].min() for i in q]); tr4, _ = trend_series(qh, ql, c[q])
        q_idx = np.searchsorted(q, dec, side="right") - 1
        oit, oiv = _oi_series(coin); lq = LQ[LQ.coin == coin]; lq_h = dict(zip(lq.hr.astype(int), zip(lq.long_liq, lq.short_liq))); lq_lo, lq_hi = (min(lq_h), max(lq_h)) if lq_h else (0, 0)
        pp, nvp, pa, nva = (B[f"{coin}_{k}"] for k in ("pp", "nvp", "pa", "nva"))
        X = {k: np.full(len(dec), np.nan) for k in ("persistent_count", "verified_count", "funding", "oi_flow", "liq_skew", "trend_1h", "trend_4h")}
        hi = np.zeros(len(dec), bool)
        for n_, i in enumerate(dec):
            T = int(t[i] + M15)
            if i < len(pp):
                v = count_input(None if np.isnan(pp[i]) else float(pp[i]), int(nvp[i])); X["persistent_count"][n_] = np.nan if v is None else v
                v = count_input(None if np.isnan(pa[i]) else float(pa[i]), int(nva[i])); X["verified_count"][n_] = np.nan if v is None else v
            j = int(np.searchsorted(ft, T, side="right") - 1); v = funding_input(fr, j) if j >= 0 else None; X["funding"][n_] = np.nan if v is None else v
            a_ = int(np.searchsorted(oit, T, side="right") - 1); b_ = int(np.searchsorted(oit, T - 24 * H, side="right") - 1)
            if a_ >= 0 and b_ >= 0 and T - oit[a_] <= 2 * H and T - 24 * H - oit[b_] <= 2 * H and i >= 96:
                v = oi_input(oiv[a_], oiv[b_], c[i] / c[i - 96] - 1); X["oi_flow"][n_] = np.nan if v is None else v
            hr0 = T // H
            if lq_lo <= hr0 - 24 and hr0 - 1 <= lq_hi:
                ll = sum(lq_h.get(x, (0, 0))[0] for x in range(hr0 - 24, hr0)); sl = sum(lq_h.get(x, (0, 0))[1] for x in range(hr0 - 24, hr0))
                v = liq_input(ll, sl); X["liq_skew"][n_] = np.nan if v is None else v
            X["trend_1h"][n_] = tr1[n_]; X["trend_4h"][n_] = tr4[q_idx[n_]] if q_idx[n_] >= 0 else np.nan
            hi[n_] = regime_high(atr_pct, n_) if not np.isnan(atr_pct[n_]) else False
        out[coin] = {"t": t, "h": h, "l": l, "c": c, "ft": ft, "fr": fr, "dec": dec, "X": X, "hi": hi, "atr1h": a1}
    return out


def scores_from(X, hi):
    n = len(hi); s = np.zeros(n); k = np.zeros(n, int)
    for i in range(n):
        vals = {key: (None if np.isnan(X[key][i]) else float(X[key][i])) for key in X}; s[i], cb = combine(vals, bool(hi[i])); k[i] = len(cb)
    return s, k


def run_trades(coin, D, s, thr, rng=None, entries=None):
    t, h, l, c, ft, fr, dec, a1 = D["t"], D["h"], D["l"], D["c"], D["ft"], D["fr"], D["dec"], D["atr1h"]; trades = []; free_at = -1
    it = entries if entries is not None else range(len(dec))
    for n_ in it:
        i = dec[n_]
        if entries is None:
            if i <= free_at or abs(s[n_]) < thr or np.isnan(a1[n_]): continue
            d = 1 if s[n_] > 0 else -1
        else:
            d = int(rng.choice([-1, 1]))
        r = sim(coin, d, c[i], stop_frac(coin, a1[n_], c[i]), t, h, l, c, i, ft, fr)
        if not r["complete"]: continue
        r.update({"n": int(n_), "d": d, "t": int(t[i] + M15), "score": float(s[n_]), "coin": coin}); trades.append(r); free_at = r["exit_k"] + COOLDOWN_BARS
    return trades


def boot_p(x, reps=10000, seed=5):
    x = np.asarray(x, float)
    if len(x) < 5: return None
    rng = np.random.default_rng(seed); m = x.mean(); xc = x - m; b = xc[rng.integers(0, len(x), (reps, len(x)))].mean(1); return float(np.mean(b >= m))


def dsr(daily, sr_trials):
    from scipy.stats import norm, skew, kurtosis
    x = np.asarray(daily, float); T = len(x)
    if T < 30 or x.std() == 0: return None
    sr = x.mean() / x.std(ddof=1); g3 = skew(x); g4 = kurtosis(x, fisher=False); N = len(sr_trials); v = np.var(sr_trials, ddof=1) if N > 1 else 0.0
    em = 0.5772156649; sr0 = math.sqrt(max(v, 1e-12)) * ((1 - em) * norm.ppf(1 - 1 / N) + em * norm.ppf(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1 - g3 * sr + (g4 - 1) / 4 * sr * sr, 1e-12)); return float(norm.cdf((sr - sr0) * math.sqrt(T - 1) / den))


def summ(tr):
    R = np.array([x["R"] for x in tr]) if tr else np.array([])
    if not len(R): return {"trades": 0}
    return {"trades": int(len(R)), "hit_rate": round(float(np.mean(R > 0)), 3), "tp1_rate": round(float(np.mean([x["tp1"] for x in tr])), 3),
            "expectancy_R": round(float(R.mean()), 3), "total_R": round(float(R.sum()), 2), "median_R": round(float(np.median(R)), 3),
            "avg_win_R": round(float(R[R > 0].mean()), 3) if np.any(R > 0) else None, "avg_loss_R": round(float(R[R <= 0].mean()), 3) if np.any(R <= 0) else None,
            "longs": int(sum(1 for x in tr if x["d"] > 0)), "shorts": int(sum(1 for x in tr if x["d"] < 0)),
            "exits": {k: int(sum(1 for x in tr if x["exit"] == k)) for k in ("stop", "entry", "tp2", "time")}}


def backtest():
    import research.wf_run as W
    t0 = time.time(); D = backtest_inputs(); day0 = dt.datetime.combine(W.DAY0, dt.time(), dt.timezone.utc); nd = (W.DAY1 - W.DAY0).days + 1
    d0ms = int(day0.timestamp() * 1000); hold_day = int(round(nd * 0.6)); hold_ms = d0ms + hold_day * 86_400_000
    for c in COINS:   # keep decisions inside the test period
        m = (D[c]["t"][D[c]["dec"]] + M15 >= d0ms) & (D[c]["t"][D[c]["dec"]] + M15 < d0ms + nd * 86_400_000)
        D[c]["dec"] = D[c]["dec"][m]; D[c]["X"] = {k: v[m] for k, v in D[c]["X"].items()}; D[c]["hi"] = D[c]["hi"][m]; D[c]["atr1h"] = D[c]["atr1h"][m]
    S = {c: scores_from(D[c]["X"], D[c]["hi"]) for c in COINS}; res = {}; daily = {}
    for thr in (30, 20, 40):
        tr = [x for c in COINS for x in run_trades(c, D[c], S[c][0], thr)]; tr.sort(key=lambda x: x["t"])
        ser = np.zeros(nd)
        for x in tr:
            di = int((x["t"] - d0ms) // 86_400_000)
            if 0 <= di < nd: ser[di] += x["R"]
        daily[thr] = ser; ho = [x for x in tr if x["t"] >= hold_ms]; ref = [x for x in tr if x["t"] < hold_ms]
        thirds = np.array_split(np.arange(nd), 3)
        res[thr] = {"all": summ(tr), "reference": summ(ref), "holdout": summ(ho), "by_coin": {c: summ([x for x in tr if x["coin"] == c]) for c in COINS},
                    "thirds_R": [round(float(ser[ix].sum()), 2) for ix in thirds], "_tr": tr, "_ho": ho}
    P = res[30]; rng = np.random.default_rng(17); ctl = []
    ent = {c: [x["n"] for x in P["_tr"] if x["coin"] == c] for c in COINS}
    for _ in range(500):
        ctl.append(sum(x["R"] for c in COINS for x in run_trades(c, D[c], S[c][0], 30, rng=rng, entries=ent[c])))
    q95 = float(np.percentile(ctl, 95)) if ctl else None
    sr = [float(daily[k].mean() / daily[k].std(ddof=1)) if daily[k].std() > 0 else 0.0 for k in (30, 20, 40)]
    import research.fastbt as F; rc = F.reality_check(np.column_stack([daily[k] for k in (30, 20, 40)]), reps=5000, block=5.0)
    hoR = [x["R"] for x in P["_ho"]]; bp = boot_p(hoR); d_ = dsr(daily[30], sr)
    crit = {"holdout_expectancy_gt_0": bool(len(hoR) and np.mean(hoR) > 0), "holdout_trades_ge_30": len(hoR) >= 30, "holdout_boot_p_lt_0.05": bp is not None and bp < 0.05,
            "beats_random_direction_p95": q95 is not None and P["all"].get("total_R", -1e9) > q95, "dsr_ge_0.95": d_ is not None and d_ >= 0.95,
            "reality_check_p_lt_0.05": rc.get("p") is not None and rc["p"] < 0.05}
    info = {}   # information only, not used for weights: does each input point the right way over the next 24h (|input| >= 0.1)?
    for key in D["HYPE"]["X"]:
        agree = []; cover = []
        for c in COINS:
            dd = D[c]; x = dd["X"][key]; cc = dd["c"][dd["dec"]]; fwd = np.full(len(cc), np.nan); fwd[:-24] = cc[24:] / cc[:-24] - 1
            m = (~np.isnan(x)) & (np.abs(x) >= 0.1) & (~np.isnan(fwd)) & (fwd != 0); agree += list(np.sign(x[m]) == np.sign(fwd[m])); cover.append(float(np.mean(~np.isnan(x))))
        info[key] = {"name": NAMES[key], "hit_24h": round(float(np.mean(agree)), 3) if agree else None, "n_hours": len(agree), "coverage": round(float(np.mean(cover)), 3), "history": TESTABLE[key]}
    nin = {c: {"median_inputs": float(np.median(S[c][1])), "share_buy_or_sell": round(float(np.mean(np.abs(S[c][0]) >= 30)), 3)} for c in COINS}
    for k in res: res[k].pop("_tr"); res[k].pop("_ho")
    passed = all(crit.values())
    out = {"built_at_unix": time.time(), "built_at_ist": ist(time.time() * 1000), "prereg": PREREG, "period": [W.DAY0.isoformat(), W.DAY1.isoformat()], "days": nd,
           "holdout_from": (day0 + dt.timedelta(days=hold_day)).date().isoformat(), "inputs_tested": [NAMES[k] for k in TESTABLE],
           "inputs_not_testable": [NAMES[k] for k in ORDER if k not in TESTABLE], "variants": {f"thr{k}": v for k, v in res.items()}, "primary": "thr30", "hours": nin,
           "random_direction": {"runs": 500, "mean_total_R": round(float(np.mean(ctl)), 2), "p95_total_R": round(q95, 2) if q95 is not None else None,
                                "share_below_meter": round(float(np.mean(np.array(ctl) < P["all"].get("total_R", 0))), 3)},
           "holdout_boot_p": None if bp is None else round(bp, 4), "dsr": None if d_ is None else round(d_, 4), "daily_sharpe": {f"thr{k}": round(s, 4) for k, s in zip((30, 20, 40), sr)},
           "reality_check_p": rc.get("p"), "pass_rule": {**crit, "passed": passed}, "input_info": info,
           "costs": "0.045% taker fee on entry and every exit, slippage 0.03% HYPE / 0.02% SOL each side, funding while open",
           "verdict": ("The meter passes the preregistered rule on its testable inputs; it stays a paper signal until the live scorecard agrees." if passed else
                       "The meter does not pass the preregistered rule. It stays labelled paper / untested, not advice, and no edge is claimed."),
           "seconds": round(time.time() - t0, 1)}
    (ROOT / "data/meter_backtest.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("variants", "hours", "pass_rule", "random_direction", "holdout_boot_p", "dsr", "reality_check_p", "verdict", "seconds")}, indent=1))
    print(json.dumps(info, indent=1))


# -------------------------------------------------------------------- live
async def _market(now):
    from app.hl_client import HyperliquidClient
    from app.rate_limit import WeightBucket
    out = {}
    async with HyperliquidClient() as cl:
        cl.bucket = WeightBucket(capacity=300, refill_per_minute=300)
        for c in COINS:
            c1 = await cl.candles(c, "1h", now - 40 * 86_400_000, now); c4 = await cl.candles(c, "4h", now - 60 * 86_400_000, now)
            c15 = await cl.candles(c, "15m", now - 5 * 86_400_000, now); fl = await cl.funding_history(c, now - 33 * 86_400_000, now)   # 33 days: v2 funding z needs 30 days of 24h means
            out[c] = {"1h": c1, "4h": c4, "15m": c15, "fund": fl}
    return out


def _arr(rows, now, iv):
    rows = sorted({int(x["t"]): x for x in rows}.values(), key=lambda x: x["t"]); rows = [x for x in rows if int(x["t"]) + iv <= now]   # completed bars only
    return (np.array([int(x["t"]) for x in rows], np.int64), *(np.array([float(x[k]) for x in rows]) for k in "hlc"))


def _oi_live(coin, now):
    p = ROOT / "data/feat_forward/snap.jsonl"
    if not p.exists(): return None, None, "no OI snapshots"
    rows = []
    for x in p.read_text().splitlines():
        try:
            r = json.loads(x)
            if r.get("coin") == coin and r.get("oi"): rows.append(r)
        except ValueError: continue
    if not rows: return None, None, "no OI snapshots"
    last = rows[-1]; target = last["t"] - 24 * H; old = [r for r in rows if r["t"] <= target]
    if not old or now - last["t"] > 2 * H or target - old[-1]["t"] > 2 * H: return None, None, "under 24h of OI snapshots so far"
    return float(last["oi"]), float(old[-1]["oi"]), None


def _group_lean_info(sig, coin):
    """Average entry, open PnL and median stop of the leaning group, read from the persistent (then verified) lean signal's thesis."""
    for typ in ("persistent_lean", "verified_lean"):
        for s in sig:
            if s.get("coin") != coin or s.get("type") != typ or s.get("side") not in ("LONG", "SHORT"): continue
            th = s.get("thesis") or {}; side = 1 if s["side"] == "LONG" else -1
            m = re.search(r"average entry ([\d.,]+).*?so these wallets are ([+-][\d.]+)% (in profit|under water)", th.get("avg_entry") or "")
            st = re.search(r"stop orders? \(median ([\d.,]+), ([\d.]+)% from the mark\)", th.get("stops_tps") or "")
            return {"tier": typ.split("_")[0], "side": side, "entry": float(m.group(1).replace(",", "")) if m else None, "pnl_pct": float(m.group(2)) if m else None,
                    "stop": float(st.group(1).replace(",", "")) if st else None}
    return None


def live_inputs(coin, sn, mk, mkt, pw, now):
    cs = sn["coins"][coin]; v, why = {}, {}
    side_w = lambda x: "long" if x > 0 else "short"
    for tier, key in (("persistent", "persistent"), ("verified", "verified"), ("live_herd", "live")):
        g = cs.get(tier) or {}
        v[f"{key}_count"] = count_input(g.get("p_long"), g.get("voters"))
        why[f"{key}_count"] = f"{g.get('long', 0)} long / {g.get('short', 0)} short among holders" if v[f"{key}_count"] is not None else "fewer than 3 holders"
        v[f"{key}_size"] = size_input(g.get("long_usd"), g.get("short_usd"))
        why[f"{key}_size"] = (f"{usd(g.get('net_usd') or 0)} net {side_w(g.get('net_usd') or 0)} ({usd(g.get('long_usd') or 0)} long vs {usd(g.get('short_usd') or 0)} short)"
                              if v[f"{key}_size"] is not None else "under $50k held")
    fe = cs.get("fresh_entries_60m") or []
    def flow(ents):
        g = sum(e["usd"] for e in ents); return (None if not g else clip(sum((1 if e["side"] == "LONG" else -1) * e["usd"] for e in ents) / g)), g
    v["fresh_60m"], g = flow(fe); nl = sum(1 for e in fe if e["side"] == "LONG")
    why["fresh_60m"] = f"{len(fe)} fresh entr{'y' if len(fe) == 1 else 'ies'} ({nl} long, {len(fe) - nl} short), {usd(g)} in total" if fe else "no fresh entries in the last hour"
    big = [e for e in fe if e["usd"] >= 100_000]; v["large_60m"], g = flow(big)
    why["large_60m"] = ("; ".join(f"{e['side'].lower()} {usd(e['usd'])} by a {e['tier']} wallet at {e['time_ist']}" for e in big)) if big else "no $100k+ entry in the last hour"
    t1, h1, l1, c1 = _arr(mkt["1h"], now, H); t4, h4, l4, c4 = _arr(mkt["4h"], now, 4 * H)
    tr1, a1 = trend_series(h1, l1, c1); tr4, _ = trend_series(h4, l4, c4); atr = float(a1[-1]); atr_pct = a1 / c1
    hi = regime_high(atr_pct, len(atr_pct) - 1)
    lean = _group_lean_info(sn.get("signals") or [], coin)
    if lean and lean["pnl_pct"] is not None:
        v["herd_pnl"] = clip(lean["side"] * clip(lean["pnl_pct"] / 10))
        why["herd_pnl"] = f"{lean['tier']} traders lean {side_w(lean['side'])} from {px(lean['entry'])}, {lean['pnl_pct']:+.1f}% {'in profit' if lean['pnl_pct'] >= 0 else 'under water'}"
    else: v["herd_pnl"] = None; why["herd_pnl"] = "no group leans past 70%, so no average entry"
    if lean and lean["stop"]:
        dist = abs(lean["stop"] - mk) / atr; v["stop_cluster"] = clip(-lean["side"] * (1 - dist / 2)) if dist < 2 else 0.0
        why["stop_cluster"] = f"median {side_w(lean['side'])} stop {px(lean['stop'])} is {dist:.1f} ATR away" + (" (close: squeeze risk)" if dist < 2 else " (not close)")
    else: v["stop_cluster"] = None; why["stop_cluster"] = "no stops read for a leaning group"
    f = sorted((int(x["time"]), float(x["fundingRate"])) for x in mkt["fund"]); fr = np.array([x[1] for x in f])
    v["funding"] = funding_input(fr, len(fr) - 1) if len(fr) else None
    if v["funding"] is not None:
        pct = (1 - v["funding"]) / 2; why["funding"] = f"hourly {100 * fr[-1]:+.5f}%, higher than {100 * pct:.0f}% of the last week ({'longs' if fr[-1] > 0 else 'shorts'} pay)"
    else: why["funding"] = "not enough funding history"
    oi_n, oi_p, err = _oi_live(coin, now); r24 = c1[-1] / c1[-25] - 1 if len(c1) > 25 else None
    v["oi_flow"] = oi_input(oi_n, oi_p, r24) if not err else None
    why["oi_flow"] = err or f"OI {100 * (oi_n / oi_p - 1):+.1f}% and price {100 * r24:+.1f}% over 24h"
    v["liq_skew"] = None; why["liq_skew"] = "no live liquidation feed (backtest only)"
    v["trend_1h"] = None if np.isnan(tr1[-1]) else float(tr1[-1]); v["trend_4h"] = None if np.isnan(tr4[-1]) else float(tr4[-1])
    why["trend_1h"] = f"EMA20 {'above' if (v['trend_1h'] or 0) > 0 else 'below'} EMA50 on 1h"; why["trend_4h"] = f"EMA20 {'above' if (v['trend_4h'] or 0) > 0 else 'below'} EMA50 on 4h"
    rows = [r for r in (pw or {}).get("rows", []) if r.get("kind") == "person" and (r.get("positions") or {}).get(coin)]
    lo = sum(abs(r["positions"][coin]["position_value"]) for r in rows if r["positions"][coin]["side"] == "long")
    sh = sum(abs(r["positions"][coin]["position_value"]) for r in rows if r["positions"][coin]["side"] == "short")
    v["public_wallets"] = None if lo + sh < 10_000 else clip((lo - sh) / (lo + sh))
    why["public_wallets"] = (f"{len(rows)} named people hold {coin}: {usd(lo)} long vs {usd(sh)} short" if v["public_wallets"] is not None else
                             f"named people hold under $10k of {coin}" if rows else f"no named person holds {coin}")
    return v, why, atr, hi


def _plan(coin, lab, mk, atr):
    if lab == "NEUTRAL": return None
    d = 1 if lab == "BUY" else -1; sd = stop_frac(coin, atr, mk)
    return {"side": "LONG" if d > 0 else "SHORT", "entry": round(mk, 4), "stop": round(mk * (1 - d * sd), 4), "tp1": round(mk * (1 + d * 2 * sd), 4), "tp2": round(mk * (1 + d * 4 * sd), 4),
            "stop_pct": round(100 * sd, 2), "rule": "Entry at the mark. Stop 3 x ATR(1h), capped inside the liquidation distance. Take half at TP1 (2R), then move the stop to entry; the rest runs to TP2 (4R). Time stop 48 hours."}


LOG = ROOT / "data/meter_log.json"


def scorecard(readings, mkt, now):
    log = json.loads(LOG.read_text()) if LOG.exists() else []
    for c in COINS:
        rows = sorted({int(x["t"]): x for x in mkt[c]["15m"]}.values(), key=lambda x: x["t"]); rows = [x for x in rows if int(x["t"]) + M15 <= now]
        t = np.array([int(x["t"]) for x in rows], np.int64); h, l, cc = (np.array([float(x[k]) for x in rows]) for k in "hlc")
        f = sorted((int(x["time"]), float(x["fundingRate"])) for x in mkt[c]["fund"]); ft = np.array([x[0] for x in f], np.int64); fr = np.array([x[1] for x in f])
        for e in log:
            if e["coin"] != c or e["status"] != "open": continue
            i0 = int(np.searchsorted(t + M15, e["t_ms"], side="right") - 1)   # last bar closed before the call
            if i0 < 0: continue
            r = sim(c, 1 if e["side"] == "LONG" else -1, e["mark"], e["stop_pct"] / 100, t, h, l, cc, i0, ft, fr)
            if r["complete"]: e.update({"status": "closed", "R": round(r["R"], 3), "exit": r["exit"], "tp1_hit": bool(r["tp1"]), "closed_ist": ist(int(t[r["exit_k"]] + M15)), "closed_t_ms": int(t[r["exit_k"]] + M15)})
            else: e["tp1_hit"] = bool(r.get("stage"))
        rd = readings[c]
        recent_close = any(e["coin"] == c and e["status"] == "closed" and now - e.get("closed_t_ms", 0) < COOLDOWN_BARS * M15 for e in log)   # same 4h pause as the backtest
        if rd["plan"] and not recent_close and not any(e["coin"] == c and e["status"] == "open" for e in log):
            p = rd["plan"]; log.append({"id": f"{c}-{now}", "coin": c, "side": p["side"], "t_ms": now, "time_ist": ist(now), "score": rd["score"], "mark": p["entry"], "stop": p["stop"],
                                        "tp1": p["tp1"], "tp2": p["tp2"], "stop_pct": p["stop_pct"], "status": "open"})
    LOG.write_text(json.dumps(log, indent=1)); cl = [e for e in log if e["status"] == "closed"]; R = [e["R"] for e in cl]
    return {"logged": len(log), "open": sum(1 for e in log if e["status"] == "open"), "closed": len(cl), "wins": sum(1 for x in R if x > 0),
            "hit_rate": round(float(np.mean([x > 0 for x in R])), 3) if R else None, "avg_R": round(float(np.mean(R)), 3) if R else None, "total_R": round(float(np.sum(R)), 2) if R else 0.0,
            "recent": log[-8:][::-1]}


def _v2_summary(b):
    if not b: return None
    row = lambda k: {"variant": k, "trades": b["variants"][k]["all"].get("trades"), "hit_rate": b["variants"][k]["all"].get("hit_rate"), "avg_R": b["variants"][k]["all"].get("expectancy_R"),
                     "holdout_trades": b["variants"][k]["holdout"].get("trades"), "holdout_avg_R": b["variants"][k]["holdout"].get("expectancy_R"),
                     "checks_passed": b["checks"][k]["passed_count"] if k in b["checks"] else None}
    return {"prereg": b["prereg"], "period": b["period"], "holdout_from": b["holdout_from"], "live_version": b["live_version"], "verdict": b["verdict"],
            "compare": [row(k) for k in ("v1-30", "v2-EQ-30", "v2-TR-30") if k in b["variants"]], "reality_check_p": b["reality_check"].get("p"), "trials": b["trials"]}


def live():
    now = int(time.time() * 1000); sn = json.loads((ROOT / "data/signals_now.json").read_text())
    pw = json.loads((ROOT / "data/public_wallets.json").read_text()) if (ROOT / "data/public_wallets.json").exists() else None
    mkt = asyncio.run(_market(now)); bt = json.loads((ROOT / "data/meter_backtest.json").read_text()) if (ROOT / "data/meter_backtest.json").exists() else None
    import research.meter_v2 as V2
    v2bt = json.loads((ROOT / "data/meter_v2_backtest.json").read_text()) if (ROOT / "data/meter_v2_backtest.json").exists() else None
    live_v = (v2bt or {}).get("live_version") or "v1-30"
    passed = bool(bt and bt["pass_rule"]["passed"]) if live_v.startswith("v1") else bool(v2bt and v2bt["checks"][live_v]["passed"]); readings = {}
    all_keys = ORDER + V2.ORDER; tr_w = (v2bt or {}).get("tr_weights", [{}])[-1].get("weights") if live_v == "v2-TR-30" else None
    for c in COINS:
        mk = float(sn["marks"][c]); v, why, atr, hi = live_inputs(c, sn, mk, mkt[c], pw, now)
        try: v2v, v2why = V2.live_inputs(c, sn, mk, mkt[c], now, atr)
        except Exception as e: v2v, v2why = {k: None for k in V2.ORDER}, {k: f"not read this cycle ({type(e).__name__})" for k in V2.ORDER}
        v.update(v2v); why.update(v2why)
        score, cb = (combine({k: v[k] for k in ORDER}, hi) if live_v.startswith("v1") else combine(v, hi) if live_v == "v2-EQ-30" else V2.combine_w(v, tr_w or {}, hi))
        lab = label(score); s2, cb2 = combine(v, hi)
        inputs = [{"key": k, "name": NAMES.get(k) or V2.NAMES[k], "value": None if v[k] is None else round(v[k], 3), "contribution": round(cb.get(k, 0.0), 1), "used": k in cb,
                   "reason": why[k], "history": TESTABLE.get(k) or V2.V1_PROXY.get(k) or V2.TESTABLE.get(k) or "no, live only", "added_in": "v1" if k in NAMES else "v2",
                   "v2_contribution": round(cb2.get(k, 0.0), 1)} for k in all_keys]
        top = sorted([x for x in inputs if x["used"] and abs(x["contribution"]) >= 0.5], key=lambda x: -abs(x["contribution"]))
        def txt(x): return f"{x['name']}: {x['reason']} ({'points long' if x['contribution'] > 0 else 'points short'}, {x['contribution']:+.0f})"
        agree = [txt(x) for x in top if (x["contribution"] > 0) == (score > 0)][:3]; against = [txt(x) for x in top if (x["contribution"] > 0) != (score > 0)][:2]
        readings[c] = {"coin": c, "mark": mk, "score": round(score, 1), "label": lab, "inputs_used": len(cb), "inputs_total": len(ORDER) if live_v.startswith("v1") else len(all_keys), "high_volatility": hi,
                       "atr_1h": round(atr, 4), "reasons_for": agree, "reasons_against": against, "inputs": inputs, "plan": _plan(c, lab, mk, atr),
                       "version": live_v.split("-30")[0], "shadow_v2": {"score": round(s2, 1), "label": label(s2), "inputs_used": len(cb2), "inputs_total": len(all_keys), "label_note": LABEL_UNTESTED}}
    try:                       # debounced label beside the raw one (research/label_stability.py); the raw score, label and scorecard are unchanged
        import research.label_stability as LS
        stf = ROOT / "data/meter_label_state.json"; stl = ROOT / "data/meter_label_log.jsonl"
        stt = json.loads(stf.read_text()) if stf.exists() else {}
        for c in COINS:
            ns = LS.step(stt.get(c), readings[c]["score"], now); rd = readings[c]
            rd["stable_label"] = ns["label"]; rd["stable_since_ist"] = ist(ns["since_ms"]) if ns.get("since_ms") else None
            rd["stable_plan"] = _plan(c, ns["label"], rd["mark"], rd["atr_1h"]) if ns["label"] != "NEUTRAL" else None
            rd["stable_pending"] = ns.get("pending")
            prev_raw = (stt.get(c) or {}).get("raw_label")
            if prev_raw is not None and prev_raw != rd["label"]:   # every raw flip is logged too, with the stable label beside it
                with stl.open("a") as f: f.write(json.dumps({"t": now, "time_ist": ist(now), "coin": c, "kind": "raw", "from": prev_raw, "to": rd["label"], "score": rd["score"],
                                                              "raw_label": rd["label"], "stable_label": ns["label"], "mark": rd["mark"], "plan": rd["plan"]}) + "\n")
            if ns["changed"]:
                with stl.open("a") as f: f.write(json.dumps({"t": now, "time_ist": ist(now), "coin": c, "kind": "stable", "from": (stt.get(c) or {}).get("label"), "to": ns["label"], "score": rd["score"],
                                                              "raw_label": rd["label"], "stable_label": ns["label"], "mark": rd["mark"],
                                                              "plan": _plan(c, ns["label"], rd["mark"], rd["atr_1h"]) if ns["label"] != "NEUTRAL" else None}) + "\n")
            ns.pop("changed", None); ns["raw_label"] = rd["label"]; stt[c] = ns
        stf.write_text(json.dumps(stt, indent=1))
    except Exception as e:  # noqa: BLE001
        print("label stability skipped:", type(e).__name__, e)
    sc = scorecard(readings, mkt, now); btsum = None
    try:                       # v3 (docs/meter-v3-prereg.md): real human traders only, shown beside v1, never the live meter until its forward test passes
        import research.meter_v3 as V3; v3 = V3.build(now, sn["marks"], {c: readings[c]["atr_1h"] for c in COINS}, mkt)
    except Exception as e:  # noqa: BLE001
        v3 = {"error": f"{type(e).__name__}: {e}", "label": LABEL_UNTESTED}
    if bt:
        p = bt["variants"][bt["primary"]]
        btsum = {"period": bt["period"], "holdout_from": bt["holdout_from"], "all": p["all"], "holdout": p["holdout"], "thirds_R": p["thirds_R"], "random_p95_total_R": bt["random_direction"]["p95_total_R"],
                 "random_mean_total_R": bt["random_direction"]["mean_total_R"], "holdout_boot_p": bt["holdout_boot_p"], "dsr": bt["dsr"], "reality_check_p": bt["reality_check_p"],
                 "pass_rule": bt["pass_rule"], "passed": passed, "verdict": bt["verdict"], "inputs_tested": bt["inputs_tested"], "inputs_not_testable": bt["inputs_not_testable"],
                 "costs": bt["costs"], "input_info": bt["input_info"]}
    out = {"built_at_unix": now / 1000, "built_at_ist": ist(now), "label": "paper signal, not advice" if passed else LABEL_UNTESTED, "prereg": PREREG,
           "thresholds": {"buy": BUY, "sell": SELL}, "method": ("Equal-weight mean of every v1 input that has data this cycle, times 100; times 0.75 when 1h volatility is in its top 20% of the last 30 days. The v2 inputs are shown but not in the score (v2 did not pass its preregistered test)." if live_v.startswith("v1") else f"{live_v}: see docs/meter-v2-prereg.md."),
           "coins": readings, "backtest": btsum, "scorecard": sc, "live_version": live_v, "v2": _v2_summary(v2bt), "v3": v3}
    (ROOT / "data/meter.json").write_text(json.dumps(out, indent=1)); (ROOT / "site/data/meter.json").write_text(json.dumps(out, separators=(",", ":")))
    print("meter", {c: (readings[c]["score"], readings[c]["label"]) for c in COINS})
    print("meter v3", {c: ((v3.get("coins") or {}).get(c) or {}).get("score") for c in COINS})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--backtest", action="store_true"); a = ap.parse_args()
    backtest() if a.backtest else live()
