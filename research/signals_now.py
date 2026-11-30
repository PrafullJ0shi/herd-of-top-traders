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


def split_counts(st: dict) -> str:
    """e.g. '19 short / 11 long / 75 flat of 105'."""
    tot, flat = st.get("tier_total"), st.get("flat")
    if tot is None or flat is None:
        return f"{st.get('short', 0)} short / {st.get('long', 0)} long"
    return f"{st['short']} short / {st['long']} long / {st['flat']} flat of {tot}"


def holders_lean(st: dict, coin: str) -> str | None:
    """e.g. '63% short of the 30 that hold HYPE'. None if nobody holds the coin."""
    n, pl = st.get("voters") or 0, st.get("p_long")
    if not n or pl is None:
        return None
    side = "long" if pl >= 0.5 else "short"
    return f"{round(100 * max(pl, 1 - pl))}% {side} of the {n} that hold {coin}"


def fresh_clause(ent: list[dict]) -> str:
    if not ent: return "no fresh entries in the last 60 min"
    nl = sum(1 for e in ent if e["side"] == "LONG"); ns = len(ent) - nl
    return f"{len(ent)} fresh {'entry' if len(ent) == 1 else 'entries'} in the last 60 min ({nl} long, {ns} short)"


def group_reason(coin: str, st: dict, who: str, ent: list[dict], extra: str = "") -> tuple[str, str, bool]:
    """(side, one-line reason, triggered) for a group of traders, from the real counts."""
    n = st["voters"]; counts = split_counts(st); hold = holders_lean(st, coin); net = st.get("net_usd") or 0
    net_s = f"{usd(net)} net {'long' if net >= 0 else 'short'}"
    if n < 3 or st["p_long"] is None:
        return "NONE", f"{coin} no lean: only {n} {who} hold at least $100, too few to read ({counts}); {fresh_clause(ent)}.", False
    side = "LONG" if st["p_long"] >= 0.5 else "SHORT"
    trig = st["p_long"] >= 0.7 or st["p_long"] <= 0.3
    if trig:
        return side, f"{coin} {side.lower()} lean: {counts}; {hold}, {net_s}; {fresh_clause(ent)}.", True
    return "NONE", f"{coin} no lean: {who}{extra} are {counts} ({hold}), {net_s}, below the 70% bar; {fresh_clause(ent)}.", False


def _hypesol_traders() -> set[str]:
    p = ROOT / "data/universe/hypesol_30d.txt"
    if p.exists():
        return {ln.strip() for ln in p.read_text().split() if ln.startswith("0x")}
    return set()


def tracked() -> tuple[list[str], set[str]]:
    c = sqlite3.connect(ROOT / "data/universe/fastscan.sqlite")
    v2 = {r[0] for r in c.execute("select address from wallets where status='real_human'")}
    fresh = json.loads((CACHE / "fresh.json").read_text()) if (CACHE / "fresh.json").exists() else {}
    hs = _hypesol_traders()
    ver = sorted(a for a in v2 if a in fresh or a in hs)
    pers: set[str] = set()
    try:
        from research.fastbt_ideas import persistent
        pers = persistent(ver)
    except Exception:  # noqa: BLE001
        pass
    return ver, pers


async def snapshot(addrs: list[str]) -> tuple[dict, dict, dict, dict, dict]:
    import numpy as np
    from app.bars import atr as atr_fn, tf_bars
    async with HyperliquidClient() as cl:
        cl.bucket = WeightBucket(capacity=300, refill_per_minute=300)
        ctx = await cl.meta_and_asset_ctxs(); uni = [a["name"] for a in ctx[0]["universe"]]
        marks = {k: float(ctx[1][uni.index(k)].get("markPx")) for k in COINS}; funding = {k: float(ctx[1][uni.index(k)].get("funding")) for k in COINS}
        out: dict[str, dict] = {}; det: dict[str, dict] = {}
        for i in range(0, len(addrs), 40):
            async def one(a):
                try:
                    return a, S.extract(await cl.clearinghouse_state(a))["pos"]
                except Exception:  # noqa: BLE001
                    return a, None
            for a, p in await asyncio.gather(*[one(a) for a in addrs[i:i + 40]]):
                if p is not None:
                    out[a] = {c: (p[c]["szi"] * marks[c] if c in p else 0.0) for c in COINS}
                    det[a] = {c: {"entry": p[c].get("entry"), "liq": p[c].get("liq"), "lev": p[c].get("lev"), "upnl": p[c].get("upnl")} for c in COINS if c in p}
        atr1h = {}; now = int(time.time() * 1000)
        for c in COINS:
            try:
                cs = await cl.candles(c, "15m", now - 48 * HOUR, now); cs = sorted(cs, key=lambda x: int(x["t"])); cs = [x for x in cs if int(x["t"]) + 900000 <= now]
                t = np.array([int(x["t"]) for x in cs]); bars = tf_bars(t, *(np.array([float(x[k]) for x in cs]) for k in "ohlc"), "1h"); A = atr_fn(bars)
                atr1h[c] = float(A[-1]) if len(A) and not np.isnan(A[-1]) else None
            except Exception:  # noqa: BLE001
                atr1h[c] = None
    return out, marks, det, funding, atr1h


async def open_orders(addrs: list[str]) -> dict:
    """Visible stops and take-profits (reduce-only trigger orders) of the given wallets, 20 weight each."""
    res: dict[str, list] = {}
    async with HyperliquidClient() as cl:
        cl.bucket = WeightBucket(capacity=300, refill_per_minute=300)
        for a in addrs:
            try: res[a] = await cl.info({"type": "frontendOpenOrders", "user": a}, 20)
            except Exception:  # noqa: BLE001
                res[a] = None
    return res


def levels(coin: str, side: str, mark: float, atr: float | None) -> dict | None:
    """Suggested paper levels with the live-call spec: limit at the last close, stop 3 ATR(1h) capped at 0.6 of the liquidation distance, targets 2R and 4R."""
    if side not in ("LONG", "SHORT") or not atr: return None
    d = 1 if side == "LONG" else -1; liq = 1 / 10 - 1 / (2 * {"HYPE": 10.0, "SOL": 20.0}[coin]); sd = min(3 * atr / mark, 0.6 * liq)
    return {"side": side, "entry": round(mark, 4), "stop": round(mark * (1 - d * sd), 4), "tp1": round(mark * (1 + d * 2 * sd), 4), "tp2": round(mark * (1 + d * 4 * sd), 4), "stop_pct": round(100 * sd, 2),
            "basis": "live-call spec: limit at the last close valid 1 h, stop 3 x ATR(1h) capped inside the liquidation distance, targets 2R and 4R; paper, not advice"}


def side_stats(pos: dict, members: set[str], coin: str) -> dict:
    """Counts of a tier. Wallets missing, flat, or under $100 count as flat. Lean % is among holders only."""
    v = [pos[a][coin] for a in members if a in pos and abs(pos[a][coin]) >= DUST]
    nl, ns = sum(1 for x in v if x > 0), sum(1 for x in v if x < 0)
    tot = len(members)
    return {"long": nl, "short": ns, "net_usd": round(sum(v)), "long_usd": round(sum(x for x in v if x > 0)), "short_usd": round(-sum(x for x in v if x < 0)),
            "p_long": round(nl / (nl + ns), 3) if nl + ns else None, "voters": nl + ns, "flat": tot - nl - ns, "tier_total": tot}


LOG = ROOT / "data/signal_log.json"; HZ = {"4h": 4 * HOUR, "24h": 24 * HOUR}


def price(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.4g}" if x >= 1 else f"{x:.4f}"


def orders_summary(coin: str, side: str, wallets: list[str], mark: float) -> str:
    """Visible stops and take-profits of the wallets on the lean side (reduce-only trigger orders), at most the 20 largest."""
    if not wallets: return "no wallets on that side to check"
    try: od = asyncio.run(open_orders(wallets))
    except Exception:  # noqa: BLE001
        return "open orders could not be read this time"
    stops, tps, ok = [], [], 0
    for a, lst in od.items():
        if lst is None: continue
        ok += 1
        for o in lst:
            if o.get("coin") != coin or not o.get("reduceOnly", False) or not o.get("isTrigger", False): continue
            ty = str(o.get("orderType", "")); tp = float(o.get("triggerPx") or 0)
            if not tp: continue
            if ty.startswith("Stop"): stops.append(tp)
            elif ty.startswith("Take Profit"): tps.append(tp)
    med = lambda v: sorted(v)[len(v) // 2]
    parts = [f"{len(stops)} stop order{'s' if len(stops) != 1 else ''}" + (f" (median {price(med(stops))}, {100 * abs(med(stops) / mark - 1):.1f}% from the mark)" if stops else ""),
             f"{len(tps)} take-profit order{'s' if len(tps) != 1 else ''}" + (f" (median {price(med(tps))}, {100 * abs(med(tps) / mark - 1):.1f}% from the mark)" if tps else "")]
    return f"of {ok} {side.lower()} wallets whose open orders were readable: " + "; ".join(parts) + ("" if stops or tps else " (none visible; stops may be held off-exchange)")


def build_signals(out: dict, herd: dict, calls: list, ver: list, pers: set, now: int, det: dict, pos_all: dict) -> list[dict]:
    """Every current signal with a one-line reason and a thesis block, all from the numbers in this reading."""
    sig: list[dict] = []; mk, fund, atr = out["marks"], out["funding_hourly"], out["atr_1h"]; cache: dict = {}
    def add(typ, coin, side, text, label=LABEL, t=None, thesis=None):
        sig.append({"type": typ, "coin": coin, "side": side, "text": text, "label": label, "time_ist": ist(t or now), "thesis": thesis})
    def funding_txt(c: str) -> str:
        f = fund.get(c); return "n/a" if f is None else f"hourly funding {100 * f:+.5f}% ({100 * f * 24 * 365:+.1f}% a year), {'longs pay shorts' if f > 0 else 'shorts pay longs'}"
    def group_thesis(c: str, tier: str, members: set, side: str, ent: list, why: str) -> dict:
        st = side_stats(pos_all, members, c); m = mk[c]; lean = side if side in ("LONG", "SHORT") else None
        w = [a for a in members if a in pos_all and abs(pos_all[a][c]) >= DUST and (lean is None or (pos_all[a][c] > 0) == (lean == "LONG"))]
        big = sorted(((abs(pos_all[a][c]), a) for a in w), reverse=True)
        who = f"{st['tier_total']} {tier} traders: {split_counts(st)}; {st['voters']} hold at least $100 of {c}" + (f"; {len(w)} of them are {lean.lower()}" if lean else "")
        size = f"${st['long_usd']:,} long against ${st['short_usd']:,} short; net {usd(st['net_usd'])} {'long' if st['net_usd'] >= 0 else 'short'}" + (f"; largest {(lean.lower() + chr(32)) if lean else chr(0)[:0]}position {usd(big[0][0])}, median {usd(sorted(x for x, _ in big)[len(big) // 2])}" if big else "")
        split = split_counts(st) + (f"; {holders_lean(st, c)}" if holders_lean(st, c) else "; too few holders to read a lean")
        avg = "no lean side, no average entry"; stops = "not checked: no lean side"
        if lean and w:
            tot = sum(abs(pos_all[a][c]) for a in w if (det.get(a, {}).get(c) or {}).get("entry")); ae = sum((det[a][c]["entry"]) * abs(pos_all[a][c]) for a in w if (det.get(a, {}).get(c) or {}).get("entry")) / tot if tot else None
            if ae:
                pnl = (m / ae - 1) * (1 if lean == "LONG" else -1); up = sum((det.get(a, {}).get(c) or {}).get("upnl") or 0 for a in w)
                avg = f"average entry {price(ae)} (size-weighted), mark {price(m)}, so these wallets are {100 * pnl:+.2f}% {'in profit' if pnl >= 0 else 'under water'} ({usd(up)} open PnL {'gain' if up >= 0 else 'loss'})"
            key = (c, lean, tier)
            if key not in cache: cache[key] = orders_summary(c, lean, [a for _, a in big[:20]], m)
            stops = cache[key]
        return {"who": who, "size": size, "split": split, "avg_entry": avg, "stops_tps": stops, "funding": funding_txt(c), "why": why, "levels": levels(c, lean, m, atr.get(c)) if lean else None,
                "levels_note": None if lean else "no lean, so no suggested levels"}
    grades = {}
    try: g_ = json.loads((ROOT / "data/grades.json").read_text()); grades = (g_.get("final") or {}) | (g_.get("open") or {})
    except Exception:  # noqa: BLE001
        pass
    for k in calls:
        if now - int(k["created_ms"]) <= 24 * HOUR:
            ev = k.get("why") or {}; g = grades.get(k["id"]) or {}; stt = g.get("status") or "waiting for the entry to fill"
            th = {"who": f"the live herd: {round(100 * (ev.get('herd_p_long') or 0))}% long of {ev.get('herd_voters')} voters when the call was made", "size": f"paper account ${k['account_usd']:.0f} at {k['leverage']}x, notional ${k['notional_usd']:.0f}, risk ${k['risk_usd']:.2f}", "split": f"{round(100 * (ev.get('herd_p_long') or 0))}% long", "avg_entry": f"limit entry {price(k['entry'])}", "stops_tps": f"paper stop {price(k['sl'])}, targets {price(k['tp1'])} and {price(k['tp2'])}", "funding": f"hourly funding {100 * (ev.get('funding_hourly') or 0):+.4f}% when made",
                  "why": "live rule A: funding at its 7-day extreme and the herd stacked on the paying side, so fade it", "levels": {"side": k["side"], "entry": k["entry"], "stop": k["sl"], "tp1": k["tp1"], "tp2": k["tp2"], "stop_pct": round(100 * k["stop_pct"], 2) if k.get("stop_pct") and k["stop_pct"] < 1 else k.get("stop_pct"), "basis": "the call's own levels"}, "levels_note": None}
            add("live_call", k["coin"], k["side"], f"{k['side']} {k['coin']} live call, {k['created_ist']}: limit {k['entry']:.4g} valid 1 h, stop {k['sl']:.4g}, targets {k['tp1']:.4g} and {k['tp2']:.4g}; herd {round(100 * (ev.get('herd_p_long') or 0))}% long of {ev.get('herd_voters')} voters, hourly funding {100 * (ev.get('funding_hourly') or 0):+.4f}%. Status: {stt.replace('_', ' ')}.", "live paper call, not advice", int(k["created_ms"]), th)
    status = {}
    try: status = (json.loads((ROOT / "data/call_status.json").read_text()).get("coins") or {})
    except Exception:  # noqa: BLE001
        pass
    for c in COINS:
        x = out["coins"][c]; ent = x["fresh_entries_60m"]; ps, vs, lh = x["persistent"], x["verified"], x["live_herd"]
        side, text, trig = group_reason(c, ps, "persistent traders", ent, " (wallets up over 18 to 23 Nov)")
        why = (f"{round(100 * max(ps['p_long'], 1 - ps['p_long']))}% of the persistent traders (wallets whose account value rose over 18 to 23 Nov) are {side.lower()}, past the 70% bar; this is the kind of signal the 13:17 IST SOL short was, scored in the persistent-lean scorecard" if side != "NONE" else "persistent traders are inside the 30% to 70% band, so there is no lean to follow or fade") + f"; {fresh_clause(ent)}"
        add("persistent_lean", c, side, text, thesis=group_thesis(c, "persistent", pers, side, ent, why))
        side, text, trig = group_reason(c, vs, "verified traders", ent)
        add("verified_lean", c, side, text.replace(" lean:", " lean (verified):", 1) if side != "NONE" else text, thesis=group_thesis(c, "verified", set(ver), side, ent, ("the verified traders (real-human screen) lean past the 70% bar" if side != "NONE" else "verified traders are inside the 30% to 70% band") + f"; {fresh_clause(ent)}"))
        if lh.get("voters"):
            hold = holders_lean(lh, c); net = lh.get("net_usd") or 0
            add("live_herd", c, "NONE", f"{c} live herd v{lh['herd_version']}: {split_counts(lh)}" + (f"; {hold}" if hold else "") + f", {usd(net)} net {'long' if net >= 0 else 'short'}, read {lh['age_min']} min ago; this is the herd the live call rule reads.",
                thesis={"who": f"{lh.get('tier_total', lh['voters'])} wallets in the live herd (v{lh['herd_version']}, quality-screened this reading); {lh['voters']} hold at least $100 of {c}", "size": f"${lh.get('long_usd') or 0:,} long against ${lh.get('short_usd') or 0:,} short; net {usd(net)} {'long' if net >= 0 else 'short'}", "split": split_counts(lh) + (f"; {hold}" if hold else ""), "avg_entry": "not tracked for this herd", "stops_tps": "not tracked for this herd", "funding": funding_txt(c), "why": "this is the herd the live call rule reads; it only acts when funding is extreme and the herd is stacked on the paying side", "levels": None, "levels_note": "no lean, so no suggested levels"})
        r = (status.get(c) or {}).get("reason")
        if r and not any(k["coin"] == c and now - int(k["created_ms"]) <= HOUR for k in calls):
            add("live_rule", c, "NONE", f"{c} live call rule: no call now, {r}.", thesis={"who": "the live herd", "size": f"net {usd(lh.get('net_usd') or 0)}", "split": f"{round(100 * (lh.get('p_long') or 0))}% long", "avg_entry": "none", "stops_tps": "none", "funding": funding_txt(c), "why": r, "levels": None, "levels_note": "no call, so no levels"})
        for e in ent:
            add("fresh_entry", c, e["side"], f"{c} {e['side'].lower()} entry: {e['who']} ({e['tier']}) opened {usd(e['usd'])} {e['side'].lower()} at {e['time_ist']}.",
                thesis={"who": f"wallet {e['who']} ({e['tier']}) went from flat to {e['side'].lower()}", "size": f"{usd(e['usd'])} notional", "split": f"persistent traders now {split_counts(ps)}" + (f"; {holders_lean(ps, c)}" if holders_lean(ps, c) else ""), "avg_entry": f"about the mark when noticed ({price(mk[c])})", "stops_tps": "not read for single entries", "funding": funding_txt(c), "why": f"a fresh position by a {e['tier']} wallet; the entry-copy rule looks for two or more on the same side within an hour", "levels": levels(c, e["side"], mk[c], atr.get(c)), "levels_note": None})
    for a in out["alerts"]:
        if a["kind"] == "entry_copy":
            c = a["coin"]; add("entry_copy", c, a["side"], a["text"] + ".", thesis={"who": a["text"], "size": "see the fresh entries below", "split": f"persistent traders {split_counts(out['coins'][c]['persistent'])}" + (f"; {holders_lean(out['coins'][c]['persistent'], c)}" if holders_lean(out['coins'][c]['persistent'], c) else ""), "avg_entry": f"about the mark ({price(mk[c])})", "stops_tps": "not read", "funding": funding_txt(c), "why": "entry-copy trigger of the preregistered E2 / PV idea (not shown to work on 335 days)", "levels": levels(c, a["side"], mk[c], atr.get(c)), "levels_note": None})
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
    def push(typ, coin, side, text, t, mark, key=None, thesis=None):
        rid = f"{typ}-{coin}-{side}-{t}" if key is None else key
        if rid in have: return
        rows.append({"id": rid, "t_ms": t, "time_ist": ist(t), "coin": coin, "side": side, "type": typ, "reason": text, "mark": round(mark, 6), "label": LABEL, "thesis": thesis, "out_4h": None, "out_24h": None}); have.add(rid)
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
            if key not in act: push(typ, c, s["side"], s["text"], now, marks[c], thesis=s.get("thesis")); act[key] = now      # logged when it switches on, again only after it has switched off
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
    pl = [r for r in rows if r["type"] == "persistent_lean"]; mk = out["marks"]
    def agg(h):
        v = [r[f"out_{h}"] for r in pl if r[f"out_{h}"]]; return {"scored": len(v), "right": sum(1 for o in v if o["right"]), "mean_ret_pct": round(sum(o["ret_pct"] for o in v) / len(v), 3) if v else None, "pending": len(pl) - len(v)}
    plc = {"logged": len(pl), "4h": agg("4h"), "24h": agg("24h"), "rows": [{"id": r["id"], "time_ist": r["time_ist"], "coin": r["coin"], "side": r["side"], "mark_then": r["mark"], "mark_now": mk[r["coin"]],
           "move_now_pct": round((1 if r["side"] == "LONG" else -1) * (mk[r["coin"]] / r["mark"] - 1) * 100, 3), "out_4h": r["out_4h"], "out_24h": r["out_24h"]} for r in pl],
           "note": "Persistent-lean signals only: the persistent set at least 70% long or at least 70% short, logged when the lean switches on. Move now is the direction-adjusted move of the mark since the signal, before fees and funding. Paper and untested, not advice."}
    d.update({"persistent_lean_scorecard": plc, "label": LABEL, "note": "Append-only: rows are added, never removed or edited; the 4h and 24h columns are filled once each when that time has passed. Outcome = move of the mark in the direction of the signal, from the mark at the time of the signal to the 15-minute candle close at that horizon, before any fees or funding. Persistent-lean and entry-copy signals are logged when they switch on. Paper and untested, not financial advice.",
              "updated_ist": ist(now), "rows": rows, "scorecard": sc})
    for p in (LOG, ROOT / "site/data/signal_log.json"): p.write_text(json.dumps(d, separators=(",", ":"), ensure_ascii=False))


def main() -> None:
    now = int(time.time() * 1000); ver, pers = tracked()
    st = json.loads(STATE.read_text()) if STATE.exists() else {"pos": {}, "events": []}
    pos, marks, det, funding, atr1h = asyncio.run(snapshot(ver)); prev = st.get("pos", {})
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
    live_total = ((herd.get("cohort") or {}).get("quality") or {}).get("by_set", {}).get("real")
    out = {"built_at_unix": now / 1000, "built_at_ist": ist(now), "label": LABEL, "tracked_wallets": len(ver), "persistent_wallets": len(pers), "live_herd_wallets": live_total, "marks": marks,
           "note": "Positions of the verified wallets that traded HYPE or SOL, read every 10 to 15 minutes. Entry times are when this job noticed the position. For each group the counts are short, long and flat (no position, or under $100) of the whole group; the lean is only among those who hold the coin. " + note, "coins": {}, "alerts": []}
    for c in COINS:
        w = ((herd.get("assets") or {}).get(c, {}).get("windows_real") or {}).get("now") or {}
        recent = [e for e in events if e["coin"] == c and now - e["t"] <= HOUR and (e["a"] in pers or e["a"] in set(ver))]
        ent = [{"who": short(e["a"]), "tier": "persistent" if e["a"] in pers else "verified", "side": e["side"], "usd": e["usd"], "time_ist": ist(e["t"]), "t_ms": e["t"]} for e in sorted(recent, key=lambda e: -e["t"])]
        nl, ns = int(w.get("n_long") or 0), int(w.get("n_short") or 0)
        lh = {"voters": w.get("n_voters"), "long": nl, "short": ns, "p_long": w.get("p_long"), "net_usd": round(w.get("net_ntl") or 0),
              "long_usd": round(w.get("ntl_long") or 0), "short_usd": round(w.get("ntl_short") or 0),
              "age_min": round((now / 1000 - herd.get("built_at_unix", now / 1000)) / 60), "herd_version": herd.get("herd_version", 1)}
        if live_total is not None:
            lh["tier_total"] = live_total; lh["flat"] = live_total - nl - ns
        out["coins"][c] = {"live_herd": lh, "verified": side_stats(pos_all, set(ver), c), "persistent": side_stats(pos_all, pers, c), "fresh_entries_60m": ent}
        for side in ("LONG", "SHORT"):
            same = {e["a"] for e in recent if e["side"] == side}; opp = {e["a"] for e in recent if e["side"] != side}
            if len(same) >= 2 and not opp:
                n_p = sum(1 for a in same if a in pers)
                out["alerts"].append({"kind": "entry_copy", "coin": c, "side": side, "text": f"{len(same)} verified traders ({n_p} persistent) opened {side} {c} within 60 minutes" + (" (E2/PV trigger)" if n_p >= 2 or len(same) >= 2 else ""), "label": LABEL})
        ps = out["coins"][c]["persistent"]
        if ps["voters"] >= 3 and ps["p_long"] is not None and (ps["p_long"] >= 0.7 or ps["p_long"] <= 0.3):
            hold = holders_lean(ps, c)
            out["alerts"].append({"kind": "persistent_herd", "coin": c, "side": "LONG" if ps["p_long"] >= 0.7 else "SHORT", "text": f"Persistent traders are {split_counts(ps)} on {c}" + (f" ({hold})" if hold else ""), "label": LABEL})
    for k in calls:
        if now - int(k["created_ms"]) <= HOUR:
            out["alerts"].append({"kind": "live_call", "coin": k["coin"], "side": k["side"], "text": f"Live call created: {k['side']} {k['coin']} at {k['entry']:.4g}, stop {k['sl']:.4g} (herd v{k.get('herd_version', 1)})", "label": "live paper call, not advice"})
    out["funding_hourly"] = funding; out["atr_1h"] = atr1h
    out["signals"] = build_signals(out, herd, calls, ver, pers, now, det, pos_all)
    try:
        import research.scalp as SC
        th = {x["coin"]: x["thesis"] for x in out["signals"] if x["type"] == "persistent_lean" and x.get("thesis")}
        import research.asym as AS
        out["setups"], out["setups_status"] = SC.live_setups(out, now, th); su2, st2 = AS.live_asym(out, now, th); out["setups"] += su2; out["setups_status_asym"] = st2; out["scalp_scorecard"] = SC.update_log(out["setups"], now)
        ab = json.loads((ROOT / "data/asym_wf.json").read_text()); r1 = ab["variants"]["AS-1"]
        out["asym_backtest"] = {"verdict": ab["verdict"], "period": ab["period"], "days": ab["days"], "primary": "AS-1", "boot_p": r1["boot_p_mean_gt_0"], "reality_check_p_all3": ab["reality_check_all3"]["p"], "pass_rule_AS1": ab["pass_rule"]["AS-1"],
                                "variants": {v: {k: r["summary"][k] for k in ("filled", "win_rate", "avg_win_usd", "avg_loss_usd", "payoff", "expectancy_usd", "expectancy_r", "total_usd")} | {"short_filled": r["by_side"]["SHORT"].get("filled", 0), "thirds_usd": r["thirds_usd"]} for v, r in ab["variants"].items()}, "prereg": "docs/herd-asymmetric-prereg.md"}
        bt = json.loads((ROOT / "data/scalp_wf.json").read_text())
        out["scalp_backtest"] = {"verdict": bt["verdict"], "period": bt["period"], "days": bt["days"], "best_variant": bt["pass_rule"]["best_variant"], "reality_check_p": bt["reality_check"]["p"], "bias": bt["bias"],
                                 "variants": {v: {k: r["summary"][k] for k in ("filled", "win_rate", "mean_usd", "total_usd")} | {"thirds_usd": r["thirds_usd"]} for v, r in bt["variants"].items()}, "prereg": "docs/herd-scalp-prereg.md"}
    except Exception as e:  # noqa: BLE001
        out.setdefault("setups", []); out["setups_error"] = f"{type(e).__name__}: {e}"
    log_signals(out, calls, now, st)
    CACHE.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps({"pos": pos_all, "events": events, "t": now, "active": st.get("active", {})}, separators=(",", ":")))
    for p in (ROOT / "data/signals_now.json", ROOT / "site/data/signals_now.json"):
        p.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    print(json.dumps({"tracked": len(ver), "persistent": len(pers), "alerts": [a["text"] for a in out["alerts"]], "events_60m": sum(len(c["fresh_entries_60m"]) for c in out["coins"].values())}))


if __name__ == "__main__":
    main()
