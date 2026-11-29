"""Preregistered test of four ideas on the clean fresh window (docs/fastbt-prereg.md). Variants, windows and the pass rule are fixed there.

  python -m research.fastbt_ideas --fetch     portfolio histories of the verified wallets (persistence ranking)
  python -m research.fastbt_ideas             run all 15 variants once, write data/fastbt_ideas.json and site/data/fastbt_ideas.json
"""
from __future__ import annotations
import argparse, asyncio, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import research.fastbt as F

CACHE = F.CACHE; T0 = F.ts("2026-11-18"); RANK_END = F.ts("2026-11-24"); HOLD = F.ts("2026-11-30"); OPEN_STEPS = 4
VARIANTS = ["CL", "CS", "RA", "E2", "E3", "E2F", "E3F", "P1", "P2", "P1F", "P2F", "PV", "PVF", "E2P", "E2PF", "H7", "H7X", "H7P"]
NEEDS_RANK = ("P1", "P2", "P1F", "P2F", "PV", "PVF", "E2P", "E2PF", "H7P")
HORIZONS = {"1h": 4, "4h": 16, "24h": 96}


async def fetch_portfolio(addrs: list[str], per_min: int = 400) -> None:
    from app.hl_client import HyperliquidClient
    from app.rate_limit import WeightBucket
    p = CACHE / "portfolio_fresh.json"; st = json.loads(p.read_text()) if p.exists() else {}
    todo = [a for a in addrs if a not in st]
    async with HyperliquidClient() as cl:
        cl.bucket = WeightBucket(capacity=per_min, refill_per_minute=per_min)
        for i in range(0, len(todo), 25):
            async def one(a):
                try:
                    body = next((x[1] for x in await cl.portfolio(a) if x[0] == "perpMonth"), {})
                    return a, {"pnl": [[int(x[0]), float(x[1])] for x in body.get("pnlHistory") or []], "av": [[int(x[0]), float(x[1])] for x in body.get("accountValueHistory") or []]}
                except Exception:  # noqa: BLE001
                    return a, None
            for a, r in await asyncio.gather(*[one(a) for a in todo[i:i + 25]]):
                if r: st[a] = r
            p.write_text(json.dumps(st, separators=(",", ":"))); print(len(st), "/", len(addrs), flush=True)


def at(series, t, side="le"):
    ts = [x[0] for x in series]
    j = np.searchsorted(ts, t, side="right") - 1
    return series[max(j, 0)][1] if series else None


def persistent(addrs: list[str]) -> set[str]:
    st = json.loads((CACHE / "portfolio_fresh.json").read_text()); out = set()
    for a in addrs:
        s = st.get(a)
        if not s or len(s["pnl"]) < 2 or not s["av"]: continue
        dp = at(s["pnl"], RANK_END) - at(s["pnl"], T0); av0 = at(s["av"], T0)
        if dp > 0 and av0 and av0 > 0 and dp / av0 > 0: out.add(a)
    return out


def opens(mat: np.ndarray) -> np.ndarray:
    """+1 / -1 where a wallet goes from flat to long / short between two consecutive 15m closes (NaN-safe)."""
    prev = np.concatenate([np.full((mat.shape[0], 1), np.nan), mat[:, :-1]], axis=1)
    return np.where((prev == 0) & (mat != 0) & ~np.isnan(mat), np.sign(mat), 0)


def trailing(x: np.ndarray, k: int) -> np.ndarray:
    c = np.cumsum(np.concatenate([np.zeros((x.shape[0], 1)), x], axis=1), axis=1)
    return c[:, k:] - c[:, :-k] if False else np.concatenate([c[:, 1:k] , c[:, k:] - c[:, :-k]], axis=1)


def build_signals(coin, M, mat, pers_idx, t_from, t_to):
    """Return {variant: DataFrame of first-per-day signals}. Rows follow F.signals: i, d, p, nv."""
    c15 = M[coin]["c15"]; t = np.array([x["t"] for x in c15], np.int64); T = t + F.M15
    col = np.searchsorted(F.GRID, T); ok = (col < len(F.GRID)) & (F.GRID[np.minimum(col, len(F.GRID) - 1)] == T)
    m = np.full((mat.shape[0], len(T)), np.nan); m[:, ok] = mat[:, col[ok]]
    ev = opens(m); L = (ev > 0).astype(float); S = (ev < 0).astype(float)
    nl, ns = trailing(L, OPEN_STEPS).sum(0), trailing(S, OPEN_STEPS).sum(0)
    pl, ps = trailing(L[pers_idx], OPEN_STEPS).sum(0), trailing(S[pers_idx], OPEN_STEPS).sum(0)
    nv = ((m != 0) & ~np.isnan(m)).sum(0); lg = (m > 0).sum(0); p = np.where(nv > 0, lg / np.maximum(nv, 1), np.nan)
    mp = m[pers_idx]; nvp = ((mp != 0) & ~np.isnan(mp)).sum(0); pp = np.where(nvp > 0, (mp > 0).sum(0) / np.maximum(nvp, 1), np.nan)
    f = np.array(M[coin]["fund"]); fz = F.funding_state(f[:, 0].astype(np.int64), f[:, 1], T)
    split = (nv >= 3) & (p > 0.40) & (p < 0.60); skip = (fz != 0) | split
    hs = np.where(p > 0.5, 1, np.where(p < 0.5, -1, 0))

    def copy(K, cl, cs):
        return np.where((cl >= K) & (cs == 0), 1, np.where((cs >= K) & (cl == 0), -1, 0))
    d = {"CL": np.ones(len(T), int), "CS": -np.ones(len(T), int),
         "RA": np.where((fz != 0) & (nv >= 3) & (hs == fz), -fz, 0),
         "E2": copy(2, nl, ns), "E3": copy(3, nl, ns), "P1": copy(1, pl, ps), "P2": copy(2, pl, ps),
         "PV": np.where((nvp >= 2) & (pp >= 0.6), 1, np.where((nvp >= 2) & (pp <= 0.4), -1, 0))}
    d["E2P"] = np.where((d["E2"] != 0) & (np.where(d["E2"] > 0, pl, ps) >= 1), d["E2"], 0)
    for b in ("E2", "E3", "P1", "P2", "PV", "E2P"): d[b + "F"] = np.where(skip, 0, d[b])
    h7 = np.where((nv >= 5) & (p >= 0.7), 1, np.where((nv >= 5) & (p <= 0.3), -1, 0)); d["H7"] = h7; d["H7X"] = -h7
    d["H7P"] = np.where((nvp >= 3) & (pp >= 0.7), 1, np.where((nvp >= 3) & (pp <= 0.3), -1, 0))
    out = {}
    for v in VARIANTS:
        lo = max(t_from, RANK_END) if v in NEEDS_RANK else t_from
        x = np.where((T >= lo) & (T < t_to), d[v], 0); cand = np.nonzero(x != 0)[0]
        if len(cand):
            first = cand[np.unique(T[cand] // F.DAY, return_index=True)[1]]
            out[v] = pd.DataFrame({"i": first, "d": x[first], "p": p[first], "nv": nv[first]})
        else: out[v] = pd.DataFrame(columns=["i", "d", "p", "nv"])
    return out


def accuracy(coin_sigs: dict, M) -> dict:
    """Direction hit rate per horizon, pooled over coins, with binomial and permutation p-values (see the preregistration)."""
    from math import comb
    out = {}
    for hz, steps in HORIZONS.items():
        d, r = [], []
        for c, sg in coin_sigs.items():
            cl = np.array([x["c"] for x in M[c]["c15"]])
            for _, row in sg.iterrows():
                i = int(row["i"])
                if i + steps < len(cl) and cl[i + steps] != cl[i]: d.append(int(row["d"])); r.append(np.sign(cl[i + steps] - cl[i]))
        n = len(d)
        if n == 0: out[hz] = {"n": 0}; continue
        d, r = np.array(d), np.array(r); hits = int((d == r).sum())
        binom = sum(comb(n, k) for k in range(hits, n + 1)) / 2 ** n
        up = float((r > 0).mean()); rng = np.random.default_rng(5); cnt = 0
        for _ in range(5000): cnt += int((rng.permutation(d) == r).sum()) >= hits
        out[hz] = {"n": n, "hit_rate": round(hits / n, 3), "const_long": round(up, 3), "const_short": round(1 - up, 3), "p_binomial_vs_50": round(binom, 4), "p_perm": round((cnt + 1) / 5001, 4)}
    return out


def dd(x: np.ndarray) -> float:
    c = np.concatenate([[0.0], np.cumsum(x)]); return float((np.maximum.accumulate(c) - c).max())


def run() -> dict:
    t0 = time.time(); M = F.load_market(); H = F.herds(); days = F.hf_days(); hf_end = F.ts(days[-1]) + F.DAY; hf_start = F.ts(days[0])
    pos = F.build_positions(sorted(set().union(*H.values()))); fresh = json.loads((CACHE / "fresh.json").read_text())
    ver = sorted(a for a in H["v2"] if a in fresh); pers = persistent(ver)
    mp = CACHE / "ideas_members.json"; prev = set(json.loads(mp.read_text())) if mp.exists() else set(); new_members = len(set(ver) - prev) if prev else 0; mp.write_text(json.dumps(ver))
    t_all = {c: np.array([x["t"] for x in M[c]["c15"]], np.int64) for c in F.COINS}; end_ms = min(int(t[-1]) for t in t_all.values()) + F.M15
    F.GRID = np.arange(hf_start, end_ms + F.M15, F.M15, dtype=np.int64)
    trades, sigs = {}, {}
    for c in F.COINS:
        px = np.interp(F.GRID, t_all[c] + F.M15, np.array([x["c"] for x in M[c]["c15"]]))
        mat = F.position_matrix(ver, c, F.GRID, pos, fresh, hf_end, px); pidx = [k for k, a in enumerate(ver) if a in pers]
        for wname, lo in (("FRESH", T0), ("TEST", RANK_END), ("HOLD", HOLD)):
            sg = build_signals(c, M, mat, pidx, lo, end_ms + F.M15)
            for v, s_ in sg.items():
                if wname == "FRESH" and v in NEEDS_RANK: continue
                if wname == "HOLD" and end_ms < HOLD + F.DAY: continue
                trades[c, v, wname] = F.simulate(c, M, s_); sigs[c, v, wname] = s_
    d0, d1 = RANK_END // F.DAY, (end_ms - 1) // F.DAY; days_t = np.arange(d0, d1 + 1)
    out = {"built_at_unix": time.time(), "prereg": "docs/fastbt-prereg.md", "verified_wallets_with_fresh_fills": len(ver), "persistent_wallets": len(pers), "new_members_since_last_run": new_members,
           "holdout_from": F.iso(HOLD), "windows": {"ranking": [F.iso(T0), F.iso(RANK_END)], "test": [F.iso(RANK_END), F.iso(end_ms)]}, "variants": {}}
    daily = {(c, v): F.daily_series(trades[c, v, "TEST"], days_t) for c in F.COINS for v in VARIANTS}
    def had(c, v):
        tr = trades[c, v, "TEST"]; x = np.zeros(len(days_t), bool)
        if not tr.empty:
            f = tr[tr["filled"] & ~tr["open"]]; x[np.searchsorted(days_t, f["day"].to_numpy())] = True
        return x
    cols = []
    for v in VARIANTS:
        allp = pd.concat([trades[c, v, "TEST"] for c in F.COINS], ignore_index=True); ser = sum(daily[c, v] for c in F.COINS); cols.append(ser)
        r = {"TEST": F.summarize(allp) if len(allp) else F.summarize(pd.DataFrame()), "by_coin": {c: F.summarize(trades[c, v, "TEST"]) for c in F.COINS},
             "max_drawdown_usd": round(dd(ser), 2), "accuracy": accuracy({c: sigs[c, v, "TEST"] for c in F.COINS}, M)}
        fr = [trades[c, v, "FRESH"] for c in F.COINS if (c, v, "FRESH") in trades]
        if fr: r["FRESH_desc"] = F.summarize(pd.concat(fr, ignore_index=True))
        for base in ("CL", "CS"):
            lost = won = 0.0
            for c in F.COINS:
                out_days = ~had(c, v); b = daily[c, base][out_days]; lost += float(-b[b < 0].sum()); won += float(b[b > 0].sum())
            r[f"vs_{base}"] = {"losses_avoided_usd": round(lost, 2), "wins_missed_usd": round(won, 2), "net_vs_baseline_usd": round(float(ser.sum() - sum(daily[c, base] for c in F.COINS).sum()), 2)}
        hp = [trades[c, v, "HOLD"] for c in F.COINS if (c, v, "HOLD") in trades]
        r["HOLDOUT"] = F.summarize(pd.concat(hp, ignore_index=True)) if hp else None            # calls made from 30 Nov 00:00 UTC, the final holdout
        out["variants"][v] = r
    S = np.column_stack(cols); rc = F.reality_check(S); rc["best_variant"] = VARIANTS[rc["best"]] if rc.get("best") is not None else None; rc.pop("best", None); out["reality_check"] = rc
    V = out["variants"]; bv = V.get(rc["best_variant"] or "", {}).get("TEST", {}); cl, cs_ = V["CL"]["TEST"].get("mean_usd"), V["CS"]["TEST"].get("mean_usd")
    crit = {"p_lt_0.05": rc["p"] is not None and rc["p"] < 0.05, "mean_positive_after_costs": (bv.get("mean_usd") or 0) > 0, "filled_ge_10": (bv.get("filled") or 0) >= 10,
            "beats_baselines": (bv.get("mean_usd") or -9) > max(x for x in (cl, cs_) if x is not None) if cl is not None and cs_ is not None else False}
    out["pass_rule"] = {"best_variant": rc["best_variant"], **crit, "passed": all(crit.values())}
    ddb = min(V["CL"]["max_drawdown_usd"], V["CS"]["max_drawdown_usd"])
    out["decent"] = [v for v in VARIANTS if v not in ("CL", "CS") and (V[v]["TEST"]["total_usd"] or 0) >= 0 and V[v]["max_drawdown_usd"] < ddb and V[v]["TEST"]["filled"] >= 5]
    right = []
    for v in VARIANTS:
        for hz, a_ in V[v]["accuracy"].items():
            if a_.get("n", 0) and a_["p_perm"] is not None and min(1.0, a_["p_perm"] * 54) < 0.05 and a_["hit_rate"] > max(a_["const_long"], a_["const_short"]): right.append(f"{v}@{hz}")
    out["right_side_shown"] = right
    out["verdict"] = (f"{rc['best_variant']} passes the preregistered rule; it is a candidate for a forward paper rule, not a proven edge, until the holdout (calls from 30 Nov) is positive." if out["pass_rule"]["passed"]
                      else "No variant passes the preregistered rule. Nothing is added; FHF, BBC and FZE stay frozen.")
    out["seconds"] = round(time.time() - t0, 2); return out


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--fetch", action="store_true"); a = ap.parse_args()
    if a.fetch:
        H = F.herds(); fresh = json.loads((CACHE / "fresh.json").read_text()); asyncio.run(fetch_portfolio(sorted(x for x in H["v2"] if x in fresh))); return
    out = run()
    print(json.dumps({k: v for k, v in out.items() if k != "variants"}, indent=1))
    print(f"{'var':6s} {'sig':>4s} {'fill':>4s} {'void':>4s} {'win%':>5s} {'mean$':>7s} {'total$':>8s} {'maxDD':>6s} | acc1h acc4h acc24h (hit,n,perm p) | vsCL avoided/missed | vsCS avoided/missed")
    for v, r in out["variants"].items():
        t = r["TEST"]; ac = r["accuracy"]; g = lambda h: f"{ac[h].get('hit_rate')},{ac[h]['n']},{ac[h].get('p_perm')}" if ac[h].get("n") else "-"
        print(f"{v:6s} {t['signals']:4d} {t['filled']:4d} {t['void']:4d} {str(t['win_rate']):>5s} {str(t['mean_usd']):>7s} {t['total_usd']:8.2f} {r['max_drawdown_usd']:6.2f} | {g('1h')} | {g('4h')} | {g('24h')} | {r['vs_CL']['losses_avoided_usd']}/{r['vs_CL']['wins_missed_usd']} | {r['vs_CS']['losses_avoided_usd']}/{r['vs_CS']['wins_missed_usd']}")
    (ROOT / "data/fastbt_ideas.json").write_text(json.dumps(out, indent=1)); (ROOT / "site/data/fastbt_ideas.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
