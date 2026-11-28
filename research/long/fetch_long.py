"""Long history from public Hyperliquid info endpoints: candles (1h, 4h, 1d) and full funding history.
Writes research/long/raw/*.json (git-ignored). Read-only, no keys."""
import json, sys, time
from pathlib import Path
import httpx as requests
URL = "https://api.hyperliquid.xyz/info"
RAW = Path(__file__).resolve().parent / "raw"; RAW.mkdir(exist_ok=True)
COINS = ["HYPE", "SOL", "BTC", "ETH"]
MS = {"1h": 3600_000, "4h": 4 * 3600_000, "1d": 86400_000}


def post(body):
    for k in range(6):
        r = requests.post(URL, json=body, timeout=30)
        if r.status_code == 200: return r.json()
        time.sleep(2 + 3 * k)
    raise RuntimeError(r.text[:200])


def candles(coin, iv):
    out = {}
    end = int(time.time() * 1000)
    while True:
        start = end - 4999 * MS[iv]
        rows = post({"type": "candleSnapshot", "req": {"coin": coin, "interval": iv, "startTime": start, "endTime": end}})
        if not rows: break
        for r in rows: out[int(r["t"])] = r
        first = min(int(r["t"]) for r in rows)
        if len(rows) < 4000 or first >= end: break
        end = first - 1
        time.sleep(0.3)
    return [out[k] for k in sorted(out)]


def funding(coin):
    out = {}
    start = int(time.mktime((2024, 1, 1, 0, 0, 0, 0, 0, 0)) * 1000)
    now = int(time.time() * 1000)
    while start < now:
        rows = post({"type": "fundingHistory", "coin": coin, "startTime": start})
        if not rows: break
        for r in rows: out[int(r["time"])] = r
        last = max(int(r["time"]) for r in rows)
        if last <= start: break
        start = last + 1
        time.sleep(0.3)
    return [out[k] for k in sorted(out)]


if __name__ == "__main__":
    for c in COINS:
        for iv in MS:
            rows = candles(c, iv); (RAW / f"{c}_{iv}.json").write_text(json.dumps(rows))
            print(c, iv, len(rows), rows[0]["t"] if rows else None, flush=True)
        f = funding(c); (RAW / f"{c}_funding.json").write_text(json.dumps(f)); print(c, "funding", len(f), flush=True)
