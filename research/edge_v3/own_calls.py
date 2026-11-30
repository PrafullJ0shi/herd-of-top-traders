"""Our own calls, graded (docs/edge-v3-prereg.md, "Our own calls"). Reads data/signal_manual.json (chat signals) and data/signal_record.json
(built by scripts/signal_record.py; read only, never written here). Grades each signal from public Hyperliquid 5-minute candles with the
rules recorded in the signal, before costs (as the site does) and after costs (taker 0.045% per side, slippage HYPE 0.03% / SOL 0.02%,
real hourly funding). Chat trades without a recorded stop get their actual fill-to-fill result plus a clearly marked PX counterfactual
(stop 1.5 x ATR(14) of 1h candles at the signal time, TP1 2R half off, stop to entry, TP2 4R, 48h).  Writes data/own_calls_grade.json.

  python -m research.edge_v3.own_calls
"""
from __future__ import annotations
import datetime as dt, json, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; API = "https://api.hyperliquid.xyz/info"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30)); FEE = 0.00045; SLIP = {"HYPE": 0.0003, "SOL": 0.0002}
_c: dict = {}


def post(body):
    req = urllib.request.Request(API, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def candles(coin, iv, start):
    k = (coin, iv)
    if k not in _c:
        now = int(time.time() * 1000)
        _c[k] = [(int(x["t"]), float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"])) for x in
                 post({"type": "candleSnapshot", "req": {"coin": coin, "interval": iv, "startTime": start, "endTime": now}})]
    return _c[k]


def funding(coin, start):
    k = ("f", coin)
    if k not in _c: _c[k] = {int(round(int(x["time"]) / 3600000)): float(x["fundingRate"]) for x in post({"type": "fundingHistory", "coin": coin, "startTime": start})}
    return _c[k]


def atr1h(coin, t_ms, start):
    hs = [x for x in candles(coin, "1h", start) if x[0] + 3600000 <= t_ms]
    if len(hs) < 15: return None
    tr = [max(h, pc) - min(l, pc) for (_, _, h, l, _), (_, _, _, _, pc) in zip(hs[1:], hs[:-1])]
    a = sum(tr[:14]) / 14
    for x in tr[14:]: a = (a * 13 + x) / 14
    return a


def walk(coin, side, entry, stop, tp1, tp2, t_ms, hours, start, single_tp=False):
    """5m bars opening at or after the signal minute. Stop first on a shared bar. Half at TP1 then stop to entry, rest at TP2 (or all at TP1
    when there is no TP2). Returns gross and net % of notional, R (gross, net), status, exit time, legs."""
    s = 1 if side in ("LONG", "BUY") else -1; slip = SLIP[coin]; risk = abs(entry - stop); fr = funding(coin, start)
    bars = [x for x in candles(coin, "5m", start) if x[0] >= t_ms - t_ms % 60000]
    end = t_ms + int(hours * 3600000); legs = []; w = 1.0; got1 = False; cur = stop; status = "open"; fund = 0.0; t_exit = None
    for t0, o, h, l, c in bars:
        if t0 >= end:
            legs.append((w, c_prev, "time", True)); w = 0; status = "time stop"; t_exit = t0; break
        hit = (l <= cur) if s > 0 else (h >= cur)
        if hit:
            px = min(o, cur) if s > 0 else max(o, cur); legs.append((w, px, "stop" if not got1 else "breakeven", True)); w = 0
            status = "stopped" if not got1 else "TP1 then breakeven"; t_exit = t0; break
        if tp1 is not None and not got1 and ((h >= tp1) if s > 0 else (l <= tp1)):
            if tp2 is None or single_tp:
                legs.append((w, tp1, "tp1", False)); w = 0; status = "TP1"; t_exit = t0; break
            legs.append((0.5, tp1, "tp1", False)); w = 0.5; got1 = True
        if got1 and tp2 is not None and ((h >= tp2) if s > 0 else (l <= tp2)):
            legs.append((w, tp2, "tp2", False)); w = 0; status = "TP2"; t_exit = t0; break
        if (t0 + 300000) % 3600000 == 0: fund += w * s * fr.get((t0 + 300000) // 3600000, 0.0)
        if got1: cur = entry
        c_prev = c
    last = bars[-1][4] if bars else entry
    gross = sum(q * s * (px / entry - 1) for q, px, _, _ in legs)
    open_w = w
    if open_w > 0: gross += open_w * s * (last / entry - 1)
    fees = FEE * (1 + sum(q for q, *_ in legs)) + sum(q * slip for q, _, _, taker in legs if taker) + slip
    net = gross - fees - fund
    return {"status": status, "exit_time_ist": ist(t_exit) if t_exit else None, "gross_pct": round(100 * gross, 3), "net_pct": round(100 * net, 3),
            "gross_R": round(gross * entry / risk, 3), "net_R": round(net * entry / risk, 3), "funding_pct": round(100 * fund, 4),
            "legs": [{"part": q, "px": round(px, 5), "why": why} for q, px, why, _ in legs], "open_part": open_w}


def ist(ms): return dt.datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b %Y, %H:%M IST")


def main() -> None:
    man = json.loads((ROOT / "data/signal_manual.json").read_text())["rows"]
    rec = json.loads((ROOT / "data/signal_record.json").read_text())["rows"] if (ROOT / "data/signal_record.json").exists() else []
    seen = {r["id"] for r in man}; sigs = [dict(r, group="chat") for r in man] + [r for r in rec if r["id"] not in seen]
    start = min(r["t_ms"] for r in sigs) - 20 * 86400000; out = []
    for r in sorted(sigs, key=lambda r: r["t_ms"]):
        coin, side, e = r["coin"], r["side"], r.get("entry"); g = {"id": r["id"], "group": r.get("group"), "time_ist": ist(r["t_ms"]), "coin": coin, "side": side,
                                                                    "entry": e, "stop": r.get("stop"), "tp1": r.get("tp1"), "tp2": r.get("tp2"), "source": r.get("source")}
        if r.get("status") == "void" or e is None:
            g["result"] = {"status": "void", "why": r.get("note")}; out.append(g); continue
        hours = r.get("time_stop_h") or (4 if r.get("group") == "scalp" else 48)
        if r.get("stop"):
            g["result"] = walk(coin, side, e, r["stop"], r.get("tp1"), r.get("tp2"), r["t_ms"], hours, start)
        if r.get("exit") is not None:
            s = 1 if side in ("LONG", "BUY") else -1; gp = s * (r["exit"] / e - 1); fr = funding(coin, start)
            fund = sum(s * v for h, v in fr.items() if r["t_ms"] < h * 3600000 <= r["exit_t_ms"])
            g["actual"] = {"exit": r["exit"], "exit_time_ist": ist(r["exit_t_ms"]), "gross_pct": round(100 * gp, 3),
                           "net_pct_est": round(100 * (gp - 2 * FEE - 2 * SLIP[coin] - fund), 3), "note": "actual fills; net assumes taker both sides"}
        if not r.get("stop"):
            a = atr1h(coin, r["t_ms"], start); s = 1 if side in ("LONG", "BUY") else -1
            if a:
                st = e - s * 1.5 * a
                g["px_counterfactual"] = {"label": "COUNTERFACTUAL, not what was traded", "atr_1h": round(a, 5), "stop": round(st, 5),
                                          "tp1": round(e + s * 3 * a, 5), "tp2": round(e + s * 6 * a, 5),
                                          **walk(coin, side, e, st, e + s * 3 * a, e + s * 6 * a, r["t_ms"], 48, start)}
        out.append(g)
    tot = {"verdict": "track record only; no verdict before 30 graded calls"}
    for grp in sorted({g["group"] for g in out}):
        rows = [g for g in out if g["group"] == grp]
        done = [g for g in rows if g.get("result", {}).get("status") not in (None, "void", "open") and g["result"].get("net_R") is not None]
        tot[grp] = {"signals": len(rows), "void": sum(g.get("result", {}).get("status") == "void" for g in rows),
                    "open": sum(g.get("result", {}).get("status") == "open" for g in rows), "graded_with_R": len(done),
                    "wins": sum(g["result"]["net_R"] > 0 for g in done), "net_R_sum": round(sum(g["result"]["net_R"] for g in done), 3),
                    "gross_R_sum": round(sum(g["result"]["gross_R"] for g in done), 3),
                    "actual_trades": sum("actual" in g for g in rows), "actual_gross_pct_sum": round(sum(g["actual"]["gross_pct"] for g in rows if "actual" in g), 3),
                    "actual_net_pct_est_sum": round(sum(g["actual"]["net_pct_est"] for g in rows if "actual" in g), 3),
                    "px_counterfactual_net_R": [g["px_counterfactual"]["net_R"] for g in rows if "px_counterfactual" in g]}
    res = {"built_at_ist": ist(int(time.time() * 1000)), "method": __doc__.split("\n\n")[0], "totals": tot, "rows": out}
    (ROOT / "data/own_calls_grade.json").write_text(json.dumps(res, indent=1)); print(json.dumps(tot, indent=1))


if __name__ == "__main__":
    main()
