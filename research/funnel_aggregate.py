"""Aggregate funnel numbers for the site (site/data/funnel.json): counts by reason, hold times and coin mix for real vs excluded groups.

Only aggregates leave this file: no address, no short address, no per-wallet row. A group smaller than 20 wallets is not shown.
Hold time = time from a fill that opens a position from flat to the fill that brings it back to flat, per wallet and coin, in the 19 Oct to 17 Nov 2026
fill files (positions still open at the end of the window are left out). Maker or limit-order use is only counted, never used to exclude anyone.
Run:  .venv/bin/python -m research.funnel_aggregate
"""
from __future__ import annotations
import collections, datetime as dt, json, random, sqlite3, sys, time
from pathlib import Path
import duckdb, numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from research.meter_v3 import MM, FAKE, first, voters_and_counts
THIN = {"too_few_trades", "short_record", "one_hit", "low_quality", "low_human_prob"}
LOSS = {"not_profitable"}
WORDS = {"market_maker": "market-maker pace or economics", "mm_two_sided": "two-sided quoting at a high rate", "mm_tiny_edge": "very high rate with almost no edge per fill", "mm_fill_rate": "over 1,000 fills a day",
         "fill rate": "over 100 fills a day", "hedger": "offsetting or hedged positions", "scheduled_bot": "trades at fixed hours of the day", "bot_sizes": "repeated identical order sizes",
         "API-like sizes": "repeated identical order sizes", "no sleep gap": "no quiet stretch of 4 hours in the day", "wash": "large volume with almost no profit", "cash_flow": "deposits or withdrawals distort the PnL",
         "not_profitable": "not profitable in the window", "too_few_trades": "too few trades", "short_record": "too few active days", "one_hit": "profit sits in one hour of trading",
         "low_quality": "low quality score", "low_human_prob": "low chance of being a person"}
SAMPLE = 250; MIN_GROUP = 20; FILLS = str(ROOT / "data/hf/fills_*.parquet"); OUT = ROOT / "site/data/funnel.json"


def kind(r): return "market maker or hedger" if r in MM else "fake or automated" if r in FAKE else "thin record" if r in THIN else "loss" if r in LOSS else "other"


def main() -> dict:
    voters, cnt = voters_and_counts()
    c = sqlite3.connect(f"file:{ROOT}/data/universe/fastscan.sqlite?mode=ro", uri=True, timeout=60)
    feats = pd.read_parquet(ROOT / "data/universe/prio_30d_features.parquet", columns=["address", "reject"]); rej = dict(zip(feats.address, feats.reject)); has_fills = set(rej)
    status_ct = collections.Counter(); reason_ct = collections.Counter(); members = collections.defaultdict(list)
    for a, st, hr, nr in c.execute("select address,status,hreason,nreason from wallets"):
        status_ct[st] += 1
        r = first(hr) or first(nr) or ""
        if st in ("real_human", "probable"):
            g = "real" if a in voters else ("pass_mm" if r in MM or first(nr) in MM else "pass_fake")
            if a in has_fills: members[g].append(a)
            if g != "real": reason_ct[("passed then left out", r)] += 1
            continue
        b = rej.get(a); b = b if isinstance(b, str) else None
        if b and st == "hf_screened": r = b
        if st == "hf_screened" and not b: reason_ct[("failed bulk fill-file checks", "not enough profit, days or volume")] += 1; continue
        if st in ("C_fail", "B_fail", "hf_screened") and r:
            reason_ct[("failed a screen", r)] += 1
            k = kind(r)
            if a in has_fills: members[{"market maker or hedger": "fail_mm", "fake or automated": "fail_fake", "thin record": "fail_thin", "loss": "fail_loss"}.get(k, "x")].append(a)
    stages = [("Waiting in the scan queue", status_ct["new"]), ("Account too small (under $2,000)", status_ct["A_tiny"]), ("Failed bulk fill-file checks", status_ct["hf_screened"]), ("Failed the leaderboard basic screen", status_ct["lb_basic_fail"]),
              ("No trading in the 30-day window", status_ct["av_dormant"]), ("Failed a fill-level screen", status_ct["C_fail"] + status_ct["B_fail"]), ("Probable real trader", status_ct["probable"]), ("Real trader (strict)", status_ct["real_human"])]
    labels = {"real": "Real traders that vote in meter v3", "pass_mm": "Passed, then left out as market maker or hedger", "pass_fake": "Passed, then left out as fake or automated", "fail_mm": "Failed as market maker or hedger",
              "fail_fake": "Failed as fake or automated", "fail_loss": "Failed for losing money", "fail_thin": "Failed for a thin record"}
    rnd = random.Random(5); samp = {g: rnd.sample(m, min(SAMPLE, len(m))) for g, m in members.items() if g in labels and len(m) >= MIN_GROUP}
    con = duckdb.connect(); con.execute("set threads to 3"); con.execute("set memory_limit='3GB'"); con.execute("set preserve_insertion_order=false"); con.execute("set temp_directory='/tmp/duck_funnel'")
    out_groups = []
    for g, lab in labels.items():
        if g not in samp: continue
        con.register("sm", pd.DataFrame({"address": samp[g]}))
        con.execute(f"""create or replace temp table f as select f.address, f.coin, f.timestamp ts, f.trade_id tid, f.start_position::double sp, f.size::double sz, f.side, (f.size*f.price)::double notional, f.crossed
            from read_parquet('{FILLS}') f join sm s on f.address = s.address""").fetchall()
        n = len(samp[g]); nf = con.execute("select count(*) from f").fetchall()[0][0]
        mix = con.execute("select coin, sum(notional) v from f group by 1 order by 2 desc").fetchall(); tot = sum(v for _, v in mix) or 1.0
        top = [[k, round(v / tot, 4)] for k, v in mix[:7]]; top.append(["all other coins", round(1 - sum(x[1] for x in top), 4)])
        t0, t1 = con.execute("select min(ts), max(ts) from f").fetchall()[0]; days = max(1.0, (t1 - t0).total_seconds() / 86400) if nf else 1.0
        per = con.execute("select median(n) from (select count(*) n from f group by address)").fetchall()[0][0] / days
        mk = con.execute("select 1 - avg(case when crossed then 1.0 else 0.0 end) from f group by address").fetchall()
        mk = float(np.median([x[0] for x in mk])) if mk else None
        hold = con.execute("""with g as (select *, sp + case when side='buy' then sz else -sz end as after,
                 sum(case when abs(sp) < 1e-9 then 1 else 0 end) over (partition by address, coin order by ts, tid rows unbounded preceding) as trip from f),
               t as (select address, coin, trip, min(ts) a, max(ts) b, arg_max(after, ts) last_after, max(sz) szmax from g where trip > 0 group by 1,2,3)
               select quantile_cont(h, 0.25), quantile_cont(h, 0.5), quantile_cont(h, 0.75), count(*) from
                 (select epoch(b - a) / 3600.0 h from t where abs(last_after) <= 1e-6 + 0.001 * szmax)""").fetchall()[0]
        out_groups.append({"id": g, "label": lab, "wallets_in_group_with_fills": len(members[g]), "sampled": n, "closed_trips": int(hold[3]),
                           "hold_hours": {"p25": round(hold[0], 2), "median": round(hold[1], 2), "p75": round(hold[2], 2)} if hold[3] >= 50 else None,
                           "median_fills_per_day": round(float(per), 1), "median_resting_order_share": None if mk is None else round(mk, 3), "coin_mix_by_notional": top})
        print("group", g, n, nf, flush=True)
    reasons = [{"outcome": o, "reason": WORDS.get(r, r), "kind": kind(r), "wallets": n} for (o, r), n in sorted(reason_ct.items(), key=lambda kv: -kv[1])]
    res = {"updated_unix": time.time(), "updated_ist": dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %H:%M IST (UTC+5:30)"), "universe": cnt["universe"],
           "stages": [{"label": a, "wallets": b} for a, b in stages], "v3": {k: cnt[k] for k in ("passed_funnel", "passed_but_mm", "passed_but_fake", "voters")}, "reasons": reasons, "groups": out_groups,
           "window": "19 Oct to 17 Nov 2026 public fill files", "note": "Aggregates only. Hold times are for positions opened and closed inside the window. Resting-order share is shown for information; it is never a reason to exclude a wallet. Paper and untested, no edge is claimed."}
    OUT.write_text(json.dumps(res, separators=(",", ":"), allow_nan=False)); (ROOT / "data/funnel.json").write_text(json.dumps(res, indent=1)); return res


if __name__ == "__main__":
    r = main(); print(json.dumps({"stages": r["stages"], "v3": r["v3"], "n_reasons": len(r["reasons"])}, indent=1))
    for g in r["groups"]: print(g["label"], g["wallets_in_group_with_fills"], g["sampled"], g["closed_trips"], g["hold_hours"], g["median_fills_per_day"], g["median_resting_order_share"], g["coin_mix_by_notional"][:3])
