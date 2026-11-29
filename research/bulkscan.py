"""Bulk path: score every leaderboard wallet at once, with no per-wallet API call.
Hyperliquid's fill archives (s3://hl-mainnet-node-data, s3://hyperliquid-archive) are Requester Pays and refuse anonymous reads, so the only bulk public data is the
leaderboard file (stats-data.hyperliquid.xyz/Mainnet/leaderboard): per wallet account value and, for day, week, month and all time, PnL, ROI and volume.
From those columns this computes, vectorised over all ~47,000 wallets in one pass: turnover, edge per dollar traded, wash and market-maker economics, cross-window
consistency and a priority score.  The priority score orders the fill-level queue in research.fastscan (it never rejects anyone).  With --evaluate it also reports how well
the priority separates wallets that pass the scored model, using the wallets whose fills are already cached.
Run: .venv/bin/python -m research.bulkscan [--evaluate] [--write-db]"""
import json, sqlite3, sys, time
from pathlib import Path
import httpx, numpy as np
ROOT = Path(__file__).resolve().parents[1]; U = ROOT / "data/universe"
URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
S3 = ["https://hl-mainnet-node-data.s3.amazonaws.com/?list-type=2&prefix=node_fills_by_block/&max-keys=1", "https://hyperliquid-archive.s3.amazonaws.com/?list-type=2&max-keys=1"]


def probe_s3():
    out = {}
    for u in S3:
        try:
            r = httpx.get(u, timeout=20); out[u.split("/?")[0].replace("https://", "")] = r.status_code
        except Exception as e:  # noqa: BLE001
            out[u] = str(e)
    return out


def load():
    t0 = time.time(); rows = httpx.get(URL, timeout=120).json()["leaderboardRows"]; t_dl = time.time() - t0
    t1 = time.time(); n = len(rows); addr = [r["ethAddress"].lower() for r in rows]
    eq = np.array([float(r["accountValue"]) for r in rows])
    W = {w: np.zeros((n, 3)) for w in ("day", "week", "month", "allTime")}
    for i, r in enumerate(rows):
        for k, v in r["windowPerformances"]:
            if k in W: W[k][i] = (float(v["pnl"]), float(v["roi"]), float(v["vlm"]))
    return addr, eq, W, t_dl, time.time() - t1


def features(eq, W):
    pm, rm, vm = W["month"].T; pw, rw, vw = W["week"].T; pa, ra, va = W["allTime"].T; pd_, _, vd = W["day"].T
    with np.errstate(divide="ignore", invalid="ignore"):
        turn = np.where(eq > 0, vm / eq, np.inf)                       # monthly volume over equity
        edge = np.where(vm > 0, pm / vm * 1e4, 0.0)                    # month PnL per dollar traded, in basis points
        consistent = ((pm > 0).astype(int) + (pw > 0) + (pa > 0)).astype(float)   # how many of month, week, all-time are green
        recent_share = np.where(pa > 0, np.clip(pm / pa, -5, 5), 0.0)  # share of all-time profit made this month: near 1 = new or one-off
    wash = (turn > 30) & (edge < 1.0)
    mm_econ = (turn > 100) | ((turn > 30) & (edge < 3.0))             # volume and edge like a market maker (profit per dollar tiny at huge turnover)
    pool = (eq >= 2000) & (pm > 0) & (turn <= 100)                     # the census basic screen
    # priority (orders the fill-level queue only, never rejects). Chosen on the ~2,000 wallets whose fills are already screened: of the cheap columns, turnover
    # (an active account has enough trades to be judged) separated passers best (AUC 0.67) and a high month ROI separated them the wrong way (0.37), so ROI is not used.
    prio = np.log10(1.0 + np.clip(np.nan_to_num(turn, posinf=0.0), 0, 100)) * np.where(wash, 0.3, 1.0) * np.where(pool, 1.0, 0.0)
    return {"turnover": turn, "edge_bps": edge, "consistent": consistent, "recent_share": recent_share, "wash": wash, "mm_econ": mm_econ, "pool": pool, "prio": prio}


def evaluate(addr, F):
    sys.path.insert(0, str(ROOT))
    from research.audit import model as M
    qc, pc = {}, {}
    for d in ("census_work", "census_work_extra"):
        qc.update(json.load(open(ROOT / f"data/{d}/quality.json"))); pc.update(json.load(open(ROOT / f"data/{d}/portfolio.json")))
    sq = U / "state/quality.json"
    if sq.exists(): qc.update(json.load(open(sq)))
    idx = {a: i for i, a in enumerate(addr)}; y, p, feats = [], [], {k: [] for k in ("prio", "roi_month_like", "consistent")}
    for a, c in qc.items():
        if a not in idx or not F["pool"][idx[a]]: continue
        m = M.judge(c["stats"], c.get("maker"), c.get("human"), (pc.get(a) or {}).get("flow"), None, (pc.get(a) or {}).get("pnl"))
        y.append(int(m["ok"])); p.append(F["prio"][idx[a]]); feats["consistent"].append(F["consistent"][idx[a]])
    y, p = np.array(y), np.array(p, float); pos, neg = p[y == 1], p[y == 0]
    auc = float(np.mean([(a > b) + 0.5 * (a == b) for a in pos[:600] for b in neg[:600]])) if len(pos) and len(neg) else None
    top = np.argsort(-p)[: max(1, len(p) // 4)]
    return {"n_with_fills": int(len(y)), "pass_rate": float(y.mean()), "auc_priority": auc, "pass_rate_in_top_quartile_by_priority": float(y[top].mean()), "pass_rate_in_bottom_three_quartiles": float(np.delete(y, top).mean())}


def main():
    T0 = time.time(); s3 = probe_s3(); addr, eq, W, t_dl, t_parse = load(); t2 = time.time(); F = features(eq, W); t_feat = time.time() - t2
    out = {"updated_unix": time.time(), "s3_archive_probe_http": s3, "wallets": len(addr), "seconds_download": round(t_dl, 2), "seconds_parse": round(t_parse, 2), "seconds_features": round(t_feat, 3),
           "seconds_total": round(time.time() - T0, 2), "pool": int(F["pool"].sum()), "wash": int(F["wash"].sum()), "market_maker_economics": int(F["mm_econ"].sum()),
           "month_green": int((W["month"][:, 0] > 0).sum()), "consistent_3_of_3": int((F["consistent"] == 3).sum()), "api_calls": 0}
    if "--evaluate" in sys.argv: out["evaluation"] = evaluate(addr, F)
    if "--write-db" in sys.argv:
        c = sqlite3.connect(U / "fastscan.sqlite")
        try: c.execute("alter table wallets add column prio real")
        except sqlite3.OperationalError: pass
        c.executemany("update wallets set prio=? where address=?", [(float(p), a) for a, p in zip(addr, F["prio"])]); c.commit(); out["db_rows_updated"] = len(addr)
        out["seconds_total"] = round(time.time() - T0, 2)
    (U / "bulkscan.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
