"""Fill-level statistics for the public-wallet list (data/kols.json): the latest 2,000 fills per wallet (userFills), judged over the 30 days that
end at the wallet's last fill, so wallets that went quiet can still be profiled.  Output data/audit/kol_stats.json (same schema as the quality cache).
Run: .venv/bin/python -m research.audit.kol_screen"""
import asyncio, json, time
from pathlib import Path
import httpx, numpy as np
from app import quality as Q
ROOT = Path(__file__).resolve().parents[2]; URL = "https://api.hyperliquid.xyz/info"; DAY = 86_400_000


async def main():
    K = json.load(open(ROOT / "data/kols.json"))["entries"]; op = ROOT / "data/audit/kol_stats.json"; out = json.load(open(op)) if op.exists() else {}
    async with httpx.AsyncClient(timeout=30) as c:
        for k in K:
            a = k["address"]
            if a in out and out[a].get("n"): continue
            for att in range(4):
                r = await c.post(URL, json={"type": "userFills", "user": a, "aggregateByTime": True})
                if r.status_code == 200: break
                await asyncio.sleep(5 * (att + 1))
            fills = sorted(r.json(), key=lambda f: f["time"]) if r.status_code == 200 else []
            if not fills: out[a] = {"handle": k["handle"], "n": 0}; print(k["handle"], "no fills"); await asyncio.sleep(3); continue
            t = np.array([int(f["time"]) for f in fills]); v = np.array([float(f["closedPnl"]) - float(f["fee"]) for f in fills]); end = int(t[-1]); span = min(30 * DAY, max(end - int(t[0]), 3_600_000))
            st = Q.window_stats(t, v, end, span); crossed = [f["crossed"] for f in fills if f.get("crossed") is not None]
            maker = 1 - sum(1 for x in crossed if x) / len(crossed) if crossed else None
            out[a] = {"handle": k["handle"], "kind": k["kind"], "stats": st, "maker": maker, "n": len(fills), "human": Q.human_stats(t, [str(f["sz"]) for f in fills], [str(f["coin"]) for f in fills], [str(f["side"]) for f in fills]),
                      "last_fill_unix": end // 1000, "span_days": span / DAY, "truncated_2000": len(fills) >= 2000}
            print(k["handle"], len(fills), round(st["fills_per_day"], 1), "maker", None if maker is None else round(maker, 2), "gain", round(st["total"]))
            await asyncio.sleep(3)
    json.dump(out, open(ROOT / "data/audit/kol_stats.json", "w"), indent=1)


asyncio.run(main())
