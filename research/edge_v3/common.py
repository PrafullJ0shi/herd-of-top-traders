"""Edge v3 shared pieces (docs/edge-v3-prereg.md): market arrays, ATR, funding per bar, the PX trade engine, bootstrap and deflated Sharpe."""
from __future__ import annotations
import datetime as dt, json
from pathlib import Path
import numpy as np, pandas as pd, duckdb
from numba import njit
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[2]; W = ROOT / "data/wf"
COINS = ("HYPE", "SOL"); SLIP = {"HYPE": 0.0003, "SOL": 0.0002}; FEE = 0.00045
def dn(s: str) -> int: return (dt.date.fromisoformat(s) - dt.date(1970, 1, 1)).days
DEV = (dn("2025-12-18"), dn("2026-07-31")); HOLD = (dn("2026-08-01"), dn("2026-11-17"))
MAXBARS = 192


def market() -> dict:
    cs = duckdb.sql(f"select coin, b, o, h, l, c from read_parquet('{W}/candles/*.parquet') order by coin, b").df()
    fund = json.loads((W / "funding.json").read_text()); M = {}
    for coin in COINS:
        x = cs[cs.coin == coin].drop_duplicates("b").set_index("b").sort_index(); full = np.arange(x.index.min(), x.index.max() + 1)
        x = x.reindex(full); x["c"] = x["c"].ffill()
        for k in "ohl": x[k] = x[k].fillna(x["c"])
        b = full.astype(np.int64); o, h, l, c = (x[k].to_numpy(float) for k in "ohlc")
        # 1h bars (hour H = buckets 4H..4H+3), Wilder ATR(14); a 15m bar sees the last completed hour
        H0 = b[0] // 4; hb = b // 4 - H0; nh = hb.max() + 1
        hh = np.full(nh, -np.inf); hl = np.full(nh, np.inf); hc = np.zeros(nh)
        np.maximum.at(hh, hb, h); np.minimum.at(hl, hb, l); hc[hb] = c          # c of the last bucket wins (sorted)
        pc = np.r_[hc[0], hc[:-1]]; tr = np.maximum(hh, pc) - np.minimum(hl, pc)
        atrh = np.full(nh, np.nan); a = tr[:14].mean(); atrh[13] = a
        for k in range(14, nh): a = (a * 13 + tr[k]) / 14; atrh[k] = a
        last_done = (b + 1) // 4 - 1 - H0; atr = np.where(last_done >= 0, atrh[np.clip(last_done, 0, None)], np.nan)
        fr = {int(round(t / 3600000)): r for t, r in fund[coin]}; close_ms = (b + 1) * 900000
        fb = np.array([fr.get(int(t // 3600000), 0.0) if t % 3600000 == 0 else 0.0 for t in close_ms])
        M[coin] = dict(b=b, o=o, h=h, l=l, c=c, atr=atr, fund=fb, day=(b // 96).astype(np.int64), hr=(b % 96) // 4)
    return M


@njit(cache=True)
def _sim(o, h, l, c, fund, atr, i, side, k, mode, tpr, slip, fee, mirror, maxbars):
    """mode 0 = PX (TP1 2R half, BE, TP2 4R); mode 1 = single TP at tpr R; mode 2 = mirror exit (no TP).  Returns R, exit bar, net return."""
    n = len(o); e = i + 1
    if e >= n or not (atr[i] > 0): return np.nan, -1, np.nan
    p0 = o[e] * (1 + side * slip); d = k * atr[i]
    stop = p0 - side * d; tp1 = p0 + side * 2 * d; tp2 = p0 + side * 4 * d; tpx = p0 + side * tpr * d
    pnl = 0.0; fees = fee; w = 1.0; got1 = False; last = min(e + maxbars - 1, n - 1); j = e
    while j <= last:
        if mode == 2 and mirror >= 0 and j == mirror + 1:
            pnl += w * side * (o[j] * (1 - side * slip) / p0 - 1); fees += w * fee; w = 0.0; break
        hit = (l[j] <= stop) if side == 1 else (h[j] >= stop)
        if hit:
            px = min(o[j], stop) if side == 1 else max(o[j], stop)
            pnl += w * side * (px * (1 - side * slip) / p0 - 1); fees += w * fee; w = 0.0; break
        if mode == 0:
            if not got1 and ((side == 1 and h[j] >= tp1) or (side == -1 and l[j] <= tp1)):
                pnl += 0.5 * side * (tp1 / p0 - 1); fees += 0.5 * fee; w = 0.5; got1 = True
            if got1 and ((side == 1 and h[j] >= tp2) or (side == -1 and l[j] <= tp2)):
                pnl += w * side * (tp2 / p0 - 1); fees += w * fee; w = 0.0; break
        elif mode == 1:
            if (side == 1 and h[j] >= tpx) or (side == -1 and l[j] <= tpx):
                pnl += side * (tpx / p0 - 1); fees += fee; w = 0.0; break
        pnl -= w * side * fund[j]
        if j == last:
            pnl += w * side * (c[j] * (1 - side * slip) / p0 - 1); fees += w * fee; w = 0.0; break
        if got1: stop = p0
        j += 1
    net = pnl - fees
    return net / (d / p0), j, net


def run_trades(M: dict, coin: str, idx, sides, k=1.5, mode=0, tpr=2.0, mirror=None, seg=None) -> pd.DataFrame:
    """Signals (bar index, side) in time order -> trades, one open trade per coin."""
    m = M[coin]; out = []; busy = -1; slip = SLIP[coin]
    order = np.argsort(idx, kind="stable")
    for q in order:
        i = int(idx[q]); s = int(sides[q])
        if i <= busy: continue
        if seg is not None and not (seg[0] <= m["day"][i] <= seg[1]): continue
        mi = -1 if mirror is None else int(mirror[q])
        R, j, net = _sim(m["o"], m["h"], m["l"], m["c"], m["fund"], m["atr"], i, s, k, mode, tpr, slip, FEE, mi, MAXBARS)
        if not np.isfinite(R): continue
        busy = j; out.append((coin, i, int(m["b"][i]), int(m["day"][i]), s, R, net, j))
    return pd.DataFrame(out, columns=["coin", "i", "b", "day", "side", "R", "net", "exit_i"])


def daily(tr: pd.DataFrame, seg) -> np.ndarray:
    s = np.zeros(seg[1] - seg[0] + 1)
    if len(tr): np.add.at(s, tr["day"].to_numpy() - seg[0], tr["R"].to_numpy())
    return s


def boot_p(x: np.ndarray, reps=5000, block=5.0, seed=11) -> float:
    """One-sided stationary-bootstrap p for mean > 0 (Politis-Romano), centred series."""
    n = len(x)
    if n < 5 or x.std() == 0: return 1.0
    rng = np.random.default_rng(seed); y = x - x.mean(); p = 1.0 / block
    idx = np.empty((reps, n), np.int64); idx[:, 0] = rng.integers(0, n, reps)
    jump = rng.random((reps, n)) < p; newi = rng.integers(0, n, (reps, n))
    for t in range(1, n): idx[:, t] = np.where(jump[:, t], newi[:, t], (idx[:, t - 1] + 1) % n)
    bm = y[idx].mean(1)
    return float((np.sum(bm >= x.mean()) + 1) / (reps + 1))


def dsr(x: np.ndarray, n_trials: int, var_sr: float) -> float:
    """Deflated Sharpe ratio (Bailey & Lopez de Prado 2014) on a daily series, non-annualised."""
    T = len(x)
    if T < 10 or x.std() == 0: return 0.0
    sr = x.mean() / x.std(ddof=1); g3 = float(pd.Series(x).skew()); g4 = float(pd.Series(x).kurt()) + 3
    em = 0.5772156649
    sr0 = np.sqrt(var_sr) * ((1 - em) * norm.ppf(1 - 1 / n_trials) + em * norm.ppf(1 - 1 / (n_trials * np.e)))
    den = np.sqrt(max(1e-12, 1 - g3 * sr + (g4 - 1) / 4 * sr ** 2))
    return float(norm.cdf((sr - sr0) * np.sqrt(T - 1) / den))


def summ(tr: pd.DataFrame, seg) -> dict:
    x = daily(tr, seg); n = len(tr)
    r = {"trades": n, "hit": float((tr.R > 0).mean()) if n else None, "mean_R": float(tr.R.mean()) if n else None,
         "total_R": float(tr.R.sum()) if n else 0.0, "p": boot_p(x) if n >= 5 else 1.0,
         "sharpe_daily": float(x.mean() / x.std(ddof=1)) if x.std() > 0 else 0.0,
         "by_coin": {c: {"trades": int((tr.coin == c).sum()), "mean_R": float(tr[tr.coin == c].R.mean()) if (tr.coin == c).any() else None} for c in COINS} if n else {}}
    if n:
        mid = seg[0] + (seg[1] - seg[0] + 1) // 2
        r["half_total_R"] = [float(tr[tr.day < mid].R.sum()), float(tr[tr.day >= mid].R.sum())]
    return r
