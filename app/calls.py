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
from . import liquidity as LQ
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
    base = {"funding_hourly": float(cur), "funding_pct": pct, "herd_p_long": p, "herd_voters": nv, "herd_version": int(herd.get("herd_version", 1))}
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
        "coin": coin, "herd_version": int(herd.get("herd_version", 1)), "created_ms": int(now_ms), "created_ist": ist_stamp(now_ms), "day_utc": int(now_ms // DAY),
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


# ---------------------------------------------------------------- frozen rule B: big-bar continuation (forward test)
# FROZEN on 28 Nov 2026. Never change these numbers; a different variant must get a new rule id and a new, empty record.
RULES = {
    "FHF": {"name": "Funding + herd fade", "frozen": "funding at the 10th/90th percentile of its last 7 days AND the real-trader herd on the paying side: fade both. 1h ATR stop 3, TP1 2R / TP2 4R, 50/50, breakeven after TP1, 24h expiry, 2% risk, 10x, limit at the last close for 1 hour."},
    "BBC": {"name": "Big-bar continuation", "frozen": "a closed 4h bar whose body is at least 1.5 ATR(14, 4h): trade the same way. Stop 2.5 ATR, single target 3R, 48h time limit, 2% risk, notional capped at 3x the account. Entry is a post-only limit at the last close, valid 8 hours, then cancelled (unfilled = no trade)."},
    "FZE": {"name": "Funding-extreme fade with the 4h EMA 200", "frozen": "funding z-score of at least 1.5 (24h mean funding against the prior 30 days of the same series) on a just-closed 4h bar: fade it, only WITH the 4h EMA 200 trend (short below it, long above it). Post-only limit at the last close, valid 24h, unfilled = no trade. Stop 2.5 ATR(14, 4h), single target 3R, 48h time limit, 2% risk, notional capped at 3x. Frozen 29 Nov 2026 after a 2-year backtest on 20 coins that did NOT pass the reality check; this is its forward test, starting from zero."},
}
FZE = dict(z=1.5, ema=200, stop=2.5, tp=3.0, hold_h=48, risk=0.02, ntl_cap=3.0, window_ms=60 * 60_000, fill_h=24)
BBC = dict(k=1.5, stop=2.5, tp=3.0, hold_h=48, risk=0.02, ntl_cap=3.0, window_ms=60 * 60_000, fill_h=8)
MAKER = 0.00015
SLIP = {"HYPE": 0.0003, "SOL": 0.0002}


def evidence_bbc(coin: str) -> dict:
    b = _read(ROOT / "research" / "stress" / "bigbar_check.json", {}).get("k1.5 sl2.5 tp3 48h", {})
    if not b:
        return {}
    r = b.get(coin, {}).get("base", {})
    both = [b[c]["base"] for c in ("HYPE", "SOL") if c in b]
    n = sum(x["trades"] for x in both)
    return {"source": "backtest of this exact rule on about 2 years of 4h bars, fees, slippage and funding charged", "n": n, "win_rate": sum(x["win"] * x["trades"] for x in both) / n if n else None,
            "avg_trade_pct_of_account": sum(x["mean_pnl_pct"] * x["trades"] for x in both) / n / 100.0 if n else None, "this_coin": {"n": r.get("trades"), "win_rate": r.get("win"), "growth_100": r.get("growth")},
            "caveat": "found by looking at that same history, 128 variants tried, reality check not significant (p 0.23). BTC and ETH, never used to choose it, were mixed. A forward test, not a forecast."}


def decide_bbc(coin: str, cs15: list, now_ms: int) -> tuple[Optional[dict], str]:
    t = np.array([int(c["t"]) for c in cs15], np.int64)
    bars = tf_bars(t, *[np.array([float(c[k]) for c in cs15]) for k in ("o", "h", "l", "c")], "4h")
    if len(bars["t"]) < 16:
        return None, "not enough 4h bars yet"
    A = atr(bars); i = len(bars["t"]) - 1
    close_ms = int(bars["t"][i]) + 4 * H1
    if not (close_ms <= now_ms < close_ms + BBC["window_ms"]):
        return None, "no 4h bar closed in the last 60 minutes, so this rule has nothing to act on (it only looks at a bar that has just closed)"
    body = (bars["c"][i] - bars["o"][i]) / A[i]
    if abs(body) < BBC["k"]:
        return None, f"the last 4h bar moved {abs(body):.1f} ATR; the rule needs {BBC['k']} or more"
    d = 1 if body > 0 else -1
    closed = [c for c in cs15 if int(c["t"]) + M15 <= now_ms]
    ref = float(closed[-1]["c"]); a = float(A[i]); sd = BBC["stop"] * a / ref
    if sd <= 0 or sd > 0.5:
        return None, "stop distance out of range"
    ntl = min(BBC["ntl_cap"] * 100.0, BBC["risk"] * 100.0 / sd); risk_usd = ntl * sd
    sl, tp = ref * (1 - d * sd), ref * (1 + d * BBC["tp"] * sd)
    fees = ntl * (MAKER + MAKER); ev = evidence_bbc(coin)   # maker entry and maker target; a stop would cost a taker fee
    call = {
        "id": f"BBC-{coin}-{datetime.fromtimestamp(now_ms / 1000, timezone.utc).strftime('%Y%m%d-%H%M')}", "rule": "BBC", "rule_name": RULES["BBC"]["name"], "frozen_params": RULES["BBC"]["frozen"],
        "coin": coin, "created_ms": int(now_ms), "created_ist": ist_stamp(now_ms), "day_utc": int(now_ms // DAY), "side": "LONG" if d > 0 else "SHORT",
        "leverage": 10, "account_usd": 100.0, "ref": ref, "atr_1h": a, "atr_4h": a, "entry": ref, "entry_zone": [ref, ref],
        "sl": sl, "tp1": tp, "tp2": None, "split": [1.0], "breakeven_after_tp1": False, "stop_pct": sd, "notional_usd": ntl, "margin_usd": ntl / 10.0, "risk_usd": risk_usd,
        "reward_tp1_usd": risk_usd * BBC["tp"], "reward_tp2_usd": 0.0, "reward_if_all_usd": risk_usd * BBC["tp"], "rr": BBC["tp"], "fees_usd_worst": fees,
        "entry_valid_until_ms": int(now_ms + BBC["fill_h"] * H1), "expires_ms": int(now_ms + (BBC["fill_h"] + BBC["hold_h"]) * H1),
        "validity": "Post-only limit, valid for 8 hours. If it is not filled by then, cancel it: the call is void and is not graded as a win or a loss. Do not chase. A filled trade is closed after 48 hours if neither the target nor the stop was hit.",
        "invalidation": "Void if the limit is not filled in 8 hours. After a fill the stop is the only invalidation. Not re-entered after a stop.",
        "why": {"bar_body_atr": float(body), "bar_close": float(bars["c"][i]), "bar_open": float(bars["o"][i])}, "evidence": ev,
        "expected_roi_usd": (ev.get("avg_trade_pct_of_account") or 0) * 100.0 if ev else None, "probability_win": ev.get("win_rate") if ev else None,
        "spec": {"entry": "post-only limit at the last close, 8h", "stop_atr": BBC["stop"], "tp1_r": BBC["tp"], "split": [1.0], "expiry_hours": BBC["hold_h"], "leverage": 10, "risk_usd": 2.0, "account": 100.0},
    }
    return call, "call"


def decide_fze(coin: str, cs4: list, cs15: list, fund: list, now_ms: int) -> tuple[Optional[dict], str]:
    """Rule C. Same exits as rule B; the signal is an extreme in funding, taken only with the 4h EMA 200 trend. Needs 35 days of 15m candles and 33 days of funding."""
    cl4 = [c for c in cs4 if int(c["t"]) + 4 * H1 <= now_ms]            # closed 4h candles only
    bars = {"t": np.array([int(c["t"]) for c in cl4], np.int64), **{k: np.array([float(c[k]) for c in cl4]) for k in ("o", "h", "l", "c")}}
    n = len(bars["t"])
    if n < 300 or not fund:
        return None, "not enough history yet for the 4h EMA 200 and the funding z-score"
    i = n - 1; close_ms = int(bars["t"][i]) + 4 * H1
    if not (close_ms <= now_ms < close_ms + FZE["window_ms"]):
        return None, "no 4h bar closed in the last 60 minutes, so this rule has nothing to act on"
    ft = np.array([int(x["time"]) for x in fund], np.int64); fr = np.array([float(x["fundingRate"]) for x in fund])
    f24 = np.full(n, np.nan)
    for k in range(max(0, n - 190), n):
        m = (ft >= bars["t"][k] + 4 * H1 - 24 * H1) & (ft < bars["t"][k] + 4 * H1)
        if m.sum() >= 18:
            f24[k] = fr[m].mean()
    w = f24[i - 180:i]; w = w[~np.isnan(w)]
    if len(w) <= 60 or w.std() <= 0 or np.isnan(f24[i]):
        return None, "funding history too short for a z-score"
    z = float((f24[i] - w.mean()) / w.std())
    if abs(z) < FZE["z"]:
        return None, f"funding z-score is {z:+.2f}; the rule needs {FZE['z']} or more either way"
    d = -1 if z > 0 else 1
    e200 = float(LQ.ema(bars["c"], 200)[i]); cl = float(bars["c"][i])
    if d * (cl - e200) <= 0:
        return None, f"funding z {z:+.2f} would fade {'longs' if d < 0 else 'shorts'}, but price is {'above' if cl > e200 else 'below'} the 4h EMA 200 ({e200:.4g}), against the trend, so no trade"
    A = atr(bars); a = float(A[i])
    closed = [c for c in cs15 if int(c["t"]) + M15 <= now_ms]
    ref = float(closed[-1]["c"]); sd = FZE["stop"] * a / ref
    if sd <= 0 or sd > 0.5:
        return None, "stop distance out of range"
    ntl = min(FZE["ntl_cap"] * 100.0, FZE["risk"] * 100.0 / sd); risk_usd = ntl * sd
    sl, tp = ref * (1 - d * sd), ref * (1 + d * FZE["tp"] * sd)
    fees = ntl * (MAKER + MAKER)
    ev = _read(ROOT / "research" / "stress" / "ema_fade_check.json", {}).get("all", {})
    call = {
        "id": f"FZE-{coin}-{datetime.fromtimestamp(now_ms / 1000, timezone.utc).strftime('%Y%m%d-%H%M')}", "rule": "FZE", "rule_name": RULES["FZE"]["name"], "frozen_params": RULES["FZE"]["frozen"],
        "coin": coin, "created_ms": int(now_ms), "created_ist": ist_stamp(now_ms), "day_utc": int(now_ms // DAY), "side": "LONG" if d > 0 else "SHORT",
        "leverage": 10, "account_usd": 100.0, "ref": ref, "atr_1h": a, "atr_4h": a, "entry": ref, "entry_zone": [ref, ref],
        "sl": sl, "tp1": tp, "tp2": None, "split": [1.0], "breakeven_after_tp1": False, "stop_pct": sd, "notional_usd": ntl, "margin_usd": ntl / 10.0, "risk_usd": risk_usd,
        "reward_tp1_usd": risk_usd * FZE["tp"], "reward_tp2_usd": 0.0, "reward_if_all_usd": risk_usd * FZE["tp"], "rr": FZE["tp"], "fees_usd_worst": fees,
        "entry_valid_until_ms": int(now_ms + FZE["fill_h"] * H1), "expires_ms": int(now_ms + (FZE["fill_h"] + FZE["hold_h"]) * H1),
        "validity": "Post-only limit, valid for 24 hours. If it is not filled by then, cancel it: the call is void and is not graded as a win or a loss. Do not chase.",
        "invalidation": "Void if the limit is not filled in 24 hours. After a fill the stop is the only invalidation. Not re-entered after a stop.",
        "why": {"funding_z": z, "ema200_4h": e200, "bar_close": cl}, "evidence": ev,
        "expected_roi_usd": ev.get("mean_pnl_pct") if ev else None, "probability_win": ev.get("win") if ev else None,
        "spec": {"entry": "post-only limit at the last close, 24h", "stop_atr": FZE["stop"], "tp1_r": FZE["tp"], "split": [1.0], "expiry_hours": FZE["hold_h"], "leverage": 10},
    }
    return call, "call"


def enrich(call: dict, snap: Optional[dict]) -> dict:
    """Attach the smart-money context to a call: the trend check, trap risk, the pools around the price and a Strong / Weak tag with its reasons."""
    d = 1 if call["side"] == "LONG" else -1
    lv = (snap or {}).get("levels") or {}
    es = LQ.ema_state(lv, d) if lv else {"aligned": None, "text": "EMA levels not available"}
    pl = (snap or {}).get("pools") or []
    tr = LQ.trap_risk(d, lv, pl) if lv else {"flag": False}
    checks = []
    w = call.get("why") or {}
    if call.get("rule") == "FZE":
        checks.append((abs(w.get("funding_z", 0)) >= 2.0, "funding z-score is 2 or more" if abs(w.get("funding_z", 0)) >= 2.0 else "funding z-score is between 1.5 and 2"))
    elif call.get("rule") == "BBC":
        checks.append((abs(w.get("bar_body_atr", 0)) >= 2.5, "the 4h bar was 2.5 ATR or more" if abs(w.get("bar_body_atr", 0)) >= 2.5 else "the 4h bar was only 1.5 to 2.5 ATR (the weaker, more frequent version)"))
    else:
        pct = w.get("funding_pct"); p = w.get("herd_p_long")
        ext = pct is not None and (pct <= 0.05 or pct >= 0.95)
        checks.append((ext, "funding is in its extreme 5%" if ext else "funding is extreme but not in the top 5%"))
        lean = p is not None and ((d < 0 and p >= 0.6) or (d > 0 and p <= 0.4))
        checks.append((lean, "the herd leans hard (60/40 or more) to the paying side" if lean else "the herd lean is weak (inside 40 to 60%)"))
    checks.append((es.get("aligned") is True, "with the 4h EMA 200 trend" if es.get("aligned") is True else ("against the 4h EMA 200 trend" if es.get("aligned") is False else "trend unknown")))
    checks.append((not tr.get("flag"), "no big pool right ahead" if not tr.get("flag") else "trap risk: a big pool sits right ahead"))
    good = sum(1 for ok, _ in checks if ok)
    level = "Strong" if good >= len(checks) - (1 if call.get("rule") != "BBC" else 0) and good >= 3 else "Weak"
    call["context"] = {"ema": es, "trap": tr, "pools": pl[:8], "walls": (snap or {}).get("walls"), "liq_map": (snap or {}).get("liq_map"), "levels": lv}
    call["confidence"] = {"level": level, "score": f"{good} of {len(checks)}", "reasons": [{"ok": bool(ok), "text": t} for ok, t in checks],
                          "note": "A tag on signal quality from the checks above. It is not a win probability: neither rule is a proven edge."}
    return call


def grade_bbc(call: dict, cs15: list, fund: list, now_ms: int) -> dict:
    """Post-only limit at the call's entry price, valid 8 hours (a fill needs price to trade THROUGH the limit); then a stop 2.5 ATR away and a 3R target, 48 hours max.
    Same worst-case rules as the backtest: in the fill candle the stop is checked first and a target cannot be hit. Maker fees on the entry and the target, taker plus slippage on a stop or a time exit."""
    base = {"id": call["id"], "coin": call["coin"], "side": call["side"], "created_ms": call["created_ms"], "graded_ms": int(now_ms), "rule": call.get("rule", "BBC")}
    t = np.array([int(c["t"]) for c in cs15], np.int64)
    o, h, l, c = [np.array([float(x[k]) for x in cs15]) for k in ("o", "h", "l", "c")]
    d = 1 if call["side"] == "LONG" else -1
    i0 = int(np.searchsorted(t, ((call["created_ms"] + M15 - 1) // M15) * M15))
    if i0 >= len(t):
        return {**base, "status": "open", "final": False, "phase": "waiting", "note": "waiting for the first candle after the call"}
    px = call["entry"]; slip = SLIP[call["coin"]]
    fill = None
    for j in range(i0, len(t)):
        if int(t[j]) >= call["entry_valid_until_ms"]:
            break
        if (d > 0 and l[j] < px) or (d < 0 and h[j] > px):
            fill = j; break
    if fill is None:
        waited = int(t[-1]) + M15 >= call["entry_valid_until_ms"]
        return {**base, "status": "no_fill" if waited else "open", "final": bool(waited), "phase": "closed" if waited else "waiting", "roi_usd": 0.0 if waited else None, "ret": 0.0 if waited else None,
                "note": "limit not filled inside its window, call void" if waited else "limit order still live"}
    end = min(len(t), fill + BBC["hold_h"] * 4 + 1); ex = why = None; j = fill
    for j in range(fill, end):
        lo, hi = l[j], h[j]
        if (d > 0 and lo <= call["sl"]) or (d < 0 and hi >= call["sl"]):
            ex, why = call["sl"], "stop"; break
        if j > fill and ((d > 0 and hi >= call["tp1"]) or (d < 0 and lo <= call["tp1"])):
            ex, why = call["tp1"], "tp"; break
    clock_done = int(t[-1]) + M15 >= int(t[fill]) + BBC["hold_h"] * H1
    if ex is None:
        if not clock_done:
            return {**base, "status": "open", "final": False, "phase": "open", "t_in": int(t[fill]), "entry_px": float(px), "note": "filled, trade still running; only closed results are scored", "ret": None, "roi_usd": None}
        j = end - 1; ex, why = c[j], "time stop"
    exit_adj = ex if why == "tp" else ex * (1 - d * slip)
    ft = np.array([int(x["time"]) for x in fund], np.int64); fr = np.array([float(x["fundingRate"]) for x in fund])
    fsum = float(fr[(ft > t[fill]) & (ft <= t[j] + M15)].sum()) if len(ft) else 0.0
    ntl = call["notional_usd"]; fee_out = MAKER if why == "tp" else FEE_T
    pnl = ntl * (d * (exit_adj - px) / px) - ntl * (MAKER + fee_out) - ntl * d * fsum
    ret = pnl / 100.0
    status = {"tp": "target", "stop": "sl", "time stop": "expired"}[why]
    return {**base, "status": status, "final": True, "phase": "closed", "ret": float(ret), "roi_usd": float(pnl), "tp_hits": 1 if why == "tp" else 0, "r_multiple": float(ret / BBC["risk"]), "t_in": int(t[fill]), "t_out": int(t[j]),
            "exit": float(ex), "exit_reason": why, "fees_usd": float(ntl * (MAKER + fee_out))}


def grade(call: dict, cs15: list, fund: list, now_ms: int) -> dict:
    """Replay one call on public 15m candles with the same simulator as the backtest. Final once it closes or expires."""
    if call.get("rule") in ("BBC", "FZE"):
        return grade_bbc(call, cs15, fund, now_ms)
    base = {"id": call["id"], "coin": call["coin"], "side": call["side"], "created_ms": call["created_ms"], "graded_ms": int(now_ms)}
    mk = Mk(call["coin"], cs15, fund)
    d = 1 if call["side"] == "LONG" else -1
    i0 = int(np.searchsorted(mk.t, ((call["created_ms"] + M15 - 1) // M15) * M15))
    if i0 >= len(mk.t) - 1:
        return {**base, "status": "open", "final": False, "phase": "waiting", "note": "waiting for the first candle after the call"}
    end = len(mk.t)
    expired_by_clock = now_ms >= call["expires_ms"] + M15
    tr, nxt = SM.sim_trade(mk, i0, d, call["ref"], call["atr_1h"], SPEC, max_i=min(end, i0 + SPEC["hold"] + 1))
    last_full = int(mk.t[-1]) + M15
    if tr is None:
        waited = last_full >= call["entry_valid_until_ms"]
        return {**base, "status": "no_fill" if waited else "open", "final": bool(waited), "phase": "closed" if waited else "waiting", "roi_usd": 0.0 if waited else None, "ret": 0.0 if waited else None,
                "note": "entry never filled inside the hour, call void" if waited else "limit order still live"}
    done = tr["reason"] in ("stop", "tp", "liquidated") or (tr["reason"] == "time stop" and expired_by_clock and last_full >= call["expires_ms"])
    status = {"tp": "tp2", "stop": ("tp1_then_breakeven" if tr["tp_hits"] >= 1 else "sl"), "time stop": "expired", "liquidated": "liquidated"}.get(tr["reason"], tr["reason"])
    if tr["reason"] == "time stop" and tr["tp_hits"] >= 1:
        status = "expired_after_tp1"
    out = {**base, "status": status if done else "open", "final": bool(done), "phase": "closed" if done else ("tp1_be" if tr["tp_hits"] >= 1 else "open"), "ret": float(tr["ret"]), "roi_usd": float(tr["ret"]) * 100.0, "tp_hits": tr["tp_hits"],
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
    return {"rule": None, "calls": len(calls), "graded": len(rows), "traded": len(traded), "no_fill": len(rows) - len(traded), "open": sum(1 for c in calls if not (grades.get(c["id"]) or {}).get("final")),
            "wins": wins, "losses": len(traded) - wins, "win_rate": (wins / len(traded)) if traded else None,
            "roi_total_pct": (eq / 100.0 - 1) * 100.0, "final_balance": eq, "avg_roi_usd": (sum(g["roi_usd"] for _, g in traded) / len(traded)) if traded else None,
            "max_drawdown_pct": mdd * 100.0, "curve": curve[1:]}


def stats_by_rule(calls: list, grades: dict) -> dict:
    out = {}
    for rid in RULES:
        cs = [c for c in calls if c.get("rule", "FHF") == rid]
        out[rid] = {**stats(cs, grades), "rule": rid, "name": RULES[rid]["name"], "frozen": RULES[rid]["frozen"]}
    return out


async def run(now_ms: Optional[int] = None) -> dict:
    now_ms = int(now_ms or time.time() * 1000)
    herd = _read(DATA / "herd.json", {})
    calls_p, grades_p = DATA / "calls.json", DATA / "grades.json"
    calls = _read(calls_p, {"spec": SPEC_TEXT, "calls": []})
    gr = _read(grades_p, {"final": {}, "open": {}})
    status: dict[str, Any] = {}
    liquidity: dict[str, Any] = {}
    async with HyperliquidClient() as hl:
        for coin in COINS:
            fund = await hl.funding_history(coin, now_ms - 9 * DAY, now_ms)
            cs = await hl.candles(coin, "15m", now_ms - 5 * DAY, now_ms)
            cs_long = fund_long = None
            today = now_ms // DAY
            try:
                snap = await LQ.snapshot(hl, coin, now_ms, ((herd.get("assets") or {}).get(coin) or {}).get("liq_map"))
            except Exception as exc:  # noqa: BLE001
                log.warning("liquidity snapshot failed %s: %s", coin, exc); snap = None
            if snap:
                liquidity[coin] = snap
            rl = lambda c: c.get("rule", "FHF")
            for rid in RULES:
                have = [c for c in calls["calls"] if c["coin"] == coin and c["day_utc"] == today and rl(c) == rid]
                opens = [c for c in calls["calls"] if c["coin"] == coin and rl(c) == rid and not gr["final"].get(c["id"])]
                if have:
                    st = {"call": have[0]["id"], "reason": "already called today: one call a day per coin per rule"}
                elif opens:
                    st = {"call": None, "reason": "a call from an earlier day is still open: one position at a time"}
                else:
                    if rid == "FZE" and cs_long is None:
                        cs_long = await hl.candles(coin, "4h", now_ms - 120 * DAY, now_ms); fund_long = await hl.funding_history(coin, now_ms - 34 * DAY, now_ms)
                    call, why = decide(coin, herd, fund, cs, now_ms) if rid == "FHF" else decide_bbc(coin, cs, now_ms) if rid == "BBC" else decide_fze(coin, cs_long, cs, fund_long, now_ms)
                    if call:
                        enrich(call, snap)
                        other = [c for c in calls["calls"] if c["coin"] == coin and c["day_utc"] == today and c.get("headline", True)]
                        call["headline"] = not other          # the day's headline call is the earliest one; a later rule still gets its own forward record
                        calls["calls"].append(call)                       # append only, never edited
                        st = {"call": call["id"], "reason": "call made" + ("" if call["headline"] else " (forward-test record only: the day's headline call for this coin was already taken)")}
                        log.info("NEW CALL %s %s", call["id"], call["side"])
                    else:
                        st = {"call": None, "reason": why}
                if rid == "FHF":
                    status[coin] = st
                else:
                    status.setdefault("rules", {}).setdefault(rid, {})[coin] = st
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
    _write(DATA / "liquidity.json", {"updated_ms": now_ms, "updated_ist": ist_stamp(now_ms), "coins": liquidity})
    gr["stats"] = stats(calls["calls"], gr["final"])
    gr["by_rule"] = stats_by_rule(calls["calls"], gr["final"])
    gr["updated_ms"] = now_ms
    _write(grades_p, gr)
    _write(DATA / "call_status.json", {"updated_ms": now_ms, "updated_ist": ist_stamp(now_ms), "coins": status, "spec": SPEC_TEXT, "evidence": evidence()})
    sd = ROOT / "site" / "data"
    for n in ("calls.json", "grades.json", "call_status.json", "liquidity.json"):
        (sd / n).write_text((DATA / n).read_text())
    return status


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    print(json.dumps(asyncio.run(run()), indent=1))


if __name__ == "__main__":
    main()
