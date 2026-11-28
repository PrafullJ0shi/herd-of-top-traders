"""Final re-run: the capped herd backtest with the FINAL rules, on the latest data.

Rules (all pre-registered, none tuned here):
  * at most one trade per UTC day per coin and timeframe, only on a >= 75% herd lean
  * entry is a post-only limit at the decision bar's close, filled only on a strict trade-through within the fill window
    (1h to 8h by timeframe); unfilled = no trade and the day's slot stays free. Maker 0.015% on entry and targets
  * the herd votes by trader quality only (skill weight of the prior 7 days' realised PnL), never by account or position size
Variants (HYPE and SOL on 30m, 1h, 4h, 1d, $100 at 10x):
  legacy_market   the old published rule: taker entry, size-weighted votes
  quality_market  quality-only votes, taker entry
  limit           the final rule: quality votes + limit entry
  limit_ema       + trend gate (long above, short below the 4h EMA 200)
  limit_pool      limit just beyond the nearest stop pool (prior-day / today's high or low) within 1.5 ATR
  limit_pool_ema  both
Then: walk-forward (pick on the first half, trade the second), a studentised reality check over every variant x cell series,
and a costs stress (fees x2, slippage x3).   python research/backtest/final_rerun.py
"""
from __future__ import annotations
import json, math, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "stress"))
import engine as E  # noqa: E402
ROOT = E.ROOT; TFS = ["30m", "1h", "4h", "1d"]

def rc_student(D, n_boot=2000, seed=0, block=3):
    D = np.asarray(D, float); T, K = D.shape
    mean = D.mean(0); sd = np.where(D.std(0) > 0, D.std(0), np.inf)
    stat = (np.sqrt(T) * mean / sd).max(); rng = np.random.default_rng(seed); cnt = 0
    for _ in range(n_boot):
        idx = np.empty(T, int); i = int(rng.integers(0, T))
        for k in range(T):
            idx[k] = i; i = (i + 1) % T if rng.random() > 1 / block else int(rng.integers(0, T))
        if (np.sqrt(T) * (D[idx].mean(0) - mean) / sd).max() >= stat: cnt += 1
    return (cnt + 1) / (n_boot + 1)

def raw_rc(D, n_boot=2000, seed=0, block=3):
    sys.path.insert(0, str(ROOT / "research" / "edge")); import stats as S
    return S.reality_check(np.asarray(D, float), n_boot=n_boot, seed=seed, block=block)

def main():
    t0 = time.time()
    mk, raw = E.load_market(); start_ms, now_ms = int(raw["start_ms"]), int(raw["fetched_ms"])
    wallets, _ = E.load_wallets(start_ms, now_ms)
    first = max(int(m.t[0]) for m in mk.values()); last_end = min(int(m.t[-1]) + E.M15 for m in mk.values())
    t_lo = max(start_ms + E.LOOKBACK_MS, first); t_lo = ((t_lo + E.DAY - 1) // E.DAY) * E.DAY
    t_hi = (last_end // E.H1) * E.H1; grid = np.arange(t_lo, t_hi + 1, E.M15, dtype=np.int64)
    t_mid = t_lo + ((t_hi - t_lo) // 2 // E.DAY) * E.DAY; span = (t_hi - t_lo) / E.DAY
    print(f"wallets {len(wallets)} window {span:.1f} d", flush=True)
    herd_q = E.herd_series(wallets, mk, grid, weighting="quality"); herd_l = E.herd_series(wallets, mk, grid, weighting="legacy")
    print("herd", round(time.time() - t0), "s", flush=True)
    winner = json.loads((ROOT / "data" / "strategy.json").read_text())["winner"]
    gates = {c: E.make_gate(mk[c]) for c in mk}
    VAR = {"legacy_market": ("legacy", "market", False, False), "quality_market": ("quality", "market", False, False), "limit": ("quality", "limit", False, False),
           "limit_ema": ("quality", "limit", True, False), "limit_pool": ("quality", "limit", False, True), "limit_pool_ema": ("quality", "limit", True, True)}
    PARTS = {"full": (t_lo, t_hi), "is": (t_lo, t_mid), "oos": (t_mid, t_hi)}
    days_n = int((t_hi - t_lo) // E.DAY) + 2; day0 = t_lo // E.DAY

    def run(vname, coin, tf, part, cost=None):
        w, entry, ema, pool = VAR[vname]; herd = herd_q if w == "quality" else herd_l
        lo, hi = PARTS[part]
        bars, A, d = E.decision_list(mk[coin], tf, herd[coin]["p"], herd[coin]["nv"], grid, lo, hi, E.CAP_P_LONG, E.CAP_P_SHORT)
        cnt = {}
        tr = E.run_strategy(mk[coin], tf, bars, A, d, winner, daily_cap=E.DAILY_CAP, entry=entry, gate=gates[coin] if ema else None,
                            level=E.make_pool_level(mk[coin], bars, A) if pool else None, fill_mult=2.0 if pool else 1.0, counts=cnt)
        signals = sum(1 for _, _, s in d if s != 0)
        return tr, cnt, signals

    res = {}; daily = {}
    for v in VAR:
        res[v] = {}
        for coin in mk:
            for tf in TFS:
                cell = {}
                for part, (lo, hi) in PARTS.items():
                    tr, cnt, sig = run(v, coin, tf, part)
                    st = E.stats_from_trades(tr, (hi - lo) / E.DAY)
                    cell[part] = {"n": st["n"], "win": st["win_rate"], "ret": st["total_return"], "usd": 100 * (1 + st["total_return"]), "dd": st["max_dd"], "avg": st["avg_trade"],
                                  "orders": cnt.get("orders"), "fills": cnt.get("fills", 0) if cnt.get("orders") else None, "fill_rate": (cnt.get("fills", 0) / cnt["orders"]) if cnt.get("orders") else None,
                                  "unfilled": (cnt["orders"] - cnt.get("fills", 0)) if cnt.get("orders") else 0, "liq": st["liquidations"],
                                  "log": sum(math.log(max(1e-6, 1 + t.ret)) for t in tr)}
                    if part == "full":
                        ser = np.zeros(days_n)
                        for t in tr: ser[min(days_n - 1, int(t.t_out // E.DAY - day0))] += t.ret
                        daily[(v, coin, tf)] = ser
                res[v][f"{coin}|{tf}"] = cell
        print(v, "done", round(time.time() - t0), "s", flush=True)
    # ---- walk-forward: pick the variant with best first-half pooled log growth, report its second half
    sel = {v: sum(res[v][k]["is"]["log"] for k in res[v]) for v in VAR}
    pick = max(sel, key=sel.get)
    oos = {v: float(np.mean([res[v][k]["oos"]["usd"] for k in res[v]])) for v in VAR}          # mean $ per cell (a wiped-out cell counts as $0, not as minus infinity)
    oos_med = {v: float(np.median([res[v][k]["oos"]["usd"] for k in res[v]])) for v in VAR}
    # ---- reality check: every variant x cell daily series (excess over holding cash = 0), studentised and raw
    keys = list(daily); D = np.column_stack([daily[k] for k in keys])
    D = D[: int((t_hi - t_lo) // E.DAY) + 1]
    rc_s, rc_r = rc_student(D), raw_rc(D)
    best_i = int(np.argmax(D.mean(0) / np.where(D.std(0) > 0, D.std(0), np.inf))); best = keys[best_i]
    # ---- costs stress on the final rule
    stress = {}
    for name, (fm, sm) in {"base": (1, 1), "fees_x2": (2, 1), "fees_x2_slip_x3": (2, 3)}.items():
        tf0, mf0, sl0 = E.TAKER_FEE, E.MAKER_FEE, dict(E.SLIP)
        E.TAKER_FEE, E.MAKER_FEE = tf0 * fm, mf0 * fm
        for c in E.SLIP: E.SLIP[c] = sl0[c] * sm
        try:
            stress[name] = {}
            for coin in mk:
                for tf in TFS:
                    tr, cnt, sig = run("limit", coin, tf, "full"); st = E.stats_from_trades(tr, span)
                    stress[name][f"{coin}|{tf}"] = {"n": st["n"], "usd": 100 * (1 + st["total_return"])}
        finally:
            E.TAKER_FEE, E.MAKER_FEE = tf0, mf0
            for c in sl0: E.SLIP[c] = sl0[c]
    out = {"built_ms": int(time.time() * 1000), "window_days": span, "t_lo": t_lo, "t_mid": t_mid, "t_hi": t_hi, "data_fetched_ms": now_ms, "wallets": len(wallets), "exit_variant": winner,
           "variants": {v: {"herd_weights": VAR[v][0], "entry": VAR[v][1], "ema200_gate": VAR[v][2], "pool_level": VAR[v][3]} for v in VAR}, "cells": res,
           "walk_forward": {"selected_on_first_half": pick, "first_half_log": sel, "second_half_usd_mean_per_cell": oos, "second_half_usd_median_per_cell": oos_med},
           "reality": {"series": len(keys), "p_studentised": rc_s, "p_raw": rc_r, "best_series": "|".join(best), "T_days": int(D.shape[0])},
           "costs": stress}
    (Path(__file__).resolve().parent / "final_rerun.json").write_text(json.dumps(out, separators=(",", ":")))
    (ROOT / "site" / "data" / "final_backtest.json").write_text(json.dumps(out, separators=(",", ":")))
    print("done", round(time.time() - t0), "s"); print("pick", pick, "oos", {k: round(v, 1) for k, v in oos.items()}, "rc", rc_s, rc_r)

if __name__ == "__main__":
    main()
