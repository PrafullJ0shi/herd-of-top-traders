"""Timeframe bars and ATR built from 15-minute candles. Shared by the backtest and the live plan."""

from __future__ import annotations

import numpy as np

M15 = 15 * 60_000
TF_MS = {"30m": 30 * 60_000, "1h": 60 * 60_000, "4h": 4 * 60 * 60_000, "1d": 24 * 60 * 60_000}


def tf_bars(t: np.ndarray, o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray, tf: str) -> dict[str, np.ndarray]:
    """Complete bars only, aligned to UTC multiples of the timeframe."""
    ms = TF_MS[tf]
    per = ms // M15
    bucket = t // ms
    uniq, idx = np.unique(bucket, return_index=True)
    ends = list(idx[1:]) + [len(t)]
    t0, bo, bh, bl, bc, i15 = [], [], [], [], [], []
    for u, a, b in zip(uniq, idx, ends):
        if b - a != per:
            continue
        t0.append(int(u * ms)); bo.append(o[a]); bh.append(h[a:b].max()); bl.append(l[a:b].min()); bc.append(c[b - 1]); i15.append(a)
    return {"t": np.array(t0, dtype=np.int64), "o": np.array(bo), "h": np.array(bh), "l": np.array(bl),
            "c": np.array(bc), "i15": np.array(i15, dtype=int)}


def atr(bars: dict[str, np.ndarray], n: int = 14) -> np.ndarray:
    """Simple mean true range over the last n CLOSED bars, including the bar at each index."""
    h, l, c = bars["h"], bars["l"], bars["c"]
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    out = np.full(len(tr), np.nan)
    for i in range(n, len(tr)):
        out[i] = tr[i - n + 1:i + 1].mean()
    return out
