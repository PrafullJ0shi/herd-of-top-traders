"""Profitability, consistency and per-wallet PnL of screened Hyperliquid wallets.

Public data only: the leaderboard windows (week / month / all-time), the 30-day
Hydromancer fill files (realised PnL after the fee column; funding is not in that
file), the fastscan verdict, and the already-published persistence checks.

Writes data/profitability_study.json, data/trader_pnl.json,
docs/profitability-study.md, and copies the first two into site/data/.

Run: .venv/bin/python -m research.profitability_study
"""
from __future__ import annotations
import json, math, sqlite3, time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import duckdb

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
HF = ROOT / "data/hf"
IST = timezone(timedelta(hours=5, minutes=30))
LB_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
CORES = ("HYPE", "SOL")
# Preregistered (locked before the copy test below is scored): first 15 days of the
# local fill window form the pick set; the next 15 days are the out-of-sample test.
# A "top-consistency" wallet is real_human, net after fees > 0 on A, green-day share
# on A at least 0.55, and active at least 5 days on A. The copy test is the equal-weight
# sign of their HYPE/SOL position at each 1h close versus the next hour's close-to-close
# return, costs ignored in this directional check (a follow-up with the live-call cost
# model is required before any paper rule). Pass: OOS green-hour share > 0.52, at least
# 80 hours, and a one-sided permutation p < 0.05 versus randomly signed hours.
SPLIT_A_END = "2026-11-02"
WINDOW_END = "2026-11-17"
WINDOW_START = "2026-10-19"
WEEK_START = "2026-11-11"


def ist_now():
    return datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)")


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def pct(xs, p):
    if not xs:
        return None
    ys = sorted(xs)
    i = min(len(ys) - 1, max(0, int(round((p / 100) * (len(ys) - 1)))))
    return ys[i]


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def share_pos(xs):
    return sum(1 for x in xs if x is not None and x > 0) / len(xs) if xs else None


def max_dd(series):
    """Max drawdown of a cumulative PnL path (fraction of the running peak, or 0 if peak is 0)."""
    peak = 0.0
    cur = 0.0
    dd = 0.0
    for x in series:
        cur += x
        if cur > peak:
            peak = cur
        if peak > 0:
            dd = min(dd, (cur - peak) / peak)
        elif cur < peak:
            dd = min(dd, cur - peak)  # dollar path if peak is 0; later we also store $
    return dd


def load_sqlite():
    c = sqlite3.connect(f"file:{U / 'fastscan.sqlite'}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    rows = {r["address"]: dict(r) for r in c.execute("select * from wallets")}
    by_status = dict(c.execute("select status, count(*) from wallets group by 1"))
    reasons_h = dict(c.execute("select coalesce(hreason,'(none)'), count(*) from wallets where status='C_fail' group by 1"))
    reasons_n = dict(c.execute("select coalesce(nreason,'(none)'), count(*) from wallets where status='C_fail' group by 1"))
    total = c.execute("select count(*) from wallets").fetchone()[0]
    return rows, by_status, reasons_h, reasons_n, total


def load_leaderboard():
    rows = httpx.get(LB_URL, timeout=90).json()["leaderboardRows"]
    out = {}
    for r in rows:
        a = (r.get("ethAddress") or "").lower()
        w = dict(r.get("windowPerformances") or [])
        out[a] = {
            "equity": fnum(r.get("accountValue")),
            "week_pnl": fnum((w.get("week") or {}).get("pnl")),
            "month_pnl": fnum((w.get("month") or {}).get("pnl")),
            "alltime_pnl": fnum((w.get("allTime") or {}).get("pnl")),
            "week_roi": fnum((w.get("week") or {}).get("roi")),
            "month_roi": fnum((w.get("month") or {}).get("roi")),
            "alltime_roi": fnum((w.get("allTime") or {}).get("roi")),
        }
    return out


def load_quality():
    p = U / "state/quality.json"
    return json.loads(p.read_text()) if p.exists() else {}


def hf_pnl(addrs):
    """7d / 30d realised PnL after fees, daily series, fill counts, from local fill files."""
    files = sorted(HF.glob("fills_*.parquet"))
    if not files:
        return {}
    glob = str(HF / "fills_*.parquet")
    con = duckdb.connect()
    con.execute("create table addrs(a varchar)")
    con.executemany("insert into addrs values (?)", [(a,) for a in addrs])
    daily = con.execute(f"""
        select lower(address) a, cast(timestamp as date) d,
               sum(coalesce(cast(realized_pnl as double),0) - coalesce(cast(fee as double),0)) net,
               sum(coalesce(cast(realized_pnl as double),0)) gross,
               sum(coalesce(cast(fee as double),0)) fees,
               count(*) fills,
               sum(coalesce(is_liquidation, false)::int) liqs
        from read_parquet('{glob}')
        where lower(address) in (select a from addrs)
        group by 1, 2
        order by 1, 2
    """).fetchall()
    by = defaultdict(list)
    for a, d, net, gross, fees, fills, liqs in daily:
        by[a].append({"d": str(d), "net": net or 0, "gross": gross or 0, "fees": fees or 0,
                       "fills": int(fills or 0), "liqs": int(liqs or 0)})
    out = {}
    for a, rows in by.items():
        rows = sorted(rows, key=lambda r: r["d"])
        net30 = sum(r["net"] for r in rows)
        gross30 = sum(r["gross"] for r in rows)
        fees30 = sum(r["fees"] for r in rows)
        fills30 = sum(r["fills"] for r in rows)
        liq30 = sum(r["liqs"] for r in rows)
        week = [r for r in rows if r["d"] >= WEEK_START]
        a_half = [r for r in rows if r["d"] <= SPLIT_A_END]
        b_half = [r for r in rows if r["d"] > SPLIT_A_END]
        series = [r["net"] for r in rows]
        cum, peak, dd_usd, dd_frac = 0.0, 0.0, 0.0, 0.0
        for x in series:
            cum += x
            if cum > peak:
                peak = cum
            drop = cum - peak
            if drop < dd_usd:
                dd_usd = drop
            if peak > 0:
                dd_frac = min(dd_frac, drop / peak)
        def half(rs):
            if not rs:
                return {"days": 0, "net": None, "green": None, "fills": 0}
            nets = [r["net"] for r in rs]
            return {"days": len(rs), "net": sum(nets), "green": sum(1 for x in nets if x > 0) / len(nets), "fills": sum(r["fills"] for r in rs)}
        green = sum(1 for r in rows if r["net"] > 0) / len(rows) if rows else None
        out[a] = {
            "days": len(rows), "net_30d_after_fees": net30, "gross_30d": gross30, "fees_30d": fees30,
            "fills_30d": fills30, "liqs_30d": liq30, "green_day_share": green,
            "net_7d_after_fees": sum(r["net"] for r in week) if week else None,
            "fills_7d": sum(r["fills"] for r in week),
            "max_dd_usd": dd_usd, "max_dd_from_peak": dd_frac,
            "half_a": half(a_half), "half_b": half(b_half),
            "positive_both_halves": (half(a_half)["net"] or 0) > 0 and (half(b_half)["net"] or 0) > 0,
        }
    return out


def early_right(addrs):
    """Count times a wallet was already positioned with a big HYPE/SOL 1h move at the open of that hour.
    'Early' means the position existed at the bar open (opened in a previous hour), not a fill inside the bar.
    Repeated early-and-right is a style tag only. It is not an insider label and is not a trading rule.
    """
    cache = ROOT / "data/fastbt_cache/market.json"
    if not cache.exists():
        return {}
    m = json.loads(cache.read_text())
    # build 1h bars from 15m
    bars = {}
    for coin in CORES:
        if coin not in m:
            continue
        c15 = m[coin]["c15"]
        by = defaultdict(list)
        for x in c15:
            by[(x["t"] // 3_600_000) * 3_600_000].append(x)
        out = []
        for t in sorted(by):
            xs = by[t]
            o, h, l, c = xs[0]["o"], max(x["h"] for x in xs), min(x["l"] for x in xs), xs[-1]["c"]
            ret = (c / o - 1) if o else 0
            out.append({"t": t, "o": o, "c": c, "ret": ret})
        bars[coin] = out
    # big move: |1h ret| >= 3%
    events = []
    for coin, arr in bars.items():
        for b in arr:
            if abs(b["ret"]) >= 0.03 and WINDOW_START <= datetime.fromtimestamp(b["t"] / 1000, timezone.utc).strftime("%Y-%m-%d") <= WINDOW_END:
                events.append((coin, b["t"], 1 if b["ret"] > 0 else -1, b["ret"]))
    if not events:
        return {}
    # fills for these wallets, HYPE/SOL only
    glob = str(HF / "fills_*.parquet")
    con = duckdb.connect()
    con.execute("create table addrs(a varchar)")
    con.executemany("insert into addrs values (?)", [(a,) for a in addrs])
    fills = con.execute(f"""
        select lower(address) a, coin, epoch_ms(timestamp) t,
               cast(start_position as double) + case when lower(side) in ('b','buy') then 1 else -1 end * cast(size as double) as pos_after
        from read_parquet('{glob}')
        where lower(address) in (select a from addrs) and coin in ('HYPE','SOL')
        order by 1, 2, 3
    """).fetchall()
    pos = defaultdict(lambda: defaultdict(list))  # a -> coin -> [(t, pos)]
    for a, coin, t, p in fills:
        pos[a][coin].append((t, p))
    def pos_at(series, t):
        # last fill strictly before t
        lo, hi, ans = 0, len(series), 0.0
        found = False
        while lo < hi:
            mid = (lo + hi) // 2
            if series[mid][0] < t:
                found = True
                ans = series[mid][1]
                lo = mid + 1
            else:
                hi = mid
        return ans if found else 0.0
    out = {}
    for a in addrs:
        right = early = wrong = 0
        for coin, t, direction, ret in events:
            s = pos[a].get(coin)
            if not s:
                continue
            p = pos_at(s, t)
            if p == 0:
                continue
            early += 1
            if (p > 0 and direction > 0) or (p < 0 and direction < 0):
                right += 1
            else:
                wrong += 1
        if early == 0:
            continue
        acc = right / early
        out[a] = {"big_moves_positioned_before": early, "early_right": right, "early_wrong": wrong,
                  "early_right_share": acc, "tag": bool(early >= 3 and acc >= 0.7)}
    return out


def prof_row(vals):
    xs = [v for v in vals if v is not None]
    return {"n": len(xs), "n_positive": sum(1 for v in xs if v > 0), "share_positive": share_pos(xs),
            "median": pct(xs, 50), "mean": mean(xs)}


def main():
    print("loading sqlite + leaderboard", flush=True)
    wallets, by_status, reasons_h, reasons_n, total = load_sqlite()
    lb = load_leaderboard()
    q = load_quality()
    profiles = {}
    pf = ROOT / "data/wallet_profiles.json"
    if pf.exists():
        profiles = {w["address"]: w for w in json.loads(pf.read_text()).get("wallets", [])}
    members = [a for a, r in wallets.items() if r.get("status") in ("real_human", "probable")]
    print("hf pnl for", len(members), "filtered wallets", flush=True)
    pnl = hf_pnl(members)
    print("early-right", flush=True)
    early = early_right(members)

    # funnel
    funnel = {
        "universe": total,
        "by_status": by_status,
        "real_human": by_status.get("real_human", 0),
        "probable": by_status.get("probable", 0),
        "passed_scored_or_strict": by_status.get("real_human", 0) + by_status.get("probable", 0),
        "share_strict": by_status.get("real_human", 0) / total if total else None,
        "share_scored_or_strict": (by_status.get("real_human", 0) + by_status.get("probable", 0)) / total if total else None,
        "c_fail_hreason": reasons_h,
        "c_fail_nreason": reasons_n,
        "labels": {
            "hf_screened": "rejected by the bulk fill-file screen (wash / market-maker economics / scheduled bot, or not a candidate)",
            "lb_basic_fail": "on the leaderboard, failed the basic month screen (equity or month PnL)",
            "A_tiny": "account value under the $2,000 floor",
            "av_dormant": "seen in a daily account-value file, no perp fills in the 19 Oct–17 Nov window",
            "B_fail": "failed the month-profit screen at stage B",
            "B_pass": "waiting for the fill-level (stage C) check",
            "C_fail": "reached fill-level checks and failed them",
            "probable": "passed the scored human model, not the strict check",
            "real_human": "passed the strict human checks",
            "new": "queued, not yet screened",
        },
    }

    def window_table(select_addrs, label):
        week, month, alltime = [], [], []
        for a in select_addrs:
            row = lb.get(a) or {}
            week.append(row.get("week_pnl"))
            month.append(row.get("month_pnl"))
            alltime.append(row.get("alltime_pnl"))
        # after fees (only wallets in the fill files)
        net7, net30 = [], []
        for a in select_addrs:
            if a in pnl:
                if pnl[a]["net_7d_after_fees"] is not None:
                    net7.append(pnl[a]["net_7d_after_fees"])
                net30.append(pnl[a]["net_30d_after_fees"])
        return {"label": label, "n": len(select_addrs),
                "leaderboard_week": prof_row(week), "leaderboard_month": prof_row(month),
                "leaderboard_alltime": prof_row(alltime),
                "fills_7d_after_fees": prof_row(net7), "fills_30d_after_fees": prof_row(net30)}

    all_lb = list(lb)
    screened = [a for a, r in wallets.items() if r.get("status") in
                ("C_fail", "probable", "real_human", "B_pass", "B_fail")]
    real = [a for a, r in wallets.items() if r.get("status") == "real_human"]
    prob = [a for a, r in wallets.items() if r.get("status") == "probable"]
    groups = {
        "all_leaderboard": window_table(all_lb, "every wallet on the public leaderboard"),
        "reached_fill_or_month_screen": window_table(screened, "wallets that reached stage B or C"),
        "real_human": window_table(real, "strict real-human wallets"),
        "probable": window_table(prob, "probable wallets"),
        "real_or_probable": window_table(real + prob, "strict or probable"),
    }

    # winners vs losers among wallets with a month window on the leaderboard
    def style_bucket(addrs, label):
        fpd, maker, wr, pf, eq, sleep, hold, lev, mkr_entry = [], [], [], [], [], [], [], [], []
        for a in addrs:
            s = (q.get(a) or {}).get("stats") or {}
            h = (q.get(a) or {}).get("human") or {}
            if s.get("fills_per_day") is not None:
                fpd.append(s["fills_per_day"])
            if (q.get(a) or {}).get("maker") is not None:
                maker.append(q[a]["maker"])
            if s.get("win_rate") is not None:
                wr.append(s["win_rate"])
            if s.get("pf") is not None and math.isfinite(s["pf"]):
                pf.append(s["pf"])
            if wallets[a].get("equity"):
                eq.append(wallets[a]["equity"])
            if h.get("sleep_run_h") is not None:
                sleep.append(h["sleep_run_h"])
            pr = profiles.get(a) or {}
            if pr.get("median_hold_hours") is not None:
                hold.append(pr["median_hold_hours"])
            if pr.get("median_lev") is not None:
                lev.append(pr["median_lev"])
        return {"label": label, "n": len(addrs), "median_fills_per_day": pct(fpd, 50),
                "median_maker_share": pct(maker, 50), "median_window_win_rate": pct(wr, 50),
                "median_profit_factor": pct(pf, 50), "median_equity": pct(eq, 50),
                "median_sleep_run_hours": pct(sleep, 50), "median_hold_hours": pct(hold, 50),
                "median_leverage": pct(lev, 50)}

    month_green = [a for a in lb if (lb[a].get("month_pnl") or 0) > 0 and a in q]
    month_red = [a for a in lb if (lb[a].get("month_pnl") or 0) <= 0 and a in q]
    style = {
        "month_green_with_fills": style_bucket(month_green, "leaderboard month PnL > 0 and fills on record"),
        "month_red_with_fills": style_bucket(month_red, "leaderboard month PnL ≤ 0 and fills on record"),
        "real_human": style_bucket(real, "strict real-human"),
        "probable": style_bucket(prob, "probable"),
    }

    # per-wallet table for filtered traders
    rows_out = []
    for a in members:
        r = wallets[a]
        L = lb.get(a) or {}
        P = pnl.get(a) or {}
        Qs = (q.get(a) or {}).get("stats") or {}
        E = early.get(a) or {}
        pr = profiles.get(a) or {}
        half_ok = P.get("positive_both_halves")
        green = P.get("green_day_share")
        net30 = P.get("net_30d_after_fees")
        high_hit = (green is not None and green >= 0.55) or (Qs.get("win_rate") is not None and Qs["win_rate"] >= 0.55)
        consistent = bool(half_ok) or (
            (L.get("week_pnl") or 0) > 0 and (L.get("month_pnl") or 0) > 0 and (L.get("alltime_pnl") or 0) > 0
        )
        profitable = (net30 is not None and net30 > 0) or (L.get("month_pnl") or 0) > 0
        tags = []
        if r.get("status") == "real_human":
            tags.append("verified")
        else:
            tags.append("probable")
        if high_hit:
            tags.append("high_hit_rate")
        if consistent:
            tags.append("consistent")
        if E.get("tag"):
            tags.append("early_and_consistently_right")
        if profitable and high_hit and consistent and r.get("status") == "real_human":
            tags.append("top_consistency_candidate")
        # consistency score for ranking (descriptive, not a live weight)
        score = 0.0
        if green is not None:
            score += green
        if half_ok:
            score += 0.3
        if E.get("tag"):
            score += 0.2
        if (L.get("alltime_pnl") or 0) > 0:
            score += 0.1
        rows_out.append({
            "a": f"{a[:6]}…{a[-4:]}",
            "address": a,
            "tier": "verified" if r.get("status") == "real_human" else "probable",
            "equity": r.get("equity"),
            "pnl_7d_lb": L.get("week_pnl"),
            "pnl_30d_lb": L.get("month_pnl"),
            "pnl_alltime_lb": L.get("alltime_pnl"),
            "roi_30d_lb": L.get("month_roi"),
            "pnl_7d_after_fees": P.get("net_7d_after_fees"),
            "pnl_30d_after_fees": net30,
            "fees_30d": P.get("fees_30d"),
            "win_rate": Qs.get("win_rate") if Qs.get("win_rate") is not None else pr.get("n_trips") and None,
            "trip_win_rate": None,
            "max_dd_usd": P.get("max_dd_usd") if P else Qs.get("dd"),
            "max_dd_from_peak": P.get("max_dd_from_peak"),
            "fills_30d": P.get("fills_30d") or Qs.get("n_fills"),
            "fills_7d": P.get("fills_7d"),
            "green_day_share": green,
            "positive_both_halves": half_ok,
            "early_right": E,
            "trades_hype_sol": pr.get("trades_hype_sol"),
            "median_hold_hours": pr.get("median_hold_hours"),
            "maker_share": (q.get(a) or {}).get("maker"),
            "tags": tags,
            "score": round(score, 4),
        })
    # attach trip win rate from profiles if present in group only — skip
    rows_out.sort(key=lambda x: (-("top_consistency_candidate" in x["tags"]), -x["score"], -(x["pnl_30d_after_fees"] or x["pnl_30d_lb"] or 0)))
    top = [ {k: v for k, v in r.items() if k != "address"} for r in rows_out[:30] ]
    n_top_cand = sum(1 for r in rows_out if "top_consistency_candidate" in r["tags"])
    n_early = sum(1 for r in rows_out if "early_and_consistently_right" in r["tags"])

    # persistence files already computed
    recheck = json.loads((U / "recheck.json").read_text()) if (U / "recheck.json").exists() else {}
    hfpers = json.loads((U / "hf_persistence.json").read_text()) if (U / "hf_persistence.json").exists() else {}

    # OOS directional copy of top-consistency candidates picked on half A
    oos = consistency_oos(real, pnl)
    oos_costed = consistency_oos_costed(real, pnl)
    persist_halves = {
        "n_with_both_halves": sum(1 for a in real if pnl.get(a) and pnl[a]["half_a"]["days"] and pnl[a]["half_b"]["days"]),
        "n_green_A": sum(1 for a in real if (pnl.get(a) or {}).get("half_a", {}).get("net") and pnl[a]["half_a"]["net"] > 0),
        "n_green_A_and_B": sum(1 for a in real if pnl.get(a) and (pnl[a]["half_a"].get("net") or 0) > 0 and (pnl[a]["half_b"].get("net") or 0) > 0),
    }
    if persist_halves["n_green_A"]:
        persist_halves["share_of_A_winners_also_green_B"] = persist_halves["n_green_A_and_B"] / persist_halves["n_green_A"]

    out = {
        "updated_ist": ist_now(),
        "updated_unix": time.time(),
        "window_fills": f"{WINDOW_START} to {WINDOW_END}",
        "window_7d_fills": f"{WEEK_START} to {WINDOW_END}",
        "note": "Leaderboard week/month/all-time figures are Hyperliquid's published perp-window PnL (fees and funding as Hyperliquid accounts them). Fill-file figures are realised PnL minus the fee column on the public 19 Oct–17 Nov files; funding is not in that file. Limit-order use is never a reject. The early-and-consistently-right tag means the wallet was already positioned with several large HYPE or SOL hours before those hours opened, and was right on at least 70% of those hours; it is not an insider label and it is not a trading rule. No edge is claimed unless a preregistered out-of-sample test passes.",
        "funnel": funnel,
        "profitability": groups,
        "style_winners_vs_losers": style,
        "persistence": {
            "fill_window_halves_real_human": persist_halves,
            "recheck_18_nov_onward": recheck,
            "hf_persistence_15d_split": {
                "window_A": hfpers.get("window_A"), "window_B": hfpers.get("window_B"),
                "anyone": hfpers.get("anyone"), "picked_on_A_rules": hfpers.get("picked_on_A_rules"),
                "spearman": hfpers.get("spearman_t_A_vs_t_B"),
            } if hfpers else {},
        },
        "early_and_consistently_right": {
            "definition": "Already positioned in HYPE or SOL at the open of a 1-hour bar that then moved at least 3%, on at least 3 such hours, and right on at least 70% of them. Position is taken from the last fill before the bar, so a fill inside the bar does not count as early.",
            "n_tagged": n_early,
            "n_checked": len(early),
        },
        "top_consistency_candidates": n_top_cand,
        "oos_copy_test": oos,
        "oos_copy_test_costed": oos_costed,
        "counts_filtered": {"verified": len(real), "probable": len(prob)},
    }
    slim_wallets = [{k: v for k, v in r.items() if k != "address"} for r in rows_out]
    pnl_out = {"updated_ist": out["updated_ist"], "note": out["note"], "n": len(slim_wallets),
               "top": top, "wallets": slim_wallets}
    (ROOT / "data/profitability_study.json").write_text(json.dumps(out, indent=1, default=str))
    (ROOT / "data/trader_pnl.json").write_text(json.dumps(pnl_out, indent=1, default=str))
    for name in ("profitability_study.json", "trader_pnl.json"):
        (ROOT / "site/data" / name).write_text((ROOT / "data" / name).read_text())
    write_doc(out, pnl_out)
    print("wrote study", "top_cand", n_top_cand, "early", n_early, "oos", oos.get("passed") if oos else None, "costed", (oos_costed or {}).get("verdict"), flush=True)


def consistency_oos(real, pnl):
    """Directional hour-follow test, preregistered at the top of this file. Costs not charged here."""
    import numpy as np
    picked = [a for a in real
              if pnl.get(a) and (pnl[a]["half_a"].get("net") or 0) > 0
              and (pnl[a]["half_a"].get("green") or 0) >= 0.55
              and pnl[a]["half_a"].get("days", 0) >= 5]
    cache = ROOT / "data/fastbt_cache/market.json"
    fresh = ROOT / "data/fastbt_cache/fresh.json"
    posp = list((ROOT / "data/fastbt_cache").glob("pos_*.parquet"))
    if not cache.exists() or not picked:
        return {"picked": len(picked), "skipped": "missing market cache or no wallets met the A-window rule", "passed": False}
    # Use official next-hour close-to-close on HYPE and SOL; need a position matrix.
    # Prefer the existing pos parquet + fresh if the wallet is in it; otherwise skip the wallet.
    try:
        import pandas as pd
        pos = pd.read_parquet(posp[0]) if posp else None
    except Exception:
        pos = None
    m = json.loads(cache.read_text())
    # 1h closes
    hours = {}
    for coin in CORES:
        c15 = m[coin]["c15"]
        by = defaultdict(list)
        for x in c15:
            by[(x["t"] // 3_600_000) * 3_600_000].append(x)
        hours[coin] = {t: xs[-1]["c"] for t, xs in by.items()}
    # OOS hours: 3 Nov 00:00 to 17 Nov 23:00 UTC
    t0 = int(datetime(2026, 11, 3, tzinfo=timezone.utc).timestamp() * 1000)
    t1 = int(datetime(2026, 11, 18, tzinfo=timezone.utc).timestamp() * 1000)
    # position at hour t from fills in pos parquet (pos_after at last t < hour)
    if pos is None:
        return {"picked": len(picked), "skipped": "no position parquet", "passed": False}
    pos["address"] = pos["address"].str.lower()
    have = set(pos["address"])
    used = [a for a in picked if a in have]
    rets = []  # list of mean-signed returns per hour across coins
    records = []
    for coin in CORES:
        g = pos[pos.coin == coin]
        ts = np.array(sorted(t for t in hours[coin] if t0 <= t < t1), dtype=np.int64)
        if len(ts) < 3:
            continue
        px = np.array([hours[coin][t] for t in ts])
        ret = px[1:] / px[:-1] - 1
        # wallet positions at each ts[i] (start of hour i, applies to ret[i] which is that hour)
        mat = np.zeros((len(used), len(ts) - 1))
        for i, a in enumerate(used):
            x = g[g.address == a]
            if x.empty:
                continue
            tarr = x["t"].to_numpy()
            varr = x["pos_after"].to_numpy()
            j = np.searchsorted(tarr, ts[:-1], side="right") - 1
            mat[i] = np.where(j >= 0, varr[np.maximum(j, 0)], 0.0)
        sign = np.sign(mat)
        voters = (sign != 0).sum(0)
        lean = np.where(voters >= 3, np.sign(sign.sum(0)), 0)
        hour_ret = lean * ret
        for k, t in enumerate(ts[:-1]):
            if lean[k] != 0:
                records.append(hour_ret[k])
    if len(records) < 80:
        return {"picked_on_A": len(picked), "used_with_positions": len(used),
                "oos_hours": len(records), "skipped": "fewer than 80 OOS hours with a vote", "passed": False,
                "rule": "preregistered in research/profitability_study.py"}
    rec = np.array(records)
    green = float((rec > 0).mean())
    mean_r = float(rec.mean())
    # permutation: flip signs
    rng = np.random.default_rng(20261130)
    beats = 0
    N = 1000
    for _ in range(N):
        flip = rng.choice(np.array([-1.0, 1.0]), size=len(rec))
        if (rec * flip).mean() >= mean_r:
            beats += 1
    p = (beats + 1) / (N + 1)
    passed = bool(green > 0.52 and len(rec) >= 80 and p < 0.05 and mean_r > 0)
    return {"picked_on_A": len(picked), "used_with_positions": len(used), "oos_hours": len(rec),
            "green_hour_share": round(green, 4), "mean_hour_return": mean_r,
            "permutation_p": round(p, 4), "passed": passed,
            "rule": "Pass only if OOS green-hour share > 0.52, at least 80 hours, mean return > 0, and permutation p < 0.05. Costs not charged. Not a paper rule if it fails.",
            "window": "pick 19 Oct–2 Nov 2026; test 3–17 Nov 2026, HYPE and SOL 1h close-to-close, equal-weight vote of picked wallets with a position (min 3)."}



def consistency_oos_costed(real, pnl):
    """Follow-up required by the prereg: same A-window pick set, live-call execution and costs, one call per coin per UTC day.

    This does not replace the directional test. A paper rule still needs the directional test to pass first.
    """
    try:
        from research.fastbt import (
            CACHE, COINS, DAY, M15, build_positions, daily_series, hf_days, iso,
            load_market, position_matrix, reality_check, simulate, summarize, ts,
        )
        import numpy as np
        import pandas as pd
    except Exception as e:
        return {"skipped": f"fastbt import failed: {e}", "passed": False}
    picked = [a for a in real
              if pnl.get(a) and (pnl[a]["half_a"].get("net") or 0) > 0
              and (pnl[a]["half_a"].get("green") or 0) >= 0.55
              and pnl[a]["half_a"].get("days", 0) >= 5]
    if not picked:
        return {"picked_on_A": 0, "skipped": "no wallets met the A-window rule", "passed": False}
    days = hf_days()
    if not days:
        return {"picked_on_A": len(picked), "skipped": "no public fill days", "passed": False}
    M = load_market()
    hf_end = ts(days[-1]) + DAY
    hf_start = ts(days[0])
    pos = build_positions(sorted(picked))
    fresh = json.loads((CACHE / "fresh.json").read_text()) if (CACHE / "fresh.json").exists() else {}
    t_all = {c: np.array([x["t"] for x in M[c]["c15"]], np.int64) for c in COINS}
    end_ms = min(int(t[-1]) for t in t_all.values()) + M15
    GRID = np.arange(hf_start, end_ms + M15, M15, dtype=np.int64)
    segs = {
        "OOS": (ts("2026-11-03"), min(hf_end, end_ms + M15)),
        "FRESH": (max(hf_end, ts("2026-11-03")), end_ms + M15),
    }
    results, trades = {}, {}
    for c in COINS:
        T = t_all[c] + M15
        px = np.interp(GRID, T, np.array([x["c"] for x in M[c]["c15"]]))
        mat = position_matrix(sorted(picked), c, GRID, pos, fresh, hf_end, px)
        idx = np.searchsorted(GRID, T)
        ok = (idx < len(GRID)) & (GRID[np.minimum(idx, len(GRID) - 1)] == T)
        mT = np.full((mat.shape[0], len(T)), np.nan)
        mT[:, ok] = mat[:, idx[ok]]
        nv = ((mT != 0) & ~np.isnan(mT)).sum(0)
        nl = (mT > 0).sum(0)
        p = np.where(nv > 0, nl / np.maximum(nv, 1), np.nan)
        hs = np.where(p >= 0.7, 1, np.where(p <= 0.3, -1, 0))
        for sname, (a0, a1) in segs.items():
            if a1 <= a0:
                continue
            d = np.where((T >= a0) & (T < a1) & (nv >= 3) & (hs != 0), hs, 0)
            cand = np.nonzero(d != 0)[0]
            if len(cand):
                order = np.argsort(cand)
                cand = cand[order]
                keep = np.unique(T[cand] // DAY, return_index=True)[1]
                sg = pd.DataFrame({"i": cand[keep], "d": d[cand[keep]].astype(float), "p": p[cand[keep]], "nv": nv[cand[keep]]})
            else:
                sg = pd.DataFrame(columns=["i", "d", "p", "nv"])
            tr = simulate(c, M, sg, costs=True)
            trades[c, sname] = tr
            results.setdefault(sname, []).append(summarize(tr))
    out_res, daily = {}, {}
    rc = {}
    for sname, (a0, a1) in segs.items():
        if a1 <= a0:
            continue
        parts = [trades[c, sname] for c in COINS if (c, sname) in trades]
        tr = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
        summ = summarize(tr)
        out_res[sname] = summ
        d0, d1 = a0 // DAY, (a1 - 1) // DAY
        dd = np.arange(d0, d1 + 1)
        daily[sname] = daily_series(tr, dd)
    for sname, series in daily.items():
        S = series.reshape(-1, 1)
        r = reality_check(S)
        r.pop("best", None)
        rc[sname] = r
    # follow-up cannot pass if FRESH has <15 fills or mean <= 0 or RC p >= 0.05
    fr = out_res.get("FRESH") or {}
    passed = bool((fr.get("filled") or 0) >= 15 and (fr.get("mean_usd") or 0) > 0 and (rc.get("FRESH") or {}).get("p") is not None and rc["FRESH"]["p"] < 0.05)
    def _row(s):
        r = out_res.get(s) or {}
        return f"{s} {r.get('filled') or 0} fills, mean ${r.get('mean_usd')} total ${r.get('total_usd')}"
    summary = (
        f"Costed follow-up (same pick set, live-call costs): {', '.join(_row(s) for s in out_res)}. "
        f"FRESH reality-check p = {(rc.get('FRESH') or {}).get('p')}. "
        + ("This follow-up does not pass, so no paper rule is added." if not passed else "This follow-up would pass on FRESH; the directional test must also pass and the sample is still small.")
    )
    return {
        "picked_on_A": len(picked),
        "results": out_res,
        "reality_check": rc,
        "passed": passed,
        "verdict": "passed follow-up" if passed else "failed follow-up",
        "summary": summary,
        "note": "Same wallets as the directional test. Execution matches research/fastbt.py (costs on). Not a substitute for the preregistered directional pass rule.",
    }


def fmt_pct(x, nd=1):
    return "n/a" if x is None else f"{100*x:.{nd}f}%"


def fmt_usd(x):
    if x is None:
        return "n/a"
    sign = "-" if x < 0 else ""
    ax = abs(x)
    if ax >= 1e6:
        return f"{sign}${ax/1e6:.2f}M"
    if ax >= 1e3:
        return f"{sign}${ax/1e3:.1f}k"
    return f"{sign}${ax:.0f}"


def write_doc(out, pnl_out):
    f = out["funnel"]
    lines = [
        "# Profitability study",
        "",
        f"Updated {out['updated_ist']}. Fill window: {out['window_fills']}. 7-day fill slice: {out['window_7d_fills']}.",
        "",
        out["note"],
        "",
        "## The funnel: why so few wallets pass",
        "",
        f"The scan covers **{f['universe']:,}** addresses. **{f['real_human']}** pass the strict human checks "
        f"({fmt_pct(f['share_strict'], 2)} of the universe). **{f['passed_scored_or_strict']}** pass the strict or scored model "
        f"({fmt_pct(f['share_scored_or_strict'], 2)}). That is well under 1%. The checks are not loosened to raise the count.",
        "",
        "| Status | Wallets | What it means |",
        "|---|---:|---|",
    ]
    order = ["new", "hf_screened", "av_dormant", "A_tiny", "lb_basic_fail", "B_fail", "B_pass", "C_fail", "probable", "real_human"]
    for k in order:
        n = f["by_status"].get(k)
        if n:
            lines.append(f"| {k} | {n:,} | {f['labels'].get(k, '')} |")
    for k, n in sorted(f["by_status"].items(), key=lambda kv: -kv[1]):
        if k not in order:
            lines.append(f"| {k} | {n:,} | {f['labels'].get(k, '')} |")
    lines += [
        "",
        "Among wallets that reached stage C and failed, the strict-check reasons were:",
        "",
        "| Reason | C_fail wallets |",
        "|---|---:|",
    ]
    for k, n in sorted(f["c_fail_hreason"].items(), key=lambda kv: -kv[1]):
        lines.append(f"| {k} | {n:,} |")
    lines += ["", "The scored-model reasons on the same failures:", ""]
    lines += ["| Reason | C_fail wallets |", "|---|---:|"]
    for k, n in sorted(f["c_fail_nreason"].items(), key=lambda kv: -kv[1]):
        lines.append(f"| {k} | {n:,} |")
    lines += ["", "## How many are profitable?", "",
              "Leaderboard windows are Hyperliquid's published figures. Fill-file figures are realised PnL after the fee column, funding excluded, and only exist for wallets with fills in the public 30-day files.",
              "",
              "| Group | N | Week (board) green | Month (board) green | All-time (board) green | 7d after fees green | 30d after fees green |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for g in out["profitability"].values():
        def cell(block):
            if not block or not block.get("n"):
                return "n/a"
            return f"{fmt_pct(block['share_positive'])} of {block['n']:,} (median {fmt_usd(block['median'])})"
        lines.append(
            f"| {g['label']} | {g['n']:,} | {cell(g['leaderboard_week'])} | {cell(g['leaderboard_month'])} | "
            f"{cell(g['leaderboard_alltime'])} | {cell(g['fills_7d_after_fees'])} | {cell(g['fills_30d_after_fees'])} |"
        )
    lines += ["", "## Winners versus losers (style)", "",
              "Among wallets that have fill statistics on record. Maker share is a style fact, never a score. Hold time and leverage are only filled when the wallet is also in the profiled set.",
              "",
              "| Group | N | Median fills/day | Median maker share | Median window win rate | Median profit factor | Median equity | Median hold (h) | Median leverage |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for s in out["style_winners_vs_losers"].values():
        lines.append(
            f"| {s['label']} | {s['n']:,} | {s['median_fills_per_day'] if s['median_fills_per_day'] is not None else 'n/a':} "
            f"| {s['median_maker_share'] if s['median_maker_share'] is not None else 'n/a'} "
            f"| {fmt_pct(s['median_window_win_rate'])} | {s['median_profit_factor'] if s['median_profit_factor'] is not None else 'n/a'} "
            f"| {fmt_usd(s['median_equity'])} | {s['median_hold_hours'] if s['median_hold_hours'] is not None else 'n/a'} "
            f"| {s['median_leverage'] if s['median_leverage'] is not None else 'n/a'} |"
        )
    ph = out["persistence"]["fill_window_halves_real_human"]
    lines += ["", "## Do last period's winners stay winners?", "",
              f"On the public fill window, split at 2 Nov 2026: {ph.get('n_green_A', 0)} strict real-human wallets were green in the first half and had data in both halves; "
              f"{ph.get('n_green_A_and_B', 0)} of them were also green in the second half"
              + (f" ({fmt_pct(ph.get('share_of_A_winners_also_green_B'))})." if ph.get('share_of_A_winners_also_green_B') is not None else "."),
              ""]
    hp = out["persistence"].get("hf_persistence_15d_split") or {}
    if hp.get("anyone"):
        lines.append(
            f"A broader check on every eligible wallet in the same 15-day split (already published in `data/universe/hf_persistence.json`): "
            f"anyone {fmt_pct(hp['anyone'].get('share_green_in_B'))} green in the second half (median net {fmt_usd(hp['anyone'].get('median_net_B_usd'))}); "
            f"wallets picked on the first half's bulk rules {fmt_pct((hp.get('picked_on_A_rules') or {}).get('share_green_in_B'))} green in the second half "
            f"(median net {fmt_usd((hp.get('picked_on_A_rules') or {}).get('median_net_B_usd'))}). Both medians are still negative. Spearman rank correlation of the t-stat across halves: {hp.get('spearman'):.2f}."
        )
    rc = out["persistence"].get("recheck_18_nov_onward") or {}
    if rc.get("groups"):
        g = rc["groups"]
        pvc = rc.get("picked_vs_control") or {}
        lines.append(
            f" After the fill files end (18 Nov 2026 to the recheck run), {g.get('real_human',{}).get('positive')} of {g.get('real_human',{}).get('wallets')} verified "
            f"({fmt_pct(g.get('real_human',{}).get('share_positive'))}) and {g.get('probable',{}).get('positive')} of {g.get('probable',{}).get('wallets')} probable "
            f"({fmt_pct(g.get('probable',{}).get('share_positive'))}) were still positive on account PnL. A control of wallets that had been profitable but were rejected "
            f"was {fmt_pct(g.get('control',{}).get('share_positive'))} positive, median {fmt_pct(g.get('control',{}).get('median_return_on_equity'))} versus "
            f"{fmt_pct(g.get('real_human',{}).get('median_return_on_equity'))} for verified. Permutation p for 'picked is better' = {pvc.get('permutation_p')}. The screen finds wallets that kept making money, but not better ones than the rejected profitable ones."
        )
    er = out["early_and_consistently_right"]
    lines += ["", "## Early and consistently right", "",
              er["definition"], "",
              f"{er['n_tagged']} of {er['n_checked']} profiled wallets with a readable HYPE or SOL history meet the tag. This is a description of timing, not a claim that anyone had private information, and it is not a reason to copy them.",
              "",
              "## Copy test of the top-consistency set", ""]
    oos = out.get("oos_copy_test") or {}
    lines.append(
        f"Preregistered rule: pick verified wallets that were green in 19 Oct–2 Nov, with a green-day share of at least 55% and at least 5 active days; on 3–17 Nov, take the equal-weight HYPE/SOL 1-hour vote of those with a position (minimum 3 voters) and compare it to the next hour's close-to-close return, no costs. Pass only if the green-hour share is above 52%, there are at least 80 hours, the mean return is positive, and a 1,000-shuffle permutation p is below 0.05."
    )
    if oos.get("skipped"):
        lines.append(f" Result: not scored ({oos['skipped']}). Picked {oos.get('picked_on_A', oos.get('picked'))}.")
    else:
        lines.append(
            f" Result: **{'passed' if oos.get('passed') else 'failed'}**. Picked {oos.get('picked_on_A')} wallets, {oos.get('used_with_positions')} with a position in the cache, "
            f"{oos.get('oos_hours')} hours, green-hour share {fmt_pct(oos.get('green_hour_share'))}, mean hour return {oos.get('mean_hour_return')}, permutation p = {oos.get('permutation_p')}. "
            + ("No paper rule is added." if not oos.get("passed") else "See the pass rule; costs were not charged, so this would still need a costed replay before any live use.")
        )
    costed = out.get("oos_copy_test_costed") or {}
    if costed:
        lines.append(
            " The preregistration also requires a follow-up with the live-call cost model (one limit entry per coin per UTC day, fees, slippage and funding) before any paper rule. "
            + (costed.get("summary") or json.dumps({k: costed.get(k) for k in ("verdict","note") if k in costed}))
        )
    lines += ["", "## Top wallets by consistency score", "",
              "Addresses are shortened. The score is descriptive (green-day share, both halves green, the early-right tag, all-time board PnL positive). It is not used to size live votes.",
              "",
              "| Wallet | Tier | 7d after fees | 30d after fees | All-time (board) | Win rate | Max DD (from peak) | Fills (30d) | Tags |",
              "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in pnl_out["top"][:20]:
        lines.append(
            f"| `{r['a']}` | {r['tier']} | {fmt_usd(r.get('pnl_7d_after_fees'))} | {fmt_usd(r.get('pnl_30d_after_fees'))} | "
            f"{fmt_usd(r.get('pnl_alltime_lb'))} | {fmt_pct(r.get('win_rate'))} | {fmt_pct(r.get('max_dd_from_peak'))} | "
            f"{r.get('fills_30d') or 'n/a'} | {', '.join(r.get('tags') or [])} |"
        )
    lines += ["",
              f"Full per-wallet table ({pnl_out['n']} verified and probable wallets): `data/trader_pnl.json`. "
              f"{out['top_consistency_candidates']} wallets currently carry the top-consistency-candidate tag (verified, profitable, high hit rate, and consistent across periods).",
              "",
              "## Files",
              "",
              "- `data/profitability_study.json` and `site/data/profitability_study.json`",
              "- `data/trader_pnl.json` and `site/data/trader_pnl.json`",
              "- Source: `research/profitability_study.py`",
              ""]
    (ROOT / "docs/profitability-study.md").write_text("\n".join(str(x) for x in lines))


if __name__ == "__main__":
    main()
