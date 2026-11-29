"""Backtest of three mechanical rules distilled from the winners' entry context (research/winners/features.json).
Constraints: at most 1 trade per UTC day per asset; post-only limit entry that rests for one bar (unfilled = no trade); $100 at 10x; maker 0.015%, taker 0.045%
plus per-coin slippage on taker exits; funding paid or received while holding.  Bars are 4h (HYPE from Dec 2024, SOL from Aug 2024).
Parameters were fixed before testing; nothing was tuned.  The winners' own fills cover only Aug-Nov 2026, so the period BEFORE 2026-08-01 is out of sample for the rules.
Run: .venv/bin/python -m research.winners.clone_backtest"""
import json, math
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; RAW = HERE.parents[0] / "long" / "raw"; H = 3_600_000
MAKER, TAKER, SLIP = 0.00015, 0.00045, {"HYPE": 0.0003, "SOL": 0.0002}
NOTIONAL = 1000.0; DERIV_START = 1785542400000  # 2026-08-01 00:00 UTC
HOLD_BARS = 6; STOP_ATR = 1.5; OFFSET_ATR = 0.15; STRETCH = {"A_flush_fade": 1.0, "B_crowd_fade": 1.0, "C_stretch_fade": 1.5}


def ema(x, n):
    a = 2 / (n + 1); o = np.empty(len(x)); o[0] = x[0]
    for i in range(1, len(x)): o[i] = a * x[i] + (1 - a) * o[i - 1]
    return o


def load(c):
    b = json.load(open(RAW / f"{c}_4h.json")); f = json.load(open(RAW / f"{c}_funding.json"))
    d = {"t": np.array([int(x["t"]) for x in b]), **{k: np.array([float(x[k]) for x in b]) for k in "ohlc"}}
    d["e20"] = ema(d["c"], 20); pc = np.roll(d["c"], 1); pc[0] = d["c"][0]
    d["atr"] = ema(np.maximum(d["h"] - d["l"], np.maximum(abs(d["h"] - pc), abs(d["l"] - pc))), 14)
    d["ft"] = np.array([int(x["time"]) for x in f]); d["fr"] = np.array([float(x["fundingRate"]) for x in f])
    return d


def signal(d, i, rule):
    """Decision at the open of bar i from bars < i.  Returns +1 long, -1 short, 0 none."""
    if i < 60: return 0
    j = i - 1; atr = d["atr"][j]; dev = (d["c"][j] - d["e20"][j]) / atr; side = -1 if dev > 0 else 1
    if abs(dev) < STRETCH[rule]: return 0
    if rule == "A_flush_fade":
        ret24 = d["c"][j] / d["c"][j - 6] - 1
        return side if side * ret24 < -0.03 else 0
    if rule == "B_crowd_fade":
        k = np.searchsorted(d["ft"], d["t"][i], side="right") - 1
        if k < 24 * 14: return 0
        w = d["fr"][k - 24 * 14:k + 1]; z = (d["fr"][k] - w.mean()) / w.std() if w.std() > 0 else 0
        return side if side * z < -1 else 0
    return side


def run(d, coin, rule, t_lo, t_hi):
    trades = []; last_day = -1; n_sig = 0
    for i in range(60, len(d["t"]) - HOLD_BARS - 2):
        t = d["t"][i]
        if t < t_lo or t >= t_hi: continue
        day = t // (24 * H)
        if day == last_day: continue
        s = signal(d, i, rule)
        if s == 0: continue
        n_sig += 1; atr = d["atr"][i - 1]; lim = d["o"][i] - s * OFFSET_ATR * atr
        filled = (d["l"][i] < lim) if s > 0 else (d["h"][i] > lim)
        last_day = day                      # the day's one slot is used whether or not the order fills
        if not filled: continue
        stop = lim - s * STOP_ATR * atr; target = d["e20"][i - 1]
        exit_px = None; maker_exit = False; k_end = i
        # fill bar: stop counts if touched after the fill (assume worst case), the target is not credited in the fill bar
        if (d["l"][i] <= stop if s > 0 else d["h"][i] >= stop): exit_px, k_end = stop, i
        else:
            for k in range(i + 1, i + 1 + HOLD_BARS):
                hit_stop = d["l"][k] <= stop if s > 0 else d["h"][k] >= stop
                hit_tgt = d["h"][k] > target if s > 0 else d["l"][k] < target
                if hit_stop: exit_px, k_end = stop, k; break
                if hit_tgt: exit_px, k_end, maker_exit = target, k, True; break
            if exit_px is None: exit_px, k_end = d["c"][i + HOLD_BARS], i + HOLD_BARS
        gross = s * (exit_px / lim - 1)
        fee = MAKER + (MAKER if maker_exit else TAKER + SLIP[coin])
        t0, t1 = d["t"][i], d["t"][k_end] + 4 * H
        m = (d["ft"] >= t0) & (d["ft"] < t1); fund = -s * d["fr"][m].sum()          # longs pay positive funding
        trades.append({"t": int(t), "day": int(day), "side": int(s), "ret": gross - fee + fund, "maker_exit": maker_exit})
    return trades, n_sig


def daily(trades, d_lo, d_hi):
    x = np.zeros(d_hi - d_lo)
    for t in trades: x[t["day"] - d_lo] += NOTIONAL * t["ret"]
    return x


def summ(tr, x, n_sig):
    if not tr: return {"signals": n_sig, "fills": 0}
    p = np.array([NOTIONAL * t["ret"] for t in tr]); eq = np.cumsum(x)
    return {"signals": n_sig, "fills": len(tr), "fill_rate": len(tr) / max(n_sig, 1), "win": float((p > 0).mean()), "avg_net_usd": float(p.mean()), "total_net_usd": float(p.sum()),
            "sharpe_daily_ann": float(x.mean() / x.std() * math.sqrt(365)) if x.std() > 0 else 0.0, "max_dd_usd": float((np.maximum.accumulate(eq) - eq).max()), "maker_exit_share": float(np.mean([t["maker_exit"] for t in tr]))}


def rc_student(D, n_boot=3000, seed=0, block=3):
    D = np.asarray(D, float); T, K = D.shape; mean = D.mean(0); sd = np.where(D.std(0) > 0, D.std(0), np.inf)
    stat = (np.sqrt(T) * mean / sd).max(); rng = np.random.default_rng(seed); cnt = 0
    for _ in range(n_boot):
        idx = np.empty(T, int); i = int(rng.integers(0, T))
        for k in range(T):
            idx[k] = i; i = (i + 1) % T if rng.random() > 1 / block else int(rng.integers(0, T))
        if (np.sqrt(T) * (D[idx].mean(0) - mean) / sd).max() >= stat: cnt += 1
    return (cnt + 1) / (n_boot + 1)


def norm_cdf(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def deflated_sharpe(x, n_trials, sr_var):
    """Bailey and Lopez de Prado.  x = daily pnl series of the best cell; sr_var = variance of the daily Sharpe across all trials."""
    T = len(x); r = x / x.std(); sr = r.mean(); sk = float(((r - r.mean()) ** 3).mean() / r.std() ** 3) if r.std() > 0 else 0; ku = float(((r - r.mean()) ** 4).mean() / r.std() ** 4)
    em = 0.5772156649; z = lambda p: 0
    from statistics import NormalDist; nd = NormalDist()
    sr0 = math.sqrt(sr_var) * ((1 - em) * nd.inv_cdf(1 - 1 / n_trials) + em * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr ** 2))
    return norm_cdf((sr - sr0) * math.sqrt(T - 1) / den), sr, sr0


def main():
    coins = ["HYPE", "SOL"]; rules = list(STRETCH); D = {c: load(c) for c in coins}; out = {"cells": {}, "params": {"hold_bars_4h": HOLD_BARS, "stop_atr": STOP_ATR, "limit_offset_atr": OFFSET_ATR, "stretch_atr": STRETCH, "notional_usd": NOTIONAL}}
    spans = {"out_of_sample_pre_2026_08": (0, DERIV_START), "derivation_window_2026_08_on": (DERIV_START, 1 << 62)}
    series = {}
    for per, (lo, hi) in spans.items():
        d_lo = int(max(min(D[c]["t"][60] for c in coins), lo) // (24 * H)); d_hi = int(min(max(D[c]["t"][-1] for c in coins), hi) // (24 * H)) + 1
        cols = []
        for c in coins:
            for r in rules:
                tr, ns = run(D[c], c, r, lo, hi); x = daily(tr, d_lo, d_hi); cols.append(x); out["cells"][f"{per}|{c}|{r}"] = summ(tr, x, ns)
        series[per] = np.array(cols).T
        M = series[per]; out["cells"][f"{per}|_period_days"] = int(M.shape[0])
        out.setdefault("reality_check_p", {})[per] = rc_student(M)
    M = series["out_of_sample_pre_2026_08"]; names = [f"{c}|{r}" for c in coins for r in rules]
    sh = M.mean(0) / np.where(M.std(0) > 0, M.std(0), np.inf); b = int(np.argmax(sh))
    dsr, sr, sr0 = deflated_sharpe(M[:, b], n_trials=26, sr_var=float(np.var(sh)))
    out["best_cell_oos"] = names[b]; out["deflated_sharpe_prob"] = dsr; out["daily_sharpe_best"] = float(sr); out["benchmark_sharpe0"] = float(sr0); out["n_trials_for_dsr"] = 26
    json.dump(out, open(HERE / "clone_backtest.json", "w"), indent=1, default=float)
    for k, v in out["cells"].items(): print(k, v if not isinstance(v, dict) else {a: round(b2, 3) if isinstance(b2, float) else b2 for a, b2 in v.items()})
    print("reality check p", out["reality_check_p"], "DSR prob", round(dsr, 3), "best", names[b])


if __name__ == "__main__":
    main()
