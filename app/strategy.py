"""The strategy's exit rules in one place, used by the backtest and the live trade plan."""

from __future__ import annotations

LEVERAGE = 10.0
TAKER_FEE = 0.00045
SLIP = {"HYPE": 0.0003, "SOL": 0.0002}
SL_ATR = 1.0
SL_MIN = 0.004
SL_CAP_OF_LIQ = 0.60
START_EQUITY = 100.0            # every example and every result is on a $100 account

# tps: (target in R, share of the ORIGINAL position closed there). be: stop to breakeven after
# the first target. trail: after +1R, trail the stop 1R behind the best price.
VARIANT_SPECS = {
    "single": {"label": "Single TP", "tps": [(1.5, 1.0)], "be": False, "trail": False},
    "ladder": {"label": "Ladder + breakeven", "tps": [(1.0, 0.5), (2.0, 0.5)], "be": True, "trail": False},
    "trail": {"label": "Trailing stop", "tps": [], "be": False, "trail": True},
    "full": {"label": "Ladder + breakeven + trail", "tps": [(1.0, 0.4), (2.0, 0.3)], "be": True, "trail": True},
}


def liq_distance(max_leverage: float, leverage: float = LEVERAGE) -> float:
    """Adverse move that liquidates an isolated position: 1/lev minus the maintenance margin."""
    return 1.0 / leverage - 1.0 / (2.0 * max_leverage)


def risk_fraction(atr_frac: float, max_leverage: float) -> float:
    """R as a fraction of price: ATR-based, floored, capped inside the liquidation distance."""
    return max(SL_MIN, min(atr_frac * SL_ATR, SL_CAP_OF_LIQ * liq_distance(max_leverage)))
