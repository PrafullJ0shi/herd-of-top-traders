"""Edge v3 runner (docs/edge-v3-prereg.md).

  python -m research.edge_v3.hypotheses --dev        all 35 variants on dev, picks written to data/edge_v3_picks.json
  python -m research.edge_v3.hypotheses --holdout    the picked variants on holdout, once; writes data/edge_v3.json
"""
from __future__ import annotations
import argparse, json, time
import numpy as np, pandas as pd, duckdb
from .common import ROOT, W, COINS, SLIP, FEE, DEV, HOLD, market, run_trades, daily, boot_p, dsr, summ

M = market(); LEAN = np.load(W / "edge_v3_lean.npz"); DB = str(W / "edge_v3.duckdb")
B0 = {c: int(M[c]["b"][0]) for c in COINS}; N = {c: len(M[c]["b"]) for c in COINS}


def trail_q(x: np.ndarray, win: int, q: float) -> np.ndarray:
    return pd.Series(x).shift(1).rolling(win, min_periods=win // 2).quantile(q).to_numpy()


# ---------- H1 regimes ----------
def regimes(coin):
    m = M[coin]; b = m["b"]; R = {}
    hr_idx = np.where((b + 1) % 4 == 0)[0]; fh = m["fund"][hr_idx]                     # hourly funding at hour closes
    hi, lo = trail_q(fh, 720, 0.90), trail_q(fh, 720, 0.10); ext = np.zeros(len(b), bool)
    e_h = (fh >= hi) | (fh <= lo); last = np.searchsorted(hr_idx, np.arange(len(b)), "right") - 1
    ext[last >= 0] = e_h[last[last >= 0]] & ~np.isnan(hi[last[last >= 0]]); R["R1"] = ext
    with duckdb.connect(DB, read_only=True) as con:
        fl = con.execute(f"select b, ll + ls liq from read_parquet('{W}/flow/*.parquet') where coin = '{coin}'").df()
    liq = np.zeros(len(b)); liq[fl.b.to_numpy() - B0[coin]] = fl.liq.to_numpy(); s4 = pd.Series(liq).rolling(4).sum().to_numpy()
    q99 = trail_q(s4, 2880, 0.99); R["R2"] = (s4 >= q99) & (s4 > 0) & ~np.isnan(q99)
    v = m["atr"] / m["c"]; q20 = trail_q(v, 2880, 0.20); R["R3"] = (v <= q20) & ~np.isnan(q20)
    R["R4"] = np.isin((m["day"] + 4) % 7, (0, 6))
    q = b % 96; R["R5"] = ((q >= 0) & (q <= 3)) | ((q >= 28) & (q <= 31)) | ((q >= 52) & (q <= 55))
    return R


def h1():
    out = {}
    for coin in COINS:
        nl, ns = LEAN[f"{coin}_nl"], LEAN[f"{coin}_ns"]; tot = nl + ns
        lean = np.where(tot >= 5, nl / np.maximum(tot, 1), 0.5); sig = np.where(lean >= 0.70, 1, np.where(lean <= 0.30, -1, 0))
        Rg = regimes(coin)
        for r, on in Rg.items():
            idx = np.where((sig != 0) & on)[0]
            out.setdefault(f"H1-{r}-F", {})[coin] = (idx, sig[idx], None)
            out.setdefault(f"H1-{r}-X", {})[coin] = (idx, -sig[idx], None)
    return out


# ---------- H2 / H3 events ----------
def events():
    with duckdb.connect(DB, read_only=True) as con:
        con.execute(f"attach '{W}/wf.duckdb' as wf (read_only)")
        e = con.execute("""select e.*, e.b // 96 t, coalesce(w.net >= 10000 and w.green >= 0.5, false) prof, m.a is not null herd, coalesce(m.pers, false) pers
                           from ent e left join wst w on w.a = e.a and w.t = e.b // 96 left join wf.mem m on m.a = e.a and m.t = e.b // 96""").df()
    return e


def h2(e):
    out = {}; big = e[(e.nb < 10000) & (e.na >= 100000)]
    for cname, mask in (("all", np.ones(len(big), bool)), ("prof", big.prof.to_numpy()), ("herd", big.herd.to_numpy()), ("pers", big.pers.to_numpy())):
        for coin in COINS:
            x = big[mask & (big.coin == coin).to_numpy()].sort_values("b"); idx = (x.b.to_numpy() - B0[coin]).astype(np.int64); s = x.side.to_numpy()
            out.setdefault(f"H2-{cname}-F", {})[coin] = (idx, s, None); out.setdefault(f"H2-{cname}-X", {})[coin] = (idx, -s, None)
    return out


def fwd(coin, idx, side, k):
    c = M[coin]["c"]; ok = idx + k < len(c); r = np.full(len(idx), np.nan); r[ok] = side[ok] * (c[idx[ok] + k] / c[idx[ok]] - 1); return r


def event_study(e, seg):
    big = e[(e.nb < 10000) & (e.na >= 100000)]; rows = {}
    for cname in ("all", "prof", "herd", "pers"):
        x = big if cname == "all" else big[big[cname]]
        res = {}
        for k, lab in ((4, "1h"), (16, "4h"), (96, "24h")):
            v = []
            for coin in COINS:
                y = x[(x.coin == coin) & (x.t >= seg[0]) & (x.t <= seg[1])]; idx = (y.b.to_numpy() - B0[coin]).astype(np.int64)
                v.append(fwd(coin, idx, y.side.to_numpy(), k) - 2 * (FEE + SLIP[coin]))
            v = np.concatenate(v); v = v[~np.isnan(v)]
            res[lab] = {"n": int(len(v)), "mean_net_pct": float(100 * v.mean()) if len(v) else None, "hit": float((v > 0).mean()) if len(v) else None}
        rows[cname] = res
    return rows


def h3(e):
    en = e[(e.nb < 1000) & (e.na >= 20000)].copy(); out = {}
    for coin in COINS:
        x = en[en.coin == coin].sort_values(["a", "b"]).reset_index(drop=True); idx = (x.b.to_numpy() - B0[coin]).astype(np.int64)
        f4 = fwd(coin, idx, x.side.to_numpy(), 16); x["f4"] = np.nan_to_num(f4); x["day"] = x.t.astype(np.int64)
        g = pd.factorize(x.a)[0].astype(np.int64); key = g * 100000 + (x.day - 20000).to_numpy()
        agg = pd.DataFrame({"key": key, "n": 1, "s": x.f4, "ss": x.f4 ** 2}).groupby("key", sort=True).sum()
        K = agg.index.to_numpy(); cn, cs, css = (agg[c].cumsum().to_numpy() for c in ("n", "s", "ss"))
        def cum(q):
            j = np.searchsorted(K, q, "right") - 1; ok = (j >= 0) & (K[np.clip(j, 0, None)] // 100000 == q // 100000)
            jj = np.clip(j, 0, None); return [np.where(ok, a[jj], 0.0) for a in (cn, cs, css)]
        base = g * 100000 + (x.day - 20000).to_numpy()
        n1, s1, ss1 = cum(base - 2); n0, s0, ss0 = cum(base - 92); n = n1 - n0; s = s1 - s0; ss = ss1 - ss0
        mu = np.where(n > 0, s / np.maximum(n, 1), 0); sd = np.sqrt(np.maximum(ss / np.maximum(n, 1) - mu ** 2, 0) * n / np.maximum(n - 1, 1))
        tst = np.where((n >= 8) & (sd > 0), mu / (sd / np.sqrt(np.maximum(n, 1))), 0)
        mir = np.where(x.b_end.isna(), -1, x.b_end.fillna(0).to_numpy() - B0[coin]).astype(np.int64)
        for nm, ok in (("S2", (n >= 8) & (mu > 0) & (tst >= 2)), ("S2M", (n >= 8) & (mu >= 0.003) & (tst >= 2))):
            o = np.argsort(idx[ok], kind="stable"); ii, ss_, mm = idx[ok][o], x.side.to_numpy()[ok][o], mir[ok][o]
            out.setdefault(f"H3-{nm}-PX", {})[coin] = (ii, ss_, None); out.setdefault(f"H3-{nm}-MX", {})[coin] = (ii, ss_, mm)
    return out


# ---------- H4 losers ----------
def h4():
    out = {}
    with duckdb.connect(DB, read_only=True) as con:
        lf = con.execute("select coin, b, flow, dunits from lflow").df(); ls = con.execute("select t, coin, units from lstart").df()
    for coin in COINS:
        m = M[coin]; n = N[coin]; x = lf[lf.coin == coin]; flow = np.zeros(n); du = np.zeros(n)
        flow[x.b.to_numpy() - B0[coin]] = x.flow.to_numpy(); du[x.b.to_numpy() - B0[coin]] = x.dunits.to_numpy()
        F = pd.Series(flow).rolling(16).sum(); mu = F.shift(1).rolling(2880, min_periods=1440).mean(); sd = F.shift(1).rolling(2880, min_periods=1440).std()
        z = ((F - mu) / sd).to_numpy()
        for nm, th in (("Z2", 2), ("Z3", 3)):
            idx = np.where(np.abs(np.nan_to_num(z)) >= th)[0]; out.setdefault(f"H4-{nm}", {})[coin] = (idx, -np.sign(z[idx]).astype(int), None)
        st = ls[ls.coin == coin].set_index("t").units; day = m["day"]
        start = st.reindex(day).fillna(0).to_numpy(); cum = pd.Series(du).groupby(day).cumsum().to_numpy()
        lvl = (start + cum) * m["c"]; hi, lo = trail_q(lvl, 2880, 0.90), trail_q(lvl, 2880, 0.10)
        okd = np.isin(day, st.index.to_numpy())
        sig = np.where(okd & (lvl >= hi), -1, np.where(okd & (lvl <= lo), 1, 0)); idx = np.where(sig != 0)[0]
        out.setdefault("H4-LVL", {})[coin] = (idx, sig[idx], None)
    return out


# ---------- H6 ----------
def h6():
    out = {}
    for coin in COINS:
        m = M[coin]; last = np.where((m["b"] + 1) % 16 == 0)[0]; c4 = m["c"][last]
        ema = pd.Series(c4).ewm(span=50, adjust=False).mean().to_numpy(); above = c4 > ema
        up = np.r_[False, above[1:] & ~above[:-1]]; dn_ = np.r_[False, ~above[1:] & above[:-1]]; up[:60] = dn_[:60] = False
        idx = last[up | dn_]; s = np.where(up[up | dn_], -1, 1)
        out[f"H6-{coin}"] = {coin: (idx, s, None)}
    return out


def run_variant(sig: dict, seg, k=1.5, mode=0, tpr=2.0):
    trs = []
    for coin, (idx, s, mir) in sig.items():
        md = 2 if mir is not None else mode
        trs.append(run_trades(M, coin, np.asarray(idx), np.asarray(s), k=k, mode=md, tpr=tpr, mirror=mir, seg=seg))
    return pd.concat(trs, ignore_index=True) if trs else pd.DataFrame(columns=["coin", "day", "R"])


H5_EXITS = [(k, ex) for k in (0.75, 1.5, 3.0) for ex in ("PX", "TP2", "TP4")]


def h5(seg, reps=200):
    rng = np.random.default_rng(7); days = np.arange(seg[0], seg[1] + 1); res = {}
    draws = [{c: (rng.integers(0, 96, len(days)), rng.choice([-1, 1], len(days))) for c in COINS} for _ in range(reps)]
    for k, ex in H5_EXITS:
        means, dser, ntr, shs = [], np.zeros(len(days)), [], []
        for d in draws:
            trs = []
            for c in COINS:
                q, s = d[c]; idx = (days * 96 + q - B0[c]).astype(np.int64); ok = (idx >= 0) & (idx < N[c] - 1)
                trs.append(run_trades(M, c, idx[ok], s[ok], k=k, mode=0 if ex == "PX" else 1, tpr=2.0 if ex == "TP2" else 4.0, seg=seg))
            t = pd.concat(trs); means.append(t.R.mean()); ntr.append(len(t)); dd = daily(t, seg); dser += dd / reps
            shs.append(dd.mean() / dd.std(ddof=1) if dd.std() > 0 else 0.0)
        means = np.array(means)
        res[f"H5-{k}-{ex}"] = {"trades": float(np.mean(ntr)), "mean_R": float(means.mean()), "hit": None, "p": float((means <= 0).mean()),
                               "rep_mean_R_5_95": [float(np.percentile(means, 5)), float(np.percentile(means, 95))],
                               "sharpe_daily": float(np.mean(shs)),
                               "sharpe_daily_of_rep_average": float(dser.mean() / dser.std(ddof=1)), "_daily": dser}
    return res


def all_signals():
    t = time.time(); e = events(); S = {}
    for f in (h1, lambda: h2(e), lambda: h3(e), h4, h6): S.update(f()); print(f"signals {len(S)} {time.time()-t:.0f}s", flush=True)
    return S, e


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dev", action="store_true"); ap.add_argument("--holdout", action="store_true"); a = ap.parse_args()
    S, e = all_signals()
    if a.dev:
        res = {}
        for name, sig in S.items():
            tr = run_variant(sig, DEV); r = summ(tr, DEV); res[name] = r
            print(f"{name:14s} n={r['trades']:4d} hit={r['hit'] or 0:.3f} meanR={r['mean_R'] if r['mean_R'] is not None else float('nan'):+.3f} p={r['p']:.3f}", flush=True)
        res.update(h5(DEV))
        for k in [k for k in res if k.startswith("H5")]: print(k, {kk: v for kk, v in res[k].items() if kk != "_daily"}, flush=True)
        sh = np.array([v["sharpe_daily"] for v in res.values()]); var_sr = float(sh.var(ddof=1))
        # BH over all 35
        names = list(res); ps = np.array([res[n]["p"] for n in names]); o = np.argsort(ps); m = len(ps); bh = np.zeros(m, bool)
        thr = 0.10 * np.arange(1, m + 1) / m; passed = np.where(ps[o] <= thr)[0]
        if len(passed): bh[o[: passed.max() + 1]] = True
        for n_, b_ in zip(names, bh): res[n_]["bh_q10"] = bool(b_)
        picks = {}
        for H in ("H1", "H2", "H3", "H4", "H5", "H6-SOL"):
            c = [(n_, r) for n_, r in res.items() if n_.startswith(H) and r["trades"] >= 30 and (r["mean_R"] or -1) > 0 and r["p"] < 0.10]
            if c: picks[H] = max(c, key=lambda z: z[1]["mean_R"])[0]
        for v in res.values(): v.pop("_daily", None)
        out = {"built": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "n_trials": m, "var_sr_dev": var_sr, "picks": picks, "dev": res, "event_study_dev": event_study(e, DEV)}
        (ROOT / "data/edge_v3_picks.json").write_text(json.dumps(out, indent=1, default=float)); print("PICKS", picks, "var_sr", var_sr)
    if a.holdout:
        P = json.loads((ROOT / "data/edge_v3_picks.json").read_text()); picks = P["picks"]; k = max(1, len(picks)); res = {}
        h5r = h5(HOLD) if any(v.startswith("H5") for v in picks.values()) else {}
        for H, name in picks.items():
            if name.startswith("H5"):
                r = h5r[name]; x = r.pop("_daily"); r["dsr"] = dsr(x, P["n_trials"], P["var_sr_dev"]); r["half_total_R"] = None
            else:
                tr = run_variant(S[name], HOLD); r = summ(tr, HOLD); r["dsr"] = dsr(daily(tr, HOLD), P["n_trials"], P["var_sr_dev"])
                tr.to_csv(ROOT / f"data/edge_v3_holdout_{name}.csv", index=False)
            halves_ok = r.get("half_total_R") is not None and all(h > 0 for h in r["half_total_R"])
            r["pass"] = bool(r["trades"] >= 20 and (r["mean_R"] or -1) > 0 and halves_ok and r["p"] < 0.05 / k and r["dsr"] >= 0.95)
            res[name] = r; print(name, r, flush=True)
        P["holdout"] = res; P["event_study_holdout"] = event_study(e, HOLD); P["holdout_run"] = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
        (ROOT / "data/edge_v3.json").write_text(json.dumps(P, indent=1, default=float))


if __name__ == "__main__":
    main()
