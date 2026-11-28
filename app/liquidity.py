"""Where the crowd's stops and liquidations probably sit, from public data only. Context for the call card, not a signal.

  l2Book            resting liquidity walls on each side of the price (info type l2Book)
  liq clusters      liquidation prices of the wallets we already track (clearinghouseState, built by the sweep into herd.json: assets[coin].liq_map)
  candle levels     prior-day high and low, 24h high and low, 20-bar swing high/low on 1h and 4h (equal highs/lows: stop pools), round numbers
  EMAs              20, 50 and 200 on the 1h and 4h bars (trend filter, dynamic support and resistance)
The backtest could only test the candle-derived pools and the EMAs (no history exists for walls or clusters): see research/stress/smart_money.py."""
from __future__ import annotations

import math
from typing import Any, Optional

import numpy as np

from .bars import atr

H1, H4, DAY = 3_600_000, 4 * 3_600_000, 86_400_000


def ema(x: np.ndarray, n: int) -> np.ndarray:
    a = 2 / (n + 1); o = np.empty(len(x)); o[0] = x[0]
    for i in range(1, len(x)):
        o[i] = a * x[i] + (1 - a) * o[i - 1]
    return o


def _bars(cs: list) -> Optional[dict[str, np.ndarray]]:
    if not cs:
        return None
    return {"t": np.array([int(c["t"]) for c in cs], np.int64), **{k: np.array([float(c[k]) for c in cs]) for k in ("o", "h", "l", "c")}}


def round_levels(p: float) -> tuple[float, float]:
    step = 10 ** math.floor(math.log10(p)) / 2
    return math.floor(p / step) * step, math.ceil(p / step) * step


def walls(book: dict, mid: float, band: float = 0.03, top: int = 2) -> dict[str, list]:
    """Biggest resting orders within `band` of the mid, as multiples of the median level."""
    out: dict[str, list] = {"bid": [], "ask": []}
    for side, lv in (("bid", (book.get("levels") or [[], []])[0]), ("ask", (book.get("levels") or [[], []])[1])):
        rows = [(float(x["px"]), float(x["px"]) * float(x["sz"])) for x in lv if abs(float(x["px"]) / mid - 1) <= band]
        if len(rows) < 5:
            continue
        med = float(np.median([n for _, n in rows]))
        big = sorted(rows, key=lambda r: -r[1])[:top]
        out[side] = [{"px": px, "ntl": round(n), "x_median": round(n / med, 1) if med > 0 else None} for px, n in big if med > 0 and n >= 3 * med]
    return out


def candle_levels(c1h: Optional[dict], c4h: Optional[dict], now_ms: int) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if c1h is None or len(c1h["t"]) < 50:
        return out
    t, h, l, c = c1h["t"], c1h["h"], c1h["l"], c1h["c"]
    day = now_ms // DAY
    pd = (t // DAY) == day - 1; td = (t // DAY) == day
    if pd.any():
        out["prev_day_high"], out["prev_day_low"] = float(h[pd].max()), float(l[pd].min())
    if td.any():
        out["today_high"], out["today_low"] = float(h[td].max()), float(l[td].min())
    out["swing_high_1h"], out["swing_low_1h"] = float(h[-20:].max()), float(l[-20:].min())
    px = float(c[-1]); out["price"] = px
    lo, hi = round_levels(px); out["round_below"], out["round_above"] = lo, hi
    out["ema"] = {}
    for tf, b in (("1h", c1h), ("4h", c4h)):
        if b is None or len(b["c"]) < 30:
            continue
        out["ema"][tf] = {str(k): float(ema(b["c"], k)[-1]) for k in (20, 50, 200) if len(b["c"]) >= k // 2}
    if c4h is not None and len(c4h["t"]) > 20:
        out["swing_high_4h"], out["swing_low_4h"] = float(c4h["h"][-20:].max()), float(c4h["l"][-20:].min())
        a = atr({k: c4h[k] for k in ("t", "o", "h", "l", "c")})
        out["atr_4h"] = float(a[~np.isnan(a)][-1]) if (~np.isnan(a)).any() else None
    return out


def pools(lv: dict, liq_map: Optional[dict], book_walls: Optional[dict]) -> list[dict]:
    """A flat, labelled list of the pools around the price, nearest first."""
    px = lv.get("price"); rows = []
    if not px:
        return rows
    def add(price, label, kind):
        if price: rows.append({"px": float(price), "label": label, "kind": kind, "dist_pct": (float(price) / px - 1) * 100})
    for k, lab in (("prev_day_high", "prior-day high"), ("prev_day_low", "prior-day low"), ("today_high", "today's high"), ("today_low", "today's low"),
                   ("swing_high_4h", "4h swing high (equal highs)"), ("swing_low_4h", "4h swing low (equal lows)"), ("round_above", "round number"), ("round_below", "round number")):
        add(lv.get(k), lab, "stops")
    for side, lab in (("long", "long liquidations"), ("short", "short liquidations")):
        for c in ((liq_map or {}).get(side) or [])[:2]:
            add(c["px"], f"{lab} cluster ({c['n']} wallets)", "liq")
    for side, lab in (("bid", "resting bids"), ("ask", "resting asks")):
        for w in ((book_walls or {}).get(side) or [])[:1]:
            add(w["px"], f"{lab} wall ({w.get('x_median')}x median)", "wall")
    rows.sort(key=lambda r: abs(r["dist_pct"]))
    return rows


def trap_risk(side: int, lv: dict, pl: list[dict]) -> dict[str, Any]:
    """Price sits right before a big pool in the trade direction (a long just under a high, a short just over a low): the pool is often swept first."""
    px, a = lv.get("price"), lv.get("atr_4h")
    if not px or not a:
        return {"flag": False}
    near = [p for p in pl if p["kind"] in ("stops", "liq") and 0 < side * (p["px"] - px) <= 0.5 * a]
    if near:
        p = near[0]
        return {"flag": True, "pool": p["label"], "px": p["px"], "why": f"price is {abs(p['dist_pct']):.2f}% short of the {p['label']} at {p['px']:.4g} in the trade direction; that pool is often swept before the move continues"}
    return {"flag": False}


async def snapshot(hl, coin: str, now_ms: int, liq_map: Optional[dict]) -> dict[str, Any]:
    c1 = _bars(await hl.candles(coin, "1h", now_ms - 12 * DAY, now_ms))
    c4 = _bars(await hl.candles(coin, "4h", now_ms - 45 * DAY, now_ms))
    lv = candle_levels(c1, c4, now_ms)
    try:
        book = await hl.info({"type": "l2Book", "coin": coin}, 2)
        mid = lv.get("price") or (float(book["levels"][0][0]["px"]) + float(book["levels"][1][0]["px"])) / 2
        bw = walls(book, mid)
    except Exception:  # noqa: BLE001
        bw = None
    return {"levels": lv, "walls": bw, "liq_map": liq_map, "pools": pools(lv, liq_map, bw)}


def ema_state(lv: dict, side: int) -> dict[str, Any]:
    """Is the trade with the trend? Uses the 4h EMA 200 (the filter that helped in the backtest) and reports 20/50 as context."""
    px = lv.get("price"); e = (lv.get("ema") or {}).get("4h") or {}
    if not px or "200" not in e:
        return {"aligned": None, "text": "4h EMA 200 not available yet"}
    aligned = side * (px - e["200"]) > 0
    return {"aligned": bool(aligned), "ema200_4h": e["200"], "text": f"price {px:.4g} is {'above' if px > e['200'] else 'below'} the 4h EMA 200 at {e['200']:.4g}: this trade is {'with' if aligned else 'against'} the trend"}
