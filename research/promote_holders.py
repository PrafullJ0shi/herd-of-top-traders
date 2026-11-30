"""Find verified (real_human) wallets that currently hold HYPE or SOL but are missing from the
live tracked set (data/fastbt_cache/fresh.json), and fetch their recent HYPE/SOL fills so
research.signals_now will include them on the next refresh.

Does not write to the fastscan database. Public data only. Rate-limited.
Run: .venv/bin/python -m research.promote_holders
"""
from __future__ import annotations
import asyncio, json, sqlite3, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.hl_client import HyperliquidClient
from app.rate_limit import WeightBucket
from app import sweep as S
from research.fastbt import fetch_fresh, CACHE, COINS, H1

IST = timezone(timedelta(hours=5, minutes=30))
DUST = 100.0
OUT = ROOT / "data/promote_holders.json"


async def positions(addrs, per_min=200):
    marks = {}
    pos = {}
    async with HyperliquidClient() as cl:
        cl.bucket = WeightBucket(capacity=per_min, refill_per_minute=per_min)
        ctx = await cl.meta_and_asset_ctxs()
        uni = [a["name"] for a in ctx[0]["universe"]]
        marks = {k: float(ctx[1][uni.index(k)].get("markPx")) for k in COINS}
        for i in range(0, len(addrs), 40):
            batch = addrs[i:i + 40]
            async def one(a):
                try:
                    return a, S.extract(await cl.clearinghouse_state(a))["pos"]
                except Exception:  # noqa: BLE001
                    return a, None
            for a, p in await asyncio.gather(*[one(a) for a in batch]):
                if p is None:
                    continue
                pos[a] = {c: (p[c]["szi"] * marks[c] if c in p else 0.0) for c in COINS}
            print("positions", min(i + 40, len(addrs)), "/", len(addrs), flush=True)
    return pos, marks


def main():
    c = sqlite3.connect(f"file:{ROOT / 'data/universe/fastscan.sqlite'}?mode=ro", uri=True)
    v2 = [r[0] for r in c.execute("select address from wallets where status='real_human'")]
    fresh_p = CACHE / "fresh.json"
    fresh = json.loads(fresh_p.read_text()) if fresh_p.exists() else {}
    missing = [a for a in v2 if a not in fresh]
    print("verified", len(v2), "already in fresh", len(v2) - len(missing), "missing", len(missing), flush=True)
    pos, marks = asyncio.run(positions(missing))
    holders = [a for a, p in pos.items() if any(abs(p[c]) >= DUST for c in COINS)]
    print("missing verified who hold HYPE or SOL now (>= $100)", len(holders), flush=True)
    if holders:
        # public fill files end 17 Nov 2026
        hf_end = int(datetime(2026, 11, 17, tzinfo=timezone.utc).timestamp() * 1000)
        asyncio.run(fetch_fresh(holders, hf_end, per_min=200))
    fresh2 = json.loads(fresh_p.read_text()) if fresh_p.exists() else {}
    now_ist = datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)")
    out = {
        "updated_ist": now_ist,
        "updated_unix": time.time(),
        "verified_total": len(v2),
        "already_tracked": len(v2) - len(missing),
        "checked_missing": len(missing),
        "missing_with_state": len(pos),
        "holders_added": len(holders),
        "tracked_after": sum(1 for a in v2 if a in fresh2),
        "marks": marks,
        "holders": [
            {"address": a, "HYPE": round(pos[a]["HYPE"], 2), "SOL": round(pos[a]["SOL"], 2)}
            for a in holders
        ],
        "note": "These wallets already passed the strict human checks. They were missing from the live tracked set because they had no HYPE/SOL fills in the public 19 Oct–17 Nov window (or no fresh-fill cache). Public data only.",
    }
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in out if k != "holders"}, indent=1), flush=True)


if __name__ == "__main__":
    main()
