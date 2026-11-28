"""Why the top wallets can win while copying them loses. All numbers come from the 450-wallet pool and public fills."""
from __future__ import annotations
import json, math, sys
from bisect import bisect_right
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "edge"))
import lab as LB
import stats as S
E = LB.E
Q = LB.Q
MIN, H, DAY = 60_000, 3_600_000, 86_400_000


def pctl(x, qs=(10, 25, 50, 75, 90)):
    return [float(np.percentile(x, q)) for q in qs] if len(x) else None


def main():
    L = LB.Lab()
    now = int(L.raw["fetched_ms"])
    out = {"pool": len(L.wallets)}
    # ----- per-wallet totals over the whole window; "winners" = positive realised PnL in the window
    W = []
    for w in L.wallets:
        r = L.recs[w.addr]
        v = L.pv[w.addr]
        if not len(v):
            continue
        tot = float(v.sum())
        hb = w.pnl_t // H
        u, inv = np.unique(hb, return_inverse=True)
        hs = np.zeros(len(u)); np.add.at(hs, inv, v)
        pos = hs[hs > 0].sum(); top1 = float(hs.max() / pos) if pos > 0 else None
        srt = np.sort(v)[::-1]
        top5 = float(srt[:5].sum() / pos) if pos > 0 else None
        span = max(1.0, (w.pnl_t.max() - w.pnl_t.min()) / DAY)
        tr = [x for x in L.trips_raw(w.addr)] if hasattr(L, "trips_raw") else []
        W.append({"addr": w.addr, "total": tot, "top1": top1, "top5": top5, "fpd": len(v) / span, "eq": w.equity})
    winners = [x for x in W if x["total"] > 0]
    losers = [x for x in W if x["total"] <= 0]
    out["winners"] = {"n": len(winners), "losers": len(losers)}
    out["fills_per_day"] = {"winners": pctl([x["fpd"] for x in winners]), "losers": pctl([x["fpd"] for x in losers])}
    out["mm_like_share_of_winners"] = float(np.mean([x["fpd"] > Q.MM_FILLS_PER_DAY for x in winners]))
    wp = [x for x in winners if x["top1"] is not None]
    out["concentration"] = {"top1_hour_share_pctl": pctl([x["top1"] for x in wp]), "top5_fills_share_pctl": pctl([x["top5"] for x in wp]),
                            "share_wallets_top1_over_50pct": float(np.mean([x["top1"] > 0.5 for x in wp])),
                            "share_wallets_top5_over_80pct": float(np.mean([x["top5"] > 0.8 for x in wp]))}
    # ----- round trips on HYPE and SOL: hold time, scaling, win/loss size
    wset = {x["addr"] for x in winners}
    hold = {"winners": [], "losers": []}; nf = {"winners": [], "losers": []}
    pnls = {"winners": [], "losers": []}
    import profile as PR
    for w in L.wallets:
        r = L.recs[w.addr]
        pbt = {}
        for t, v in r["pnl"]:
            pbt[t] = pbt.get(t, 0.0) + v
        grp = "winners" if w.addr in wset else "losers"
        for x in PR.trips(r["asset"], pbt):
            if x.get("t0") and x.get("t1"):
                hold[grp].append((x["t1"] - x["t0"]) / MIN); nf[grp].append(x["n"]); pnls[grp].append(x["pnl"])
    out["hold_minutes"] = {g: pctl(v) for g, v in hold.items()}
    out["fills_per_trip"] = {g: {"median": float(np.median(v)) if v else None, "share_3plus": float(np.mean([n >= 3 for n in v])) if v else None} for g, v in nf.items()}
    def wl(p):
        p = np.array(p)
        if not len(p): return None
        win, los = p[p > 0], p[p <= 0]
        return {"n": int(len(p)), "win_rate": float((p > 0).mean()), "avg_win": float(win.mean()) if len(win) else None,
                "avg_loss": float(-los.mean()) if len(los) else None,
                "payoff": float(win.mean() / -los.mean()) if len(win) and len(los) and los.mean() < 0 else None,
                "median_trip_pnl": float(np.median(p))}
    out["trip_pnl"] = {g: wl(v) for g, v in pnls.items()}
    # ----- lag cost: what a wallet's opening fill earns from its own price vs after a copier's delay
    tops = {}
    ev = []
    for w in L.wallets:
        for t, coin, sz, px, st in L.recs[w.addr]["asset"]:
            if abs(st) < 1e-9 * max(1.0, abs(sz)) and t >= L.t_lo:    # opening from flat
                ev.append((t, w, coin, 1 if sz > 0 else -1, px))
    ev.sort(key=lambda e: e[0])
    horizons = {"15m": 15, "30m": 30, "1h": 60, "4h": 240}
    delays = {"0": 0, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
    acc = {d: {h: [] for h in horizons} for d in delays}
    n_top = 0
    for t, w, coin, d, px in ev:
        cov = [x for x in L.wallets if x.cover_start <= t - E.LOOKBACK_MS and x.cover_end >= t]
        if w not in cov:
            continue
        sc = sorted(((E.trailing_pnl(x, t), x.addr) for x in cov), reverse=True)
        k = max(1, int(round(E.TOP_FRAC * len(sc))))
        if w.addr not in {a for s, a in sc[:k] if s > 0}:
            continue
        m = L.mk[coin]
        def price_at(tm):
            i = bisect_right(m.t, tm - 1) - 1
            if i < 0 or i + 1 >= len(m.t): return None
            return float(m.c[i]) if m.t[i] + E.M15 <= tm else float(m.o[i])
        n_top += 1
        for dn, dm in delays.items():
            p0 = px if dm == 0 else price_at(t + dm * MIN)
            if p0 is None: continue
            for hn, hm in horizons.items():
                p1 = price_at(t + (dm + hm) * MIN)
                if p1 is None: continue
                acc[dn][hn].append(d * (p1 / p0 - 1))
    lag = {}
    for dn in delays:
        lag[dn] = {}
        for hn in horizons:
            a = np.array(acc[dn][hn])
            if len(a) < 20: continue
            lag[dn][hn] = {"n": int(len(a)), "mean_bps": float(a.mean() * 1e4), "hit": float((a > 0).mean()),
                           "ci_bps": [float(x * 1e4) for x in S.boot_ci_mean(a)], "t": S.tstat(a)}
    out["lag"] = {"events_from_top_wallets": n_top, "by_delay": lag,
                  "round_trip_cost_bps": {c: 2 * (E.TAKER_FEE + E.SLIP[c]) * 1e4 for c in E.SLIP}}
    (HERE / "why.json").write_text(json.dumps(out))
    print(json.dumps(out, indent=1)[:6000])


if __name__ == "__main__":
    main()
