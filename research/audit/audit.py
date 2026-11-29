"""Filter audit.  (1) rejection rate of every old check on known humans and known bots, (2) the same for the scored model, (3) re-run over every wallet
whose fill statistics are cached, old against new.  Writes data/audit/audit.json.   Run: .venv/bin/python -m research.audit.audit"""
import json, collections, math, time, urllib.request
from pathlib import Path
import numpy as np
from app import quality as Q
from research.audit import model as M
ROOT = Path(__file__).resolve().parents[2]
HUMANS = {"JamesWynnReal", "MachiBigBrother", "AguilaTrades", "ParallelAiRev", "izebel_eth", "Qwatio", "Qwatio (second wallet)", "pension-usdt.eth", "Anti-CZ Whale"}
BOTS = {"Wintermute", "Auros", "Cumberland", "Liquidator", "Schizo Bot", "SOLV MM", "Rage MM / Product"}
OLD_CHECKS = ["market_maker", "maker_share>0.5", "fill_rate>100", "no_sleep_gap", "regular_timing", "api_sizes", "too_few_trades", "short_record", "one_hit", "not_profitable", "cash_flow"]


def old_failures(s, maker, human, flow):
    f = []; fpd = s["fills_per_day"]; h = human or {}
    if fpd > 300.0 or (maker is not None and maker > 0.70): f.append("market_maker")            # the original rule, kept as it was so the audit can measure it
    if maker is not None and maker > 0.50: f.append("maker_share>0.5")
    if fpd > Q.HUMAN_MAX_FPD: f.append("fill_rate>100")
    if h.get("enough"):
        if h["sleep_run_h"] < Q.HUMAN_MIN_SLEEP_H: f.append("no_sleep_gap")
        if h.get("gap_cv") is not None and h["gap_cv"] < Q.HUMAN_MIN_GAP_CV: f.append("regular_timing")
        if h["size_repeat"] > Q.HUMAN_MAX_SIZE_REPEAT: f.append("api_sizes")
    if s["buckets"] < Q.LONG_MIN_TRADES: f.append("too_few_trades")
    if s["active_days"] < Q.LONG_MIN_ACTIVE_DAYS: f.append("short_record")
    if s["top_share"] is not None and s["top_share"] > Q.ONE_HIT_SHARE: f.append("one_hit")
    if s["total"] <= 0: f.append("not_profitable")
    if flow is not None and abs(flow) > Q.FLOW_RATIO: f.append("cash_flow")
    return f


def old_ok(f):  # the verdict the census used (hok): any failure rejects
    return not f


def main():
    kol = json.load(open(ROOT / "data/audit/kol_stats.json")); out = {"ground_truth": {}, "bulk": {}}
    gt = {"humans": [], "bots": []}
    for a, x in kol.items():
        if not x.get("n") or x["stats"]["n_fills"] == 0: continue
        grp = "humans" if x["handle"] in HUMANS else "bots" if x["handle"] in BOTS else None
        if grp: gt[grp].append(x)
    for grp, L in gt.items():
        # profitability and sample-size checks are not human/bot checks; judge the human-vs-bot checks separately from the profit checks
        hb = ["market_maker", "maker_share>0.5", "fill_rate>100", "no_sleep_gap", "regular_timing", "api_sizes"]
        rows = []
        for x in L:
            f = old_failures(x["stats"], x["maker"], x["human"], None); m = M.judge(x["stats"], x["maker"], x["human"])
            hp, terms = M.human_prob(x["stats"], x["maker"], x["human"])
            rows.append({"handle": x["handle"], "old_fail": f, "old_flagged_nonhuman": any(c in f for c in hb), "new_human_prob": round(hp, 3), "new_hard": m["hard"], "new_flagged_nonhuman": bool(m["hard"]) or hp < M.HUMAN_MIN, "new_pass_real_trader": m["ok"], "new_reason": m["reason"], "new_quality": m["quality"], "old_pass": old_ok(f), "fills_per_day": round(x["stats"]["fills_per_day"], 1), "maker": x["maker"]})
        out["ground_truth"][grp] = {"n": len(L), "per_check_rejection_rate": {c: round(sum(c in r["old_fail"] for r in rows) / max(len(rows), 1), 2) for c in OLD_CHECKS},
                                    "old_flagged_nonhuman": sum(r["old_flagged_nonhuman"] for r in rows), "old_pass_real_trader": sum(r["old_pass"] for r in rows), "new_pass_real_trader": sum(r["new_pass_real_trader"] for r in rows), "new_flagged_nonhuman": sum(r["new_flagged_nonhuman"] for r in rows), "rows": rows}
    # AUC of human_prob (humans vs bots)
    ph = [r["new_human_prob"] for r in out["ground_truth"]["humans"]["rows"]]; pb = [r["new_human_prob"] for r in out["ground_truth"]["bots"]["rows"]]
    out["ground_truth"]["auc_new_human_prob"] = float(np.mean([(a > b) + 0.5 * (a == b) for a in ph for b in pb]))
    # bulk re-run
    qc, pc = {}, {}
    for d in ("census_work", "census_work_extra"):
        qc.update(json.load(open(ROOT / f"data/{d}/quality.json"))); pc.update(json.load(open(ROOT / f"data/{d}/portfolio.json")))
    import sqlite3
    sq = ROOT / "data/universe/state/quality.json"
    if sq.exists():
        qc.update(json.load(open(sq)))
    con = sqlite3.connect(ROOT / "data/universe/fastscan.sqlite"); srcs = {a: (z or "").split(",") for a, z in con.execute("select address,sources from wallets")}
    for a, fl in con.execute("select address,flow from wallets where flow is not null"):
        pc.setdefault(a, {"flow": fl})
    lb = {}
    try:
        rows = json.load(urllib.request.urlopen("https://stats-data.hyperliquid.xyz/Mainnet/leaderboard", timeout=60))["leaderboardRows"]
        for r in rows:
            w = dict((k, v) for k, v in r["windowPerformances"]); m = w.get("month", {}); lb[r["ethAddress"].lower()] = (float(m.get("roi", 0)), float(m.get("pnl", 0)), float(m.get("vlm", 0)), float(r["accountValue"]), r.get("displayName"))
    except Exception as e:  # noqa: BLE001
        out["bulk"]["leaderboard_error"] = str(e)
    oldc = collections.Counter(); newc = collections.Counter(); old_pass = set(); new_pass = {}
    fails = collections.Counter()
    for a, c in qc.items():
        s = c["stats"]; fl = (pc.get(a) or {}).get("flow"); f = old_failures(s, c.get("maker"), c.get("human"), fl)
        for x in f: fails[x] += 1
        if old_ok(f): old_pass.add(a)
        oldc["pass" if old_ok(f) else (f[0])] += 1
        m = M.judge(s, c.get("maker"), c.get("human"), fl, None, (pc.get(a) or {}).get("pnl"))
        newc["pass" if m["ok"] else m["reason"]] += 1
        if m["ok"]: new_pass[a] = m
    out["bulk"].update({"wallets_with_cached_fills": len(qc), "old_pass_approx": len(old_pass), "new_pass": len(new_pass), "old_first_reason": dict(oldc), "new_reason": dict(newc), "old_failing_any_check": dict(fails),
                        "old_pass_also_new_pass": len(old_pass & set(new_pass)), "new_only": len(set(new_pass) - old_pass), "old_only": len(old_pass - set(new_pass)),
                        "note": "old pass is reproduced from cached stats without live hedge, unrealised and wash inputs, so it can differ by a few wallets from the published census"})
    mmf = [qc[a]["stats"]["fills_per_day"] for a in qc if "market_maker" in old_failures(qc[a]["stats"], qc[a].get("maker"), qc[a].get("human"), None)]
    mmo = [a for a in qc if "market_maker" in old_failures(qc[a]["stats"], qc[a].get("maker"), qc[a].get("human"), None)]
    out["bulk"]["old_market_maker_rejects"] = {"n": len(mmf), "median_fills_per_day": float(np.median(mmf)) if mmf else None, "share_below_300_fills_per_day": float(np.mean([x <= Q.MM_FILLS_PER_DAY for x in mmf])) if mmf else None, "share_below_100_fills_per_day": float(np.mean([x <= 100 for x in mmf])) if mmf else None}
    saved = (Q.MAKER_AS_REJECT, Q.MM_FILLS_PER_DAY); Q.MAKER_AS_REJECT, Q.MM_FILLS_PER_DAY = False, 1000.0; n_neutral = 0
    for a, c in qc.items():
        s_ = c["stats"]; ex_ = {"flow_ratio": (pc.get(a) or {}).get("flow"), "mtm": s_["total"]}
        vb = Q.judge(s_, c.get("maker"), None, 0, ex_, broad=True, min_trades=Q.LONG_MIN_TRADES, min_days=Q.LONG_MIN_ACTIVE_DAYS)
        n_neutral += bool(vb.ok and Q.human_reason(c.get("human"), c.get("maker"), s_["fills_per_day"]) is None)
    Q.MAKER_AS_REJECT, Q.MM_FILLS_PER_DAY = saved
    out["bulk"]["strict_checks_with_maker_neutral"] = n_neutral
    per_src = collections.defaultdict(lambda: [0, 0, 0])
    for a in qc:
        for t in set(srcs.get(a, ["unknown"])):
            per_src[t][0] += 1; per_src[t][1] += a in new_pass; per_src[t][2] += a in old_pass
    out["bulk"]["per_source_screened_new_old"] = {k: {"screened": v[0], "new_pass": v[1], "old_pass": v[2]} for k, v in sorted(per_src.items(), key=lambda kv: -kv[1][0])}
    rk = sorted(new_pass, key=lambda a: -(lb.get(a, (0,))[0]))[:20]
    out["bulk"]["top20_new_by_hl_month_roi"] = [{"a": a[:6] + "…" + a[-4:], "roi_pct": round(lb[a][0] * 100, 1) if a in lb else None, "month_pnl": round(lb[a][1]) if a in lb else None, "equity": round(lb[a][3]) if a in lb else None,
                                              "human_prob": new_pass[a]["human_prob"], "quality": new_pass[a]["quality"], "in_old": a in old_pass, "name": lb[a][4] if a in lb else None} for a in rk]
    json.dump({"ts": time.time(), **out}, open(ROOT / "data/audit/audit.json", "w"), indent=1, default=float)
    gt = out["ground_truth"]; slim = {"updated_unix": time.time(), "bulk": out["bulk"], "humans": {k: v for k, v in gt["humans"].items() if k != "rows"}, "bots": {k: v for k, v in gt["bots"].items() if k != "rows"}, "auc": gt["auc_new_human_prob"],
            "human_rows": [{k: r[k] for k in ("handle", "old_fail", "new_human_prob", "new_reason")} for r in gt["humans"]["rows"]], "bot_rows": [{k: r[k] for k in ("handle", "old_fail", "new_human_prob", "new_reason")} for r in gt["bots"]["rows"]],
            "model": {"hard_fpd": M.HARD_FPD, "human_min": M.HUMAN_MIN, "quality_min": M.QUALITY_MIN}}
    (ROOT / "site/data/audit.json").write_text(json.dumps(slim, separators=(",", ":"), default=float))
    print(json.dumps(out["ground_truth"]["humans"]["per_check_rejection_rate"]), out["ground_truth"]["humans"]["n"], out["ground_truth"]["humans"]["old_flagged_nonhuman"], out["ground_truth"]["humans"]["new_flagged_nonhuman"])
    print("bots", out["ground_truth"]["bots"]["n"], out["ground_truth"]["bots"]["old_flagged_nonhuman"], out["ground_truth"]["bots"]["new_flagged_nonhuman"], "AUC", out["ground_truth"]["auc_new_human_prob"])
    for r in out["ground_truth"]["humans"]["rows"] + out["ground_truth"]["bots"]["rows"]: print(r["handle"][:24], r["new_human_prob"], r["new_reason"], r["new_quality"], r["new_pass_real_trader"])
    print({g: (out["ground_truth"][g]["old_pass_real_trader"], out["ground_truth"][g]["new_pass_real_trader"], out["ground_truth"][g]["n"]) for g in ("humans", "bots")})
    print({k: v for k, v in out["bulk"].items() if k != "top20_new_by_hl_month_roi"})
    for r in out["bulk"]["top20_new_by_hl_month_roi"]: print(r)


if __name__ == "__main__":
    main()
