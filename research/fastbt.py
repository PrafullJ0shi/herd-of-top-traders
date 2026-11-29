"""fastbt: a small, fast, vectorised backtest of the live call (rule A) and its herd vote.

Replays the exact spec in data/calls.json: one limit entry at the last close valid for 1 hour, stop 3 ATR(1h), TP1 2R and TP2 4R with half each,
stop to breakeven after TP1, 24 hour expiry, 10x, $2 risk on a $100 account, at most one call per coin per UTC day. Fees, slippage and funding are charged
the same way as the live grader (research/v2/sim.py is the reference; `--check` replays the same signals through it and compares).

Herd vote: wallets' positions at each 15-minute close, rebuilt exactly from public fills (start position + signed size). Voters are the wallets of the
chosen herd that hold the coin; p_long = long voters / voters; at least 3 voters (the live minimum). Rule A fires when funding is at its own 7-day
extreme (90th / 10th percentile, 168 hourly records) and the herd leans to the side that pays; the call fades that side.

Segments (by decision time): IS = start .. split, OOS = split .. end of the public fill files, FRESH = after the public fill files (positions from the API).
IMPORTANT: herd members were picked with the whole 19 Oct - 17 Nov window in view, so IS and OOS both carry selection look-ahead. Only FRESH is clean.

  python -m research.fastbt                      all coins and herds, prints the table, writes data/fastbt.json and site/data/fastbt.json
  python -m research.fastbt --coin HYPE --herd v2 --from 2026-10-21 --to 2026-11-17
  python -m research.fastbt --refresh            first: new candles/funding and fresh fills from the API, rebuild the position cache if needed
  python -m research.fastbt --check              compare the vectorised simulator with research/v2/sim.py on every signal
"""
from __future__ import annotations
import argparse, asyncio, datetime as dt, glob, hashlib, json, sqlite3, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from app.bars import atr as atr_fn, tf_bars  # noqa: E402

CACHE = ROOT / "data/fastbt_cache"; HF = ROOT / "data/hf"; DB = ROOT / "data/universe/fastscan.sqlite"
M15, H1, DAY = 900_000, 3_600_000, 86_400_000
COINS = ("HYPE", "SOL"); MAX_LEV = {"HYPE": 10.0, "SOL": 20.0}; SLIP = {"HYPE": 0.0003, "SOL": 0.0002}
FEE_T, FEE_M = 0.00045, 0.00015
SPEC = dict(stop=3.0, tps=(2.0, 4.0), split=(0.5, 0.5), wait=4, hold=96, lev=10.0, risk=2.0, account=100.0, min_voters=3, dust_usd=100.0)
RULES = ("live", "fund_only", "herd_follow", "herd_fade")
HERDS = ("v1", "v2", "expanded")


def ts(s: str) -> int:
    return int(dt.datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)


def iso(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%d %b %H:%M")


# ------------------------------------------------------------------ market cache
def load_market() -> dict:
    p = CACHE / "market.json"
    if p.exists():
        return json.loads(p.read_text())
    raw = json.loads((ROOT / "research/backtest/raw/market.json").read_text())
    return {c: {"c15": sorted(({"t": int(x["t"]), "o": float(x["o"]), "h": float(x["h"]), "l": float(x["l"]), "c": float(x["c"])} for x in d["candles_15m"]), key=lambda x: x["t"]),
                "fund": sorted(([int(x["time"]), float(x["fundingRate"])] for x in d["funding"]))} for c, d in raw["assets"].items()}


async def refresh_market() -> None:
    from app.hl_client import HyperliquidClient
    m = load_market(); now = int(time.time() * 1000)
    async with HyperliquidClient() as cl:
        for c in COINS:
            have = {x["t"]: x for x in m[c]["c15"]}; last = max(have)
            new = await cl.candles(c, "15m", last - 6 * H1, now)
            for x in new:
                have[int(x["t"])] = {"t": int(x["t"]), "o": float(x["o"]), "h": float(x["h"]), "l": float(x["l"]), "c": float(x["c"])}
            m[c]["c15"] = [have[k] for k in sorted(have)]
            fl = {r[0]: r for r in m[c]["fund"]}
            for x in await cl.funding_history(c, max(r[0] for r in m[c]["fund"]) - H1, now):
                fl[int(x["time"])] = [int(x["time"]), float(x["fundingRate"])]
            m[c]["fund"] = [fl[k] for k in sorted(fl)]
    CACHE.mkdir(parents=True, exist_ok=True); (CACHE / "market.json").write_text(json.dumps(m, separators=(",", ":")))


# ------------------------------------------------------------------ herds
def herds() -> dict[str, list[str]]:
    """v1: maker-based strict filter (the old rule: mostly-resting-order wallets rejected); v2: maker-neutral strict (real_human); expanded: v2 plus 'probable'.
    These are the same rules applied to today's universe, so the sizes differ from the 44 and 123 that were live on 29 Nov."""
    c = sqlite3.connect(DB)
    strict = [r[0] for r in c.execute("select address from wallets where status='real_human'")]
    prob = [r[0] for r in c.execute("select address from wallets where status='probable'")]
    q = json.loads((ROOT / "data/universe/state/quality.json").read_text())
    v1 = [a for a in strict if (q.get(a) or {}).get("maker") is None or q[a]["maker"] <= 0.50]
    return {"v1": sorted(v1), "v2": sorted(strict), "expanded": sorted(set(strict) | set(prob))}


# ------------------------------------------------------------------ positions
def hf_days() -> list[str]:
    return sorted(Path(p).stem.split("_")[1] for p in glob.glob(str(HF / "fills_2*.parquet")))


def build_positions(addrs: list[str]) -> pd.DataFrame:
    """(address, coin, t, pos_after) from the public fill files for the given wallets, HYPE and SOL only. Cached; rebuilt only when wallets or days change."""
    days = hf_days(); key = hashlib.md5((",".join(days) + ",".join(addrs)).encode()).hexdigest()[:12]
    p = CACHE / f"pos_{key}.parquet"
    if p.exists():
        return pd.read_parquet(p)
    import duckdb
    d = duckdb.connect(); d.execute("set memory_limit='6GB'"); d.register("w", pd.DataFrame({"a": addrs}))
    files = ",".join(f"'{HF}/fills_{x}.parquet'" for x in days)
    df = d.execute(f"""select lower(address) address, coin, epoch_ms(timestamp) t,
        cast(start_position as double) + (case when side='buy' then 1 else -1 end) * cast(size as double) pos_after,
        cast(start_position as double) pos_before, trade_id
        from read_parquet([{files}]) where coin in ('HYPE','SOL') and lower(address) in (select a from w) order by address, coin, t, trade_id""").df()
    CACHE.mkdir(parents=True, exist_ok=True)
    for old in CACHE.glob("pos_*.parquet"): old.unlink()
    df.to_parquet(p); return df


async def fetch_fresh(addrs: list[str], hf_end: int, per_min: int = 250) -> None:
    """Fills after the public files end, from the API, for the given wallets (resumable). Keeps (t, coin, pos_after) and where the data stops."""
    from app.hl_client import HyperliquidClient
    from app.rate_limit import WeightBucket
    p = CACHE / "fresh.json"; st = json.loads(p.read_text()) if p.exists() else {}
    todo = [a for a in addrs if st.get(a, {}).get("to", 0) < int(time.time() * 1000) - 6 * H1]
    print("fresh fills: fetching", len(todo), "wallets", flush=True)
    async with HyperliquidClient() as cl:
        cl.bucket = WeightBucket(capacity=per_min, refill_per_minute=per_min)
        for i in range(0, len(todo), 20):
            now = int(time.time() * 1000)
            async def one(a):
                s = st.get(a, {"rows": [], "to": hf_end, "trunc": None})
                if s.get("trunc"): return a, s                      # data stops there for good: later positions are unknown
                try:
                    f, trunc = await cl.fills_paged(a, max(s["to"], hf_end), now, max_pages=6)
                except Exception:  # noqa: BLE001
                    return a, None
                rows = s["rows"] + [[int(x["time"]), x["coin"], float(x["startPosition"]) + (float(x["sz"]) if x["side"] == "B" else -float(x["sz"]))] for x in f if x["coin"] in COINS and int(x["time"]) >= hf_end]
                return a, {"rows": rows, "to": (int(f[-1]["time"]) if trunc and f else now), "trunc": bool(trunc)}
            for a, s in await asyncio.gather(*[one(a) for a in todo[i:i + 20]]):
                if s: st[a] = s
            p.write_text(json.dumps(st, separators=(",", ":"))); print(" ", min(i + 20, len(todo)), "/", len(todo), flush=True)


def position_matrix(addrs: list[str], coin: str, grid: np.ndarray, pos: pd.DataFrame, fresh: dict, hf_end: int, px: np.ndarray) -> np.ndarray:
    """Signed position of every wallet at every grid time (NaN = unknown: no data for that time)."""
    out = np.full((len(addrs), len(grid)), np.nan)
    g = pos[pos.coin == coin]; groups = {a: x for a, x in g.groupby("address")}
    for k, a in enumerate(addrs):
        x = groups.get(a)
        if x is not None:
            x = x[x["t"] < hf_end]
        t = x["t"].to_numpy() if x is not None else np.array([], np.int64)
        v = x["pos_after"].to_numpy() if x is not None else np.array([])
        first = float(x["pos_before"].iloc[0]) if x is not None and len(x) else 0.0
        fr = fresh.get(a); rows = [r for r in (fr["rows"] if fr else []) if r[1] == coin and r[0] >= hf_end]
        if rows:
            t = np.concatenate([t, np.array([r[0] for r in rows], np.int64)]); v = np.concatenate([v, np.array([r[2] for r in rows])])
        j = np.searchsorted(t, grid, side="right") - 1
        out[k] = np.where(j >= 0, v[np.maximum(j, 0)] if len(v) else 0.0, first)
        known_to = hf_end if not fr else (fr["to"] if fr.get("trunc") else fr["to"] + 10 * DAY)
        out[k, grid >= known_to] = np.nan
    small = (np.abs(out) * px[None, :] < SPEC["dust_usd"]) & ~np.isnan(out)
    out[small] = 0.0
    return out


# ------------------------------------------------------------------ signals
def funding_state(f_t: np.ndarray, f_r: np.ndarray, T: np.ndarray) -> np.ndarray:
    """+1 longs pay and extreme, -1 shorts pay and extreme, 0 otherwise; the live definition (last record vs the 168 before it, 90th / 10th percentile)."""
    n = len(f_r); st = np.zeros(n, int)
    if n > 168:
        win = np.lib.stride_tricks.sliding_window_view(f_r[:-1], 168)          # window i = records i..i+167, current = i+168
        hi, lo = np.percentile(win, 90, axis=1), np.percentile(win, 10, axis=1); cur = f_r[168:]
        st[168:] = np.where((cur >= hi) & (cur > 0), 1, np.where((cur <= lo) & (cur < 0), -1, 0))
    j = np.searchsorted(f_t, T, side="right") - 1
    return np.where(j >= 168, st[np.maximum(j, 0)], 0)


def signals(coin: str, M: dict, mat: np.ndarray | None, rule: str, t_from: int, t_to: int, nmin: int) -> pd.DataFrame:
    """First qualifying decision per UTC day. Returns rows: i (15m candle index of the decision candle), d, p, nv."""
    c15 = M[coin]["c15"]; t = np.array([x["t"] for x in c15], np.int64); T = t + M15
    f = np.array(M[coin]["fund"]); fz = funding_state(f[:, 0].astype(np.int64), f[:, 1], T)
    if mat is None:
        p = np.full(len(T), np.nan); nv = np.zeros(len(T), int)
    else:
        col = {int(x): k for k, x in enumerate(GRID)}
        idx = np.searchsorted(GRID, T); ok = (idx < len(GRID)) & (GRID[np.minimum(idx, len(GRID) - 1)] == T)
        m = np.full((mat.shape[0], len(T)), np.nan); m[:, ok] = mat[:, idx[ok]]
        nv = ((m != 0) & ~np.isnan(m)).sum(0); nl = (m > 0).sum(0)
        p = np.where(nv > 0, nl / np.maximum(nv, 1), np.nan)
    hs = np.where(p > 0.5, 1, np.where(p < 0.5, -1, 0)); okv = nv >= nmin
    if rule == "live": d = np.where((fz != 0) & okv & (hs == fz), -fz, 0)
    elif rule == "fund_only": d = np.where(fz != 0, -fz, 0)
    elif rule == "herd_follow": d = np.where(okv & ((p >= 0.6) | (p <= 0.4)), hs, 0)
    else: d = np.where(okv & ((p >= 0.6) | (p <= 0.4)), -hs, 0)
    d = np.where((T >= t_from) & (T < t_to), d, 0)
    cand = np.nonzero(d != 0)[0]
    if not len(cand): return pd.DataFrame(columns=["i", "d", "p", "nv"])
    day = T[cand] // DAY; first = cand[np.unique(day, return_index=True)[1]]
    return pd.DataFrame({"i": first, "d": d[first], "p": p[first], "nv": nv[first]})


# ------------------------------------------------------------------ the vectorised trade simulator
def simulate(coin: str, M: dict, sig: pd.DataFrame, costs: bool = True) -> pd.DataFrame:
    """All signals at once: loops over the 97 candles of the window, vectorised over signals. Mirrors research/v2/sim.py sim_trade (worst case first
    inside a candle: liquidation, then stop, then take-profits)."""
    c15 = M[coin]["c15"]; t = np.array([x["t"] for x in c15], np.int64)
    O, Hh, L, C = (np.array([x[k] for x in c15]) for k in "ohlc")
    b = tf_bars(t, O, Hh, L, C, "1h"); A = atr_fn(b)
    n = len(sig); W = SPEC["hold"] + 1
    if not n: return pd.DataFrame()
    i0 = sig["i"].to_numpy() + 1; d = sig["d"].to_numpy().astype(float); Tdec = t[sig["i"].to_numpy()] + M15
    ref = C[sig["i"].to_numpy()]
    bi = np.searchsorted(b["t"] + H1, Tdec, side="right") - 1; a = A[np.maximum(bi, 0)]
    full = (i0 + W < len(t)) & ~np.isnan(a) & (bi >= 0)
    liq = 1.0 / SPEC["lev"] - 1.0 / (2.0 * MAX_LEV[coin]); slip = SLIP[coin] if costs else 0.0
    fee_m, fee_t = (FEE_M, FEE_T) if costs else (0.0, 0.0)
    sd = np.minimum(SPEC["stop"] * a / ref, 0.6 * liq)
    stop = ref * (1 - d * sd); ntl = np.minimum(SPEC["lev"] * SPEC["account"], SPEC["risk"] / sd)
    idx = np.minimum(i0[:, None] + np.arange(W)[None, :], len(t) - 1)
    o, h, l = O[idx], Hh[idx], L[idx]
    filled = np.zeros(n, bool); done = np.zeros(n, bool); tfirst = np.zeros(n, np.int64); avg = ref.copy()
    rem = np.ones(n); pnl_legs = np.zeros(n); fee_exit = np.zeros(n); tp_n = np.zeros(n, int); texit = np.zeros(n, np.int64)
    reason = np.full(n, "", object); cur_stop = stop.copy(); liqd = np.zeros(n, bool)
    tpx = [ref * (1 + d * r * sd) for r in SPEC["tps"]]
    for j in range(W):
        live = ~done
        touch = np.where(d > 0, l[:, j] <= ref * (1 - 1e-4), h[:, j] >= ref * (1 + 1e-4))
        newf = live & ~filled & touch & (j < SPEC["wait"])
        filled |= newf; tfirst = np.where(newf, t[np.minimum(i0 + j, len(t) - 1)], tfirst)
        voidnow = live & ~filled & (j + 1 >= SPEC["wait"]); done |= voidnow; reason[voidnow] = "void"
        act = live & filled
        liq_px = avg * (1 - d * liq); adv = np.where(d > 0, l[:, j], h[:, j])
        hit_l = act & (np.where(d > 0, adv <= liq_px, adv >= liq_px))
        liqd |= hit_l; done |= hit_l; reason[hit_l] = "liquidated"; texit = np.where(hit_l, t[np.minimum(i0 + j, len(t) - 1)] + M15, texit); act &= ~hit_l
        hit_s = act & np.where(d > 0, l[:, j] <= cur_stop, h[:, j] >= cur_stop)
        spx = np.where(d > 0, np.minimum(o[:, j], cur_stop), np.maximum(o[:, j], cur_stop)) * (1 - d * slip)
        pnl_legs = np.where(hit_s, pnl_legs + rem * d * (spx - avg) / avg, pnl_legs); fee_exit = np.where(hit_s, fee_exit + rem * fee_t, fee_exit)
        done |= hit_s; reason[hit_s] = np.where(tp_n[hit_s] > 0, "breakeven", "stop"); texit = np.where(hit_s, t[np.minimum(i0 + j, len(t) - 1)] + M15, texit); act &= ~hit_s
        for k in range(2):
            hit = act & (tp_n == k) & np.where(d > 0, h[:, j] >= tpx[k], l[:, j] <= tpx[k]) & (rem > 1e-9)
            fr = SPEC["split"][k]
            pnl_legs = np.where(hit, pnl_legs + fr * d * (tpx[k] - avg) / avg, pnl_legs); fee_exit = np.where(hit, fee_exit + fr * fee_m, fee_exit)
            rem = np.where(hit, rem - fr, rem); tp_n = np.where(hit, tp_n + 1, tp_n)
            if k == 0: cur_stop = np.where(hit, np.where(d > 0, np.maximum(cur_stop, avg), np.minimum(cur_stop, avg)), cur_stop)
        fin = act & (rem <= 1e-9); done |= fin; reason[fin] = "tp2"; texit = np.where(fin, t[np.minimum(i0 + j, len(t) - 1)] + M15, texit)
    # time stop: the rest leaves at the open after the 97th candle
    ex = np.minimum(i0 + W, len(t) - 1); tsx = (~done) & filled & full
    xpx = O[ex] * (1 - d * slip)
    pnl_legs = np.where(tsx, pnl_legs + rem * d * (xpx - avg) / avg, pnl_legs); fee_exit = np.where(tsx, fee_exit + rem * fee_t, fee_exit)
    reason[tsx] = "time"; texit = np.where(tsx, t[ex], texit)
    # funding paid over the holding time on the full filled notional (the live grader does the same)
    f = np.array(M[coin]["fund"]); ft, fr_ = f[:, 0].astype(np.int64), f[:, 1]; cs = np.concatenate([[0], np.cumsum(fr_)])
    fund = (cs[np.searchsorted(ft, texit, side="right")] - cs[np.searchsorted(ft, tfirst, side="right")]) * d * ntl if costs else np.zeros(n)
    gross_ret = pnl_legs * ntl
    net = gross_ret - ntl * (fee_m + fee_exit) - fund
    net = np.where(liqd, -ntl / SPEC["lev"] - fund, net); net = np.maximum(net, -ntl / SPEC["lev"])
    out = pd.DataFrame({"t_dec": Tdec, "day": Tdec // DAY, "d": d, "ref": ref, "ntl": ntl, "filled": filled & full, "void": (reason == "void") & full,
                        "open": ~full, "reason": reason, "pnl": np.where(filled & full, net, 0.0), "p": sig["p"].to_numpy(), "nv": sig["nv"].to_numpy()})
    return out


# ------------------------------------------------------------------ statistics
def summarize(tr: pd.DataFrame) -> dict:
    if tr.empty: return {"signals": 0, "filled": 0, "void": 0, "void_rate": None, "mean_usd": None, "total_usd": 0.0, "win_rate": None, "pf": None, "max_dd_usd": 0.0, "t": None}
    g = tr[~tr["open"]]; f = g[g["filled"]]; x = f["pnl"].to_numpy()
    eq = np.cumsum(x) if len(x) else np.array([0.0]); dd = float((np.maximum.accumulate(np.concatenate([[0], eq])) - np.concatenate([[0], eq])).max())
    return {"signals": int(len(g)), "filled": int(len(f)), "void": int(g["void"].sum()), "void_rate": round(float(g["void"].mean()), 3) if len(g) else None,
            "mean_usd": round(float(x.mean()), 3) if len(x) else None, "total_usd": round(float(x.sum()), 2), "win_rate": round(float((x > 0).mean()), 3) if len(x) else None,
            "pf": round(float(x[x > 0].sum() / -x[x < 0].sum()), 2) if (x < 0).any() and (x > 0).any() else None, "max_dd_usd": round(dd, 2),
            "t": round(float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))), 2) if len(x) > 2 and x.std(ddof=1) > 0 else None,
            "tp2": int((f["reason"] == "tp2").sum()), "stop": int((f["reason"] == "stop").sum()), "breakeven": int((f["reason"] == "breakeven").sum()), "time": int((f["reason"] == "time").sum()),
            "open": int(tr["open"].sum())}


def daily_series(tr: pd.DataFrame, days: np.ndarray) -> np.ndarray:
    s = np.zeros(len(days))
    if not tr.empty:
        f = tr[tr["filled"] & ~tr["open"]]; m = f.groupby("day")["pnl"].sum()
        pos = np.searchsorted(days, m.index.to_numpy()); s[pos] = m.to_numpy()
    return s


def reality_check(series: np.ndarray, reps: int = 5000, block: float = 3.0, seed: int = 11) -> dict:
    """White's reality check over every variant tried (columns): H0 = no variant has a positive mean daily PnL. Stationary bootstrap of the centred series; p = share
    of resamples whose best variant beats the observed best."""
    n, k = series.shape
    if n < 5 or k == 0: return {"p": None, "best": None, "n_days": int(n), "variants": int(k)}
    mu = series.mean(0); rng = np.random.default_rng(seed); obs = np.sqrt(n) * mu.max(); cen = series - mu
    start = rng.integers(0, n, (reps, n)); newb = rng.random((reps, n)) < 1 / block; newb[:, 0] = True
    idx = np.where(newb, start, 0)
    for j in range(1, n): idx[:, j] = np.where(newb[:, j], idx[:, j], (idx[:, j - 1] + 1) % n)
    stat = np.sqrt(n) * cen[idx].mean(1).max(1)
    return {"p": round(float((1 + (stat >= obs).sum()) / (reps + 1)), 4), "best": int(mu.argmax()), "best_mean_usd_per_day": round(float(mu.max()), 3), "n_days": int(n), "variants": int(k)}


# ------------------------------------------------------------------ run
GRID: np.ndarray = np.array([], np.int64)


def run(a) -> dict:
    global GRID
    t0 = time.time(); M = load_market(); H = herds(); days = hf_days()
    hf_end = ts(days[-1]) + DAY if days else 0; hf_start = ts(days[0]) if days else 0
    allw = sorted(set().union(*H.values()))
    pos = build_positions(allw); fp = CACHE / "fresh.json"; fresh = json.loads(fp.read_text()) if fp.exists() and not a.no_fresh else {}
    t_all = {c: np.array([x["t"] for x in M[c]["c15"]], np.int64) for c in COINS}; end_ms = min(int(t[-1]) for t in t_all.values()) + M15
    GRID = np.arange(hf_start, end_ms + M15, M15, dtype=np.int64)
    first_ok = max(ts("2026-10-21"), hf_start); t_from = ts(a.from_) if a.from_ else first_ok; t_to = ts(a.to) + DAY if a.to else end_ms + M15
    split = ts(a.split) if a.split else (t_from + ((min(t_to, hf_end) - t_from) // 2) // DAY * DAY)
    segs = {"IS": (t_from, min(split, t_to)), "OOS": (min(split, t_to), min(hf_end, t_to)), "FRESH": (max(hf_end, t_from), t_to)}
    coins = COINS if a.coin == "all" else (a.coin,); hs = HERDS if a.herd == "all" else (a.herd,)
    mats = {}
    for c in coins:
        px = np.interp(GRID, t_all[c] + M15, np.array([x["c"] for x in M[c]["c15"]]))
        for h in hs:
            mats[c, h] = position_matrix(H[h], c, GRID, pos, fresh, hf_end, px)
    variants = [(c, h, r) for c in coins for r in RULES for h in (("none",) if r == "fund_only" else hs)]
    res, trades = {}, {}
    for c, h, r in variants:
        for sname, (a0, a1) in segs.items():
            if a1 <= a0: continue
            sg = signals(c, M, mats.get((c, h)) if h != "none" else None, r, a0, a1, SPEC["min_voters"])
            tr = simulate(c, M, sg); trades[c, h, r, sname] = tr
            res.setdefault(f"{c}|{h}|{r}", {})[sname] = summarize(tr)
            if sname != "IS" or True: res[f"{c}|{h}|{r}"][sname]["gross"] = summarize(simulate(c, M, sg, costs=False)).get("total_usd")
    out = {"built_at_unix": time.time(), "spec": SPEC | {"slip": SLIP, "fee_taker": FEE_T, "fee_maker": FEE_M}, "segments": {k: [iso(v[0]), iso(v[1])] for k, v in segs.items()},
           "herd_sizes": {k: len(v) for k, v in H.items()}, "herd_note": "v1/v2 are the live filters (maker-based / maker-neutral) applied to today's universe, so the sizes differ from the 44 and 123 that were live on 29 Nov 2026. expanded = verified plus probable.",
           "lookahead_note": "Herd members were chosen with the whole 19 Oct - 17 Nov window in view, so IS and OOS both carry selection look-ahead; FRESH (after 17 Nov, positions from the API) is the only clean segment.",
           "results": res, "reality_check": {}}
    for sname, (a0, a1) in segs.items():
        if a1 <= a0: continue
        d0, d1 = a0 // DAY, (a1 - 1) // DAY; dd = np.arange(d0, d1 + 1)
        S = np.column_stack([daily_series(trades[c, h, r, sname], dd) for c, h, r in variants])
        rc = reality_check(S); rc["best_variant"] = "|".join(variants[rc["best"]]) if rc.get("best") is not None else None; rc.pop("best", None); out["reality_check"][sname] = rc
    ok = out["reality_check"].get("OOS", {}).get("p"); fr = out["reality_check"].get("FRESH", {}).get("p")
    live_oos = [res[k].get("OOS", {}).get("mean_usd") for k in res if k.split("|")[2] == "live"]
    out["verdict"] = ("EDGE NOT SHOWN: " + ("the best variant does not beat the reality check out of sample" if (ok is None or ok >= 0.05) else "passes OOS but must also hold FRESH") if True else "")
    if ok is not None and ok < 0.05 and fr is not None and fr < 0.05: out["verdict"] = "Passes OOS and FRESH reality checks (still a small sample)."
    out["seconds"] = round(time.time() - t0, 2)
    return out


def check(a) -> None:
    """Compare the vectorised simulator with research/v2/sim.py trade by trade."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sim", ROOT / "research/v2/sim.py"); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
    M = load_market(); worst = 0.0; n = 0
    for c in COINS:
        c15 = M[c]["c15"]; t = np.array([x["t"] for x in c15], np.int64)
        class Mk: pass
        m = Mk(); m.coin = c; m.t = t; [setattr(m, k, np.array([x[k] for x in c15])) for k in "ohlc"]; m.max_lev = MAX_LEV[c]
        f = np.array(M[c]["fund"]); m.f_t, m.f_r = f[:, 0].astype(np.int64), f[:, 1]
        rng = np.random.default_rng(3); cand = rng.choice(np.arange(1000, len(t) - 200), 300, replace=False); sg = pd.DataFrame({"i": cand, "d": rng.choice([-1, 1], 300), "p": 0.5, "nv": 5})
        v = simulate(c, M, sg); b = tf_bars(t, m.o, m.h, m.l, m.c, "1h"); A = atr_fn(b)
        P = dict(n=1, gap=0.0, maker=True, stop=3.0, act=99.0, trail=99.0, hold=96, risk=0.02, tps=[(2.0, 0.5), (4.0, 0.5)], be=True, wait=4)
        for k, r in v.iterrows():
            i = int(sg["i"].iloc[k]); bi = np.searchsorted(b["t"] + H1, t[i] + M15, side="right") - 1
            if r["open"] or np.isnan(A[bi]): continue
            tr, _ = S.sim_trade(m, i + 1, int(sg["d"].iloc[k]), float(m.c[i]), float(A[bi]), P)
            ref_pnl = (tr["ret"] * 100.0) if tr else 0.0; n += 1; worst = max(worst, abs(ref_pnl - r["pnl"]))
            if abs(ref_pnl - r["pnl"]) > 1e-6 and a.verbose: print(c, k, ref_pnl, r["pnl"], r["reason"], tr and tr["reason"])
    print(f"check: {n} trades compared with research/v2/sim.py, worst abs difference ${worst:.8f}"); return worst


def table(out: dict, coin="all", herd="all") -> None:
    print(f"herds: {out['herd_sizes']}   segments: {out['segments']}")
    print(f"{'variant':34s} {'seg':6s} {'sig':>4s} {'fill':>4s} {'void%':>6s} {'win%':>5s} {'mean$':>7s} {'total$':>8s} {'gross$':>8s} {'t':>5s}")
    for k, v in out["results"].items():
        for s, r in v.items():
            if r["signals"] == 0 and s != "FRESH": continue
            print(f"{k:34s} {s:6s} {r['signals']:4d} {r['filled']:4d} {'' if r['void_rate'] is None else format(r['void_rate']*100,'5.0f')+'%':>6s} {'' if r['win_rate'] is None else format(r['win_rate']*100,'4.0f')+'%':>5s} {str(r['mean_usd']):>7s} {r['total_usd']:8.2f} {str(r.get('gross')):>8s} {str(r['t']):>5s}")
    print("reality check:", json.dumps(out["reality_check"])); print("verdict:", out["verdict"]); print("seconds:", out["seconds"])


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--coin", default="all", choices=["all", *COINS]); ap.add_argument("--herd", default="all", choices=["all", *HERDS])
    ap.add_argument("--from", dest="from_"); ap.add_argument("--to"); ap.add_argument("--split"); ap.add_argument("--refresh", action="store_true"); ap.add_argument("--no-fresh", action="store_true")
    ap.add_argument("--check", action="store_true"); ap.add_argument("--verbose", action="store_true"); ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    if a.refresh:
        asyncio.run(refresh_market()); days = hf_days(); H = herds()
        pos = build_positions(sorted(set().union(*H.values()))); hold = set(pos["address"])
        asyncio.run(fetch_fresh(sorted(a for a in H["v2"] if a in hold), ts(days[-1]) + DAY))      # wallets that traded HYPE or SOL in the public window
    if a.check: check(a); return
    out = run(a); table(out)
    if not a.no_write and a.coin == "all" and a.herd == "all" and not a.from_ and not a.to:
        (ROOT / "data/fastbt.json").write_text(json.dumps(out, indent=1)); (ROOT / "site/data/fastbt.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
