"""Herd states: the vocabulary of the state -> action table. Shared by the backtest panel and the live sweep."""
from __future__ import annotations

import numpy as np

STATE_ORDER = ["FLIP_LONG", "LONG_RISING", "LONG_STEADY", "LONG_FADING", "SPLIT",
               "SHORT_FADING", "SHORT_STEADY", "SHORT_RISING", "FLIP_SHORT"]
P_HI, P_LO = 0.60, 0.40
DP_THR = 0.02       # lean change over the last bar that counts as rising or fading
FLIP_PREV = 0.50    # a flip: one bar ago the lean was on the other side of 50%
ER_N = 20           # efficiency-ratio window in bars: trend vs chop
ER_TREND = 0.30


def ema(x, n):
    a = 2 / (n + 1)
    out = np.empty(len(x))
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def state_of(p, pprev, dp):
    if p >= P_HI:
        if pprev is not None and pprev <= FLIP_PREV:
            return "FLIP_LONG"
        if dp >= DP_THR:
            return "LONG_RISING"
        if dp <= -DP_THR:
            return "LONG_FADING"
        return "LONG_STEADY"
    if p <= P_LO:
        if pprev is not None and pprev >= 1 - FLIP_PREV:
            return "FLIP_SHORT"
        if dp <= -DP_THR:
            return "SHORT_RISING"       # the lean is falling: shorts piling in
        if dp >= DP_THR:
            return "SHORT_FADING"
        return "SHORT_STEADY"
    return "SPLIT"


def efficiency_ratio(closes):
    win = np.asarray(closes[-(ER_N + 1):], float)
    if len(win) < ER_N + 1:
        return None
    return float(abs(win[-1] - win[0]) / max(1e-12, np.abs(np.diff(win)).sum()))
