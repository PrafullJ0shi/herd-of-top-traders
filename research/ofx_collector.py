"""Forward collector for the OFX test (docs/ofx-forward-prereg.md): taker buy and sell dollars per 15-minute bucket for HYPE and SOL from the public trades
websocket, with a coverage flag per bucket. Appends data/ofx_forward/flow.jsonl (one line per coin and closed bucket). Reconnects on any drop; a bucket is
covered only if the process was connected for all of it. It only collects: it computes no signal and shows no result.

  python -m research.ofx_collector
"""
from __future__ import annotations
import asyncio, json, time
from pathlib import Path
import websockets

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / "data/ofx_forward/flow.jsonl"; COINS = ("HYPE", "SOL"); B = 900_000; GRACE = 10_000
URL = "wss://api.hyperliquid.xyz/ws"


class State:
    def __init__(self) -> None:
        self.acc: dict[tuple[str, int], list] = {}; self.seen: dict[str, set] = {c: set() for c in COINS}; self.gaps: list[tuple[int, int]] = []; self.up_since: int | None = None
        self.start = int(time.time() * 1000); self.down_since: int | None = None; self.first = True; self.last_msg = self.start; self.written: set[tuple[str, int]] = set()
        if OUT.exists():
            for ln in OUT.read_text().splitlines():
                try: r = json.loads(ln); self.written.add((r["coin"], r["b"]))
                except Exception: pass                                                   # noqa: BLE001

    def covered(self, b: int) -> bool:
        s, e = b * B, (b + 1) * B
        return self.start <= s and not any(g0 < e and g1 > s for g0, g1 in self.gaps)

    def flush(self, now: int) -> None:
        cur = (now - GRACE) // B
        for b in sorted({k[1] for k in self.acc} | {x for x in range((self.start // B) + 1, cur)}):
            if b >= cur: continue
            for c in COINS:
                if (c, b) in self.written: continue
                tb, ts, n = self.acc.get((c, b), [0.0, 0.0, 0])
                with OUT.open("a") as f: f.write(json.dumps({"coin": c, "b": b, "tb": round(tb, 2), "ts": round(ts, 2), "n": n, "covered": self.covered(b)}) + "\n")
                self.written.add((c, b)); self.acc.pop((c, b), None)


async def run(st: State) -> None:
    while True:
        try:
            async with websockets.connect(URL, ping_interval=20, ping_timeout=20, max_size=2**24) as ws:
                for c in COINS: await ws.send(json.dumps({"method": "subscribe", "subscription": {"type": "trades", "coin": c}}))
                now = int(time.time() * 1000)
                if st.first: st.start = now; st.first = False                      # coverage begins at the first successful connection
                elif st.down_since is not None: st.gaps.append((st.down_since, now))
                st.down_since = None
                st.up_since = int(time.time() * 1000); st.last_msg = st.up_since
                while True:
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=300)); st.last_msg = int(time.time() * 1000)
                    if m.get("channel") != "trades": continue
                    for x in m["data"]:
                        c = x["coin"]
                        if c not in COINS or x["tid"] in st.seen[c]: continue
                        st.seen[c].add(x["tid"]); b = int(x["time"]) // B; a = st.acc.setdefault((c, b), [0.0, 0.0, 0]); d = float(x["px"]) * float(x["sz"])
                        a[0 if x["side"] == "B" else 1] += d; a[2] += 1
                    if len(st.seen["HYPE"]) > 400_000: st.seen["HYPE"] = set(list(st.seen["HYPE"])[-100_000:])
                    st.flush(int(time.time() * 1000))
        except Exception as e:                                                          # noqa: BLE001
            if not st.first and st.down_since is None: st.down_since = int(time.time() * 1000)
            print(time.strftime("%F %T"), "reconnect:", type(e).__name__, str(e)[:100], flush=True)
        await asyncio.sleep(3)


async def ticker(st: State) -> None:
    while True:
        await asyncio.sleep(30); st.flush(int(time.time() * 1000))


async def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True); st = State(); print("collector started", time.strftime("%F %T"), flush=True)
    await asyncio.gather(run(st), ticker(st))


if __name__ == "__main__":
    asyncio.run(main())
