"""Forward collector for docs/feat-forward-prereg.md: order-book depth, asset context (open interest, funding, premium) and wallet-tagged trade flow for HYPE and SOL
from the public websocket. It only collects; it computes no signal and shows no result.

  data/feat_forward/snap.jsonl   once a minute per coin: t, mid, bid_usd, ask_usd (depth within 0.3% of mid, book subscribed with 3 significant figures), oi, funding, premium, mark, oracle
  data/feat_forward/flow.jsonl   per closed 15-minute bucket and coin: bucket b, verified buy and sell dollars (vb, vs), persistent (pb, ps), distinct wallets (nv, np), set sizes (sv, sp), covered

  python -m research.feat_collector
"""
from __future__ import annotations
import asyncio, json, sys, time
from pathlib import Path
import websockets
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
OUT = ROOT / "data/feat_forward"; COINS = ("HYPE", "SOL"); B = 900_000; GRACE = 10_000; URL = "wss://api.hyperliquid.xyz/ws"; BAND = 0.003


def load_sets() -> tuple[set[str], set[str]]:
    from research.signals_now import tracked
    ver, pers = tracked()
    return {a.lower() for a in ver}, {a.lower() for a in pers}


class State:
    def __init__(self) -> None:
        self.start = int(time.time() * 1000); self.first = True; self.down_since: int | None = None; self.gaps: list[tuple[int, int]] = []
        self.acc: dict = {}; self.seen = {c: set() for c in COINS}; self.written: set = set(); self.book: dict = {}; self.ctx: dict = {}
        self.ver: set[str] = set(); self.pers: set[str] = set(); self.sets_t = 0
        f = OUT / "flow.jsonl"
        if f.exists():
            for ln in f.read_text().splitlines():
                try: r = json.loads(ln); self.written.add((r["coin"], r["b"]))
                except Exception: pass                                                   # noqa: BLE001

    def covered(self, b: int) -> bool:
        s, e = b * B, (b + 1) * B
        return self.start <= s and not any(g0 < e and g1 > s for g0, g1 in self.gaps)

    def flush(self, now: int) -> None:
        cur = (now - GRACE) // B
        for b in sorted({k[1] for k in self.acc} | set(range(self.start // B + 1, cur))):
            if b >= cur: continue
            for c in COINS:
                if (c, b) in self.written: continue
                a = self.acc.pop((c, b), None) or {"vb": 0.0, "vs": 0.0, "pb": 0.0, "ps": 0.0, "wv": set(), "wp": set(), "sv": len(self.ver), "sp": len(self.pers)}
                row = {"coin": c, "b": b, "vb": round(a["vb"], 2), "vs": round(a["vs"], 2), "pb": round(a["pb"], 2), "ps": round(a["ps"], 2), "nv": len(a["wv"]), "np": len(a["wp"]), "wv": sorted(w[:10] for w in a["wv"]), "wp": sorted(w[:10] for w in a["wp"]), "sv": a["sv"], "sp": a["sp"], "covered": self.covered(b)}
                with (OUT / "flow.jsonl").open("a") as f: f.write(json.dumps(row) + "\n")
                self.written.add((c, b))

    def snap(self, now: int) -> None:
        for c in COINS:
            bk, cx = self.book.get(c), self.ctx.get(c)
            if not bk or not cx or now - bk["t"] > 60_000: continue
            mid = (float(bk["bids"][0]["px"]) + float(bk["asks"][0]["px"])) / 2
            bid = sum(float(x["px"]) * float(x["sz"]) for x in bk["bids"] if float(x["px"]) >= mid * (1 - BAND)); ask = sum(float(x["px"]) * float(x["sz"]) for x in bk["asks"] if float(x["px"]) <= mid * (1 + BAND))
            with (OUT / "snap.jsonl").open("a") as f:
                f.write(json.dumps({"t": now, "coin": c, "mid": mid, "bid_usd": round(bid, 2), "ask_usd": round(ask, 2), "oi": float(cx["openInterest"]), "funding": float(cx["funding"]), "premium": float(cx["premium"]), "mark": float(cx["markPx"]), "oracle": float(cx["oraclePx"])}) + "\n")

    def trade(self, x: dict) -> None:
        c = x["coin"]
        if c not in COINS or x["tid"] in self.seen[c]: return
        self.seen[c].add(x["tid"]); b = int(x["time"]) // B; d = float(x["px"]) * float(x["sz"]); u = [s.lower() for s in x.get("users", [])]
        a = self.acc.setdefault((c, b), {"vb": 0.0, "vs": 0.0, "pb": 0.0, "ps": 0.0, "wv": set(), "wp": set(), "sv": len(self.ver), "sp": len(self.pers)})
        if len(u) == 2:
            for who, key in ((u[0], "b"), (u[1], "s")):                              # users = [buyer, seller]
                if who in self.ver: a["v" + key] += d; a["wv"].add(who)
                if who in self.pers: a["p" + key] += d; a["wp"].add(who)
        if len(self.seen[c]) > 400_000: self.seen[c] = set(list(self.seen[c])[-100_000:])


async def run(st: State) -> None:
    while True:
        try:
            async with websockets.connect(URL, ping_interval=20, ping_timeout=20, max_size=2**24) as ws:
                for c in COINS:
                    for sub in ({"type": "trades", "coin": c}, {"type": "l2Book", "coin": c, "nSigFigs": 3}, {"type": "activeAssetCtx", "coin": c}):
                        await ws.send(json.dumps({"method": "subscribe", "subscription": sub}))
                now = int(time.time() * 1000)
                if st.first: st.start = now; st.first = False
                elif st.down_since is not None: st.gaps.append((st.down_since, now))
                st.down_since = None
                while True:
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=300)); ch = m.get("channel"); d = m.get("data")
                    if ch == "trades":
                        for x in d: st.trade(x)
                    elif ch == "l2Book": st.book[d["coin"]] = {"t": int(d["time"]), "bids": d["levels"][0], "asks": d["levels"][1]}
                    elif ch == "activeAssetCtx": st.ctx[d["coin"]] = d["ctx"]
        except Exception as e:                                                          # noqa: BLE001
            if not st.first and st.down_since is None: st.down_since = int(time.time() * 1000)
            print(time.strftime("%F %T"), "reconnect:", type(e).__name__, str(e)[:100], flush=True)
        await asyncio.sleep(3)


async def ticker(st: State) -> None:
    last = 0
    while True:
        await asyncio.sleep(5); now = int(time.time() * 1000)
        if now // 60_000 != last: last = now // 60_000; st.snap(now)
        st.flush(now)
        if now - st.sets_t > 3_600_000:
            try: st.ver, st.pers = await asyncio.get_running_loop().run_in_executor(None, load_sets); st.sets_t = now
            except Exception as e:                                                      # noqa: BLE001
                print("sets:", type(e).__name__, str(e)[:100], flush=True); st.sets_t = now - 3_000_000


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True); st = State(); print("feat collector started", time.strftime("%F %T"), flush=True)
    await asyncio.gather(run(st), ticker(st))


if __name__ == "__main__":
    asyncio.run(main())
