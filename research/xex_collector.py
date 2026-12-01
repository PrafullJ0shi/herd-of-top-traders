"""Cross-exchange positioning collector for HYPE and SOL perps (keyless public APIs). Resumable; SQLite at data/xex/xex.sqlite.

Sources reachable from the box: OKX, Gate, Bitget, Hyperliquid (Binance answers 451 and Bybit 403 from this location; their
funding is still logged through Hyperliquid's public predictedFundings). Every cycle each paginated endpoint is read backwards
from now until it overlaps what is stored (first run = full backfill, after downtime = gap fill), then the loop sleeps 5 min.

  python -m research.xex_collector            # run forever
  python -m research.xex_collector --once     # one cycle, then exit
  python -m research.xex_collector --status   # write data/xex_status.json only

Timestamps: ms UTC, period START as the exchange gives it. The current period can be incomplete; rows are upserted, so the
stored value becomes final once the period closes. Consumers must only use a row from ts + period + 5 min (see edge v6 prereg).
"""
from __future__ import annotations
import argparse, json, sqlite3, time, traceback
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]; DBP = ROOT / "data/xex/xex.sqlite"; STATUS = ROOT / "data/xex_status.json"
COINS = ("HYPE", "SOL"); POLL = 300
S = requests.Session(); S.headers["User-Agent"] = "herd-of-top-traders research collector"


def db():
    con = sqlite3.connect(DBP, timeout=60); con.execute("pragma journal_mode=wal")
    con.execute("""create table if not exists obs (src text, coin text, metric text, period text, ts integer, value real,
                   fetched integer, primary key (src, coin, metric, period, ts))""")
    con.execute("""create table if not exists liq (src text, coin text, ts integer, side text, px real, sz real,
                   primary key (src, coin, ts, side, px, sz))""")
    con.execute("create table if not exists candles (coin text, ts integer, o real, h real, l real, c real, v real, primary key (coin, ts))")
    con.execute("create table if not exists errors (ts integer, where_ text, msg text)")
    return con


def get(u, **p):
    for k in range(4):
        try:
            r = S.get(u, params=p, timeout=20)
            if r.status_code == 429: time.sleep(2 + 3 * k); continue
            return r.json()
        except Exception:
            time.sleep(1 + 2 * k)
    raise RuntimeError(f"GET failed {u}")


def post(body):
    for k in range(4):
        try:
            r = S.post("https://api.hyperliquid.xyz/info", json=body, timeout=20)
            if r.status_code == 429: time.sleep(2 + 3 * k); continue
            return r.json()
        except Exception:
            time.sleep(1 + 2 * k)
    raise RuntimeError(f"HL post failed {body.get('type')}")


def put(con, rows):
    now = int(time.time() * 1000)
    con.executemany("insert or replace into obs values (?,?,?,?,?,?,?)", [(*r, now) for r in rows]); con.commit()


def last_ts(con, src, coin, metric, period):
    r = con.execute("select max(ts) from obs where src=? and coin=? and metric=? and period=?", (src, coin, metric, period)).fetchone()[0]
    return r or 0


def page_back(con, fetch, src, coin, key_metric, period, max_pages=80):
    """fetch(end_ms or None) -> rows; walk back until overlap with stored rows or no older data."""
    known = last_ts(con, src, coin, key_metric, period); end = None; prev = None; n = 0
    for _ in range(max_pages):
        rows = fetch(end)
        if not rows: break
        put(con, rows); n += len(rows)
        mn = min(r[4] for r in rows)
        if mn <= known or (prev is not None and mn >= prev): break
        prev = mn; end = mn; time.sleep(0.12)
    return n


# ------------------------------------------------------------------ OKX
OKX = "https://www.okx.com/api/v5"
OKX_EP = {  # endpoint -> metric names for the columns after ts
    "contracts/open-interest-history": ("oi_contracts", "oi_ccy", "oi_usd"),
    "contracts/long-short-account-ratio-contract": ("acct_ratio",),
    "contracts/long-short-account-ratio-contract-top-trader": ("top_acct_ratio",),
    "contracts/long-short-position-ratio-contract-top-trader": ("top_pos_ratio",),
    "taker-volume-contract": ("taker_sell", "taker_buy"),
}


def okx(con, coin):
    inst = f"{coin}-USDT-SWAP"; n = 0
    for ep, names in OKX_EP.items():
        for per in ("5m", "1H"):
            def fetch(end, ep=ep, names=names, per=per):
                p = dict(instId=inst, period=per, limit=100)
                if end: p["end"] = end
                j = get(f"{OKX}/rubik/stat/{ep}", **p); out = []
                for x in j.get("data") or []:
                    for k, nm in enumerate(names): out.append(("okx", coin, nm, per, int(x[0]), float(x[k + 1])))
                return out
            n += page_back(con, fetch, "okx", coin, names[0], per)
    def ffetch(end):
        p = dict(instId=inst, limit=100)
        if end: p["after"] = end
        j = get(f"{OKX}/public/funding-rate-history", **p)
        return [("okx", coin, "funding", "settle", int(x["fundingTime"]), float(x["realizedRate"] or x["fundingRate"])) for x in j.get("data") or []]
    n += page_back(con, ffetch, "okx", coin, "funding", "settle", max_pages=30)
    j = get(f"{OKX}/public/liquidation-orders", instType="SWAP", uly=f"{coin}-USDT", state="filled", limit=100)
    rows = [("okx", coin, int(d["ts"]), d["posSide"], float(d["bkPx"]), float(d["sz"])) for x in j.get("data") or [] for d in x.get("details", [])]
    con.executemany("insert or ignore into liq values (?,?,?,?,?,?)", rows); con.commit()
    return n + len(rows)


# ------------------------------------------------------------------ Gate
GATE = "https://api.gateio.ws/api/v4/futures/usdt"
GATE_F = ("lsr_taker", "lsr_account", "long_liq_usd", "short_liq_usd", "open_interest", "open_interest_usd", "mark_price",
          "top_lsr_account", "top_lsr_size", "long_liq_size", "short_liq_size")


def gate(con, coin):
    c = f"{coin}_USDT"; n = 0
    for per, iv, step in (("5m", "5m", 300), ("1H", "1h", 3600)):
        def fetch(end, iv=iv, step=step, per=per):
            to = (end // 1000 - 1) if end else int(time.time())
            frm = max(to - 100 * step, int(time.time()) - 179 * 86400)
            if frm >= to: return []
            j = get(f"{GATE}/contract_stats", contract=c, interval=iv, **{"from": frm}, limit=100)
            if not isinstance(j, list): return []
            out = []
            for x in j:
                if x["time"] > to: continue
                for nm in GATE_F:
                    if x.get(nm) is not None: out.append(("gate", coin, nm, per, int(x["time"]) * 1000, float(x[nm])))
            return out
        n += page_back(con, fetch, "gate", coin, "open_interest_usd", per, max_pages=500)
    def ffetch(end):
        to = (end // 1000 - 1) if end else int(time.time()); frm = max(to - 100 * 3600 * 8, int(time.time()) - 179 * 86400)
        if frm >= to: return []
        j = get(f"{GATE}/funding_rate", contract=c, **{"from": frm, "to": to}, limit=1000)
        return [("gate", coin, "funding", "settle", int(x["t"]) * 1000, float(x["r"])) for x in j] if isinstance(j, list) else []
    n += page_back(con, ffetch, "gate", coin, "funding", "settle", max_pages=40)
    return n


# ------------------------------------------------------------------ Bitget (recent ~30 points only: forward)
BG = "https://api.bitget.com/api/v2/mix/market"


def bitget(con, coin):
    sym = f"{coin}USDT"; rows = []
    for ep, cols in (("account-long-short", ("longShortAccountRatio",)), ("position-long-short", ("longShortPositionRatio",)),
                     ("taker-buy-sell", ("buyVolume", "sellVolume")), ("long-short", ("longShortRatio",))):
        j = get(f"{BG}/{ep}", symbol=sym, period="5m")
        for x in j.get("data") or []:
            for col in cols:
                if col in x: rows.append(("bitget", coin, f"{ep}:{col}", "5m", int(x["ts"]), float(x[col])))
    j = get(f"{BG}/open-interest", symbol=sym, productType="usdt-futures")
    d = (j.get("data") or {}); oil = d.get("openInterestList") or []
    if oil: rows.append(("bitget", coin, "oi_snapshot", "snap", int(d["ts"]) // 300000 * 300000, float(oil[0]["size"])))
    j = get(f"{BG}/history-fund-rate", symbol=sym, productType="usdt-futures", pageSize=100)
    rows += [("bitget", coin, "funding", "settle", int(x["fundingTime"]), float(x["fundingRate"])) for x in j.get("data") or []]
    put(con, rows); return len(rows)


# ------------------------------------------------------------------ Hyperliquid
def hyperliquid(con):
    n = 0; now = int(time.time() * 1000); bucket = now // 300000 * 300000
    meta, ctx = post({"type": "metaAndAssetCtxs"}); names = [u["name"] for u in meta["universe"]]; rows = []
    for coin in COINS:
        c = ctx[names.index(coin)]
        for k in ("openInterest", "funding", "markPx", "oraclePx", "premium", "dayNtlVlm"):
            if c.get(k) is not None: rows.append(("hl", coin, k, "snap", bucket, float(c[k])))
        rows.append(("hl", coin, "oi_usd", "snap", bucket, float(c["openInterest"]) * float(c["markPx"])))
    try:
        for coin, venues in post({"type": "predictedFundings"}):
            if coin not in COINS: continue
            for v, d in venues:
                if d:
                    rows.append(("hl_pred", coin, f"{v}:rate", "snap", bucket, float(d["fundingRate"])))
                    rows.append(("hl_pred", coin, f"{v}:interval_h", "snap", bucket, float(d.get("fundingIntervalHours") or 0)))
    except Exception as e:
        log(con, "hl_pred", repr(e))
    put(con, rows); n += len(rows)
    for coin in COINS:
        start = max(last_ts(con, "hl", coin, "funding_hist", "1H") + 1, now - 400 * 86400000)
        while True:
            j = post({"type": "fundingHistory", "coin": coin, "startTime": start})
            if not j: break
            put(con, [("hl", coin, "funding_hist", "1H", int(x["time"]), float(x["fundingRate"])) for x in j]); n += len(j)
            if len(j) < 500: break
            start = int(j[-1]["time"]) + 1; time.sleep(0.15)
        r = con.execute("select max(ts) from candles where coin=?", (coin,)).fetchone()[0]
        start = (r - 2 * 900000) if r else now - 5000 * 900000
        j = post({"type": "candleSnapshot", "req": {"coin": coin, "interval": "15m", "startTime": start, "endTime": now}})
        con.executemany("insert or replace into candles values (?,?,?,?,?,?,?)",
                        [(coin, int(x["t"]), float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"]), float(x["v"])) for x in j]); con.commit(); n += len(j)
    return n


def log(con, where, msg):
    con.execute("insert into errors values (?,?,?)", (int(time.time() * 1000), where, msg[:2000])); con.commit()


def _t(ms): return time.strftime("%Y-%m-%d %H:%M", time.gmtime(ms / 1000))


def status(con):
    now = int(time.time() * 1000)
    out = {"built_utc": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "db": str(DBP.relative_to(ROOT)),
           "unreachable_from_box": {"binance": "HTTP 451 restricted location", "bybit": "HTTP 403 country block",
                                    "coinalyze": "needs a free API key (HTTP 401); not signed up"}, "series": []}
    for src, coin, metric, period, mn, mx, cnt in con.execute(
            "select src, coin, metric, period, min(ts), max(ts), count(*) from obs group by 1,2,3,4 order by 1,2,3,4"):
        out["series"].append({"src": src, "coin": coin, "metric": metric, "period": period, "first_utc": _t(mn), "last_utc": _t(mx),
                              "days": round((mx - mn) / 86400000, 1), "rows": cnt, "stale_min": round((now - mx) / 60000)})
    for coin, mn, mx, cnt in con.execute("select coin, min(ts), max(ts), count(*) from candles group by coin"):
        out["series"].append({"src": "hl", "coin": coin, "metric": "candles", "period": "15m", "first_utc": _t(mn), "last_utc": _t(mx),
                              "days": round((mx - mn) / 86400000, 1), "rows": cnt, "stale_min": round((now - mx) / 60000)})
    for src, coin, mn, mx, cnt in con.execute("select src, coin, min(ts), max(ts), count(*) from liq group by 1,2"):
        out["series"].append({"src": src, "coin": coin, "metric": "liquidation_orders", "period": "event", "first_utc": _t(mn), "last_utc": _t(mx),
                              "days": round((mx - mn) / 86400000, 1), "rows": cnt})
    out["errors_last_24h"] = con.execute("select count(*) from errors where ts > ?", (now - 86400000,)).fetchone()[0]
    STATUS.write_text(json.dumps(out, indent=1))


def cycle(con):
    t = time.time(); got = {}
    jobs = [("hl", lambda: hyperliquid(con))] + [(f"{s}:{c}", (lambda s=s, c=c: {"okx": okx, "gate": gate, "bitget": bitget}[s](con, c)))
                                               for s in ("okx", "gate", "bitget") for c in COINS]
    for name, fn in jobs:
        try: got[name] = fn()
        except Exception as e: log(con, name, traceback.format_exc()); got[name] = f"error {e!r}"[:120]
    status(con)
    print(time.strftime("%Y-%m-%d %H:%M:%S"), f"{time.time()-t:.0f}s", got, flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--once", action="store_true"); ap.add_argument("--status", action="store_true"); a = ap.parse_args()
    DBP.parent.mkdir(parents=True, exist_ok=True); con = db()
    if a.status: status(con); return
    while True:
        t0 = time.time(); cycle(con)
        if a.once: return
        time.sleep(max(10, POLL - (time.time() - t0)))


if __name__ == "__main__":
    main()
