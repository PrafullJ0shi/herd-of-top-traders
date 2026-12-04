#!/usr/bin/env python3
"""Build the public signal record: every signal sent in chat, every meter BUY/SELL,
every logged call and every automatic scalp setup, graded from public Hyperliquid candles.

Writes data/signal_record.json and .csv (and copies both to site/data/).
Prices, times, R and percent only: no sizes, balances or account details.
Paper and untested, not advice.
"""
import csv, json, os, time, datetime as dt, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda *p: os.path.join(ROOT, "data", *p)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
API = "https://api.hyperliquid.xyz/info"
_cache = {}


def load(name, default):
    try:
        with open(D(name)) as f:
            return json.load(f)
    except Exception:
        return default


def ist(ms):
    return dt.datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b %Y, %H:%M IST")


def candles(coin, interval, start_ms):
    key = (coin, interval)
    if key not in _cache or _cache[key][0] > start_ms:
        body = json.dumps({"type": "candleSnapshot", "req": {"coin": coin, "interval": interval,
                           "startTime": int(start_ms) - 3_600_000, "endTime": int(time.time() * 1000)}}).encode()
        req = urllib.request.Request(API, body, {"Content-Type": "application/json"})
        rows = json.load(urllib.request.urlopen(req, timeout=30))
        _cache[key] = (start_ms, [(int(c["t"]), int(c["T"]), float(c["h"]), float(c["l"]), float(c["c"])) for c in rows])
    return _cache[key][1]


def grade(s):
    """Walk candles that open after the signal. Stop first if a candle touches both (conservative).
    Half off at TP1, stop to entry, rest to TP2. Before fees."""
    e, sp, side = s["entry"], s["stop"], s["side"]
    sgn = 1 if side in ("LONG", "BUY") else -1
    risk = abs(e - sp)
    r_of = lambda px: sgn * (px - e) / risk
    pct_of = lambda px: 100 * sgn * (px - e) / e
    tp1, tp2 = s.get("tp1"), s.get("tp2")
    ts_ms = s["t_ms"] + int(s.get("time_stop_h") or 48) * 3_600_000
    interval = s.get("interval", "1h")
    bars = [c for c in candles(s["coin"], interval, s["t_ms"]) if c[0] >= s["t_ms"] - (s["t_ms"] % 60000) and c[0] > s["t_ms"] - 1] or []
    stop, half, last = sp, None, None
    for t0, t1, h, l, c in bars:
        last = c
        hit_stop = (l <= stop) if sgn > 0 else (h >= stop)
        if half is None:
            if hit_stop:
                return "stopped", -1.0, pct_of(sp), t0
            if tp1 is not None and ((h >= tp1) if sgn > 0 else (l <= tp1)):
                if tp2 is None:
                    return "TP1 hit", r_of(tp1), pct_of(tp1), t0
                half, stop = tp1, e
                if (h >= tp2) if sgn > 0 else (l <= tp2):
                    return "TP2 hit", 0.5 * r_of(tp1) + 0.5 * r_of(tp2), 0.5 * pct_of(tp1) + 0.5 * pct_of(tp2), t0
                continue
        else:
            if hit_stop:
                return "TP1 hit, rest at entry", 0.5 * r_of(half), 0.5 * pct_of(half), t0
            if (h >= tp2) if sgn > 0 else (l <= tp2):
                return "TP2 hit", 0.5 * r_of(half) + 0.5 * r_of(tp2), 0.5 * pct_of(half) + 0.5 * pct_of(tp2), t0
        if t1 >= ts_ms:
            if half is None:
                return "time stop", r_of(c), pct_of(c), t0
            return "TP1 hit, time stop", 0.5 * r_of(half) + 0.5 * r_of(c), 0.5 * pct_of(half) + 0.5 * pct_of(c), t0
    if last is None:
        return "open", None, None, None
    if half is None:
        return "open", r_of(last), pct_of(last), None
    return "open, TP1 hit", 0.5 * r_of(half) + 0.5 * r_of(last), 0.5 * pct_of(half) + 0.5 * pct_of(last), None


def filled(c):
    try:
        until = c.get("entry_valid_until_ms", c["created_ms"] + 3_600_000)
        if until > time.time() * 1000:
            return True  # still inside its window: grade as pending/open
        for t0, t1, h, l, _ in candles(c["coin"], "1h", c["created_ms"]):
            if t1 >= c["created_ms"] and t0 <= until and l <= c["entry"] <= h:
                return True
        return False
    except Exception:
        return True


def main():
    sigs = []
    manual = load("signal_manual.json", {"rows": []})["rows"]
    for m in manual:
        sigs.append(dict(m, group="chat"))
    chat_meter = [m for m in manual if m.get("merges") == "meter"]

    # meter BUY/SELL signals (auto-appended by research/meter.py into data/meter_log.json)
    for m in load("meter_log.json", []):
        side = "LONG" if m["side"] in ("LONG", "BUY") else "SHORT"
        dup = [c for c in chat_meter if c["coin"] == m["coin"] and c["side"] == side and abs(c["t_ms"] - m["t_ms"]) < 6 * 3_600_000]
        if dup:
            dup_row = next(x for x in sigs if x["id"] == dup[0]["id"])
            dup_row["meter_id"] = m["id"]
            continue
        sigs.append({"id": m["id"], "group": "meter", "t_ms": m["t_ms"], "coin": m["coin"], "side": side,
                     "source": f"meter {'BUY' if side == 'LONG' else 'SELL'} (score {m.get('score')})",
                     "entry": m["mark"], "stop": m["stop"], "tp1": m.get("tp1"), "tp2": m.get("tp2"), "time_stop_h": 48})

    # live calls (calls.json); grades.json says whether the 1-hour limit ever filled
    final = load("grades.json", {}).get("final", {})
    for c in load("calls.json", {"calls": []})["calls"]:
        row = {"id": c["id"], "group": "call", "t_ms": c["created_ms"], "coin": c["coin"], "side": c["side"],
               "source": "live call (1-hour limit order)", "entry": c["entry"], "stop": c["sl"], "tp1": c["tp1"], "tp2": c["tp2"],
               "time_stop_h": 24}
        g = final.get(c["id"], {}).get("status")
        if g == "no_fill" or (g is None and not filled(c)):
            row.update(status="void", note="The limit price was not reached within the hour, so no trade (order never filled, not a win or a loss).")
        sigs.append(row)

    # automatic scalp setups (logged, not sent in chat)
    for r in load("scalp_log.json", {"rows": []})["rows"]:
        sigs.append({"id": r["id"], "group": "scalp", "t_ms": r["t_ms"], "coin": r["coin"], "side": r["side"],
                     "source": f"automatic scalp setup {r.get('variant', '')}".strip(), "entry": r["entry"], "stop": r["stop"],
                     "tp1": r["tp1"], "tp2": None, "time_stop_h": 4, "interval": "15m"})

    own = {r["id"]: r for r in load("own_calls_grade.json", {"rows": []}).get("rows", [])}
    _r = lambda x: None if x is None else round(x, 2)
    out = []
    for s in sorted(sigs, key=lambda x: x["t_ms"]):
        row = {k: s.get(k) for k in ("id", "group", "coin", "side", "source", "entry", "stop", "tp1", "tp2", "exit", "note")}
        row["time_ist"] = ist(s["t_ms"])
        row["t_ms"] = s["t_ms"]
        if s.get("meter_id"):
            row["meter_id"] = s["meter_id"]
        r = pct = None
        if s.get("status") == "void":
            stat = "void"
        elif s.get("status") == "closed":
            stat = "closed"
            sgn = 1 if s["side"] in ("LONG", "BUY") else -1
            pct = 100 * sgn * (s["exit"] - s["entry"]) / s["entry"]
            if s.get("stop"):
                r = sgn * (s["exit"] - s["entry"]) / abs(s["entry"] - s["stop"])
            row["exit_time_ist"] = ist(s["exit_t_ms"])
        else:
            try:
                stat, r, pct, _ = grade(s)
            except Exception as ex:
                stat, row["note"] = "open", f"could not grade yet ({type(ex).__name__})"
        row.update(status=stat, result_r=None if r is None else round(r, 2), result_pct=None if pct is None else round(pct, 2))
        # after-cost grade (taker fees, slippage, real funding; 5-minute candles) from research/edge_v3/own_calls.py, when it has this signal
        g = own.get(s["id"]) or {}
        if s.get("status") in ("closed", "void"):
            # keep the manual close or void; still copy after-cost figures when they exist
            if g.get("actual"):
                row["net_pct"] = round(g["actual"]["net_pct_est"], 2)
            elif g.get("result") and g["result"].get("status") not in (None, "void", "open"):
                gr = g["result"]
                row["net_r"] = _r(gr.get("net_R"))
                row["net_pct"] = _r(gr.get("net_pct"))
        elif g.get("actual"):
            row["net_pct"] = round(g["actual"]["net_pct_est"], 2)
        elif g.get("result") and g["result"].get("status") not in (None, "void"):
            gr = g["result"]
            row.update(status=gr["status"], result_r=_r(gr.get("gross_R")), result_pct=_r(gr.get("gross_pct")), net_r=_r(gr.get("net_R")), net_pct=_r(gr.get("net_pct")))
            if gr.get("exit_time_ist"):
                row["exit_time_ist"] = gr["exit_time_ist"]
        out.append(row)

    def totals(rows):
        done = [x for x in rows if x["status"] not in ("void",) and not x["status"].startswith("open") and x["result_pct"] is not None]
        return {"signals": len(rows), "void": sum(x["status"] == "void" for x in rows),
                "open": sum(x["status"].startswith("open") for x in rows), "closed": len(done),
                "wins": sum(x["result_pct"] > 0 for x in done), "losses": sum(x["result_pct"] <= 0 for x in done),
                "net_r": round(sum(x["result_r"] or 0 for x in done), 2),
                "r_counted": sum(x["result_r"] is not None for x in done),
                "net_pct": round(sum(x["result_pct"] for x in done), 2),
                "net_r_after_costs": round(sum(x.get("net_r") or 0 for x in done), 2),
                "net_pct_after_costs": round(sum(x["net_pct"] if x.get("net_pct") is not None else x["result_pct"] for x in done), 2),
                "wins_after_costs": sum((x["net_pct"] if x.get("net_pct") is not None else x["result_pct"]) > 0 for x in done)}

    sent = [x for x in out if x["group"] in ("chat", "meter", "call")]
    rec = {"built_at_ist": ist(time.time() * 1000), "label": "paper / untested, not advice",
           "method": "Graded on public Hyperliquid candles (1h; 15m for scalp setups) that open after the signal. If a candle touches the stop and a target, the stop counts first. Half comes off at TP1 and the stop moves to entry; the rest runs to TP2 or the time stop (48h for meter calls, 4h for scalp setups). R = move divided by the entry-to-stop distance. % = price move in the signal's direction. R and % are shown before costs and, where graded, after costs (net: taker fees 0.045% a side, slippage, real funding; 5-minute candles). Chat trades without a recorded stop show % only. Open signals are marked to the last candle close and are not in the totals.",
           "totals": totals(sent), "totals_scalp": totals([x for x in out if x["group"] == "scalp"]), "rows": out}
    cols = ["time_ist", "group", "coin", "side", "source", "entry", "stop", "tp1", "tp2", "exit", "status", "result_r", "result_pct", "net_r", "net_pct", "note", "id"]
    for base in (D(), os.path.join(ROOT, "site", "data")):
        with open(os.path.join(base, "signal_record.json"), "w") as f:
            json.dump(rec, f, indent=1)
        with open(os.path.join(base, "signal_record.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(out)
    print(json.dumps(rec["totals"]), json.dumps(rec["totals_scalp"]))


if __name__ == "__main__":
    main()
