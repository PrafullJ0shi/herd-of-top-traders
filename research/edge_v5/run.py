"""Walk-forward folds overlap the holdout, so they are computed only in the --holdout step, after the picks are committed.

Edge v5 (research/prereg/edge-v5-prereg.md): crowd head count, top 1%, liquidation and OI reversals. 11 variants, limit-entry engine PXL.

  python -m research.edge_v5.run --dev       # all 11 on dev, White RC + Hansen SPA, permutation p, folds, picks -> data/edge_v5_picks.json
  python -m research.edge_v5.run --holdout   # picks only, once -> data/edge_v5.json
"""
from __future__ import annotations
import argparse, json, time
import numpy as np, pandas as pd, duckdb
from numba import njit
from research.edge_v3.common import market, COINS, DEV, HOLD, W, ROOT, dn, SLIP, FEE, MAXBARS, boot_p

M = market(); DB = str(W / "edge_v3.duckdb")
B0 = {c: int(M[c]["b"][0]) for c in COINS}; N = {c: len(M[c]["b"]) for c in COINS}
OUT_PICKS = ROOT / "data/edge_v5_picks.json"; OUT = ROOT / "data/edge_v5.json"; CACHE = W / "edge_v5_signals.json"
FOLDS = {"Q1 18 Dec-31 Mar": ("2025-12-18", "2026-03-31"), "Q2 Apr-Jun": ("2026-04-01", "2026-06-30"),
         "Q3 Jul-Sep": ("2026-07-01", "2026-09-30"), "Q4 Oct-17 Nov": ("2026-10-01", "2026-11-17")}
OFF, VALID, K = 0.25, 4, 1.5
WIN = 2880


def monday(day: int) -> int: return day - ((day + 3) % 7)          # 1970-01-01 was a Thursday


# ---------------------------------------------------------------- engine (PXL)
@njit(cache=True)
def sim_limit(o, h, l, c, fund, atr, i, side, k, slip, fee, maxbars, off, valid):
    """Returns R, last occupied bar, net return, fill bar (-1 = unfilled)."""
    n = len(o)
    if i + 1 >= n or not (atr[i] > 0): return np.nan, i, np.nan, -1
    L = c[i] - side * off * atr[i]; e = -1; p0 = 0.0; jend = min(i + valid, n - 1)
    for j in range(i + 1, jend + 1):
        if side == 1:
            if o[j] <= L: p0 = o[j]; e = j; break
            if l[j] < L: p0 = L; e = j; break
        else:
            if o[j] >= L: p0 = o[j]; e = j; break
            if h[j] > L: p0 = L; e = j; break
    if e < 0: return np.nan, jend, np.nan, -1
    d = k * atr[i]; stop = p0 - side * d; tp1 = p0 + side * 2 * d; tp2 = p0 + side * 4 * d
    pnl = 0.0; fees = fee; w = 1.0; got1 = False; last = min(e + maxbars - 1, n - 1); j = e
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
            pnl += w * side * (c[j] * (1 - side * slip) / p0 - 1); fees += w * fee; w = 0.0; break
        if got1: stop = p0
        j += 1
    net = pnl - fees
    return net / (d / p0), j, net, e


def run_trades(coin, idx, sides, seg):
    m = M[coin]; out = []; busy = -1; used = set(); slip = SLIP[coin]; unfilled = 0
    idx = np.asarray(idx, np.int64); sides = np.asarray(sides, np.int64)
    for q in np.argsort(idx, kind="stable"):
        i = int(idx[q]); s = int(sides[q])
        if i < 0 or i >= N[coin] - 1 or i <= busy: continue
        dday = int(m["day"][i])
        if not (seg[0] <= dday <= seg[1]) or dday in used: continue
        R, j, net, e = sim_limit(m["o"], m["h"], m["l"], m["c"], m["fund"], m["atr"], i, s, K, slip, FEE, MAXBARS, OFF, VALID)
        if e < 0:
            busy = j; unfilled += int(np.isfinite(m["atr"][i]) and m["atr"][i] > 0); continue
        fday = int(m["day"][e])
        if fday in used: busy = e; continue
        used.add(fday); busy = j; out.append((coin, i, e, int(m["b"][i]), fday, s, R, net, j))
    df = pd.DataFrame(out, columns=["coin", "i", "fill_i", "b", "day", "side", "R", "net", "exit_i"]); df.attrs["unfilled"] = unfilled
    return df


def run_variant(sig, seg):
    trs, unf = [], 0
    for coin, (i, s) in sig.items():
        if len(i):
            t = run_trades(coin, i, s, seg); unf += t.attrs["unfilled"]; trs.append(t)
    tr = pd.concat(trs, ignore_index=True) if trs else pd.DataFrame(columns=["coin", "i", "fill_i", "b", "day", "side", "R", "net", "exit_i"])
    tr.attrs["unfilled"] = unf; return tr


def daily(tr, seg):
    s = np.zeros(seg[1] - seg[0] + 1)
    if len(tr): np.add.at(s, tr["day"].to_numpy().astype(int) - seg[0], tr["R"].to_numpy(float))
    return s


def summ(tr, seg):
    x = daily(tr, seg); n = len(tr)
    r = {"trades": n, "unfilled_orders": int(tr.attrs.get("unfilled", 0)), "hit": float((tr.R > 0).mean()) if n else None,
         "mean_R": float(tr.R.mean()) if n else None, "total_R": float(tr.R.sum()) if n else 0.0,
         "net_pct_total": float(tr.net.sum() * 100) if n else 0.0, "net_pct_mean": float(tr.net.mean() * 100) if n else None,
         "p": boot_p(x) if n >= 5 else 1.0,
         "by_coin": {c: {"trades": int((tr.coin == c).sum()), "mean_R": float(tr[tr.coin == c].R.mean()) if (tr.coin == c).any() else None} for c in COINS}}
    mid = seg[0] + (seg[1] - seg[0] + 1) // 2
    r["half_total_R"] = [float(tr[tr.day < mid].R.sum()), float(tr[tr.day >= mid].R.sum())] if n else [0.0, 0.0]
    return r


def perm_p(tr, seg, reps=500, seed=17):
    if len(tr) < 5: return 1.0
    rng = np.random.default_rng(seed); actual = tr.R.mean(); ge = 0
    lo = {c: max(0, seg[0] * 96 - B0[c]) for c in COINS}; hi = {c: min(N[c] - 2, (seg[1] + 1) * 96 - 1 - B0[c]) for c in COINS}
    for _ in range(reps):
        ts = []
        for c in COINS:
            x = tr[tr.coin == c]
            if not len(x): continue
            ts.append(run_trades(c, rng.integers(lo[c], hi[c], len(x)), x.side.to_numpy(), seg))
        allt = pd.concat(ts) if ts else None
        m = allt.R.mean() if allt is not None and len(allt) else -np.inf
        ge += int(m >= actual)
    return float((ge + 1) / (reps + 1))


def _boot_idx(n, reps, block, seed):
    rng = np.random.default_rng(seed); p = 1 / block
    idx = np.empty((reps, n), np.int64); idx[:, 0] = rng.integers(0, n, reps)
    j = rng.random((reps, n)) < p; nw = rng.integers(0, n, (reps, n))
    for t in range(1, n): idx[:, t] = np.where(j[:, t], nw[:, t], (idx[:, t - 1] + 1) % n)
    return idx


def white_spa(series: dict, reps=2000, block=5.0, seed=13):
    X = np.vstack(list(series.values())); k, n = X.shape; mu = X.mean(1)
    idx = _boot_idx(n, reps, block, seed)
    Bm = np.stack([X[:, ix].mean(1) for ix in idx])                     # reps x k bootstrap means
    # White RC (non-studentized, centred)
    stat = (np.sqrt(n) * mu).max(); wrc = (np.sqrt(n) * (Bm - mu)).max(1)
    p_white = float((np.sum(wrc >= stat) + 1) / (reps + 1))
    # Hansen SPA (studentized, consistent recentring)
    om = np.sqrt(n) * Bm.std(0); om = np.where(om > 0, om, np.inf)
    t = np.sqrt(n) * mu / om; T = max(0.0, float(t.max()))
    gc = np.where(np.sqrt(n) * mu / om <= -np.sqrt(2 * np.log(np.log(n))), mu, 0.0)
    Ts = np.maximum(0.0, (np.sqrt(n) * (Bm - mu + gc) / om).max(1))
    p_spa = float((np.sum(Ts >= T) + 1) / (reps + 1))
    return p_white, p_spa, float(stat), T


# ---------------------------------------------------------------- features
def trail_q(x, q):
    return pd.Series(x).shift(1).rolling(WIN, min_periods=WIN).quantile(q).to_numpy()


def trail_z(x):
    s = pd.Series(x); mu = s.shift(1).rolling(WIN, min_periods=WIN).mean(); sd = s.shift(1).rolling(WIN, min_periods=WIN).std()
    return ((s - mu) / sd.where(sd > 0)).to_numpy()


def edge(cond):
    cond = np.nan_to_num(cond.astype(float)).astype(bool); return cond & ~np.r_[False, cond[:-1]]


def two_sided(long_c, short_c):
    lo = edge(long_c); sh = edge(short_c); both = lo & sh; lo &= ~both; sh &= ~both
    idx = np.where(lo | sh)[0]; return idx, np.where(lo[idx], 1, -1)


def t1_cohort(con):
    Rs = list(range(monday(DEV[0]), HOLD[1] + 1, 7))
    con.execute("create temp table posday as select distinct a, (b // 96)::integer dday from pos")
    con.execute("create temp table t1 (r integer, a ubigint)")
    for R in Rs:
        con.execute(f"""insert into t1 with el as (select a, sum(net) n90 from d where dn >= {R-90} and dn < {R} group by a having count(*) >= 20),
              el2 as (select * from el where a in (select a from posday where dday >= {R-90} and dday < {R})),
              q as (select quantile_cont(n90, 0.99) q99 from el2)
              select {R}, a from el2, q where n90 >= q99 and n90 > 0""")
    t1 = con.execute("select r, a from t1").df()
    sizes = t1.groupby("r").size().reindex(Rs, fill_value=0)
    valid = sorted(int(r) for r, n in sizes.items() if n >= 10)
    con.execute("create temp table t1v as select * from t1 where r in (" + ",".join(map(str, valid)) + ")")
    return Rs, sizes, valid


def build():
    con = duckdb.connect(DB, read_only=True); con.execute("set memory_limit='4GB'; set threads=4")
    t0 = time.time(); Rs, sizes, valid = t1_cohort(con); print("T1 cohort", f"{time.time()-t0:.0f}s", "valid weeks", len(valid), flush=True)
    wkexpr = "((p.b // 96) - (((p.b // 96) + 3) % 7))"
    flow = duckdb.sql(f"select coin, b, ll, ls from read_parquet('{W}/flow/*.parquet')").df()
    S = {k: {} for k in ("A1", "A2", "B1", "C1", "C2", "C3", "D1", "E1", "E2", "F1", "F2")}
    info = {"t1_weeks": len(Rs), "t1_valid_weeks": len(valid), "t1_size_median": float(sizes[sizes > 0].median()),
            "t1_size_min_valid": int(sizes[sizes >= 10].min()), "t1_size_max": int(sizes.max()),
            "t1_unique": int(con.execute("select count(distinct a) from t1v").fetchone()[0]), "coins": {}}
    for coin in COINS:
        n = N[coin]; b0 = B0[coin]; c = M[coin]["c"]; atr = M[coin]["atr"]
        dup = con.execute(f"select count(*) - count(distinct (a, b)) from pos where coin = '{coin}'").fetchone()[0]
        # crowd state deltas per bucket
        st = con.execute(f"""with x as (select a, b, pl * px v from pos where coin = '{coin}'),
              y as (select a, b, case when abs(v) < 100 then 0 when v > 0 and v <= 50000 then 1 when v < 0 and v >= -50000 then 2 when v > 0 then 3 else 4 end s from x),
              z as (select b, s, coalesce(lag(s) over (partition by a order by b), 0) ps from y)
              select b, sum((s=1)::int) - sum((ps=1)::int) d1, sum((s=2)::int) - sum((ps=2)::int) d2,
                        sum((s=3)::int) - sum((ps=3)::int) d3, sum((s=4)::int) - sum((ps=4)::int) d4 from z group by b order by b""").df()
        D = np.zeros((n, 4))
        bi = st.b.to_numpy() - b0; ok = (bi >= 0) & (bi < n)
        for k_, col in enumerate(("d1", "d2", "d3", "d4")): np.add.at(D[:, k_], bi[ok], st[col].to_numpy(float)[ok])
        C = D.cumsum(0); SL, SS, BL, BS = C.T
        r_small = np.where(SL + SS > 0, SL / np.maximum(SL + SS, 1), np.nan)
        r_all = np.where(SL + SS + BL + BS > 0, (SL + BL) / np.maximum(SL + SS + BL + BS, 1), np.nan)
        # A
        S["A1"][coin] = two_sided(r_small <= trail_q(r_small, 0.05), r_small >= trail_q(r_small, 0.95))
        S["A2"][coin] = two_sided(r_all <= trail_q(r_all, 0.05), r_all >= trail_q(r_all, 0.95))
        # B
        g = r_small - np.r_[np.full(16, np.nan), r_small[:-16]]; zg = trail_z(g)
        S["B1"][coin] = two_sided(zg <= -2, zg >= 2)
        # OI changes
        oi = con.execute(f"select b, sum(abs(pl) - abs(sp)) / 2 du from pos where coin = '{coin}' group by b").df()
        du = np.zeros(n); bi = oi.b.to_numpy() - b0; ok = (bi >= 0) & (bi < n); np.add.at(du, bi[ok], oi.du.to_numpy(float)[ok])
        doi4 = pd.Series(du * c).rolling(16, min_periods=16).sum().to_numpy()
        r4 = c / np.r_[np.full(16, np.nan), c[:-16]] - 1
        hi = doi4 >= trail_q(doi4, 0.99); lo_ = doi4 <= trail_q(doi4, 0.01)
        S["F1"][coin] = two_sided(hi & (r4 < 0), hi & (r4 > 0))
        S["F2"][coin] = two_sided(lo_ & (r4 < 0), lo_ & (r4 > 0))
        # E liquidations
        f = flow[flow.coin == coin]; ll = np.zeros(n); ls = np.zeros(n); bi = f.b.to_numpy() - b0; ok = (bi >= 0) & (bi < n)
        np.add.at(ll, bi[ok], f.ll.to_numpy(float)[ok]); np.add.at(ls, bi[ok], f.ls.to_numpy(float)[ok])
        L4 = pd.Series(ll).rolling(4, min_periods=4).sum().to_numpy(); S4 = pd.Series(ls).rolling(4, min_periods=4).sum().to_numpy()
        eL = (L4 >= trail_q(L4, 0.99)) & (L4 >= 100000); eS = (S4 >= trail_q(S4, 0.99)) & (S4 >= 100000)
        c4 = np.r_[np.full(4, np.nan), c[:-4]]
        S["E1"][coin] = two_sided(eL, eS)
        S["E2"][coin] = two_sided(eL & (c <= c4 - 2 * atr), eS & (c >= c4 + 2 * atr))
        # T1 flow (D) and adds (C3)
        tf = con.execute(f"""select p.b, sum((p.pl - p.sp) * p.px) fl from pos p join t1v t on t.a = p.a and t.r = {wkexpr}
                             where p.coin = '{coin}' group by p.b""").df()
        fl = np.zeros(n); bi = tf.b.to_numpy() - b0; ok = (bi >= 0) & (bi < n); np.add.at(fl, bi[ok], tf.fl.to_numpy(float)[ok])
        zf = trail_z(pd.Series(fl).rolling(16, min_periods=16).sum().to_numpy())
        S["D1"][coin] = two_sided((zf >= 1.5) & (zg <= -1.5), (zf <= -1.5) & (zg >= 1.5))
        ad = con.execute(f"""select p.b, sign(p.pl)::int side from pos p join t1v t on t.a = p.a and t.r = {wkexpr}
                             where p.coin = '{coin}' and abs(p.sp * p.px) >= 20000 and sign(p.pl) = sign(p.sp) and abs(p.pl) >= 1.5 * abs(p.sp)""").df()
        S["C3"][coin] = (ad.b.to_numpy() - b0, ad.side.to_numpy())
        en = con.execute(f"""select p.b, p.side, p.a from ent p join t1v t on t.a = p.a and t.r = {wkexpr} where p.coin = '{coin}' order by p.b""").df()
        S["C1"][coin] = (en.b.to_numpy() - b0, en.side.to_numpy())
        idx2, sd2 = [], []
        for side in (1, -1):
            y = en[en.side == side]; bs = y.b.to_numpy(); as_ = y.a.to_numpy()
            def cnt(bb):
                m_ = (bs > bb - 16) & (bs <= bb); return len(set(as_[m_]))
            for bb in sorted(set(bs)):
                if cnt(bb) >= 2 and cnt(bb - 1) < 2: idx2.append(bb - b0); sd2.append(side)
        S["C2"][coin] = (np.array(idx2, np.int64), np.array(sd2, np.int64))
        info["coins"][coin] = {"dup_rows": int(dup), "small_holders_end": int(SL[-1] + SS[-1]), "all_holders_end": int(C[-1].sum()),
                               "c1_entries": int(len(en)), "c3_adds": int(len(ad))}
        print(coin, "done", f"{time.time()-t0:.0f}s", {k: len(v[coin][0]) for k, v in S.items()}, flush=True)
    con.close(); return S, info


def persistence():
    con = duckdb.connect(DB, read_only=True); con.execute("set memory_limit='3GB'; set threads=4")
    st = 20410; wins = [(st + 90 * k, st + 90 * (k + 1)) for k in range(4)]; out = []
    for (a0, a1), (b0_, b1) in zip(wins[:-1], wins[1:]):
        df = con.execute(f"""with w1 as (select a, sum(net) n1 from d where dn >= {a0} and dn < {a1} group by a having count(*) >= 20),
                                w2 as (select a, sum(net) n2 from d where dn >= {b0_} and dn < {b1} group by a having count(*) >= 20)
                             select w1.a, n1, n2 from w1 join w2 using (a)""").df()
        q1 = df.n1.rank(pct=True); q2 = df.n2.rank(pct=True); row = {"from": [a0, a1], "to": [b0_, b1], "wallets": len(df)}
        for nm, cut in (("top1", 0.99), ("top10", 0.90)):
            m = q1 >= cut; row[nm] = {"n": int(m.sum()), "stay_same_group": float((q2[m] >= cut).mean()), "chance": 1 - cut,
                                     "in_profit_next": float((df.n2[m] > 0).mean()), "median_next_net": float(df.n2[m].median())}
        row["all_in_profit_next"] = float((df.n2 > 0).mean()); out.append(row)
    con.close()
    for r in out:
        for k in ("from", "to"): r[k] = [str(pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(x))).split()[0] for x in r[k]]
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dev", action="store_true"); ap.add_argument("--holdout", action="store_true"); a = ap.parse_args()
    t = time.time(); S, info = build(); print("signals built", f"{time.time()-t:.0f}s", flush=True)
    if a.dev:
        res, ser = {}, {}
        for name, sig in S.items():
            tr = run_variant(sig, DEV); r = summ(tr, DEV); r["perm_p"] = perm_p(tr, DEV); r["signals"] = {c: int(len(sig[c][0])) for c in sig}
            res[name] = r; ser[name] = daily(tr, DEV)
            print(f"{name} n={r['trades']:4d} hit={(r['hit'] or 0):.3f} meanR={(r['mean_R'] if r['mean_R'] is not None else float('nan')):+.3f} "
                  f"net%={r['net_pct_total']:+.2f} p={r['p']:.3f} perm={r['perm_p']:.3f}", flush=True)
        pw, ps, sw, ss = white_spa(ser)
        picks = {}
        for H in "ABCDEF":
            cand = [(n_, r) for n_, r in res.items() if n_.startswith(H) and r["trades"] >= 30 and (r["mean_R"] or -1) > 0 and r["p"] < 0.10]
            if cand: picks[H] = max(cand, key=lambda z: z[1]["mean_R"])[0]
        out = {"built": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "prereg": "research/prereg/edge-v5-prereg.md", "prereg_commit": "89d15d1",
               "info": info, "white_rc_p_dev": pw, "hansen_spa_p_dev": ps, "white_stat": sw, "spa_stat": ss,
               "picks": picks, "dev": res, "persistence": persistence()}
        OUT_PICKS.write_text(json.dumps(out, indent=1, default=float)); print("PICKS", picks, "White", pw, "SPA", ps, flush=True)
    if a.holdout:
        P = json.loads(OUT_PICKS.read_text()); picks = P["picks"]; k = max(1, len(picks)); res = {}
        folds = {}
        for nm, (s0, s1) in FOLDS.items():
            seg = (dn(s0), dn(s1)); folds[nm] = {}
            for name, sig in S.items():
                tr = run_variant(sig, seg)
                folds[nm][name] = {"trades": len(tr), "mean_R": float(tr.R.mean()) if len(tr) else None, "total_R": float(tr.R.sum()) if len(tr) else 0.0,
                                   "net_pct_total": float(tr.net.sum() * 100) if len(tr) else 0.0}
        P["folds"] = folds
        for H, name in picks.items():
            tr = run_variant(S[name], HOLD); r = summ(tr, HOLD); r["perm_p"] = perm_p(tr, HOLD)
            wf_pos = sum(1 for f in P["folds"].values() if (f[name]["mean_R"] or -1) > 0)
            r["wf_positive_folds"] = wf_pos
            r["pass"] = bool(r["trades"] >= 20 and (r["mean_R"] or -1) > 0 and r["net_pct_total"] > 0 and all(h > 0 for h in r["half_total_R"])
                             and r["p"] < 0.05 / k and r["perm_p"] < 0.05 and P["white_rc_p_dev"] < 0.05 and P["hansen_spa_p_dev"] < 0.05 and wf_pos >= 3)
            res[name] = r; tr.to_csv(ROOT / f"data/edge_v5_holdout_{name}.csv", index=False); print(name, r, flush=True)
        P["holdout"] = res; P["holdout_run"] = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
        OUT.write_text(json.dumps(P, indent=1, default=float))


if __name__ == "__main__":
    main()
