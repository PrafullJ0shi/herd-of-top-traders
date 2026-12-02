"""Forward test of docs/copy-forward-prereg.md: log position changes of a frozen copy set from the live snapshots.

  python -m research.copy_forward --freeze     draw the copy set once (refuses if it exists)
  python -m research.copy_forward --log        append position changes since the last logged row (called from scripts/publish_pages.sh)
  python -m research.copy_forward --status     counts only: wallets, rows, entry events so far (no simulation, no result)
  python -m research.copy_forward --evaluate   trade engine and pass rule; refuses to print a verdict before 1 Apr 2027 00:00 UTC
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, sqlite3, sys, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
OUT = ROOT / "data/copy_forward"; FROZEN = OUT / "frozen.json"; LOGF = OUT / "pos.jsonl"; LAST = OUT / "last.json"; RESULT = OUT / "result.json"
STATE = ROOT / "data/fastbt_cache/signals_state.json"; COINS = ("HYPE", "SOL"); FLAT = 100.0; ENTRY = 2000.0; MOVE = 0.05; BIG = 20_000.0
EVAL_AT = dt.datetime(2027, 4, 1, tzinfo=dt.timezone.utc).timestamp()
FINAL_AT = dt.datetime(2027, 6, 30, tzinfo=dt.timezone.utc).timestamp()
Q15 = 900_000; HOUR = 3_600_000; LAG = 60_000; FEE = 0.00045; K_ATR = 1.5; MAXBARS = 192
SLIP = {"HYPE": 0.0003, "SOL": 0.0002}; URL = "https://api.hyperliquid.xyz/info"


def freeze() -> None:
    if FROZEN.exists(): sys.exit("Already frozen; not redrawing.")
    from research.signals_now import tracked
    from research.meter_v3 import voters_and_counts
    ver, _ = tracked(); voters, _ = voters_and_counts()
    skip = set((ROOT / "private/exclude_addrs.txt").read_text().split()) if (ROOT / "private/exclude_addrs.txt").exists() else set()
    s = sorted(a for a in ver if a in voters and a not in skip)
    OUT.mkdir(parents=True, exist_ok=True)
    FROZEN.write_text(json.dumps({"prereg": "docs/copy-forward-prereg.md", "frozen_unix": time.time(), "n": len(s), "sha256": hashlib.sha256(json.dumps(s).encode()).hexdigest(), "wallets": s}, indent=1))
    print(json.dumps({"copy_set": len(s), "tracked": len(ver), "dropped_by_v3_rules": len([a for a in ver if a not in voters])}))


def log() -> None:
    if not FROZEN.exists() or not STATE.exists(): return
    cs = json.loads(FROZEN.read_text())["wallets"]; st = json.loads(STATE.read_text()); pos, fa = st.get("pos") or {}, st.get("fetched_at") or {}
    last = json.loads(LAST.read_text()) if LAST.exists() else {}; rows = []
    for a in cs:
        if a not in pos or a not in fa: continue
        t = int(fa[a])
        for c in COINS:
            x = float(pos[a].get(c, 0.0)); x = 0.0 if abs(x) < FLAT else x; key = f"{a}|{c}"; p = last.get(key)
            if p is None:
                last[key] = [t, x]                    # first read: baseline only, never an entry event
                continue
            if t <= p[0]: continue
            if (x > 0) != (p[1] > 0) or (x == 0) != (p[1] == 0) or (x != 0 and abs(x - p[1]) / max(abs(p[1]), 1.0) > MOVE):
                rows.append({"t": t, "a": a, "coin": c, "usd": round(x), "prev_usd": round(p[1])})
            last[key] = [t, x]
    if rows:
        with LOGF.open("a") as f:
            for r in rows: f.write(json.dumps(r, separators=(",", ":")) + "\n")
    LAST.write_text(json.dumps(last, separators=(",", ":")))


def _rows() -> list[dict]:
    if not LOGF.exists(): return []
    return [json.loads(ln) for ln in LOGF.open() if ln.strip()]


def is_entry(usd: float, prev: float) -> bool:
    """Prereg: from under $100 (flat) to at least $2,000 on one side, or a flip to at least $2,000 on the new side."""
    return abs(usd) >= ENTRY and (abs(prev) < FLAT or (usd > 0) != (prev > 0))


def entry_events(rows: list[dict]) -> list[dict]:
    ev = []
    for r in rows:
        if r.get("coin") not in COINS: continue
        if is_entry(float(r["usd"]), float(r["prev_usd"])):
            ev.append({"t": int(r["t"]), "a": r["a"], "coin": r["coin"], "side": 1 if float(r["usd"]) > 0 else -1, "usd": abs(float(r["usd"]))})
    ev.sort(key=lambda x: (x["t"], x["a"], x["coin"]))
    return ev


def status() -> dict:
    ev = entry_events(_rows())
    d = {"copy_set": json.loads(FROZEN.read_text())["n"] if FROZEN.exists() else 0, "logged_changes": sum(1 for _ in LOGF.open()) if LOGF.exists() else 0,
         "entry_events": len(ev), "note": "counts only; no simulation and no result before 1 Apr 2027"}
    print(json.dumps(d)); return d


def variant_signals(events: list[dict], variant: str) -> list[dict]:
    """K1 every entry; K2 second wallet of a same-coin same-side pair within 60 minutes; K3 entries of at least $20,000."""
    if variant == "K1": return list(events)
    if variant == "K3": return [e for e in events if e["usd"] >= BIG]
    out, recent = [], []
    for e in events:
        recent = [x for x in recent if e["t"] - x["t"] <= 60 * 60 * 1000 and not (x["coin"] == e["coin"] and x["a"] == e["a"] and x["side"] == e["side"])]
        if any(x["coin"] == e["coin"] and x["side"] == e["side"] and x["a"] != e["a"] for x in recent):
            out.append(e)
        recent.append(e)
    return out


def make_series(candles: list[dict], funding: list[dict]) -> dict | None:
    if not candles: return None
    rows = sorted({int(x["t"]): x for x in candles}.values(), key=lambda x: int(x["t"]))
    t0, t1 = int(rows[0]["t"]), int(rows[-1]["t"])
    if (t1 - t0) % Q15: t1 -= (t1 - t0) % Q15
    ts = np.arange(t0, t1 + Q15, Q15, dtype=np.int64)
    by = {int(x["t"]): x for x in rows}
    o = np.empty(len(ts)); h = np.empty(len(ts)); l = np.empty(len(ts)); c = np.empty(len(ts)); last = float(rows[0]["c"])
    for i, t in enumerate(ts):
        x = by.get(int(t))
        if x is None:
            o[i] = h[i] = l[i] = c[i] = last
        else:
            o[i], h[i], l[i], c[i] = float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"]); last = c[i]
    hb = (ts // HOUR) - int(ts[0] // HOUR); nh = int(hb.max()) + 1
    hh = np.full(nh, -np.inf); hl = np.full(nh, np.inf); hc = np.zeros(nh)
    np.maximum.at(hh, hb, h); np.minimum.at(hl, hb, l); hc[hb] = c
    pc = np.r_[hc[0], hc[:-1]]; tr = np.maximum(hh, pc) - np.minimum(hl, pc)
    atrh = np.full(nh, np.nan)
    if nh >= 14:
        a = float(tr[:14].mean()); atrh[13] = a
        for k in range(14, nh):
            a = (a * 13 + tr[k]) / 14; atrh[k] = a
    # last completed hour strictly before this 15-minute bar opens
    hour_i = (ts // HOUR) - 1 - int(ts[0] // HOUR)
    atr = np.where(hour_i >= 13, atrh[np.clip(hour_i, 0, nh - 1)], np.nan)
    fr = {int(x["time"]) // HOUR: float(x["fundingRate"]) for x in funding}
    close_ms = ts + Q15
    fund = np.array([fr.get(int(t // HOUR), 0.0) if t % HOUR == 0 else 0.0 for t in close_ms])
    return {"ts": ts, "o": o, "h": h, "l": l, "c": c, "atr": atr, "fund": fund}


def sim_market(m: dict, i: int, side: int, slip: float, fee: float = FEE, k: float = K_ATR, maxbars: int = MAXBARS) -> dict | None:
    """Market entry at the open of bar i. Returns a closed-trade dict, or None if still open or not enterable."""
    o, h, l, c, fund, atr = m["o"], m["h"], m["l"], m["c"], m["fund"], m["atr"]
    n = len(o)
    if i < 0 or i >= n or not (atr[i] > 0): return None
    p0 = float(o[i] * (1 + side * slip)); d = float(k * atr[i])
    if d <= 0 or p0 <= 0: return None
    stop = p0 - side * d; tp1 = p0 + side * 2 * d; tp2 = p0 + side * 4 * d
    pnl = 0.0; fees = fee; w = 1.0; got1 = False; last = i + maxbars - 1
    if last >= n: return {"open": True, "entry_t": int(m["ts"][i]), "exit_t": int(m["ts"][-1] + Q15), "side": side}
    for j in range(i, last + 1):
        hit = (l[j] <= stop) if side == 1 else (h[j] >= stop)
        if hit:
            raw = o[j] if ((side == 1 and o[j] <= stop) or (side == -1 and o[j] >= stop)) else stop
            px = raw * (1 - side * slip)
            pnl += w * side * (px / p0 - 1); fees += w * fee; w = 0.0
            return _trade_out(m, i, j, side, p0, d, pnl, fees, "stop")
        if not got1 and ((side == 1 and h[j] >= tp1) or (side == -1 and l[j] <= tp1)):
            pnl += 0.5 * side * (tp1 / p0 - 1); fees += 0.5 * fee; w = 0.5; got1 = True; stop = p0
        if got1 and ((side == 1 and h[j] >= tp2) or (side == -1 and l[j] <= tp2)):
            pnl += w * side * (tp2 / p0 - 1); fees += w * fee; w = 0.0
            return _trade_out(m, i, j, side, p0, d, pnl, fees, "tp2")
        pnl -= w * side * fund[j]
        if j == last:
            px = c[j] * (1 - side * slip)
            pnl += w * side * (px / p0 - 1); fees += w * fee; w = 0.0
            return _trade_out(m, i, j, side, p0, d, pnl, fees, "time")
    return None


def _trade_out(m, i, j, side, p0, d, pnl, fees, how):
    net = pnl - fees
    return {"entry_t": int(m["ts"][i]), "exit_t": int(m["ts"][j] + Q15), "side": side, "R": net / (d / p0), "net": net, "how": how, "i": i, "j": j}


def bar_after(m: dict, detect_ms: int) -> int | None:
    """Index of the first 15-minute bar whose open is at least 1 minute after detection."""
    need = detect_ms + LAG; ts = m["ts"]; i = int(np.searchsorted(ts, need, side="left"))
    return int(i) if i < len(ts) else None


def take_trades(signals: list[dict], market: dict[str, dict]) -> list[dict]:
    """At most one trade per coin per UTC day (day of entry), and one open trade per coin."""
    open_until = {c: 0 for c in COINS}; used_day = set(); out = []
    for s in sorted(signals, key=lambda x: (x["t"], x["a"], x["coin"])):
        m = market.get(s["coin"])
        if m is None: continue
        i = bar_after(m, s["t"])
        if i is None: continue
        entry_t = int(m["ts"][i])
        if entry_t < open_until[s["coin"]]: continue
        day = entry_t // 86_400_000
        if (s["coin"], day) in used_day: continue
        tr = sim_market(m, i, s["side"], SLIP[s["coin"]])
        if tr is None: continue                                  # no ATR or no bar: does not consume the day
        used_day.add((s["coin"], day))
        if tr.get("open"):
            open_until[s["coin"]] = 2**62                        # one open trade per coin; not counted until it closes
            continue
        open_until[s["coin"]] = tr["exit_t"]
        tr.update({"coin": s["coin"], "detect_t": s["t"]}); out.append(tr)
    return out


def daily_R(trades: list[dict], day0: int, day1: int) -> np.ndarray:
    x = np.zeros(day1 - day0 + 1)
    for t in trades:
        d = t["entry_t"] // 86_400_000
        if day0 <= d <= day1: x[d - day0] += t["R"]
    return x


def boot_p(x: np.ndarray, reps: int = 5000, block: float = 5.0, seed: int = 11) -> float:
    n = len(x)
    if n < 5 or x.std() == 0: return 1.0
    rng = np.random.default_rng(seed); y = x - x.mean(); p = 1.0 / block
    idx = np.empty((reps, n), np.int64); idx[:, 0] = rng.integers(0, n, reps)
    jump = rng.random((reps, n)) < p; newi = rng.integers(0, n, (reps, n))
    for t in range(1, n): idx[:, t] = np.where(jump[:, t], newi[:, t], (idx[:, t - 1] + 1) % n)
    return float((np.sum(y[idx].mean(1) >= x.mean()) + 1) / (reps + 1))


def white_spa(series: list[np.ndarray], reps: int = 2000, block: float = 5.0, seed: int = 13) -> tuple[float, float]:
    X = np.vstack(series); k, n = X.shape
    if n < 5 or not np.any(X.std(1)): return 1.0, 1.0
    rng = np.random.default_rng(seed); p = 1.0 / block
    idx = np.empty((reps, n), np.int64); idx[:, 0] = rng.integers(0, n, reps)
    jump = rng.random((reps, n)) < p; newi = rng.integers(0, n, (reps, n))
    for t in range(1, n): idx[:, t] = np.where(jump[:, t], newi[:, t], (idx[:, t - 1] + 1) % n)
    mu = X.mean(1); Bm = np.stack([X[:, ix].mean(1) for ix in idx])
    stat = (np.sqrt(n) * mu).max(); wrc = (np.sqrt(n) * (Bm - mu)).max(1)
    p_white = float((np.sum(wrc >= stat) + 1) / (reps + 1))
    om = np.sqrt(n) * Bm.std(0); om = np.where(om > 0, om, np.inf)
    T = max(0.0, float((np.sqrt(n) * mu / om).max()))
    gc = np.where(np.sqrt(n) * mu / om <= -np.sqrt(2 * np.log(np.log(max(n, 3)))), mu, 0.0)
    Ts = np.maximum(0.0, (np.sqrt(n) * (Bm - mu + gc) / om).max(1))
    p_spa = float((np.sum(Ts >= T) + 1) / (reps + 1))
    return p_white, p_spa


def perm_p(trades: list[dict], market: dict, t0: int, t1: int, reps: int = 500, seed: int = 17) -> float:
    if len(trades) < 5 or t1 <= t0: return 1.0
    rng = np.random.default_rng(seed); actual = float(np.mean([t["R"] for t in trades])); ge = 0
    specs = [(t["coin"], t["side"]) for t in trades]
    for _ in range(reps):
        times = rng.integers(t0, t1, len(specs))
        ev = [{"t": int(tm), "a": f"p{k}", "coin": c, "side": s, "usd": ENTRY} for k, (tm, (c, s)) in enumerate(zip(times, specs))]
        sim = take_trades(ev, market)
        m = float(np.mean([t["R"] for t in sim])) if sim else -np.inf
        ge += int(m >= actual)
    return float((ge + 1) / (reps + 1))


def _post(body: dict):
    import httpx
    r = httpx.post(URL, json=body, timeout=60); r.raise_for_status(); return r.json()


def fetch_market(start_ms: int, end_ms: int) -> dict[str, dict]:
    """Public Hyperliquid 15-minute candles and hourly funding, paged. Used only at evaluate time."""
    out = {}
    for coin in COINS:
        candles, t = [], start_ms
        while t < end_ms:
            page = _post({"type": "candleSnapshot", "req": {"coin": coin, "interval": "15m", "startTime": t, "endTime": end_ms}})
            if not page: break
            candles.extend(page)
            last = int(page[-1]["t"])
            if last <= t or len(page) < 1000: break
            t = last + Q15; time.sleep(0.15)
        funding, t = [], start_ms
        while t < end_ms:
            page = _post({"type": "fundingHistory", "coin": coin, "startTime": t})
            if not page: break
            funding.extend(x for x in page if int(x["time"]) <= end_ms)
            last = int(page[-1]["time"])
            if last <= t or len(page) < 100: break
            t = last + 1; time.sleep(0.15)
        out[coin] = make_series(candles, funding)
    return {c: m for c, m in out.items() if m is not None}


def _judge(tr: list[dict], x: np.ndarray, p_boot: float, p_perm: float, p_white: float, p_spa: float, now: float) -> dict:
    n = len(tr); mid = n // 2
    r = [t["R"] for t in tr]; net = [t["net"] for t in tr]
    half = [float(sum(r[:mid])), float(sum(r[mid:]))] if n else [0.0, 0.0]
    enough = n >= 30
    checks = {
        "closed_ge_30": enough,
        "mean_R_gt_0": enough and float(np.mean(r)) > 0,
        "total_net_pct_gt_0": enough and float(sum(net)) > 0,
        "each_half_total_R_gt_0": enough and half[0] > 0 and half[1] > 0,
        "bootstrap_p_lt_0.05_over_3": enough and p_boot < 0.05 / 3,
        "perm_p_lt_0.05": enough and p_perm < 0.05,
        "white_rc_p_lt_0.05": enough and p_white < 0.05,
        "hansen_spa_p_lt_0.05": enough and p_spa < 0.05,
    }
    if not enough:
        verdict = "dead" if now >= FINAL_AT else "not enough trades"
    else:
        verdict = "pass" if all(checks.values()) else "fail"
    return {"closed": n, "mean_R": float(np.mean(r)) if n else None, "total_R": float(sum(r)) if n else 0.0,
            "net_pct_total": float(sum(net) * 100) if n else 0.0, "half_total_R": half, "bootstrap_p": p_boot, "perm_p": p_perm,
            "checks": checks, "verdict": verdict}


def evaluate() -> None:
    if time.time() < EVAL_AT:
        sys.exit("Not before 1 Apr 2027 00:00 UTC (preregistered first read).")
    if RESULT.exists(): sys.exit("Already evaluated once; not rerunning.")
    fr = json.loads(FROZEN.read_text()); ev = entry_events(_rows())
    t0 = int(fr["frozen_unix"] * 1000); now_ms = int(time.time() * 1000)
    market = fetch_market(t0 - 20 * 86_400_000, now_ms)
    ends = [int(m["ts"][-1]) for m in market.values()]
    day0 = t0 // 86_400_000; day1 = (max(ends) if ends else now_ms) // 86_400_000
    variants, series = {}, []
    for name in ("K1", "K2", "K3"):
        tr = take_trades(variant_signals(ev, name), market)
        variants[name] = tr
        series.append(daily_R(tr, day0, day1))
    p_white, p_spa = white_spa(series)
    win0, win1 = t0, (max(ends) if ends else now_ms)
    out = {"prereg": "docs/copy-forward-prereg.md", "first_read": "2027-04-01", "final_read": "2027-06-30",
           "copy_set": fr["n"], "entry_events": len(ev), "white_rc_p": p_white, "hansen_spa_p": p_spa, "variants": {}}
    now = time.time()
    for name, tr in variants.items():
        x = daily_R(tr, day0, day1)
        out["variants"][name] = _judge(tr, x, boot_p(x), perm_p(tr, market, win0, win1), p_white, p_spa, now)
    RESULT.write_text(json.dumps(out, indent=1, default=str)); print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true"); ap.add_argument("--log", action="store_true")
    ap.add_argument("--status", action="store_true"); ap.add_argument("--evaluate", action="store_true")
    a = ap.parse_args()
    freeze() if a.freeze else log() if a.log else status() if a.status else evaluate() if a.evaluate else None
