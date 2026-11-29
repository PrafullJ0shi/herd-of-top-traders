"""Wallet-quality screen. Pure maths, no I/O, shared by the live sweep and the backtest.

Every rule looks only at data stamped at or before the decision time `t` (a trailing window),
so the backtest cannot peek. Thresholds are set here, once, before any result was looked at.

A wallet is kept only if it passes ALL of these. Each rejected wallet is counted under the FIRST
reason it failed, in the order of REASONS, so the counts add up.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np

HOUR = 3_600_000
DAY = 24 * HOUR
WINDOW = 7 * DAY

# ---- thresholds (pre-registered) -----------------------------------------------------------
MM_FILLS_PER_DAY = 1000.0      # market-maker or HLP-like: more fills than this per day
HERD_VERSION = 2                # 1 = original maker-based filter (44 strict traders); 2 = maker-neutral filter (123), live from the sweep of 29 Nov 2026
MAKER_AS_REJECT = False       # limit-order use is never a reject (it is good practice); kept as a switch only so the old behaviour can be reproduced in an audit
MM_MAKER_SHARE = 0.70          # when the maker flag is known: mostly resting orders
MM_MEDIAN_HOLD_MIN = 10.0      # when round trips are known: median hold under this many minutes
ONE_HIT_SHARE = 0.50           # best single hour of PnL is more than half of all gross profit
MIN_TRADES = 5                 # hourly PnL buckets with a result
MIN_ACTIVE_DAYS = 3
MIN_POSITIVE_DAY_SHARE = 0.50
MAX_DD_OF_PROFIT = 1.0         # drawdown of the realised curve must stay under the profit made
HEDGE_RATIO = (0.5, 2.0)       # opposite HYPE and SOL positions with notional ratio inside this
HEDGE_NET_OVER_GROSS = 0.15    # all-coin net/gross below this = delta-neutral (live only)
UNREALISED_SHARE = 0.50        # open profit above this share of the month's gain (live only)
FLOW_RATIO = 0.50              # net deposits or withdrawals above this share of equity (live only)
WASH_TURNOVER = 30.0           # monthly volume over equity ...
WASH_BPS = 1.0                 # ... with less than this many bps of profit per $ traded
LINK_MIN_MATCHES = 5           # same-price offsetting fills between two wallets ...
LINK_SHARE = 0.30              # ... that make up this share of the smaller wallet's fills
LINK_WINDOW_MS = 1_000
LINK_SIZE_TOL = 0.01

REASONS = (
    "tiny",            # equity below the floor (checked at the cohort filter)
    "wash",            # huge volume for almost no profit
    "market_maker",    # fills/day, maker share or hold time like a market maker or vault
    "hedger",          # offsetting positions, delta-neutral, or linked wallets
    "not_profitable",  # no net realised gain in the window
    "too_few_trades",
    "short_record",    # fewer than MIN_ACTIVE_DAYS active days
    "one_hit",         # profit sits in one hour of trading
    "inconsistent",    # most active days lost money, or drawdown above the profit
    "inflated",        # gain is mostly open (unrealised) profit
    "cash_flow",       # deposits or withdrawals distort the PnL
    "bot",             # fails the human test: no sleep gap, metronome timing, API-like sizes, high fill rate or maker share
)

# ---- human test (live only, pre-registered). Looks at the wallet's own fills over the screen window. ------------------
HUMAN_MIN_FILLS = 40           # the timing tests need this many fills to mean anything; fewer fills cannot be a bot loop
HUMAN_MAX_FPD = 100.0          # more fills per day than this is not a person clicking
HUMAN_MAX_MAKER = 0.50         # mostly resting orders
HUMAN_MIN_SLEEP_H = 4          # a person has a stretch of at least 4 hours of the day with almost no fills
HUMAN_QUIET_SHARE = 0.02       # an hour of the day is "quiet" when it holds under 2% of the fills
HUMAN_MIN_GAP_CV = 0.9         # coefficient of variation of the gaps between trading moments; a metronome is well below 1
HUMAN_MAX_SIZE_REPEAT = 0.35   # share of fills with the identical (coin, size): API-like order sizes


def human_stats(t: np.ndarray, sz: Sequence[str], coins: Sequence[str], sides: Optional[Sequence[str]] = None) -> dict:
    n = int(len(t))
    out: dict = {"n": n}
    if n < HUMAN_MIN_FILLS:
        out["enough"] = False
        return out
    out["enough"] = True
    if sides is not None and len(sides):
        out["buy_share"] = float(sum(1 for x in sides if x == "B") / len(sides))      # fills split evenly between buys and sells at a high rate = two-sided quoting
    hist = np.bincount(((t // HOUR) % 24).astype(int), minlength=24).astype(float)
    p = hist / hist.sum()
    nz = p[p > 0]
    out["hour_entropy"] = float(-(nz * np.log(nz)).sum() / np.log(24))
    out["top_hour_share"] = float(p.max())
    quiet = (p < HUMAN_QUIET_SHARE).astype(int)
    best = run = 0
    for k in range(48):                       # circular scan for the longest run of quiet hours
        run = run + 1 if quiet[k % 24] else 0
        best = max(best, min(run, 24))
    out["sleep_run_h"] = int(best)
    ut = np.unique(t // 1000)
    gaps = np.diff(ut).astype(float)
    out["gap_cv"] = float(gaps.std() / gaps.mean()) if len(gaps) >= 30 and gaps.mean() > 0 else None
    keys = [f"{c}|{s}" for c, s in zip(coins, sz)]
    _, cnt = np.unique(keys, return_counts=True)
    out["size_repeat"] = float(cnt.max() / n)
    return out


def human_reason(h: Optional[dict], maker: Optional[float], fills_per_day: float) -> Optional[str]:
    """None when the wallet looks like a person; otherwise the first bot-like trait found."""
    if fills_per_day > HUMAN_MAX_FPD:
        return "fill rate"
    if MAKER_AS_REJECT and maker is not None and maker > HUMAN_MAX_MAKER:
        return "maker share"
    if not h or not h.get("enough"):
        return None
    if h["sleep_run_h"] < HUMAN_MIN_SLEEP_H:
        return "no sleep gap"
    if h.get("gap_cv") is not None and h["gap_cv"] < HUMAN_MIN_GAP_CV:
        return "regular timing"
    if h["size_repeat"] > HUMAN_MAX_SIZE_REPEAT:
        return "API-like sizes"
    return None


@dataclass
class Verdict:
    ok: bool
    reason: Optional[str] = None
    score: float = 0.0
    total: float = 0.0
    stats: Optional[dict] = None


def window_stats(t: np.ndarray, v: np.ndarray, now: int, span_ms: int = WINDOW) -> dict:
    """Trailing-window statistics from fill-level net PnL events (closed PnL minus fee)."""
    lo = now - span_ms
    i0 = int(np.searchsorted(t, lo, side="right"))
    i1 = int(np.searchsorted(t, now, side="right"))
    tt, vv = t[i0:i1], v[i0:i1]
    n = len(tt)
    out = {"n_fills": n, "fills_per_day": n / (span_ms / DAY), "total": float(vv.sum()) if n else 0.0}
    if n == 0:
        out.update(buckets=0, top_share=None, active_days=0, pos_day_share=None, sharpe=None,
                   pf=None, win_rate=None, dd=0.0, total_gain=0.0)
        return out
    hb = tt // HOUR
    uniq, inv = np.unique(hb, return_inverse=True)
    hsum = np.zeros(len(uniq))
    np.add.at(hsum, inv, vv)
    nz = hsum[np.abs(hsum) > 1e-9]
    gp = float(nz[nz > 0].sum())
    gl = float(-nz[nz < 0].sum())
    db = tt // DAY
    ud, invd = np.unique(db, return_inverse=True)
    dsum = np.zeros(len(ud))
    np.add.at(dsum, invd, vv)
    cum = np.cumsum(hsum)
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    dd = float((peak - cum).max()) if len(cum) else 0.0
    sd = float(dsum.std()) if len(dsum) > 1 else 0.0
    out.update(
        buckets=int(len(nz)), top_share=(float(nz.max()) / gp if gp > 0 else None),
        active_days=int((np.abs(dsum) > 1e-9).sum()),
        pos_day_share=float((dsum > 0).sum() / max(1, (np.abs(dsum) > 1e-9).sum())),
        sharpe=(float(dsum.mean() / sd) if sd > 0 else None),
        pf=(gp / gl if gl > 0 else None), win_rate=float((nz > 0).mean()) if len(nz) else None,
        dd=dd, total_gain=gp,
    )
    return out


def composite(s: dict) -> float:
    """Consistency score in [0, 1]: Sharpe-like, positive-day share, profit factor, trade count."""
    sh = min(max(s["sharpe"] or 0.0, 0.0), 3.0) / 3.0
    pf = min(s["pf"] or 0.0, 5.0) / 5.0
    return 0.4 * sh + 0.3 * (s["pos_day_share"] or 0.0) + 0.2 * pf + 0.1 * min(s["buckets"], 50) / 50.0


def screen(t: np.ndarray, v: np.ndarray, now: int, *, maker_share: Optional[float] = None,
           median_hold_min: Optional[float] = None, n_trips: int = 0,
           span_ms: int = WINDOW, extra: Optional[dict] = None) -> Verdict:
    """Return the verdict for one wallet at time `now` from its fill-level net PnL events."""
    return judge(window_stats(t, v, now, span_ms), maker_share, median_hold_min, n_trips, extra)


LONG_MIN_TRADES = 12           # live screen over 30 days: hourly buckets with a result
LONG_MIN_ACTIVE_DAYS = 7


def judge(s: dict, maker_share: Optional[float] = None, median_hold_min: Optional[float] = None,
          n_trips: int = 0, extra: Optional[dict] = None, broad: bool = False,
          min_trades: int = MIN_TRADES, min_days: int = MIN_ACTIVE_DAYS) -> Verdict:
    """Verdict from precomputed window statistics (so the live sweep can cache them).

    extra (live only, all optional): hedged (bool), linked (bool), unrealised_share, flow_ratio, wash (bool)
    """
    ex = extra or {}
    if ex.get("wash"):
        return Verdict(False, "wash", 0.0, s["total"], s)
    fpd = s["fills_per_day"]
    if fpd > MM_FILLS_PER_DAY or (MAKER_AS_REJECT and maker_share is not None and maker_share > MM_MAKER_SHARE) or \
            (median_hold_min is not None and n_trips >= 10 and median_hold_min < MM_MEDIAN_HOLD_MIN):
        return Verdict(False, "market_maker", 0.0, s["total"], s)
    if ex.get("hedged") or ex.get("linked"):
        return Verdict(False, "hedger", 0.0, s["total"], s)
    if broad:
        # broad tier (live only): open profit counts, so the test is mark-to-market gain over the window
        # (realised + open) instead of realised only; green-day share, drawdown and the inflated check are dropped
        if ex.get("mtm") is None or ex["mtm"] <= 0:
            return Verdict(False, "not_profitable", 0.0, s["total"], s)
    elif s["total"] <= 0:
        return Verdict(False, "not_profitable", 0.0, s["total"], s)
    if s["buckets"] < min_trades:
        return Verdict(False, "too_few_trades", 0.0, s["total"], s)
    if s["active_days"] < min_days:
        return Verdict(False, "short_record", 0.0, s["total"], s)
    if s["top_share"] is not None and s["top_share"] > ONE_HIT_SHARE:
        return Verdict(False, "one_hit", 0.0, s["total"], s)
    if broad:
        if ex.get("flow_ratio") is not None and abs(ex["flow_ratio"]) > FLOW_RATIO:
            return Verdict(False, "cash_flow", 0.0, s["total"], s)
        return Verdict(True, None, composite(s), s["total"], s)
    if (s["pos_day_share"] or 0.0) < MIN_POSITIVE_DAY_SHARE or s["dd"] > MAX_DD_OF_PROFIT * s["total"]:
        return Verdict(False, "inconsistent", 0.0, s["total"], s)
    if ex.get("unrealised_share") is not None and ex["unrealised_share"] > UNREALISED_SHARE:
        return Verdict(False, "inflated", 0.0, s["total"], s)
    if ex.get("flow_ratio") is not None and abs(ex["flow_ratio"]) > FLOW_RATIO:
        return Verdict(False, "cash_flow", 0.0, s["total"], s)
    return Verdict(True, None, composite(s), s["total"], s)


def hedged_now(pos_by_coin: dict[str, float], px: dict[str, float]) -> bool:
    """HYPE and SOL held in opposite directions with notional within HEDGE_RATIO of each other."""
    a, b = pos_by_coin.get("HYPE", 0.0), pos_by_coin.get("SOL", 0.0)
    if a == 0 or b == 0 or a * b > 0:
        return False
    na, nb = abs(a) * px["HYPE"], abs(b) * px["SOL"]
    r = na / nb if nb > 0 else 0.0
    return HEDGE_RATIO[0] <= r <= HEDGE_RATIO[1]


def delta_neutral(notionals: Sequence[float]) -> bool:
    """notionals: signed USD notional per open perp position, all coins."""
    gross = sum(abs(x) for x in notionals)
    if gross <= 0 or len(notionals) < 2:
        return False
    return abs(sum(notionals)) / gross < HEDGE_NET_OVER_GROSS


def linked_pairs(rows_by_wallet: dict[str, list[tuple[int, float, float]]]) -> dict[str, int]:
    """Wallets that mostly trade with each other: wash or self-trading between linked accounts.

    A match is a fill of one wallet and an opposite fill of another with the same price, a size
    within LINK_SIZE_TOL and a timestamp within LINK_WINDOW_MS. Two wallets are linked when they
    have at least LINK_MIN_MATCHES matches and those matches are at least LINK_SHARE of the smaller
    wallet's fills. (Two market makers hitting each other now and then does not trigger this.)

    rows_by_wallet: address -> [(time_ms, signed_size, price)] sorted by time.
    Returns address -> time (ms) at which the link became provable (the LINK_MIN_MATCHES-th match).
    """
    events = sorted((t, sz, px, a) for a, rows in rows_by_wallet.items() for t, sz, px in rows)
    n_fills = {a: len(r) for a, r in rows_by_wallet.items()}
    matches: dict[tuple[str, str], list[int]] = {}
    j0 = 0
    for i, (t, sz, px, a) in enumerate(events):
        while events[j0][0] < t - LINK_WINDOW_MS:
            j0 += 1
        for j in range(j0, i):
            t2, s2, p2, b = events[j]
            if b == a or sz * s2 >= 0 or abs(px - p2) > 1e-6 * px:
                continue
            if abs(abs(sz) - abs(s2)) <= LINK_SIZE_TOL * max(abs(sz), abs(s2)):
                matches.setdefault((a, b) if a < b else (b, a), []).append(t)
    out: dict[str, int] = {}
    for (a, b), ts in matches.items():
        if len(ts) >= LINK_MIN_MATCHES and len(ts) >= LINK_SHARE * min(n_fills[a], n_fills[b]):
            known = ts[LINK_MIN_MATCHES - 1]
            for w in (a, b):
                out[w] = min(out.get(w, known), known)
    return out
