"""What the herd is doing now (paper, untested, not advice).

Every 10 to 15 minutes (scripts/signals_loop.sh, started by scripts/box_loop.sh): reads the current positions of the verified wallets that traded HYPE or
SOL (fastscan 'real_human' status, 2 weight each), and of the persistent subset (up on 18 to 23 Nov, research/fastbt_ideas.py), compares with the previous
snapshot to find fresh entries (flat to at least $100), and writes data/signals_now.json and site/data/signals_now.json.

Alerts, all labelled paper / untested:
  live_call        a call of the live track record was created in the last 60 minutes
  entry_copy       two or more verified or persistent wallets opened the same side within 60 minutes and none the other (the E2 / PV trigger)
  persistent_herd  at least 3 persistent voters and 70% or more on one side
Entry times are the time this job noticed the position, so up to one run late.
"""
from __future__ import annotations
import asyncio, json, sqlite3, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from app.hl_client import HyperliquidClient
from app.rate_limit import WeightBucket
from app import sweep as S

CACHE = ROOT / "data/fastbt_cache"; STATE = CACHE / "signals_state.json"
COINS = ("HYPE", "SOL"); DUST = 100.0; HOUR = 3_600_000
IST = timezone(timedelta(hours=5, minutes=30))
LABEL = "paper / untested, not advice"


def short(a: str) -> str:
    return a[:6] + "…" + a[-4:]


def ist(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b, %H:%M IST")


def tracked() -> tuple[list[str], set[str]]:
    c = sqlite3.connect(ROOT / "data/universe/fastscan.sqlite")
    v2 = {r[0] for r in c.execute("select address from wallets where status='real_human'")}
    fresh = json.loads((CACHE / "fresh.json").read_text()) if (CACHE / "fresh.json").exists() else {}
    ver = sorted(a for a in v2 if a in fresh)
    pers: set[str] = set()
    try:
        from research.fastbt_ideas import persistent
        pers = persistent(ver)
    except Exception:  # noqa: BLE001
        pass
    return ver, pers


async def snapshot(addrs: list[str]) -> tuple[dict, dict]:
    async with HyperliquidClient() as cl:
        cl.bucket = WeightBucket(capacity=300, refill_per_minute=300)
        ctx = await cl.meta_and_asset_ctxs(); uni = [a["name"] for a in ctx[0]["universe"]]
        marks = {k: float(ctx[1][uni.index(k)].get("markPx")) for k in COINS}
        out: dict[str, dict] = {}
        for i in range(0, len(addrs), 40):
            async def one(a):
                try:
                    return a, S.extract(await cl.clearinghouse_state(a))["pos"]
                except Exception:  # noqa: BLE001
                    return a, None
            for a, p in await asyncio.gather(*[one(a) for a in addrs[i:i + 40]]):
                if p is not None: out[a] = {c: (p[c]["szi"] * marks[c] if c in p else 0.0) for c in COINS}
    return out, marks


def side_stats(pos: dict, members: set[str], coin: str) -> dict:
    v = [pos[a][coin] for a in members if a in pos and abs(pos[a][coin]) >= DUST]
    nl, ns = sum(1 for x in v if x > 0), sum(1 for x in v if x < 0)
    return {"long": nl, "short": ns, "net_usd": round(sum(v)), "long_usd": round(sum(x for x in v if x > 0)), "short_usd": round(-sum(x for x in v if x < 0)),
            "p_long": round(nl / (nl + ns), 3) if nl + ns else None, "voters": nl + ns}


def main() -> None:
    now = int(time.time() * 1000); ver, pers = tracked()
    st = json.loads(STATE.read_text()) if STATE.exists() else {"pos": {}, "events": []}
    pos, marks = asyncio.run(snapshot(ver)); prev = st.get("pos", {})
    events = [e for e in st.get("events", []) if now - e["t"] <= 6 * HOUR]
    for a, p in pos.items():
        for c in COINS:
            if a in prev and abs(prev[a].get(c, 0.0)) < DUST <= abs(p[c]):
                events.append({"t": now, "a": a, "coin": c, "side": "LONG" if p[c] > 0 else "SHORT", "usd": round(abs(p[c]))})
    pos_all = {a: (pos[a] if a in pos else prev.get(a, {c: 0.0 for c in COINS})) for a in set(pos) | set(prev)}
    CACHE.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps({"pos": pos_all, "events": events, "t": now}, separators=(",", ":")))
    herd = json.loads((ROOT / "data/herd.json").read_text()); calls = json.loads((ROOT / "data/calls.json").read_text()).get("calls", [])
    note = ""
    try:
        note = json.loads((ROOT / "data/fastbt_ideas.json").read_text()).get("verdict", "")
    except Exception:  # noqa: BLE001
        pass
    out = {"built_at_unix": now / 1000, "built_at_ist": ist(now), "label": LABEL, "tracked_wallets": len(ver), "persistent_wallets": len(pers), "marks": marks,
           "note": "Positions of the verified wallets that traded HYPE or SOL, read every 10 to 15 minutes. Entry times are when this job noticed the position. " + note, "coins": {}, "alerts": []}
    for c in COINS:
        w = ((herd.get("assets") or {}).get(c, {}).get("windows_real") or {}).get("now") or {}
        recent = [e for e in events if e["coin"] == c and now - e["t"] <= HOUR and (e["a"] in pers or e["a"] in set(ver))]
        ent = [{"who": short(e["a"]), "tier": "persistent" if e["a"] in pers else "verified", "side": e["side"], "usd": e["usd"], "time_ist": ist(e["t"])} for e in sorted(recent, key=lambda e: -e["t"])]
        out["coins"][c] = {"live_herd": {"voters": w.get("n_voters"), "long": w.get("n_long"), "short": w.get("n_short"), "p_long": w.get("p_long"), "net_usd": round(w.get("net_ntl") or 0),
                                         "age_min": round((now / 1000 - herd.get("built_at_unix", now / 1000)) / 60), "herd_version": herd.get("herd_version", 1)},
                           "verified": side_stats(pos_all, set(ver), c), "persistent": side_stats(pos_all, pers, c), "fresh_entries_60m": ent}
        for side in ("LONG", "SHORT"):
            same = {e["a"] for e in recent if e["side"] == side}; opp = {e["a"] for e in recent if e["side"] != side}
            if len(same) >= 2 and not opp:
                n_p = sum(1 for a in same if a in pers)
                out["alerts"].append({"kind": "entry_copy", "coin": c, "side": side, "text": f"{len(same)} verified traders ({n_p} persistent) opened {side} {c} within 60 minutes" + (" (E2/PV trigger)" if n_p >= 2 or len(same) >= 2 else ""), "label": LABEL})
        ps = out["coins"][c]["persistent"]
        if ps["voters"] >= 3 and ps["p_long"] is not None and (ps["p_long"] >= 0.7 or ps["p_long"] <= 0.3):
            out["alerts"].append({"kind": "persistent_herd", "coin": c, "side": "LONG" if ps["p_long"] >= 0.7 else "SHORT", "text": f"Persistent traders are {round(100 * max(ps['p_long'], 1 - ps['p_long']))}% {'long' if ps['p_long'] >= 0.7 else 'short'} {c} ({ps['voters']} voters)", "label": LABEL})
    for k in calls:
        if now - int(k["created_ms"]) <= HOUR:
            out["alerts"].append({"kind": "live_call", "coin": k["coin"], "side": k["side"], "text": f"Live call created: {k['side']} {k['coin']} at {k['entry']:.4g}, stop {k['sl']:.4g} (herd v{k.get('herd_version', 1)})", "label": "live paper call, not advice"})
    for p in (ROOT / "data/signals_now.json", ROOT / "site/data/signals_now.json"):
        p.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    print(json.dumps({"tracked": len(ver), "persistent": len(pers), "alerts": [a["text"] for a in out["alerts"]], "events_60m": sum(len(c["fresh_entries_60m"]) for c in out["coins"].values())}))


if __name__ == "__main__":
    main()
