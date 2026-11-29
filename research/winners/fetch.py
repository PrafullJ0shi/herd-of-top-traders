"""Fetch up to 10,000 recent fills (userFillsByTime, newest pages) for every verified real trader in data/census_all.json,
plus the candle and funding history they need. Raw files go to research/winners/raw (not committed).
Run: .venv/bin/python -m research.winners.fetch"""
import asyncio, json, time
from pathlib import Path
from app import config
from app.hl_client import HyperliquidClient
from app.rate_limit import WeightBucket
ROOT = config.ROOT; RAW = ROOT / "research/winners/raw"


async def main():
    RAW.mkdir(parents=True, exist_ok=True)
    top = json.loads((ROOT / "data/census_all.json").read_text())["top"]
    async with HyperliquidClient() as c:
        c.bucket = WeightBucket(capacity=300, refill_per_minute=300)
        rows = await c.fetch_leaderboard()
        by = {}
        for r in rows:
            a = r["ethAddress"].lower(); by.setdefault(a[:6] + "…" + a[-4:], []).append(a)
        now = int(time.time() * 1000); start = now - 120 * 86_400_000
        for t in top:
            full = by.get(t["a"], [])
            if len(full) != 1:
                continue
            f = RAW / f"{full[0]}.json"
            if f.exists() and time.time() - f.stat().st_mtime < 6 * 3600:
                continue
            fills, trunc = await c.fills_paged(full[0], start, now, max_pages=5)
            f.write_text(json.dumps({"address": full[0], "short": t["a"], "roi": t["roi"], "source": t["source"], "truncated": bool(trunc), "fills": fills}))
            print(t["a"], len(fills), "truncated" if trunc else "")

asyncio.run(main())
