"""Pure maths for the herd lean. No I/O. Shared by the live sweep and the backtest."""

from __future__ import annotations

import math
import random
from typing import Iterable, Optional, Sequence

from . import config


def skill_weight(pnl_usd: float) -> float:
    """log(1 + max(0, PnL in USD))."""
    return math.log1p(max(0.0, pnl_usd))


def equity_shrink(equity: float, full: float = config.EQUITY_FULL_WEIGHT) -> float:
    if equity <= 0 or full <= 0:
        return 0.0
    return min(1.0, equity / full)


def conviction(notional: float, equity: float, cap: float = config.CONVICTION_CAP) -> float:
    if equity <= 0:
        return 0.0
    return min(cap, abs(notional) / equity)


def voter_weight(skill_pnl: float, equity: float, notional: float) -> float:
    return skill_weight(skill_pnl) * equity_shrink(equity) * conviction(notional, equity)


def verdict_from_p(p_long: Optional[float]) -> str:
    if p_long is None:
        return "NEUTRAL"
    if p_long >= config.P_LONG_THRESHOLD:
        return "LONG"
    if p_long <= config.P_SHORT_THRESHOLD:
        return "SHORT"
    return "NEUTRAL"


def weighted_lean(votes: Sequence[tuple[float, float]]) -> dict:
    """votes: (signed_notional, weight) per wallet. Flat wallets must be left out.

    Returns P(long) as long-weight over total weight, plus counts and net notional.
    """
    w_long = w_short = 0.0
    n_long = n_short = 0
    ntl_long = ntl_short = 0.0
    for signed, w in votes:
        if signed == 0:
            continue
        if signed > 0:
            n_long += 1
            ntl_long += signed
            w_long += w
        else:
            n_short += 1
            ntl_short += -signed
            w_short += w
    denom = w_long + w_short
    p = (w_long / denom) if denom > 0 else None
    return {"p_long": p, "n_long": n_long, "n_short": n_short, "n_voters": n_long + n_short,
            "ntl_long": ntl_long, "ntl_short": ntl_short, "net_ntl": ntl_long - ntl_short,
            "w_long": w_long, "w_short": w_short}


def bootstrap_interval(votes: Iterable[tuple[float, float]], n: int = config.BOOTSTRAP_N,
                       seed: int = config.BOOTSTRAP_SEED, level: float = config.CI_LEVEL
                       ) -> tuple[Optional[float], Optional[float]]:
    """Percentile interval for weighted P(long), resampling wallets with replacement."""
    items = [(s > 0, w) for s, w in votes if w > 0 and s != 0]
    if len(items) < 2:
        return None, None
    rng = random.Random(seed)
    k = len(items)
    samples: list[float] = []
    for _ in range(n):
        wl = ws = 0.0
        for __ in range(k):
            is_long, w = items[rng.randrange(k)]
            if is_long:
                wl += w
            else:
                ws += w
        if wl + ws > 0:
            samples.append(wl / (wl + ws))
    if len(samples) < 20:
        return None, None
    samples.sort()
    a = (1.0 - level) / 2.0
    return samples[int(a * (len(samples) - 1))], samples[int((1.0 - a) * (len(samples) - 1))]
