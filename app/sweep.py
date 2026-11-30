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

from . import quality as Q
from . import states as ST
from . import strategy
from .bars import atr as bars_atr, tf_bars
from .fills import PositionTape, compact_fills
from .hl_client import HyperliquidClient
from .lean import bootstrap_interval, skill_weight, verdict_from_p, voter_weight, weighted_lean
from .timeutil import format_ist, iso_utc, now_utc

log = logging.getLogger("herd")
M15 = 15 * 60_000


def _f(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


FUNNEL: dict[str, int] = {}


def filter_leaderboard(rows: list[dict[str, Any]], min_equity: float | None = None) -> list[dict[str, Any]]:
    min_equity = config.MIN_EQUITY if min_equity is None else min_equity
    kept = []
    f = {"rows": len(rows), "tiny": 0, "turnover": 0, "not_profitable_month": 0}
    for row in rows:
        equity = _f(row.get("accountValue"))
        month = dict(row.get("windowPerformances") or []).get("month") or {}
        pnl, vlm = _f(month.get("pnl")), _f(month.get("vlm"))
        week = dict(row.get("windowPerformances") or []).get("week") or {}
        if equity < min_equity:
            f["tiny"] += 1
            continue
        if pnl <= config.MIN_MONTH_PNL:
            f["not_profitable_month"] += 1
            continue
        turnover = vlm / equity if equity > 0 else float("inf")
        if turnover > config.MAX_TURNOVER:
            f["turnover"] += 1
            continue
        kept.append({"address": str(row.get("ethAddress") or "").lower(), "display_name": row.get("displayName"),
                     "equity": equity, "month_pnl_lb": pnl, "month_vlm": vlm, "turnover": turnover,
                     "roi": _f(month.get("roi")), "wroi": _f(week.get("roi")), "wpnl": _f(week.get("pnl")),
                     "apnl": _f((dict(row.get("windowPerformances") or []).get("allTime") or {}).get("pnl"))})
    kept.sort(key=lambda r: r["month_pnl_lb"], reverse=True)
    FUNNEL.clear(); FUNNEL.update(f)
    return kept


def roi_ranked(kept: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Same wallets that survive the size, profit and turnover filters, ranked by 1-month return on account value.
    A week of positive PnL is required so a month of ROI that was all earned weeks ago does not qualify."""
    pool = [r for r in kept if r["wpnl"] > 0 and r["wroi"] > 0 and r["roi"] > 0]
    pool.sort(key=lambda r: r["roi"], reverse=True)
    return pool


def perp_month_pnl(portfolio: Any) -> Optional[float]:
    return portfolio_summary(portfolio).get("pnl")


def portfolio_summary(portfolio: Any) -> dict[str, Optional[float]]:
    """perpMonth PnL and the net cash flow (deposits minus withdrawals) as a share of average equity."""
    if not isinstance(portfolio, list):
        return {"pnl": None, "flow_ratio": None}
    for item in portfolio:
        if isinstance(item, list) and len(item) == 2 and item[0] == "perpMonth":
            body = item[1] or {}
            ph = body.get("pnlHistory") or []
            av = body.get("accountValueHistory") or []
            pnl = float(ph[-1][1]) if ph else 0.0
            flow = None
            if len(ph) >= 2 and len(av) >= 2:
                d_av = float(av[-1][1]) - float(av[0][1])
                d_pnl = float(ph[-1][1]) - float(ph[0][1])
                mean_av = sum(float(x[1]) for x in av) / len(av)
                flow = (d_av - d_pnl) / mean_av if mean_av > 0 else None
            return {"pnl": pnl, "flow_ratio": flow}
    return {"pnl": None, "flow_ratio": None}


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
    """Three wallet sets from the leaderboard windows alone (no per-wallet calls):
    pnl   the 500 best by one-month PnL
    roi   the 500 best by one-month return on account value, with a profitable week
    real  every wallet that is profitable over the week, the month and all time (the wide search for real traders)"""
    rows = await client.fetch_leaderboard()
    wide = filter_leaderboard(rows, config.REAL_MIN_EQUITY)           # the wide search for real traders also takes smaller accounts
    kept = filter_leaderboard(rows)
    funnel = dict(FUNNEL)
    pnl = kept[: config.TOP_N]
    roi = roi_ranked(kept)[: config.TOP_N]
    real = list(wide)                       # the whole leaderboard after the base filters (equity floor lowered for this set); profit is judged by the screen itself
    funnel["after_filters"] = len(kept)
    funnel["real_equity_floor"] = config.REAL_MIN_EQUITY
    funnel["week_and_alltime_profitable"] = len(real)

    def pc(xs):
        return [float(np.percentile(xs, q)) for q in (10, 25, 50, 75, 90)] if xs else None
    roi_stats = {"pnl_cohort": {"month_roi_pctl": pc([r["roi"] for r in pnl]), "week_roi_pctl": pc([r["wroi"] for r in pnl]),
                                "n_month_roi_ge": {str(t): sum(1 for r in pnl if r["roi"] >= t) for t in (0.2, 0.3, 0.4)}},
                 "roi_cohort": {"month_roi_pctl": pc([r["roi"] for r in roi]), "week_roi_pctl": pc([r["wroi"] for r in roi]),
                                "equity_pctl": pc([r["equity"] for r in roi]),
                                "n_month_roi_ge": {str(t): sum(1 for r in roi if r["roi"] >= t) for t in (0.2, 0.3, 0.4)},
                                "overlap_with_pnl_cohort": len({r["address"] for r in roi} & {r["address"] for r in pnl})},
                 "real_universe": {"month_roi_pctl": pc([r["roi"] for r in real]), "equity_pctl": pc([r["equity"] for r in real]),
                                   "overlap_with_pnl_cohort": len({r["address"] for r in real} & {r["address"] for r in pnl})}}
    built = now_utc()
    return {"built_at_unix": built.timestamp(), "built_at_utc": iso_utc(built), "funnel": funnel, "pnl": pnl, "roi": roi,
            "real": real, "roi_stats": roi_stats}


async def refresh_portfolios(client: HyperliquidClient, wallets: list[dict[str, Any]], now_ms: int) -> dict[str, Any]:
    """Perp-month PnL and net cash flow per wallet, reused for 6 hours."""
    path = config.DATA_DIR / "portfolio.json"
    cache: dict[str, Any] = {}
    if path.exists():
        try:
            cache = json.loads(path.read_text())
        except json.JSONDecodeError:
            cache = {}
    todo = [w for w in wallets if w["address"] not in cache or now_ms - cache[w["address"]]["t"] > 6 * 3600_000]

    async def one(w: dict[str, Any]) -> None:
        try:
            ps = portfolio_summary(await client.portfolio(w["address"]))
            cache[w["address"]] = {"t": now_ms, "pnl": ps["pnl"], "flow": ps["flow_ratio"]}
        except Exception as exc:  # noqa: BLE001
            log.warning("portfolio failed %s: %s", w["address"][:10], exc)

    await _gather("portfolio", todo, one)
    config.DATA_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(cache, separators=(",", ":")))
    return cache


def cohort_fresh(c: Optional[dict[str, Any]]) -> bool:
    return bool(c and c.get("traders") and c.get("roi_traders") and time.time() - float(c.get("built_at_unix", 0)) < config.COHORT_TTL_SEC)


def liq_clusters(obs: list[dict[str, Any]], coin: str, mark: float, width: float = 0.004) -> dict[str, Any]:
    """Where the liquidation prices of the wallets we track pile up, from clearinghouseState (public). Long liquidations sit below the price, shorts above.
    Bins are 0.4% of price wide. Notional is the size of the position being liquidated; it describes the pool, not a trader's weight."""
    bins: dict[tuple[str, int], list[float]] = {}
    n_tracked = 0
    for o in obs:
        p = (o.get("pos") or {}).get(coin)
        if not p or not p.get("liq") or not p.get("szi"):
            continue
        n_tracked += 1
        side = "long" if p["szi"] > 0 else "short"
        b = int(round(float(p["liq"]) / (mark * width)))
        e = bins.setdefault((side, b), [0.0, 0])
        e[0] += abs(float(p["szi"])) * mark
        e[1] += 1
    out = {"long": [], "short": [], "wallets": n_tracked, "bin_pct": width * 100.0}
    for (side, b), (ntl, n) in bins.items():
        px = b * mark * width
        if (side == "long" and px < mark) or (side == "short" and px > mark):
            out[side].append({"px": round(px, 6), "ntl": round(ntl), "n": n})
    for side in ("long", "short"):
        out[side] = sorted(out[side], key=lambda r: -r["ntl"])[:6]
    return out


def extract(state: dict[str, Any]) -> dict[str, Any]:
    ms = state.get("marginSummary") or {}
    res: dict[str, Any] = {"equity": _f(ms.get("accountValue")), "pos": {}, "ntls": [], "upnl_total": 0.0,
                           "ntl_total": _f(ms.get("totalNtlPos")), "fund_open": 0.0}
    for item in state.get("assetPositions") or []:
        p = (item or {}).get("position") or {}
        szi = _f(p.get("szi"))
        if szi != 0:
            val = _f(p.get("positionValue"))
            res["ntls"].append(val if szi > 0 else -val)
            res["upnl_total"] += _f(p.get("unrealizedPnl"))
            res["fund_open"] += _f((p.get("cumFunding") or {}).get("sinceOpen"))
        if p.get("coin") in config.ASSETS and szi != 0:
            lev = p.get("leverage") or {}
            res["pos"][p["coin"]] = {
                "szi": szi, "entry": _f(p.get("entryPx")) or None,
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


def _qpath_load() -> dict[str, Any]:
    if config.QUALITY_JSON.exists():
        try:
            return json.loads(config.QUALITY_JSON.read_text())
        except json.JSONDecodeError:
            return {}
    return {}


async def refresh_quality(client: HyperliquidClient, obs: list[dict[str, Any]], now_ms: int) -> dict[str, Any]:
    """Cache of each wallet's trailing 7-day PnL statistics and maker share (reused for 12 hours)."""
    cache = _qpath_load()
    ttl = config.QUALITY_TTL_SEC * 1000
    todo = [o for o in obs if o["address"] not in cache or now_ms - cache[o["address"]]["t"] > ttl or cache[o["address"]].get("w") != config.QUALITY_WINDOW_DAYS or cache[o["address"]].get("h") != 1]
    todo.sort(key=lambda o: cache.get(o["address"], {}).get("t", 0))      # never-screened first, then oldest
    todo = todo[: config.QUALITY_MAX_REFRESH if cache else len(todo)]
    span_full = config.QUALITY_WINDOW_DAYS * 86_400_000
    start = now_ms - span_full

    async def one(o: dict[str, Any]) -> None:
        a = o["address"]
        try:
            fills, trunc = await client.fills_paged(a, start, now_ms, max_pages=config.QUALITY_PAGES)
        except Exception as exc:  # noqa: BLE001
            log.warning("quality fills failed %s: %s", a[:10], exc)
            return
        t = np.array([int(f["time"]) for f in fills], dtype=np.int64)
        v = np.array([_f(f.get("closedPnl")) - _f(f.get("fee")) for f in fills])
        if trunc and len(t):          # we only hold the oldest part: judge that stretch by itself
            now_eff, span = int(t[-1]), max(int(t[-1]) - start, 3600_000)
        else:
            now_eff, span = now_ms, span_full
        stats = Q.window_stats(t, v, now_eff, span)
        crossed = [f.get("crossed") for f in fills if f.get("crossed") is not None]
        maker = (1.0 - sum(1 for c in crossed if c) / len(crossed)) if crossed else None
        human = Q.human_stats(t, [str(f.get("sz")) for f in fills], [str(f.get("coin")) for f in fills], [str(f.get("side")) for f in fills])
        cache[a] = {"t": now_ms, "stats": stats, "maker": maker, "truncated": bool(trunc), "n": len(fills), "w": config.QUALITY_WINDOW_DAYS,
                    "human": human, "h": 1}

    await _gather("quality", todo, one)
    config.DATA_DIR.mkdir(exist_ok=True)
    config.QUALITY_JSON.write_text(json.dumps(cache, separators=(",", ":")))
    return cache


def judge_wallets(obs: list[dict[str, Any]], cache: dict[str, Any], marks: dict[str, float]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for o in obs:
        a = o["address"]
        c = cache.get(a)
        if not c:
            out[a] = {"ok": False, "reason": "unscreened", "score": 0.0}
            continue
        month = o.get("perp_month_pnl") or 0.0
        vlm, eq = o.get("month_vlm") or 0.0, o.get("equity") or 0.0
        ex = {
            "hedged": Q.hedged_now({k: v["szi"] for k, v in o["pos"].items()}, marks) or Q.delta_neutral(o.get("ntls") or []),
            "wash": bool(eq > 0 and vlm / eq > Q.WASH_TURNOVER and month / max(vlm, 1.0) * 1e4 < Q.WASH_BPS),
            "unrealised_share": (o.get("upnl_total", 0.0) / month) if month > 0 else None,
            "flow_ratio": o.get("flow_ratio"),
        }
        vd = Q.judge(c["stats"], c.get("maker"), None, 0, ex, min_trades=Q.LONG_MIN_TRADES, min_days=Q.LONG_MIN_ACTIVE_DAYS)
        vb = Q.judge(c["stats"], c.get("maker"), None, 0, {**ex, "mtm": c["stats"]["total"] + (o.get("upnl_total") or 0.0)}, broad=True,
                     min_trades=Q.LONG_MIN_TRADES, min_days=Q.LONG_MIN_ACTIVE_DAYS)
        hr = Q.human_reason(c.get("human"), c.get("maker"), c["stats"]["fills_per_day"])
        out[a] = {"hok": bool(vb.ok and hr is None), "hreason": vb.reason if not vb.ok else hr, "hscore": round(vb.score, 4),
                  "ok": vd.ok, "reason": vd.reason, "score": round(vd.score, 4),
                  "bok": vb.ok, "breason": vb.reason, "bscore": round(vb.score, 4)}
    return out




def herd_state(res_w: dict[str, Any], candle_rows: list[dict[str, Any]], funding_hourly: float) -> dict[str, Any]:
    """The herd's state per horizon: lean, change over the horizon, flip, trend vs chop, funding sign."""
    t = np.array([int(c["t"]) for c in candle_rows], dtype=np.int64)
    cols = {k: np.array([_f(c[k]) for c in candle_rows]) for k in ("o", "h", "l", "c")}
    out: dict[str, Any] = {}
    p_now = res_w["now"]["p_long"]
    for tf, m in (("30m", 30), ("1h", 60), ("4h", 240)):
        bars = tf_bars(t, cols["o"], cols["h"], cols["l"], cols["c"], tf)
        er = ST.efficiency_ratio(bars["c"])
        e10, e30 = ST.ema(bars["c"], 10), ST.ema(bars["c"], 30)
        p_prev = res_w[f"{m}m"]["p_long"]
        n = res_w["now"]["n_voters"]
        if p_now is None or p_prev is None or n < config.MIN_VOTERS_LIVE:
            out[tf] = {"state": None, "why": "not enough voters"}
            continue
        out[tf] = {"state": ST.state_of(p_now, p_prev, p_now - p_prev), "p": p_now, "p_prev": p_prev, "dp": p_now - p_prev,
                   "er": er, "regime": None if er is None else ("TREND" if er >= ST.ER_TREND else "CHOP"),
                   "trend": 1 if e10[-1] > e30[-1] else -1, "fsign": "FUND+" if funding_hourly > 0 else "FUND-"}
    return out




async def run_sweep(force_cohort: bool = False) -> dict[str, Any]:
    t_wall = time.monotonic()
    state_path = config.DATA_DIR / "held.json"
    held_recent: dict[str, dict[str, float]] = {}
    if state_path.exists():
        try:
            held_recent = json.loads(state_path.read_text())
        except json.JSONDecodeError:
            held_recent = {}

    async with HyperliquidClient() as client:
        cohort = await build_cohort(client)
        config.DATA_DIR.mkdir(exist_ok=True)
        config.COHORT_JSON.write_text(json.dumps({k: v for k, v in cohort.items() if k != "real"} | {"real_n": len(cohort["real"])}))
        pnl_traders, roi_traders, real_traders = cohort["pnl"], cohort["roi"], cohort["real"]
        pnl_addrs = {r["address"] for r in pnl_traders}
        roi_addrs = {r["address"] for r in roi_traders}
        real_addrs = {r["address"] for r in real_traders}
        merged: dict[str, dict[str, Any]] = {}
        for r in list(pnl_traders) + list(roi_traders) + list(real_traders):
            merged.setdefault(r["address"], r)
        traders = list(merged.values())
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
        # funding extreme, same rule as the backtest: the current hourly rate against its own previous 168 hourly points
        for coin in config.ASSETS:
            try:
                fh = await client.funding_history(coin, now_ms - 9 * 86_400_000, now_ms)
                rates = [_f(x["fundingRate"]) for x in sorted(fh, key=lambda x: int(x["time"]))]
                cur = market[coin]["funding_hourly"]
                if len(rates) >= 169:
                    hist = np.array(rates[-169:-1])
                    lo10, hi90 = np.percentile(hist, 10), np.percentile(hist, 90)
                    lo5, hi95 = np.percentile(hist, 5), np.percentile(hist, 95)
                    market[coin]["fund_ext"] = 1 if (cur >= hi90 and cur > 0) else (-1 if (cur <= lo10 and cur < 0) else 0)
                    market[coin]["fund_ext5"] = 1 if (cur >= hi95 and cur > 0) else (-1 if (cur <= lo5 and cur < 0) else 0)
                    market[coin]["fund_pct"] = float((hist < cur).mean())
            except Exception as exc:  # noqa: BLE001
                log.warning("funding history failed %s: %s", coin, exc)
        candles = {c: sorted(await client.candles(c, "15m", now_ms - 200 * 3600_000, now_ms), key=lambda x: x["t"])
                   for c in config.ASSETS}

        async def st(r: dict[str, Any]) -> dict[str, Any]:
            try:
                return {**r, **extract(await client.clearinghouse_state(r["address"])), "ok": True}
            except Exception as exc:  # noqa: BLE001
                log.warning("state failed %s: %s", r["address"][:10], exc)
                return {**r, "equity": r["equity"], "pos": {}, "ok": False}

        scanned = await _gather("clearinghouseState", traders, st, every=500)
        # only wallets holding HYPE or SOL (now, or in the last few hours) can vote, so only they are screened
        def holder(o):
            seen = held_recent.get(o["address"], {})
            return any(c in o["pos"] for c in config.ASSETS) or any(now_ms - ts < 4.6 * 3600_000 for ts in seen.values())
        obs = [o for o in scanned if holder(o)]
        log.info("%d wallets scanned, %d hold or recently held HYPE/SOL", len(scanned), len(obs))
        pcache = await refresh_portfolios(client, obs, now_ms)
        for o in obs:
            pc_ = pcache.get(o["address"]) or {}
            o["perp_month_pnl"] = pc_.get("pnl")
            o["flow_ratio"] = pc_.get("flow")
        qcache = await refresh_quality(client, obs, now_ms)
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

    marks = {c: market[c]["mark"] for c in config.ASSETS}
    verdicts = judge_wallets(obs, qcache, marks)
    all_obs = obs
    obs_roi = [o for o in all_obs if o["address"] in roi_addrs]
    obs_real = [o for o in all_obs if o["address"] in real_addrs]
    obs = [o for o in all_obs if o["address"] in pnl_addrs]          # holders among the PnL-ranked top 500 (the original cohort)
    clean_obs = [o for o in obs if verdicts[o["address"]]["ok"]]
    clean_roi = [o for o in obs_roi if verdicts[o["address"]]["ok"]]
    clean_real = sorted([o for o in obs_real if verdicts[o["address"]]["ok"]], key=lambda o: -verdicts[o["address"]]["score"])
    clean_human = sorted([o for o in obs_real if verdicts[o["address"]]["hok"]], key=lambda o: -verdicts[o["address"]]["hscore"])
    for o in all_obs:
        o["hscore"] = verdicts[o["address"]]["hscore"]
    clean_broad = sorted([o for o in obs_real if verdicts[o["address"]]["bok"]], key=lambda o: -verdicts[o["address"]]["bscore"])
    for o in all_obs:
        o["score"] = verdicts[o["address"]]["score"]
        o["bscore"] = verdicts[o["address"]]["bscore"]
    reasons = {r: 0 for r in (*Q.REASONS, "unscreened")}
    for o in obs:
        v = verdicts[o["address"]]
        if not v["ok"]:
            reasons[v["reason"]] = reasons.get(v["reason"], 0) + 1
    reasons_roi = {r: 0 for r in (*Q.REASONS, "unscreened")}
    for o in obs_roi:
        v = verdicts[o["address"]]
        if not v["ok"]:
            reasons_roi[v["reason"]] = reasons_roi.get(v["reason"], 0) + 1
    quality = {"screened": len(obs), "passed": len(clean_obs), "reasons": {k: v for k, v in reasons.items() if v},
               "funnel": cohort.get("funnel"), "thresholds": {
                   "mm_fills_per_day": Q.MM_FILLS_PER_DAY, "mm_maker_share": Q.MM_MAKER_SHARE, "one_hit_share": Q.ONE_HIT_SHARE,
                   "min_trades": Q.MIN_TRADES, "min_active_days": Q.MIN_ACTIVE_DAYS, "min_positive_day_share": Q.MIN_POSITIVE_DAY_SHARE,
                   "hedge_ratio": list(Q.HEDGE_RATIO), "hedge_net_over_gross": Q.HEDGE_NET_OVER_GROSS,
                   "unrealised_share": Q.UNREALISED_SHARE, "flow_ratio": Q.FLOW_RATIO, "wash_turnover": Q.WASH_TURNOVER,
                   "wash_bps": Q.WASH_BPS}}
    levs = [o["ntl_total"] / o["equity"] for o in obs if o["ok"] and o["equity"] > 0]
    fpd = [qcache[o["address"]]["stats"]["fills_per_day"] for o in obs if o["address"] in qcache]
    mk_ = [qcache[o["address"]]["maker"] for o in obs if o["address"] in qcache and qcache[o["address"]].get("maker") is not None]

    def pct(xs, qs):
        return [float(np.percentile(xs, q)) for q in qs] if xs else None
    quality["profile"] = {"eff_leverage_pctl": pct(levs, (10, 25, 50, 75, 90)), "fills_per_day_pctl": pct(fpd, (10, 25, 50, 75, 90)),
                          "maker_share_pctl": pct(mk_, (10, 25, 50, 75, 90)), "n_effective_lev": len(levs)}
    reasons_real = {r: 0 for r in (*Q.REASONS, "unscreened")}
    for o in obs_real:
        v = verdicts[o["address"]]
        if not v["ok"]:
            reasons_real[v["reason"]] = reasons_real.get(v["reason"], 0) + 1
    quality["by_set"] = {"clean": len(clean_obs), "raw": len(obs), "roi_clean": len(clean_roi), "roi_raw": len(obs_roi), "real": len(clean_real), "broad": len(clean_broad), "human": len(clean_human)}
    reasons_broad = {}
    for o in obs_real:
        v = verdicts[o["address"]]
        if not v["bok"]:
            reasons_broad[v["breason"]] = reasons_broad.get(v["breason"], 0) + 1
    quality["broad"] = {"passed": len(clean_broad), "scanned_holders": len(obs_real), "reasons": reasons_broad,
                        "top": [{"a": o["address"][:6] + "…" + o["address"][-4:], "score": round(o["bscore"], 3), "eq": round(o["equity"]),
                                 "pnl7d": round(qcache[o["address"]]["stats"]["total"], 1),
                                 "pos_days": qcache[o["address"]]["stats"].get("pos_day_share"), "coins": sorted(o["pos"])} for o in clean_broad[:15]]}
    reasons_h = {}
    for o in obs_real:
        v = verdicts[o["address"]]
        if not v["hok"]:
            reasons_h[v["hreason"]] = reasons_h.get(v["hreason"], 0) + 1
    roi_by = {r["address"]: round(float(r.get("roi") or 0.0), 4) for r in real_traders}
    quality["human"] = {"universe": len(real_traders), "scanned": len(scanned), "holders": len(obs_real), "passed": len(clean_human),
                        "reasons": reasons_h, "thresholds": {"min_fills": Q.HUMAN_MIN_FILLS, "max_fills_per_day": Q.HUMAN_MAX_FPD, "max_maker": Q.HUMAN_MAX_MAKER,
                                                            "min_sleep_h": Q.HUMAN_MIN_SLEEP_H, "quiet_share": Q.HUMAN_QUIET_SHARE, "min_gap_cv": Q.HUMAN_MIN_GAP_CV,
                                                            "max_size_repeat": Q.HUMAN_MAX_SIZE_REPEAT},
                        "top": [{"a": o["address"][:6] + "…" + o["address"][-4:], "score": round(o["hscore"], 3), "eq": round(o["equity"]),
                                 "pnl30d": round(qcache[o["address"]]["stats"]["total"], 1), "coins": sorted(o["pos"]),
                                 "roi_month": roi_by.get(o["address"]), "sleep_h": (qcache[o["address"]].get("human") or {}).get("sleep_run_h"),
                                 "gap_cv": (qcache[o["address"]].get("human") or {}).get("gap_cv")} for o in clean_human[:15]]}
    quality["real"] = {"universe": len(real_traders), "scanned_holders": len(obs_real), "passed": len(clean_real),
                       "reasons": {k: v for k, v in reasons_real.items() if v},
                       "score_pctl": [float(np.percentile([o["score"] for o in clean_real], q)) for q in (10, 50, 90)] if clean_real else None,
                       "top": [{"a": o["address"][:6] + "…" + o["address"][-4:], "score": round(o["score"], 3), "eq": round(o["equity"]),
                                "pnl7d": round(qcache[o["address"]]["stats"]["total"], 1),
                                "pos_days": qcache[o["address"]]["stats"].get("pos_day_share"),
                                "coins": sorted(o["pos"])} for o in clean_real[:15]]}
    quality["funnel_live"] = {"leaderboard_rows": cohort["funnel"].get("rows"), "after_filters": cohort["funnel"].get("after_filters"),
                              "week_and_alltime_profitable": cohort["funnel"].get("week_and_alltime_profitable"),
                              "scanned": len(scanned), "holding": len(all_obs), "real_holding": len(obs_real), "real_passed": len(clean_real),
                              "tiny": cohort["funnel"].get("tiny"), "turnover": cohort["funnel"].get("turnover"), "not_profitable_month": cohort["funnel"].get("not_profitable_month"),
                              "real_equity_floor": cohort["funnel"].get("real_equity_floor"), "universe": len(real_traders), "human_passed": len(clean_human), "human_reasons": reasons_h,
                              "updated_unix": now_ms / 1000.0}
    quality["roi"] = {"screened": len(obs_roi), "passed": len(clean_roi), "reasons": {k: v for k, v in reasons_roi.items() if v}}

    def skill_of(o, skill):
        # PnL cohorts weigh by log(1 + month PnL in dollars); the ROI cohorts by log(1 + month ROI in percent, capped at 500)
        if skill == "human":
            return 100.0 * (o.get("hscore") or 0.0)
        if skill == "broad":
            return 100.0 * (o.get("bscore") or 0.0)
        if skill == "real":
            return 100.0 * (o.get("score") or 0.0)     # consistency score from the wallet check (0 to about 1)
        return min(100.0 * (o.get("roi") or 0.0), 500.0) if skill == "roi" else (o["perp_month_pnl"] or 0.0)

    def windows_for(subset, positions_at, coin, skill="pnl"):
        res_w = {}
        mark = market[coin]["mark"]
        windows = [("now", 0)] + [(f"{m}m", m) for m in config.WINDOWS_MIN]
        for label, m in windows:
            t = now_ms - m * 60_000
            px = mark if m == 0 else px_at(candles[coin], t, mark)
            votes = []
            flows = {k: 0 for k in ("opened", "added", "trimmed", "closed", "flipped")}
            flow_ntl = {k: 0.0 for k in flows}
            net_bought = 0.0
            unknown = 0
            for o in subset:
                a = o["address"]
                pos_t = positions_at[a].get(label)
                if pos_t is None:
                    unknown += 1
                    continue
                eq = o["equity"]
                if skill in ("human", "broad", "real"):
                    w = skill_weight(skill_of(o, skill))        # trader quality only: not account size, not position size
                else:
                    w = voter_weight(skill_of(o, skill), eq, pos_t * px)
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
                "verdict": verdict_from_p(lean["p_long"]) if lean["n_voters"] >= config.MIN_VOTERS_LIVE else "THIN",
                "flows": flows if m else None, "flow_notional": flow_ntl if m else None,
                "net_bought": net_bought if m else None, "unknown_wallets": unknown,
            }
        return res_w

    out_assets = {}
    for coin in config.ASSETS:
        mark = market[coin]["mark"]
        windows = [("now", 0)] + [(f"{m}m", m) for m in config.WINDOWS_MIN]
        positions_at = {}
        for o in all_obs:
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
        res_w = windows_for(clean_obs, positions_at, coin)
        res_raw = windows_for(obs, positions_at, coin)
        res_roi = windows_for(clean_roi, positions_at, coin, "roi")
        res_roi_raw = windows_for(obs_roi, positions_at, coin, "roi")
        res_real = windows_for(clean_real, positions_at, coin, "real")
        res_broad = windows_for(clean_broad, positions_at, coin, "broad")
        res_human = windows_for(clean_human, positions_at, coin, "human")
        comb = []
        for o in clean_obs:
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
        liq_map = liq_clusters(all_obs, coin, mark)
        out_assets[coin] = {"market": market[coin], "windows": res_w, "windows_raw": res_raw, "windows_roi": res_roi, "windows_roi_raw": res_roi_raw, "windows_real": res_real, "windows_broad": res_broad, "windows_human": res_human,
                            "liq_map": liq_map, "positions": comb, "state": herd_state(res_w, candles[coin], market[coin]["funding_hourly"]),
                            "state_roi": herd_state(res_roi, candles[coin], market[coin]["funding_hourly"]),
                            "state_human": herd_state(res_human, candles[coin], market[coin]["funding_hourly"]),
                            "state_broad": herd_state(res_broad, candles[coin], market[coin]["funding_hourly"]),
                            "state_real": herd_state(res_real, candles[coin], market[coin]["funding_hourly"]),
                            "state_raw": herd_state(res_raw, candles[coin], market[coin]["funding_hourly"]),
                            "state_roi_raw": herd_state(res_roi_raw, candles[coin], market[coin]["funding_hourly"])}

    plan = build_plan(out_assets, candles, max_lev)
    built = now_utc()
    payload = {
        "built_at_utc": iso_utc(built), "built_at_ist": format_ist(built), "built_at_unix": built.timestamp(), "herd_version": Q.HERD_VERSION,
        "cohort": {"built_at_utc": cohort["built_at_utc"], "size": len(pnl_traders), "roi_size": len(roi_traders), "real_universe": len(real_traders), "roi_stats": cohort.get("roi_stats"), "eligible": None, "candidates": None,
                   "state_ok": sum(1 for o in obs if o["ok"]), "fills_wallets": len(need),
                   "ranking": "perpMonth PnL from public portfolio endpoint", "roi_ranking": "1-month ROI on account value from the leaderboard, with a profitable week", "quality": quality},
        "assets": out_assets, "plan": plan, "sweep_seconds": round(time.monotonic() - t_wall, 1),
    }
    return payload


def _stamp_herd_version(payload: dict[str, Any]) -> None:
    """data/herd_versions.json: which herd definition was live when. Version 2 gets its start time from the first sweep that publishes it."""
    p = config.DATA_DIR / "herd_versions.json"
    try:
        d = json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        d = {"versions": [{"v": 1, "name": "Maker-based filter", "traders": 44, "note": "Original herd: strict filter that also rejected wallets for a high maker (limit-order) share."}]}
    v = int(payload.get("herd_version", 1))
    if v > 1 and not any(x["v"] == v for x in d["versions"]):
        ist = payload["built_at_ist"]
        d["versions"].append({"v": v, "name": "Maker-neutral filter", "traders": 123, "since_unix": payload["built_at_unix"], "since_ist": ist,
                              "note": f"Herd widened from 44 to 123 traders (maker-neutral filter) on {ist}. Calls made before this carry no herd_version (they are version 1); later calls carry herd_version {v}. Past calls are never edited."})
    d["current"] = v
    p.write_text(json.dumps(d, indent=1))
    (config.SITE_DATA_DIR / "herd_versions.json").write_text(json.dumps(d, indent=1))


def write_outputs(payload: dict[str, Any]) -> None:
    config.SITE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    av = config.DATA_DIR / "all_verified_holders.json"
    if av.exists() and "all_verified_holders" not in payload:
        try:
            payload["all_verified_holders"] = json.loads(av.read_text())
        except Exception:  # noqa: BLE001
            pass
    text = json.dumps(payload, separators=(",", ":"))
    config.SIGNAL_JSON.write_text(text)
    config.SITE_SIGNAL_JSON.write_text(text)
    _stamp_herd_version(payload)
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
