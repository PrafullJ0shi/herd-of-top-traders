"""Preregistered tests for docs/research-sources-prereg.md (locked 30 Nov 2026, 17:27 IST).

Test 1: Ironflow open interest + official funding/candles (HYPE, SOL).
Test 2: PBO (CSCV) on the OI family and the published long_lab family.
Test 3: weekly persistence logistic on Reservoir fills.

Ironflow files in data/research_sources/raw/ are CC BY-NC 4.0 and must not be committed.
"""
from __future__ import annotations

import json
import math
import sys
from itertools import combinations
from pathlib import Path

import duckdb
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
RAW_OI = ROOT / "data" / "research_sources" / "raw"
OUT_JSON = ROOT / "data" / "research_sources_results.json"
LONG = ROOT / "research" / "long"
sys.path.insert(0, str(LONG))
sys.path.insert(0, str(ROOT / "research" / "edge"))
import long_lab as LL  # noqa: E402
import stats as S  # noqa: E402

H4 = 4 * 3600_000
END_BAR_MS = 1785513600000  # 2026-07-31 20:00 UTC, last complete 4h bar on the last Ironflow day
OOS_OI_MS = 1772323200000  # 2026-03-01 00:00 UTC (bar-close cutoff)
BARS_Y = 6 * 365
OI_NAMES = ["OI_MOM", "OI_FADE", "CROWD", "CROWDX", "BH", "SH"]


def _epoch_ms_expr():
    return "CAST(epoch(timestamp) * 1000 AS BIGINT)"


def load_oi(coin: str) -> dict[int, float]:
    files = sorted(RAW_OI.glob("oi_*.parquet"))
    if len(files) < 24:
        raise SystemExit(f"expected 24 Ironflow OI months in {RAW_OI}, found {len(files)}")
    globs = str(RAW_OI / "oi_*.parquet")
    rows = duckdb.sql(
        f"""
        SELECT {_epoch_ms_expr()} AS ts_ms, open_interest_usd AS oi
        FROM read_parquet('{globs}')
        WHERE coin = '{coin}'
          AND (dex IS NULL OR dex = '' OR dex = 'hyperliquid')
          AND open_interest_usd IS NOT NULL AND open_interest_usd > 0
        ORDER BY 1
        """
    ).fetchall()
    out = {}
    for ts, oi in rows:
        out[int(ts)] = float(oi)
    return out


def attach_oi_features(d: dict, oi: dict[int, float]) -> None:
    t = d["t"]
    n = len(t)
    # last usable hour at bar close t+4h is the hour starting at t+3h
    hour = t + 3 * 3600_000
    oi_now = np.full(n, np.nan)
    oi_prev = np.full(n, np.nan)
    for i, h in enumerate(hour):
        v = oi.get(int(h))
        if v is not None:
            oi_now[i] = v
        v0 = oi.get(int(h) - 24 * 3600_000)
        if v0 is not None:
            oi_prev[i] = v0
    doi = oi_now - oi_prev
    doi[(oi_now <= 0) | (oi_prev <= 0)] = np.nan
    z = np.full(n, np.nan)
    qf = np.full(n, np.nan)
    win = 30 * 6
    f24 = d["f24"]
    for i in range(win, n):
        w = doi[i - win : i]
        w = w[np.isfinite(w)]
        if len(w) >= 120 and w.std() > 0 and np.isfinite(doi[i]):
            z[i] = (doi[i] - w.mean()) / w.std()
        wf = f24[i - win : i]
        wf = wf[np.isfinite(wf)]
        if len(wf) >= 60 and np.isfinite(f24[i]):
            qf[i] = float(np.mean(wf <= f24[i]))
    d["oi"] = oi_now
    d["doi24"] = doi
    d["z_oi"] = z
    d["q_f"] = qf


def oi_entries(d: dict) -> dict[str, np.ndarray]:
    z = d["z_oi"]
    doi = d["doi24"]
    q = d["q_f"]
    mom = np.zeros(len(z), int)
    mom[np.isfinite(z) & (z >= 2.0)] = 1
    mom[np.isfinite(z) & (z <= -2.0)] = -1
    crowd = np.zeros(len(z), int)
    crowd[np.isfinite(q) & np.isfinite(doi) & (q >= 0.90) & (doi > 0)] = -1
    crowd[np.isfinite(q) & np.isfinite(doi) & (q <= 0.10) & (doi < 0)] = 1
    n = len(z)
    return {
        "OI_MOM": mom,
        "OI_FADE": -mom,
        "CROWD": crowd,
        "CROWDX": -crowd,
        "BH": np.ones(n, int),
        "SH": -np.ones(n, int),
    }


def hit_rate(d: dict, enter: np.ndarray, pos: np.ndarray, H: int = 6) -> float | None:
    """Share of new entries whose close-to-close move over H bars agrees with the side, before costs."""
    c = d["c"]
    n = len(c)
    hits = []
    prev = 0
    for i in range(n):
        opened = pos[i] != 0 and prev == 0
        prev = pos[i]
        if not opened:
            continue
        j = i + H
        if j >= n:
            continue
        side = int(pos[i])
        hits.append(1.0 if side * (c[j] / c[i] - 1) > 0 else 0.0)
    if not hits:
        return None
    return float(np.mean(hits))


def path_stats(r: np.ndarray) -> dict:
    r = np.asarray(r, float)
    n = len(r)
    if n < 2 or r.std() == 0:
        eq = 100 * np.cumprod(1 + r) if n else np.array([100.0])
        return {"n": n, "mean": float(r.mean()) if n else 0.0, "sharpe": 0.0, "growth": float(eq[-1]), "maxdd": 0.0, "total": float(r.sum()) if n else 0.0}
    eq = 100 * np.cumprod(1 + r)
    pk = np.maximum.accumulate(np.concatenate([[100], eq]))[1:]
    return {
        "n": n,
        "mean": float(r.mean()),
        "sharpe": float(r.mean() / r.std() * math.sqrt(BARS_Y)),
        "growth": float(eq[-1]),
        "maxdd": float((1 - eq / pk).max()),
        "total": float(r.sum()),
    }


def thirds(r: np.ndarray) -> list[float]:
    r = np.asarray(r, float)
    n = len(r)
    if n < 3:
        return [float(r.sum()) if n else 0.0] * 3
    a, b = n // 3, 2 * (n // 3)
    return [float(r[:a].sum()), float(r[a:b].sum()), float(r[b:].sum())]


def daily_sum(ts: np.ndarray, r: np.ndarray) -> np.ndarray:
    days = ts // 86400_000
    out = {}
    for d, v in zip(days, r):
        out[int(d)] = out.get(int(d), 0.0) + float(v)
    keys = sorted(out)
    return np.array([out[k] for k in keys], float)


def pool_maps(maps: list[dict], ts_filter=None) -> tuple[np.ndarray, np.ndarray]:
    keys = sorted(set().union(*[m.keys() for m in maps]))
    if ts_filter is not None:
        keys = [t for t in keys if ts_filter(t)]
    vals = np.array([float(np.mean([m[t] for m in maps if t in m])) for t in keys], float)
    return np.array(keys, np.int64), vals


def pbo_cscv(M: np.ndarray, S: int = 16) -> dict:
    """Bailey et al. CSCV PBO. M is T x N, higher Sharpe is better."""
    M = np.asarray(M, float)
    T, N = M.shape
    if T < S or N < 2:
        return {"pbo": None, "n_combinations": 0, "T_used": int(T), "N": int(N), "S": S, "note": "too short or too few variants"}
    T_used = (T // S) * S
    M = M[:T_used]
    L = T_used // S
    blocks = [M[s * L : (s + 1) * L] for s in range(S)]
    n_comb = 0
    n_bad = 0
    omegas = []

    def sharpes(X):
        mu = X.mean(0)
        sd = X.std(0)
        sh = np.zeros(N, float)
        ok = sd > 0
        sh[ok] = mu[ok] / sd[ok]
        return sh

    half = S // 2
    for idx in combinations(range(S), half):
        is_set = set(idx)
        IS = np.concatenate([blocks[i] for i in range(S) if i in is_set], axis=0)
        OOS = np.concatenate([blocks[i] for i in range(S) if i not in is_set], axis=0)
        k = int(np.argmax(sharpes(IS)))
        so = sharpes(OOS)
        # higher Sharpe -> higher rank; ties get the average rank
        order = so.argsort()
        rank = np.empty(N, float)
        rank[order] = np.arange(1, N + 1)
        # average for ties
        _, start_ix = np.unique(so, return_index=True)
        # unique on sorted values:
        sorted_vals = so[order]
        i = 0
        while i < N:
            j = i + 1
            while j < N and sorted_vals[j] == sorted_vals[i]:
                j += 1
            avg = 0.5 * ((i + 1) + j)
            rank[order[i:j]] = avg
            i = j
        omega = float(rank[k] / N)
        omegas.append(omega)
        n_comb += 1
        if omega <= 0.5:
            n_bad += 1
    return {
        "pbo": n_bad / n_comb if n_comb else None,
        "n_combinations": n_comb,
        "T_used": int(T_used),
        "T_raw": int(T),
        "N": int(N),
        "S": S,
        "median_omega": float(np.median(omegas)) if omegas else None,
        "mean_omega": float(np.mean(omegas)) if omegas else None,
    }


def variant_report(ts, r, pos, d_by_t, H=6, close_ms_min=None, close_ms_max=None, label=""):
    """pos and r are on the coin's own clock; this helper is per-coin."""
    pass


def test1():
    coins = ["HYPE", "SOL"]
    D = {}
    R = {nm: {} for nm in OI_NAMES}
    Pos = {nm: {} for nm in OI_NAMES}
    Enter = {nm: {} for nm in OI_NAMES}
    for c in coins:
        d = LL.load(c)
        # trim to last complete Ironflow bar (include that bar)
        keep = d["t"] <= END_BAR_MS
        d = {k: (v[keep] if isinstance(v, np.ndarray) else v) for k, v in d.items()}
        attach_oi_features(d, load_oi(c))
        D[c] = d
        entries = oi_entries(d)
        for nm in OI_NAMES:
            ent = entries[nm]
            # no entries where the next bar would fall past the window end
            last_hold_start = END_BAR_MS - 6 * H4
            ent = ent.copy()
            ent[d["t"] > last_hold_start] = 0
            pos = LL.hold(ent, 6)
            R[nm][c] = LL.returns(d, pos, c)
            Pos[nm][c] = pos
            Enter[nm][c] = ent

    def series(nm, close_from=None, close_to=None):
        maps = []
        for c in coins:
            t = D[c]["t"]
            close = t + H4
            m = np.ones(len(t), bool)
            if close_from is not None:
                m &= close >= close_from
            if close_to is not None:
                m &= close < close_to
            maps.append(dict(zip(t[m], R[nm][c][m])))
        return pool_maps(maps)

    def trade_count(nm, close_from=None, close_to=None):
        ntr = 0
        hits = []
        for c in coins:
            t = D[c]["t"]
            close = t + H4
            m = np.ones(len(t), bool)
            if close_from is not None:
                m &= close >= close_from
            if close_to is not None:
                m &= close < close_to
            pos = Pos[nm][c]
            # trades opened on bars in the slice
            sp = np.concatenate([[0], pos[:-1]])
            opened = (pos != 0) & (sp == 0) & m
            ntr += int(opened.sum())
            cpx = D[c]["c"]
            idx = np.where(opened)[0]
            for i in idx:
                j = i + 6
                if j < len(cpx):
                    hits.append(1.0 if int(pos[i]) * (cpx[j] / cpx[i] - 1) > 0 else 0.0)
        return ntr, (float(np.mean(hits)) if hits else None), len(hits)

    slices = {
        "IS": (None, OOS_OI_MS),
        "OOS": (OOS_OI_MS, END_BAR_MS + H4 + 1),
        "ALL": (None, END_BAR_MS + H4 + 1),
    }
    table = {}
    oos_daily = []
    oos_bar = {}
    for nm in OI_NAMES:
        rec = {"name": nm}
        for sl, (a, b) in slices.items():
            ts, r = series(nm, a, b)
            st = path_stats(r)
            ntr, hr, nh = trade_count(nm, a, b)
            rec[sl] = {**st, "trades": ntr, "hit_rate": hr, "hit_n": nh, "thirds": thirds(r)}
            if sl == "OOS":
                oos_bar[nm] = (ts, r)
                oos_daily.append(daily_sum(ts, r))
        table[nm] = rec

    # align daily series for the family reality check
    # daily_sum already collapses per variant; pad to a common day index by recomputing
    day_maps = []
    for nm in OI_NAMES:
        ts, r = oos_bar[nm]
        days = ts // 86400_000
        day_maps.append(dict(zip([int(x) for x in days], daily_sum(ts, r) * 0)))  # placeholder
    # rebuild properly
    day_dicts = []
    all_days = set()
    for nm in OI_NAMES:
        ts, r = oos_bar[nm]
        acc = {}
        for d0, v in zip(ts // 86400_000, r):
            acc[int(d0)] = acc.get(int(d0), 0.0) + float(v)
        day_dicts.append(acc)
        all_days |= set(acc)
    days_sorted = sorted(all_days)
    Dmat = np.column_stack([[dm.get(d, 0.0) for d in days_sorted] for dm in day_dicts])
    rc = S.reality_check(Dmat, n_boot=2000, seed=11, block=3)
    means = Dmat.mean(0)
    best_i = int(np.argmax([table[nm]["OOS"]["mean"] for nm in OI_NAMES]))
    best = OI_NAMES[best_i]
    sh = []
    for i, nm in enumerate(OI_NAMES):
        x = Dmat[:, i]
        sh.append(0.0 if x.std() == 0 else float(x.mean() / x.std()))
    sh = np.array(sh)
    dsr = S.dsr(float(sh[best_i]), n_obs=len(days_sorted), n_trials=len(OI_NAMES), sr_var=float(np.var(sh, ddof=1) if len(sh) > 1 else 0.0))
    oos_mean = table[best]["OOS"]["mean"]
    oos_tr = table[best]["OOS"]["trades"]
    last_third = table[best]["OOS"]["thirds"][2]
    passed = bool(oos_mean > 0 and oos_tr >= 30 and last_third > 0 and rc is not None and rc < 0.05)
    return {
        "variants": table,
        "best_by_oos_mean": best,
        "reality_check_p": rc,
        "dsr_best": dsr,
        "n_oos_days": len(days_sorted),
        "pass": passed,
        "pass_parts": {
            "oos_mean_positive": oos_mean > 0,
            "oos_trades_ge_30": oos_tr >= 30,
            "latest_third_positive": last_third > 0,
            "reality_check_p_lt_0.05": rc is not None and rc < 0.05,
        },
        "window": {
            "end_bar_ms": END_BAR_MS,
            "oos_close_from_ms": OOS_OI_MS,
            "HYPE_bars": int(len(D["HYPE"]["t"])),
            "SOL_bars": int(len(D["SOL"]["t"])),
            "HYPE_oi_hours": None,
            "license_note": "Ironflow open interest, CC BY-NC 4.0, credit Ironflow (ironflow.sh); files not committed",
        },
        "_oos_bar": oos_bar,
        "_Dmat_daily": Dmat,
    }


def test2_long_lab_matrix():
    coins = ["HYPE", "SOL", "BTC", "ETH"]
    D = {c: LL.load(c) for c in coins}
    bt = {int(t): r for t, r in zip(D["BTC"]["t"], D["BTC"]["ret"])}
    for c in ("HYPE", "SOL", "ETH"):
        D[c]["btc"] = np.array([bt.get(int(t), np.nan) for t in D[c]["t"]])
    V = LL.build_variants()
    R = {}
    Pos = {}
    for name, (fam, fn) in V.items():
        R[name] = {}
        Pos[name] = {}
        for c in coins:
            s = fn(D[c], c)
            Pos[name][c] = s
            R[name][c] = LL.returns(D[c], s, c)

    def slot(t):
        return (((t // 86400000) + 3) % 7) * 6 + ((t // H4) % 6)

    def first_oos(d):
        return int(np.searchsorted(d["t"], LL.OOS_START))

    def season_returns(c, thr):
        d = D[c]
        n = len(d["c"])
        s = np.zeros(n, int)
        sl = slot(d["t"])
        nxt = np.concatenate([d["ret"][1:], [0.0]])
        fo = first_oos(d)
        for b0 in range(fo, n, LL.BLOCK):
            tr = slice(0, b0)
            sign = np.zeros(42, int)
            for k in range(42):
                m = sl[tr] == k
                x = nxt[tr][m]
                if len(x) >= 40 and x.std() > 0:
                    t_ = x.mean() / (x.std() / math.sqrt(len(x)))
                    if abs(t_) >= thr:
                        sign[k] = 1 if t_ > 0 else -1
            for i in range(b0, min(n, b0 + LL.BLOCK)):
                s[i] = sign[sl[i]]
        return s

    for thr in (2.0, 3.0):
        nm = f"season_t{thr}"
        V[nm] = ("season", None)
        R[nm] = {}
        Pos[nm] = {}
        for c in coins:
            s = season_returns(c, thr)
            Pos[nm][c] = s
            R[nm][c] = LL.returns(D[c], s, c)
    names = list(V)

    def pooled(name, a=LL.OOS_START, b=None, coins_=("HYPE", "SOL")):
        maps = []
        for c in coins_:
            d = D[c]
            m = d["t"] >= a
            if b is not None:
                m &= d["t"] < b
            maps.append(dict(zip(d["t"][m], R[name][c][m])))
        return pool_maps(maps)

    series = {}
    for nm in names:
        ts, p = pooled(nm)
        series[nm] = (ts, p)
    # common clock: intersection of all timestamps (they should match if pooled on union; use first as reference)
    ts0 = series[names[0]][0]
    # reindex each series onto the union already used; they may differ slightly if a variant filter changes nothing
    all_ts = sorted(set().union(*[set(series[nm][0]) for nm in names]))
    mats = []
    for nm in names:
        mp = dict(zip(series[nm][0], series[nm][1]))
        mats.append([mp.get(t, 0.0) for t in all_ts])
    M = np.column_stack(mats)
    # also daily for DSR / RC confirmation
    day_dicts = []
    all_days = set()
    for nm in names:
        ts, r = series[nm]
        acc = {}
        for d0, v in zip(ts // 86400_000, r):
            acc[int(d0)] = acc.get(int(d0), 0.0) + float(v)
        day_dicts.append(acc)
        all_days |= set(acc)
    days = sorted(all_days)
    Dmat = np.column_stack([[dm.get(d, 0.0) for d in days] for dm in day_dicts])
    rc = S.reality_check(Dmat, n_boot=2000, seed=0, block=3)
    sh = []
    for i in range(len(names)):
        x = Dmat[:, i]
        sh.append(0.0 if x.std() == 0 else float(x.mean() / x.std()))
    sh = np.array(sh)
    ib = int(np.argmax(sh))
    dsr = S.dsr(float(sh[ib]), n_obs=len(days), n_trials=len(names), sr_var=float(np.var(sh, ddof=1)))
    return {
        "names": names,
        "M_bar": M,
        "ts_bar": np.array(all_ts, np.int64),
        "reality_check_p_daily": rc,
        "dsr_best_daily": dsr,
        "best_daily_name": names[ib],
        "best_daily_sharpe_per_day": float(sh[ib] * math.sqrt(365)) if sh[ib] else 0.0,
        "n_oos_bars": int(M.shape[0]),
        "n_oos_days": len(days),
        "n_variants": len(names),
    }


def test3():
    globs = str(ROOT / "data" / "hf" / "fills_2026-*.parquet")
    weeks = [
        ("W1", "2026-10-19 00:00:00+00", "2026-10-26 00:00:00+00"),
        ("W2", "2026-10-26 00:00:00+00", "2026-11-02 00:00:00+00"),
        ("W3", "2026-11-02 00:00:00+00", "2026-11-09 00:00:00+00"),
        ("W4", "2026-11-09 00:00:00+00", "2026-11-16 00:00:00+00"),
    ]
    parts = []
    for name, a, b in weeks:
        parts.append(
            f"""
            SELECT '{name}' AS week, address,
                   count(*) AS n_fills,
                   sum(realized_pnl - fee
                       - COALESCE(builder_fee, 0)
                       - COALESCE(deployer_fee, 0)) AS net,
                   sum(abs(price * size)) AS notional,
                   sum(CASE WHEN realized_pnl > 0 THEN 1 ELSE 0 END) * 1.0 / count(*) AS win_rate
            FROM read_parquet('{globs}')
            WHERE timestamp >= TIMESTAMPTZ '{a}' AND timestamp < TIMESTAMPTZ '{b}'
              AND (dex IS NULL OR dex = '' OR dex = 'hyperliquid')
            GROUP BY address
            """
        )
    q = " UNION ALL ".join(parts)
    df = duckdb.sql(q).fetchdf()
    by = {}
    for row in df.itertuples(index=False):
        by.setdefault(row.week, {})[row.address] = row

    def eligible(w_feat, w_lab):
        rows = []
        A, B = by[w_feat], by[w_lab]
        for addr, fa in A.items():
            fb = B.get(addr)
            if fb is None:
                continue
            if fa.n_fills >= 5 and fb.n_fills >= 5 and fa.notional >= 1000 and fb.notional >= 1000:
                rows.append(
                    {
                        "address": addr,
                        "green": 1 if float(fa.net) > 0 else 0,
                        "net": float(fa.net),
                        "n_fills": int(fa.n_fills),
                        "notional": float(fa.notional),
                        "win_rate": float(fa.win_rate) if fa.win_rate is not None else 0.0,
                        "y": 1 if float(fb.net) > 0 else 0,
                        "net_next": float(fb.net),
                    }
                )
        return rows

    pairs = {
        "W1_W2": eligible("W1", "W2"),
        "W2_W3": eligible("W2", "W3"),
        "W3_W4": eligible("W3", "W4"),
    }
    train = pairs["W1_W2"] + pairs["W2_W3"]
    test = pairs["W3_W4"]

    def xy(rows, cols):
        if not cols:
            return np.ones((len(rows), 1)), np.array([r["y"] for r in rows], int)
        X = np.column_stack([np.ones(len(rows)), np.array([[r[c] for c in cols] for r in rows], float)])
        y = np.array([r["y"] for r in rows], int)
        return X, y

    def fit_predict(cols, train_rows, test_rows):
        if not cols:
            p = float(np.mean([r["y"] for r in train_rows]))
            return np.full(len(test_rows), p)
        Xtr, ytr = xy(train_rows, cols)
        # LogisticRegression adds intercept itself; pass features only
        feat_tr = Xtr[:, 1:]
        feat_te = np.array([[r[c] for c in cols] for r in test_rows], float)
        clf = LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000, random_state=0)
        clf.fit(feat_tr, ytr)
        return clf.predict_proba(feat_te)[:, 1]

    models = {
        "M0": [],
        "M1": ["green"],
        "M2": ["green", "net", "n_fills", "notional", "win_rate"],
    }
    yte = np.array([r["y"] for r in test], int)
    model_out = {}
    pred = {}
    for name, cols in models.items():
        p = fit_predict(cols, train, test)
        pred[name] = p
        auc = float(roc_auc_score(yte, p)) if len(set(yte)) == 2 else None
        brier = float(brier_score_loss(yte, p))
        model_out[name] = {
            "features": cols or ["intercept_only"],
            "brier": brier,
            "auc": auc,
            "n_train": len(train),
            "n_test": len(test),
        }

    # bootstrap AUC for M2
    rng = np.random.default_rng(11)
    p2 = pred["M2"]
    aucs = []
    for _ in range(1000):
        ix = rng.integers(0, len(yte), len(yte))
        yy, pp = yte[ix], p2[ix]
        if len(set(yy)) < 2:
            continue
        aucs.append(roc_auc_score(yy, pp))
    aucs = np.array(aucs, float)
    ci = [float(np.percentile(aucs, 2.5)), float(np.percentile(aucs, 97.5))] if len(aucs) else [None, None]
    model_out["M2"]["auc_bootstrap_n"] = int(len(aucs))
    model_out["M2"]["auc_ci95"] = ci

    # top decile by M2
    n = len(test)
    k = max(1, int(math.floor(0.10 * n)))
    order = np.argsort(-p2)
    top = [test[i] for i in order[:k]]
    ev = {
        "n_eligible_W3_W4": n,
        "top_decile_n": k,
        "top_green_rate": float(np.mean([r["y"] for r in top])),
        "top_median_net": float(np.median([r["net_next"] for r in top])),
        "top_mean_net": float(np.mean([r["net_next"] for r in top])),
        "all_green_rate": float(np.mean([r["y"] for r in test])),
        "all_median_net": float(np.median([r["net_next"] for r in test])),
        "all_mean_net": float(np.mean([r["net_next"] for r in test])),
    }
    # simple green-in-W3 rule
    green = [r for r in test if r["green"] == 1]
    ev["green_rule_n"] = len(green)
    ev["green_rule_green_rate"] = float(np.mean([r["y"] for r in green])) if green else None
    ev["green_rule_median_net"] = float(np.median([r["net_next"] for r in green])) if green else None
    ev["green_rule_mean_net"] = float(np.mean([r["net_next"] for r in green])) if green else None

    ci_lo, ci_hi = ci
    passed = bool(
        ci_lo is not None and ci_lo > 0.5 and ev["top_median_net"] > 0
    )
    # pair sizes
    pair_n = {k: len(v) for k, v in pairs.items()}
    return {
        "pair_n": pair_n,
        "models": model_out,
        "eval_W3_W4": ev,
        "pass": passed,
        "pass_parts": {
            "auc_ci_entirely_above_0.5": ci_lo is not None and ci_lo > 0.5,
            "m2_top_decile_median_net_positive": ev["top_median_net"] > 0,
        },
        "weeks": [w[0] + ": " + w[1] + " to " + w[2] for w in weeks],
    }


def main():
    print("Test 1: open interest + funding", flush=True)
    t1 = test1()
    oos_bar = t1.pop("_oos_bar")
    t1.pop("_Dmat_daily", None)
    print("  best", t1["best_by_oos_mean"], "RC", t1["reality_check_p"], "pass", t1["pass"], flush=True)

    print("Test 2: PBO", flush=True)
    # family 1 from OOS bar matrix
    names = OI_NAMES
    ts0 = oos_bar[names[0]][0]
    mats = []
    for nm in names:
        mp = dict(zip(oos_bar[nm][0], oos_bar[nm][1]))
        mats.append([mp.get(int(t), 0.0) for t in ts0])
    M_oi = np.column_stack(mats)
    pbo_oi = pbo_cscv(M_oi, S=16)
    print("  PBO OI family", pbo_oi["pbo"], flush=True)

    long = test2_long_lab_matrix()
    M_long = long.pop("M_bar")
    long.pop("ts_bar", None)
    pbo_long = pbo_cscv(M_long, S=16)
    print("  PBO long_lab", pbo_long["pbo"], "RC", long["reality_check_p_daily"], flush=True)

    print("Test 3: weekly persistence", flush=True)
    t3 = test3()
    print("  AUC M2", t3["models"]["M2"]["auc"], "CI", t3["models"]["M2"]["auc_ci95"], "pass", t3["pass"], flush=True)

    out = {
        "written": "2026-11-30",
        "prereg": "docs/research-sources-prereg.md",
        "test1_oi_funding": t1,
        "test2_pbo": {"oi_family": pbo_oi, "long_lab_family": {**long, "pbo": pbo_long}},
        "test3_weekly_persistence": t3,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2, default=str))
    print("wrote", OUT_JSON, flush=True)
    return out


if __name__ == "__main__":
    main()
