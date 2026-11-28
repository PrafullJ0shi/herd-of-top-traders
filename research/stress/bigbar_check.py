"""Scrutiny of the one family that looked positive under the 1/day cap: big-bar continuation (a 4h bar that closes at least k ATR from its open, trade the same way).
Per-coin, per-half, doubled costs, BTC/ETH, bootstrap of trade results, random-side placebo. Writes bigbar_check.json."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import oneaday_long as O
LL = O.LL
D = {c: O.prep(c) for c in ("HYPE", "SOL", "BTC", "ETH")}
rng = np.random.default_rng(11)
out = {}
for label, k, st, tp, h in (("k2.5 sl2.5 tp3 24h", 2.5, 2.5, 3.0, 6), ("k2.0 sl2.5 tp3 24h", 2.0, 2.5, 3.0, 6), ("k1.5 sl2.5 tp3 48h", 1.5, 2.5, 3.0, 12)):
    res = {}
    for coin in D:
        d = D[coin]; sg = O.signals(d, "bigbar_cont", (k,))
        for tag, fee, slip in (("base", 1, 1), ("costs_x2", 2, 1), ("costs_x2_slip3", 2, 3)):
            r, tr = O.simulate(d, coin, sg, st, tp, h, fee, slip)
            pn = np.array([x[2] for x in tr]); half = len(d["t"]) // 2
            r1, r2 = r[:half], r[half:]
            res.setdefault(coin, {})[tag] = {"trades": len(tr), "win": float((pn > 0).mean()) if len(pn) else None, "growth": float(100 * np.prod(1 + r)), "mean_pnl_pct": float(pn.mean() * 100) if len(pn) else None,
                                              "growth_first_half": float(100 * np.prod(1 + r1)), "growth_second_half": float(100 * np.prod(1 + r2)),
                                              "boot_ci95_mean_pct": [float(x * 100) for x in np.percentile([rng.choice(pn, len(pn)).mean() for _ in range(4000)], [2.5, 97.5])] if len(pn) > 5 else None}
        # placebo: same trade bars, random side
        base = np.array([x[2] for x in O.simulate(d, coin, sg, st, tp, h)[1]]); pl = []
        for _ in range(300):
            s2 = sg * rng.choice([-1, 1], len(sg)); _, tr = O.simulate(d, coin, s2, st, tp, h); pl.append(sum(x[2] for x in tr))
        res[coin]["placebo_total_pnl_pct_p95"] = float(np.percentile(pl, 95) * 100); res[coin]["actual_total_pnl_pct"] = float(base.sum() * 100)
        res[coin]["share_placebo_ge_actual"] = float(np.mean(np.array(pl) >= base.sum()))
    out[label] = res
    print(label)
    for c, v in res.items():
        b = v["base"]; print(" ", c, b["trades"], "win", None if b["win"] is None else round(b["win"], 2), "growth", round(b["growth"], 1), "halves", round(b["growth_first_half"], 1), round(b["growth_second_half"], 1),
                                "x2", round(v["costs_x2"]["growth"], 1), "x2s3", round(v["costs_x2_slip3"]["growth"], 1), "ci", b["boot_ci95_mean_pct"] and [round(x, 2) for x in b["boot_ci95_mean_pct"]], "plac>=", round(v["share_placebo_ge_actual"], 3))
(Path(__file__).parent / "bigbar_check.json").write_text(json.dumps(out, indent=1))
