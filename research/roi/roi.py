"""Return-on-account numbers: who actually made 20-40%?  Leaderboard ROI (live) and per-trade return (backtest pool)."""
from __future__ import annotations
import asyncio, json, math, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research" / "why")); sys.path.insert(0, str(ROOT / "research" / "backtest"))
from app.hl_client import HyperliquidClient
from app import config
import profile as PR


def f(x):
    try: return float(x)
    except Exception: return 0.0


async def leaderboard():
    async with HyperliquidClient() as c:
        return await c.fetch_leaderboard()


def share(xs, thr):
    return int(sum(1 for x in xs if x >= thr))


def main():
    rows = asyncio.run(leaderboard())
    cohort = json.loads((ROOT / "data" / "cohort.json").read_text())
    top_addr = [t["address"] for t in cohort["traders"]]
    by = {str(r.get("ethAddress")).lower(): r for r in rows}
    def perf(r, w):
        p = dict(r.get("windowPerformances") or []).get(w) or {}
        return f(p.get("pnl")), f(p.get("roi")), f(p.get("vlm"))
    # all wallets with equity >= 10k and a profitable month
    elig = []
    for r in rows:
        eq = f(r.get("accountValue"))
        if eq < config.MIN_EQUITY: continue
        pnl, roi, vlm = perf(r, "month")
        wpnl, wroi, wvlm = perf(r, "week")
        if pnl <= 0: continue
        elig.append({"a": str(r["ethAddress"]).lower(), "eq": eq, "pnl": pnl, "roi": roi, "vlm": vlm, "wroi": wroi, "wpnl": wpnl, "turn": vlm / eq})
    top_pnl = [by[a] for a in top_addr if a in by]
    top_roi_m = [perf(r, "month")[1] for r in top_pnl]
    top_roi_w = [perf(r, "week")[1] for r in top_pnl]
    pct = lambda xs, qs=(10, 25, 50, 75, 90): [float(np.percentile(xs, q)) for q in qs] if len(xs) else None
    elig_ok = [e for e in elig if e["turn"] <= config.MAX_TURNOVER]
    roi_rank = sorted(elig_ok, key=lambda e: -e["roi"])
    out = {"leaderboard_rows": len(rows), "equity_min": config.MIN_EQUITY,
           "pnl_cohort": {"n": len(top_pnl), "month_roi_pctl": pct(top_roi_m), "week_roi_pctl": pct(top_roi_w),
                          "n_month_roi_ge": {str(t): share(top_roi_m, t) for t in (0.1, 0.2, 0.3, 0.4, 1.0)},
                          "median_equity": float(np.median([f(r.get("accountValue")) for r in top_pnl]))},
           "eligible_profitable_equity_ge_10k": len(elig), "eligible_turnover_ok": len(elig_ok),
           "all_eligible": {"month_roi_pctl": pct([e["roi"] for e in elig_ok]),
                            "n_month_roi_ge": {str(t): share([e["roi"] for e in elig_ok], t) for t in (0.1, 0.2, 0.3, 0.4, 1.0)}},
           "roi_cohort_top500": {"month_roi_pctl": pct([e["roi"] for e in roi_rank[:500]]),
                                 "week_roi_pctl": pct([e["wroi"] for e in roi_rank[:500]]),
                                 "equity_pctl": pct([e["eq"] for e in roi_rank[:500]]),
                                 "month_pnl_pctl": pct([e["pnl"] for e in roi_rank[:500]]),
                                 "overlap_with_pnl_cohort": len(set(e["a"] for e in roi_rank[:500]) & set(top_addr))}}
    # per-trade return in the backtest pool (fills): on entry notional, on a 10x margin, on account value
    wallets = []
    for p in sorted((ROOT / "research" / "backtest" / "raw" / "wallets").glob("*.json")):
        r = json.loads(p.read_text())
        if not r["n_fills"]: continue
        pbt = {}
        for t, v in r["pnl"]: pbt[t] = pbt.get(t, 0.0) + v
        tr = [x for x in PR.trips(r["asset"], pbt) if x.get("t0") and x.get("t1") and x.get("notional0", 0) > 0]
        if len(tr) < 5: continue
        ron = np.array([x["pnl"] / x["notional0"] for x in tr])             # return on the opening notional
        eq = max(1.0, float(r["equity"]))
        roe = np.array([x["pnl"] / eq for x in tr])                          # return on account value
        tot_pnl = sum(v for _, v in r["pnl"])
        wallets.append({"n": len(tr), "med_notional": float(np.median(ron)), "med_margin10": float(np.median(ron) * 10),
                        "med_equity": float(np.median(roe)), "win": float((ron > 0).mean()), "period_roe": float(tot_pnl / eq), "eq": eq,
                        "best_margin10": float(np.max(ron) * 10)})
    W = wallets
    out["pool_trades"] = {"wallets_with_5plus_trips": len(W),
        "median_trip_return_on_notional_pctl": pct([w["med_notional"] for w in W]),
        "median_trip_return_on_10x_margin_pctl": pct([w["med_margin10"] for w in W]),
        "median_trip_return_on_account_pctl": pct([w["med_equity"] for w in W]),
        "wallets_median_margin10_ge": {str(t): share([w["med_margin10"] for w in W], t) for t in (0.0, 0.05, 0.1, 0.2, 0.3, 0.4)},
        "wallets_median_account_ge_1pct": share([w["med_equity"] for w in W], 0.01),
        "wallets_period_return_on_account_ge": {str(t): share([w["period_roe"] for w in W], t) for t in (0.1, 0.2, 0.3, 0.4)},
        "wallets_any_trip_margin10_ge_20pct": share([w["best_margin10"] for w in W], 0.2),
        "winner_median_margin10_ge_20pct": None,
        "note": "return on 10x margin = 10 x (trip PnL / opening notional); fills carry no leverage, so 10x is an assumption; the wallet's own leverage is unknown"}
    (HERE / "roi.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
