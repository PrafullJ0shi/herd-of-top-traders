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


def usd(x: float) -> str:
    x = abs(x)
    return f"${x / 1e6:.2f}M" if x >= 1e6 else f"${x / 1e3:.0f}k" if x >= 1e3 else f"${x:.0f}"


def fresh_clause(ent: list[dict]) -> str:
    if not ent: return "no fresh entries in the last 60 min"
    nl = sum(1 for e in ent if e["side"] == "LONG"); ns = len(ent) - nl
    return f"{len(ent)} fresh {'entry' if len(ent) == 1 else 'entries'} in the last 60 min ({nl} long, {ns} short)"


def group_reason(coin: str, st: dict, who: str, ent: list[dict], extra: str = "") -> tuple[str, str, bool]:
    """(side, one-line reason, triggered) for a group of traders, from the real counts."""
    n = st["voters"]
    if n < 3 or st["p_long"] is None:
        return "NONE", f"{coin} no lean: only {n} {who} hold at least $100, too few to read; {fresh_clause(ent)}.", False
    side = "LONG" if st["p_long"] >= 0.5 else "SHORT"; k = st["long"] if side == "LONG" else st["short"]; net = st["net_usd"]
    trig = st["p_long"] >= 0.7 or st["p_long"] <= 0.3
    if trig:
        return side, f"{coin} {side.lower()} lean: {k} of {n} {who}{extra} are {side.lower()}, {usd(net)} net {'long' if net >= 0 else 'short'}; {fresh_clause(ent)}.", True
    return "NONE", f"{coin} no lean: {who}{extra} split {st['long']} long / {st['short']} short ({round(100 * st['p_long'])}% long), {usd(net)} net {'long' if net >= 0 else 'short'}, below the 70% bar; {fresh_clause(ent)}.", False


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


LOG = ROOT / "data/signal_log.json"; HZ = {"4h": 4 * HOUR, "24h": 24 * HOUR}


def build_signals(out: dict, herd: dict, calls: list, ver: list, pers: set, now: int) -> list[dict]:
    """Every current signal with a one-line reason built from the numbers in this reading."""
    sig: list[dict] = []; add = lambda typ, coin, side, text, label=LABEL, t=None: sig.append({"type": typ, "coin": coin, "side": side, "text": text, "label": label, "time_ist": ist(t or now)})
    grades = {}
    try: grades = (json.loads((ROOT / "data/grades.json").read_text()).get("final") or {}) | (json.loads((ROOT / "data/grades.json").read_text()).get("open") or {})
    except Exception:  # noqa: BLE001
        pass
    for k in calls:
        if now - int(k["created_ms"]) <= 24 * HOUR:
            ev = k.get("why") or {}; g = grades.get(k["id"]) or {}; stt = g.get("status") or "waiting for the entry to fill"
            add("live_call", k["coin"], k["side"], f"{k['side']} {k['coin']} live call, {k['created_ist']}: limit {k['entry']:.4g} valid 1 h, stop {k['sl']:.4g}, targets {k['tp1']:.4g} and {k['tp2']:.4g}; herd {round(100 * (ev.get('herd_p_long') or 0))}% long of {ev.get('herd_voters')} voters, hourly funding {100 * (ev.get('funding_hourly') or 0):+.4f}%. Status: {stt.replace('_', ' ')}.", "live paper call, not advice", int(k["created_ms"]))
    status = {}
    try: status = (json.loads((ROOT / "data/call_status.json").read_text()).get("coins") or {})
    except Exception:  # noqa: BLE001
        pass
    for c in COINS:
        x = out["coins"][c]; ent = x["fresh_entries_60m"]; ent_v = [e for e in ent]
        ps, vs, lh = x["persistent"], x["verified"], x["live_herd"]
        side, text, trig = group_reason(c, ps, "persistent traders", ent_v, " (wallets up over 18 to 23 Nov)")
        add("persistent_lean", c, side, text)
        side, text, trig = group_reason(c, vs, "verified traders", ent_v)
        add("verified_lean", c, side, text.replace(" lean:", " lean (verified):", 1) if side != "NONE" else text)
        if lh.get("voters"):
            pl = lh["p_long"]; hs = "LONG" if pl >= 0.5 else "SHORT"
            add("live_herd", c, "NONE", f"{c} live herd v{lh['herd_version']}: {lh['long']} of {lh['voters']} voters long ({round(100 * pl)}%), {usd(lh['net_usd'])} net {'long' if lh['net_usd'] >= 0 else 'short'}, read {lh['age_min']} min ago; this is the herd the live call rule reads.")
        r = (status.get(c) or {}).get("reason")
        if r and not any(k["coin"] == c and now - int(k["created_ms"]) <= HOUR for k in calls):
            add("live_rule", c, "NONE", f"{c} live call rule: no call now, {r}.")
        for e in ent:
            add("fresh_entry", c, e["side"], f"{c} {e['side'].lower()} entry: {e['who']} ({e['tier']}) opened {usd(e['usd'])} {e['side'].lower()} at {e['time_ist']}.")
    for a in out["alerts"]:
        if a["kind"] == "entry_copy": add("entry_copy", a["coin"], a["side"], a["text"] + ".")
    return sig


def mark_series(coin: str, t0: int, t1: int) -> list[dict]:
    async def go():
        async with HyperliquidClient() as cl:
            cl.bucket = WeightBucket(capacity=300, refill_per_minute=300)
            return await cl.candles(coin, "15m", t0 - 900000, t1)
    return asyncio.run(go())


def log_signals(out: dict, calls: list, now: int, st: dict) -> None:
    """Append-only history: rows are only ever added; the 4h and 24h outcome of a row is written once, when that time has passed."""
    d = json.loads(LOG.read_text()) if LOG.exists() else {"label": LABEL, "note": "", "rows": []}; rows = d["rows"]; have = {r["id"] for r in rows}; act = st.setdefault("active", {}); marks = out["marks"]
    def push(typ, coin, side, text, t, mark, key=None):
        rid = f"{typ}-{coin}-{side}-{t}" if key is None else key
        if rid in have: return
        rows.append({"id": rid, "t_ms": t, "time_ist": ist(t), "coin": coin, "side": side, "type": typ, "reason": text, "mark": round(mark, 6), "label": LABEL, "out_4h": None, "out_24h": None}); have.add(rid)
    for k in calls:
        ev = k.get("why") or {}
        if True:
            push("live_call", k["coin"], k["side"], f"Live call: limit {k['entry']:.4g}, stop {k['sl']:.4g}, targets {k['tp1']:.4g} and {k['tp2']:.4g}; herd {round(100 * (ev.get('herd_p_long') or 0))}% long of {ev.get('herd_voters')} voters, hourly funding {100 * (ev.get('funding_hourly') or 0):+.4f}%.", int(k["created_ms"]), float(k["ref"]), key=f"live_call-{k['id']}")
    for c in COINS:
        for e in out["coins"][c]["fresh_entries_60m"]:
            if now - e["t_ms"] <= 20 * 60000:
                push("fresh_entry", c, e["side"], f"{c} {e['side'].lower()} entry: {e['who']} ({e['tier']}) opened {usd(e['usd'])} {e['side'].lower()} at {e['time_ist']}.", e["t_ms"], marks[c], key=f"fresh_entry-{c}-{e['who']}-{e['t_ms']}")
    alive = set()
    for s in out["signals"]:
        c, typ = s["coin"], s["type"]
        if typ == "fresh_entry": continue
        elif typ == "entry_copy" or (typ == "persistent_lean" and s["side"] != "NONE"):
            key = f"{typ}-{c}-{s['side']}"; alive.add(key)
            if key not in act: push(typ, c, s["side"], s["text"], now, marks[c]); act[key] = now      # logged when it switches on, again only after it has switched off
    for key in list(act):
        if key not in alive and key.split("-")[0] in ("entry_copy", "persistent_lean"): act.pop(key)
    for r in rows:                                                                                    # score what is due
        for h, ms in HZ.items():
            if r[f"out_{h}"] is None and now >= r["t_ms"] + ms + 900000:
                try:
                    cs = mark_series(r["coin"], r["t_ms"] + ms - 1800000, r["t_ms"] + ms + 1800000); T = r["t_ms"] + ms
                    done = [x for x in cs if int(x["t"]) + 900000 <= T]
                    if not done: continue
                    px = float(done[-1]["c"]); ret = (1 if r["side"] == "LONG" else -1) * (px / r["mark"] - 1) * 100
                    if r["type"] == "live_call":
                        try:
                            g = json.loads((ROOT / "data/grades.json").read_text()); r["call_status"] = ((g.get("final") or {}) | (g.get("open") or {})).get(r["id"].split("live_call-")[1], {}).get("status")
                        except Exception:  # noqa: BLE001
                            pass
                    r[f"out_{h}"] = {"price": round(px, 6), "ret_pct": round(ret, 3), "right": ret > 0}
                except Exception:  # noqa: BLE001
                    pass
    sc = {}
    for r in rows:
        for h in HZ:
            o = r[f"out_{h}"]
            if o: x = sc.setdefault(r["type"], {}).setdefault(h, {"n": 0, "right": 0, "sum_ret_pct": 0.0}); x["n"] += 1; x["right"] += int(o["right"]); x["sum_ret_pct"] = round(x["sum_ret_pct"] + o["ret_pct"], 3)
    d.update({"label": LABEL, "note": "Append-only: rows are added, never removed or edited; the 4h and 24h columns are filled once each when that time has passed. Outcome = move of the mark in the direction of the signal, from the mark at the time of the signal to the 15-minute candle close at that horizon, before any fees or funding. Persistent-lean and entry-copy signals are logged when they switch on. Paper and untested, not financial advice.",
              "updated_ist": ist(now), "rows": rows, "scorecard": sc})
    for p in (LOG, ROOT / "site/data/signal_log.json"): p.write_text(json.dumps(d, separators=(",", ":"), ensure_ascii=False))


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
        ent = [{"who": short(e["a"]), "tier": "persistent" if e["a"] in pers else "verified", "side": e["side"], "usd": e["usd"], "time_ist": ist(e["t"]), "t_ms": e["t"]} for e in sorted(recent, key=lambda e: -e["t"])]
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
    out["signals"] = build_signals(out, herd, calls, ver, pers, now)
    log_signals(out, calls, now, st)
    CACHE.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps({"pos": pos_all, "events": events, "t": now, "active": st.get("active", {})}, separators=(",", ":")))
    for p in (ROOT / "data/signals_now.json", ROOT / "site/data/signals_now.json"):
        p.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    print(json.dumps({"tracked": len(ver), "persistent": len(pers), "alerts": [a["text"] for a in out["alerts"]], "events_60m": sum(len(c["fresh_entries_60m"]) for c in out["coins"].values())}))


if __name__ == "__main__":
    main()
