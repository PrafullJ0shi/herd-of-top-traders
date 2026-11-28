"""ML dataset for the pattern-mining pass.

One row per (coin, timeframe, bar close). Features are known at the bar close; labels are triple-barrier outcomes
(Lopez de Prado, AFML ch. 3) simulated on the 15m candle path for BOTH sides, entry at the next open, costs and funding charged.
Market features follow the Alpha158 idea (microsoft/qlib, MIT): K-line shape, rate of change, moving-average ratio, rolling std,
rolling max/min, volume ratio. I wrote the maths myself from those definitions; no qlib code is copied.
"""
from __future__ import annotations
import json, math, pickle, sys
from bisect import bisect_right
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "edge")); sys.path.insert(0, str(HERE.parent / "v2")); sys.path.insert(0, str(HERE.parents[1]))
import lab as LB
import sim as SM
import signals as SG
from app.bars import tf_bars
E = LB.E
TFS = ["30m", "1h", "4h"]
SL_ATR, RR, SL_CAP, HOLD15 = 2.0, 2.0, 0.03, 96     # barrier design, fixed before any model was fit
M15 = 15 * 60_000
FEE, MAKER = SM.FEE_T, SM.FEE_M


def barrier(m, i0, d, ref, sl_frac, slip):
    """Triple barrier from the open of 15m candle i0. Returns (r_net_in_R, t_out, outcome, i_exit)."""
    tp_frac = RR * sl_frac
    entry = float(m.o[i0]) * (1 + d * slip)
    sl = ref * (1 - d * sl_frac); tp = ref * (1 + d * tp_frac)
    end = min(len(m.t) - 1, i0 + HOLD15)
    exit_px, out, ie = None, 0, end
    for i in range(i0, end + 1):
        o, h, l = float(m.o[i]), float(m.h[i]), float(m.l[i])
        hit_sl = (l <= sl) if d > 0 else (h >= sl)
        hit_tp = (h >= tp) if d > 0 else (l <= tp)
        if hit_sl:
            exit_px = (min(o, sl) if d > 0 else max(o, sl)); out = -1; ie = i; break
        if hit_tp:
            exit_px = tp; out = 1; ie = i; break
    if exit_px is None:
        exit_px = float(m.c[end]); out = 0
    exit_px = exit_px * (1 - d * slip)
    t_out = int(m.t[ie]) + M15
    gross = d * (exit_px - entry) / entry
    fund = SM.funding_sum(m, int(m.t[i0]), t_out) * d
    net = gross - 2 * FEE - fund
    return net / sl_frac, t_out, out, ie


def ema(x, n):
    return SG.ema(x, n)


def roll(a, n, fn):
    out = np.full(len(a), np.nan)
    for i in range(n - 1, len(a)):
        out[i] = fn(a[i - n + 1:i + 1])
    return out


def build():
    L = LB.Lab()
    d = pickle.load(open("/tmp/lab_cache.pkl", "rb"))
    herds = {"pc": d["hc"], "rc": d["hrc"], "pr": d["hr"], "rr": d["hrr"]}
    btc = json.load(open((Path(__import__("os").environ["HERD_RAW"]) if __import__("os").environ.get("HERD_RAW") else HERE.parents[1] / "research" / "backtest" / "raw") / "btc15m.json"))
    bt = np.array([c["t"] for c in btc], dtype=np.int64)
    bo, bh, bl, bc = (np.array([float(c[k]) for c in btc]) for k in ("o", "h", "l", "c"))
    rows = []
    names = None
    for coin, m in L.mk.items():
        slip = SM.SLIP[coin]
        for tf in TFS:
            tfms = E.TF_MS[tf]
            bars = E.tf_bars(m, tf); A = E.atr(bars)
            n = len(bars["t"]); c, o, h, l = bars["c"], bars["o"], bars["h"], bars["l"]
            vmap = {int(x["t"]): float(x["v"]) for x in L.raw["assets"][coin]["candles_15m"]}
            v15 = np.array([vmap.get(int(t), np.nan) for t in m.t])
            step15 = tfms // M15
            vol = np.array([np.nansum(v15[int(i):int(i) + step15]) for i in bars["i15"]])
            ret = np.concatenate([[0], c[1:] / c[:-1] - 1])
            e10, e30 = ema(c, 10), ema(c, 30)
            er = np.full(n, np.nan)
            for i in range(20, n):
                w = c[i - 20:i + 1]; er[i] = abs(w[-1] - w[0]) / max(1e-12, np.abs(np.diff(w)).sum())
            rng = (h - l) / o
            std5, std10, std20 = (roll(ret, k, np.std) for k in (5, 10, 20))
            ma5, ma10, ma20, ma30 = (roll(c, k, np.mean) / c for k in (5, 10, 20, 30))
            mx20, mn20 = roll(h, 20, np.max) / c, roll(l, 20, np.min) / c
            # BTC bars on the same timeframe
            bb = tf_bars(bt, bo, bh, bl, bc, tf)
            bidx = {int(t): i for i, t in enumerate(bb["t"])}
            bret = np.concatenate([[0], bb["c"][1:] / bb["c"][:-1] - 1])
            gi_all = (bars["t"] + tfms - L.grid[0]) // M15
            hr_ = {k: herds[k][coin] for k in herds}
            for bi in range(30, n - 1):
                t_c = int(bars["t"][bi] + tfms)
                gi = int(gi_all[bi])
                if t_c < L.t_lo + tfms or t_c + tfms > L.t_hi or gi < 4 or gi >= len(L.grid) or np.isnan(A[bi]):
                    continue
                i0 = int(bars["i15"][bi]) + tfms // M15
                if i0 >= len(m.t) - 2: continue
                ref = float(c[bi]); sl_frac = min(SL_ATR * float(A[bi]) / ref, SL_CAP)
                step = tfms // M15
                f = {}
                for k, hh in hr_.items():
                    p = hh["p"][gi]; pp = hh["p"][max(0, gi - step)]; p4 = hh["p"][max(0, gi - 4 * step)]
                    nv = hh["nv"][gi]
                    f[f"p_{k}"] = p if nv >= (3 if k in ("pc", "rc") else 5) else np.nan
                    f[f"dp1_{k}"] = (p - pp) if not (np.isnan(p) or np.isnan(pp)) else np.nan
                    f[f"dp4_{k}"] = (p - p4) if not (np.isnan(p) or np.isnan(p4)) else np.nan
                    f[f"flip_{k}"] = float((not np.isnan(p) and not np.isnan(pp)) and ((p > 0.5) != (pp > 0.5)))
                f["nv_pc"] = float(hr_["pc"]["nv"][gi]); f["nv_rc"] = float(hr_["rc"]["nv"][gi])
                f["cnt_lean_pc"] = hr_["pc"]["pc"][gi]
                gp = hr_["pc"]["gross"][gi]; f["size_lean_pc"] = hr_["pc"]["net"][gi] / gp if gp > 0 else np.nan
                f["burst_long_pc"] = float(hr_["pc"]["nl"][gi] - hr_["pc"]["nl"][max(0, gi - step)])
                f["burst_short_pc"] = float(hr_["pc"]["ns"][gi] - hr_["pc"]["ns"][max(0, gi - step)])
                f["burst_long_pr"] = float(hr_["pr"]["nl"][gi] - hr_["pr"]["nl"][max(0, gi - step)])
                f["burst_short_pr"] = float(hr_["pr"]["ns"][gi] - hr_["pr"]["ns"][max(0, gi - step)])
                f["lean_gap_pc_pr"] = (f["p_pc"] - f["p_pr"]) if not (np.isnan(f["p_pc"]) or np.isnan(f["p_pr"])) else np.nan
                # K-line shape (Alpha158 style)
                rngb = max(h[bi] - l[bi], 1e-12)
                f["kmid"] = (c[bi] - o[bi]) / o[bi]; f["klen"] = (h[bi] - l[bi]) / o[bi]; f["kmid2"] = (c[bi] - o[bi]) / rngb
                f["kup"] = (h[bi] - max(o[bi], c[bi])) / o[bi]; f["klow"] = (min(o[bi], c[bi]) - l[bi]) / o[bi]
                f["ksft2"] = (2 * c[bi] - h[bi] - l[bi]) / rngb
                for k in (1, 2, 3, 6, 12, 24):
                    f[f"roc{k}"] = c[bi] / c[bi - k] - 1
                f["ma5"], f["ma10"], f["ma20"], f["ma30"] = ma5[bi], ma10[bi], ma20[bi], ma30[bi]
                f["std5"], f["std10"], f["std20"] = std5[bi], std10[bi], std20[bi]
                f["max20"], f["min20"] = mx20[bi], mn20[bi]
                f["atr_pct"] = float(A[bi]) / ref; f["range_ratio"] = rng[bi] / max(np.nanmean(rng[max(0, bi - 20):bi + 1]), 1e-9)
                vm = np.mean(vol[max(0, bi - 20):bi]) if bi > 1 else np.nan
                f["vol_ratio"] = vol[bi] / vm if vm and vm > 0 else np.nan
                f["vol_z"] = (vol[bi] - vm) / (np.std(vol[max(0, bi - 20):bi]) + 1e-9) if bi > 5 else np.nan
                f["er20"] = er[bi]; f["trend"] = 1.0 if e10[bi] > e30[bi] else -1.0
                # funding (current and trailing 24h mean), extreme flag vs prior 7 days
                j = bisect_right(m.f_t, t_c) - 1
                f["fund"] = float(m.f_r[j]) if j >= 0 else 0.0
                f["fund24"] = float(m.f_r[max(0, j - 24):j + 1].mean()) if j >= 0 else 0.0
                f["fund_ext"] = 0.0
                if j >= 168:
                    hist = m.f_r[j - 168:j]; lo_, hi_ = np.percentile(hist, 10), np.percentile(hist, 90)
                    f["fund_ext"] = 1.0 if (m.f_r[j] >= hi_ and m.f_r[j] > 0) else (-1.0 if (m.f_r[j] <= lo_ and m.f_r[j] < 0) else 0.0)
                # time of day
                hr = ((t_c // 3_600_000) % 24)
                f["hour_sin"], f["hour_cos"] = math.sin(2 * math.pi * hr / 24), math.cos(2 * math.pi * hr / 24)
                # BTC lead: BTC's last bar and last 4 bars, and the coin's gap to BTC
                bj = bidx.get(int(bars["t"][bi]))
                if bj is not None and bj >= 6:
                    f["btc_ret1"] = float(bret[bj]); f["btc_ret4"] = float(bb["c"][bj] / bb["c"][bj - 4] - 1)
                    f["gap_btc"] = f["roc1"] - f["btc_ret1"]
                else:
                    f["btc_ret1"] = f["btc_ret4"] = f["gap_btc"] = np.nan
                f["tf_30m"], f["tf_1h"], f["tf_4h"] = (float(tf == x) for x in TFS)
                f["coin_sol"] = float(coin == "SOL")
                # labels, both sides
                rl, tl, ol, il = barrier(m, i0, 1, ref, sl_frac, slip)
                rs, ts, os_, is_ = barrier(m, i0, -1, ref, sl_frac, slip)
                rows.append({"coin": coin, "tf": tf, "t": t_c, "i0": i0, "f": f, "sl_frac": sl_frac,
                             "long": (rl, tl, ol), "short": (rs, ts, os_),
                             "cost_R": (2 * (FEE + slip)) / sl_frac})
    names = list(rows[0]["f"])
    X = np.array([[r["f"][k] for k in names] for r in rows], dtype=float)
    out = {"names": names, "X": X, "coin": np.array([r["coin"] for r in rows]), "tf": np.array([r["tf"] for r in rows]),
           "t": np.array([r["t"] for r in rows], dtype=np.int64), "sl_frac": np.array([r["sl_frac"] for r in rows]),
           "rL": np.array([r["long"][0] for r in rows]), "tL": np.array([r["long"][1] for r in rows], dtype=np.int64), "oL": np.array([r["long"][2] for r in rows]),
           "rS": np.array([r["short"][0] for r in rows]), "tS": np.array([r["short"][1] for r in rows], dtype=np.int64), "oS": np.array([r["short"][2] for r in rows]),
           "cost_R": np.array([r["cost_R"] for r in rows]), "t_lo": L.t_lo, "t_hi": L.t_hi, "t_mid": L.t_mid,
           "params": {"sl_atr": SL_ATR, "rr": RR, "sl_cap": SL_CAP, "hold_15m_bars": HOLD15}}
    pickle.dump(out, open("/tmp/ml_ds.pkl", "wb"))
    print("rows", len(rows), "features", len(names), "per tf", {tf: int((out["tf"] == tf).sum()) for tf in TFS})
    print("long win share", float((out["rL"] > 0).mean()), "short", float((out["rS"] > 0).mean()), "mean cost_R", float(out["cost_R"].mean()))
    return out


if __name__ == "__main__":
    build()
