"""Download everything the backtest needs from public Hyperliquid endpoints.

Writes to research/backtest/raw/ (git-ignored). Resumable: wallets already
fetched are skipped. Read-only; no keys.

    python research/backtest/fetch.py [--pool 400] [--days 30] [--seed 7]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.fills import compact_fills  # noqa: E402
from app.hl_client import HyperliquidClient  # noqa: E402

RAW = Path(__file__).resolve().parent / "raw"
DAY = 86_400_000


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def build_pool(rows, n, seed):
    """A seeded random draw from ACTIVE wallets, deliberately NOT ranked by PnL.

    Active = equity >= 10k, month turnover <= 100x (drops market-maker-like
    names), month volume >= 2M USD. Sign of PnL is ignored so losers are in.
    """
    keep = []
    for r in rows:
        eq = f(r.get("accountValue"))
        m = dict(r["windowPerformances"]).get("month") or {}
        vlm = f(m.get("vlm"))
        if eq < config.MIN_EQUITY or vlm < 2_000_000 or vlm / eq > config.MAX_TURNOVER:
            continue
        keep.append({"address": r["ethAddress"].lower(), "equity": eq, "month_pnl": f(m.get("pnl")), "month_vlm": vlm})
    keep.sort(key=lambda x: x["address"])
    random.Random(seed).shuffle(keep)
    return keep[:n], len(keep)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", type=int, default=400)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    RAW.mkdir(exist_ok=True)
    (RAW / "wallets").mkdir(exist_ok=True)
    now = int(time.time() * 1000)
    start = now - args.days * DAY
    async with HyperliquidClient() as c:
        meta_p = RAW / "market.json"
        if not meta_p.exists():
            ctxs = await c.meta_and_asset_ctxs()
            uni = {a["name"]: a for a in ctxs[0]["universe"]}
            market = {"fetched_ms": now, "start_ms": start, "assets": {}}
            for coin in config.ASSETS:
                candles = await c.candles(coin, "15m", now - 52 * DAY, now)
                funding = await c.funding_history(coin, start - 2 * DAY, now)
                market["assets"][coin] = {"max_leverage": uni[coin]["maxLeverage"], "candles_15m": candles, "funding": funding}
                print(coin, "candles", len(candles), "funding", len(funding), flush=True)
            meta_p.write_text(json.dumps(market))
        btc_p = RAW / "btc15m.json"          # BTC 15m candles, a market-regime feature for the research scripts
        if not btc_p.exists():
            btc_p.write_text(json.dumps(await c.candles("BTC", "15m", now - 52 * DAY, now)))
        pool_p = RAW / "pool.json"
        if pool_p.exists():
            pool = json.loads(pool_p.read_text())
        else:
            rows = await c.fetch_leaderboard()
            chosen, eligible = build_pool(rows, args.pool, args.seed)
            pool = {"fetched_ms": now, "start_ms": start, "seed": args.seed, "eligible": eligible, "wallets": chosen}
            pool_p.write_text(json.dumps(pool))
        print("pool", len(pool["wallets"]), "of", pool["eligible"], flush=True)
        start = pool["start_ms"]
        now = pool["fetched_ms"]
        sem = asyncio.Semaphore(4)
        done = 0

        async def one(w):
            nonlocal done
            p = RAW / "wallets" / f"{w['address']}.json"
            if p.exists():
                return
            async with sem:
                try:
                    fills, trunc = await c.fills_paged(w["address"], start, now)
                    st = await c.clearinghouse_state(w["address"])
                except Exception as exc:  # noqa: BLE001
                    print("fail", w["address"][:10], exc, flush=True)
                    return
            end_pos = {coin: 0.0 for coin in config.ASSETS}
            for item in st.get("assetPositions") or []:
                pos = item.get("position") or {}
                if pos.get("coin") in end_pos:
                    end_pos[pos["coin"]] = f(pos.get("szi"))
            comp = compact_fills(fills)
            rec = {**w, "n_fills": len(fills), "truncated": trunc,
                   "first_ms": fills[0]["time"] if fills else None,
                   "last_ms": fills[-1]["time"] if fills else None,
                   "end_position": end_pos, **comp}
            p.write_text(json.dumps(rec))
            done += 1
            if done % 10 == 0:
                print("wallets", done, time.strftime("%H:%M:%S"), flush=True)

        await asyncio.gather(*[one(w) for w in pool["wallets"]])
    print("done", flush=True)


asyncio.run(main())
