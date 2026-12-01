"""Edge v6 forward paper tracker (research/prereg/edge-v6-prereg.md). Reads data/xex/xex.sqlite, writes data/edge_v6_forward.json.
No pings, no orders: a log only.   python -m research.edge_v6.forward
"""
from __future__ import annotations
import json, sqlite3, time, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[2]; DBP = ROOT / "data/xex/xex.sqlite"; OUT = ROOT / "data/edge_v6_forward.json"
COINS = ("HYPE", "SOL"); SLIP = {"HYPE": 0.0003, "SOL": 0.0002}; FEE = 0.00045; MAXBARS = 192; OFF, VALID, K = 0.25, 4, 1.5
HOUR = 3_600_000; Q15 = 900_000; LAG = 5 * 60_000; WIN, MINP = 720, 600
START = int(dt.datetime(2026, 11, 18, tzinfo=dt.timezone.utc).timestamp() * 1000)
FIRST_READ = dt.date(2027, 1, 15); FINAL_READ = dt.date(2027, 3, 31); PREREG_COMMIT = "a275a7b"
VARIANTS = ("X1", "X2", "X3", "X4", "X5", "X6")


@njit(cache=True)
def sim_limit(o, h, l, c, fund, atr, i, side, k, slip, fee, maxbars, off, valid):
    """Same PXL engine as edge v5. Returns R, last bar, net, fill bar (-1 unfilled), done flag (0 = still open / pending at data end)."""
    n = len(o)
    if i + 1 >= n or not (atr[i] > 0): return np.nan, i, np.nan, -1, 0
    L = c[i] - side * off * atr[i]; e = -1; p0 = 0.0; jend = min(i + valid, n - 1)
    for j in range(i + 1, jend + 1):
        if side == 1:
            if o[j] <= L: p0 = o[j]; e = j; break
            if l[j] < L: p0 = L; e = j; break
        else:
            if o[j] >= L: p0 = o[j]; e = j; break
            if h[j] > L: p0 = L; e = j; break
    if e < 0: return np.nan, jend, np.nan, -1, 1 if i + valid <= n - 1 else 0
    d = k * atr[i]; stop = p0 - side * d; tp1 = p0 + side * 2 * d; tp2 = p0 + side * 4 * d
    pnl = 0.0; fees = fee; w = 1.0; got1 = False; full = e + maxbars - 1; last = min(full, n - 1); j = e
    while j <= last:
        hit = (l[j] <= stop) if side == 1 else (h[j] >= stop)
        if hit:
            if j == e: px = stop
            else: px = min(o[j], stop) if side == 1 else max(o[j], stop)
            pnl += w * side * (px * (1 - side * slip) / p0 - 1); fees += w * fee; w = 0.0; break
        if j > e:
            if not got1 and ((side == 1 and h[j] >= tp1) or (side == -1 and l[j] <= tp1)):
                pnl += 0.5 * side * (tp1 / p0 - 1); fees += 0.5 * fee; w = 0.5; got1 = True
            if got1 and ((side == 1 and h[j] >= tp2) or (side == -1 and l[j] <= tp2)):
                pnl += w * side * (tp2 / p0 - 1); fees += w * fee; w = 0.0; break
        pnl -= w * side * fund[j]
        if j == last:
            if last < full: return np.nan, j, np.nan, e, 0          # data ends before the time stop: still open
            pnl += w * side * (c[j] * (1 - side * slip) / p0 - 1); fees += w * fee; w = 0.0; break
        if got1: stop = p0
        j += 1
    net = pnl - fees
    return net / (d / p0), j, net, e, 1


def load(con):
    now = int(time.time() * 1000)
    obs = pd.read_sql("select src, coin, metric, period, ts, value from obs where period in ('1H', 'settle')", con)
    cd = pd.read_sql("select * from candles", con); M = {}
    hl_f = obs[(obs.src == "hl") & (obs.metric == "funding_hist")]
    for coin in COINS:
        x = cd[cd.coin == coin].sort_values("ts"); x = x[x.ts + Q15 <= now]          # completed bars only
        grid = np.arange(x.ts.min(), x.ts.max() + Q15, Q15); x = x.set_index("ts").reindex(grid); x["c"] = x["c"].ffill()
        for k in "ohl": x[k] = x[k].fillna(x["c"])
        o, h, l, c = (x[k].to_numpy(float) for k in "ohlc")
        hb = (grid // HOUR) - grid[0] // HOUR; nh = hb.max() + 1
        hh = np.full(nh, -np.inf); hl = np.full(nh, np.inf); hc = np.zeros(nh)
        np.maximum.at(hh, hb, h); np.minimum.at(hl, hb, l); hc[hb] = c
        pc = np.r_[hc[0], hc[:-1]]; tr = np.maximum(hh, pc) - np.minimum(hl, pc)
        atrh = np.full(nh, np.nan); a = tr[:14].mean(); atrh[13] = a
        for k in range(14, nh): a = (a * 13 + tr[k]) / 14; atrh[k] = a
        last_done = (grid + Q15) // HOUR - 1 - grid[0] // HOUR
        atr = np.where(last_done >= 0, atrh[np.clip(last_done, 0, None)], np.nan)
        f = hl_f[hl_f.coin == coin]; fr = dict(zip((f.ts // HOUR).astype(int), f.value))
        close_ms = grid + Q15
        fund = np.array([fr.get(int(t // HOUR), 0.0) if t % HOUR == 0 else 0.0 for t in close_ms])
        M[coin] = dict(ts=grid, o=o, h=h, l=l, c=c, atr=atr, fund=fund)
    return obs, M


def hourly(obs, src, coin, metric):
    x = obs[(obs.src == src) & (obs.coin == coin) & (obs.metric == metric) & (obs.period == "1H")]
    return x.set_index("ts")["value"].sort_index()


def trail_z(s):
    mu = s.shift(1).rolling(WIN, min_periods=MINP).mean(); sd = s.shift(1).rolling(WIN, min_periods=MINP).std()
    return (s - mu) / sd.where(sd > 0)


def trail_pct(s):
    v = s.to_numpy(float); out = np.full(len(v), np.nan)
    for k in range(len(v)):
        w = v[max(0, k - WIN):k]; w = w[np.isfinite(w)]
        if len(w) >= MINP and np.isfinite(v[k]): out[k] = (w <= v[k]).mean()
    return pd.Series(out, index=s.index)


def settled_hourly(obs, src, coin, t):
    x = obs[(obs.src == src) & (obs.coin == coin) & (obs.metric == "funding") & (obs.period == "settle")].sort_values("ts")
    ts = x.ts.to_numpy(); v = x.value.to_numpy(); k = np.searchsorted(ts, t, side="right") - 1
    out = np.full(len(t), np.nan); ok = k >= 1
    gap = (ts[np.clip(k, 1, None)] - ts[np.clip(k - 1, 0, None)]) / HOUR
    out[ok] = v[k[ok]] / np.where(gap[ok] > 0, gap[ok], np.nan); return out


def signals(obs, M, coin):
    m = M[coin]; ts = m["ts"]; hours = ts[ts % HOUR == 0]
    feat_h = hours - HOUR                                   # hour row usable at decision H:15 (start H-1; ready at H:05)
    def at(s): return s.reindex(feat_h).to_numpy(float)
    def zlog(src, metric):
        s = hourly(obs, src, coin, metric); s = np.log(s.where(s > 0)); return trail_z(s)
    za = (zlog("okx", "acct_ratio") + zlog("gate", "lsr_account")) / 2
    zt = (zlog("okx", "top_pos_ratio") + zlog("gate", "top_lsr_size")) / 2
    oi = (hourly(obs, "okx", coin, "oi_usd") + hourly(obs, "gate", coin, "open_interest_usd")).dropna()
    oi = oi.reindex(np.arange(oi.index.min(), oi.index.max() + HOUR, HOUR)); g = oi / oi.shift(4) - 1; gp = trail_pct(g)
    ll = hourly(obs, "gate", coin, "long_liq_usd"); ls = hourly(obs, "gate", coin, "short_liq_usd")
    llp, lsp = trail_pct(ll), trail_pct(ls)
    dec_t = hours + Q15                                       # decision time H:15
    hl_now = np.full(len(hours), np.nan)
    f = obs[(obs.src == "hl") & (obs.coin == coin) & (obs.metric == "funding_hist")].sort_values("ts")
    k = np.searchsorted(f.ts.to_numpy(), dec_t, side="right") - 1; ok = k >= 0; hl_now[ok] = f.value.to_numpy()[k[ok]]
    s6 = pd.Series(hl_now - (settled_hourly(obs, "okx", coin, dec_t) + settled_hourly(obs, "gate", coin, dec_t)) / 2, index=hours)
    s6p = trail_pct(s6)
    idx = np.searchsorted(ts, hours)                          # decision bar index (bar starting at H)
    c = m["c"]; c16 = np.r_[np.full(16, np.nan), c[:-16]]; mv = (c / c16 - 1)[idx]
    conds = {
        "X1": (at(za) <= -2, at(za) >= 2),
        "X2": (at(zt - za) >= 2, at(zt - za) <= -2),
        "X3": ((at(gp) >= 0.99) & (mv < 0), (at(gp) >= 0.99) & (mv > 0)),
        "X4": ((at(gp) <= 0.01) & (mv < 0), (at(gp) <= 0.01) & (mv > 0)),
        "X5": ((at(lsp) >= 0.99) & (at(ls) > 0), (at(llp) >= 0.99) & (at(ll) > 0)),
        "X6": (s6p.to_numpy() <= 0.05, s6p.to_numpy() >= 0.95),
    }
    out = {}
    for v, (lo, sh) in conds.items():
        lo = np.nan_to_num(lo.astype(float)).astype(bool); sh = np.nan_to_num(sh.astype(float)).astype(bool)
        el = lo & ~np.r_[False, lo[:-1]]; es = sh & ~np.r_[False, sh[:-1]]; both = el & es; el &= ~both; es &= ~both
        keep = hours >= START
        sel = np.where((el | es) & keep)[0]
        out[v] = (idx[sel], np.where(el[sel], 1, -1))
    cover = {"za": int(np.isfinite(at(za)[hours >= START]).sum()), "zt": int(np.isfinite(at(zt)[hours >= START]).sum()),
             "oi_pct": int(np.isfinite(at(gp)[hours >= START]).sum()), "liq_pct": int(np.isfinite(at(llp)[hours >= START]).sum()),
             "fund_spread_pct": int(np.isfinite(s6p.to_numpy()[hours >= START]).sum()), "decision_hours": int((hours >= START).sum())}
    return out, cover


def run(M, coin, idx, sides):
    m = M[coin]; busy = -1; used = set(); closed, open_, pending = [], [], []
    for i, s in sorted(zip(idx.tolist(), sides.tolist())):
        if i <= busy: continue
        day = dt.datetime.fromtimestamp(m["ts"][i] / 1000, dt.timezone.utc).date()
        if day in used: continue
        R, j, net, e, done = sim_limit(m["o"], m["h"], m["l"], m["c"], m["fund"], m["atr"], i, s, K, SLIP[coin], FEE, MAXBARS, OFF, VALID)
        t = lambda b: dt.datetime.fromtimestamp((m["ts"][b] + Q15) / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        rec = {"coin": coin, "side": "long" if s == 1 else "short", "decision": t(i)}
        if e < 0:
            if not done: pending.append(rec); busy = 10**12
            else: busy = j
            continue
        fday = dt.datetime.fromtimestamp(m["ts"][e] / 1000, dt.timezone.utc).date()
        if fday in used: busy = e; continue
        used.add(fday); rec.update(fill=t(e), fill_day=str(fday), atr=float(m["atr"][i]))
        if not done: open_.append(rec); busy = 10**12; continue
        rec.update(exit=t(j), R=float(R), net_pct=float(net * 100)); closed.append(rec); busy = j
    return closed, open_, pending


def boot_p(x, reps=5000, block=5.0, seed=11):
    n = len(x)
    if n < 5 or x.std() == 0: return 1.0
    rng = np.random.default_rng(seed); y = x - x.mean(); p = 1 / block
    idx = np.empty((reps, n), np.int64); idx[:, 0] = rng.integers(0, n, reps)
    j = rng.random((reps, n)) < p; nw = rng.integers(0, n, (reps, n))
    for t in range(1, n): idx[:, t] = np.where(j[:, t], nw[:, t], (idx[:, t - 1] + 1) % n)
    return float((np.sum(y[idx].mean(1) >= x.mean()) + 1) / (reps + 1))


def main():
    con = sqlite3.connect(DBP, timeout=60); obs, M = load(con); con.close()
    today = dt.datetime.now(dt.timezone.utc).date()
    res = {"built_utc": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "prereg": "research/prereg/edge-v6-prereg.md", "prereg_commit": PREREG_COMMIT,
           "window_start_utc": "2026-11-18 00:00", "first_read": str(FIRST_READ), "final_read": str(FINAL_READ), "min_closed_trades": 30,
           "read_status": "before first read: numbers are a log, not a result" if today < FIRST_READ else "read due (run research.edge_v6.read)",
           "price_data_end_utc": {c: dt.datetime.fromtimestamp((M[c]["ts"][-1] + Q15) / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M") for c in COINS},
           "coverage_hours": {}, "variants": {}}
    allsig = {}
    for coin in COINS:
        s, cov = signals(obs, M, coin); res["coverage_hours"][coin] = cov; allsig[coin] = s
    for v in VARIANTS:
        C, O, P = [], [], []; nsig = 0
        for coin in COINS:
            i, s = allsig[coin][v]; nsig += len(i); c_, o_, p_ = run(M, coin, i, s); C += c_; O += o_; P += p_
        C.sort(key=lambda r: r["fill"]); R = np.array([r["R"] for r in C]); net = np.array([r["net_pct"] for r in C])
        st = {"signals": nsig, "closed": len(C), "open": len(O), "pending": len(P), "hit": float((R > 0).mean()) if len(R) else None,
              "mean_R": float(R.mean()) if len(R) else None, "total_R": float(R.sum()), "net_pct_total": float(net.sum())}
        res["variants"][v] = {"stats": st, "closed": C, "open": O, "pending": P}
    OUT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({v: res["variants"][v]["stats"] for v in VARIANTS}), res["coverage_hours"])


if __name__ == "__main__":
    main()
