"""Long-history, non-herd strategy families on 4h bars (HYPE, SOL; BTC and ETH as a cross-check).
The herd needs wallet fills, which only go back about 5 weeks. Everything here needs only candles and funding,
which go back ~2.3 years (HYPE: since Dec 2024). Same honesty rules: costs, real funding, leverage L, expanding-window
walk-forward, a reality check and a deflated Sharpe over every variant tried. Writes research/long/long.json."""
from __future__ import annotations
import json, math, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "edge"))
import stats as S

RAW = HERE / "raw"
H4 = 4 * 3600_000
LEV = 2.0                       # fixed leverage on every variant (far from the 10x liquidation line on 4h bars)
FEE = 0.00045
SLIP = {"HYPE": 0.0003, "SOL": 0.0002, "BTC": 0.0001, "ETH": 0.00015}
OOS_START = 1748736000000       # 2025-06-01 UTC
BLOCK = 60 * 6                  # 60 days of 4h bars
MIN_TRAIN = 150 * 6
COINS = ["HYPE", "SOL", "BTC", "ETH"]
BARS_Y = 6 * 365


def load(coin):
    c = json.load(open(RAW / f"{coin}_4h.json")); f = json.load(open(RAW / f"{coin}_funding.json"))
    t = np.array([int(x["t"]) for x in c], np.int64)
    d = {"t": t, **{k: np.array([float(x[k]) for x in c]) for k in ("o", "h", "l", "c")}}
    ft = np.array([int(x["time"]) for x in f], np.int64); fr = np.array([float(x["fundingRate"]) for x in f])
    # funding sum per 4h bar (sum of hourly rates inside the bar) and trailing 24h mean at the bar close
    fsum = np.zeros(len(t)); f24 = np.full(len(t), np.nan)
    for i, ti in enumerate(t):
        m = (ft >= ti) & (ft < ti + H4); fsum[i] = fr[m].sum()
        m2 = (ft >= ti + H4 - 24 * 3600_000) & (ft < ti + H4)
        if m2.sum() >= 18: f24[i] = fr[m2].mean()
    d["fund"] = fsum; d["f24"] = f24
    # z-score of the 24h mean against the prior 30 days of the same series (known at the bar close)
    z = np.full(len(t), np.nan)
    for i in range(30 * 6, len(t)):
        w = f24[i - 30 * 6:i]; w = w[~np.isnan(w)]
        if len(w) > 60 and w.std() > 0 and not np.isnan(f24[i]): z[i] = (f24[i] - w.mean()) / w.std()
    d["fz"] = z
    c_ = d["c"]; n = len(c_)
    d["ret"] = np.concatenate([[0.0], c_[1:] / c_[:-1] - 1])
    er = np.full(n, np.nan)
    for i in range(20, n):
        w = c_[i - 20:i + 1]; er[i] = abs(w[-1] - w[0]) / max(1e-12, np.abs(np.diff(w)).sum())
    d["er"] = er
    return d


def ema(x, n):
    a = 2 / (n + 1); o = np.empty(len(x)); o[0] = x[0]
    for i in range(1, len(x)): o[i] = a * x[i] + (1 - a) * o[i - 1]
    return o


def rsi(c, n):
    dlt = np.diff(c, prepend=c[0]); up = np.where(dlt > 0, dlt, 0.0); dn = np.where(dlt < 0, -dlt, 0.0)
    a = 1 / n; ru = np.empty(len(c)); rd = np.empty(len(c)); ru[0] = rd[0] = 0
    for i in range(1, len(c)):
        ru[i] = (1 - a) * ru[i - 1] + a * up[i]; rd[i] = (1 - a) * rd[i - 1] + a * dn[i]
    return 100 - 100 / (1 + ru / np.maximum(rd, 1e-12))


def stateful(enter, exit_fn, n):
    """enter[i] in {-1,0,1}; exit_fn(i, pos) -> True to flatten. Returns target position after each bar close."""
    s = np.zeros(n, int); pos = 0
    for i in range(n):
        if pos != 0 and exit_fn(i, pos): pos = 0
        if pos == 0 and enter[i] != 0: pos = int(enter[i])
        s[i] = pos
    return s


def hold(enter, H):
    n = len(enter); s = np.zeros(n, int); left = 0; pos = 0
    for i in range(n):
        if left > 0: left -= 1
        else: pos = 0
        if pos == 0 and enter[i] != 0: pos = int(enter[i]); left = H
        s[i] = pos
    return s


def build_variants():
    V = {}
    for n in (6, 12, 30, 60):
        V[f"tsmom{n}"] = ("trend", lambda d, c, n=n: np.where(np.arange(len(d["c"])) > n, np.sign(np.concatenate([np.zeros(n), d["c"][n:] / d["c"][:-n] - 1])), 0).astype(int))
        V[f"tsmom{n}_long"] = ("trend", lambda d, c, n=n: np.maximum(V[f"tsmom{n}"][1](d, c), 0))
    for f_, s_ in ((5, 20), (10, 30), (20, 60), (10, 50)):
        V[f"ema{f_}_{s_}"] = ("trend", lambda d, c, f_=f_, s_=s_: np.where(np.arange(len(d["c"])) > s_, np.sign(ema(d["c"], f_) - ema(d["c"], s_)), 0).astype(int))
    for n in (20, 40, 60):
        def donch(d, c, n=n):
            cl, h, l = d["c"], d["h"], d["l"]; N = len(cl); ent = np.zeros(N, int)
            for i in range(n, N):
                if cl[i] > h[i - n:i].max(): ent[i] = 1
                elif cl[i] < l[i - n:i].min(): ent[i] = -1
            s = np.zeros(N, int); pos = 0
            for i in range(N):
                if ent[i] != 0: pos = ent[i]
                s[i] = pos
            return s
        V[f"donch{n}"] = ("trend", donch)
    for n, lo, hi in ((14, 25, 75), (2, 10, 90)):
        def rr(d, c, n=n, lo=lo, hi=hi, gate=None):
            r = rsi(d["c"], n); ent = np.where(r < lo, 1, np.where(r > hi, -1, 0)); ent[:30] = 0
            if gate == "chop": ent = np.where(d["er"] < 0.30, ent, 0)
            return stateful(ent, lambda i, pos: (pos == 1 and r[i] > 50) or (pos == -1 and r[i] < 50), len(r))
        V[f"rsi{n}_rev"] = ("revert", rr)
        V[f"rsi{n}_rev_chop"] = ("revert", lambda d, c, rr=rr: rr(d, c, gate="chop"))
    for n in (20, 50):
        def bb(d, c, n=n):
            cl = d["c"]; N = len(cl); z = np.full(N, np.nan)
            for i in range(n, N):
                w = cl[i - n:i]; z[i] = (cl[i] - w.mean()) / max(1e-12, w.std())
            ent = np.where(z <= -2, 1, np.where(z >= 2, -1, 0)); ent[:n] = 0
            return stateful(ent, lambda i, pos: abs(z[i]) < 0.5 or (pos == 1 and z[i] > 0) or (pos == -1 and z[i] < 0), N)
        V[f"boll{n}_rev"] = ("revert", bb)
    for thr in (1.5, 2.0):
        for Hh in (6, 18):
            def ff(d, c, thr=thr, Hh=Hh, gate=None):
                z = np.nan_to_num(d["fz"]); ent = np.where(z >= thr, -1, np.where(z <= -thr, 1, 0))
                if gate == "chop": ent = np.where(d["er"] < 0.30, ent, 0)
                if gate == "trend": ent = np.where(d["er"] >= 0.30, ent, 0)
                return hold(ent, Hh)
            V[f"fundfade_z{thr}_h{Hh}"] = ("funding", ff)
    V["fundfade_z2.0_h18_chop"] = ("funding", lambda d, c: V["fundfade_z2.0_h18"][1](d, c, gate=None) * 0 + (lambda z, e: hold(np.where(e < 0.30, np.where(z >= 2.0, -1, np.where(z <= -2.0, 1, 0)), 0), 18))(np.nan_to_num(d["fz"]), np.nan_to_num(d["er"], nan=1.0)))
    V["fundfade_z2.0_h18_trend"] = ("funding", lambda d, c: (lambda z, e: hold(np.where(e >= 0.30, np.where(z >= 2.0, -1, np.where(z <= -2.0, 1, 0)), 0), 18))(np.nan_to_num(d["fz"]), np.nan_to_num(d["er"], nan=0.0)))
    for k in (1.5, 2.5):
        for sgn, nm in ((1, "follow"), (-1, "fade")):
            def bl(d, c, k=k, sgn=sgn):
                if c == "BTC" or "btc" not in d: return np.zeros(len(d["c"]), int)
                b = d["btc"]; N = len(b); sd = np.full(N, np.nan)
                for i in range(30, N): sd[i] = np.nanstd(b[i - 30:i])
                ent = np.where(np.abs(b) >= k * np.nan_to_num(sd, nan=1e9), sgn * np.sign(b), 0).astype(int)
                return hold(ent, 1)
            V[f"btc_{nm}{k}"] = ("lead", bl)
    return V


def returns(d, s, coin):
    """Per-bar equity return of target positions s (set at bar close, earned over the next bar)."""
    n = len(s); r = np.zeros(n); sp = np.concatenate([[0], s[:-1]])         # position held during bar i was set at i-1
    cost = FEE + SLIP[coin]
    gross = LEV * (sp * d["ret"] - sp * d["fund"])
    prev = np.concatenate([[0], sp[:-1]])
    r = gross - LEV * cost * np.abs(sp - prev)
    # isolated-margin wipe-out inside the bar
    cprev = np.concatenate([[d["c"][0]], d["c"][:-1]])
    adv = np.where(sp > 0, d["l"] / cprev - 1, np.where(sp < 0, -(d["h"] / cprev - 1), 0.0))
    r = np.where(LEV * adv <= -0.9, -0.95, r)
    return r


def stats(r):
    r = np.asarray(r); n = len(r)
    if n < 10 or r.std() == 0: return {"n": n, "sharpe": 0.0, "growth": 100.0, "maxdd": 0.0}
    eq = 100 * np.cumprod(1 + r); pk = np.maximum.accumulate(np.concatenate([[100], eq]))[1:]
    return {"n": n, "sharpe": float(r.mean() / r.std() * math.sqrt(BARS_Y)), "growth": float(eq[-1]), "maxdd": float((1 - eq / pk).max())}


def trades(s):
    sp = np.concatenate([[0], s[:-1]]); return int(((sp != np.concatenate([[0], sp[:-1]])) & (sp != 0)).sum())


def main():
    D = {c: load(c) for c in COINS}
    # BTC bar returns aligned by timestamp for the lead-lag family
    bt = {int(t): r for t, r in zip(D["BTC"]["t"], D["BTC"]["ret"])}
    for c in ("HYPE", "SOL", "ETH"):
        D[c]["btc"] = np.array([bt.get(int(t), np.nan) for t in D[c]["t"]])
    # common timeline
    T = D["SOL"]["t"]
    V = build_variants()
    R = {}; Pos = {}
    for name, (fam, fn) in V.items():
        R[name] = {}; Pos[name] = {}
        for c in COINS:
            s = fn(D[c], c); Pos[name][c] = s; R[name][c] = returns(D[c], s, c)
    # seasonality: slots learned on the training part only, applied in the next block (walk-forward by construction)
    def slot(t): return (((t // 86400000) + 3) % 7) * 6 + ((t // H4) % 6)       # weekday x 4h slot
    def season_returns(c, thr):
        d = D[c]; n = len(d["c"]); s = np.zeros(n, int); sl = slot(d["t"]); nxt = np.concatenate([d["ret"][1:], [0.0]])
        starts = [i for i in range(n) if d["t"][i] >= OOS_START and (i == 0 or d["t"][i - 1] < OOS_START or (i - first_oos(d)) % BLOCK == 0)]
        fo = first_oos(d)
        for b0 in range(fo, n, BLOCK):
            tr = slice(0, b0); sign = np.zeros(42, int)
            for k in range(42):
                m = sl[tr] == k; x = nxt[tr][m]
                if len(x) >= 40 and x.std() > 0:
                    t_ = x.mean() / (x.std() / math.sqrt(len(x)))
                    if abs(t_) >= thr: sign[k] = 1 if t_ > 0 else -1
            for i in range(b0, min(n, b0 + BLOCK)): s[i] = sign[sl[i]]
        return s
    def first_oos(d): return int(np.searchsorted(d["t"], OOS_START))
    for thr in (2.0, 3.0):
        nm = f"season_t{thr}"; V[nm] = ("season", None); R[nm] = {}; Pos[nm] = {}
        for c in COINS:
            s = season_returns(c, thr); Pos[nm][c] = s; R[nm][c] = returns(D[c], s, c)
    names = list(V)
    # benchmarks (never counted as variants)
    bench = {}
    for c in COINS:
        for nm, sgn in (("buyhold", 1), ("shorthold", -1)):
            s = np.full(len(D[c]["c"]), sgn, int); bench[f"{nm}|{c}"] = returns(D[c], s, c)
    # OOS slice per coin and pooled series on the SOL clock (HYPE joins when it exists)
    idx = {c: np.searchsorted(D[c]["t"], OOS_START) for c in COINS}
    def pooled(name, coins=("HYPE", "SOL"), a=0, b=None):
        mats = []
        for c in coins:
            d = D[c]; m = d["t"] >= a
            if b is not None: m &= d["t"] < b
            mats.append(dict(zip(d["t"][m], R[name][c][m])))
        ts = sorted(set().union(*[m.keys() for m in mats]))
        return np.array(ts), np.array([np.mean([m[t] for m in mats if t in m]) for t in ts])
    out = {"window": {"oos_from_ms": OOS_START, "bars_4h": {c: len(D[c]["t"]) for c in COINS}, "first_bar_ms": {c: int(D[c]["t"][0]) for c in COINS}, "last_bar_ms": int(D["SOL"]["t"][-1]),
                      "leverage": LEV, "fee": FEE, "slip": SLIP, "block_days": 60},
           "variants": {}, "families": {nm: V[nm][0] for nm in names}}
    series = {}
    for nm in names:
        ts, p = pooled(nm, a=OOS_START); series[nm] = (ts, p)
        rec = {"family": V[nm][0], "pooled": stats(p)}
        for c in COINS:
            rr = R[nm][c][idx[c]:]; rec[c] = {**stats(rr), "trades": trades(Pos[nm][c][idx[c]:])}
        isr = pooled(nm, b=OOS_START)[1]; rec["train_sharpe"] = stats(isr)["sharpe"]
        # sign check on the other two coins
        rec["cross_BTC_ETH_sharpe"] = float(np.mean([rec["BTC"]["sharpe"], rec["ETH"]["sharpe"]]))
        # share of 60-day OOS blocks with a positive pooled result
        ts_, p_ = series[nm]; nb = len(p_) // BLOCK + 1
        bl = [p_[k * BLOCK:(k + 1) * BLOCK].sum() for k in range(nb) if len(p_[k * BLOCK:(k + 1) * BLOCK]) > 60]
        rec["pos_blocks"] = [int(sum(x > 0 for x in bl)), len(bl)]
        out["variants"][nm] = rec
    # benchmarks
    out["bench"] = {k: stats(v[idx[k.split("|")[1]]:]) for k, v in bench.items()}
    # reality check + deflated Sharpe over every variant (pooled OOS series, 4h bars, block 18 bars = 3 days)
    L = min(len(series[n][1]) for n in names)
    Dm = np.stack([series[n][1][-L:] for n in names], 1)
    rc = S.reality_check(Dm, n_boot=1000, block=18)
    sh = np.array([stats(Dm[:, k])["sharpe"] for k in range(len(names))]); per = Dm.mean(0) / np.maximum(Dm.std(0), 1e-12)
    kb = int(np.argmax(per)); x = Dm[:, kb]
    sk = float(((x - x.mean()) ** 3).mean() / x.std() ** 3); ku = float(((x - x.mean()) ** 4).mean() / x.std() ** 4)
    out["reality"] = {"n_variants": len(names), "reality_check_p": rc, "best": names[kb], "best_sharpe": float(sh[kb]),
                      "dsr_best": S.dsr(float(per[kb]), L, len(names), sk, ku, sr_var=float(per.var(ddof=1))), "n_obs": L}
    # walk-forward selection: at each 60-day block, take the variant with the best TRAIN Sharpe (pooled HYPE+SOL, all earlier data)
    sel = []; chain = []; chain_fam = {}
    fo = max(idx.values()); blocks = list(range(0, 10 ** 6))
    t_all = series[names[0]][0]   # OOS timeline
    nblk = int(math.ceil(len(t_all) / BLOCK))
    for k in range(nblk):
        a = t_all[k * BLOCK]; b = t_all[min(len(t_all) - 1, (k + 1) * BLOCK - 1)] + 1
        best, bsh = None, -9
        for nm in names:
            ts, p = pooled(nm, b=a)
            if len(p) < MIN_TRAIN: continue
            sh_ = stats(p)["sharpe"]
            if sh_ > bsh: best, bsh = nm, sh_
        if best is None: continue
        ts, p = pooled(best, a=a, b=b)
        sel.append({"block_from_ms": int(a), "picked": best, "train_sharpe": bsh, "block_return": float(np.prod(1 + p) - 1)})
        chain.append(p)
    allr = np.concatenate(chain) if chain else np.array([])
    out["walk_forward"] = {"blocks": sel, "stats": stats(allr), "bootstrap_p_mean_gt0": S.boot_p_mean_gt0(allr) if len(allr) else None}
    for c in ("HYPE", "SOL"):
        out["walk_forward"][f"{c}_buyhold_oos"] = out["bench"][f"buyhold|{c}"]
    # the same procedure with a random pick each block, 200 draws: what luck alone gives
    rng = np.random.default_rng(3); rnd = []
    for _ in range(200):
        ch = []
        for k, blk in enumerate(sel):
            nm = names[int(rng.integers(len(names)))]; a = blk["block_from_ms"]; b = t_all[min(len(t_all) - 1, (k + 1) * BLOCK - 1)] + 1
            ch.append(pooled(nm, a=a, b=b)[1])
        rnd.append(stats(np.concatenate(ch))["growth"])
    out["walk_forward"]["random_pick_growth_pctl"] = [float(np.percentile(rnd, q)) for q in (5, 50, 95)]
    # top table
    ranked = sorted(names, key=lambda n: -out["variants"][n]["pooled"]["sharpe"])
    out["top"] = ranked[:12]
    (HERE / "long.json").write_text(json.dumps(out, default=float))
    print(json.dumps(out["reality"], default=float)); print(json.dumps(out["walk_forward"]["stats"]), out["walk_forward"]["random_pick_growth_pctl"])
    print(json.dumps(out["bench"], default=float)[:600])
    for n in ranked[:10]:
        v = out["variants"][n]; print(n, round(v["pooled"]["sharpe"], 2), round(v["pooled"]["growth"], 1), "HYPE", round(v["HYPE"]["growth"], 1), "SOL", round(v["SOL"]["growth"], 1), "BTC/ETH sh", round(v["cross_BTC_ETH_sharpe"], 2), "train", round(v["train_sharpe"], 2), v["pos_blocks"])


if __name__ == "__main__":
    main()
