"""One live pass: rank the top 500, read HYPE and SOL positions, rebuild the last 4 hours.

    python -m app.sweep [--force-cohort]

Read-only. Public endpoints only. Writes data/herd.json (+ site copy) and data/history.json.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import time
from bisect import bisect_right
from typing import Any, Optional

from . import config
import numpy as np

from . import strategy
from .bars import atr as bars_atr, tf_bars
from .fills import PositionTape, compact_fills
from .hl_client import HyperliquidClient
from .lean import bootstrap_interval, verdict_from_p, voter_weight, weighted_lean
from .timeutil import format_ist, iso_utc, now_utc

log = logging.getLogger("herd")
M15 = 15 * 60_000


def _f(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def filter_leaderboard(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept = []
    for row in rows:
        equity = _f(row.get("accountValue"))
        month = dict(row.get("windowPerformances") or []).get("month") or {}
        pnl, vlm = _f(month.get("pnl")), _f(month.get("vlm"))
        if equity < config.MIN_EQUITY or pnl <= config.MIN_MONTH_PNL:
            continue
        turnover = vlm / equity if equity > 0 else float("inf")
        if turnover > config.MAX_TURNOVER:
            continue
        kept.append({"address": str(row.get("ethAddress") or "").lower(), "display_name": row.get("displayName"),
                     "equity": equity, "month_pnl_lb": pnl, "turnover": turnover})
    kept.sort(key=lambda r: r["month_pnl_lb"], reverse=True)
    return kept


def perp_month_pnl(portfolio: Any) -> Optional[float]:
    if not isinstance(portfolio, list):
        return None
    for item in portfolio:
        if isinstance(item, list) and len(item) == 2 and item[0] == "perpMonth":
            hist = (item[1] or {}).get("pnlHistory") or []
            return float(hist[-1][1]) if hist else 0.0
    return None


async def _gather(label: str, items: list[Any], fn, every: int = 100) -> list[Any]:
    done = 0
    out: list[Any] = [None] * len(items)

    async def run(i: int, it: Any) -> None:
        nonlocal done
        out[i] = await fn(it)
        done += 1
        if done % every == 0 or done == len(items):
            log.info("%s %d/%d", label, done, len(items))

    await asyncio.gather(*[run(i, it) for i, it in enumerate(items)])
    return out


async def build_cohort(client: HyperliquidClient) -> dict[str, Any]:
    rows = await client.fetch_leaderboard()
    cands = filter_leaderboard(rows)[: config.CANDIDATE_POOL]
    log.info("%d leaderboard rows, %d after filters, scoring %d", len(rows), len(cands), len(cands))

    async def one(r: dict[str, Any]) -> dict[str, Any]:
        try:
            return {**r, "perp_month_pnl": perp_month_pnl(await client.portfolio(r["address"]))}
        except Exception as exc:  # noqa: BLE001
            log.warning("portfolio failed %s: %s", r["address"][:10], exc)
            return {**r, "perp_month_pnl": None}

    scored = await _gather("portfolio", cands, one)
    ok = [r for r in scored if r["perp_month_pnl"] is not None and r["perp_month_pnl"] > config.MIN_MONTH_PNL]
    ok.sort(key=lambda r: r["perp_month_pnl"], reverse=True)
    built = now_utc()
    return {"built_at_unix": built.timestamp(), "built_at_utc": iso_utc(built), "candidates": len(cands),
            "eligible": len(ok), "traders": ok[: config.TOP_N]}


def cohort_fresh(c: Optional[dict[str, Any]]) -> bool:
    return bool(c and c.get("traders") and time.time() - float(c.get("built_at_unix", 0)) < config.COHORT_TTL_SEC)


def extract(state: dict[str, Any]) -> dict[str, Any]:
    res: dict[str, Any] = {"equity": _f((state.get("marginSummary") or {}).get("accountValue")), "pos": {}}
    for item in state.get("assetPositions") or []:
        p = (item or {}).get("position") or {}
        if p.get("coin") in config.ASSETS and _f(p.get("szi")) != 0:
            lev = p.get("leverage") or {}
            res["pos"][p["coin"]] = {
                "szi": _f(p.get("szi")), "entry": _f(p.get("entryPx")) or None,
                "lev": _f(lev.get("value")) if isinstance(lev, dict) else None,
                "upnl": _f(p.get("unrealizedPnl")), "liq": _f(p.get("liquidationPx")) or None}
    return res


def classify(then: float, now: float) -> str:
    if then == 0 and now == 0:
        return "flat"
    if then == 0:
        return "opened"
    if now == 0:
        return "closed"
    if (then > 0) != (now > 0):
        return "flipped"
    return "added" if abs(now) > abs(then) else ("trimmed" if abs(now) < abs(then) else "same")


def px_at(candles: list[dict[str, Any]], t_ms: int, fallback: float) -> float:
    """Close of the last 15m candle that ended at or before t (open of the one containing t otherwise)."""
    best = None
    for c in candles:
        if int(c["t"]) + M15 <= t_ms:
            best = c
        else:
            break
    if best is not None:
        return _f(best["c"], fallback)
    return _f(candles[0]["o"], fallback) if candles else fallback



def build_plan(assets: dict[str, Any], candles: dict[str, list[dict[str, Any]]], max_lev: dict[str, float]) -> dict[str, Any]:
    """What the backtested rules would set right now on a $100 account at 10x, if the call were taken."""
    winner = "full"
    sp = config.DATA_DIR / "strategy.json"
    if sp.exists():
        try:
            winner = json.loads(sp.read_text()).get("winner", winner)
        except json.JSONDecodeError:
            pass
    spec = strategy.VARIANT_SPECS[winner]
    equity = strategy.START_EQUITY
    notional = equity * strategy.LEVERAGE
    out: dict[str, Any] = {"_variant": winner, "_label": spec["label"], "_account": equity, "_notional": notional,
                           "_fee_round_trip_usd": 2 * strategy.TAKER_FEE * notional}
    for coin, a in assets.items():
        w = a["windows"]["now"]
        call = w["verdict"] if w["verdict"] in ("LONG", "SHORT") else "NO TRADE"
        d = 1 if call == "LONG" else -1
        entry = a["market"]["mark"]
        ld = strategy.liq_distance(max_lev[coin])
        arr = candles[coin]
        t = np.array([int(c["t"]) for c in arr], dtype=np.int64)
        cols = {k: np.array([_f(c[k]) for c in arr]) for k in ("o", "h", "l", "c")}
        row: dict[str, Any] = {"call": call, "entry": entry, "liq_distance": ld, "max_leverage": max_lev[coin],
                               "size_coin": notional / entry if entry else None}
        for tf in ("30m", "1h", "4h"):
            bars = tf_bars(t, cols["o"], cols["h"], cols["l"], cols["c"], tf)
            A = bars_atr(bars)
            ok = [i for i in range(len(A)) if not np.isnan(A[i])]
            if not ok:
                continue
            i = ok[-1]
            R = strategy.risk_fraction(float(A[i] / bars["c"][i]), max_lev[coin])
            tps = [{"r": r, "share": sh, "px": entry * (1 + d * r * R), "usd": r * R * notional * sh} for r, sh in spec["tps"]]
            row[tf] = {"R_pct": R, "risk_usd": R * notional, "sl": entry * (1 - d * R), "tps": tps,
                       "liq": entry * (1 - d * ld), "atr_pct": float(A[i] / bars["c"][i]), "bars_used": len(ok)}
        out[coin] = row
    return out


async def run_sweep(force_cohort: bool = False) -> dict[str, Any]:
    t_wall = time.monotonic()
    prev_cohort = None
    if config.COHORT_JSON.exists():
        try:
            prev_cohort = json.loads(config.COHORT_JSON.read_text())
        except json.JSONDecodeError:
            prev_cohort = None
    state_path = config.DATA_DIR / "held.json"
    held_recent: dict[str, dict[str, float]] = {}
    if state_path.exists():
        try:
            held_recent = json.loads(state_path.read_text())
        except json.JSONDecodeError:
            held_recent = {}

    async with HyperliquidClient() as client:
        if force_cohort or not cohort_fresh(prev_cohort):
            cohort = await build_cohort(client)
            config.DATA_DIR.mkdir(exist_ok=True)
            config.COHORT_JSON.write_text(json.dumps(cohort))
        else:
            cohort = prev_cohort  # type: ignore[assignment]
        traders = cohort["traders"]
        now_ms = int(time.time() * 1000)

        ctxs = await client.meta_and_asset_ctxs()
        uni = [a["name"] for a in ctxs[0]["universe"]]
        market = {}
        max_lev: dict[str, float] = {}
        for coin in config.ASSETS:
            ctx = ctxs[1][uni.index(coin)]
            max_lev[coin] = float(ctxs[0]["universe"][uni.index(coin)]["maxLeverage"])
            market[coin] = {"mark": _f(ctx.get("markPx")), "funding_hourly": _f(ctx.get("funding")),
                            "open_interest": _f(ctx.get("openInterest")), "day_volume": _f(ctx.get("dayNtlVlm"))}
        candles = {c: sorted(await client.candles(c, "15m", now_ms - 110 * 3600_000, now_ms), key=lambda x: x["t"])
                   for c in config.ASSETS}

        async def st(r: dict[str, Any]) -> dict[str, Any]:
            try:
                return {**r, **extract(await client.clearinghouse_state(r["address"])), "ok": True}
            except Exception as exc:  # noqa: BLE001
                log.warning("state failed %s: %s", r["address"][:10], exc)
                return {**r, "equity": r["equity"], "pos": {}, "ok": False}

        obs = await _gather("clearinghouseState", traders, st)
        t0 = now_ms - max(config.WINDOWS_MIN) * 60_000 - 5 * 60_000
        need: list[dict[str, Any]] = []
        cold = not held_recent
        for o in obs:
            a = o["address"]
            seen = held_recent.get(a, {})
            recent = any(now_ms - ts < 4.6 * 3600_000 for ts in seen.values())
            if cold or o["pos"] or recent:
                need.append(o)
        log.info("fills needed for %d of %d wallets (cold=%s)", len(need), len(obs), cold)

        async def fl(o: dict[str, Any]) -> dict[str, Any]:
            try:
                fills, _ = await client.fills_paged(o["address"], t0, now_ms, max_pages=3)
                return {"address": o["address"], "rows": compact_fills(fills)["asset"]}
            except Exception as exc:  # noqa: BLE001
                log.warning("fills failed %s: %s", o["address"][:10], exc)
                return {"address": o["address"], "rows": None}

        fills = {x["address"]: x["rows"] for x in await _gather("fills", need, fl)}

    # ---------------------------------------------------------------- compute
    for o in obs:
        a = o["address"]
        seen = held_recent.setdefault(a, {})
        for coin in config.ASSETS:
            if coin in o["pos"]:
                seen[coin] = float(now_ms)
    held_recent = {a: {c: ts for c, ts in s.items() if now_ms - ts < 6 * 3600_000} for a, s in held_recent.items()}
    held_recent = {a: s for a, s in held_recent.items() if s}
    state_path.write_text(json.dumps(held_recent))

    out_assets: dict[str, Any] = {}
    for coin in config.ASSETS:
        mark = market[coin]["mark"]
        windows = [("now", 0)] + [(f"{m}m", m) for m in config.WINDOWS_MIN]
        res_w = {}
        per_wallet: list[dict[str, Any]] = []
        positions_at: dict[str, dict[str, float]] = {}
        for o in obs:
            a = o["address"]
            now_pos = o["pos"].get(coin, {}).get("szi", 0.0)
            rows = fills.get(a)
            tape = PositionTape(rows, coin, end_position=now_pos) if rows is not None else None
            at = {"now": now_pos}
            for label, m in windows[1:]:
                t = now_ms - m * 60_000
                if tape is None:
                    at[label] = None   # fills unavailable: unknown, not assumed
                else:
                    at[label] = tape.at(t) if (rows and any(r[1] == coin for r in rows)) else now_pos
            positions_at[a] = at
        for label, m in windows:
            t = now_ms - m * 60_000
            px = mark if m == 0 else px_at(candles[coin], t, mark)
            votes = []
            flows = {k: 0 for k in ("opened", "added", "trimmed", "closed", "flipped")}
            flow_ntl = {k: 0.0 for k in flows}
            net_bought = 0.0
            unknown = 0
            for o in obs:
                a = o["address"]
                pos_t = positions_at[a].get(label)
                if pos_t is None:
                    unknown += 1
                    continue
                eq = o["equity"] or o["equity"]
                w = voter_weight(o["perp_month_pnl"] or 0.0, eq, pos_t * px)
                if pos_t != 0:
                    votes.append((pos_t * px, w))
                if m:
                    kind = classify(pos_t, positions_at[a]["now"])
                    if kind in flows:
                        flows[kind] += 1
                        flow_ntl[kind] += abs(positions_at[a]["now"] - pos_t) * mark
                    net_bought += (positions_at[a]["now"] - pos_t) * mark
            lean = weighted_lean(votes)
            lo, hi = bootstrap_interval(votes)
            res_w[label] = {
                "minutes": m, "price": px, "p_long": lean["p_long"], "ci_low": lo, "ci_high": hi,
                "n_long": lean["n_long"], "n_short": lean["n_short"], "n_voters": lean["n_voters"],
                "ntl_long": lean["ntl_long"], "ntl_short": lean["ntl_short"], "net_ntl": lean["net_ntl"],
                "verdict": verdict_from_p(lean["p_long"]) if lean["n_voters"] >= 8 else "THIN",
                "flows": flows if m else None, "flow_notional": flow_ntl if m else None,
                "net_bought": net_bought if m else None, "unknown_wallets": unknown,
            }
        # heaviest positions now (for the comb)
        comb = []
        for o in obs:
            p = o["pos"].get(coin)
            if not p:
                continue
            eq = o["equity"]
            ntl = p["szi"] * mark
            comb.append({"a": o["address"][:6] + "…" + o["address"][-4:], "side": "L" if p["szi"] > 0 else "S",
                         "ntl": round(ntl), "eq": round(eq), "pnl": round(o["perp_month_pnl"] or 0),
                         "w": round(voter_weight(o["perp_month_pnl"] or 0.0, eq, ntl), 4),
                         "lev": p["lev"], "entry": p["entry"], "upnl": round(p["upnl"]), "liq": p["liq"]})
        comb.sort(key=lambda r: -r["w"])
        out_assets[coin] = {"market": market[coin], "windows": res_w, "positions": comb}

    plan = build_plan(out_assets, candles, max_lev)
    built = now_utc()
    payload = {
        "built_at_utc": iso_utc(built), "built_at_ist": format_ist(built), "built_at_unix": built.timestamp(),
        "cohort": {"built_at_utc": cohort["built_at_utc"], "size": len(traders), "eligible": cohort.get("eligible"),
                   "candidates": cohort.get("candidates"),
                   "state_ok": sum(1 for o in obs if o["ok"]), "fills_wallets": len(need),
                   "ranking": "perpMonth PnL from public portfolio endpoint"},
        "assets": out_assets, "plan": plan, "sweep_seconds": round(time.monotonic() - t_wall, 1),
    }
    return payload


def write_outputs(payload: dict[str, Any]) -> None:
    config.SITE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, separators=(",", ":"))
    config.SIGNAL_JSON.write_text(text)
    config.SITE_SIGNAL_JSON.write_text(text)
    hist: list[dict[str, Any]] = []
    if config.HISTORY_JSON.exists():
        try:
            hist = json.loads(config.HISTORY_JSON.read_text())
        except json.JSONDecodeError:
            hist = []
    row = {"t": int(payload["built_at_unix"])}
    for coin, a in payload["assets"].items():
        w = a["windows"]["now"]
        row[coin] = {"p": None if w["p_long"] is None else round(w["p_long"], 4), "n": w["n_voters"],
                     "px": a["market"]["mark"]}
    hist.append(row)
    hist = hist[-config.HISTORY_MAX_POINTS:]
    h = json.dumps(hist, separators=(",", ":"))
    config.HISTORY_JSON.write_text(h)
    config.SITE_HISTORY_JSON.write_text(h)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force-cohort", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    payload = asyncio.run(run_sweep(force_cohort=args.force_cohort))
    write_outputs(payload)
    for coin, a in payload["assets"].items():
        w = a["windows"]["now"]
        log.info("%s P(long)=%s voters=%s verdict=%s", coin, w["p_long"], w["n_voters"], w["verdict"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
