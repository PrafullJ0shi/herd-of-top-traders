"""Edge research: state -> action table, feature predictiveness, EV / breakeven / Kelly / Bayes, per cohort."""
from __future__ import annotations
import json, math, sys, time, pickle
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab as LB
import panel as PN
import stats as S
E = LB.E
FEE, SLIP = E.TAKER_FEE, E.SLIP
MAKER = 0.00015
LEV = E.LEVERAGE


def cost_rt(coin, maker=False):
    return 2 * MAKER if maker else 2 * (FEE + SLIP[coin])


def cell(rows, coin, action_dir, maker=False):
    """Stats for taking `action_dir` (+1 long, -1 short) in every row."""
    if not rows:
        return None
    r = np.array([x["fwd"] for x in rows])
    net = action_dir * r - cost_rt(coin, maker)
    wins = int((net > 0).sum())
    lo, hi = S.wilson(wins, len(net))
    return {"n": len(net), "gross": float(np.mean(action_dir * r)), "net": float(net.mean()),
            "hit": wins / len(net), "hit_ci": [lo, hi], "net_equity10x": float(net.mean() * LEV),
            "ev_usd100": float(100 * net.mean() * LEV), "t": S.tstat(net),
            "q05": float(np.percentile(net, 5)), "q50": float(np.percentile(net, 50)), "q95": float(np.percentile(net, 95))}


def breakeven(rows, coin):
    """Breakeven win rate for a fixed-horizon trade in the unconditional return distribution."""
    r = np.array([x["fwd"] for x in rows])
    W = float(np.abs(r[r != 0]).mean())          # a coin-flip direction wins or loses |r| on average
    c = cost_rt(coin)
    return {"avg_move": W, "cost_rt": c, "cost_equity10x": c * LEV, "breakeven_hit": 0.5 + c / (2 * W),
            "move_over_cost": W / c}


def main():
    import analyze as AN
    t0 = time.time()
    L = LB.Lab()
    cache = Path("/tmp/lab_cache.pkl")
    if cache.exists():
        d = pickle.load(open(cache, "rb")); sc, hc, hr = d["sc"], d["hc"], d["hr"]
    else:
        sc = L.screen_table(); hc = L.herd("clean", sc); hr = L.herd("raw")
        pickle.dump({"sc": sc, "hc": hc, "hr": hr}, open(cache, "wb"))
    cohorts = {"raw": (hr, 5), "clean": (hc, 3), "roi_raw": (d["hrr"], 5), "roi_clean": (d["hrc"], 3), "real": (d["hl"], 3)}
    out = {"window": {"from_ms": L.t_lo, "to_ms": L.t_hi, "split_ms": L.t_mid, "days": L.days},
           "params": {"p_hi": PN.P_HI, "p_lo": PN.P_LO, "dp_thr": PN.DP_THR, "flip_prev": PN.FLIP_PREV, "er_n": PN.ER_N,
                      "er_trend": PN.ER_TREND, "taker_fee": FEE, "slip": SLIP, "maker_fee": MAKER, "leverage": LEV,
                      "min_cell_is": AN.MIN_CELL_IS, "min_cell_oos": AN.MIN_CELL_OOS, "bh_q": AN.BH_Q,
                      "kelly_fraction": AN.KELLY_FRACTION, "risk_cap": AN.RISK_CAP},
           "cohorts": {}}
    for cname, (herd, minv) in cohorts.items():
        res = {"min_voters": minv, "tfs": {}, "breakeven": {}, "features": {}, "logit": {}, "regime": {}}
        tabs_by_tf = {}
        for tf in PN.TFS:
            by_coin = {coin: PN.build(L, herd, coin, tf, minv) for coin in L.mk}
            res["breakeven"][tf] = AN.breakeven([r for rows in by_coin.values() for r in rows])
            res["features"][tf] = AN.feature_tests(by_coin)
            res["logit"][tf] = AN.logit_test(by_coin)
            res["regime"][tf] = AN.regime_edge(by_coin)
            tabs_by_tf[tf] = AN.state_tables(by_coin)
            res["tfs"][tf] = {"n": {c: len(r) for c, r in by_coin.items()}}
        # multiple-testing control across every table, horizon, asset and cohort-view at once
        res["multiple_testing"] = AN.apply_bh(tabs_by_tf)
        # BH across feature tests too
        for tf in PN.TFS:
            fl = res["features"][tf]
        allf = [(tf, e) for tf in PN.TFS for e in res["features"][tf] if e.get("p") is not None]
        if allf:
            rej, adj = S.bh([e["p"] for _, e in allf], AN.BH_Q)
            for (tf, e), r, a in zip(allf, rej, adj):
                e["p_bh"] = a; e["bh_sig"] = r
        allh = [(tf, e) for tf in PN.TFS for e in res["features"][tf] if e.get("p_hit") is not None]
        if allh:
            rej, adj = S.bh([e["p_hit"] for _, e in allh], AN.BH_Q)
            for (tf, e), r, a in zip(allh, rej, adj):
                e["p_hit_bh"] = a; e["hit_bh_sig"] = r
        for tf in PN.TFS:
            res["tfs"][tf]["states"] = tabs_by_tf[tf]
        out["cohorts"][cname] = res
        print(cname, res["multiple_testing"], flush=True)
    (Path(__file__).resolve().parent / "edge_states.json").write_text(json.dumps(clean(out)))
    print("done", round(time.time() - t0), "s")


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if (math.isnan(o) or math.isinf(o)) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


if __name__ == "__main__":
    main()
