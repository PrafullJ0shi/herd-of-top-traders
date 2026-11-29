"""Second Hugging Face pass, step 2 (docs/fastbt-hf2-prereg.md): order-flow imbalance, liquidation cascade and TimesFM zero-shot, on the walk-forward frame.

  python -m research.wf_hf2 --forecast      TimesFM 2.5 forecasts at every full hour (cached in data/wf/tf_<coin>.npy)
  python -m research.wf_hf2                 build the 8 variants, replay them with research/fastbt.py's simulator, write data/wf_hf2.json
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import research.fastbt as F
from research.fastbt_ideas import accuracy, dd
from research.wf_run import COINS, DAY0, DAY1, dn, market, W

VARS = ["CL", "CS", "OF", "OFX", "LQF", "LQC", "TF", "TFX"]
WIN = 672; TFWIN = 168; CTX = 512; HOR = 16; TF_START = dn(DAY0) - 8       # forecasts from 10 Dec 2025 so that the first trading day has 168 hourly values


def flows(M) -> dict:
    fl = pd.concat([pd.read_parquet(p) for p in sorted((W / "flow").glob("*.parquet"))]); out = {}
    for c in COINS:
        x = fl[fl.coin == c].groupby("b")[["tb", "ts", "ll", "ls"]].sum(); b0 = M[c]["b0"]; n = len(M[c]["c15"])
        out[c] = x.reindex(np.arange(b0, b0 + n), fill_value=0.0)
    return out


def forecast() -> None:
    import torch, timesfm
    torch.set_num_threads(6); torch.set_float32_matmul_precision("high")
    M = market(None)
    model = timesfm.TimesFM_2p5_200M_torch.from_pretrained("google/timesfm-2.5-200m-pytorch")
    model.compile(timesfm.ForecastConfig(max_context=CTX, max_horizon=HOR, normalize_inputs=True, use_continuous_quantile_head=True, force_flip_invariance=True,
                                         infer_is_positive=True, fix_quantile_crossing=True, per_core_batch_size=32))
    for c in COINS:
        cache = W / f"tf_{c}.npy"
        if cache.exists(): continue
        cl = np.array([x["c"] for x in M[c]["c15"]]); b0 = M[c]["b0"]; hours = np.arange(TF_START * 24, (dn(DAY1) + 1) * 24)           # full hours since epoch
        idx = hours * 4 - 1 - b0                                                                                                     # candle that ends at the hour
        keep = (idx >= CTX) & (idx < len(cl)); hours, idx = hours[keep], idx[keep]; r = np.full(len(hours), np.nan); t0 = time.time()
        for s in range(0, len(hours), 256):
            ii = idx[s:s + 256]; p, _ = model.forecast(horizon=HOR, inputs=[cl[i - CTX + 1:i + 1].astype(np.float64) for i in ii])
            r[s:s + 256] = p[:, HOR - 1] / cl[ii] - 1
            if (s // 256) % 5 == 0: print(c, s, len(hours), f"{time.time() - t0:.0f}s", flush=True)
        np.save(cache, np.column_stack([hours, r]))


def zscore(x: pd.Series, n: int) -> pd.Series:
    return (x - x.rolling(n, min_periods=n).mean()) / x.rolling(n, min_periods=n).std()


def build(M, FL) -> dict:
    S = {v: {} for v in VARS}
    for c in COINS:
        b0 = M[c]["b0"]; f = FL[c]; B = f["tb"].rolling(4).sum(); Se = f["ts"].rolling(4).sum(); I = (B - Se) / (B + Se).replace(0, np.nan); zo = zscore(I, WIN).to_numpy()
        Ll = f["ll"].rolling(4).sum(); Ls = f["ls"].rolling(4).sum(); qL = Ll.rolling(WIN, min_periods=WIN).quantile(0.99).to_numpy(); qS = Ls.rolling(WIN, min_periods=WIN).quantile(0.99).to_numpy()
        tl = (Ll.to_numpy() >= qL) & (Ll.to_numpy() >= 50_000); ts_ = (Ls.to_numpy() >= qS) & (Ls.to_numpy() >= 50_000)
        lq = np.where(tl & ts_, np.where(Ll.to_numpy() >= Ls.to_numpy(), -1, 1), np.where(tl, -1, np.where(ts_, 1, 0)))    # -1: long positions liquidated, +1: short positions liquidated
        # liquidated longs -> fade = go long (+1); liquidated shorts -> fade = go short (-1)
        lqf = -lq
        tfa = np.load(W / f"tf_{c}.npy"); hrs, r = tfa[:, 0].astype(np.int64), tfa[:, 1]; z = zscore(pd.Series(r), TFWIN).to_numpy(); zmap = dict(zip(hrs.tolist(), z.tolist()))
        for di in range(dn(DAY1) - dn(DAY0) + 1):
            day = dn(DAY0) + di; hs = np.arange(1, 24); b = (day * 24 + hs) * 4 - 1; idx = b - b0
            if idx.min() < 0 or idx.max() >= len(f): continue
            tz = np.array([zmap.get(int(day * 24 + h), np.nan) for h in hs]); o = zo[idx]
            d = {"CL": np.ones(23, int), "CS": -np.ones(23, int), "OF": np.where(o >= 2, 1, np.where(o <= -2, -1, 0)), "LQF": lqf[idx], "LQC": lq[idx],
                 "TF": np.where(tz >= 1, 1, np.where(tz <= -1, -1, 0))}
            d["OFX"] = -d["OF"]; d["TFX"] = -d["TF"]
            for v in VARS:
                nz = np.nonzero(d[v])[0]
                if len(nz): j = nz[0]; S[v].setdefault(c, []).append((int(idx[j]), int(d[v][j]), np.nan, 0))
    return S


def run() -> dict:
    t0 = time.time(); M = market(None); FL = flows(M); S = build(M, FL); days = np.arange(dn(DAY0), dn(DAY1) + 1); t1, t2 = 111, 223
    sig = {(v, c): pd.DataFrame(S[v].get(c, []), columns=["i", "d", "p", "nv"]) for v in VARS for c in COINS}
    trades = {k: F.simulate(k[1], M, s) for k, s in sig.items()}; res, cols = {}, []
    for v in VARS:
        allp = pd.concat([trades[v, c] for c in COINS], ignore_index=True); ser = sum(F.daily_series(trades[v, c], days) for c in COINS); cols.append(ser)
        res[v] = {"summary": F.summarize(allp), "by_coin": {c: F.summarize(trades[v, c]) for c in COINS}, "max_drawdown_usd": round(dd(ser), 2),
                  "thirds_usd": [round(float(ser[:t1].sum()), 2), round(float(ser[t1:t2].sum()), 2), round(float(ser[t2:].sum()), 2)], "accuracy": accuracy({c: sig[v, c] for c in COINS}, M)}
    rc = F.reality_check(np.column_stack(cols), block=5.0); best = VARS[rc["best"]]; rc["best_variant"] = best; rc.pop("best")
    bv = res[best]; crit = {"p_lt_0.05": rc["p"] < 0.05, "mean_positive_after_costs": (bv["summary"]["mean_usd"] or 0) > 0, "filled_ge_30": bv["summary"]["filled"] >= 30, "latest_third_positive": bv["thirds_usd"][2] > 0}
    out = {"built_at_unix": time.time(), "prereg": "docs/fastbt-hf2-prereg.md", "period": [DAY0.isoformat(), DAY1.isoformat()], "days": len(days), "variants": res, "reality_check": rc,
           "pass_rule": {"best_variant": best, **crit, "passed": all(crit.values())}, "seconds": round(time.time() - t0, 1)}
    out["verdict"] = (f"{best} passes the preregistered rule; it is added as a forward paper rule (HF2-{best}-v1), not as a proven edge." if out["pass_rule"]["passed"] else "No variant passes the preregistered rule. Nothing is added; FHF, BBC and FZE stay frozen.")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--forecast", action="store_true"); a = ap.parse_args()
    if a.forecast: forecast(); return
    out = run(); print(json.dumps({k: v for k, v in out.items() if k != "variants"}, indent=1))
    print(f"{'var':5s} {'sig':>4s} {'fill':>4s} {'void%':>6s} {'win%':>5s} {'mean$':>7s} {'total$':>8s} {'maxDD':>7s} {'thirds':>26s} | hit 1h/4h/24h")
    for v, r in out["variants"].items():
        s = r["summary"]; ac = r["accuracy"]; g = lambda h: f"{ac[h].get('hit_rate')}({ac[h].get('n')},{ac[h].get('p_perm')})" if ac[h].get("n") else "-"
        print(f"{v:5s} {s['signals']:4d} {s['filled']:4d} {str(s['void_rate']):>6s} {str(s['win_rate']):>5s} {str(s['mean_usd']):>7s} {s['total_usd']:8.2f} {r['max_drawdown_usd']:7.2f} {str(r['thirds_usd']):>26s} | {g('1h')} {g('4h')} {g('24h')}")
    (ROOT / "data/wf_hf2.json").write_text(json.dumps(out, indent=1)); (ROOT / "site/data/wf_hf2.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
