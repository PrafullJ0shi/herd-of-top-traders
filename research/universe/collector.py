"""Background collector: every wallet that appears in a public Hyperliquid trade (websocket `trades`, which carries both users).
Append-only file data/universe/trades_addrs.txt (one new address per line, reloaded on start, so it resumes). Counts in data/universe/collector.json.
Run: setsid nohup .venv/bin/python -m research.universe.collector >> /tmp/collector.log 2>&1 &"""
import asyncio, json, time
from pathlib import Path
import httpx, websockets

ROOT = Path(__file__).resolve().parents[2]; U = ROOT / "data/universe"
OUT = U / "trades_addrs.txt"; META = U / "collector.json"; WS = "wss://api.hyperliquid.xyz/ws"


async def coins():
    async with httpx.AsyncClient(timeout=30) as c:
        return [a["name"] for a in (await c.post("https://api.hyperliquid.xyz/info", json={"type": "meta"})).json()["universe"] if not a.get("isDelisted")]


async def spot_coins(limit: int = 0):
    """Spot pairs are off (limit 0): the busiest ones print hundreds of bot trades a second and the server drops the socket. Raise the limit to include the most active ones."""
    async with httpx.AsyncClient(timeout=30) as c:
        m = (await c.post("https://api.hyperliquid.xyz/info", json={"type": "spotMetaAndAssetCtxs"})).json()
    rows = sorted(zip(m[0]["universe"], m[1]), key=lambda x: -float(x[1].get("dayNtlVlm") or 0))[:limit]
    return ["@%d" % u["index"] for u, _ in rows]


EXPL = U / "explorer_addrs.txt"; WS_X = "wss://rpc.hyperliquid.xyz/ws"


async def explorer():
    """Every account that submits any transaction (orders, transfers, cancels) - includes wallets that never got a fill. Same append-only, resumable file pattern."""
    seen = set(EXPL.read_text().split()) if EXPL.exists() else set()
    f = EXPL.open("a"); last = 0.0; txs = 0
    while True:
        try:
            async with websockets.connect(WS_X, ping_interval=20, max_size=2**24) as ws:
                await ws.send(json.dumps({"method": "subscribe", "subscription": {"type": "explorerTxs"}}))
                async for raw in ws:
                    m = json.loads(raw)
                    if not isinstance(m, list):
                        continue
                    for t in m:
                        txs += 1; u = (t.get("user") or "").lower()
                        if u.startswith("0x") and len(u) == 42 and u not in seen:
                            seen.add(u); f.write(u + "\n")
                    if time.time() - last > 30:
                        f.flush(); last = time.time()
                        (U / "explorer.json").write_text(json.dumps({"updated_unix": time.time(), "addresses": len(seen), "txs_seen_this_run": txs}))
        except Exception as exc:  # noqa: BLE001
            print("explorer reconnect:", repr(exc)[:150], flush=True); await asyncio.sleep(5)


async def run():
    asyncio.create_task(explorer())
    U.mkdir(parents=True, exist_ok=True)
    seen = set(OUT.read_text().split()) if OUT.exists() else set()
    started = time.time(); first_count = len(seen); trades = 0; last_flush = 0.0
    f = OUT.open("a")
    while True:
        try:
            cl = await coins()
            try: cl += await spot_coins()
            except Exception: pass
            async with websockets.connect(WS, ping_interval=20, max_size=2**24) as ws:
                for c in cl:
                    await ws.send(json.dumps({"method": "subscribe", "subscription": {"type": "trades", "coin": c}}))
                async for raw in ws:
                    m = json.loads(raw)
                    if m.get("channel") != "trades":
                        continue
                    for t in m["data"]:
                        trades += 1
                        for u in t.get("users") or []:
                            u = u.lower()
                            if u not in seen:
                                seen.add(u); f.write(u + "\n")
                    if time.time() - last_flush > 30:
                        f.flush(); last_flush = time.time()
                        META.write_text(json.dumps({"updated_unix": time.time(), "addresses": len(seen), "new_this_run": len(seen) - first_count, "trades_seen_this_run": trades, "run_started_unix": started, "coins": len(cl)}))
        except Exception as exc:  # noqa: BLE001
            print("reconnect:", repr(exc)[:150], flush=True); await asyncio.sleep(5)

asyncio.run(run())
