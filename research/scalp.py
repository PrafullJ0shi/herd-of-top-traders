"""Herd scalp: persistent-herd bias, 15 minute trigger. Rules are frozen in docs/herd-scalp-prereg.md.

  python -m research.scalp --bias     point-in-time persistent-herd bias per 15 minute bar -> data/wf/scalp_bias.npz (needs data/wf)
  python -m research.scalp --run      the single preregistered backtest -> data/scalp_wf.json
Live: `live_setups()` is called by research/signals_now.py; `score_log()` replays the exits on later candles for data/scalp_log.json.
"""
from __future__ import annotations
import argparse, bisect, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))

M15 = 900_000; COINS = ("HYPE", "SOL"); VARIANTS = ("SP-A", "SP-B", "SP-C")
FEE_M, FEE_T = 0.00015, 0.00045; SLIP = {"HYPE": 0.0003, "SOL": 0.0002}
RISK, ACCOUNT, MAXLEV = 2.0, 100.0, 10.0
TP1R = {"SP-A": 1.5, "SP-B": 2.0, "SP-C": 1.5}; STOP_A = 1.25; TRAIL = 1.5; HOLD = 16; WAIT = 2; MAXDAY = 2
BIAS_HI, BIAS_LO, MIN_VOTERS = 0.70, 0.30, 3


def atr14(h, l, c):
    pc = np.concatenate([[c[0]], c[:-1]]); tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    a = np.full(len(c), np.nan); cs = np.cumsum(tr); a[13:] = (cs[13:] - np.concatenate([[0], cs[:-14]])) / 14; return a


def ema(x, span): return pd.Series(x).ewm(span=span, adjust=False).mean().to_numpy()


def build_triggers(o, h, l, c, stopA=STOP_A, clip=(0.8, 2.5)):
    """stop distance (price units) per bar and direction for each variant; nan = no trigger. Returns {variant: {+1: arr, -1: arr}}, atr."""
    n = len(c); a = atr14(h, l, c); e20, e50 = ema(c, 20), ema(c, 50); out = {v: {1: np.full(n, np.nan), -1: np.full(n, np.nan)} for v in VARIANTS}
    sh = [j for j in range(2, n - 2) if h[j] > max(h[j - 2], h[j - 1], h[j + 1], h[j + 2])]; sl = [j for j in range(2, n - 2) if l[j] < min(l[j - 2], l[j - 1], l[j + 1], l[j + 2])]
    lo8 = pd.Series(l).rolling(8).min().shift(1).to_numpy(); hi8 = pd.Series(h).rolling(8).max().shift(1).to_numpy()
    for i in range(60, n):
        if np.isnan(a[i]) or a[i] <= 0: continue
        A = a[i]
        # SP-A
        if e20[i] > e50[i] and l[i] <= e20[i] < c[i] and c[i] > o[i]: out["SP-A"][1][i] = stopA * A
        if e20[i] < e50[i] and h[i] >= e20[i] > c[i] and c[i] < o[i]: out["SP-A"][-1][i] = stopA * A
        # SP-B: swings confirmed by bar i are those with j <= i - 2, looked for in the last 48 bars
        ph = [j for j in sh[max(0, bisect.bisect_right(sh, i - 2) - 6):bisect.bisect_right(sh, i - 2)] if j >= i - 48]
        pl = [j for j in sl[max(0, bisect.bisect_right(sl, i - 2) - 6):bisect.bisect_right(sl, i - 2)] if j >= i - 48]
        if len(ph) >= 2 and len(pl) >= 1 and h[ph[-1]] < h[ph[-2]] and c[i] < l[pl[-1]] <= c[i - 1]:
            out["SP-B"][-1][i] = min(max(h[ph[-1]] + 0.1 * A - c[i], clip[0] * A), clip[1] * A)
        if len(pl) >= 2 and len(ph) >= 1 and l[pl[-1]] > l[pl[-2]] and c[i] > h[ph[-1]] >= c[i - 1]:
            out["SP-B"][1][i] = min(max(c[i] - (l[pl[-1]] - 0.1 * A), clip[0] * A), clip[1] * A)
        # SP-C
        if l[i] < lo8[i] < c[i] and c[i] > o[i]: out["SP-C"][1][i] = min(max(c[i] - (l[i] - 0.1 * A), clip[0] * A), clip[1] * A)
        if h[i] > hi8[i] > c[i] and c[i] < o[i]: out["SP-C"][-1][i] = min(max((h[i] + 0.1 * A) - c[i], clip[0] * A), clip[1] * A)
    return out, a


def sim_trade(coin, t, o, h, l, c, a, i, d, sdist, tp1r, ft, fr, end=None):
    """One trade from a trigger on bar i. Returns dict(filled, pnl, ...). t = bar open times (ms); ft, fr = funding times and rates."""
    n = len(c) if end is None else end; entry = c[i]; A = a[i]; f = None
    for k in range(i + 1, min(i + 1 + WAIT, n)):
        if (d > 0 and l[k] < entry) or (d < 0 and h[k] > entry): f = k; break
    if f is None: return {"filled": False, "complete": i + WAIT < n - 1 + 0, "pnl": 0.0}
    sd = sdist / entry; ntl = min(RISK / sd, MAXLEV * ACCOUNT); stop = entry - d * sdist; tp1 = entry + d * tp1r * sdist
    slip = SLIP[coin]; stage = 0; best = None; legs = []; fees = FEE_M * ntl; ex_k = None
    def take(frac, px, kind, k):
        nonlocal fees
        part = ntl * frac; g = d * (px - entry) / entry * part
        fees += (FEE_M if kind == "m" else FEE_T + slip) * part; legs.append((frac, g, (t[k] + M15))); return frac
    rem = 1.0; last = min(f + HOLD, n - 1)
    for k in range(f, last + 1):
        cur = stop if stage == 0 else (max(entry, best - TRAIL * A) if d > 0 else min(entry, best + TRAIL * A))
        if (d > 0 and l[k] <= cur) or (d < 0 and h[k] >= cur):
            take(rem, cur, "t", k); rem = 0; ex_k = k; break
        if stage == 0 and k > f and ((d > 0 and h[k] >= tp1) or (d < 0 and l[k] <= tp1)):
            take(0.5, tp1, "m", k); rem = 0.5; stage = 1; best = tp1; continue
        if stage == 1: best = max(best, h[k]) if d > 0 else min(best, l[k])
        if k == last: take(rem, c[k], "t", k); rem = 0; ex_k = k; break
    if rem > 0: take(rem, c[last], "t", last); ex_k = last
    t0 = t[f]; fund = 0.0
    for frac, g, te in legs:
        j0, j1 = np.searchsorted(ft, t0, side="right"), np.searchsorted(ft, te, side="right")
        fund += d * float(np.sum(fr[j0:j1])) * ntl * frac
    gross = sum(g for _, g, _ in legs); pnl = gross - fees - fund
    return {"filled": True, "pnl": float(pnl), "gross": float(gross), "fees": float(fees), "funding": float(fund), "bars": int(ex_k - f), "tp1": stage == 1, "i": i, "d": d, "exit_k": int(ex_k), "complete": True, "ntl": float(ntl)}


def run_variant(coin, M, trg, a, bias_dir, fz, v, rand=None):
    """bias_dir: +1/-1/0 per bar (bias on) ; fz funding state. rand: rng -> direction chosen at random on bias-on bars instead."""
    c15 = M[coin]["c15"]; t = np.array([x["t"] for x in c15], np.int64); o, h, l, c = (np.array([x[k] for x in c15]) for k in "ohlc")
    f = np.array(M[coin]["fund"]); ft, fr = f[:, 0].astype(np.int64), f[:, 1]; n = len(c); busy = -1; day_n = {}; trades = []; sigs = 0
    on = np.nonzero(bias_dir != 0)[0]
    for i in on:
        if i <= busy: continue
        d = int(bias_dir[i]) if rand is None else int(rand.choice([-1, 1]))
        if fz[i] == d: continue
        sdist = trg[v][d][i]
        if np.isnan(sdist): continue
        day = int((t[i] + M15) // 86_400_000)
        if day_n.get(day, 0) >= MAXDAY: continue
        if i + WAIT + HOLD + 2 >= n: continue
        sigs += 1; day_n[day] = day_n.get(day, 0) + 1
        r = sim_trade(coin, t, o, h, l, c, a, i, d, sdist, TP1R[v], ft, fr); r["sig_day"] = day; r["i"] = int(i); r["d"] = d; trades.append(r)
        busy = r.get("exit_k", i + WAIT) if r["filled"] else i + WAIT
    return sigs, trades


def summarize(tr):
    fl = [x for x in tr if x["filled"]]; p = np.array([x["pnl"] for x in fl])
    return {"signals": len(tr), "filled": len(fl), "void_rate": round(1 - len(fl) / len(tr), 3) if tr else None, "win_rate": round(float((p > 0).mean()), 3) if len(p) else None,
            "mean_usd": round(float(p.mean()), 3) if len(p) else None, "total_usd": round(float(p.sum()), 2),
            "tp1_rate": round(float(np.mean([x["tp1"] for x in fl])), 3) if fl else None, "avg_bars": round(float(np.mean([x["bars"] for x in fl])), 1) if fl else None,
            "fees_usd": round(float(sum(x["fees"] for x in fl)), 2), "funding_usd": round(float(sum(x["funding"] for x in fl)), 2)}


# -------------------------------------------------------------------- bias extraction (point in time) and the single run
def extract_bias():
    import duckdb
    import research.wf_run as W, research.fastbt as F
    con = duckdb.connect(str(W.W / "wf.duckdb")); con.execute("set memory_limit='7GB'"); con.execute("set threads=6")
    P, PE = W.positions(con); M = W.market(con); con.close(); out = {}
    D = P.shape[0]; K0 = W.K0; TOP = W.TOP
    for ci, c in enumerate(COINS):
        b0 = M[c]["b0"]; cl = np.array([x["c"] for x in M[c]["c15"]]); n = len(cl); pp = np.full(n, np.nan); nvp = np.zeros(n, np.int16); pa = np.full(n, np.nan); nva = np.zeros(n, np.int16)
        for di in range(D):
            day = W.dn(W.DAY0) + di; ks = np.arange(1, 96); b = day * 96 + ks - 1; idx = b - b0
            if idx.min() < 0 or idx.max() >= n: continue
            pos = P[di, ci].astype(np.float64); pe = PE[di]
            pr = cl[np.clip((day * 96 + np.arange(K0, W.K1) - 1) - b0, 0, n - 1)]
            pos = np.where(np.abs(pos) * pr[None, :] < W.DUST, np.where(np.isnan(pos), np.nan, 0.0), pos); valid = ~np.isnan(pos); hold = valid & (pos != 0); col = ks - K0
            nv = hold[:, col].sum(0); lg = (pos[:, col] > 0).sum(0); nvp_ = (hold[:, col] & pe[:, None]).sum(0); lgp = ((pos[:, col] > 0) & pe[:, None]).sum(0)
            pp[idx] = np.where(nvp_ > 0, lgp / np.maximum(nvp_, 1), np.nan); nvp[idx] = nvp_; pa[idx] = np.where(nv > 0, lg / np.maximum(nv, 1), np.nan); nva[idx] = nv
        out[c] = (pp, nvp, pa, nva)
    np.savez(W.W / "scalp_bias.npz", **{f"{c}_{k}": out[c][j] for c in COINS for j, k in enumerate(("pp", "nvp", "pa", "nva"))})
    print("bias saved", {c: int(np.sum(~np.isnan(out[c][0]))) for c in COINS})


def run_all():
    import research.wf_run as W, research.fastbt as F
    from research.fastbt_ideas import dd
    t0 = time.time(); M = W.market(None); B = np.load(W.W / "scalp_bias.npz"); days = np.arange(W.dn(W.DAY0), W.dn(W.DAY1) + 1); nd = len(days)
    pre = {}; res = {v: {} for v in VARIANTS}; ser = {v: np.zeros(nd) for v in VARIANTS}; bias_stats = {}; ctl = {v: [] for v in VARIANTS}
    for c in COINS:
        c15 = M[c]["c15"]; t = np.array([x["t"] for x in c15], np.int64); o, h, l, cc = (np.array([x[k] for x in c15]) for k in "ohlc")
        trg, a = build_triggers(o, h, l, cc); f = np.array(M[c]["fund"]); fz = F.funding_state(f[:, 0].astype(np.int64), f[:, 1], t + M15)
        pp, nvp = B[f"{c}_pp"], B[f"{c}_nvp"]; bd = np.where((nvp >= MIN_VOTERS) & (pp >= BIAS_HI), 1, np.where((nvp >= MIN_VOTERS) & (pp <= BIAS_LO), -1, 0))
        bias_stats[c] = {"bars_with_data": int(np.sum(~np.isnan(pp))), "bias_on_share": round(float(np.mean(bd[~np.isnan(pp)] != 0)), 3), "long_bias_share": round(float(np.mean(bd[~np.isnan(pp)] == 1)), 3), "short_bias_share": round(float(np.mean(bd[~np.isnan(pp)] == -1)), 3)}
        pre[c] = (M, trg, a, bd, fz, t)
        for v in VARIANTS:
            sigs, tr = run_variant(c, M, trg, a, bd, fz, v); res[v][c] = {"summary": summarize(tr), "n_trigger_bars_long": int(np.sum(~np.isnan(trg[v][1]))), "n_trigger_bars_short": int(np.sum(~np.isnan(trg[v][-1])))}
            for x in tr:
                if x["filled"]:
                    di = x["sig_day"] - days[0]
                    if 0 <= di < nd: ser[v][di] += x["pnl"]
            res[v][c]["_trades"] = tr
        print(c, "done", round(time.time() - t0), flush=True)
    t1, t2 = 111, 223; rows = []; out_v = {}
    for v in VARIANTS:
        alltr = [x for c in COINS for x in res[v][c]["_trades"]]; s = summarize(alltr)
        out_v[v] = {"summary": s, "by_coin": {c: res[v][c]["summary"] for c in COINS}, "max_drawdown_usd": round(float(dd(ser[v])), 2), "thirds_usd": [round(float(ser[v][:t1].sum()), 2), round(float(ser[v][t1:t2].sum()), 2), round(float(ser[v][t2:].sum()), 2)]}
        for c in COINS: res[v][c].pop("_trades")
    # random-direction control: same bias-on bars, coin-flip direction, 200 runs
    rng = np.random.default_rng(7); ctl_tot = {v: [] for v in VARIANTS}
    for r in range(200):
        for v in VARIANTS:
            tot = 0.0
            for c in COINS:
                M_, trg, a, bd, fz, t = pre[c]; _, tr = run_variant(c, M_, trg, a, bd, fz, v, rand=rng); tot += sum(x["pnl"] for x in tr if x["filled"])
            ctl_tot[v].append(tot)
    Sx = np.column_stack([ser[v] for v in VARIANTS]); rc = F.reality_check(Sx, reps=5000, block=5.0); best = VARIANTS[rc["best"]]; rc["best_variant"] = best; rc.pop("best", None)
    bv = out_v[best]; q95 = float(np.percentile(ctl_tot[best], 95))
    crit = {"rc_p_lt_0.05": rc["p"] is not None and rc["p"] < 0.05, "total_and_mean_positive": bv["summary"]["total_usd"] > 0 and (bv["summary"]["mean_usd"] or 0) > 0, "filled_ge_60": bv["summary"]["filled"] >= 60,
            "latest_third_positive": bv["thirds_usd"][2] > 0, "beats_random_direction_p95": bv["summary"]["total_usd"] > q95}
    out = {"built_at_unix": time.time(), "prereg": "docs/herd-scalp-prereg.md", "period": [W.DAY0.isoformat(), W.DAY1.isoformat()], "days": nd, "bias": bias_stats, "variants": out_v,
           "control": {v: {"mean_total_usd": round(float(np.mean(ctl_tot[v])), 2), "p95_total_usd": round(float(np.percentile(ctl_tot[v], 95)), 2), "p5_total_usd": round(float(np.percentile(ctl_tot[v], 5)), 2), "runs": 200, "share_runs_below_strategy": round(float(np.mean(np.array(ctl_tot[v]) < out_v[v]["summary"]["total_usd"])), 3)} for v in VARIANTS},
           "reality_check": rc, "pass_rule": {"best_variant": best, **crit, "passed": all(crit.values())}, "seconds": round(time.time() - t0, 1)}
    out["verdict"] = (f"{best} passes the preregistered rule; it becomes a forward paper rule only (herd scalp), not a proven edge." if out["pass_rule"]["passed"] else "No variant passes the preregistered rule. The live setups stay labelled untested and no rule is added.")
    (ROOT / "data/scalp_wf.json").write_text(json.dumps(out, indent=1)); (ROOT / "site/data/scalp_wf.json").write_text(json.dumps(out, separators=(",", ":")))
    print(json.dumps({k: v for k, v in out.items() if k not in ("variants",)}, indent=1))
    for v, r in out_v.items(): print(v, r["summary"], r["thirds_usd"], r["max_drawdown_usd"])


# -------------------------------------------------------------------- live setups and the forward paper log
LOG = ROOT / "data/scalp_log.json"; LABEL = "paper / untested, not financial advice"
IST = __import__("datetime").timezone(__import__("datetime").timedelta(hours=5, minutes=30))
def _ist(ms): return __import__("datetime").datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b, %H:%M IST")
def _px(x): return f"{x:.4g}" if abs(x) >= 1000 else f"{x:.2f}" if abs(x) >= 10 else f"{x:.3f}"


def _fetch(coin, t0, t1):
    import asyncio
    from app.hl_client import HyperliquidClient
    from app.rate_limit import WeightBucket
    async def go():
        async with HyperliquidClient() as cl:
            cl.bucket = WeightBucket(capacity=300, refill_per_minute=300)
            cs = await cl.candles(coin, "15m", t0, t1); fl = await cl.funding_history(coin, t1 - 9 * 86_400_000, t1); return cs, fl
    cs, fl = asyncio.run(go()); rows = sorted({int(x["t"]): x for x in cs}.values(), key=lambda x: x["t"])
    return rows, np.array(sorted((int(x["time"]), float(x["fundingRate"])) for x in fl))


def _arr(rows): return (np.array([int(x["t"]) for x in rows], np.int64), *(np.array([float(x[k]) for x in rows]) for k in "ohlc"))


def _bias(ps):
    if ps.get("voters", 0) >= MIN_VOTERS and ps.get("p_long") is not None:
        if ps["p_long"] >= BIAS_HI: return 1
        if ps["p_long"] <= BIAS_LO: return -1
    return 0


def _day_count(log, coin, now, kind="scalp"):
    day = now // 86_400_000; return sum(1 for r in log["rows"] if r["coin"] == coin and r.get("kind", "scalp") == kind and r["t_ms"] // 86_400_000 == day)


def _sizing(entry, sdist): sd = sdist / entry; ntl = min(RISK / sd, MAXLEV * ACCOUNT); return round(ntl, 0), round(ntl / ACCOUNT, 2)


def live_setups(out, now, thesis_by_coin):
    """Setups for coins where the persistent herd is >= 70% one side. Returns (setups, status per coin). Rules as in docs/herd-scalp-prereg.md; 15 minute triggers only."""
    import research.fastbt as F
    log = json.loads(LOG.read_text()) if LOG.exists() else {"rows": []}; setups = []; status = {}
    for c in COINS:
        ps = out["coins"][c]["persistent"]; d = _bias(ps)
        if d == 0:
            status[c] = f"bias off: persistent traders {round(100 * ps['p_long'])}% long of {ps['voters']}, below the 70% bar" if ps.get("p_long") is not None else "bias off: too few persistent traders"; continue
        rows, fund = _fetch(c, now - 3 * 86_400_000, now); rows = [x for x in rows if int(x["t"]) + M15 <= now]; t, o, h, l, cc = _arr(rows); n = len(cc)
        if n < 70: status[c] = "no candle data"; continue
        trg, a = build_triggers(o, h, l, cc); fz = int(F.funding_state(fund[:, 0].astype(np.int64), fund[:, 1], np.array([now]))[0]) if len(fund) > 168 else 0
        side = "LONG" if d > 0 else "SHORT"; th = thesis_by_coin.get(c); used = _day_count(log, c, now)
        base = f"persistent traders {round(100 * max(ps['p_long'], 1 - ps['p_long']))}% {side.lower()} ({ps['voters']} voters, net ${abs(ps['net_usd']) / 1e3:,.0f}k {'long' if ps['net_usd'] > 0 else 'short'})"
        if fz == d: status[c] = f"bias {side} but funding is at its 7-day extreme on that side, so the rule skips"; continue
        if used >= MAXDAY: status[c] = f"bias {side}; {MAXDAY} setups already logged today, so the rule waits for tomorrow"; continue
        A = a[n - 1]; e20 = ema(cc, 20)[-1]; e50 = ema(cc, 50)[-1]; status[c] = f"bias {side}: {base}"
        fired = False
        for v in VARIANTS:
            for i in (n - 1, n - 2):
                sdist = trg[v][d][i]
                if np.isnan(sdist): continue
                entry = float(cc[i]); stop = entry - d * float(sdist); tp1 = entry + d * TP1R[v] * float(sdist); ntl, lev = _sizing(entry, float(sdist)); vu = int(t[i]) + (WAIT + 1) * M15
                if now >= vu: continue
                touched = any((d > 0 and l[k] < entry) or (d < 0 and h[k] > entry) for k in range(i + 1, n))
                tr15 = TRAIL * float(a[i])
                setups.append({"id": f"scalp-{c}-{v}-{int(t[i])}", "kind": "herd_scalp", "variant": v, "coin": c, "side": side, "status": "entry touched" if touched else "triggered, limit waiting",
                    "trigger_time_ist": _ist(int(t[i]) + M15), "t_ms": int(t[i]) + M15, "entry": round(entry, 6), "entry_zone": [round(entry - 0.1 * float(a[i]), 6), round(entry + 0.1 * float(a[i]), 6)], "stop": round(stop, 6), "stop_pct": round(100 * float(sdist) / entry, 2),
                    "tp1": round(tp1, 6), "tp1_r": TP1R[v], "tp2_rule": f"sell the other half with a trailing stop {_px(tr15)} ({TRAIL} x 15m ATR) behind the best price after TP1; stop moves to entry after TP1", "atr15": round(float(a[i]), 6),
                    "valid_until_ist": _ist(vu), "time_stop": "close at the 16th 15m bar after the fill (4 hours)", "paper_size": f"risk $2 on a $100 account: notional ${ntl:,.0f} ({lev}x)",
                    "reason": f"{v} {side} {c}: {base}; {_variant_text(v, side)}; funding not extreme against", "thesis": th, "label": LABEL,
                    "relay": f"{c} {side} herd scalp ({v}, paper): limit {_px(entry)} (valid until {_ist(vu)}), stop {_px(stop)} ({round(100 * float(sdist) / entry, 2)}% away), TP1 {_px(tp1)} for half, then trail the rest. Bias: {base}. Paper / untested, not advice."})
                fired = True; break
        if not fired:
            zone = [e20 - 0.25 * A, e20 + 0.25 * A]; sd = STOP_A * A; ent = float(e20); stp = ent - d * sd; tp1 = ent + d * 1.5 * sd; ok = (e20 > e50) if d > 0 else (e20 < e50); ntl, lev = _sizing(ent, sd)
            setups.append({"id": f"scalp-watch-{c}-{int(t[-1]) + M15}", "kind": "herd_scalp", "variant": "SP-A/B/C", "coin": c, "side": side, "status": "watching, no trigger yet", "trigger_time_ist": None, "t_ms": now,
                "entry": round(ent, 6), "entry_zone": [round(zone[0], 6), round(zone[1], 6)], "stop": round(stp, 6), "stop_pct": round(100 * sd / ent, 2), "tp1": round(tp1, 6), "tp1_r": 1.5, "tp2_rule": f"trail {TRAIL} x 15m ATR ({_px(TRAIL * A)}) after TP1; stop to entry after TP1",
                "atr15": round(float(A), 6), "valid_until_ist": None, "time_stop": "close at the 16th 15m bar after the fill (4 hours)", "paper_size": f"risk $2 on a $100 account: notional ${ntl:,.0f} ({lev}x)",
                "reason": f"{side} {c} bias is on ({base}), no 15m trigger on the last two bars. Waiting for: a pullback to the 15m EMA20 ({_px(e20)}, {'trend agrees' if ok else 'EMA20 vs EMA50 does not agree yet'}) closing back with the bias (SP-A), a break of the latest swing {'low' if d < 0 else 'high'} after a {'lower high' if d < 0 else 'higher low'} (SP-B), or a sweep of the last 8 bars' {'high' if d < 0 else 'low'} reclaimed on the close (SP-C). Levels shown are indicative, from the EMA20 zone.",
                "thesis": th, "label": LABEL, "relay": None})
    return setups, status


def _variant_text(v, side):
    lo = side == "LONG"
    return {"SP-A": f"15m pullback to EMA20 with a {'bullish' if lo else 'bearish'} close", "SP-B": f"15m close through the latest swing {'high after a higher low' if lo else 'low after a lower high'}", "SP-C": f"15m sweep of the last 8 bars' {'low' if lo else 'high'} reclaimed on the close"}[v]


def update_log(setups, now):
    """Append new triggered setups (never edit a logged row) and write each result once, when the exits can be replayed on later candles."""
    log = json.loads(LOG.read_text()) if LOG.exists() else {"label": LABEL, "note": "", "rows": []}; have = {r["id"] for r in log["rows"]}
    for s in setups:
        if s["status"].startswith("watching") or s["id"] in have: continue
        d = 1 if s["side"] == "LONG" else -1
        log["rows"].append({"id": s["id"], "t_ms": s["t_ms"], "time_ist": s["trigger_time_ist"], "coin": s["coin"], "side": s["side"], "variant": s["variant"], "entry": s["entry"], "stop": s["stop"], "tp1": s["tp1"], "tp1_r": s["tp1_r"], "atr15": s["atr15"], "sdist": abs(s["entry"] - s["stop"]), "kind": "asym" if s["kind"] == "herd_asymmetric" else "scalp", "reason": s["reason"], "label": LABEL, "result": None})
    for r in log["rows"]:
        hold = 32 if r.get("kind") == "asym" else HOLD
        if r["result"] is not None or now < r["t_ms"] + (WAIT + hold + 2) * M15: continue
        rows, fund = _fetch(r["coin"], r["t_ms"] - 3 * M15, now); t, o, h, l, cc = _arr(rows); w = np.nonzero(t + M15 == r["t_ms"])[0]
        if not len(w) or len(cc) < w[0] + WAIT + hold + 2: continue
        i = int(w[0]); d = 1 if r["side"] == "LONG" else -1; a = np.full(len(cc), r["atr15"]); cc2 = cc.copy(); cc2[i] = r["entry"]
        if r.get("kind") == "asym":
            import research.asym as AS
            x = AS.sim_asym(r["coin"], t, o, h, l, cc2, a, i, d, r["sdist"], fund[:, 0].astype(np.int64), fund[:, 1])
        else: x = sim_trade(r["coin"], t, o, h, l, cc2, a, i, d, r["sdist"], r["tp1_r"], fund[:, 0].astype(np.int64), fund[:, 1])
        r["result"] = {"filled": x["filled"], "pnl_usd": round(x["pnl"], 3) if x["filled"] else 0.0, "tp1_hit": x.get("tp1"), "bars_held": x.get("bars"), "scored_ist": _ist(now),
                       "note": "replayed with the same exits, fees, slippage and funding as the backtest on later 15m candles"}
    fl = [r for r in log["rows"] if r["result"] and r["result"]["filled"]]; res = [r for r in log["rows"] if r["result"]]
    log["scorecard"] = {"logged": len(log["rows"]), "resolved": len(res), "filled": len(fl), "wins": sum(1 for r in fl if r["result"]["pnl_usd"] > 0), "total_usd": round(sum(r["result"]["pnl_usd"] for r in fl), 2), "mean_usd": round(sum(r["result"]["pnl_usd"] for r in fl) / len(fl), 3) if fl else None,
                        "by_kind": {k: {"logged": sum(1 for r in log["rows"] if r.get("kind", "scalp") == k), "filled": sum(1 for r in fl if r.get("kind", "scalp") == k), "wins": sum(1 for r in fl if r.get("kind", "scalp") == k and r["result"]["pnl_usd"] > 0), "total_usd": round(sum(r["result"]["pnl_usd"] for r in fl if r.get("kind", "scalp") == k), 2)} for k in ("scalp", "asym")},
                        "by_variant": {v: {"logged": sum(1 for r in log["rows"] if r["variant"] == v), "filled": sum(1 for r in fl if r["variant"] == v), "total_usd": round(sum(r["result"]["pnl_usd"] for r in fl if r["variant"] == v), 2)} for v in VARIANTS + ("AS-1", "AS-2", "AS-3")}}
    log["note"] = "Append-only: rows are added when a herd-scalp setup triggers and never edited; each result is written once, after the limit window and 4 hour time stop have passed. Forward evaluation: 28 Feb 2027 or 60 filled, whichever is later (docs/herd-scalp-prereg.md). Paper and untested, not financial advice."
    LOG.write_text(json.dumps(log, indent=1)); (ROOT / "site/data/scalp_log.json").write_text(json.dumps(log, separators=(",", ":"))); return log["scorecard"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--bias", action="store_true"); ap.add_argument("--run", action="store_true"); a = ap.parse_args()
    if a.bias: extract_bias()
    if a.run: run_all()


if __name__ == "__main__":
    main()
