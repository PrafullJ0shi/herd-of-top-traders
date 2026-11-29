"""Rebuild trade episodes (flat -> position -> flat) from each real trader's raw fills and print how they trade.
Input: research/winners/raw/*.json (not committed).  Output: research/winners/episodes.json (episodes, no addresses beyond the short form).
Run: .venv/bin/python -m research.winners.episodes"""
import json, glob, collections
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
EPS = 1e-9


def episodes_for(fills):
    fills = sorted(fills, key=lambda x: x["time"]); open_ = {}; out = []
    for f in fills:
        c = f["coin"]; sz = float(f["sz"]); px = float(f["px"]); sgn = 1 if f["side"] == "B" else -1
        before = float(f["startPosition"]); after = before + sgn * sz; fee = float(f["fee"]); pnl = float(f["closedPnl"])
        e = open_.get(c)
        if e is None and abs(before) < max(EPS, 1e-6 * sz):
            e = open_[c] = dict(coin=c, side="long" if after > 0 else "short", t0=f["time"], opens=[], closes=[], fee=0.0, pnl=0.0, peak=0.0, twap=False)
        if e is None:                       # fill inside a position we did not see open (older than the window)
            continue
        e["fee"] += fee; e["pnl"] += pnl; e["twap"] |= f.get("twapId") is not None
        opening = (after > 0 and sgn > 0 and e["side"] == "long") or (after < 0 and sgn < 0 and e["side"] == "short")
        (e["opens"] if opening else e["closes"]).append((f["time"], px, sz, 0 if f["crossed"] else 1))
        e["peak"] = max(e["peak"], abs(after) * px)
        if abs(after) < max(EPS, 1e-6 * sz):
            e["t1"] = f["time"]; open_.pop(c); out.append(e)
    return out


def summarise(e):
    o = e["opens"]; c = e["closes"]
    osz = sum(x[2] for x in o); entry = sum(x[1] * x[2] for x in o) / osz
    csz = sum(x[2] for x in c); exitp = sum(x[1] * x[2] for x in c) / csz if csz else entry
    sgn = 1 if e["side"] == "long" else -1
    ret = sgn * (exitp / entry - 1); net = e["pnl"] - e["fee"]
    return dict(coin=e["coin"], side=e["side"], t0=e["t0"], t1=e["t1"], hold_h=(e["t1"] - e["t0"]) / 3.6e6, entry=entry, exit=exitp, ret=ret,
                notional=e["peak"], net=net, n_open=len(o), n_close=len(c), maker_entry=sum(x[2] * x[3] for x in o) / osz,
                maker_exit=(sum(x[2] * x[3] for x in c) / csz if csz else 0), twap=e["twap"], first_entry_t=o[0][0], first_entry_px=o[0][1])


def main():
    allep = {}
    for f in sorted(glob.glob(str(HERE / "raw/*.json"))):
        d = json.load(open(f)); eps = [summarise(e) for e in episodes_for(d["fills"]) if e["opens"]]
        allep[d["short"]] = eps
    json.dump(allep, open(HERE / "episodes.json", "w"))
    tot = [e for v in allep.values() for e in v]
    print("traders", len(allep), "episodes", len(tot))
    for k, v in allep.items():
        if not v: continue
        r = np.array([x["ret"] for x in v]); h = np.array([x["hold_h"] for x in v])
        print(f"{k} n={len(v):4d} win={np.mean(r>0):.2f} medhold={np.median(h):7.2f}h avg_ret={r.mean()*100:6.2f}% maker_entry={np.mean([x['maker_entry'] for x in v]):.2f} longs={np.mean([x['side']=='long' for x in v]):.2f}")
    core = [e for e in tot if e["coin"] in ("HYPE", "SOL", "BTC", "ETH")]
    print("core-4 episodes", len(core), collections.Counter(e["coin"] for e in core))
    print("coins", collections.Counter(e["coin"] for e in tot).most_common(12))


if __name__ == "__main__":
    main()
