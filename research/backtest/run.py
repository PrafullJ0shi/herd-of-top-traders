"""Run the whole backtest and write research/backtest/results.json (and site/data/backtest.json).

    python research/backtest/run.py
"""

from __future__ import annotations

import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine as E  # noqa: E402

ROOT = E.ROOT
TFS = ["30m", "1h", "4h", "1d"]
HERE = Path(__file__).resolve().parent


def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if (math.isnan(o) or math.isinf(o)) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    return o


def cell_stats(trades, days):
    return E.stats_from_trades(trades, days)


def equity_points(trades, t0):
    eq, pts = E.START_EQUITY, [[t0, E.START_EQUITY]]
    for t in trades:
        eq *= 1 + t.ret
        pts.append([t.t_out, round(eq, 4)])
    return pts


def main() -> None:
    t_start = time.time()
    mk, raw = E.load_market()
    start_ms, now_ms = int(raw["start_ms"]), int(raw["fetched_ms"])
    wallets, quality = E.load_wallets(start_ms, now_ms)
    first_candle = max(int(m.t[0]) for m in mk.values())
    last_end = min(int(m.t[-1]) + E.M15 for m in mk.values())
    day = E.DAY
    t_lo = max(start_ms + E.LOOKBACK_MS, first_candle)
    t_lo = ((t_lo + day - 1) // day) * day            # first UTC midnight with a full lookback
    t_hi = (last_end // E.H1) * E.H1
    grid = np.arange(t_lo, t_hi + 1, E.M15, dtype=np.int64)
    t_mid = t_lo + ((t_hi - t_lo) // 2 // day) * day  # split on a day boundary
    span_days = (t_hi - t_lo) / day
    print(f"wallets {len(wallets)}  window {span_days:.1f} d  grid {len(grid)}", flush=True)

    herd = E.herd_series(wallets, mk, grid)
    print("herd series", round(time.time() - t_start), "s", flush=True)

    def dl(coin, tf, series, lo, hi):
        return E.decision_list(mk[coin], tf, series[coin]["p"], series[coin]["nv"], grid, lo, hi, E.CAP_P_LONG, E.CAP_P_SHORT)

    # ---- variants: in-sample vs out-of-sample ---------------------------------
    var_tab = {}
    for v in E.VARIANTS:
        var_tab[v] = {}
        for tf in TFS:
            cells = {}
            for coin in mk:
                for part, (lo, hi) in {"full": (t_lo, t_hi), "is": (t_lo, t_mid), "oos": (t_mid, t_hi)}.items():
                    bars, A, d = dl(coin, tf, herd, lo, hi)
                    tr = E.run_strategy(mk[coin], tf, bars, A, d, v, daily_cap=E.DAILY_CAP)
                    days = (hi - lo) / day
                    cells[f"{coin}:{part}"] = {"stats": cell_stats(tr, days),
                                               "logg": sum(math.log(max(1e-6, 1 + t.ret)) for t in tr), "n": len(tr)}
            var_tab[v][tf] = cells
    # winner = best in-sample log growth, pooled over 30m / 1h / 4h and both coins (1d is too thin to select on)
    score = {v: sum(var_tab[v][tf][f"{c}:is"]["logg"] for tf in TFS[:3] for c in mk) for v in E.VARIANTS}
    winner = max(score, key=score.get)
    oos_score = {v: sum(var_tab[v][tf][f"{c}:oos"]["logg"] for tf in TFS[:3] for c in mk) for v in E.VARIANTS}
    print("IS score", score, "winner", winner, "OOS", oos_score, flush=True)

    # ---- main table: winner variant, plus baselines --------------------------------
    rng = random.Random(1234)
    main_tab = {}
    curves = {}
    win_trades = {}
    win_ctx = {}
    for coin in mk:
        main_tab[coin] = {}
        m = mk[coin]
        i0 = int(np.searchsorted(m.t, t_lo)); i1 = int(np.searchsorted(m.t, t_hi))
        bh = float(m.c[i1 - 1] / m.o[i0] - 1)
        for tf in TFS:
            bars, A, d = dl(coin, tf, herd, t_lo, t_hi)
            tr = E.run_strategy(m, tf, bars, A, d, winner, daily_cap=E.DAILY_CAP)
            st = cell_stats(tr, span_days)
            # random direction
            rr = []
            for _ in range(E.N_RANDOM):
                trr = E.run_strategy(m, tf, bars, A, d, winner, mode="random", rng=rng, daily_cap=E.DAILY_CAP)
                rr.append(E.stats_from_trades(trr, span_days)["total_return"])
            rr = np.array(rr)
            base = {}
            for mode in ("fade", "always_long", "always_short"):
                tb = E.run_strategy(m, tf, bars, A, d, winner, mode=mode, daily_cap=E.DAILY_CAP)
                base[mode] = cell_stats(tb, span_days)
            # signal share
            sig = np.array([s for _, _, s in d])
            share = {"long": float((sig == 1).mean()) if len(sig) else None,
                     "short": float((sig == -1).mean()) if len(sig) else None,
                     "none": float((sig == 0).mean()) if len(sig) else None, "decisions": int(len(sig))}
            # oos for the winner
            oos = var_tab[winner][tf][f"{coin}:oos"]["stats"]
            ins = var_tab[winner][tf][f"{coin}:is"]["stats"]
            main_tab[coin][tf] = {
                "stats": st, "in_sample": ins, "out_of_sample": oos,
                "buy_hold_unlevered": bh,
                "random": {"median": float(np.median(rr)), "p05": float(np.percentile(rr, 5)),
                           "p95": float(np.percentile(rr, 95)), "share_ge_herd": float((rr >= st["total_return"]).mean()),
                           "runs": E.N_RANDOM},
                "baselines": base, "signal_share": share,
                "exits": {r: sum(1 for t in tr if t.reason == r) for r in sorted({t.reason for t in tr})},
            }
            curves.setdefault(coin, {})[tf] = equity_points(tr, t_lo)
            win_trades[(coin, tf)] = tr
            win_ctx[(coin, tf)] = (bars, A, d)
            print(coin, tf, st["n"], round(st["total_return"], 3), flush=True)


    # ---- worked examples: real trades from this backtest, each on a fresh $100 account ----------
    def trade_card(tr, tf, variant):
        N = E.START_EQUITY * E.LEVERAGE
        pr = [(w, px, fr) for (w, px, fr) in tr.legs]
        return {
            "coin": tr.coin, "tf": tf, "variant": E.VARIANT_LABEL[variant], "side": "LONG" if tr.dir > 0 else "SHORT",
            "t_in": tr.t_in, "t_out": tr.t_out, "held_bars": tr.bars_held, "reason": tr.reason, "liquidated": tr.liquidated,
            "account": E.START_EQUITY, "leverage": E.LEVERAGE, "notional": N,
            "entry_open": tr.entry_px, "entry_fill": tr.entry_fill, "size_coin": N / tr.entry_fill,
            "sl_px": tr.sl_px, "tp_px": tr.tp_px, "liq_px": tr.liq_px, "R_pct": tr.R,
            "risk_usd": tr.R * N, "legs": [{"why": w, "px": px, "share": fr} for w, px, fr in pr],
            "gross_usd": tr.gross_frac * N, "fees_usd": tr.fee_frac * N, "slip_usd": tr.slip_frac * N,
            "funding_usd": tr.fund_frac * N, "final_usd": E.START_EQUITY * (1 + tr.ret), "pnl_usd": E.START_EQUITY * tr.ret,
        }

    def representative(trs, key):
        """The trade whose return sits at the median of the group (not the best, not the worst)."""
        if not trs:
            return None
        trs = sorted(trs, key=lambda x: x[1].ret)
        return trs[len(trs) // 2] if key == "mid" else trs[0]

    pool_tr = [((c, tf), t) for (c, tf), trs in win_trades.items() if tf in ("30m", "1h", "4h") for t in trs]
    wins = [(k, t) for k, t in pool_tr if t.ret > 0 and not t.liquidated]
    losses = [(k, t) for k, t in pool_tr if t.ret < 0 and t.reason.startswith("stop")]
    partial = [(k, t) for k, t in pool_tr if any(w == "target" for w, _, _ in t.legs) and len(t.legs) >= 2]
    partial_variant = winner
    if not partial:
        partial_variant = "full"
        for (coin, tf), (bars, A, d) in win_ctx.items():
            if tf not in ("30m", "1h", "4h"):
                continue
            trs = E.run_strategy(mk[coin], tf, bars, A, d, "full", daily_cap=E.DAILY_CAP)
            partial += [((coin, tf), t) for t in trs if any(w == "target" for w, _, _ in t.legs) and len(t.legs) >= 2]
    examples = []
    for label, group, var in (("A typical winner", wins, winner), ("A typical loser", losses, winner),
                              ("Profit partly booked, then stopped at breakeven or trailed out", partial, partial_variant)):
        pick = representative([(k, t) for k, t in group], "mid")
        if pick is None:
            continue
        (coin, tf), t = pick
        if label.startswith("Profit"):
            be = [x for x in group if x[1].reason.startswith("stop after")]
            pick = representative(be or group, "mid")
            (coin, tf), t = pick
        examples.append({"label": label, **trade_card(t, tf, var)})

    # ---- bias contrast + sensitivity (winner variant only) ---------------------------
    extra = {}
    for label, kw in {"lookahead_rank": {"rank_mode": "lookahead"}, "top_10pct": {"top_frac": 0.10},
                      "top_50pct": {"top_frac": 0.50}}.items():
        hs = E.herd_series(wallets, mk, grid, **kw)
        extra[label] = {}
        for coin in mk:
            extra[label][coin] = {}
            for tf in TFS:
                bars, A, d = dl(coin, tf, hs, t_lo, t_hi)
                tr = E.run_strategy(mk[coin], tf, bars, A, d, winner, daily_cap=E.DAILY_CAP)
                extra[label][coin][tf] = cell_stats(tr, span_days)
        print("extra", label, round(time.time() - t_start), "s", flush=True)

    # ---- how much does the conviction bar matter? Same one-a-day cap, other bars. Reported only; the 0.75 bar was fixed before the run.
    bars_tab = {}
    for hb in (0.60, 0.65, 0.70, 0.75, 0.80):
        bars_tab[f"{hb:.2f}"] = {}
        for coin in mk:
            bars_tab[f"{hb:.2f}"][coin] = {}
            for tf in TFS:
                bb, AA, dd = E.decision_list(mk[coin], tf, herd[coin]["p"], herd[coin]["nv"], grid, t_lo, t_hi, hb, 1 - hb)
                tr = E.run_strategy(mk[coin], tf, bb, AA, dd, winner, daily_cap=E.DAILY_CAP)
                bars_tab[f"{hb:.2f}"][coin][tf] = cell_stats(tr, span_days)
    extra["conviction_bar"] = bars_tab

    # ---- chart series: herd P(long) and price, hourly ------------------------------
    chart = {}
    for coin, m in mk.items():
        idx = np.arange(0, len(grid), 4)
        px = []
        for t in grid[idx]:
            ci = int(np.searchsorted(m.t, t) - 1)
            px.append(float(m.c[ci]))
        chart[coin] = {"t": [int(x) for x in grid[idx]], "p_long": [None if math.isnan(x) else round(float(x), 4) for x in herd[coin]["p"][idx]],
                       "voters": [int(x) for x in herd[coin]["nv"][idx]], "px": px}
    covered = [sum(1 for w in wallets if w.cover_start <= int(t) - E.LOOKBACK_MS and w.cover_end >= int(t)) for t in grid[::96]]

    # ---- calibration: what did price do after each herd reading? (15m grid, overlapping samples) ----
    calib = {}
    for coin, m in mk.items():
        pxs = np.array([float(m.c[int(np.searchsorted(m.t, t)) - 1]) for t in grid])
        calib[coin] = {}
        p, nv = herd[coin]["p"], herd[coin]["nv"]
        for hmin in (30, 60, 240):
            k = hmin // 15
            fwd = np.full(len(grid), np.nan)
            fwd[:-k] = pxs[k:] / pxs[:-k] - 1
            row = {}
            for name, mask in (("LONG", (p >= E.P_LONG) & (nv >= E.MIN_VOTERS)), ("SHORT", (p <= E.P_SHORT) & (nv >= E.MIN_VOTERS)),
                               ("NEUTRAL", (p > E.P_SHORT) & (p < E.P_LONG) & (nv >= E.MIN_VOTERS))):
                x = fwd[mask & ~np.isnan(fwd)]
                row[name] = {"n": int(len(x)), "n_indep": int(len(x) // k), "up_rate": float((x > 0).mean()) if len(x) else None,
                             "mean_ret": float(x.mean()) if len(x) else None}
            x = fwd[~np.isnan(fwd)]
            row["ALL"] = {"n": int(len(x)), "n_indep": int(len(x) // k), "up_rate": float((x > 0).mean()), "mean_ret": float(x.mean())}
            calib[coin][f"{hmin}m"] = row

    # ---- cell classes and the overall verdict ----------------------------------------------------------
    classes = {}
    for coin in main_tab:
        classes[coin] = {}
        for tf, c in main_tab[coin].items():
            st, oo, rd = c["stats"], c["out_of_sample"], c["random"]
            if st["n"] == 0:
                k = "none"
            elif st["n"] < 8:
                k = "thin"
            elif st["total_return"] <= -0.5 or (st["liquidations"] > 0 and st["total_return"] < 0):
                k = "rekt"
            elif st["total_return"] <= 0:
                k = "cooked"
            elif oo["n"] > 0 and oo["total_return"] > 0 and st["n"] >= 15 and rd["share_ge_herd"] <= 0.10:
                k = "printed"
            elif st["n"] < 15:
                k = "thin"
            else:
                k = "alive"
            classes[coin][tf] = k
    flat = [k for d in classes.values() for k in d.values()]
    n_print = flat.count("printed")
    n_bad = flat.count("cooked") + flat.count("rekt")
    n_pos = sum(1 for coin in main_tab for tf, c in main_tab[coin].items() if c["stats"]["n"] >= 8 and c["stats"]["total_return"] > 0)
    n_eval = sum(1 for coin in main_tab for tf, c in main_tab[coin].items() if c["stats"]["n"] >= 8)
    if n_print >= 5 and n_bad <= 1:
        vkey = "prof"
    elif n_print >= 1:
        vkey = "mixed"
    elif n_eval and n_bad >= n_eval / 2:
        vkey = "notprof"
    elif n_pos >= 1:
        vkey = "thin"
    else:
        vkey = "notprof"
    verdict = {"key": vkey, "printed": n_print, "positive": n_pos, "bad": n_bad, "evaluated": n_eval, "cells": len(flat),
               "rule": "printed = return>0 and out-of-sample return>0 and >=15 trades and better than 90% of coin-flip runs; "
                       "cooked = return<=0; rekt = return<=-50% or a liquidation with a loss; thin = fewer than 15 trades"}

    bh_curve = {}
    for coin, m in mk.items():
        i0 = int(np.searchsorted(m.t, t_lo))
        idx = np.arange(i0, int(np.searchsorted(m.t, t_hi)), 4)
        bh_curve[coin] = [[int(m.t[i]), round(E.START_EQUITY * float(m.c[i] / m.o[i0]), 4)] for i in idx]
    out = {
        "generated_ms": int(time.time() * 1000),
        "window": {"from_ms": int(t_lo), "to_ms": int(t_hi), "split_ms": int(t_mid), "days": span_days,
                   "data_start_ms": start_ms, "data_end_ms": now_ms},
        "params": {"lookback_days": E.LOOKBACK_MS / day, "top_frac": E.TOP_FRAC, "min_voters": E.MIN_VOTERS,
                   "p_long": E.CAP_P_LONG, "p_short": E.CAP_P_SHORT, "daily_cap": E.DAILY_CAP, "lean_p_long": E.P_LONG, "lean_p_short": E.P_SHORT, "leverage": E.LEVERAGE, "taker_fee": E.TAKER_FEE,
                   "slippage": E.SLIP, "sl_atr": E.SL_ATR, "sl_min": E.SL_MIN, "sl_cap_of_liq": E.SL_CAP_OF_LIQ,
                   "max_hold_bars": E.MAX_HOLD_BARS, "start_equity": E.START_EQUITY, "random_runs": E.N_RANDOM,
                   "max_leverage": {c: m.max_lev for c, m in mk.items()},
                   "liq_distance": {c: m.liq_dist for c, m in mk.items()}},
        "pool": {"wallets": len(wallets), **quality,
                 "covered_min": int(min(covered)) if covered else 0, "covered_max": int(max(covered)) if covered else 0,
                 "avg_top_size": float(np.mean([max(1, round(E.TOP_FRAC * c)) for c in covered])) if covered else 0,
                 "avg_voters": {c: float(np.mean(herd[c]["nv"])) for c in mk}},
        "variants": {v: {"label": E.VARIANT_LABEL[v], "is_score": score[v], "oos_score": oos_score[v],
                         "cells": var_tab[v]} for v in E.VARIANTS},
        "winner": winner,
        "examples": examples, "main": main_tab, "classes": classes, "verdict": verdict, "calibration": calib, "bh_curve": bh_curve, "extra": extra, "curves": curves, "chart": chart,
    }
    out = clean(out)
    (HERE / "results.json").write_text(json.dumps(out, separators=(",", ":")))
    (ROOT / "site" / "data").mkdir(parents=True, exist_ok=True)
    (ROOT / "site" / "data" / "backtest.json").write_text(json.dumps(out, separators=(",", ":")))
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "strategy.json").write_text(json.dumps({"winner": winner, "spec": E.VARIANT_SPECS[winner],
                                                              "start_equity": E.START_EQUITY, "leverage": E.LEVERAGE}, indent=1))
    print("done", round(time.time() - t_start), "s")


if __name__ == "__main__":
    main()
