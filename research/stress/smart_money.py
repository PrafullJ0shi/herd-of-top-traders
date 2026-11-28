"""Be the smart money: limit-only entries at liquidity pools, EMA trend filters and trap risk, tested honestly against the plain limit at the last close and against the old market entry.

Signals: big-bar continuation (the frozen rule B signal) and the funding extreme fade, one order a day per coin at most, 4h bars, 20 Hyperliquid perps, about 2 years, real funding.
Entry variants (all counted):
  MKT        market at the next open (taker fee + slippage) - the old way, for reference only
  LIM_CLOSE  post-only limit at the last close, valid W bars, then cancelled (unfilled = no trade)
  LIM_POOL   post-only limit just beyond the nearest candle-derived liquidity pool in the direction of the sweep
             (prior-day low/high, 20-bar swing low/high = equal-lows/highs pool, round number), 0.1 ATR beyond it; if no pool within 2.5 ATR, the limit sits at the close
EMA filter: none, or longs only above / shorts only below the 4h EMA 20, 50 or 200.
Exits: stop 2.5 ATR from the entry, target 3R, 48h limit after the fill. In the fill bar the stop is checked first and a target cannot be hit (worst case).
Costs: maker 0.015% on a limit entry and target, taker 0.045% + slippage on a stop or a time exit, real funding while held.
The l2Book walls and the wallet liquidation clusters have no history, so they cannot be backtested; they are shown on the card as context and NOT counted as evidence.
Writes research/stress/smart_money.json."""
import json, math, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import oneaday_long as O
LL, S = O.LL, O.S
from stress_herd import rc_student
MAKER, TAKER = 0.00015, 0.00045
RISK, NTL_CAP, STOP, TP, HOLD = 0.02, 3.0, 2.5, 3.0, 12
rng = np.random.default_rng(17)
coins = sorted(p.name[:-8] for p in (HERE.parents[0] / "long" / "raw").glob("*_4h.json"))
for c in coins: LL.SLIP.setdefault(c, 0.0003)


def round_below(p):
    step = 10 ** math.floor(math.log10(p)) / 2; return math.floor(p / step) * step


def round_above(p):
    step = 10 ** math.floor(math.log10(p)) / 2; return math.ceil(p / step) * step


def prep(c):
    d = O.prep(c); n = len(d["c"])
    for k in (20, 50, 200): d[f"ema{k}"] = LL.ema(d["c"], k)
    d["swing_lo"] = np.array([d["l"][max(0, i - 19):i + 1].min() for i in range(n)]); d["swing_hi"] = np.array([d["h"][max(0, i - 19):i + 1].max() for i in range(n)])
    return d


def pool_for(d, i, side):
    """Nearest pool a long would wait for below the close, or a short above it (None if none within 2.5 ATR)."""
    a, cl = d["atr"][i], d["c"][i]
    if side > 0:
        cands = [d["pdl"][i], d["swing_lo"][i], round_below(cl)]; cands = [x for x in cands if not np.isnan(x) and cl - 2.5 * a <= x <= cl - 0.3 * a]
        return max(cands) if cands else None
    cands = [d["pdh"][i], d["swing_hi"][i], round_above(cl)]; cands = [x for x in cands if not np.isnan(x) and cl + 0.3 * a <= x <= cl + 2.5 * a]
    return min(cands) if cands else None


def trap_risk(d, i, side):
    """Price sits right before a big pool in the trade direction (a long just under the prior-day high / swing high, a short just above the low)."""
    a, cl = d["atr"][i], d["c"][i]
    tgt = [d["pdh"][i], d["swing_hi"][i]] if side > 0 else [d["pdl"][i], d["swing_lo"][i]]
    return any((not np.isnan(x)) and 0 < side * (x - cl) <= 0.5 * a for x in tgt)


def simulate(d, coin, sig, entry, ema, W, track=None):
    n = len(d["c"]); r = np.zeros(n); trades = []; orders = fills = 0; used = set(); free = 0; slip = LL.SLIP[coin]; missed_idx = []
    i = 0
    while i < n - 3:
        s = int(sig[i])
        if s == 0 or i + 1 < free or np.isnan(d["atr"][i]): i += 1; continue
        if ema and not (s * (d["c"][i] - d[f"ema{ema}"][i]) > 0): i += 1; continue
        dayk = int(d["day"][i + 1])
        if dayk in used: i += 1; continue
        used.add(dayk); a = d["atr"][i]; cl = d["c"][i]; orders += 1
        if entry == "MKT":
            f = i + 1; px = d["o"][f] * (1 + s * slip); fee_in = TAKER; fill_bar = f
        else:
            lvl = cl
            if entry == "LIM_POOL":
                pl = pool_for(d, i, s)
                if pl is not None: lvl = pl - s * 0.1 * a
            f = None
            for j in range(i + 1, min(n, i + 1 + W)):
                if (s > 0 and d["l"][j] < lvl) or (s < 0 and d["h"][j] > lvl): f = j; break
            if f is None: missed_idx.append(i); i += 1; continue                 # unfilled = no trade
            px = lvl; fee_in = MAKER; fill_bar = f
        sl_frac = STOP * a / px
        if sl_frac <= 0 or sl_frac > 0.5: i += 1; continue
        fills += 1
        ntl = min(NTL_CAP, RISK / sl_frac); sl = px * (1 - s * sl_frac); tpx = px * (1 + s * TP * sl_frac)
        ex = why = None; j = fill_bar
        for j in range(fill_bar, min(n, fill_bar + 1 + HOLD)):
            lo, hi = d["l"][j], d["h"][j]
            if (s > 0 and lo <= sl) or (s < 0 and hi >= sl): ex, why = sl, "sl"; break
            if j > fill_bar and ((s > 0 and hi >= tpx) or (s < 0 and lo <= tpx)): ex, why = tpx, "tp"; break
        else:
            j = min(n, fill_bar + 1 + HOLD) - 1; ex, why = d["c"][j], "time"
        fee_out = MAKER if why == "tp" else TAKER
        ex_adj = ex if why == "tp" else ex * (1 - s * slip)
        fund = d["fund"][fill_bar:j + 1].sum()
        pnl = ntl * (s * (ex_adj - px) / px) - ntl * (fee_in + fee_out) - ntl * s * fund
        rmult = pnl / (ntl * sl_frac)
        r[j] += pnl; trades.append({"pnl": pnl, "R": rmult, "why": why, "i": i, "side": s, "trap": trap_risk(d, i, s)}); free = j + 1
        i += 1
    simulate.last_missed = missed_idx
    return r, trades, orders, fills


def main():
    D = {c: prep(c) for c in coins}
    SIG = {"bigbar": lambda d: O.signals(d, "bigbar_cont", (1.5,)), "fundfade": lambda d: O.signals(d, "fundfade", (1.5,))}
    variants = []
    for sg in SIG:
        for ema in (None, 20, 50, 200):
            variants.append((sg, "MKT", ema, 0))
            for entry in ("LIM_CLOSE", "LIM_POOL"):
                for W in (2, 6): variants.append((sg, entry, ema, W))
    res = {}; daily = {}
    for v in variants:
        sg, entry, ema, W = v; name = f"{sg}|{entry}|ema{ema or 'none'}|W{W}"
        allt, orders, fills, cg, missed_mkt = [], 0, 0, [], []
        dd = {}; act = {}
        for c in coins:
            r, tr, o_, f_ = simulate(D[c], c, SIG[sg](D[c]), entry, ema, W)
            if entry != 'MKT' and simulate.last_missed:
                sgm = np.zeros(len(D[c]['c']), int); sgm[simulate.last_missed] = SIG[sg](D[c])[simulate.last_missed]
                _, trm, _, _ = simulate(D[c], c, sgm, 'MKT', None, 0); missed_mkt += [t['R'] for t in trm]
            allt += tr; orders += o_; fills += f_; cg.append(100 * float(np.prod(1 + r)))
            day = D[c]["day"]
            for k, x in zip(day, r):
                act[int(k)] = act.get(int(k), 0) + 1
                if x: dd[int(k)] = dd.get(int(k), 0.0) + x
        days = sorted({int(k) for c in coins for k in D[c]["day"]})
        series = np.array([dd.get(k, 0.0) / (act[k] / 6.0) for k in days]); daily[name] = series   # equal weight across the coins trading that day
        pn = np.array([t["pnl"] for t in allt]); R = np.array([t["R"] for t in allt])
        if entry != "MKT":
            # the same signal bars under a market entry, to see what the unfilled orders would have done
            fi = {(c_, t["i"]) for c_ in []}
        
        ci = [float(x * 100) for x in np.percentile([rng.choice(pn, len(pn)).mean() for _ in range(2000)], [2.5, 97.5])] if len(pn) > 20 else None
        res[name] = {"signal": sg, "entry": entry, "ema": ema, "W": W, "orders": orders, "fills": fills, "fill_rate": fills / orders if orders else None, "missed": orders - fills, "trades": len(allt),
                     "win": float((pn > 0).mean()) if len(pn) else None, "avg_R": float(R.mean()) if len(R) else None, "mean_pnl_pct_acct": float(pn.mean() * 100) if len(pn) else None, "ci95_mean_pnl_pct": ci,
                     "pooled_growth_100": float(100 * np.prod(1 + series)), "median_coin_growth_100": float(np.median(cg)), "coins_up": int(sum(g > 100 for g in cg)), "coins": len(coins),
                     "R_per_signal": (float(R.sum()) / orders) if orders else None, "missed_trades_market_avg_R": float(np.mean(missed_mkt)) if missed_mkt else None, "missed_n": len(missed_mkt)}
        if sg == "bigbar" and entry == "LIM_CLOSE" and ema is None and W == 6:
            fl = [t for t in allt if t["trap"]]; nf = [t for t in allt if not t["trap"]]
            res["_trap_bigbar_limclose"] = {"flagged": len(fl), "flagged_avg_R": float(np.mean([t["R"] for t in fl])) if fl else None, "flagged_win": float(np.mean([t["pnl"] > 0 for t in fl])) if fl else None,
                                            "unflagged": len(nf), "unflagged_avg_R": float(np.mean([t["R"] for t in nf])) if nf else None, "unflagged_win": float(np.mean([t["pnl"] > 0 for t in nf])) if nf else None}
        print(name, "orders", orders, "fill", None if not orders else round(fills / orders, 2), "trades", len(allt), "R", None if not len(R) else round(float(R.mean()), 3), "pooled$", round(res[name]["pooled_growth_100"], 1), flush=True)
    names = list(daily); print({len(v) for v in daily.values()}); M = np.column_stack([daily[k] for k in names])
    rc_raw = S.reality_check(M, n_boot=1000); rc_st = rc_student(M, n_boot=1000)
    best = max(names, key=lambda k: (daily[k].mean() / daily[k].std()) if daily[k].std() > 0 else -9)
    out = {"coins": coins, "n_variants": len(names), "n_variants_cumulative_with_earlier_128": len(names) + 128, "reality": {"p_raw": rc_raw, "p_studentised": rc_st, "best_by_sharpe": best},
           "variants": res, "assumptions": {"maker": MAKER, "taker": TAKER, "stop_atr": STOP, "tp_r": TP, "hold_bars_4h": HOLD, "risk": RISK}}
    (HERE / "smart_money.json").write_text(json.dumps(out, indent=1, default=float))
    print("RC raw", rc_raw, "stud", rc_st, "best", best)


if __name__ == "__main__":
    main()
