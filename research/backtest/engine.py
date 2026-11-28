"""Herd-of-Top-Traders backtest engine.

Reads research/backtest/raw/ (written by fetch.py) and produces
research/backtest/results.json plus compact series for the site.

Everything here is reconstruction from public data:
  * wallet positions come from public fills (exact, via startPosition)
  * the herd at time t ranks wallets by realised PnL over the PRIOR 7 days only
  * candles are Hyperliquid's own 15m candles; coarser timeframes are built from them
  * fees, slippage, funding and 10x liquidation are all charged
No number in the output is typed in by hand.
"""

from __future__ import annotations

import os

import json
import math
import random
import sys
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.bars import atr, tf_bars as _tf_bars  # noqa: E402
from app.fills import PositionTape  # noqa: E402
from app.lean import equity_shrink, skill_weight, conviction  # noqa: E402

RAW = Path(os.environ.get("HERD_RAW") or (Path(__file__).resolve().parent / "raw"))
MIN = 60_000
M15 = 15 * MIN
H1 = 60 * MIN
DAY = 24 * H1
TF_MS = {"30m": 30 * MIN, "1h": H1, "4h": 4 * H1, "1d": DAY}

# ---- pre-registered parameters (set before looking at any result) ---------
LOOKBACK_MS = 7 * DAY          # rank wallets on realised PnL over the prior 7 days
TOP_FRAC = 0.25                # top quarter of the covered pool, PnL > 0
MIN_VOTERS = 5                 # pool is a ~16% random sample of active wallets, so the live floor of 8 scales to about 5
P_LONG, P_SHORT = 0.60, 0.40   # herd-lean thresholds used by the calibration table and the live verdict words
# The trading rule (pre-committed before this backtest was run, never tuned): at most ONE trade per UTC day per coin and timeframe,
# and only on a high-conviction herd lean. The first decision bar of the day that clears the bar is the trade; nothing else that day.
CAP_P_LONG, CAP_P_SHORT = 0.75, 0.25
DAILY_CAP = 1
from app.strategy import (LEVERAGE, TAKER_FEE, SLIP, SL_ATR, SL_MIN, SL_CAP_OF_LIQ, START_EQUITY,  # noqa: E402
                          VARIANT_SPECS)
MAKER_FEE = 0.00015           # post-only limit entries and limit targets
ENTRY_MODE = os.environ.get("HERD_ENTRY", "limit")   # "limit" (final rule: post-only limit, unfilled = no trade) or "market" (the old taker entry)
MAX_HOLD_BARS = 12             # time stop, in bars of the decision timeframe
N_RANDOM = int(os.environ.get("HERD_RANDOM", "200"))  # random-direction runs per cell
VARIANTS = tuple(VARIANT_SPECS)
VARIANT_LABEL = {k: v["label"] for k, v in VARIANT_SPECS.items()}


@dataclass
class Market:
    coin: str
    t: np.ndarray          # 15m open times, ms
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    max_lev: float
    f_t: np.ndarray        # funding timestamps
    f_r: np.ndarray        # hourly funding rate (fraction)

    @property
    def liq_dist(self) -> float:
        mmr = 1.0 / (2.0 * self.max_lev)
        return 1.0 / LEVERAGE - mmr


def load_market() -> tuple[dict[str, Market], dict[str, Any]]:
    raw = json.loads((RAW / "market.json").read_text())
    out = {}
    for coin, d in raw["assets"].items():
        cs = sorted(d["candles_15m"], key=lambda x: x["t"])
        # drop the still-forming last candle
        cs = [c for c in cs if c["T"] <= raw["fetched_ms"] + 1000]
        fr = sorted(d["funding"], key=lambda x: x["time"])
        out[coin] = Market(
            coin=coin,
            t=np.array([c["t"] for c in cs], dtype=np.int64),
            o=np.array([float(c["o"]) for c in cs]), h=np.array([float(c["h"]) for c in cs]),
            l=np.array([float(c["l"]) for c in cs]), c=np.array([float(c["c"]) for c in cs]),
            max_lev=float(d["max_leverage"]),
            f_t=np.array([int(x["time"]) for x in fr], dtype=np.int64),
            f_r=np.array([float(x["fundingRate"]) for x in fr]),
        )
    return out, raw


# ---------------------------------------------------------------- herd state
@dataclass
class Wallet:
    addr: str
    equity: float
    cover_start: int
    cover_end: int
    pnl_t: np.ndarray
    pnl_cum: np.ndarray
    tapes: dict[str, PositionTape]


def load_wallets(start_ms: int, now_ms: int) -> tuple[list[Wallet], dict[str, Any]]:
    wallets: list[Wallet] = []
    q = {"n_files": 0, "truncated": 0, "no_fills": 0, "asset_fills": 0,
         "chain_checked": 0, "chain_mismatch": 0}
    for p in sorted((RAW / "wallets").glob("*.json")):
        r = json.loads(p.read_text())
        q["n_files"] += 1
        if not r["n_fills"]:
            q["no_fills"] += 1
        cover_start = start_ms if not r["truncated"] else int(r["first_ms"])
        cover_end = now_ms if not r["truncated"] else int(r["last_ms"])
        if r["truncated"]:
            q["truncated"] += 1
        pnl = r["pnl"]
        pt = np.array([x[0] for x in pnl], dtype=np.int64)
        pc = np.cumsum([x[1] for x in pnl]) if pnl else np.zeros(0)
        tapes = {}
        for coin in ("HYPE", "SOL"):
            rows = [x for x in r["asset"] if x[1] == coin]
            q["asset_fills"] += len(rows)
            for a, b in zip(rows, rows[1:]):   # does the fill chain add up?
                q["chain_checked"] += 1
                if abs((a[4] + a[2]) - b[4]) > max(1e-6, 1e-4 * abs(a[2])):
                    q["chain_mismatch"] += 1
            tapes[coin] = PositionTape(r["asset"], coin, end_position=r["end_position"].get(coin, 0.0))
        wallets.append(Wallet(r["address"], float(r["equity"]), cover_start, cover_end, pt, pc, tapes))
    return wallets, q


def trailing_pnl(w: Wallet, t: int) -> float:
    i1 = bisect_right(w.pnl_t, t)
    i0 = bisect_right(w.pnl_t, t - LOOKBACK_MS)
    if i1 == 0:
        return 0.0
    hi = w.pnl_cum[i1 - 1]
    lo = w.pnl_cum[i0 - 1] if i0 > 0 else 0.0
    return float(hi - lo)


def herd_series(wallets: list[Wallet], mk: dict[str, Market], grid: np.ndarray,
                top_frac: float = TOP_FRAC, rank_mode: str = "rolling", weighting: str = "quality") -> dict[str, dict[str, np.ndarray]]:
    """P(long), voter count and net notional at every grid time, per coin.

    rank_mode "rolling": rank on the prior 7 days (the honest one).
    rank_mode "lookahead": rank on PnL over the WHOLE test window (the bias, for contrast).
    """
    n = len(grid)
    out = {c: {"p": np.full(n, np.nan), "nv": np.zeros(n, dtype=int), "net": np.zeros(n),
               "nl": np.zeros(n, dtype=int), "ns": np.zeros(n, dtype=int)} for c in mk}
    full_pnl = None
    if rank_mode == "lookahead":
        t_lo, t_hi = int(grid[0]), int(grid[-1])
        full_pnl = {w.addr: trailing_pnl_range(w, t_lo, t_hi) for w in wallets}
    for gi, t in enumerate(grid):
        t = int(t)
        cov = [w for w in wallets if w.cover_start <= t - LOOKBACK_MS and w.cover_end >= t]
        if not cov:
            continue
        if rank_mode == "rolling" and weighting == "quality":
            # quality mode ranks and weights on ROI % of the prior 7 days (return on account value), never on dollars; accounts under $2,000 are dust and excluded
            sc = [(100.0 * trailing_pnl(w, t) / w.equity, w) for w in cov if w.equity >= 2_000.0]
        elif rank_mode == "rolling":
            sc = [(trailing_pnl(w, t), w) for w in cov]
        else:
            sc = [(full_pnl[w.addr], w) for w in cov]
        sc.sort(key=lambda x: -x[0])
        k = max(1, int(round(top_frac * len(sc))))
        top = [(s, w) for s, w in sc[:k] if s > 0]
        for coin, m in mk.items():
            ci = bisect_right(m.t, t - 1) - 1   # last 15m candle opening before t
            if ci < 0:
                continue
            px = float(m.c[ci]) if m.t[ci] + M15 <= t else float(m.o[ci])
            wl = ws = 0.0
            nl = ns = 0
            net = 0.0
            for s, w in top:
                pos = w.tapes[coin].at(t)
                if not pos:
                    continue
                ntl = pos * px
                # quality only: the vote never depends on account or position size ("legacy" keeps the old size weights for the comparison table)
                wt = skill_weight(s) if weighting == "quality" else skill_weight(s) * equity_shrink(w.equity) * conviction(ntl, w.equity)
                net += ntl
                if pos > 0:
                    nl += 1
                    wl += wt
                else:
                    ns += 1
                    ws += wt
            o = out[coin]
            o["nv"][gi], o["nl"][gi], o["ns"][gi], o["net"][gi] = nl + ns, nl, ns, net
            if wl + ws > 0:
                o["p"][gi] = wl / (wl + ws)
    return out


def trailing_pnl_range(w: Wallet, t0: int, t1: int) -> float:
    i1 = bisect_right(w.pnl_t, t1)
    i0 = bisect_right(w.pnl_t, t0)
    if i1 == 0:
        return 0.0
    return float(w.pnl_cum[i1 - 1] - (w.pnl_cum[i0 - 1] if i0 > 0 else 0.0))


# ---------------------------------------------------------------- bars
def tf_bars(m: Market, tf: str) -> dict[str, np.ndarray]:
    return _tf_bars(m.t, m.o, m.h, m.l, m.c, tf)


# ---------------------------------------------------------------- simulation
@dataclass
class Trade:
    t_in: int
    t_out: int
    dir: int
    ret: float            # fraction of equity at entry
    bars_held: float
    reason: str
    liquidated: bool = False
    # detail, for the worked examples (all prices in USD, costs as fractions of notional)
    coin: str = ""
    entry_px: float = 0.0
    entry_fill: float = 0.0
    sl_px: float = 0.0
    tp_px: list = field(default_factory=list)
    liq_px: float = 0.0
    R: float = 0.0
    legs: list = field(default_factory=list)    # (reason, price, share of position)
    fee_frac: float = 0.0
    slip_frac: float = 0.0
    fund_frac: float = 0.0                       # signed: positive = paid
    gross_frac: float = 0.0


def funding_between(m: Market, t0: int, t1: int) -> float:
    """Sum of hourly funding rates stamped in (t0, t1]. Longs pay positive funding."""
    i0 = bisect_right(m.f_t, t0)
    i1 = bisect_right(m.f_t, t1)
    return float(m.f_r[i0:i1].sum())


def simulate_trade(m: Market, i_start: int, d: int, R: float, variant: str, max_i15: int, tf_ms: int,
                   flip_i15: Optional[int], limit_px: Optional[float] = None) -> tuple[Trade, int]:
    """Run one position. Entry at the open of 15m candle `i_start`.

    Exits, in the order they are checked inside each candle (worst case first):
      1. liquidation price touched  -> lose the whole margin
      2. stop touched               -> exit at the stop (stop wins a same-candle tie with a target)
      3. targets touched            -> partial or full exit at the target price
    Between candles: trailing stop moves (from the PRIOR candle's extreme), then the time stop
    (`max_i15`) and the herd-flip exit (`flip_i15`) fire at the next candle's open.
    Returns (trade, index of the first 15m candle on which a new position may be opened).
    """
    slip = SLIP[m.coin]
    lim = limit_px is not None                 # a filled post-only limit: price is the limit, maker fee, no entry slippage, targets are resting limits too
    entry_raw = float(limit_px) if lim else float(m.o[i_start])
    entry = entry_raw if lim else entry_raw * (1 + d * slip)
    liq_px = entry_raw * (1 - d * m.liq_dist)
    sl = entry * (1 - d * R)
    sl0 = sl
    spec = VARIANT_SPECS[variant]
    tps: list[tuple[float, float]] = [(entry * (1 + d * r * R), frac) for r, frac in spec["tps"]]
    all_tps = [t[0] for t in tps]
    trail, be_after_first = spec["trail"], spec["be"]
    legs_log: list = []
    remaining, pnl, fees = 1.0, 0.0, (MAKER_FEE if lim else TAKER_FEE)        # pnl as fraction of position notional
    hwm, trail_on, n_done = entry, False, 0
    reason, liquidated = "", False
    ex_i, t_exit, flat_from = len(m.t) - 1, int(m.t[-1]) + M15, len(m.t)

    slip_paid = 0.0 if lim else slip          # entry slippage, as a fraction of notional

    def leg(frac: float, px: float, why: str = "") -> float:
        nonlocal fees, slip_paid
        maker = lim and why == "target"
        fees += (MAKER_FEE if maker else TAKER_FEE) * frac
        slip_paid += (0.0 if maker else slip) * frac
        legs_log.append((why, px, frac))
        return frac * d * (px * (1 - d * (0.0 if maker else slip)) - entry) / entry

    i = i_start
    while True:
        if i >= len(m.t):                       # ran out of data: mark out at the last close
            pnl += leg(remaining, float(m.c[-1]), "end of data"); remaining = 0.0; reason = "end of data"
            ex_i, t_exit, flat_from = len(m.t) - 1, int(m.t[-1]) + M15, len(m.t)
            break
        if i > i_start and ((flip_i15 is not None and i >= flip_i15) or i >= max_i15):
            reason = "herd flipped" if (flip_i15 is not None and i >= flip_i15) else "time stop"
            pnl += leg(remaining, float(m.o[i]), reason); remaining = 0.0
            ex_i, t_exit, flat_from = i, int(m.t[i]), i
            break
        hi, lo = float(m.h[i]), float(m.l[i])
        adverse = lo if d > 0 else hi
        favour = hi if d > 0 else lo
        if (d > 0 and adverse <= liq_px) or (d < 0 and adverse >= liq_px):
            pnl, remaining, liquidated, reason = -(1.0 / LEVERAGE) / 1.0, 0.0, True, "liquidated"
            ex_i, t_exit, flat_from = i, int(m.t[i]) + M15, i + 1
            break
        if (d > 0 and lo <= sl) or (d < 0 and hi >= sl):
            reason = "stop" if n_done == 0 and not trail_on else "stop after profit booked"
            pnl += leg(remaining, sl, reason); remaining = 0.0
            ex_i, t_exit, flat_from = i, int(m.t[i]) + M15, i + 1
            break
        while tps and remaining > 1e-9 and not (lim and i == i_start) and ((d > 0 and hi >= tps[0][0]) or (d < 0 and lo <= tps[0][0])):
            px, frac = tps.pop(0)
            frac = min(frac, remaining)
            pnl += leg(frac, px, "target")
            remaining -= frac
            n_done += 1
            if be_after_first and n_done == 1:
                sl = entry * (1 + d * 2 * (TAKER_FEE + slip))
        if remaining < 1e-9:
            reason = "target"
            ex_i, t_exit, flat_from = i, int(m.t[i]) + M15, i + 1
            break
        if trail:
            hwm = max(hwm, favour) if d > 0 else min(hwm, favour)
            if d * (hwm - entry) / entry >= R:
                trail_on = True
            if trail_on:
                new_sl = hwm * (1 - d * R)
                sl = max(sl, new_sl) if d > 0 else min(sl, new_sl)
        i += 1
    fund = funding_between(m, int(m.t[i_start]), t_exit)   # on full notional: small overstatement after partial exits
    gross = pnl
    if liquidated:
        ret = -1.0
        legs_log = [("liquidated", liq_px, 1.0)]
    else:
        pnl = pnl - d * fund - fees
        ret = max(pnl * LEVERAGE, -1.0)
    held = (t_exit - int(m.t[i_start])) / tf_ms
    return Trade(int(m.t[i_start]), t_exit, d, ret, held, reason, liquidated, m.coin, entry_raw, entry, sl0,
                 all_tps, liq_px, R, legs_log, fees, slip_paid, d * fund, gross), flat_from


def decision_list(m: Market, tf: str, p_series: np.ndarray, nv_series: np.ndarray, grid: np.ndarray,
                  t_from: int, t_to: int, p_hi: Optional[float] = None, p_lo: Optional[float] = None) -> tuple[dict[str, np.ndarray], np.ndarray, list[tuple[int, int, int]]]:
    """(bi, i_entry, herd_signal) for every decision bar inside [t_from, t_to]."""
    bars = tf_bars(m, tf)
    A = atr(bars)
    tfms = TF_MS[tf]
    per = tfms // M15
    gidx = {int(t): i for i, t in enumerate(grid)}
    out = []
    for bi in range(len(bars["t"]) - 1):
        t_close = int(bars["t"][bi] + tfms)
        if t_close < t_from or t_close + tfms > t_to:
            continue
        gi = gidx.get(t_close)
        if gi is None:
            continue
        p, nv = p_series[gi], nv_series[gi]
        sig = 0
        if not np.isnan(p) and nv >= MIN_VOTERS:
            hi_, lo_ = (P_LONG if p_hi is None else p_hi), (P_SHORT if p_lo is None else p_lo)
            sig = 1 if p >= hi_ else (-1 if p <= lo_ else 0)
        out.append((bi, int(bars["i15"][bi] + per), sig))
    return bars, A, out


def ema_array(x: np.ndarray, n: int) -> np.ndarray:
    a = 2.0 / (n + 1.0); out = np.empty_like(x, dtype=float); out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def make_gate(m: Market, n: int = 200):
    """Trend gate: longs only above, shorts only below the 4h EMA(n), using only 4h bars that have closed by the decision time."""
    b4 = tf_bars(m, "4h"); e = ema_array(b4["c"], n); t4 = b4["t"] + TF_MS["4h"]; c4 = b4["c"]

    def gate(t_close: int, s: int) -> bool:
        k = int(np.searchsorted(t4, t_close, side="right")) - 1
        if k < n // 2:
            return False
        return (s > 0 and c4[k] > e[k]) or (s < 0 and c4[k] < e[k])
    return gate


def make_pool_level(m: Market, bars, A, k_atr: float = 1.5, off_atr: float = 0.1):
    """Smart-money limit: just beyond the nearest stop pool (prior-day or today's high/low) if it lies within k_atr ATR of the close, else the plain close."""
    def level(bi: int, s: int, t_close: int) -> float:
        c = float(bars["c"][bi]); a = float(A[bi])
        d0 = (t_close // DAY) * DAY
        i1 = int(np.searchsorted(m.t, t_close)); ia = int(np.searchsorted(m.t, d0 - DAY)); ib = int(np.searchsorted(m.t, d0))
        pools = []
        if ib > ia:
            pools += [float(m.l[ia:ib].min())] if s > 0 else [float(m.h[ia:ib].max())]
        if i1 > ib:
            pools += [float(m.l[ib:i1].min())] if s > 0 else [float(m.h[ib:i1].max())]
        cand = [p for p in pools if (p < c if s > 0 else p > c) and abs(c - p) <= k_atr * a]
        if not cand:
            return c
        p = max(cand) if s > 0 else min(cand)
        return p - s * off_atr * a
    return level


def run_strategy(m: Market, tf: str, bars, A, decisions: list[tuple[int, int, int]], variant: str,
                 mode: str = "follow", rng: Optional[random.Random] = None, daily_cap: Optional[int] = None,
                 entry: Optional[str] = None, gate=None, level=None, fill_mult: float = 1.0, counts: Optional[dict] = None) -> list[Trade]:
    """mode: follow | fade | random (coin-flip direction wherever the herd had a signal) |
    always_long | always_short (every bar, herd ignored)."""
    tfms = TF_MS[tf]
    per = tfms // M15
    sigs = []
    for bi, ie, s in decisions:
        if mode == "fade":
            s = -s
        elif mode == "random" and s != 0:
            s = 1 if rng.random() < 0.5 else -1
        elif mode == "always_long":
            s = 1
        elif mode == "always_short":
            s = -1
        sigs.append((bi, ie, s))
    trades: list[Trade] = []
    flat_from = 0
    k = 0
    per_day: dict[int, int] = {}
    entry = entry or ENTRY_MODE
    fill_n = int(max(1, min(TF_MS[tf] if TF_MS[tf] >= H1 else H1, 8 * H1) * fill_mult // M15))
    while k < len(sigs):
        bi, ie, s = sigs[k]
        if s == 0 or ie < flat_from or np.isnan(A[bi]) or ie >= len(m.t):
            k += 1
            continue
        t_close = int(bars["t"][bi] + tfms)
        if gate is not None and not gate(t_close, s):
            k += 1
            continue
        if daily_cap is not None and per_day.get(int(m.t[ie]) // DAY, 0) >= daily_cap:
            k += 1
            continue
        lim_px, j_in = None, ie
        if entry == "limit":
            lim_px = float(level(bi, s, t_close)) if level is not None else float(bars["c"][bi])
            if counts is not None:
                counts["orders"] = counts.get("orders", 0) + 1
            j_in = None
            for j in range(ie, min(ie + fill_n, len(m.t))):          # strict trade-through: the price must go past the limit
                if (s > 0 and m.l[j] < lim_px) or (s < 0 and m.h[j] > lim_px):
                    j_in = j
                    break
            if j_in is None:                                           # not filled: no trade, the day's one slot stays free
                k += 1
                continue
            if counts is not None:
                counts["fills"] = counts.get("fills", 0) + 1
        if daily_cap is not None:
            per_day[int(m.t[j_in]) // DAY] = per_day.get(int(m.t[j_in]) // DAY, 0) + 1
        R = A[bi] / bars["c"][bi] * SL_ATR
        R = max(SL_MIN, min(R, SL_CAP_OF_LIQ * m.liq_dist))
        max_i = j_in + MAX_HOLD_BARS * per
        flip_i = None
        for bj, ij, sj in sigs[k + 1:]:
            if ij >= max_i:
                break
            if ij > j_in and sj == -s and mode not in ("always_long", "always_short"):
                flip_i = ij
                break
        tr, flat_from = simulate_trade(m, j_in, s, R, variant, max_i, tfms, flip_i, limit_px=lim_px)
        trades.append(tr)
        k += 1
    return trades


def stats_from_trades(trades: list[Trade], span_days: float) -> dict[str, Any]:
    n = len(trades)
    if n == 0:
        return {"n": 0, "win_rate": None, "profit_factor": None, "total_return": 0.0, "max_dd": 0.0,
                "avg_trade": None, "liquidations": 0, "sharpe": None, "avg_hold_bars": None}
    rets = np.array([t.ret for t in trades])
    wins = rets[rets > 0]
    losses = rets[rets <= 0]
    eq = np.cumprod(1 + rets)
    peak = np.maximum.accumulate(np.concatenate([[1.0], eq]))[1:]
    dd = float(((eq - peak) / peak).min())
    gl = -losses.sum()
    pf = float(wins.sum() / gl) if gl > 0 else None
    # per-trade Sharpe scaled to trades per year; only reported with enough trades
    sharpe = None
    if n >= 30 and rets.std() > 0:
        per_year = n / span_days * 365.0
        sharpe = float(rets.mean() / rets.std() * math.sqrt(per_year))
    aw = float(wins.mean()) if len(wins) else None
    al = float(-losses.mean()) if len(losses) else None
    return {"n": n, "win_rate": float((rets > 0).mean()), "profit_factor": pf, "avg_win": aw, "avg_loss": al, "payoff": (aw / al) if (aw and al) else None,
            "total_return": float(eq[-1] - 1), "max_dd": dd, "avg_trade": float(rets.mean()),
            "liquidations": int(sum(t.liquidated for t in trades)), "sharpe": sharpe,
            "avg_hold_bars": float(np.mean([t.bars_held for t in trades]))}
