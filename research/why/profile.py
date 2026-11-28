"""Why do the top wallets win while copying them loses? Descriptive stats from the same 450-wallet pool.

Reads research/backtest/raw/ (public fills reconstructed by fetch.py). Writes research/why/profile.json.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "research" / "backtest" / "raw"
MIN = 60_000; H = 60 * MIN; DAY = 24 * H


def wallet_rows():
    for p in sorted((RAW / "wallets").glob("*.json")):
        yield json.loads(p.read_text())


def trips(asset_rows, pnl_by_t):
    """Round trips per coin from signed fills with exact start positions."""
    out = []
    cur = {}
    for t, coin, sz, px, start in sorted(asset_rows, key=lambda r: r[0]):
        end = start + sz
        c = cur.get(coin)
        pnl = pnl_by_t.get(t, 0.0)
        eps = 1e-9 * max(1.0, abs(start), abs(sz))
        if abs(start) <= eps:            # opening from flat
            c = {"coin": coin, "t0": t, "n": 1, "dir": 1 if sz > 0 else -1, "max": abs(end), "px0": px, "pnl": pnl, "notional0": abs(sz) * px}
            cur[coin] = c
            if abs(end) <= eps:
                c["t1"] = t; out.append(c); cur.pop(coin)
            continue
        if c is None:                      # started mid-position before our window
            cur[coin] = c = {"coin": coin, "t0": None, "n": 0, "dir": 1 if start > 0 else -1, "max": abs(start), "px0": None, "pnl": 0.0, "notional0": 0.0}
        c["n"] += 1; c["pnl"] += pnl; c["max"] = max(c["max"], abs(end))
        if abs(end) <= eps or start * end < 0:       # closed or flipped
            c["t1"] = t
            if c["t0"] is not None:
                out.append(c)
            cur.pop(coin)
            if start * end < 0:
                cur[coin] = {"coin": coin, "t0": t, "n": 1, "dir": 1 if end > 0 else -1, "max": abs(end), "px0": px, "pnl": 0.0, "notional0": abs(end) * px}
    return out


def main():
    ws = []
    for r in wallet_rows():
        if not r["n_fills"]:
            continue
        pnl_by_t = {}
        for t, v in r["pnl"]:
            pnl_by_t[t] = pnl_by_t.get(t, 0.0) + v
        ts = np.array([x[0] for x in r["pnl"]])
        span_d = max(1.0, (ts.max() - ts.min()) / DAY) if len(ts) else 1.0
        hl = [x for x in r["asset"]]
        tr = trips(r["asset"], pnl_by_t)
        vals = np.array([x[1] for x in r["pnl"]])
        pos = vals[vals > 0].sum(); neg = -vals[vals < 0].sum()
        top5 = np.sort(vals)[::-1][:5].sum()
        ws.append({
            "addr": r["address"], "equity": r["equity"], "month_pnl": r["month_pnl"], "month_vlm": r["month_vlm"],
            "n_fills": r["n_fills"], "span_d": span_d, "fills_per_day": r["n_fills"] / span_d,
            "n_hl_fills": len(hl), "trips": tr, "truncated": r["truncated"],
            "net": float(vals.sum()), "pos": float(pos), "neg": float(neg), "top5": float(top5),
            "day_pnl": None,
        })
    json.dump({"n": len(ws)}, open(ROOT / "research/why/_n.json", "w"))
    return ws


if __name__ == "__main__":
    ws = main()
    print(len(ws))
    fpd = np.array([w["fills_per_day"] for w in ws])
    print("fills/day pctl", np.percentile(fpd, [10, 25, 50, 75, 90, 99]).round(0))
    ht = [ (t["t1"] - t["t0"]) / MIN for w in ws for t in w["trips"] if t.get("t0") and t.get("t1")]
    print("n trips", len(ht), "hold min pctl", np.percentile(ht, [10, 25, 50, 75, 90]).round(1))
