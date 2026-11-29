"""Forward check of the picked wallets on live data after the public fill files end.

The scored model picks wallets on 19 Oct - 17 Nov (public fill files). This pulls each picked wallet's real fills
for 18 Nov - now from the Hyperliquid portfolio history (account PnL incl. funding; one 20-weight call per wallet, not used for the pick), and compares them with a control group:
wallets with a positive 30-day result that the model rejected. Return = PnL change since 18 Nov / account value at that time (deposits and withdrawals are not in the PnL history). No limit-order rule.
Writes data/universe/recheck.json. Resumable: finished wallets are kept in recheck_rows.json.
"""
from __future__ import annotations
import asyncio, datetime as dt, json, random, sqlite3, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from app.hl_client import HyperliquidClient
from app.rate_limit import WeightBucket

U = ROOT / "data/universe"; ROWS = U / "recheck_rows.json"
START = int(dt.datetime(2026, 11, 18, tzinfo=dt.timezone.utc).timestamp() * 1000)
PER_MIN = 450; CONTROL = 250


def groups(c):
    g = {}
    for a, s, eq in c.execute("select address,status,equity from wallets where status in ('real_human','probable')"):
        g[a] = (s, eq)
    rnd = random.Random(7)
    ctl = [(a, eq) for a, eq in c.execute("select address,equity from wallets where status='C_fail' and pnl30d>0 and equity>0")]
    rnd.shuffle(ctl)
    for a, eq in ctl[:CONTROL]:
        g[a] = ("control", eq)
    return g


async def run() -> None:
    c = sqlite3.connect(U / "fastscan.sqlite"); g = groups(c)
    rows = json.loads(ROWS.read_text()) if ROWS.exists() else {}
    todo = [a for a in g if a not in rows]
    print("todo", len(todo), "of", len(g), flush=True)
    async with HyperliquidClient() as cl:
        cl.bucket = WeightBucket(capacity=PER_MIN, refill_per_minute=PER_MIN)
        for i in range(0, len(todo), 20):
            now = int(time.time() * 1000)
            async def one(a):
                try:
                    body = next((x[1] for x in await cl.portfolio(a) if x[0] == "perpMonth"), {})
                except Exception:  # noqa: BLE001
                    return a, None
                ph = [(int(x[0]), float(x[1])) for x in body.get("pnlHistory") or []]; av = [(int(x[0]), float(x[1])) for x in body.get("accountValueHistory") or []]
                if len(ph) < 2 or not av:
                    return a, {"group": g[a][0], "equity": 0, "net": 0.0, "n": 0, "days": 0, "vol": 0, "truncated": False}
                p0 = [v for ts, v in ph if ts <= START]; i0 = len(p0) - 1 if p0 else 0
                p_start, ts0 = (p0[-1], [ts for ts, v in ph if ts <= START][-1]) if p0 else ph[0][::-1][::-1]
                if not p0: ts0, p_start = ph[0]
                a0 = [v for ts, v in av if ts <= ts0]; eq0 = a0[-1] if a0 else av[0][1]
                net = ph[-1][1] - p_start
                return a, {"group": g[a][0], "equity": eq0, "net": net, "n": 1, "days": round((ph[-1][0] - ts0) / 86400000, 1), "vol": 0, "truncated": False}
            for a, r in await asyncio.gather(*[one(a) for a in todo[i:i + 20]]):
                if r: rows[a] = r
            ROWS.write_text(json.dumps(rows)); print(len(rows), flush=True)


def summarize() -> dict:
    rows = json.loads(ROWS.read_text()); out = {"window": "18 Nov 2026 00:00 UTC to run time", "groups": {}}
    ret = {}
    for grp in ("real_human", "probable", "control"):
        r = [v for v in rows.values() if v["group"] == grp]
        act = [v for v in r if v["n"] > 0]
        x = np.array([v["net"] / v["equity"] for v in act if v["equity"] > 0]) if act else np.array([])
        ret[grp] = x
        out["groups"][grp] = {"wallets": len(r), "traded": len(act), "positive": sum(v["net"] > 0 for v in act),
                              "share_positive": round(sum(v["net"] > 0 for v in act) / max(len(act), 1), 3),
                              "median_return_on_equity": round(float(np.median(x)), 4) if len(x) else None,
                              "mean_return_on_equity_trim5": round(float(np.mean(np.sort(x)[int(len(x) * .05):max(int(len(x) * .95), 1)])), 4) if len(x) else None,
                              "total_net_usd": round(sum(v["net"] for v in act)), "truncated": sum(v["truncated"] for v in act)}
    picked = np.concatenate([ret["real_human"], ret["probable"]]); ctl = ret["control"]
    if len(picked) and len(ctl):
        obs = np.median(picked) - np.median(ctl); pool = np.concatenate([picked, ctl]); rng = np.random.default_rng(1); cnt = 0
        for _ in range(5000):
            rng.shuffle(pool); cnt += (np.median(pool[:len(picked)]) - np.median(pool[len(picked):])) >= obs
        out["picked_vs_control"] = {"median_diff": round(float(obs), 4), "permutation_p": round((cnt + 1) / 5001, 4), "n_picked": len(picked), "n_control": len(ctl)}
    out["updated_unix"] = time.time()
    (U / "recheck.json").write_text(json.dumps(out, indent=1)); return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "summary": print(json.dumps(summarize(), indent=1))
    else: asyncio.run(run()); print(json.dumps(summarize(), indent=1))
