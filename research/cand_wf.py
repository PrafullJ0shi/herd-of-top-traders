"""Test 1 of docs/backtest-candidates-prereg.md: HYPE 1h and SOL 1d with the Backtest-tab engine on the 335-day point-in-time walk-forward herd. Run once.

  python -m research.cand_wf
"""
from __future__ import annotations
import json, math, random, sys, time
from pathlib import Path
import duckdb, numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import research.backtest.engine as E
from research import wf_run as W

CANDS = [("HYPE", "1h"), ("SOL", "1d")]; RUNS = 2000; SEED = 1234; ALPHA = 0.05 / 8; MAXLEV = {"HYPE": 10.0, "SOL": 20.0}


def herd_pv(P: np.ndarray, M: dict) -> dict:
    D = P.shape[0]; out = {}
    for ci, c in enumerate(W.COINS):
        b0 = M[c]["b0"]; cl = np.array([x["c"] for x in M[c]["c15"]]); p = np.full(D * 96, np.nan); nv = np.zeros(D * 96, int)
        for di in range(D):
            day = W.dn(W.DAY0) + di; ks = np.arange(0, 96); pr = cl[np.clip(day * 96 + ks - 1 - b0, 0, len(cl) - 1)]       # price at the close before each grid time
            pos = P[di, ci, :, 3:3 + 96].astype(np.float64); pos = np.where(np.abs(pos) * pr[None, :] < W.DUST, np.where(np.isnan(pos), np.nan, 0.0), pos)
            hold = ~np.isnan(pos) & (pos != 0); n = hold.sum(0); lg = (pos > 0).sum(0)
            p[di * 96:(di + 1) * 96] = np.where(n > 0, lg / np.maximum(n, 1), np.nan); nv[di * 96:(di + 1) * 96] = n
        out[c] = {"p": p, "nv": nv}
    return out


def market(M: dict) -> dict:
    mk = {}
    for c in W.COINS:
        x = M[c]["c15"]; f = np.array(M[c]["fund"])
        mk[c] = E.Market(coin=c, t=np.array([r["t"] for r in x], np.int64), o=np.array([r["o"] for r in x]), h=np.array([r["h"] for r in x]), l=np.array([r["l"] for r in x]),
                         c=np.array([r["c"] for r in x]), max_lev=MAXLEV[c], f_t=f[:, 0].astype(np.int64), f_r=f[:, 1])
    return mk


def compound(trs) -> float:
    return float(np.prod([1 + t.ret for t in trs]) - 1) if trs else 0.0


def main() -> None:
    out_f = ROOT / "data/cand_wf.json"
    if out_f.exists(): sys.exit("Already run once; not rerunning.")
    t0 = time.time(); con = duckdb.connect(str(W.W / "wf.duckdb")); con.execute("set memory_limit='7GB'"); con.execute("set threads=6")
    W.build_herds(con); P, PE = W.positions(con); M = W.market(con); con.close(); mk = market(M); hs = herd_pv(P, M)
    d0 = W.dn(W.DAY0); D = P.shape[0]; grid = (d0 * 96 + np.arange(D * 96)) * 900_000; t_lo = int(grid[0]); t_hi = int(grid[-1]) + 900_000; span = (t_hi - t_lo) / E.DAY
    res = {}
    for coin, tf in CANDS:
        m = mk[coin]; bars, A, d = E.decision_list(m, tf, hs[coin]["p"], hs[coin]["nv"], grid, t_lo, t_hi, E.CAP_P_LONG, E.CAP_P_SHORT)
        tr = E.run_strategy(m, tf, bars, A, d, "single", daily_cap=E.DAILY_CAP); st = E.stats_from_trades(tr, span)
        cut1, cut2 = t_lo + 111 * E.DAY, t_lo + 223 * E.DAY; thirds = [compound([t for t in tr if a <= t.t_in < b]) for a, b in ((t_lo, cut1), (cut1, cut2), (cut2, t_hi + 1))]
        rng = random.Random(SEED); rr = np.array([E.stats_from_trades(E.run_strategy(m, tf, bars, A, d, "single", mode="random", rng=rng, daily_cap=E.DAILY_CAP), span)["total_return"] for _ in range(RUNS)])
        p = float(((rr >= st["total_return"]).sum() + 1) / (RUNS + 1)); base = {mo: E.stats_from_trades(E.run_strategy(m, tf, bars, A, d, "single", mode=mo, daily_cap=E.DAILY_CAP), span) for mo in ("fade", "always_long", "always_short")}
        sig = np.array([s for _, _, s in d]); crit = {"trades_ge_30": st["n"] >= 30, "return_positive": st["total_return"] > 0, "latest_third_positive": thirds[2] > 0, "random_direction_p_lt_0.00625": p < ALPHA}
        res[f"{coin} {tf}"] = {"trades": st["n"], "win_rate": st["win_rate"], "payoff": st["payoff"], "total_return": st["total_return"], "final_usd": 100 * (1 + st["total_return"]), "max_dd": st["max_dd"], "liquidations": st["liquidations"],
                               "thirds_return": thirds, "random_median_return": float(np.median(rr)), "random_p95_return": float(np.percentile(rr, 95)), "random_direction_p": p, "decisions": len(d), "decisions_with_signal": int((sig != 0).sum()),
                               "baselines": {k: {"trades": v["n"], "total_return": v["total_return"]} for k, v in base.items()}, "criteria": crit, "passed": all(crit.values())}
        print(coin, tf, json.dumps(res[f"{coin} {tf}"]), flush=True)
    out = {"label": "paper / untested, not advice", "prereg": "docs/backtest-candidates-prereg.md", "period": [W.DAY0.isoformat(), W.DAY1.isoformat()], "days": D, "random_runs": RUNS, "alpha": ALPHA, "candidates": res,
           "verdict": "A candidate passes the walk-forward rule." if any(r["passed"] for r in res.values()) else "Neither candidate passes the preregistered walk-forward rule.", "seconds": round(time.time() - t0, 1), "built_at_unix": time.time()}
    out_f.write_text(json.dumps(out, indent=1)); (ROOT / "site/data/cand_wf.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
