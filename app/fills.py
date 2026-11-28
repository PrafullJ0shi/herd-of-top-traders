"""Compact public fills and exact position reconstruction.

Every Hyperliquid fill carries `startPosition`, the signed size just before
the fill. So the position a wallet held at time t is the `startPosition` of its
first fill after t, or its end-of-history position when no fill follows. That
is exact; there is nothing to estimate or interpolate.
"""

from __future__ import annotations

from bisect import bisect_right
from typing import Any, Iterable, Optional

from . import config


def signed_size(fill: dict[str, Any]) -> float:
    sz = float(fill["sz"])
    return sz if fill.get("side") == "B" else -sz


def compact_fills(fills: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Keep asset fills in full; reduce every other coin to one net-PnL event.

    asset rows: [time_ms, coin, signed_sz, px, start_position]
    pnl rows:   [time_ms, closed_pnl - fee]   (all coins, used for rolling ranks)
    """
    asset_rows: list[list[Any]] = []
    pnl_rows: list[list[Any]] = []
    for f in fills:
        t = int(f["time"])
        try:
            net = float(f.get("closedPnl") or 0.0) - float(f.get("fee") or 0.0)
        except (TypeError, ValueError):
            net = 0.0
        pnl_rows.append([t, net])
        if f.get("coin") in config.ASSETS:
            asset_rows.append([t, f["coin"], signed_size(f), float(f["px"]), float(f.get("startPosition") or 0.0)])
    asset_rows.sort(key=lambda r: r[0])
    pnl_rows.sort(key=lambda r: r[0])
    return {"asset": asset_rows, "pnl": pnl_rows}


class PositionTape:
    """Per wallet, per coin: step function of signed position over time."""

    def __init__(self, rows: list[list[Any]], coin: str, end_position: Optional[float] = None) -> None:
        mine = [r for r in rows if r[1] == coin]
        self.times = [r[0] for r in mine]
        self.start_pos = [r[4] for r in mine]
        if end_position is not None:
            self.final = end_position
        elif mine:
            self.final = mine[-1][4] + mine[-1][2]
        else:
            self.final = 0.0

    def at(self, t_ms: int) -> Optional[float]:
        """Signed size held just after time t (None when no fill info at all)."""
        i = bisect_right(self.times, t_ms)
        if i < len(self.times):
            return self.start_pos[i]
        return self.final
