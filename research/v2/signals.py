"""Entry signals for the Herd v2 search. Each returns an int array over timeframe bars: +1 long, -1 short, 0 none.
All inputs are known at the bar close. Herd values are read at the bar close from the 15m-grid herd arrays."""
from __future__ import annotations
import json
from pathlib import Path
from bisect import bisect_right
import numpy as np


def ema(x, n):
    a = 2.0 / (n + 1); out = np.empty(len(x)); out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


_BTC = None


def btc15():
    global _BTC
    if _BTC is None:
        raw = json.load(open((Path(__import__("os").environ["HERD_RAW"]) if __import__("os").environ.get("HERD_RAW") else Path(__file__).resolve().parents[1] / "backtest" / "raw") / "btc15m.json"))
        _BTC = {int(c["t"]): (float(c["o"]), float(c["c"])) for c in raw}
    return _BTC


class Feat:
    """Per (coin, timeframe) features at every bar close."""
    def __init__(self, L, herds, coin, tf, tfms, bars, A):
        n = len(bars["t"])
        self.n = n
        c = bars["c"]
        self.c, self.o, self.h, self.l = c, bars["o"], bars["h"], bars["l"]
        self.A = A
        e10, e30 = ema(c, 10), ema(c, 30)
        self.trend = np.where(e10 > e30, 1, -1)
        er = np.full(n, np.nan)
        for i in range(20, n):
            w = c[i - 20:i + 1]
            er[i] = abs(w[-1] - w[0]) / max(1e-12, np.abs(np.diff(w)).sum())
        self.er = er
        t_c = bars["t"] + tfms
        self.t_c = t_c
        gi = ((t_c - L.grid[0]) // (15 * 60_000)).astype(int)
        ok = (gi >= 0) & (gi < len(L.grid))
        self.herd = {}
        for key, (h, minv) in herds.items():
            p = np.full(n, np.nan); nv = np.zeros(n)
            p[ok] = h[coin]["p"][gi[ok]]; nv[ok] = h[coin]["nv"][gi[ok]]
            p[nv < minv] = np.nan
            self.herd[key] = p
        m = L.mk[coin]
        # funding: current hourly rate against its own prior 7 days (168 hourly points)
        fr = np.zeros(n); fz = np.zeros(n)
        for i in range(n):
            j = bisect_right(m.f_t, int(t_c[i])) - 1
            if j >= 168:
                hist = m.f_r[j - 168:j]
                fr[i] = m.f_r[j]
                lo, hi = np.percentile(hist, 10), np.percentile(hist, 90)
                fz[i] = 1 if (m.f_r[j] >= hi and m.f_r[j] > 0) else (-1 if (m.f_r[j] <= lo and m.f_r[j] < 0) else 0)
        self.fund_ext = fz
        # funding extreme at the 5th / 95th percentile instead of the 10th / 90th
        fz5 = np.zeros(n)
        for i in range(n):
            j = bisect_right(m.f_t, int(t_c[i])) - 1
            if j >= 168:
                hist = m.f_r[j - 168:j]
                lo5, hi5 = np.percentile(hist, 5), np.percentile(hist, 95)
                fz5[i] = 1 if (m.f_r[j] >= hi5 and m.f_r[j] > 0) else (-1 if (m.f_r[j] <= lo5 and m.f_r[j] < 0) else 0)
        self.fund_ext5 = fz5
        # size-weighted lean of each herd: 0.5 + 0.5 * net / gross, read at the bar close
        self.size = {}
        for key, (h, minv) in herds.items():
            sz = np.full(n, np.nan)
            g = h[coin]["gross"][gi[ok]]
            sz[ok] = np.where(g > 0, 0.5 + 0.5 * h[coin]["net"][gi[ok]] / np.where(g > 0, g, 1), np.nan)
            sz[np.isnan(self.herd[key])] = np.nan
            self.size[key] = sz
        # BTC move over the same bar, and the coin's own move
        b = btc15(); step = int(tfms // (15 * 60_000))
        bret = np.full(n, np.nan)
        for i in range(n):
            t0 = int(bars["t"][i]); t1 = t0 + int(tfms) - 15 * 60_000
            if t0 in b and t1 in b: bret[i] = b[t1][1] / b[t0][0] - 1
        self.btc = bret
        self.ret = c / bars["o"] - 1
        bs = np.full(n, np.nan)
        for i in range(20, n):
            w = bret[i - 20:i]
            if not np.isnan(w).any(): bs[i] = w.std()
        self.btc_sd = bs
        # 4-hour UTC session of the bar close; sessions with a first-half edge are chosen in sess_sig()
        self.sess = ((t_c // 3600_000) % 24 // 4).astype(int)
        self.t_mid = L.t_mid
        self.nxt = np.concatenate([c[1:] / c[:-1] - 1, [0.0]])
        # donchian 20
        self.don = np.zeros(n, int)
        for i in range(20, n):
            if c[i] > bars["h"][i - 20:i].max(): self.don[i] = 1
            elif c[i] < bars["l"][i - 20:i].min(): self.don[i] = -1
        # cascade proxy: bar moves >= 1.8 ATR and closes back off its extreme by at least 30% of its range
        self.casc = np.zeros(n, int)
        for i in range(1, n):
            a = A[i]
            if np.isnan(a): continue
            rng = max(bars["h"][i] - bars["l"][i], 1e-12)
            mv = c[i] - bars["o"][i]
            if mv <= -1.8 * a and (c[i] - bars["l"][i]) / rng >= 0.30: self.casc[i] = 1     # flush down then bounce: buy
            elif mv >= 1.8 * a and (bars["h"][i] - c[i]) / rng >= 0.30: self.casc[i] = -1


def conviction(F, bi, d):
    """0 to 4 confirmations at the bar close for a trade in direction d: EMA trend agrees, trending market (efficiency ratio),
    clean herd strongly on the same side, funding at its 5/95 percentile extreme on the side we would fade from."""
    s = int(F.trend[bi] == d) + int(F.er[bi] >= 0.30)
    p = F.herd["pc"][bi]
    if not np.isnan(p) and ((p >= 0.70 and d == 1) or (p <= 0.30 and d == -1)): s += 1
    if -F.fund_ext5[bi] == d: s += 1
    return s


def herd_side(p, lo=0.5):
    """+1 / -1 from P(long), 0 when unknown or exactly 50%."""
    out = np.zeros(len(p), int)
    ok = ~np.isnan(p)
    out[ok & (p > lo)] = 1; out[ok & (p < lo)] = -1
    return out


def sig(F, name):
    n = F.n
    p = lambda k: F.herd[k]
    def lvl(k, hi, lo):
        pp = p(k); o = np.zeros(n, int); ok = ~np.isnan(pp)
        o[ok & (pp >= hi)] = 1; o[ok & (pp <= lo)] = -1; return o
    def aplus(k):
        s = lvl(k, 0.75, 0.25)
        trendy = F.er >= 0.30
        return np.where((s == F.trend) & trendy, s, 0)
    kind, _, arg = name.partition(":")
    if kind == "fund5":
        s5 = -F.fund_ext5.astype(int)
        if arg: s5 = np.where(s5 == herd_side(p(arg)), s5, 0)
        return s5
    if kind == "fundH":      # funding crowded AND the clean herd on the crowded side: fade both
        s5 = -F.fund_ext.astype(int); hs = herd_side(p(arg))
        return np.where(s5 == -hs, s5, 0)
    if kind in ("fundH5", "fundHchop", "fundHtrend"):      # refinements of fundH, written after seeing batch A
        s5 = -(F.fund_ext5 if kind == "fundH5" else F.fund_ext).astype(int); hs = herd_side(p(arg))
        o = np.where(s5 == -hs, s5, 0)
        if kind == "fundHchop": o = np.where(F.er < 0.30, o, 0)
        if kind == "fundHtrend": o = np.where(F.er >= 0.30, o, 0)
        return o
    if kind in ("sz", "sz_trend", "sz_fade"):
        z = F.size[arg]; o = np.zeros(n, int); ok_ = ~np.isnan(z)
        o[ok_ & (z >= 0.75)] = 1; o[ok_ & (z <= 0.25)] = -1
        if kind == "sz_trend": o = np.where(o == F.trend, o, 0)
        if kind == "sz_fade": o = -o
        return o
    if kind in ("tshort", "tshort_er"):
        o = np.where(F.trend == -1, -1, 0)
        if kind == "tshort_er": o = np.where(F.er >= 0.30, o, 0)
        return np.where(np.arange(n) > 30, o, 0)
    if kind == "casc25":
        o = np.zeros(n, int)
        for i in range(1, n):
            a = F.A[i]
            if np.isnan(a): continue
            rng = max(F.h[i] - F.l[i], 1e-12); mv = F.c[i] - F.o[i]
            if mv <= -2.5 * a and (F.c[i] - F.l[i]) / rng >= 0.30: o[i] = 1
            elif mv >= 2.5 * a and (F.h[i] - F.c[i]) / rng >= 0.30: o[i] = -1
        return o
    if kind in ("btclag", "btcfade"):
        o = np.zeros(n, int); ok_ = ~np.isnan(F.btc_sd) & ~np.isnan(F.btc)
        big = ok_ & (np.abs(F.btc) >= 1.5 * np.where(ok_, F.btc_sd, 1))
        lag = np.abs(F.ret) < 0.5 * np.abs(np.where(ok_, F.btc, 0)) * 1.0
        same = np.sign(F.ret) == np.sign(np.where(ok_, F.btc, 0))
        sel = big & (lag | ~same)
        o[sel] = np.sign(F.btc[sel]).astype(int)
        return o if kind == "btclag" else -o
    if kind == "sess":      # sessions whose first-half mean next-bar return has |t| >= 1.5; trade that sign. First half only.
        o = np.zeros(n, int); isn = F.t_c < F.t_mid
        for sx in range(6):
            sel = isn & (F.sess == sx)
            r = F.nxt[sel]
            if len(r) >= 30 and r.std() > 0:
                t = r.mean() / (r.std() / np.sqrt(len(r)))
                if abs(t) >= 1.5: o[F.sess == sx] = 1 if t > 0 else -1
        return o
    if kind == "const": return np.full(n, 1 if arg == "long" else -1)
    if kind == "follow": return lvl(arg, 0.60, 0.40)
    if kind == "strong": return lvl(arg, 0.75, 0.25)
    if kind == "aplus": return aplus(arg)
    if kind == "fade_strong": return -lvl(arg, 0.75, 0.25)
    base, _, filt = arg.partition("+")
    core = {"ema": None, "donch": F.don, "fund": -F.fund_ext, "casc": F.casc}
    if kind in core:
        s = F.trend.copy() if kind == "ema" else core[kind].copy()
        if kind == "ema":
            s = np.where(np.arange(n) > 30, s, 0)
        if arg:   # herd as a filter: the herd must be on the same side
            hs = herd_side(p(arg))
            s = np.where(s == hs, s, 0)
        return s
    raise KeyError(name)


def candidates(s, every=False):
    """Edge-triggered: a bar where the signal turns on or changes sign."""
    out = []
    prev = 0
    for i, v in enumerate(s):
        if v != 0 and (every or v != prev):
            out.append((i, int(v)))
        prev = v
    return out
