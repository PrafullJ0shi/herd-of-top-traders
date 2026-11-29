"""OFX forward test (docs/ofx-forward-prereg.md). Rule, windows and pass thresholds are frozen there.

  python -m research.ofx_forward --gate        proxy gate on 15 Oct to 17 Nov 2026 (Spearman of proxy vs true taker imbalance, hourly)
  python -m research.ofx_forward --proxy       Test A (informational): candle proxy, decisions 18 to 28 Nov 2026, run once
  python -m research.ofx_forward --coverage    coverage of the forward collector (no signals, no results)
  python -m research.ofx_forward --evaluate    Test B: real taker flow collected forward, evaluated once on or after 12 Jan 2027 00:00 UTC
"""
from __future__ import annotations
import argparse, asyncio, datetime as dt, json, sys, time
from math import comb
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import research.fastbt as F
from research.fastbt_ideas import dd

COINS = ("HYPE", "SOL"); B = 900_000; HOUR = 3_600_000; DAY = 86_400_000; WIN = 672
EVAL_AT = int(dt.datetime(2027, 1, 12, tzinfo=dt.timezone.utc).timestamp() * 1000)
OUT = ROOT / "data/ofx_forward"; LABEL = "paper / untested, not advice"


def ms(s: str) -> int:
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)


async def api(start_ms: int, end_ms: int) -> dict:
    from app.hl_client import HyperliquidClient
    M = {}
    async with HyperliquidClient() as cl:
        for c in COINS:
            cs = {}; t = start_ms
            while t < end_ms:
                page = await cl.candles(c, "15m", t, end_ms)
                if not page: break
                for x in page: cs[int(x["t"])] = x
                nt = max(cs) + B
                if nt <= t or len(page) < 100: break
                t = nt
            fund = {}
            for x in await cl.funding_history(c, start_ms - 8 * DAY, end_ms): fund[int(x["time"])] = float(x["fundingRate"])
            b = np.array(sorted(k // B for k in cs)); full = np.arange(b.min(), b.max() + 1)
            df = pd.DataFrame({"b": [k // B for k in sorted(cs)], **{k: [float(cs[t_][k]) for t_ in sorted(cs)] for k in "ohlcv"}}).set_index("b").reindex(full)
            df["c"] = df["c"].ffill()
            for k in "ohl": df[k] = df[k].fillna(df["c"])
            df["v"] = df["v"].fillna(0.0)
            M[c] = {"df": df, "c15": [{"t": int(i) * B, "o": o, "h": h, "l": l, "c": cc} for i, o, h, l, cc in zip(df.index, df.o, df.h, df.l, df.c)], "fund": [[t_, r] for t_, r in sorted(fund.items())], "b0": int(full[0])}
    return M


def zser(I: pd.Series) -> pd.Series:
    return (I - I.rolling(WIN, min_periods=600).mean()) / I.rolling(WIN, min_periods=600).std()


def decisions(M: dict, I: dict, d0: str, d1: str) -> dict:
    """First decision per UTC day and coin with |z| >= 2, fade. I[coin] is a Series indexed by 15-minute bucket (NaN = not usable)."""
    S = {}
    for c in COINS:
        z = zser(I[c]); b0 = M[c]["b0"]; rows = []
        for day in range(ms(d0) // DAY, ms(d1) // DAY + 1):
            hs = np.arange(1, 24); b = (day * 24 + hs) * 4 - 1; zz = z.reindex(b).to_numpy()
            ok = np.nonzero(np.abs(zz) >= 2)[0]
            if len(ok): j = ok[0]; rows.append((int(b[j] - b0), -1 if zz[j] >= 2 else 1, np.nan, 0))
        S[c] = pd.DataFrame(rows, columns=["i", "d", "p", "nv"])
    return S


def hit(S: dict, M: dict, steps: int = 16) -> dict:
    d, r = [], []
    for c, sg in S.items():
        cl = np.array([x["c"] for x in M[c]["c15"]])
        for _, row in sg.iterrows():
            i = int(row["i"])
            if i + steps < len(cl) and cl[i + steps] != cl[i]: d.append(int(row["d"])); r.append(np.sign(cl[i + steps] - cl[i]))
    n = len(d)
    if n == 0: return {"n": 0}
    d, r = np.array(d), np.array(r); h = int((d == r).sum()); p = sum(comb(n, k) for k in range(h, n + 1)) / 2 ** n; up = float((r > 0).mean())
    return {"n": n, "hit_rate": round(h / n, 3), "const_long": round(up, 3), "const_short": round(1 - up, 3), "p_binomial_one_sided": round(p, 4)}


def trade_stats(S: dict, M: dict, d0: str, d1: str) -> dict:
    days = np.arange(ms(d0) // DAY, ms(d1) // DAY + 1); tr = {c: F.simulate(c, M, S[c]) if len(S[c]) else pd.DataFrame() for c in COINS}
    allp = pd.concat([t for t in tr.values() if len(t)], ignore_index=True) if any(len(t) for t in tr.values()) else pd.DataFrame()
    ser = sum(F.daily_series(tr[c], days) for c in COINS); s = F.summarize(allp)
    rc = F.reality_check(ser.reshape(-1, 1), block=5.0) if len(ser) >= 5 else {"p": None}
    return {"summary": s, "by_coin": {c: F.summarize(tr[c]) for c in COINS}, "max_drawdown_usd": round(dd(ser), 2), "bootstrap_p_mean_daily_positive": rc.get("p"), "days": int(len(days))}


def proxy_I(M: dict) -> dict:
    out = {}
    for c in COINS:
        df = M[c]["df"]; rng = (df.h - df.l).replace(0, np.nan); P = (df.v * (2 * df.c - df.h - df.l) / rng).fillna(0.0)
        out[c] = P.rolling(4).sum() / df.v.rolling(4).sum().replace(0, np.nan)
    return out


def true_flow_hf() -> dict:
    fl = pd.concat([pd.read_parquet(p) for p in sorted((ROOT / "data/wf/flow").glob("*.parquet"))]); out = {}
    for c in COINS:
        x = fl[fl.coin == c].groupby("b")[["tb", "ts"]].sum(); B4 = x.tb.rolling(4).sum(); S4 = x.ts.rolling(4).sum(); out[c] = (B4 - S4) / (B4 + S4).replace(0, np.nan)
    return out


def gate() -> dict:
    M = asyncio.run(api(ms("2026-10-08"), ms("2026-11-18"))); P = proxy_I(M); T = true_flow_hf(); res = {}; allp, allt = [], []
    for c in COINS:
        hrs = np.arange(ms("2026-10-15") // HOUR, ms("2026-11-18") // HOUR) * 4 - 1                      # bucket ending at each full hour
        x = pd.DataFrame({"p": P[c].reindex(hrs - 0).to_numpy(), "t": T[c].reindex(hrs - 0).to_numpy()}).dropna()
        res[c] = {"n": int(len(x)), "spearman": round(float(x.p.rank().corr(x.t.rank())), 3)}; allp += list(x.p); allt += list(x.t)
    y = pd.DataFrame({"p": allp, "t": allt}); res["pooled"] = {"n": int(len(y)), "spearman": round(float(y.p.rank().corr(y.t.rank())), 3)}
    res["gate_min"] = 0.5; res["passed"] = res["pooled"]["spearman"] >= 0.5
    (OUT / "proxy_gate.json").write_text(json.dumps(res, indent=1)); return res


def proxy_test() -> dict:
    f = OUT / "proxy_test_A.json"
    if f.exists(): sys.exit("Test A has already been run once; not rerunning.")
    g = json.loads((OUT / "proxy_gate.json").read_text())
    M = asyncio.run(api(ms("2026-11-08"), int(time.time() * 1000))); I = proxy_I(M); S = decisions(M, I, "2026-11-18", "2026-11-28")
    # trades still open at the end of the data are excluded by the simulator ("open"); the window of decisions ends 28 Nov 23:00 UTC
    out = {"label": LABEL, "gate": g, "window": ["2026-11-18", "2026-11-28"], "decisions": {c: int(len(S[c])) for c in COINS}, "hit_4h": hit(S, M), **trade_stats(S, M, "2026-11-18", "2026-11-28"), "built_at_unix": time.time()}
    out["reading"] = ("The proxy tracks taker flow (gate met), but about 11 days cannot support any rule; informational only." if g["passed"] else "The candle proxy does not track taker flow (gate not met); these trades are not evidence about OFX.")
    f.write_text(json.dumps(out, indent=1)); return out


def load_forward() -> tuple[dict, dict]:
    f = OUT / "flow.jsonl"; rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []
    df = pd.DataFrame(rows, columns=["coin", "b", "tb", "ts", "n", "covered"]).astype({"b": "int64", "tb": "float", "ts": "float", "covered": "bool"}); out = {}; cover = {}
    for c in COINS:
        x = df[df.coin == c].drop_duplicates("b").set_index("b").sort_index(); x = x[x.covered]; out[c] = x[["tb", "ts"]]; cover[c] = float(len(x))
    return out, cover


def coverage() -> dict:
    fl, cov = load_forward(); res = {c: {"covered_buckets": int(cov[c]), "covered_days": round(cov[c] / 96, 2)} for c in COINS}
    A = json.loads((OUT / "proxy_test_A.json").read_text()) if (OUT / "proxy_test_A.json").exists() else None; G = json.loads((OUT / "proxy_gate.json").read_text()) if (OUT / "proxy_gate.json").exists() else None
    done = (OUT / "ofx_forward_result.json").exists()
    st = {"label": LABEL, "prereg": "docs/ofx-forward-prereg.md", "updated_unix": time.time(), "evaluate_at_unix": EVAL_AT / 1000, "coverage": res, "gate": G,
          "test_a": ({"window": A["window"], "hit_4h": A["hit_4h"], "summary": A["summary"], "bootstrap_p": A["bootstrap_p_mean_daily_positive"], "reading": A["reading"]} if A else None),
          "test_b": json.loads((OUT / "ofx_forward_result.json").read_text()) if done else {"state": "collecting; single evaluation on 12 Jan 2027 00:00 UTC; no result is read before then"}}
    (ROOT / "data/ofx_forward.json").write_text(json.dumps(st, separators=(",", ":"))); (ROOT / "site/data/ofx_forward.json").write_text(json.dumps(st, separators=(",", ":")))
    print(json.dumps({"coverage": res})); return res


def evaluate() -> dict:
    f = OUT / "ofx_forward_result.json"
    if f.exists(): sys.exit("Test B has already been evaluated once; not rerunning.")
    if time.time() * 1000 < EVAL_AT: sys.exit(f"Not before {dt.datetime.fromtimestamp(EVAL_AT / 1000, dt.timezone.utc):%d %b %Y %H:%M} UTC (preregistered single evaluation).")
    fl, cov = load_forward(); first = min(int(fl[c].index.min()) for c in COINS) * B; d0 = dt.datetime.fromtimestamp(first / 1000, dt.timezone.utc).date().isoformat(); d1 = "2027-01-11"
    M = asyncio.run(api(first - 8 * DAY, EVAL_AT)); I = {}
    for c in COINS:
        b0 = M[c]["b0"]; idx = np.arange(b0, b0 + len(M[c]["c15"])); x = fl[c].reindex(idx)                                   # uncovered or missing buckets stay NaN
        B4 = x.tb.rolling(4).sum(); S4 = x.ts.rolling(4).sum(); I[c] = (B4 - S4) / (B4 + S4).replace(0, np.nan)
    S = decisions(M, I, d0, d1); ts_ = trade_stats(S, M, d0, d1); h = hit(S, M); s = ts_["summary"]
    crit = {"filled_ge_30": s["filled"] >= 30, "hit_rate_4h_ge_53pct": bool(h.get("n") and h["hit_rate"] >= 0.53), "binomial_p_lt_0.05": bool(h.get("n") and h["p_binomial_one_sided"] < 0.05),
            "mean_per_call_positive": (s["mean_usd"] or 0) > 0, "total_positive": s["total_usd"] > 0, "bootstrap_p_lt_0.05": (ts_["bootstrap_p_mean_daily_positive"] or 1) < 0.05}
    out = {"label": LABEL, "prereg": "docs/ofx-forward-prereg.md", "evaluated_at_unix": time.time(), "decision_days": [d0, d1], "coverage_buckets": {c: int(cov[c]) for c in COINS}, "hit_4h": h, **ts_, "criteria": crit, "passed": all(crit.values())}
    out["verdict"] = "OFX passes the preregistered forward test; it is added as a forward paper rule OFX-v1, not as a proven edge." if out["passed"] else "OFX is not shown by the preregistered forward test. Nothing is added."
    f.write_text(json.dumps(out, indent=1)); return out


def main() -> None:
    ap = argparse.ArgumentParser(); [ap.add_argument(f"--{k}", action="store_true") for k in ("gate", "proxy", "coverage", "evaluate")]; a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    r = gate() if a.gate else proxy_test() if a.proxy else coverage() if a.coverage else evaluate() if a.evaluate else None
    if r is not None and not a.coverage: print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
