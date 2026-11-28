"""Decision-bar panel: one row per timeframe bar close with herd features and the next bar's return."""
from __future__ import annotations
from bisect import bisect_right
import numpy as np
import lab as LB
E = LB.E

TFS = ["30m", "1h", "4h"]
STATE_ORDER = ["FLIP_LONG", "LONG_RISING", "LONG_STEADY", "LONG_FADING", "SPLIT",
               "SHORT_FADING", "SHORT_STEADY", "SHORT_RISING", "FLIP_SHORT"]
P_HI, P_LO = 0.60, 0.40
DP_THR = 0.02          # lean change over the last bar that counts as "rising" or "fading"
FLIP_PREV = 0.50       # a flip: the lean was on the other side of 50% one bar ago
ER_N = 20              # efficiency-ratio window (bars) for trend vs chop
ER_TREND = 0.30
FUND_BIG = 0.0         # funding sign split


def ema(x, n):
    a = 2 / (n + 1)
    out = np.empty(len(x)); out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def state_of(p, pprev, dp):
    if p >= P_HI:
        if pprev is not None and pprev <= FLIP_PREV: return "FLIP_LONG"
        if dp >= DP_THR: return "LONG_RISING"
        if dp <= -DP_THR: return "LONG_FADING"
        return "LONG_STEADY"
    if p <= P_LO:
        if pprev is not None and pprev >= 1 - FLIP_PREV: return "FLIP_SHORT"
        if dp <= -DP_THR: return "SHORT_RISING"     # lean is falling = shorts piling in
        if dp >= DP_THR: return "SHORT_FADING"
        return "SHORT_STEADY"
    return "SPLIT"


def build(L, herd, coin, tf, min_voters):
    m = L.mk[coin]
    bars = E.tf_bars(m, tf)
    A = E.atr(bars)
    tfms = E.TF_MS[tf]
    c = bars["c"]
    e10, e30 = ema(c, 10), ema(c, 30)
    gidx = {int(t): i for i, t in enumerate(L.grid)}
    h = herd[coin]
    rows = []
    for bi in range(ER_N + 1, len(bars["t"]) - 1):
        t_c = int(bars["t"][bi] + tfms)
        if t_c < L.t_lo + tfms or t_c + tfms > L.t_hi:
            continue
        gi = gidx.get(t_c); gp = gidx.get(t_c - tfms)
        if gi is None or gp is None:
            continue
        p, pp = h["p"][gi], h["p"][gp]
        nv = int(h["nv"][gi])
        if np.isnan(p) or nv < min_voters or np.isnan(pp):
            continue
        dp = float(p - pp)
        net, gross = h["net"][gi], h["gross"][gi]
        win = c[bi - ER_N:bi + 1]
        er = abs(win[-1] - win[0]) / max(1e-12, np.abs(np.diff(win)).sum())
        fi = bisect_right(m.f_t, t_c) - 1
        fund = float(m.f_r[fi]) if fi >= 0 else 0.0
        o_next, c_next = float(bars["o"][bi + 1]), float(bars["c"][bi + 1])
        rows.append(dict(
            coin=coin, t=t_c, p=float(p), pprev=float(pp), dp=dp, nv=nv, pc=float(h["pc"][gi]) if not np.isnan(h["pc"][gi]) else np.nan,
            size=float(net / gross) if gross > 0 else np.nan, fund=fund, er=float(er),
            trend=1 if e10[bi] > e30[bi] else -1, state=state_of(float(p), float(pp), dp),
            regime="TREND" if er >= ER_TREND else "CHOP", fsign="FUND+" if fund > 0 else "FUND-",
            fwd=c_next / o_next - 1.0, oc_gap=o_next / float(c[bi]) - 1.0, atr=float(A[bi] / c[bi]) if not np.isnan(A[bi]) else np.nan,
            oos=t_c >= L.t_mid,
        ))
    return rows
