"""Call format research: the live call is a limit-order ladder (the entry zone), a stop, TP1 and TP2 with a booking split and
breakeven after TP1, a 24 hour expiry, 10x, and at most ONE call a day per coin. Test grid on the funding + herd fade signal in the
herd window. The format is picked on the first half only and judged on the second. Every config counts as a variant.
Writes research/stress/calls_spec.json."""
import json, math, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stress_herd as SH
import itertools

def stats(trs):
    r = np.array([t["ret"] for t in trs])
    if not len(r): return {"n": 0}
    w, l = r[r > 0], r[r <= 0]
    return {"n": int(len(r)), "win": float((r > 0).mean()), "mean": float(r.mean()), "payoff": float(w.mean() / -l.mean()) if len(w) and len(l) else None,
            "p_tp1": float(np.mean([t["tp_hits"] >= 1 for t in trs])), "p_tp2": float(np.mean([t["tp_hits"] >= 2 for t in trs])),
            "p_stop": float(np.mean([t["reason"] in ("stop", "trailing stop") for t in trs])), "p_expired": float(np.mean([t["reason"] == "time stop" for t in trs])),
            "growth": float(100 * np.prod(1 + r))}

def main():
    W = SH.World(); tm = W.L.t_mid
    rows = []
    for n, stop, (a, b) in itertools.product((1, 3), (1.5, 2.0, 3.0), ((1.0, 2.0), (1.5, 3.0), (2.0, 4.0))):
        mg = dict(n=n, gap=0.5 if n > 1 else 0.0, maker=True, stop=stop, act=99.0, trail=99.0, tps=[(a, 0.5), (b, 0.5)], be=True, risk=0.02)
        res = W.run(dict(mgt=mg, cap=1))
        allt = [t for v in res.values() for t in v]
        is_ = [t for t in allt if t["t_in"] < tm]; os_ = [t for t in allt if t["t_in"] >= tm]
        cells_os = {f"{k[0]}|{k[1]}": 100 * SH.growth([t["ret"] for t in v if t["t_in"] >= tm]) for k, v in res.items()}
        rows.append({"n_fills": n, "stop": stop, "tp1": a, "tp2": b, "is": stats(is_), "oos": stats(os_), "oos_cells": cells_os, "daily": W.daily(res).tolist(),
                     "is_lg": float(np.mean([math.log(max(1e-6, SH.growth([t["ret"] for t in v if t["t_in"] < tm]))) for v in res.values()])),
                     "oos_lg": float(np.mean([math.log(max(1e-6, x / 100)) for x in cells_os.values()])), "tpd": len(allt) / ((W.L.t_hi - W.L.t_lo) / SH.DAY) / len(res)})
        print(n, stop, a, b, round(rows[-1]["is_lg"], 3), round(rows[-1]["oos_lg"], 3), rows[-1]["oos"].get("n"), round(rows[-1]["tpd"], 2), flush=True)
    pick = max(rows, key=lambda r: r["is_lg"])
    out = {"rows": [{k: v for k, v in r.items() if k != "daily"} for r in rows], "picked_on_first_half": {k: pick[k] for k in ("n_fills", "stop", "tp1", "tp2")}, "pick_detail": {k: v for k, v in pick.items() if k != "daily"},
           "n_variants": len(rows)}
    # costs on the picked format
    P0 = dict(n=pick["n_fills"], gap=0.5 if pick["n_fills"] > 1 else 0.0, maker=True, stop=pick["stop"], act=99.0, trail=99.0, tps=[(pick["tp1"], 0.5), (pick["tp2"], 0.5)], be=True, risk=0.02)
    out["costs"] = []
    for fee, slip in ((1, 1), (2, 1), (2, 3), (3, 5)):
        res = W.run(dict(mgt=P0, cap=1, fee=fee, slip=slip)); allt = [t for v in res.values() for t in v]
        out["costs"].append({"fee": fee, "slip": slip, "oos": stats([t for t in allt if t["t_in"] >= tm]), "all": stats(allt)})
    # all trades of the picked format, for the Track Record's backtest section
    res = W.run(dict(mgt=P0, cap=1))
    out["trades"] = [{"coin": k[0], "tf": k[1], "t_in": t["t_in"], "t_out": t["t_out"], "side": "LONG" if t["d"] > 0 else "SHORT", "ret": t["ret"], "reason": t["reason"], "tp_hits": t["tp_hits"], "avg": t["avg"], "exit": t["exit"], "ntl": t["ntl"]} for k, v in res.items() for t in v]
    # reality check with the rest of the world (studentised), all configs counted
    import pickle
    v2 = pickle.load(open("/tmp/v2.pkl", "rb")); old = pickle.load(open("/tmp/variants.pkl", "rb"))
    cols = [v2["daily"][n] for n in v2["res"] if not v2["res"][n]["var"]["bench"]] + [old["daily"][n] for n in old["daily"]]
    D0 = np.array(cols).T; Tn = D0.shape[0]
    D = np.array(cols + [np.array(r["daily"])[:Tn] for r in rows]).T
    out["reality"] = {"n_after": D.shape[1], "studentised_p": SH.rc_student(D), "p_raw": SH.S.reality_check(D)}
    (HERE / "calls_spec.json").write_text(json.dumps(SH.clean(out), indent=1))
    print("pick", out["picked_on_first_half"], out["pick_detail"]["oos"], out["reality"], out["costs"][-1]["oos"].get("growth"))

if __name__ == "__main__":
    main()
