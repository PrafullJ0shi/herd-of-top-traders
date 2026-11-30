"""Edge v4 (research/prereg/edge-v4-prereg.md): persistent-winner cohort hypotheses N1-N4, 7 variants.

  python -m research.edge_v4.run --dev       # all 7 on dev, White reality check, permutation p, picks -> data/edge_v4_picks.json
  python -m research.edge_v4.run --holdout   # picks only, once -> data/edge_v4.json (plus walk-forward folds for information)
"""
from __future__ import annotations
import argparse, json, time
import numpy as np, pandas as pd, duckdb
from research.edge_v3.common import market, run_trades, daily, boot_p, summ, COINS, DEV, HOLD, W, ROOT, dn

M = market(); DB = str(W / "edge_v3.duckdb")
B0 = {c: int(M[c]["b"][0]) for c in COINS}; N = {c: len(M[c]["b"]) for c in COINS}
T_FIRST, T_LAST = DEV[0], HOLD[1]
OUT_PICKS = ROOT / "data/edge_v4_picks.json"; OUT = ROOT / "data/edge_v4.json"; CACHE = W / "edge_v4_cache.npz"


def monday(day: int) -> int: return day - ((day + 3) % 7)          # 1970-01-01 was a Thursday


def cohorts(con):
    """PW(R) and EC(R) for every Monday R covering the test period."""
    Rs = list(range(monday(T_FIRST), T_LAST + 1, 7))
    con.execute("create temp table pwt (r integer, a ubigint)"); con.execute("create temp table ect (r integer, a ubigint)")
    con.execute("create temp table posday as select distinct a, (b // 96)::integer dday from pos")
    # forward 4h signed return per entry, for EC
    con.execute("""create temp table entr as select e.a, e.coin, e.b, e.side, e.side * (x2.c / x1.c - 1) r4 from ent e
                   join px x1 on x1.coin = e.coin and x1.b = e.b join px x2 on x2.coin = e.coin and x2.b = e.b + 16""")
    for R in Rs:
        con.execute(f"""insert into pwt with el as (
              select a, sum(net) n90, count(*) nd,
                     sum(case when dn < {R-60} then net else 0 end) b1, sum(case when dn >= {R-60} and dn < {R-30} then net else 0 end) b2,
                     sum(case when dn >= {R-30} then net else 0 end) b3,
                     count(case when dn < {R-60} then 1 end) c1
              from d where dn >= {R-90} and dn < {R} group by a having count(*) >= 20),
            el2 as (select * from el where a in (select a from posday where dday >= {R-90} and dday < {R})),
            q as (select quantile_cont(n90, 0.9) q90 from el2)
            select {R}, a from el2, q where n90 >= q90 and b1 > 0 and b2 > 0 and b3 > 0 and c1 > 0""")
        con.execute(f"""insert into ect select {R}, a from entr where b >= {(R-90)*96} and b + 16 < {R*96}
                        group by a having count(*) >= 8 and avg((r4 > 0)::int) >= 0.55 and avg(r4) >= 0.003""")
    pw = con.execute("select r, a from pwt").df(); ec = con.execute("select r, a from ect").df()
    return Rs, pw, ec


def build():
    con = duckdb.connect(DB, read_only=True); con.execute("set memory_limit='6GB'; set threads=6")
    t = time.time(); Rs, pw, ec = cohorts(con); print("cohorts", f"{time.time()-t:.0f}s", flush=True)
    sizes = pw.groupby("r").size().reindex(Rs, fill_value=0); ecs = ec.groupby("r").size().reindex(Rs, fill_value=0)
    valid = {int(r) for r, n in sizes.items() if n >= 10}
    con.register("pwdf", pw); con.register("ecdf", ec)
    S = {}
    # N1: PW cluster entries
    ents = con.execute("""select e.coin, e.b, e.side, e.a from ent e join pwdf p on p.a = e.a
                          and p.r = (e.b // 96) - (((e.b // 96) + 3) % 7)""").df()
    ents = ents[((ents.b // 96) - (((ents.b // 96) + 3) % 7)).isin(valid)]
    for K in (2, 3):
        sig = {}
        for coin in COINS:
            x = ents[ents.coin == coin]; idx, sd = [], []
            for side in (1, -1):
                y = x[x.side == side]; byb = y.groupby("b")["a"].apply(set).to_dict()
                for b in sorted(byb):
                    if len(byb[b] | byb.get(b - 1, set())) >= K: idx.append(b - B0[coin]); sd.append(side)
            sig[coin] = (np.array(idx, np.int64), np.array(sd, np.int64), None)
        S[f"N1-K{K}"] = sig
    # PW member positions on the grid (for N2 flow and N3 lean), accumulated in chunks of members to keep memory flat
    members = sorted(pw.a.unique()); mi = {a: k for k, a in enumerate(members)}
    con.register("mem", pd.DataFrame({"a": members}))
    byR = {R: set(pw.a[pw.r == R]) for R in valid}
    AGG = {}
    for coin in COINS:
        n = N[coin]; c = M[coin]["c"]; days = (M[coin]["b"] // 96).astype(np.int64); wk = days - ((days + 3) % 7)
        rows = con.execute(f"select a, b, sp, pl from pos where coin = '{coin}' and a in (select a from mem) order by a, b").df()
        groups = dict(tuple(rows.groupby("a"))); del rows
        flow_units = np.zeros(n); lo = np.zeros(n); sh = np.zeros(n); nh = np.zeros(n, np.int64)
        for a, g in groups.items():
            weeks = [R for R in valid if a in byR[R]]
            if not weeks: continue
            m = np.isin(wk, weeks)
            bi = g.b.to_numpy() - B0[coin]; ok = (bi >= 0) & (bi < n); bi = bi[ok]
            pl = g.pl.to_numpy()[ok]; sp = g.sp.to_numpy()[ok]
            fu = np.zeros(n); np.add.at(fu, bi, pl - sp); flow_units += np.where(m, fu, 0.0)
            arr = np.full(n, np.nan); arr[bi] = pl
            ps = pd.Series(arr).ffill().fillna(0.0).to_numpy()
            ntl = ps * c; big = m & (np.abs(ntl) >= 1000)
            lo += np.where(big & (ntl > 0), ntl, 0.0); sh += np.where(big & (ntl < 0), -ntl, 0.0); nh += big
        AGG[coin] = (flow_units * c, lo, sh, nh); del groups
    # N2: PW net flow change
    for win, nm in ((4, "N2-1H"), (16, "N2-4H")):
        sig = {}
        for coin in COINS:
            f = AGG[coin][0]
            rs = pd.Series(f).rolling(win, min_periods=win).sum()
            mu = rs.shift(1).rolling(2880, min_periods=2880).mean(); sdv = rs.shift(1).rolling(2880, min_periods=2880).std()
            z = ((rs - mu) / sdv).to_numpy(); zp = np.r_[np.nan, z[:-1]]
            wk_ok = np.isin((M[coin]["b"] // 96) - (((M[coin]["b"] // 96) + 3) % 7), list(valid))
            up = (z >= 2) & ~(zp >= 2) & wk_ok; dn_ = (z <= -2) & ~(zp <= -2) & wk_ok
            idx = np.where(up | dn_)[0]; sd = np.where(up[idx], 1, -1)
            sig[coin] = (idx, sd, None)
        S[nm] = sig
    # N3: funding extreme + PW lean
    fund = json.loads((W / "funding.json").read_text())
    for L, nm in ((0.20, "N3-L20"), (0.50, "N3-L50")):
        sig = {}
        for coin in COINS:
            _, lo, sh, nh = AGG[coin]
            lean = np.where(nh >= 3, (lo - sh) / np.maximum(lo + sh, 1e-9), np.nan)
            fr = sorted(fund[coin]); ft = np.array([t for t, _ in fr], np.int64); fv = np.array([r for _, r in fr], float)
            close_ms = (M[coin]["b"] + 1) * 900000; k = np.searchsorted(ft, close_ms, side="right") - 1   # latest funding print at or before the close
            ser = pd.Series(fv); q90 = ser.shift(1).rolling(720, min_periods=720).quantile(0.9).to_numpy(); q10 = ser.shift(1).rolling(720, min_periods=720).quantile(0.1).to_numpy()
            okk = k >= 0; kk = np.clip(k, 0, None); cur = fv[kk]
            hi = okk & (cur >= q90[kk]); lo_ = okk & (cur <= q10[kk])
            cs = hi & (lean <= -L); cl = lo_ & (lean >= L)
            cs_p = np.r_[False, cs[:-1]]; cl_p = np.r_[False, cl[:-1]]
            es = cs & ~cs_p; el = cl & ~cl_p; idx = np.where(es | el)[0]; sd = np.where(el[idx], 1, -1)
            sig[coin] = (idx, sd, None)
        S[nm] = sig
    # N4: EC entries
    e4 = con.execute("""select e.coin, e.b, e.side from ent e join ecdf x on x.a = e.a and x.r = (e.b // 96) - (((e.b // 96) + 3) % 7)""").df()
    S["N4-EC"] = {coin: ((e4[e4.coin == coin].b.to_numpy() - B0[coin]).astype(np.int64), e4[e4.coin == coin].side.to_numpy().astype(np.int64), None) for coin in COINS}
    info = {"weeks": len(Rs), "weeks_ge10_pw": len(valid), "pw_size_median": float(sizes[sizes > 0].median()) if (sizes > 0).any() else 0,
            "pw_size_by_week": {str(int(r)): int(n) for r, n in sizes.items()}, "ec_size_median": float(ecs[ecs > 0].median()) if (ecs > 0).any() else 0,
            "pw_unique": len(members), "ec_unique": int(ec.a.nunique()), "first_valid_week": (pd.Timestamp("1970-01-01") + pd.Timedelta(days=min(valid))).strftime("%Y-%m-%d") if valid else None}
    con.close(); return S, info


def run_variant(sig, seg):
    trs = [run_trades(M, coin, np.asarray(i), np.asarray(s), seg=seg) for coin, (i, s, _) in sig.items() if len(i)]
    return pd.concat(trs, ignore_index=True) if trs else pd.DataFrame(columns=["coin", "i", "b", "day", "side", "R", "net", "exit_i"])


def perm_p(tr, seg, reps=500, seed=17):
    if len(tr) < 5: return 1.0
    rng = np.random.default_rng(seed); actual = tr.R.mean(); ge = 0
    lo = {c: max(0, seg[0] * 96 - B0[c]) for c in COINS}; hi = {c: min(N[c] - 2, (seg[1] + 1) * 96 - 1 - B0[c]) for c in COINS}
    for _ in range(reps):
        ts = []
        for c in COINS:
            x = tr[tr.coin == c]
            if not len(x): continue
            idx = rng.integers(lo[c], hi[c], len(x)); ts.append(run_trades(M, c, idx, x.side.to_numpy(), seg=seg))
        m = pd.concat(ts).R.mean() if ts else np.nan
        ge += int(m >= actual)
    return float((ge + 1) / (reps + 1))


def white_rc(series: dict, reps=2000, block=5.0, seed=13):
    X = np.vstack(list(series.values())); n = X.shape[1]
    stat = (np.sqrt(n) * X.mean(1)).max(); Y = X - X.mean(1, keepdims=True)
    rng = np.random.default_rng(seed); p = 1 / block; ge = 0
    for _ in range(reps):
        idx = np.empty(n, np.int64); idx[0] = rng.integers(0, n)
        j = rng.random(n) < p; nw = rng.integers(0, n, n)
        for t in range(1, n): idx[t] = nw[t] if j[t] else (idx[t - 1] + 1) % n
        ge += int((np.sqrt(n) * Y[:, idx].mean(1)).max() >= stat)
    return float((ge + 1) / (reps + 1)), float(stat)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dev", action="store_true"); ap.add_argument("--holdout", action="store_true"); a = ap.parse_args()
    t = time.time(); S, info = build(); print("signals", {k: {c: len(v[c][0]) for c in v} for k, v in S.items()}, info["weeks_ge10_pw"], f"{time.time()-t:.0f}s", flush=True)
    if a.dev:
        res, ser = {}, {}
        for name, sig in S.items():
            tr = run_variant(sig, DEV); r = summ(tr, DEV); r["perm_p"] = perm_p(tr, DEV); res[name] = r; ser[name] = daily(tr, DEV)
            print(f"{name:8s} n={r['trades']:4d} hit={(r['hit'] or 0):.3f} meanR={(r['mean_R'] if r['mean_R'] is not None else float('nan')):+.3f} p={r['p']:.3f} perm={r['perm_p']:.3f}", flush=True)
        rc_p, rc_stat = white_rc(ser)
        picks = {}
        for H in ("N1", "N2", "N3", "N4"):
            c = [(n_, r) for n_, r in res.items() if n_.startswith(H) and r["trades"] >= 30 and (r["mean_R"] or -1) > 0 and r["p"] < 0.10]
            if c: picks[H] = max(c, key=lambda z: z[1]["mean_R"])[0]
        out = {"built": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "prereg": "research/prereg/edge-v4-prereg.md", "cohort": info,
               "white_rc_p_dev": rc_p, "white_rc_stat_dev": rc_stat, "picks": picks, "dev": res}
        OUT_PICKS.write_text(json.dumps(out, indent=1, default=float)); print("PICKS", picks, "WhiteRC p", rc_p)
    if a.holdout:
        P = json.loads(OUT_PICKS.read_text()); picks = P["picks"]; k = max(1, len(picks)); res = {}
        for H, name in picks.items():
            tr = run_variant(S[name], HOLD); r = summ(tr, HOLD); r["perm_p"] = perm_p(tr, HOLD)
            halves_ok = r.get("half_total_R") is not None and all(h > 0 for h in r["half_total_R"])
            r["pass"] = bool(r["trades"] >= 20 and (r["mean_R"] or -1) > 0 and halves_ok and r["p"] < 0.05 / k and r["perm_p"] < 0.05 and P["white_rc_p_dev"] < 0.10)
            res[name] = r; tr.to_csv(ROOT / f"data/edge_v4_holdout_{name}.csv", index=False); print(name, r, flush=True)
        folds = {}
        for nm, (s0, s1) in {"Q1 18 Dec-31 Mar": ("2025-12-18", "2026-03-31"), "Q2 Apr-Jun": ("2026-04-01", "2026-06-30"),
                             "Q3 Jul-Sep": ("2026-07-01", "2026-09-30"), "Q4 Oct-17 Nov": ("2026-10-01", "2026-11-17")}.items():
            seg = (dn(s0), dn(s1)); folds[nm] = {}
            for name, sig in S.items():
                tr = run_variant(sig, seg); folds[nm][name] = {"trades": len(tr), "mean_R": float(tr.R.mean()) if len(tr) else None, "total_R": float(tr.R.sum()) if len(tr) else 0.0}
        P["holdout"] = res; P["folds"] = folds; P["holdout_run"] = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
        OUT.write_text(json.dumps(P, indent=1, default=float))


if __name__ == "__main__":
    main()
