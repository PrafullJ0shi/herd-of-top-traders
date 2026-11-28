"""Batch D: stress test of the one lead we have, funding extreme + clean herd stacked on the paying side (fade both).

Pinned rule (nothing here changes it): fundH, herd 'rl' (wide real-trader herd, >=3 voters), funding at the 10th/90th percentile of its
own previous 7 days, scale-in exit style scale3_2, tiered cap (1-2 a day, max 4, conviction for 3-4), 6 cells (HYPE, SOL x 30m, 1h, 4h).
Every configuration run here is counted as a variant in the reality check. Writes research/stress/stress_herd.json.
"""
from __future__ import annotations
import itertools, json, math, pickle, random, sys, time
from bisect import bisect_right
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "v2")); sys.path.insert(0, str(HERE.parent / "edge"))
import lab as LB
import sim as SM
import signals as SG
import run_v2 as RV
import stats as S
E = LB.E
DAY = E.DAY
BASE = dict(pct=10, lean=0.5, minv=3, mgt={}, fee=1.0, slip=1.0, cap="tier", maker_fee=None)
FEE0 = (SM.FEE_T, SM.FEE_M, dict(SM.SLIP))


def clean(o):
    if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if (math.isnan(o) or math.isinf(o)) else float(o)
    if isinstance(o, np.integer): return int(o)
    if isinstance(o, np.bool_): return bool(o)
    return o


class World:
    def __init__(self):
        self.L = LB.Lab()
        d = pickle.load(open("/tmp/lab_cache.pkl", "rb"))
        self.d = d
        herds = {"pc": (d["hc"], 3), "rl": (d["hl"], 3)}
        L = self.L
        self.cells = {}
        for coin, m in L.mk.items():
            for tf in RV.TFS:
                bars = E.tf_bars(m, tf); A = E.atr(bars)
                F = SG.Feat(L, herds, coin, tf, E.TF_MS[tf], bars, A)
                gi = ((F.t_c - L.grid[0]) // (15 * 60_000)).astype(int); ok = (gi >= 0) & (gi < len(L.grid))
                p = np.full(F.n, np.nan); nv = np.zeros(F.n)
                p[ok] = d["hl"][coin]["p"][gi[ok]]; nv[ok] = d["hl"][coin]["nv"][gi[ok]]
                self.cells[(coin, tf)] = dict(bars=bars, A=A, F=F, p=p, nv=nv, fz={})
        self.T = int(math.ceil((L.t_hi - L.t_lo) / DAY)) + 1

    def fz(self, key, pct):
        c = self.cells[key]
        if pct in c["fz"]: return c["fz"][pct]
        coin, _ = key; m = self.L.mk[coin]; t_c = c["F"].t_c; out = np.zeros(c["F"].n)
        for i in range(c["F"].n):
            j = bisect_right(m.f_t, int(t_c[i])) - 1
            if j >= 168:
                h = m.f_r[j - 168:j]; lo, hi = np.percentile(h, pct), np.percentile(h, 100 - pct); r = m.f_r[j]
                out[i] = 1 if (r >= hi and r > 0) else (-1 if (r <= lo and r < 0) else 0)
        c["fz"][pct] = out
        return out

    def run(self, cfg, cells=None, rng_bars=None):
        cfg = {**BASE, **cfg}
        L = self.L
        SM.FEE_T = FEE0[0] * cfg["fee"]; SM.FEE_M = (cfg["maker_fee"] if cfg["maker_fee"] is not None else FEE0[1]) * cfg["fee"]
        for k, v in FEE0[2].items(): SM.SLIP[k] = v * cfg["slip"]
        P = {**RV.MGT["scale3_2"], **cfg["mgt"]}
        out = {}
        for key, c in self.cells.items():
            if cells and key not in cells: continue
            F = c["F"]
            if rng_bars is not None:
                cand = rng_bars[key]
            else:
                p = np.where(c["nv"] >= cfg["minv"], c["p"], np.nan)
                hs = np.zeros(F.n, int); ok = ~np.isnan(p)
                hs[ok & (p > cfg["lean"])] = 1; hs[ok & (p < 1 - cfg["lean"])] = -1
                s5 = -self.fz(key, cfg["pct"]).astype(int)
                cand = SG.candidates(np.where(s5 == -hs, s5, 0))
            cap = cfg["cap"]
            out[key] = SM.run_signal(L.mk[key[0]], c["bars"], c["A"], cand, P, L.t_lo, L.t_hi, E.TF_MS[key[1]], cap=cap,
                                     conv=(lambda bi, d, F=F: SG.conviction(F, bi, d)))
        SM.FEE_T, SM.FEE_M = FEE0[0], FEE0[1]
        for k, v in FEE0[2].items(): SM.SLIP[k] = v
        return out

    def daily(self, res):
        x = np.zeros(self.T)
        for tr in res.values():
            for t in tr:
                di = int((t["t_out"] - self.L.t_lo) // DAY)
                if 0 <= di < self.T: x[di] += t["ret"] / len(self.cells)
        return x


def growth(rs):
    g = 1.0
    for r in rs: g *= max(1e-6, 1 + r)
    return g


def summarise(W, res):
    tm = W.L.t_mid
    oos = {f"{k[0]}|{k[1]}": 100 * growth([t["ret"] for t in v if t["t_in"] >= tm]) for k, v in res.items()}
    full = {f"{k[0]}|{k[1]}": 100 * growth([t["ret"] for t in v]) for k, v in res.items()}
    n_oos = sum(1 for v in res.values() for t in v if t["t_in"] >= tm)
    n_all = sum(len(v) for v in res.values())
    rs = [t["ret"] for v in res.values() for t in v if t["t_in"] >= tm]
    days = (W.L.t_hi - tm) / DAY
    return {"oos_usd": oos, "full_usd": full, "oos_lg": float(np.mean([math.log(max(1e-6, x / 100)) for x in oos.values()])),
            "full_lg": float(np.mean([math.log(max(1e-6, x / 100)) for x in full.values()])), "cells_up": int(sum(x > 100 for x in oos.values())),
            "n_oos": n_oos, "n_all": n_all, "tpd": n_all / ((W.L.t_hi - W.L.t_lo) / DAY) / len(res),
            "oos_mean_trade": float(np.mean(rs)) if rs else None, "oos_win": float(np.mean(np.array(rs) > 0)) if rs else None}


def grids():
    G = []   # (group, label, cfg)
    for p in (5, 10, 15, 20, 25): G.append(("funding percentile", f"{p}/{100 - p}", dict(pct=p)))
    for l in (0.5, 0.55, 0.6, 0.7, 0.8): G.append(("herd lean needed", f">{l:.2f}", dict(lean=l)))
    for v in (3, 5, 8, 12): G.append(("min voters", str(v), dict(minv=v)))
    for k in (2.0, 3.0, 4.0, 5.0): G.append(("stop (ATR)", str(k), dict(mgt=dict(stop=k))))
    for k in (48, 96, 192): G.append(("max hold (15m bars)", f"{k * 15 // 60}h", dict(mgt=dict(hold=k))))
    for k in (1.0, 2.0, 3.0): G.append(("trail starts (ATR)", str(k), dict(mgt=dict(act=k))))
    for k in (2.0, 3.0, 4.0): G.append(("trail distance (ATR)", str(k), dict(mgt=dict(trail=k))))
    for n, g in ((1, 0.0), (3, 0.5), (5, 0.3)): G.append(("entry ladder", f"{n} fills", dict(mgt=dict(n=n, gap=g, maker=(n > 1)))))
    for r in (0.01, 0.02, 0.03): G.append(("risk per trade", f"{int(r * 100)}%", dict(mgt=dict(risk=r))))
    for f in (1.0, 1.5, 2.0, 3.0): G.append(("fees x", f"{f:g}", dict(fee=f)))
    for s in (1.0, 2.0, 3.0, 5.0): G.append(("slippage x", f"{s:g}", dict(slip=s)))
    G.append(("costs combined", "fees 2x, slip 3x", dict(fee=2.0, slip=3.0)))
    G.append(("costs combined", "all fills taker fee", dict(maker_fee=FEE0[0])))
    for c in (0, 1, 2, "tier"): G.append(("daily cap", "none" if c == 0 else ("tiered" if c == "tier" else f"{c} a day"), dict(cap=c)))
    for p, l in itertools.product((5, 15, 20), (0.6, 0.7)): G.append(("two-way", f"funding {p}/{100 - p}, lean >{l}", dict(pct=p, lean=l)))
    return G


def rc_student(D, n_boot=2000, seed=0, block=3):
    """Studentised reality check: scale-free (a bigger risk setting of the same bets cannot move it)."""
    D = np.asarray(D, float); T, K = D.shape
    mean = D.mean(0); sd = np.where(D.std(0) > 0, D.std(0), np.inf)
    stat = (np.sqrt(T) * mean / sd).max()
    rng = np.random.default_rng(seed); cnt = 0
    for _ in range(n_boot):
        idx = np.empty(T, int); i = int(rng.integers(0, T))
        for k in range(T):
            idx[k] = i; i = (i + 1) % T if rng.random() > 1 / block else int(rng.integers(0, T))
        if (np.sqrt(T) * (D[idx].mean(0) - mean) / sd).max() >= stat: cnt += 1
    return (cnt + 1) / (n_boot + 1)


def main():
    t0 = time.time(); rnd = np.random.default_rng(7)
    W = World(); tm = W.L.t_mid
    print("world", round(time.time() - t0), "s", flush=True)
    base_res = W.run({}); base = summarise(W, base_res)
    print("BASE", {k: round(v) for k, v in base["oos_usd"].items()}, round(base["oos_lg"], 3), base["n_oos"], flush=True)
    rows, dailies = [], {}
    for g, lab, cfg in grids():
        r = W.run(cfg); s = summarise(W, r)
        rows.append({"group": g, "label": lab, "cfg": cfg, **s}); dailies[f"{g}:{lab}"] = W.daily(r)
        print(g, lab, round(s["oos_lg"], 3), s["cells_up"], s["n_oos"], round(time.time() - t0), flush=True)
    # ---- bootstrap on the pinned rule
    boot = {}
    tr_by_cell = {f"{k[0]}|{k[1]}": [t["ret"] for t in v if t["t_in"] >= tm] for k, v in base_res.items()}
    allr = np.array([r for v in tr_by_cell.values() for r in v])
    NB = 4000
    per = {}
    for ck, rs in tr_by_cell.items():
        rs = np.array(rs)
        if len(rs) == 0: continue
        fin = np.array([100 * growth(rnd.choice(rs, len(rs), replace=True)) for _ in range(NB)])
        per[ck] = {"n": int(len(rs)), "actual": 100 * growth(rs), "p05": float(np.percentile(fin, 5)), "p50": float(np.percentile(fin, 50)), "p95": float(np.percentile(fin, 95)), "p_above_100": float((fin > 100).mean())}
    boot["per_cell_trade_bootstrap"] = per
    # pooled: resample trades inside every cell, average the six final balances
    pooled = np.array([np.mean([100 * growth(rnd.choice(np.array(rs), len(rs), replace=True)) if len(rs) else 100.0 for rs in tr_by_cell.values()]) for _ in range(NB)])
    boot["pooled_mean_balance"] = {"actual": float(np.mean([100 * growth(rs) for rs in tr_by_cell.values()])), "p05": float(np.percentile(pooled, 5)), "p50": float(np.percentile(pooled, 50)), "p95": float(np.percentile(pooled, 95)), "p_above_100": float((pooled > 100).mean()), "hist": np.histogram(pooled, bins=24)[0].tolist(), "hist_edges": np.histogram(pooled, bins=24)[1].tolist()}
    boot["trade_mean"] = {"n": int(len(allr)), "mean": float(allr.mean()), "ci95": S.boot_ci_mean(allr), "p_mean_gt0": S.boot_p_mean_gt0(allr), "win": float((allr > 0).mean())}
    # stationary day-block bootstrap of the pooled daily series, second half
    dd = W.daily(base_res); a = int((tm - W.L.t_lo) // DAY); x = dd[a:]
    def stat_boot(x, n=NB, mb=3.0):
        N = len(x); out = np.zeros(n)
        for b in range(n):
            idx = []; i = int(rnd.integers(N))
            while len(idx) < N:
                idx.append(i); i = int(rnd.integers(N)) if rnd.random() < 1 / mb else (i + 1) % N
            out[b] = np.mean(x[idx])
        return out
    sb = stat_boot(x)
    boot["day_block_second_half"] = {"days": int(len(x)), "mean_daily": float(x.mean()), "ci95": [float(np.percentile(sb, 2.5)), float(np.percentile(sb, 97.5))], "p_mean_gt0": float((sb > 0).mean()),
                                     "growth_actual": float(np.prod(1 + x) * 100), "growth_ci95": [float(100 * np.exp(len(x) * np.percentile(sb, 2.5))), float(100 * np.exp(len(x) * np.percentile(sb, 97.5)))]}
    xa = dd; sba = stat_boot(xa)
    boot["day_block_all"] = {"days": int(len(xa)), "mean_daily": float(xa.mean()), "ci95": [float(np.percentile(sba, 2.5)), float(np.percentile(sba, 97.5))], "p_mean_gt0": float((sba > 0).mean())}
    print("boot done", round(time.time() - t0), flush=True)
    # ---- placebos: same management and same cap, random times / random sides
    cand_base = {}
    for key, c in W.cells.items():
        F = c["F"]; hs = np.zeros(F.n, int); p = np.where(c["nv"] >= 3, c["p"], np.nan); ok = ~np.isnan(p)
        hs[ok & (p > 0.5)] = 1; hs[ok & (p < 0.5)] = -1
        cand_base[key] = SG.candidates(np.where(-W.fz(key, 10).astype(int) == -hs, -W.fz(key, 10).astype(int), 0))
    NP = 150
    def draw(kind):
        rb = {}
        for key, c in W.cells.items():
            cb = cand_base[key]; n = len(cb); F = c["F"]; valid = np.where(~np.isnan(c["A"]))[0]
            if kind == "random_side":
                rb[key] = [(bi, int(rnd.choice([-1, 1]))) for bi, _ in cb]
            else:
                bis = np.sort(rnd.choice(valid, size=min(n, len(valid)), replace=False))
                rb[key] = [(int(bi), int(rnd.choice([-1, 1]))) for bi in bis]
        return rb
    plc = {}
    for kind in ("random_side", "random_time"):
        lgs, means = [], []
        for _ in range(NP):
            r = W.run({}, rng_bars=draw(kind)); s = summarise(W, r); lgs.append(s["oos_lg"]); means.append(s["oos_mean_trade"] if s["oos_mean_trade"] is not None else 0.0)
        lgs = np.array(lgs); means = np.array(means)
        plc[kind] = {"draws": NP, "oos_lg_median": float(np.median(lgs)), "oos_lg_p05": float(np.percentile(lgs, 5)), "oos_lg_p95": float(np.percentile(lgs, 95)),
                     "actual_percentile": float((lgs < base["oos_lg"]).mean()), "p_ge_actual": float((lgs >= base["oos_lg"]).mean()),
                     "mean_trade_median": float(np.median(means)), "mean_trade_p95": float(np.percentile(means, 95))}
        print("placebo", kind, plc[kind], round(time.time() - t0), flush=True)
    # ---- reality check with every new configuration added to the earlier ones
    v2 = pickle.load(open("/tmp/v2.pkl", "rb")); old = pickle.load(open("/tmp/variants.pkl", "rb"))
    cands = [n for n, r in v2["res"].items() if not r["var"]["bench"]]
    cols = [v2["daily"][n] for n in cands] + [old["daily"][n] for n in old["daily"]]
    n_before = len(cols)
    D0 = np.array(cols).T
    for k, x in dailies.items(): cols.append(x[:D0.shape[0]] if len(x) >= D0.shape[0] else np.pad(x, (0, D0.shape[0] - len(x))))
    D = np.array(cols).T
    rc0 = S.reality_check(D0); rc1 = S.reality_check(D)
    keep = [i for i in range(D.shape[1]) if i < n_before or not list(dailies)[i - n_before].startswith("risk per trade")]
    rc_ns = S.reality_check(D[:, keep]); st0 = rc_student(D0); st1 = rc_student(D)
    base_d = W.daily(base_res)[:D.shape[0]]
    sh = lambda z: z.mean() / z.std() if z.std() > 0 else 0.0
    shs = np.array([sh(D[:, i]) for i in range(D.shape[1])]); xb = D[:, int(np.argmax(shs))]
    sk = float(((xb - xb.mean()) ** 3).mean() / max(1e-12, xb.std() ** 3)); ku = float(((xb - xb.mean()) ** 4).mean() / max(1e-12, xb.std() ** 4))
    rc = {"n_before": n_before, "n_new": len(dailies), "n_after": D.shape[1], "p_before": rc0, "p_after_raw": rc1, "p_after_no_risk_rescales": rc_ns, "n_after_no_risk_rescales": len(keep), "studentised_p_before": st0, "studentised_p_after": st1,
          "dsr_best": S.dsr(float(shs.max()), D.shape[0], D.shape[1], sk, ku, sr_var=float(shs.var(ddof=1))), "pinned_daily_sharpe": float(sh(base_d))}
    out = {"base": base, "rows": rows, "boot": boot, "placebo": plc, "reality": rc, "days_oos": (W.L.t_hi - tm) / DAY, "days_all": (W.L.t_hi - W.L.t_lo) / DAY, "seconds": round(time.time() - t0)}
    (HERE / "stress_herd.json").write_text(json.dumps(clean(out), indent=1))
    print("done", round(time.time() - t0), "s", rc, flush=True)


if __name__ == "__main__":
    main()
