"""Live calls and their grading. At most ONE call a day per coin, or NO CALL.

The call rule is the one lead the research could not kill (funding at an extreme AND the clean herd stacked on the side that pays: fade
both), in the exact call format that was backtested: a limit order at the last close (the entry zone), a stop 3 ATR away, TP1 at 2R and TP2 at
4R with half the position at each, stop to breakeven after TP1, a one hour window to get filled, a 24 hour expiry, 10x isolated, $2 risked
of a $100 account.

Files (all public, no keys):
  data/calls.json   APPEND-ONLY list of calls. A call is written once and never edited or deleted.
  data/grades.json  one final grade per call, written once when the call closes (TP2, TP1+breakeven, SL, expired or no fill), plus the
                    open calls re-graded from public candles on every run.
  data/call_status.json  what the rule says right now per coin (a call, or NO CALL and why). Overwritten every run; not a call.
Run:  python -m app.calls
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

from . import config
from .bars import atr, tf_bars
from .hl_client import HyperliquidClient

log = logging.getLogger("herd.calls")
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
IST = timezone(timedelta(hours=5, minutes=30))
M15 = 15 * 60_000
H1 = 3_600_000
DAY = 86_400_000
COINS = ("HYPE", "SOL")
MAX_LEV = {"HYPE": 10.0, "SOL": 20.0}
SPEC = dict(n=1, gap=0.0, maker=True, stop=3.0, act=99.0, trail=99.0, hold=96, risk=0.02, tps=[(2.0, 0.5), (4.0, 0.5)], be=True, wait=4)
SPEC_TEXT = {"entry": "one limit order at the last close, valid for 1 hour", "stop_atr": 3.0, "tp1_r": 2.0, "tp2_r": 4.0, "split": [0.5, 0.5],
             "breakeven_after_tp1": True, "expiry_hours": 24, "leverage": 10, "risk_usd": 2.0, "account": 100.0, "max_calls_per_day_per_coin": 1}
MIN_VOTERS = 3
FEE_T, FEE_M = 0.00045, 0.00015


def _load_sim():
    spec = importlib.util.spec_from_file_location("herd_sim", ROOT / "research" / "v2" / "sim.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


SM = _load_sim()


class Mk:
    """Just enough market for sim_trade."""
    def __init__(self, coin, cs, fund):
        self.coin = coin
        self.t = np.array([int(c["t"]) for c in cs], np.int64)
        for k in ("o", "h", "l", "c"):
            setattr(self, k, np.array([float(c[k]) for c in cs]))
        self.max_lev = MAX_LEV[coin]
        self.f_t = np.array([int(x["time"]) for x in fund], np.int64)
        self.f_r = np.array([float(x["fundingRate"]) for x in fund])


def _read(p: Path, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def _write(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False))


def ist_stamp(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b %Y, %H:%M IST")


def evidence() -> dict:
    """What the backtest of this exact call format said (frozen into each call at the moment it is made)."""
    p = ROOT / "research" / "stress" / "calls_spec.json"
    ev = _read(p, None)
    if not ev:
        return {}
    d = ev["pick_detail"]["oos"]
    return {"source": "backtest of this call format, second half of 39 days, 6 cells, after fees and slippage", "n": d["n"], "win_rate": d["win"],
            "avg_trade_pct_of_account": d["mean"], "payoff": d["payoff"], "p_tp1": d["p_tp1"], "p_stop": d["p_stop"], "p_expired": d["p_expired"],
            "caveat": "20 days, one market regime, picked after looking. A prior, not a forecast."}


def decide(coin: str, herd: dict, fund: list, cs15: list, now_ms: int) -> tuple[Optional[dict], str]:
    """(call or None, reason). Pure function of public data."""
    if len(fund) < 170:
        return None, "funding history not available"
    fr = np.array([float(x["fundingRate"]) for x in fund])
    hist, cur = fr[-169:-1], fr[-1]
    lo, hi = np.percentile(hist, 10), np.percentile(hist, 90)
    pct = float((hist < cur).mean())
    fz = 1 if (cur >= hi and cur > 0) else (-1 if (cur <= lo and cur < 0) else 0)
    w = ((herd.get("assets") or {}).get(coin, {}).get("windows_real") or {}).get("now") or {}
    p, nv = w.get("p_long"), w.get("n_voters") or 0
    base = {"funding_hourly": float(cur), "funding_pct": pct, "herd_p_long": p, "herd_voters": nv}
    if fz == 0:
        return None, f"funding is not at an extreme (it sits at the {pct * 100:.0f}th percentile of its own last 7 days; the rule needs 90 or above with longs paying, or 10 or below with shorts paying)"
    if p is None or nv < MIN_VOTERS:
        return None, f"funding is extreme but the real-trader herd has only {nv} voters (needs {MIN_VOTERS})"
    hs = 1 if p > 0.5 else (-1 if p < 0.5 else 0)
    if hs != fz:
        return None, f"funding is extreme ({'longs pay' if fz > 0 else 'shorts pay'}) but the herd is on the other side ({p * 100:.0f}% long), so the crowd is not stacked"
    d = -fz                                     # fade the crowded side
    bars = tf_bars(np.array([int(c["t"]) for c in cs15], np.int64), *[np.array([float(c[k]) for c in cs15]) for k in ("o", "h", "l", "c")], "1h")
    A = atr(bars)
    done = [i for i in range(len(bars["t"])) if bars["t"][i] + H1 <= now_ms and not np.isnan(A[i])]
    if not done:
        return None, "not enough candles for the stop distance"
    a = float(A[done[-1]])
    closed = [c for c in cs15 if int(c["t"]) + M15 <= now_ms]
    ref = float(closed[-1]["c"])
    liq = 1.0 / 10 - 1.0 / (2.0 * MAX_LEV[coin])
    sd = min(SPEC["stop"] * a / ref, 0.6 * liq)
    sl = ref * (1 - d * sd)
    tp1, tp2 = ref * (1 + d * 2 * sd), ref * (1 + d * 4 * sd)
    ntl = min(10.0 * 100.0, SPEC["risk"] * 100.0 / sd)
    risk_usd = ntl * sd
    fees = ntl * (FEE_M + FEE_T)                # entry maker + a taker exit, the worst case
    tp1_usd, tp2_usd = 0.5 * 2 * risk_usd, 0.5 * 4 * risk_usd
    ev = evidence()
    call = {
        "id": f"{coin}-{datetime.fromtimestamp(now_ms / 1000, timezone.utc).strftime('%Y%m%d-%H%M')}",
        "coin": coin, "created_ms": int(now_ms), "created_ist": ist_stamp(now_ms), "day_utc": int(now_ms // DAY),
        "side": "LONG" if d > 0 else "SHORT", "leverage": 10, "account_usd": 100.0,
        "ref": ref, "atr_1h": a, "entry": ref, "entry_zone": [ref, ref * (1 - d * 0.1 * a / ref)],
        "sl": sl, "tp1": tp1, "tp2": tp2, "split": [0.5, 0.5], "breakeven_after_tp1": True, "stop_pct": sd,
        "notional_usd": ntl, "margin_usd": ntl / 10.0, "risk_usd": risk_usd, "reward_tp1_usd": tp1_usd, "reward_tp2_usd": tp2_usd,
        "reward_if_all_usd": tp1_usd + tp2_usd, "rr": (tp1_usd + tp2_usd) / risk_usd, "fees_usd_worst": fees,
        "entry_valid_until_ms": int(now_ms + H1 + M15), "expires_ms": int(now_ms + 24 * H1),
        "validity": "The limit order stays live for 1 hour. If it is not filled by then the call is void and is not graded as a win or a loss. A filled trade is closed at market after 24 hours if neither TP nor SL was hit.",
        "invalidation": "Invalid if price reaches the stop before the entry fills, or if the entry is not filled within 1 hour. After a fill, the stop is the only invalidation; after TP1 it moves to breakeven.",
        "why": base, "evidence": ev,
        "expected_roi_usd": (ev.get("avg_trade_pct_of_account") or 0) * 100.0 if ev else None,
        "probability_win": ev.get("win_rate") if ev else None,
        "spec": SPEC_TEXT,
    }
    return call, "call"


def grade(call: dict, cs15: list, fund: list, now_ms: int) -> dict:
    """Replay one call on public 15m candles with the same simulator as the backtest. Final once it closes or expires."""
    base = {"id": call["id"], "coin": call["coin"], "side": call["side"], "created_ms": call["created_ms"], "graded_ms": int(now_ms)}
    mk = Mk(call["coin"], cs15, fund)
    d = 1 if call["side"] == "LONG" else -1
    i0 = int(np.searchsorted(mk.t, ((call["created_ms"] + M15 - 1) // M15) * M15))
    if i0 >= len(mk.t) - 1:
        return {**base, "status": "open", "final": False, "note": "waiting for the first candle after the call"}
    end = len(mk.t)
    expired_by_clock = now_ms >= call["expires_ms"] + M15
    tr, nxt = SM.sim_trade(mk, i0, d, call["ref"], call["atr_1h"], SPEC, max_i=min(end, i0 + SPEC["hold"] + 1))
    last_full = int(mk.t[-1]) + M15
    if tr is None:
        waited = last_full >= call["entry_valid_until_ms"]
        return {**base, "status": "no_fill" if waited else "open", "final": bool(waited), "roi_usd": 0.0 if waited else None, "ret": 0.0 if waited else None,
                "note": "entry never filled inside the hour, call void" if waited else "limit order still live"}
    done = tr["reason"] in ("stop", "tp", "liquidated") or (tr["reason"] == "time stop" and expired_by_clock and last_full >= call["expires_ms"])
    status = {"tp": "tp2", "stop": ("tp1_then_breakeven" if tr["tp_hits"] >= 1 else "sl"), "time stop": "expired", "liquidated": "liquidated"}.get(tr["reason"], tr["reason"])
    if tr["reason"] == "time stop" and tr["tp_hits"] >= 1:
        status = "expired_after_tp1"
    out = {**base, "status": status if done else "open", "final": bool(done), "ret": float(tr["ret"]), "roi_usd": float(tr["ret"]) * 100.0, "tp_hits": tr["tp_hits"],
           "r_multiple": float(tr["ret"]) / SPEC["risk"], "t_in": tr["t_in"], "t_out": tr["t_out"], "exit": tr["exit"], "exit_reason": tr["reason"],
           "fees_usd": float(tr["fees"]) if tr.get("fees") is not None else None}
    if not done:
        out["note"] = "filled, trade still running; mark-to-market not shown, only closed results are scored"
        out["ret"], out["roi_usd"] = None, None
    return out


def stats(calls: list, grades: dict) -> dict:
    rows = [(c, grades[c["id"]]) for c in calls if c["id"] in grades and grades[c["id"]].get("final")]
    traded = [(c, g) for c, g in rows if g["status"] != "no_fill"]
    eq, curve, peak, mdd = 100.0, [[None, 100.0]], 100.0, 0.0
    for c, g in sorted(traded, key=lambda x: x[1].get("t_out") or x[0]["created_ms"]):
        eq *= 1 + g["ret"]; peak = max(peak, eq); mdd = max(mdd, 1 - eq / peak); curve.append([g.get("t_out"), round(eq, 4)])
    wins = sum(1 for _, g in traded if g["ret"] > 0)
    return {"calls": len(calls), "graded": len(rows), "traded": len(traded), "no_fill": len(rows) - len(traded), "open": sum(1 for c in calls if not (grades.get(c["id"]) or {}).get("final")),
            "wins": wins, "losses": len(traded) - wins, "win_rate": (wins / len(traded)) if traded else None,
            "roi_total_pct": (eq / 100.0 - 1) * 100.0, "final_balance": eq, "avg_roi_usd": (sum(g["roi_usd"] for _, g in traded) / len(traded)) if traded else None,
            "max_drawdown_pct": mdd * 100.0, "curve": curve[1:]}


async def run(now_ms: Optional[int] = None) -> dict:
    now_ms = int(now_ms or time.time() * 1000)
    herd = _read(DATA / "herd.json", {})
    calls_p, grades_p = DATA / "calls.json", DATA / "grades.json"
    calls = _read(calls_p, {"spec": SPEC_TEXT, "calls": []})
    gr = _read(grades_p, {"final": {}, "open": {}})
    status: dict[str, Any] = {}
    async with HyperliquidClient() as hl:
        for coin in COINS:
            fund = await hl.funding_history(coin, now_ms - 9 * DAY, now_ms)
            cs = await hl.candles(coin, "15m", now_ms - 5 * DAY, now_ms)
            today = now_ms // DAY
            have = [c for c in calls["calls"] if c["coin"] == coin and c["day_utc"] == today]
            opens = [c for c in calls["calls"] if c["coin"] == coin and not gr["final"].get(c["id"])]
            if have:
                status[coin] = {"call": have[0]["id"], "reason": "already called today: one call a day per coin"}
            elif opens:
                status[coin] = {"call": None, "reason": "a call from an earlier day is still open: one position at a time"}
            else:
                call, why = decide(coin, herd, fund, cs, now_ms)
                if call:
                    calls["calls"].append(call)                       # append only, never edited
                    status[coin] = {"call": call["id"], "reason": "call made"}
                    log.info("NEW CALL %s %s", call["id"], call["side"])
                else:
                    status[coin] = {"call": None, "reason": why}
            # grade every call of this coin that is not final
            for c in calls["calls"]:
                if c["coin"] != coin or gr["final"].get(c["id"]):
                    continue
                f2 = await hl.funding_history(coin, c["created_ms"] - H1, now_ms)
                cs2 = await hl.candles(coin, "15m", c["created_ms"] - 2 * H1, now_ms)
                g = grade(c, cs2, f2, now_ms)
                if g["final"]:
                    gr["final"][c["id"]] = g; gr["open"].pop(c["id"], None)       # written once
                else:
                    gr["open"][c["id"]] = g
    _write(calls_p, calls)
    gr["stats"] = stats(calls["calls"], gr["final"])
    gr["updated_ms"] = now_ms
    _write(grades_p, gr)
    _write(DATA / "call_status.json", {"updated_ms": now_ms, "updated_ist": ist_stamp(now_ms), "coins": status, "spec": SPEC_TEXT, "evidence": evidence()})
    sd = ROOT / "site" / "data"
    for n in ("calls.json", "grades.json", "call_status.json"):
        (sd / n).write_text((DATA / n).read_text())
    return status


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    print(json.dumps(asyncio.run(run()), indent=1))


if __name__ == "__main__":
    main()
