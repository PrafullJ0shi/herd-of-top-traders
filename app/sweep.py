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
from .lean import bootstrap_interval, verdict_from_p, voter_weight, weighted_lean
from .timeutil import format_ist, iso_utc, now_utc

log = logging.getLogger("herd")
M15 = 15 * 60_000


def _f(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


FUNNEL: dict[str, int] = {}


def filter_leaderboard(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept = []
    f = {"rows": len(rows), "tiny": 0, "turnover": 0, "not_profitable_month": 0}
    for row in rows:
        equity = _f(row.get("accountValue"))
        month = dict(row.get("windowPerformances") or []).get("month") or {}
        pnl, vlm = _f(month.get("pnl")), _f(month.get("vlm"))
        if equity < config.MIN_EQUITY:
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
                     "equity": equity, "month_pnl_lb": pnl, "month_vlm": vlm, "turnover": turnover})
    kept.sort(key=lambda r: r["month_pnl_lb"], reverse=True)
    FUNNEL.clear(); FUNNEL.update(f)
    return kept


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
    rows = await client.fetch_leaderboard()
    cands = filter_leaderboard(rows)[: config.CANDIDATE_POOL]
    log.info("%d leaderboard rows, %d after filters, scoring %d", len(rows), len(cands), len(cands))

    async def one(r: dict[str, Any]) -> dict[str, Any]:
        try:
            ps = portfolio_summary(await client.portfolio(r["address"]))
            return {**r, "perp_month_pnl": ps["pnl"], "flow_ratio": ps["flow_ratio"]}
        except Exception as exc:  # noqa: BLE001
            log.warning("portfolio failed %s: %s", r["address"][:10], exc)
            return {**r, "perp_month_pnl": None, "flow_ratio": None}

    scored = await _gather("portfolio", cands, one)
    ok = [r for r in scored if r["perp_month_pnl"] is not None and r["perp_month_pnl"] > config.MIN_MONTH_PNL]
    ok.sort(key=lambda r: r["perp_month_pnl"], reverse=True)
    built = now_utc()
    return {"built_at_unix": built.timestamp(), "built_at_utc": iso_utc(built), "candidates": len(cands),
            "eligible": len(ok), "funnel": dict(FUNNEL), "traders": ok[: config.TOP_N]}


def cohort_fresh(c: Optional[dict[str, Any]]) -> bool:
    return bool(c and c.get("traders") and time.time() - float(c.get("built_at_unix", 0)) < config.COHORT_TTL_SEC)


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
    todo = [o for o in obs if o["address"] not in cache or now_ms - cache[o["address"]]["t"] > ttl]
    todo.sort(key=lambda o: cache.get(o["address"], {}).get("t", 0))      # never-screened first, then oldest
    todo = todo[: config.QUALITY_MAX_REFRESH if cache else len(todo)]
    start = now_ms - Q.WINDOW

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
            now_eff, span = now_ms, Q.WINDOW
        stats = Q.window_stats(t, v, now_eff, span)
        crossed = [f.get("crossed") for f in fills if f.get("crossed") is not None]
        maker = (1.0 - sum(1 for c in crossed if c) / len(crossed)) if crossed else None
        cache[a] = {"t": now_ms, "stats": stats, "maker": maker, "truncated": bool(trunc), "n": len(fills)}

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
        vd = Q.judge(c["stats"], c.get("maker"), None, 0, ex)
        out[a] = {"ok": vd.ok, "reason": vd.reason, "score": round(vd.score, 4)}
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
        candles = {c: sorted(await client.candles(c, "15m", now_ms - 200 * 3600_000, now_ms), key=lambda x: x["t"])
                   for c in config.ASSETS}

        async def st(r: dict[str, Any]) -> dict[str, Any]:
            try:
                return {**r, **extract(await client.clearinghouse_state(r["address"])), "ok": True}
            except Exception as exc:  # noqa: BLE001
                log.warning("state failed %s: %s", r["address"][:10], exc)
                return {**r, "equity": r["equity"], "pos": {}, "ok": False}

        obs = await _gather("clearinghouseState", traders, st)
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
    clean_obs = [o for o in obs if verdicts[o["address"]]["ok"]]
    reasons = {r: 0 for r in (*Q.REASONS, "unscreened")}
    for v in verdicts.values():
        if not v["ok"]:
            reasons[v["reason"]] = reasons.get(v["reason"], 0) + 1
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
    quality["by_set"] = {"clean": len(clean_obs), "raw": len(obs)}

    def windows_for(subset, positions_at, coin):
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
        res_w = windows_for(clean_obs, positions_at, coin)
        res_raw = windows_for(obs, positions_at, coin)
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
        out_assets[coin] = {"market": market[coin], "windows": res_w, "windows_raw": res_raw, "positions": comb,
                            "state": herd_state(res_w, candles[coin], market[coin]["funding_hourly"])}

    plan = build_plan(out_assets, candles, max_lev)
    built = now_utc()
    payload = {
        "built_at_utc": iso_utc(built), "built_at_ist": format_ist(built), "built_at_unix": built.timestamp(),
        "cohort": {"built_at_utc": cohort["built_at_utc"], "size": len(traders), "eligible": cohort.get("eligible"),
                   "candidates": cohort.get("candidates"),
                   "state_ok": sum(1 for o in obs if o["ok"]), "fills_wallets": len(need),
                   "ranking": "perpMonth PnL from public portfolio endpoint", "quality": quality},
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
