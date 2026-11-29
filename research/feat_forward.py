"""Forward test of the sources in docs/feat-forward-prereg.md. Variants, windows and the pass rule are frozen there.

  python -m research.feat_forward --coverage    coverage of the collector (no signals, no results); writes data/feat_forward.json
  python -m research.feat_forward --evaluate    the single evaluation, on or after 26 Jan 2027 00:00 UTC
"""
from __future__ import annotations
import argparse, datetime as dt, json, sys, time, asyncio
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import research.fastbt as F
from research.fastbt_ideas import accuracy, dd
from research.ofx_forward import api, ms, trade_stats, COINS, B, DAY, WIN
OUT = ROOT / "data/feat_forward"; EVAL_AT = int(dt.datetime(2027, 1, 26, tzinfo=dt.timezone.utc).timestamp() * 1000); LABEL = "paper / untested, not advice"
VARS = ["BI", "BIX", "OIP", "OIPX", "VW", "VWX", "CL", "CS"]


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    rd = lambda f: pd.DataFrame([json.loads(x) for x in (OUT / f).read_text().splitlines() if x.strip()]) if (OUT / f).exists() else pd.DataFrame()
    return rd("snap.jsonl"), rd("flow.jsonl")


def coverage() -> dict:
    sn, fl = load(); res = {}
    for c in COINS:
        s = sn[sn.coin == c] if len(sn) else sn; f = fl[(fl.coin == c) & fl.covered] if len(fl) else fl
        res[c] = {"snapshots": int(len(s)), "covered_flow_buckets": int(len(f)), "covered_days": round(len(f) / 96, 2)}
    st = {"label": LABEL, "prereg": "docs/feat-forward-prereg.md", "updated_unix": time.time(), "evaluate_at_unix": EVAL_AT / 1000, "coverage": res,
          "result": json.loads((OUT / "feat_forward_result.json").read_text()) if (OUT / "feat_forward_result.json").exists() else {"state": "collecting; single evaluation on 26 Jan 2027 00:00 UTC; no result is read before then"}}
    for p in (ROOT / "data/feat_forward.json", ROOT / "site/data/feat_forward.json"): p.write_text(json.dumps(st, separators=(",", ":")))
    print(json.dumps({"coverage": res})); return res


def z(x: pd.Series) -> pd.Series:
    return (x - x.rolling(WIN, min_periods=600).mean()) / x.rolling(WIN, min_periods=600).std()


def signals(M: dict, sn: pd.DataFrame, fl: pd.DataFrame) -> dict:
    out = {v: {} for v in VARS}
    for c in COINS:
        b0 = M[c]["b0"]; idx = pd.RangeIndex(b0, b0 + len(M[c]["c15"])); cl = pd.Series([x["c"] for x in M[c]["c15"]], index=idx)
        s = sn[sn.coin == c].copy(); s["b"] = s.t // B; s["imb"] = (s.bid_usd - s.ask_usd) / (s.bid_usd + s.ask_usd)
        g = s.groupby("b"); n = g.imb.count().reindex(idx, fill_value=0); tot = g.imb.sum().reindex(idx, fill_value=0.0); oi = g.oi.last().reindex(idx)
        ok = n >= 10; n4 = n.where(ok, 0).rolling(4).sum(); t4 = tot.where(ok, 0.0).rolling(4).sum(); okh = ok.rolling(4).sum() == 4
        bi = (t4 / n4.replace(0, np.nan)).where(okh); zb = z(bi)
        oichg = (oi / oi.shift(16) - 1); zo = z(oichg); ret = np.sign(cl / cl.shift(16) - 1)
        f = fl[fl.coin == c].drop_duplicates("b").set_index("b").sort_index() if len(fl) else pd.DataFrame(columns=["b", "vb", "vs", "covered", "wv"]); f = f[f.covered] if len(f) else f
        vb = f.vb.reindex(idx) if len(f) else pd.Series(np.nan, index=idx); vs = f.vs.reindex(idx) if len(f) else pd.Series(np.nan, index=idx)
        B4 = vb.rolling(4).sum(); S4 = vs.rolling(4).sum(); vw = (B4 - S4) / (B4 + S4).replace(0, np.nan)
        wl = f.wv.reindex(idx) if len(f) else pd.Series([None] * len(idx), index=idx)
        nd = pd.Series([len(set().union(*[set(x) for x in wl.iloc[max(i - 3, 0):i + 1] if isinstance(x, list)])) if i >= 3 else 0 for i in range(len(idx))], index=idx)
        vw = vw.where(nd >= 3); zv = z(vw)
        d = {"BI": np.sign(zb.where(zb.abs() >= 2)), "OIP": (ret * (zo >= 2)), "VW": np.sign(zv.where(zv.abs() >= 2)), "CL": pd.Series(1.0, index=idx), "CS": pd.Series(-1.0, index=idx)}
        d["BIX"] = -d["BI"]; d["OIPX"] = -d["OIP"]; d["VWX"] = -d["VW"]
        out["_idx"] = out.get("_idx", {}); out["_idx"][c] = (b0, idx)
        for v in VARS: out[v][c] = d[v].fillna(0.0)
    return out


def pick(M: dict, sig: dict, v: str, d0: str, d1: str) -> dict:
    S = {}
    for c in COINS:
        b0 = M[c]["b0"]; rows = []; s = sig[v][c]
        for day in range(ms(d0) // DAY, ms(d1) // DAY + 1):
            hs = np.array([1] if v in ("CL", "CS") else np.arange(1, 24)); b = (day * 24 + hs) * 4 - 1; x = s.reindex(b).fillna(0).to_numpy(); nz = np.nonzero(x)[0]
            if len(nz): j = nz[0]; rows.append((int(b[j] - b0), int(x[j]), np.nan, 0))
        S[c] = pd.DataFrame(rows, columns=["i", "d", "p", "nv"])
    return S


def evaluate() -> dict:
    f = OUT / "feat_forward_result.json"
    if f.exists(): sys.exit("Already evaluated once; not rerunning.")
    if time.time() * 1000 < EVAL_AT: sys.exit("Not before 26 Jan 2027 00:00 UTC (preregistered single evaluation).")
    sn, fl = load(); first = int(fl.b.min()) * B; d0 = dt.datetime.fromtimestamp(first / 1000, dt.timezone.utc).date().isoformat(); d1 = "2027-01-25"
    M = asyncio.run(api(first - 8 * DAY, EVAL_AT)); sig = signals(M, sn, fl); days = np.arange(ms(d0) // DAY, ms(d1) // DAY + 1); res, cols = {}, []
    for v in VARS:
        S = pick(M, sig, v, d0, d1); ts_ = trade_stats(S, M, d0, d1)
        tr = {c: F.simulate(c, M, S[c]) if len(S[c]) else pd.DataFrame() for c in COINS}; ser = sum(F.daily_series(tr[c], days) for c in COINS); cols.append(ser); n3 = len(days) // 3
        res[v] = {**ts_, "latest_third_usd": round(float(ser[-n3:].sum()), 2), "accuracy_4h": accuracy({c: S[c] for c in COINS if len(S[c])}, M).get("4h") if any(len(S[c]) for c in COINS) else {"n": 0}}
    rc = F.reality_check(np.column_stack(cols), block=5.0); best = VARS[rc["best"]]; rc["best_variant"] = best; rc.pop("best"); b = res[best]; acc = b["accuracy_4h"]
    crit = {"reality_check_p_lt_0.05": rc["p"] is not None and rc["p"] < 0.05, "filled_ge_30": b["summary"]["filled"] >= 30, "mean_positive": (b["summary"]["mean_usd"] or 0) > 0, "total_positive": b["summary"]["total_usd"] > 0,
            "latest_third_positive": b["latest_third_usd"] > 0, "hit_ge_53pct_and_perm_p_lt_0.0083": best not in ("CL", "CS") and bool(acc.get("n") and acc["hit_rate"] >= 0.53 and acc["p_perm"] < 0.0083)}
    out = {"label": LABEL, "prereg": "docs/feat-forward-prereg.md", "evaluated_at_unix": time.time(), "decision_days": [d0, d1], "variants": res, "reality_check": rc, "criteria": crit, "passed": all(crit.values()), "best_variant": best}
    out["verdict"] = f"{best} passes the preregistered forward test; it is added as a forward paper rule FEAT-{best}-v1, not as a proven edge." if out["passed"] else "No variant is shown by the preregistered forward test. Nothing is added."
    f.write_text(json.dumps(out, indent=1)); return out


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--coverage", action="store_true"); ap.add_argument("--evaluate", action="store_true"); a = ap.parse_args()
    if a.coverage: coverage()
    elif a.evaluate: print(json.dumps(evaluate(), indent=1))


if __name__ == "__main__":
    main()
