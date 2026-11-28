"""Frozen big-bar continuation (1.5 ATR bar, stop 2.5 ATR, target 3R, 48h, 2% risk, one trade a day) applied, unchanged, to Hyperliquid perps it was never tuned on.
Also two new families under the one-a-day cap (UTC opening-range breakout, relative strength against BTC), judged on HYPE/SOL first and then on the extra coins.
Writes research/stress/frozen_oos.json."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import oneaday_long as O
LL = O.LL
extra = [p.name[:-8] for p in sorted((HERE.parents[0] / "long" / "raw").glob("*_4h.json")) if p.name[:-8] not in ("HYPE", "SOL", "BTC", "ETH")]
for c in extra: LL.SLIP.setdefault(c, 0.0003)
rng = np.random.default_rng(5)


def run_coin(c, sg_fn, st=2.5, tp=3.0, h=12, fee=1, slip=1):
    d = D[c]; r, tr = O.simulate(d, c, sg_fn(d), st, tp, h, fee, slip); return r, tr


def boot_ci(x, n=5000):
    x = np.asarray(x); return [float(v) for v in np.percentile([rng.choice(x, len(x)).mean() for _ in range(n)], [2.5, 97.5])]


D = {c: O.prep(c) for c in ["HYPE", "SOL", "BTC", "ETH"] + extra}
btc = dict(zip(D["BTC"]["t"], D["BTC"]["c"]))


def bbc(d): return O.signals(d, "bigbar_cont", (1.5,))


def orb(d):
    """After the first 4h bar of a UTC day closes (00:00-04:00), trade the break of its high or low at the close of a later bar that day."""
    n = len(d["c"]); s = np.zeros(n, int); day = d["day"]
    for i in range(n):
        if i == 0 or day[i] == day[i - 1] or int(d["t"][i] % 86_400_000) != 0: continue
        hi, lo = d["h"][i], d["l"][i]
        for j in range(i + 1, min(n, i + 6)):
            if day[j] != day[i]: break
            if d["c"][j] > hi: s[j] = 1; break
            if d["c"][j] < lo: s[j] = -1; break
    return s


def relstr(sign):
    def f(d, k=6, thr=2.0):
        n = len(d["c"]); s = np.zeros(n, int); c = d["c"]; t = d["t"]
        for i in range(k, n):
            b0, b1 = btc.get(t[i - k]), btc.get(t[i])
            if b0 is None or b1 is None or np.isnan(d["atr"][i]): continue
            rel = (c[i] / c[i - k] - 1) - (b1 / b0 - 1)
            scale = d["atr"][i] / c[i] * np.sqrt(k)
            if abs(rel) >= thr * scale: s[i] = sign * (1 if rel > 0 else -1)
        return s
    return f


FAM = {"bigbar_cont_frozen": bbc, "orb_break": orb, "relstrength_follow": relstr(1), "relstrength_fade": relstr(-1)}
out = {"extra_coins": extra, "families": {}}
for name, fn in FAM.items():
    rows = {}
    for c in D:
        r, tr = run_coin(c, fn)
        pn = np.array([x[2] for x in tr]); half = len(r) // 2
        rows[c] = {"trades": len(tr), "win": float((pn > 0).mean()) if len(pn) else None, "growth": float(100 * np.prod(1 + r)), "mean_pnl_pct": float(pn.mean() * 100) if len(pn) else None,
                   "growth_first_half": float(100 * np.prod(1 + r[:half])), "growth_second_half": float(100 * np.prod(1 + r[half:])), "days": len(r) / 6.0}
    ex = [c for c in extra if rows[c]["trades"] > 0]
    allpn = np.concatenate([[x[2] for x in run_coin(c, fn)[1]] for c in ex]) if ex else np.array([])
    pooled = {"coins": len(ex), "trades": int(len(allpn)), "win": float((allpn > 0).mean()) if len(allpn) else None, "mean_pnl_pct": float(allpn.mean() * 100) if len(allpn) else None,
              "ci95_mean_pnl_pct": [x * 100 for x in boot_ci(allpn)] if len(allpn) > 10 else None, "coins_up": int(sum(rows[c]["growth"] > 100 for c in ex)),
              "median_growth": float(np.median([rows[c]["growth"] for c in ex])) if ex else None}
    # costs x2 and slippage x3 on the extra coins
    if ex:
        g2 = [100 * np.prod(1 + run_coin(c, fn, fee=2, slip=3)[0]) for c in ex]; pooled["median_growth_costs_x2_slip3"] = float(np.median(g2)); pooled["coins_up_costs_x2_slip3"] = int(sum(g > 100 for g in g2))
    # placebo: random sides on the same signal bars, pooled mean pnl
    if ex and len(allpn) > 10:
        pl = []
        for _ in range(60):
            m = []
            for c in ex:
                sg = fn(D[c]); sg = sg * rng.choice([-1, 1], len(sg)); m += [x[2] for x in O.simulate(D[c], c, sg, 2.5, 3.0, 12)[1]]
            pl.append(np.mean(m) * 100 if m else 0)
        pooled["placebo_p95_mean_pnl_pct"] = float(np.percentile(pl, 95)); pooled["share_placebo_ge_actual"] = float(np.mean(np.array(pl) >= pooled["mean_pnl_pct"]))
    out["families"][name] = {"per_coin": rows, "extra_pooled": pooled}
    p = pooled
    print(name, "extra coins", p["coins"], "trades", p["trades"], "win", p["win"] and round(p["win"], 2), "mean%", p["mean_pnl_pct"] and round(p["mean_pnl_pct"], 3), "ci", p["ci95_mean_pnl_pct"] and [round(x, 3) for x in p["ci95_mean_pnl_pct"]],
          "coins_up", p["coins_up"], "median growth", p["median_growth"] and round(p["median_growth"], 1), "x2s3", p.get("median_growth_costs_x2_slip3") and round(p["median_growth_costs_x2_slip3"], 1), "placebo>=", p.get("share_placebo_ge_actual"))
    print("   original 4:", {c: (rows[c]["trades"], round(rows[c]["growth"], 1)) for c in ("HYPE", "SOL", "BTC", "ETH")})
(HERE / "frozen_oos.json").write_text(json.dumps(out, indent=1))
