"""Herd asymmetric: tight stop, 3R / 5R / trailing runner, persistent-herd direction. Frozen in docs/herd-asymmetric-prereg.md.
  python -m research.asym --run     the single preregistered backtest -> data/asym_wf.json
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import research.scalp as S
from research.scalp import M15, COINS, FEE_M, FEE_T, SLIP, RISK, ACCOUNT, MAXLEV, WAIT

VARIANTS = ("AS-1", "AS-2", "AS-3"); TRIG = {"AS-1": "SP-A", "AS-2": "SP-C", "AS-3": "SP-B"}
LEGS = (0.4, 0.3, 0.3); TP_R = (3.0, 5.0); RUN_TRAIL = 2.0; HOLD = 32; MAXDAY = 2


def sim_asym(coin, t, o, h, l, c, a, i, d, sdist, ft, fr):
    n = len(c); entry = c[i]; A = a[i]; f = None
    for k in range(i + 1, min(i + 1 + WAIT, n)):
        if (d > 0 and l[k] < entry) or (d < 0 and h[k] > entry): f = k; break
    if f is None: return {"filled": False, "pnl": 0.0}
    sd = sdist / entry; ntl = min(RISK / sd, MAXLEV * ACCOUNT); rdol = ntl * sd; stop = entry - d * sdist; tp1 = entry + d * TP_R[0] * sdist; tp2 = entry + d * TP_R[1] * sdist
    slip = SLIP[coin]; stage = 0; tp2d = False; best = None; legs = []; fees = FEE_M * ntl; rem = 1.0; last = min(f + HOLD, n - 1); ex_k = last
    def take(frac, px, kind, k):
        nonlocal fees
        part = ntl * frac; legs.append((frac, d * (px - entry) / entry * part, t[k] + M15)); fees += (FEE_M if kind == "m" else FEE_T + slip) * part
    reach = lambda k, px: (h[k] >= px) if d > 0 else (l[k] <= px)
    tp1_bar = None
    for k in range(f, last + 1):
        cur = stop if stage == 0 else (max(entry, best - RUN_TRAIL * A) if d > 0 else min(entry, best + RUN_TRAIL * A))
        if (d > 0 and l[k] <= cur) or (d < 0 and h[k] >= cur): take(rem, cur, "t", k); rem = 0; ex_k = k; break
        if k > f:
            if stage == 0 and reach(k, tp1): take(LEGS[0], tp1, "m", k); rem -= LEGS[0]; stage = 1; best = tp1; tp1_bar = k
            if stage == 1 and not tp2d and reach(k, tp2): take(LEGS[1], tp2, "m", k); rem -= LEGS[1]; tp2d = True; best = tp2
        if stage == 1 and k != tp1_bar: best = max(best, h[k]) if d > 0 else min(best, l[k])
        if k == last: take(rem, c[k], "t", k); rem = 0; ex_k = k; break
    t0 = t[f]; fund = 0.0
    for frac, g, te in legs:
        j0, j1 = np.searchsorted(ft, t0, side="right"), np.searchsorted(ft, te, side="right"); fund += d * float(np.sum(fr[j0:j1])) * ntl * frac
    gross = sum(g for _, g, _ in legs); pnl = gross - fees - fund
    return {"filled": True, "pnl": float(pnl), "gross": float(gross), "fees": float(fees), "funding": float(fund), "bars": int(ex_k - f), "tp1": stage == 1, "tp2": tp2d, "exit_k": int(ex_k), "r": float(pnl / rdol), "r_dollar": float(rdol), "ntl": float(ntl), "d": d, "capped": bool(ntl >= MAXLEV * ACCOUNT - 1e-9)}


def run_variant(coin, M, trg, a, bd, fz, v, rand=None):
    c15 = M[coin]["c15"]; t = np.array([x["t"] for x in c15], np.int64); o, h, l, c = (np.array([x[k] for x in c15]) for k in "ohlc")
    f = np.array(M[coin]["fund"]); ft, fr = f[:, 0].astype(np.int64), f[:, 1]; n = len(c); busy = -1; day_n = {}; trades = []; T = trg[TRIG[v]]
    for i in np.nonzero(bd != 0)[0]:
        if i <= busy: continue
        d = int(bd[i]) if rand is None else int(rand.choice([-1, 1]))
        if fz[i] == d: continue
        sdist = T[d][i]
        if np.isnan(sdist): continue
        day = int((t[i] + M15) // 86_400_000)
        if day_n.get(day, 0) >= MAXDAY or i + WAIT + HOLD + 2 >= n: continue
        day_n[day] = day_n.get(day, 0) + 1
        r = sim_asym(coin, t, o, h, l, c, a, i, d, sdist, ft, fr); r["sig_day"] = day; r["i"] = int(i); r["d"] = d; trades.append(r)
        busy = r.get("exit_k", i + WAIT) if r["filled"] else i + WAIT
    return trades


def summ(tr):
    fl = [x for x in tr if x["filled"]]
    if not fl: return {"signals": len(tr), "filled": 0}
    p = np.array([x["pnl"] for x in fl]); w = p[p > 0]; lo = p[p <= 0]; r = np.array([x["r"] for x in fl])
    return {"signals": len(tr), "filled": len(fl), "win_rate": round(float((p > 0).mean()), 3), "avg_win_usd": round(float(w.mean()), 3) if len(w) else None, "avg_loss_usd": round(float(lo.mean()), 3) if len(lo) else None,
            "payoff": round(float(w.mean() / abs(lo.mean())), 2) if len(w) and len(lo) and lo.mean() != 0 else None, "expectancy_usd": round(float(p.mean()), 3), "expectancy_r": round(float(r.mean()), 3), "total_usd": round(float(p.sum()), 2),
            "tp1_rate": round(float(np.mean([x["tp1"] for x in fl])), 3), "tp2_rate": round(float(np.mean([x["tp2"] for x in fl])), 3), "avg_bars": round(float(np.mean([x["bars"] for x in fl])), 1),
            "cap_binds_share": round(float(np.mean([x["capped"] for x in fl])), 3), "avg_r_dollar": round(float(np.mean([x["r_dollar"] for x in fl])), 2), "fees_usd": round(float(sum(x["fees"] for x in fl)), 2)}


def boot_p(p, reps=5000, seed=11):
    p = np.asarray(p); n = len(p)
    if n < 5: return None
    rng = np.random.default_rng(seed); cen = p - p.mean(); m = cen[rng.integers(0, n, (reps, n))].mean(1)
    return round(float((1 + (m >= p.mean()).sum()) / (reps + 1)), 4)


def run_all():
    import research.wf_run as W, research.fastbt as F
    from research.fastbt_ideas import dd
    t0 = time.time(); M = W.market(None); B = np.load(W.W / "scalp_bias.npz"); days = np.arange(W.dn(W.DAY0), W.dn(W.DAY1) + 1); nd = len(days); pre = {}
    for c in COINS:
        c15 = M[c]["c15"]; t = np.array([x["t"] for x in c15], np.int64); o, h, l, cc = (np.array([x[k] for x in c15]) for k in "ohlc"); f = np.array(M[c]["fund"])
        # AS-1 uses SP-A with a 0.75 ATR stop; AS-2 and AS-3 use SP-C and SP-B with the stop clipped to 0.5 to 1.0 ATR
        t1, a = S.build_triggers(o, h, l, cc, stopA=0.75, clip=(0.5, 1.0)); fz = F.funding_state(f[:, 0].astype(np.int64), f[:, 1], t + M15)
        def bias(pk, nk): x, nv = B[f"{c}_{pk}"], B[f"{c}_{nk}"]; return np.where((nv >= S.MIN_VOTERS) & (x >= S.BIAS_HI), 1, np.where((nv >= S.MIN_VOTERS) & (x <= S.BIAS_LO), -1, 0))
        pre[c] = (M, t1, a, bias("pp", "nvp"), bias("pa", "nva"), fz, t)
    res = {}; ser = {}; ctl = {v: [] for v in VARIANTS}; ver = {}
    for v in VARIANTS:
        tr = [x for c in COINS for x in run_variant(c, pre[c][0], pre[c][1], pre[c][2], pre[c][3], pre[c][5], v)]; s = np.zeros(nd)
        for x in tr:
            if x["filled"]: s[x["sig_day"] - days[0]] += x["pnl"]
        ser[v] = s; fl = [x for x in tr if x["filled"]]; t1_, t2_ = 111, 223
        res[v] = {"summary": summ(tr), "boot_p_mean_gt_0": boot_p([x["pnl"] for x in fl]), "by_side": {"LONG": summ([x for x in tr if x["d"] > 0]), "SHORT": summ([x for x in tr if x["d"] < 0])}, "max_drawdown_usd": round(float(dd(s)), 2), "thirds_usd": [round(float(s[:t1_].sum()), 2), round(float(s[t1_:t2_].sum()), 2), round(float(s[t2_:].sum()), 2)]}
        trv = [x for c in COINS for x in run_variant(c, pre[c][0], pre[c][1], pre[c][2], pre[c][4], pre[c][5], v)]
        res[v]["exploratory_broad_herd"] = {"summary": summ(trv), "by_side": {"LONG": summ([x for x in trv if x["d"] > 0]), "SHORT": summ([x for x in trv if x["d"] < 0])}}
        print(v, res[v]["summary"], flush=True)
    rng = np.random.default_rng(7)
    for r in range(200):
        for v in VARIANTS:
            ctl[v].append(sum(x["pnl"] for c in COINS for x in run_variant(c, pre[c][0], pre[c][1], pre[c][2], pre[c][3], pre[c][5], v, rand=rng) if x["filled"]))
    Sx = np.column_stack([ser[v] for v in VARIANTS]); rc = F.reality_check(Sx, reps=5000, block=5.0); rc["best_variant"] = VARIANTS[rc.pop("best")]
    pr = {}
    for v in VARIANTS:
        r = res[v]; q95 = float(np.percentile(ctl[v], 95)); base = {"total_and_mean_positive": r["summary"].get("total_usd", 0) > 0 and (r["summary"].get("expectancy_usd") or 0) > 0, "filled_ge_60": r["summary"].get("filled", 0) >= 60,
                "latest_third_positive": r["thirds_usd"][2] > 0, "beats_random_direction_p95": r["summary"].get("total_usd", 0) > q95}
        sig = {"boot_p_lt_0.05": (r["boot_p_mean_gt_0"] or 1) < 0.05} if v == "AS-1" else {"rc_p_lt_0.05": (rc["p"] or 1) < 0.05}
        pr[v] = {**sig, **base, "passed": all(sig.values()) and all(base.values())}
    out = {"built_at_unix": time.time(), "prereg": "docs/herd-asymmetric-prereg.md", "period": [W.DAY0.isoformat(), W.DAY1.isoformat()], "days": nd, "variants": res, "reality_check_all3": rc, "pass_rule": pr, "primary": "AS-1",
           "control": {v: {"mean_total_usd": round(float(np.mean(ctl[v])), 2), "p95_total_usd": round(float(np.percentile(ctl[v], 95)), 2), "share_runs_below_strategy": round(float(np.mean(np.array(ctl[v]) < res[v]["summary"].get("total_usd", 0))), 3)} for v in VARIANTS},
           "seconds": round(time.time() - t0, 1)}
    out["verdict"] = ("AS-1 (primary) passes the preregistered rule; it becomes a forward paper rule only, not a proven edge." if pr["AS-1"]["passed"] else "AS-1 (primary) does not pass the preregistered rule" + ("" if not any(pr[v]["passed"] for v in VARIANTS[1:]) else "; a secondary variant does, see pass_rule") + ". No rule is added; the live setup is logged as untested.")
    (ROOT / "data/asym_wf.json").write_text(json.dumps(out, indent=1)); (ROOT / "site/data/asym_wf.json").write_text(json.dumps(out, separators=(",", ":")))
    print(json.dumps({k: v for k, v in out.items() if k != "variants"}, indent=1))
    for v in VARIANTS: print(v, json.dumps(res[v]["summary"]), res[v]["thirds_usd"], res[v]["boot_p_mean_gt_0"], "\n  LONG", res[v]["by_side"]["LONG"], "\n  SHORT", res[v]["by_side"]["SHORT"], "\n  broad", res[v]["exploratory_broad_herd"]["summary"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--run", action="store_true"); a = ap.parse_args()
    if a.run: run_all()


# -------------------------------------------------------------------- live: the primary variant (AS-1) as a second setup type
def live_asym(out, now, thesis_by_coin):
    import research.fastbt as F
    log = json.loads(S.LOG.read_text()) if S.LOG.exists() else {"rows": []}; setups = []; status = {}
    for c in COINS:
        ps = out["coins"][c]["persistent"]; d = S._bias(ps)
        if d == 0: status[c] = "bias off"; continue
        rows, fund = S._fetch(c, now - 3 * 86_400_000, now); rows = [x for x in rows if int(x["t"]) + M15 <= now]; t, o, h, l, cc = S._arr(rows); n = len(cc)
        if n < 70: status[c] = "no candle data"; continue
        trg, a = S.build_triggers(o, h, l, cc, stopA=0.75, clip=(0.5, 1.0)); fz = int(F.funding_state(fund[:, 0].astype(np.int64), fund[:, 1], np.array([now]))[0]) if len(fund) > 168 else 0
        side = "LONG" if d > 0 else "SHORT"; th = thesis_by_coin.get(c); base = f"persistent traders {round(100 * max(ps['p_long'], 1 - ps['p_long']))}% {side.lower()} ({ps['voters']} voters, net ${abs(ps['net_usd']) / 1e3:,.0f}k {'long' if ps['net_usd'] > 0 else 'short'})"
        if fz == d: status[c] = f"bias {side}, funding at its 7-day extreme on that side, skipped"; continue
        if S._day_count(log, c, now, "asym") >= MAXDAY: status[c] = f"bias {side}, {MAXDAY} asymmetric setups already logged today"; continue
        status[c] = f"bias {side}"; cl = {"avg_entry": th.get("avg_entry"), "visible_stops_targets": th.get("stops_tps")} if th else None
        def mk(i, sdist, entry, st, zone, trig_ms, vu):
            stop = entry - d * sdist; tp1 = entry + d * 3 * sdist; tp2 = entry + d * 5 * sdist; ntl, lev = S._sizing(entry, sdist); A = float(a[i])
            return {"id": f"asym-{c}-AS-1-{trig_ms}", "kind": "herd_asymmetric", "variant": "AS-1", "coin": c, "side": side, "status": st, "trigger_time_ist": S._ist(trig_ms) if st != "watching, no trigger yet" else None, "t_ms": trig_ms,
                    "entry": round(entry, 6), "entry_zone": [round(zone[0], 6), round(zone[1], 6)], "stop": round(stop, 6), "stop_pct": round(100 * sdist / entry, 2), "tp1": round(tp1, 6), "tp1_r": 3.0, "tp2": round(tp2, 6), "tp2_r": 5.0,
                    "runner_rule": f"last 30% trails {RUN_TRAIL} x 15m ATR ({S._px(RUN_TRAIL * A)}) behind the best price after TP1; stop moves to entry after TP1", "rr": "1 : 3 for 40%, 1 : 5 for 30%, runner for 30%", "atr15": round(A, 6),
                    "valid_until_ist": S._ist(vu) if vu else None, "time_stop": "close at the 32nd 15m bar after the fill (8 hours)", "paper_size": f"risk $2 on a $100 account: notional ${ntl:,.0f} ({lev}x)", "cluster_levels": cl,
                    "reason": f"Herd asymmetric {side} {c}: {base}; {'15m pullback to EMA20 with a ' + ('bullish' if d > 0 else 'bearish') + ' close' if st != 'watching, no trigger yet' else 'waiting for a 15m pullback to EMA20 (' + S._px(zone[1] - 0.25 * A if False else entry) + ') closing back with the bias'}; stop {round(100 * sdist / entry, 2)}% away, win rate in the backtest was about 22% so most trades are small losses by design; funding not extreme against",
                    "thesis": th, "label": S.LABEL,
                    "relay": (f"{c} {side} herd asymmetric (AS-1, paper): limit {S._px(entry)} (valid until {S._ist(vu)}), tight stop {S._px(stop)} ({round(100 * sdist / entry, 2)}% away), TP1 {S._px(tp1)} (3R, 40%), TP2 {S._px(tp2)} (5R, 30%), runner trails 2 ATR. Bias: {base}. Paper / untested, not advice." if st != "watching, no trigger yet" else None)}
        fired = False
        for i in (n - 1, n - 2):
            sdist = trg["SP-A"][d][i]
            if np.isnan(sdist): continue
            vu = int(t[i]) + (WAIT + 1) * M15
            if now >= vu: continue
            entry = float(cc[i]); touched = any((d > 0 and l[k] < entry) or (d < 0 and h[k] > entry) for k in range(i + 1, n)); A = float(a[i])
            setups.append(mk(i, float(sdist), entry, "entry touched" if touched else "triggered, limit waiting", [entry - 0.1 * A, entry + 0.1 * A], int(t[i]) + M15, vu)); fired = True; break
        if not fired:
            e20 = float(S.ema(cc, 20)[-1]); A = float(a[n - 1]); setups.append(mk(n - 1, 0.75 * A, e20, "watching, no trigger yet", [e20 - 0.25 * A, e20 + 0.25 * A], int(t[-1]) + M15, None))
    return setups, status
