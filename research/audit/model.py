"""Scored replacement for the hard 'human or not' checks.  Two separate outputs:
  human_prob   probability the account is a person trading by hand (log-odds sum, weights fixed a priori, not fitted)
  quality      profit-quality score in [0, 1] (consistency, credibility of the sample, concentration, cash-flow distortion)
Only clear market-maker, bot or wash signatures are hard rejects.  Inputs are the cached fill statistics (app/quality.py window_stats and human_stats).
"""
from __future__ import annotations
import math
from typing import Optional
from app import quality as Q

HARD_FPD = 1000.0            # fills per day: a market maker or HFT bot runs in the thousands; swing and size traders with split limit orders do not
HARD_REPEAT_FPD = 100.0      # identical (coin, size) on over half the fills together with this many fills a day = API loop
HARD_REPEAT = 0.50
TINY_EDGE_FPD, TINY_EDGE_USD = 300.0, 1.0
TWO_SIDED_FPD = 300.0
SCHED_ENTROPY = 0.15          # hour-of-day entropy at or below this (0 = every fill in one hour) over several days is a scheduler, not a person
SCHED_TOP_HOUR = 0.70
SCHED_MIN_DAYS = 5
HUMAN_MIN = 0.60
QUALITY_MIN = 0.25
MIN_BUCKETS, MIN_DAYS = 3, 3


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def hard_reject(s: dict, maker: Optional[float], human: Optional[dict], ex: dict) -> Optional[str]:
    if ex.get("wash"):
        return "wash"
    if ex.get("hedged") or ex.get("linked"):
        return "hedger"
    if s["fills_per_day"] > HARD_FPD:
        return "mm_fill_rate"
    h = human or {}
    if h.get("enough") and s.get("active_days", 0) >= SCHED_MIN_DAYS and (h.get("hour_entropy", 1.0) <= SCHED_ENTROPY or h.get("top_hour_share", 0.0) > SCHED_TOP_HOUR):
        return "scheduled_bot"
    n = max(s.get("n_fills", 0), 1)
    if s["fills_per_day"] > TINY_EDGE_FPD and abs(s.get("total", 0.0)) / n < TINY_EDGE_USD:
        return "mm_tiny_edge"                                                                      # market-maker economics: hundreds of fills a day, cents per fill
    if h.get("enough") and s["fills_per_day"] > TWO_SIDED_FPD and h.get("buy_share") is not None and abs(h["buy_share"] - 0.5) <= 0.05:
        return "mm_two_sided"                                                                      # fills split evenly between buys and sells at a high rate
    if h.get("enough") and h.get("size_repeat", 0) > HARD_REPEAT and s["fills_per_day"] > HARD_REPEAT_FPD:
        return "bot_sizes"
    return None


def human_prob(s: dict, maker: Optional[float], human: Optional[dict]) -> tuple[float, dict]:
    """Log-odds, prior 0 (50%).  Terms are small so that no single trait decides."""
    fpd = s["fills_per_day"]; h = human or {}; t = {}
    t["fills_per_day"] = 1.0 if fpd <= 20 else 0.4 if fpd <= 60 else -0.3 if fpd <= 150 else -0.9 if fpd <= 400 else -1.6
    t["limit_orders"] = 0.2 if (maker is not None and maker >= 0.5) else 0.0                      # resting orders are good practice: never a penalty, a mild plus
    if h.get("enough"):
        sl = h.get("sleep_run_h", 0)
        t["sleep"] = 0.8 if sl >= 4 else (0.0 if sl >= 2 else -0.5)                                # several time zones or a desk also give short gaps: soft
        cv = h.get("gap_cv"); t["timing"] = 0.0 if cv is None else (0.6 if cv >= 0.9 else -0.7)
        sr = h.get("size_repeat", 0); t["sizes"] = 0.5 if sr <= 0.35 else (-0.3 if sr <= 0.5 else -1.2)
    else:
        t["few_fills"] = 0.5                                                                          # too few fills to run a bot loop
    z = sum(t.values())
    return sigmoid(z), t


def quality(s: dict, flow: Optional[float] = None) -> float:
    if s.get("total", 0) <= 0 or s["buckets"] < MIN_BUCKETS or s["active_days"] < MIN_DAYS:
        return 0.0
    cred = math.sqrt(min(1.0, s["buckets"] / 12)) * math.sqrt(min(1.0, s["active_days"] / 7))
    top = s["top_share"]; conc = 1.0 if top is None or top <= 0.5 else max(0.3, 1.0 - (top - 0.5) * 1.4)
    fl = 1.0 if flow is None or abs(flow) <= 0.5 else (0.6 if abs(flow) <= 2 else 0.3)
    return round(Q.composite(s) * cred * conc * fl, 4)


def judge(s: dict, maker: Optional[float], human: Optional[dict], flow: Optional[float] = None, ex: Optional[dict] = None, month_pnl: Optional[float] = None) -> dict:
    ex = ex or {}
    hr = hard_reject(s, maker, human, ex); p, terms = human_prob(s, maker, human); q = quality(s, flow)
    if hr:
        why = hr
    elif p < HUMAN_MIN:
        why = "low_human_prob"
    elif s.get("total", 0) <= 0 or (month_pnl is not None and month_pnl <= 0):      # realised in the fill window, and mark-to-market month PnL when the portfolio is known
        why = "not_profitable"
    elif q < QUALITY_MIN:
        why = "low_quality"
    else:
        why = None
    return {"ok": why is None, "reason": why, "human_prob": round(p, 3), "quality": q, "hard": hr}
