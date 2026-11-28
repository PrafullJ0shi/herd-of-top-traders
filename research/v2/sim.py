"""Herd v2 trade simulator: copy the winners' trade management (scale-in, wide stop, trailing exit, small fixed risk).

One position per coin at a time, edge-triggered entries, everything on the 15m candle path with the worst case first.
Costs: taker 0.045% + slippage per taker fill, maker 0.015% with no slippage, real hourly funding, 10x isolated liquidation.
Return of a trade = PnL / account equity at entry (so 0.01 = 1% of the account).
"""
from __future__ import annotations
import math
from bisect import bisect_right
import numpy as np

FEE_T, FEE_M = 0.00045, 0.00015
SLIP = {"HYPE": 0.0003, "SOL": 0.0002}
LEV_CAP = 10.0
M15 = 15 * 60_000


def funding_sum(m, t0, t1):
    i0, i1 = bisect_right(m.f_t, t0), bisect_right(m.f_t, t1)
    return float(m.f_r[i0:i1].sum())


def sim_trade(m, i0, d, ref, atr_px, P, max_i=None):
    """i0 = first 15m candle after the decision. ref = decision-bar close. Returns (trade dict | None, next free index)."""
    n, gap, maker = P["n"], P["gap"], P["maker"]
    slip = SLIP[m.coin]
    liq = 1.0 / LEV_CAP - 1.0 / (2.0 * m.max_lev)
    stop_dist = min(P["stop"] * atr_px / ref, 0.6 * liq)
    stop = ref * (1 - d * stop_dist)
    plan = [ref - d * gap * k * atr_px for k in range(n)]
    if P.get("lead_taker") and n > 1:
        plan[0] = ref
    # size so the full plan loses `risk` of equity at the stop, never above the leverage cap
    per_unit = sum(abs(p - stop) / p for p in plan) / n
    ntl_tot = min(LEV_CAP, P["risk"] / max(per_unit, 1e-9))
    ntl_k = ntl_tot / n
    filled, prices, fees = [], [], 0.0
    wait = P.get("wait", 4)
    end_i = min(len(m.t), i0 + P["hold"] + 1) if max_i is None else max_i
    hwm, trail_on, avg = None, False, None
    exit_px, reason, exit_i, liquidated = None, "", None, False
    tp_plan = list(P.get("tps") or [])      # [(R multiple of the stop distance, share of the position)], booked as limit orders
    tp_legs, tp_taken, remaining = [], False, 1.0
    t_first = None
    for i in range(i0, end_i):
        o, h, l, c = float(m.o[i]), float(m.h[i]), float(m.l[i]), float(m.c[i])
        # ---- fills (worst case: fills and stops can happen in the same candle)
        for k in range(n):
            if k in filled:
                continue
            if k == 0 and not maker:
                if i == i0:
                    px = o * (1 + d * slip)
                    filled.append(0); prices.append(px); fees += FEE_T; t_first = int(m.t[i])
                continue
            lim = plan[k]
            touched = (l <= lim * (1 - 0.0001)) if d > 0 else (h >= lim * (1 + 0.0001))
            if k > 0 and not filled:
                continue
            if k > 0 and tp_taken:
                continue
            if touched:
                filled.append(k); prices.append(lim); fees += FEE_M
                if t_first is None: t_first = int(m.t[i])
        if not filled:
            if i - i0 + 1 >= wait:
                return None, i + 1
            continue
        w = np.array([ntl_k / p for p in prices])          # base units per fill
        avg = float((w * np.array(prices)).sum() / w.sum())
        liq_px = avg * (1 - d * liq)
        adverse = l if d > 0 else h
        if (d > 0 and adverse <= liq_px) or (d < 0 and adverse >= liq_px):
            liquidated, reason, exit_i = True, "liquidated", i
            break
        if (d > 0 and l <= stop) or (d < 0 and h >= stop):
            exit_px = (min(o, stop) if d > 0 else max(o, stop)) * (1 - d * slip)
            reason, exit_i = ("trailing stop" if trail_on else "stop"), i
            break
        if tp_plan:
            while tp_plan and remaining > 1e-9:
                tpx = avg * (1 + d * tp_plan[0][0] * stop_dist)
                if (d > 0 and h >= tpx) or (d < 0 and l <= tpx):
                    rm, fr = tp_plan.pop(0); fr = min(fr, remaining)
                    tp_legs.append((fr, tpx)); remaining -= fr; tp_taken = True
                    if P.get("be"):
                        stop = max(stop, avg) if d > 0 else min(stop, avg)
                else:
                    break
            if remaining <= 1e-9:
                reason, exit_i = "tp", i
                break
        favour = h if d > 0 else l
        hwm = favour if hwm is None else (max(hwm, favour) if d > 0 else min(hwm, favour))
        if d * (hwm - avg) >= P["act"] * atr_px:
            trail_on = True
        if trail_on:
            ns = hwm - d * P["trail"] * atr_px
            stop = max(stop, ns) if d > 0 else min(stop, ns)
    if exit_i is None:
        exit_i = min(end_i, len(m.t) - 1)
        exit_px = (float(m.o[exit_i]) if exit_i == end_i else float(m.c[exit_i])) * (1 - d * slip)
        reason = "time stop"
        if not filled:
            return None, exit_i + 1
    if reason == "tp":
        exit_px = tp_legs[-1][1]
    ntl_filled = ntl_k * len(prices)
    if liquidated:
        pnl = -ntl_filled / LEV_CAP
        fees_total = 0.0
    else:
        legs = list(tp_legs) + ([(remaining, exit_px)] if remaining > 1e-9 else [])
        pnl = sum(fr * sum((ntl_k / p) * d * (px - p) for p in prices) for fr, px in legs)
        fees_total = sum((FEE_M if (k > 0 or maker) else FEE_T) for k in filled) * ntl_k + ntl_filled * (sum(fr for fr, _ in tp_legs) * FEE_M + (remaining * FEE_T if remaining > 1e-9 else 0.0))
        pnl -= fees_total
    t_exit = int(m.t[exit_i]) + (M15 if reason != "time stop" else 0)
    fund = funding_sum(m, t_first, t_exit) * d * ntl_filled
    pnl -= fund
    ret = max(pnl, -ntl_filled / LEV_CAP)
    return {"t_in": t_first, "t_out": t_exit, "ret": float(ret), "win": ret > 0, "fills": len(prices), "reason": reason,
            "hold_min": (t_exit - t_first) / 60000.0, "d": d, "avg": avg, "exit": float(exit_px) if exit_px else None,
            "ntl": ntl_filled, "fees": float(fees_total), "stop_dist": stop_dist, "liquidated": liquidated,
            "ntl_plan": ntl_tot, "risk_plan": P["risk"], "tp_hits": len(tp_legs)}, exit_i + 1


TIER = dict(max=4, normal=2, thr_normal=1, thr_high=3, cooldown_15m=2)    # trades 1-2 need >=1 confirmation, trades 3-4 need >=3, never more than 4, 30 min cooldown


def run_signal(m, bars, A, cand, P, t_from, t_to, tfms, cap=0, conv=None):
    """cand: list of (bi, d). Edge-triggered, one position at a time.
    cap > 0: at most `cap` trades per UTC day, the first signals of the day that get taken (no lookahead)."""
    per = tfms // M15
    free = 0
    out = []
    taken_day: dict = {}
    for bi, d in cand:
        if cap == "tier":
            k = taken_day.get((int(bars["t"][bi]) + tfms) // 86_400_000, 0)
            if k >= TIER["max"] or conv(bi, d) < (TIER["thr_normal"] if k < TIER["normal"] else TIER["thr_high"]):
                continue
        elif cap and taken_day.get((int(bars["t"][bi]) + tfms) // 86_400_000, 0) >= cap:
            continue
        i0 = int(bars["i15"][bi]) + per
        t_c = int(bars["t"][bi]) + tfms
        if t_c < t_from or t_c + tfms > t_to or i0 < free or i0 >= len(m.t) - 2:
            continue
        a = A[bi]
        if np.isnan(a):
            continue
        tr, nxt = sim_trade(m, i0, d, float(bars["c"][bi]), float(a), P)
        free = max(free, nxt) if tr is None else nxt + (TIER["cooldown_15m"] if cap == "tier" else 0)
        if tr is not None:
            out.append(tr)
            if cap:
                dk = t_c // 86_400_000; taken_day[dk] = taken_day.get(dk, 0) + 1
    return out
