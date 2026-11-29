"""Zero-shot time-series foundation model on HYPE and SOL, tested under the project's rules: one call a day per coin at 00:00 UTC, a post-only limit at the last
close valid for 1 hour, stop 3 x ATR(14, 1h), TP1 at 2R and TP2 at 4R (50/50), stop to breakeven after TP1, 24 h expiry, 2% risk, 10x cap, maker 0.015% /
taker 0.045% + slippage, worst case first inside a bar. Out of sample by construction: the model is never trained or tuned on these candles, and the test
window is after the model's published training cutoff. Four pre-registered variants, all counted in the reality check:
  C  Chronos-2 median 24 h return sign;  CF  the same but only when |median| >= 0.25 x half-width of the 10-90% band;
  M  momentum (sign of the last 24 h return);  L  always long.
Reality check: stationary block bootstrap (block 5 days) of the max studentised mean daily return over the four variants, centred under the null.
  python -m research.foundation_test            writes research/foundation_test.json"""
from __future__ import annotations
import asyncio, json, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
H1 = 3_600_000
FEE_M, FEE_T = 0.00015, 0.00045
SLIP = {"HYPE": 0.0003, "SOL": 0.0002}
CTX, PRED = 1024, 24


async def candles(coin):
    from app.hl_client import HyperliquidClient
    now = int(time.time() * 1000) // H1 * H1
    async with HyperliquidClient() as hl:
        a = await hl.candles(coin, "1h", now - 4999 * H1, now)
    d = {int(c["t"]): c for c in a}
    ts = sorted(d)
    ts = [t for t in ts if t < now]                               # closed bars only
    return {k: np.array([float(d[t][k]) for t in ts]) for k in "ohlc"} | {"t": np.array(ts, np.int64)}


def atr14(b):
    pc = np.r_[b["c"][0], b["c"][:-1]]
    tr = np.maximum(b["h"] - b["l"], np.maximum(abs(b["h"] - pc), abs(b["l"] - pc)))
    a = np.full(len(tr), np.nan)
    for i in range(14, len(tr)): a[i] = tr[i - 13:i + 1].mean() if i == 14 else (a[i - 1] * 13 + tr[i]) / 14
    return a


def trade(b, i, d, A, coin):
    """Decision at the close of bar i. Returns fraction of the account, or None if the limit is not filled in 1 hour."""
    ref = b["c"][i]; a = A[i]
    if not np.isfinite(a) or i + 26 >= len(b["c"]): return None
    sd = min(3 * a / ref, 0.6 * (0.1 - 0.05))
    stop = ref * (1 - d * sd); tp1, tp2 = ref * (1 + d * 2 * sd), ref * (1 + d * 4 * sd)
    notional = min(10.0, 0.02 / sd)
    j = i + 1                                                      # fill window: the next hour only
    lim = ref * (1 - d * 0.0001)
    touched = (b["l"][j] <= lim) if d > 0 else (b["h"][j] >= lim)
    if not touched: return None
    ret, rem, be, tp1_done = 0.0, 1.0, False, False
    cur_stop = stop
    for k in range(j, min(j + 24, len(b["c"]))):
        hi, lo = b["h"][k], b["l"][k]
        hit_stop = (lo <= cur_stop) if d > 0 else (hi >= cur_stop)
        hit_tp1 = (hi >= tp1) if d > 0 else (lo <= tp1)
        hit_tp2 = (hi >= tp2) if d > 0 else (lo <= tp2)
        if hit_stop:                                               # worst case first
            ex = cur_stop * (1 - d * SLIP[coin]); ret += rem * d * (ex / ref - 1) - rem * FEE_T; rem = 0; break
        if not tp1_done and hit_tp1:
            ret += 0.5 * d * (tp1 / ref - 1) - 0.5 * FEE_M; rem -= 0.5; tp1_done = True; cur_stop = ref
        if tp1_done and hit_tp2:
            ret += rem * d * (tp2 / ref - 1) - rem * FEE_M; rem = 0; break
    if rem > 0:
        ex = b["c"][min(j + 23, len(b["c"]) - 1)]; ret += rem * d * (ex * (1 - d * SLIP[coin]) / ref - 1) - rem * FEE_T
    ret -= FEE_M * 0                                               # entry maker fee on the whole position
    ret -= FEE_M
    return ret * notional


def main():
    import torch
    from chronos import Chronos2Pipeline
    t0 = time.time()
    B = {c: asyncio.run(candles(c)) for c in ("HYPE", "SOL")}
    pipe = Chronos2Pipeline.from_pretrained("amazon/chronos-2", device_map="cpu")
    out = {"model": "amazon/chronos-2 (Apache-2.0)", "zero_shot": True, "context_hours": CTX, "horizon_hours": PRED}
    rows = {v: {} for v in ("C", "CF", "M", "L")}
    fc = []
    hit = []
    for coin, b in B.items():
        lc = np.log(b["c"]); A = atr14(b)
        idx = [i for i in range(CTX, len(lc) - 30) if (b["t"][i] + H1) % (24 * H1) == 0]       # bar i closes at 00:00 UTC
        ctxs = [torch.tensor(lc[i - CTX + 1:i + 1], dtype=torch.float32) for i in idx]
        meds, lo, hi = [], [], []
        for s in range(0, len(ctxs), 16):
            q, _ = pipe.predict_quantiles(ctxs[s:s + 16], prediction_length=PRED, quantile_levels=[0.1, 0.5, 0.9])
            for x in q:
                x = x[0].numpy()                                   # [PRED, 3]
                meds.append(x[-1, 1] - 0 if False else x[-1, 1]); lo.append(x[-1, 0]); hi.append(x[-1, 2])
        for n, i in enumerate(idx):
            m = meds[n] - lc[i]; half = (hi[n] - lo[n]) / 2
            day = int((b["t"][i] + H1) // (24 * H1))
            real = lc[min(i + 24, len(lc) - 1)] - lc[i]
            hit.append((np.sign(m) == np.sign(real), abs(m) >= 0.25 * half))
            sig = {"C": np.sign(m), "CF": np.sign(m) if abs(m) >= 0.25 * half else 0, "M": np.sign(lc[i] - lc[i - 24]), "L": 1.0}
            for v, d in sig.items():
                if d == 0: continue
                r = trade(b, i, int(d), A, coin)
                rows[v].setdefault(day, 0.0)
                if r is not None: rows[v][day] += r
        fc.append((coin, len(idx)))
    days = sorted(set().union(*[set(r) for r in rows.values()]))
    S = {v: np.array([rows[v].get(d, 0.0) for d in days]) for v in rows}
    def stat(x): return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if x.std() > 0 else 0.0
    obs = {v: stat(S[v]) for v in S}
    rng = np.random.default_rng(11); n = len(days); mx = []
    cen = {v: S[v] - S[v].mean() for v in S}
    for _ in range(4000):
        ii, k = [], 0
        while len(ii) < n:
            s = rng.integers(0, n); L = rng.geometric(1 / 5)
            ii.extend([(s + q) % n for q in range(L)])
        ii = np.array(ii[:n]); mx.append(max(stat(cen[v][ii]) for v in S))
    p = float((np.array(mx) >= max(obs.values())).mean())
    h = np.array(hit)
    out.update({"test_days": len(days), "first_day_utc": time.strftime("%Y-%m-%d", time.gmtime(days[0] * 86400)), "last_day_utc": time.strftime("%Y-%m-%d", time.gmtime(days[-1] * 86400)),
                "calls_per_coin": dict(fc), "direction_accuracy": float(h[:, 0].mean()), "direction_accuracy_confident": float(h[h[:, 1], 0].mean()) if h[:, 1].any() else None, "confident_share": float(h[:, 1].mean()),
                "variants": {v: {"mean_daily_pct_of_account": float(S[v].mean() * 100), "total_pct": float(S[v].sum() * 100), "t": obs[v], "green_days": float((S[v] > 0).mean()), "trades": int((S[v] != 0).sum())} for v in S},
                "reality_check_p_max_t": p, "variants_counted": 4, "seconds": round(time.time() - t0)})
    (ROOT / "research/foundation_test.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
