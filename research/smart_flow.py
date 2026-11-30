"""Smart-money flow snapshot for HYPE and SOL (public data only).

Logs: large and mid-size net flow of the verified and persistent wallets from the
forward collector, funding and open interest from the same snapshots, fresh big
entries from signals_now, and liquidation clusters already computed for the
liquidity map (app/liquidity.py) when that file is present.

This module records context. It does not issue a signal or claim an edge.
Writes data/smart_flow.json and appends one row to data/smart_flow/log.jsonl.
Run: .venv/bin/python -m research.smart_flow
"""
from __future__ import annotations
import json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/smart_flow.json"
LOG = ROOT / "data/smart_flow/log.jsonl"
IST = timezone(timedelta(hours=5, minutes=30))
COINS = ("HYPE", "SOL")
BIG = 50_000.0


def ist_now() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)")


def last_snaps():
    p = ROOT / "data/feat_forward/snap.jsonl"
    out = {c: None for c in COINS}
    if not p.exists():
        return out
    for ln in p.read_text().splitlines()[-400:]:
        try:
            r = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if r.get("coin") in out:
            out[r["coin"]] = r
    return out


def recent_flow(hours=4):
    p = ROOT / "data/feat_forward/flow.jsonl"
    if not p.exists():
        return {c: {"buckets": 0, "vb": 0, "vs": 0, "pb": 0, "ps": 0, "nv": 0, "np": 0} for c in COINS}
    now_b = int(time.time() * 1000) // 900_000
    lo = now_b - int(hours * 4)
    acc = {c: {"buckets": 0, "vb": 0.0, "vs": 0.0, "pb": 0.0, "ps": 0.0, "nv": 0, "np": 0} for c in COINS}
    for ln in p.read_text().splitlines()[-800:]:
        try:
            r = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if r.get("coin") not in acc or not r.get("covered"):
            continue
        if r.get("b", 0) < lo:
            continue
        a = acc[r["coin"]]
        a["buckets"] += 1
        for k in ("vb", "vs", "pb", "ps"):
            a[k] += float(r.get(k) or 0)
        a["nv"] = max(a["nv"], int(r.get("nv") or 0))
        a["np"] = max(a["np"], int(r.get("np") or 0))
    for c, a in acc.items():
        a["verified_net"] = round(a["vb"] - a["vs"], 2)
        a["persistent_net"] = round(a["pb"] - a["ps"], 2)
        for k in ("vb", "vs", "pb", "ps"):
            a[k] = round(a[k], 2)
    return acc


def entries_and_splits():
    p = ROOT / "data/signals_now.json"
    if not p.exists():
        return {}, {}
    d = json.loads(p.read_text())
    big = {}
    splits = {}
    for c in COINS:
        ent = (d.get("coins") or {}).get(c, {}).get("fresh_entries_60m") or []
        big[c] = [e for e in ent if abs(e.get("usd") or 0) >= BIG]
        splits[c] = {k: (d.get("coins") or {}).get(c, {}).get(k) for k in ("verified", "persistent", "live_herd")}
    return big, splits, d.get("funding_hourly") or {}, d.get("marks") or {}, d.get("built_at_ist")


def liq_clusters():
    p = ROOT / "data/liquidity.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_text())
    out = {}
    # keep only compact public cluster info if present
    if isinstance(d, dict):
        for c in COINS:
            part = d.get(c) or d.get("assets", {}).get(c) or {}
            if not isinstance(part, dict):
                continue
            keep = {}
            for k, v in part.items():
                if any(s in k.lower() for s in ("liq", "cluster", "wall", "stop", "pool")):
                    keep[k] = v
            if keep:
                out[c] = keep
        if not out and "updated_ms" in d:
            out["_keys"] = list(d.keys())[:20]
    return out


def main():
    snaps = last_snaps()
    flow = recent_flow(4)
    big, splits, funding, marks, sig_ist = entries_and_splits()
    liq = liq_clusters()
    coins = {}
    for c in COINS:
        s = snaps.get(c) or {}
        coins[c] = {
            "mark": marks.get(c) or s.get("mark"),
            "funding_hourly": funding.get(c) if c in funding else s.get("funding"),
            "open_interest": s.get("oi"),
            "premium": s.get("premium"),
            "book_bid_usd_0_3pct": s.get("bid_usd"),
            "book_ask_usd_0_3pct": s.get("ask_usd"),
            "snap_t": s.get("t"),
            "flow_4h": flow.get(c),
            "fresh_big_entries_60m_ge_50k": big.get(c) or [],
            "herd_splits": splits.get(c) or {},
            "liquidity_clusters": liq.get(c) or {},
        }
    out = {
        "updated_ist": ist_now(),
        "updated_unix": time.time(),
        "signals_as_of": sig_ist,
        "label": "context log, paper / untested, not a signal and not advice",
        "note": "Verified and persistent flow comes from the public trade websocket tagged to wallets already on the scored list. Open interest, funding and book depth are public asset context. Liquidation clusters are those already published in data/liquidity.json, when present. No rule is implied.",
        "coins": coins,
    }
    OUT.write_text(json.dumps(out, indent=1, default=str))
    LOG.parent.mkdir(parents=True, exist_ok=True)
    slim = {"t": out["updated_unix"], "ist": out["updated_ist"],
            "coins": {c: {"mark": coins[c]["mark"], "funding": coins[c]["funding_hourly"], "oi": coins[c]["open_interest"],
                          "verified_net_4h": (coins[c]["flow_4h"] or {}).get("verified_net"),
                          "persistent_net_4h": (coins[c]["flow_4h"] or {}).get("persistent_net"),
                          "big_entries": len(coins[c]["fresh_big_entries_60m_ge_50k"])} for c in COINS}}
    with LOG.open("a") as f:
        f.write(json.dumps(slim) + "\n")
    print(json.dumps(slim, indent=1), flush=True)


if __name__ == "__main__":
    main()
