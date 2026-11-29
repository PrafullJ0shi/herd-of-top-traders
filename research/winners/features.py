"""Entry-context features for the winners' episodes on HYPE, SOL, BTC, ETH (1h candles, 4h EMA200, hourly funding), against a baseline of
every hour on the same coin and side over the same weeks.  Only information closed before the entry is used.
Output: research/winners/features.json.  Run: .venv/bin/python -m research.winners.features"""
import json, collections
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; RAW = HERE.parents[0] / "long" / "raw"; H = 3_600_000
CORE = ["HYPE", "SOL", "BTC", "ETH"]


def ema(x, n):
    a = 2 / (n + 1); o = np.empty(len(x)); o[0] = x[0]
    for i in range(1, len(x)): o[i] = a * x[i] + (1 - a) * o[i - 1]
    return o


def load(c):
    b = json.load(open(RAW / f"{c}_1h.json")); f = json.load(open(RAW / f"{c}_funding.json")); b4 = json.load(open(RAW / f"{c}_4h.json"))
    t = np.array([int(x["t"]) for x in b]); d = {"t": t, **{k: np.array([float(x[k]) for x in b]) for k in "ohlc"}}
    t4 = np.array([int(x["t"]) for x in b4]); c4 = np.array([float(x["c"]) for x in b4]); e200 = ema(c4, 200)
    # 4h EMA200 as of the last CLOSED 4h bar before each 1h bar
    idx = np.searchsorted(t4 + 4 * H, t, side="right") - 1; d["e200_4h"] = np.where(idx >= 0, e200[np.clip(idx, 0, None)], np.nan)
    d["e20"], d["e50"], d["e200"] = ema(d["c"], 20), ema(d["c"], 50), ema(d["c"], 200)
    tr = np.maximum(d["h"] - d["l"], np.maximum(abs(d["h"] - np.roll(d["c"], 1)), abs(d["l"] - np.roll(d["c"], 1)))); d["atr"] = ema(tr, 14)
    ft = np.array([int(x["time"]) for x in f]); fr = np.array([float(x["fundingRate"]) for x in f]); d["ft"], d["fr"] = ft, fr
    return d


def feats(d, i, side):
    """Features for an entry at the open of bar i (all inputs from bars < i)."""
    if i < 260: return None
    sg = 1 if side == "long" else -1; px = d["o"][i]; j = i - 1; day = d["t"][i] // (24 * H)
    pm = (d["t"] // (24 * H)) == day - 1
    if pm.sum() < 20: return None
    pdh, pdl = d["h"][pm].max(), d["l"][pm].min(); pos = (px - pdl) / max(pdh - pdl, 1e-12)
    hour = int((d["t"][i] // H) % 24); atr = d["atr"][j]
    k = np.searchsorted(d["ft"], d["t"][i], side="right") - 1; fnow = d["fr"][k] if k >= 0 else 0.0
    fwin = d["fr"][max(0, k - 24 * 14):k + 1]; fz = (fnow - fwin.mean()) / fwin.std() if len(fwin) > 48 and fwin.std() > 0 else 0.0
    # sweep and reclaim: a bar in the last 12 closed bars pierced the low (high) of the 24 bars before it, and the last close is back inside
    sweep = False
    for m in range(i - 12, i):
        if sg > 0:
            lvl = d["l"][m - 24:m].min()
            if d["l"][m] < lvl and d["c"][j] > lvl: sweep = True; break
        else:
            lvl = d["h"][m - 24:m].max()
            if d["h"][m] > lvl and d["c"][j] < lvl: sweep = True; break
    ret24 = d["c"][j] / d["c"][j - 24] - 1
    return {
        "with_4h_ema200": bool(sg * (d["c"][j] - d["e200_4h"][i]) > 0),
        "stack_aligned": bool(sg * (d["e20"][j] - d["e50"][j]) > 0 and sg * (d["e50"][j] - d["e200"][j]) > 0),
        "pullback_to_ema20": bool(sg * (px - d["e20"][j]) < 0),
        "stretched_1atr_from_ema20": bool(abs(px - d["e20"][j]) > atr),
        "buy_low_sell_high_in_prior_day_range": bool((pos <= 0.25) if sg > 0 else (pos >= 0.75)),
        "breakout_past_prior_day_extreme": bool((pos > 1.0) if sg > 0 else (pos < 0.0)),
        "receiving_funding": bool(sg * fnow < 0),
        "funding_z_against_side": bool(sg * fz < -1),
        "sweep_and_reclaim_12h": bool(sweep),
        "after_24h_move_against_side": bool(sg * ret24 < -0.02),
        "after_24h_move_with_side": bool(sg * ret24 > 0.02),
        "us_session_13_21utc": bool(13 <= hour < 21),
        "asia_session_00_08utc": bool(hour < 8),
    }


def main():
    eps = json.load(open(HERE / "episodes.json")); D = {c: load(c) for c in CORE}
    names = None; entry = collections.defaultdict(list); base = collections.defaultdict(list)
    for tr, lst in eps.items():
        for e in lst:
            if e["coin"] not in CORE: continue
            d = D[e["coin"]]; i = int(np.searchsorted(d["t"], e["first_entry_t"], side="right") - 1) + 1  # first bar starting after the entry
            f = feats(d, min(i, len(d["t"]) - 1), e["side"])
            if f: entry[tr].append(dict(f, side=e["side"], coin=e["coin"], ret=e["ret"], hold_h=e["hold_h"], t=e["t0"]))
    allent = [x for v in entry.values() for x in v]
    lo, hi = min(x["t"] for x in allent), max(x["t"] for x in allent)
    for c in CORE:
        d = D[c]; idxs = np.where((d["t"] >= lo) & (d["t"] <= hi))[0]
        for side in ("long", "short"):
            for i in idxs[::2]:
                f = feats(d, int(i), side)
                if f: base[(c, side)].append(f)
    names = [k for k in allent[0] if k not in ("side", "coin", "ret", "hold_h", "t")]
    out = {"n_entries": len(allent), "n_traders": sum(1 for v in entry.values() if len(v) >= 8), "window_utc": [lo, hi], "features": {}}
    rng = np.random.default_rng(7)
    for nme in names:
        # baseline probability for each entry (same coin, same side), averaged per trader; lift = observed rate / expected rate
        per = {}
        for tr, v in entry.items():
            if len(v) < 8: continue
            obs = np.mean([x[nme] for x in v]); exp = np.mean([np.mean([b[nme] for b in base[(x["coin"], x["side"])]]) for x in v]); per[tr] = (obs, exp, len(v))
        trs = list(per); diff = np.array([per[t][0] - per[t][1] for t in trs]); w = np.array([per[t][2] for t in trs], float)
        boots = []
        for _ in range(4000):
            s = rng.integers(0, len(trs), len(trs)); boots.append(np.average(diff[s], weights=w[s]))
        obs_all = float(np.average([per[t][0] for t in trs], weights=w)); exp_all = float(np.average([per[t][1] for t in trs], weights=w))
        out["features"][nme] = {"observed": obs_all, "baseline": exp_all, "lift": obs_all / exp_all if exp_all else None, "diff_ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
                                "traders_above_baseline": int((diff > 0).sum()), "traders": len(trs)}
    # outcome split by feature
    for nme in names:
        a = [x["ret"] for x in allent if x[nme]]; b = [x["ret"] for x in allent if not x[nme]]
        out["features"][nme]["ret_with_pct"] = float(np.mean(a) * 100) if a else None; out["features"][nme]["ret_without_pct"] = float(np.mean(b) * 100) if b else None; out["features"][nme]["n_with"] = len(a)
    json.dump(out, open(HERE / "features.json", "w"), indent=1)
    print("entries", out["n_entries"], "traders>=8", out["n_traders"])
    for k, v in sorted(out["features"].items(), key=lambda kv: -abs(kv[1]["observed"] - kv[1]["baseline"])):
        print(f"{k:42s} obs {v['observed']:.2f} base {v['baseline']:.2f} lift {v['lift']:.2f} ci {v['diff_ci95'][0]:+.2f}..{v['diff_ci95'][1]:+.2f} traders {v['traders_above_baseline']}/{v['traders']}")


if __name__ == "__main__":
    main()
