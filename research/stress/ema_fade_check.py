"""Diagnostics (no new variants) for the strongest candidate so far: the funding-extreme fade, 4h limit at the close, only with the 4h EMA 200 trend.
Splits the ~2 years into halves, by coin, and re-prices with costs x2. Writes ema_fade_check.json.  Counted in the reality check as the same variant already counted."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import smart_money as M
LL = M.LL
out = {"variant": "fundfade|LIM_CLOSE|ema200|W6"}
D = {c: M.prep(c) for c in M.coins}
def run(scale):
    global_fee = (M.MAKER, M.TAKER); sl = dict(LL.SLIP)
    M.MAKER, M.TAKER = global_fee[0] * scale, global_fee[1] * scale
    for c in LL.SLIP: LL.SLIP[c] = sl[c] * (3 if scale > 1 else 1)
    rows = []
    try:
        for c in M.coins:
            r, tr, o, f = M.simulate(D[c], c, M.O.signals(D[c], "fundfade", (1.5,)), "LIM_CLOSE", 200, 6)
            for t in tr: rows.append((c, int(D[c]["t"][t["i"]]), t["R"], t["pnl"]))
    finally:
        M.MAKER, M.TAKER = global_fee
        for c in sl: LL.SLIP[c] = sl[c]
    return rows
def summ(rs):
    R = np.array([x[2] for x in rs]); P = np.array([x[3] for x in rs])
    if len(R) < 10: return {"n": len(R)}
    rng = np.random.default_rng(1); ci = np.percentile([rng.choice(P, len(P)).mean() for _ in range(2000)], [2.5, 97.5]) * 100
    return {"n": len(R), "win": float((P > 0).mean()), "avg_R": float(R.mean()), "mean_pnl_pct": float(P.mean() * 100), "ci95": [float(ci[0]), float(ci[1])]}
rows = run(1); ts = sorted(x[1] for x in rows); mid = ts[len(ts) // 2]
out["all"] = summ(rows); out["first_half"] = summ([x for x in rows if x[1] < mid]); out["second_half"] = summ([x for x in rows if x[1] >= mid])
out["split_time_ms"] = mid
byc = {c: summ([x for x in rows if x[0] == c]) for c in M.coins}
out["coins_positive"] = int(sum(1 for v in byc.values() if v.get("avg_R", -1) > 0)); out["coins_with_trades"] = int(sum(1 for v in byc.values() if v.get("n", 0) >= 10))
out["by_coin_avg_R"] = {c: v.get("avg_R") for c, v in byc.items()}
out["costs_x2_slip_x3"] = summ(run(2))
(HERE / "ema_fade_check.json").write_text(json.dumps(out, indent=1, default=float)); print(json.dumps({k: v for k, v in out.items() if k != "by_coin_avg_R"}, indent=1, default=float))
