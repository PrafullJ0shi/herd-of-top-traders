"""Per-wallet strategy profiles of verified and probable traders (public fills only).

Hold time, entry style, sizing, coin mix, time of day, and close/liquidation habits
are measured from the public Hugging Face fill files and the stage-C quality cache.
Limit/maker use is never a penalty; it is reported as a style fact.

Writes data/wallet_profiles.json and docs/wallet-profiles.md.
Run: .venv/bin/python -m research.wallet_profiles
"""
from __future__ import annotations
import json, math, sqlite3, time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HF = ROOT / "data/hf"
OUT = ROOT / "data/wallet_profiles.json"
DOC = ROOT / "docs/wallet-profiles.md"
IST = timezone(timedelta(hours=5, minutes=30))
CORES = ("HYPE", "SOL")


def ist_now() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)")


def pct(xs, p):
    if not xs:
        return None
    ys = sorted(xs)
    i = min(len(ys) - 1, max(0, int(round((p / 100) * (len(ys) - 1)))))
    return ys[i]


def med(xs):
    return pct(xs, 50)


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def trips_from_fills(rows):
    """rows: list of (t_ms, coin, signed_sz, px, start, closed, is_liq, crossed)."""
    out = []
    cur = {}
    for t, coin, sz, px, start, closed, is_liq, crossed in rows:
        end = start + sz
        c = cur.get(coin)
        eps = 1e-9 * max(1.0, abs(start), abs(sz))
        notional = abs(sz) * px
        if abs(start) <= eps:
            c = {"coin": coin, "t0": t, "t1": t, "dir": 1 if sz > 0 else -1, "n": 1, "notional0": notional,
                 "max_notional": notional, "px0": px, "pnl": closed, "entries_maker": 0 if crossed else 1,
                 "entries_taker": 1 if crossed else 0, "liq": bool(is_liq)}
            cur[coin] = c
            if abs(end) <= eps:
                out.append(c); cur.pop(coin)
            continue
        if c is None:
            cur[coin] = c = {"coin": coin, "t0": None, "t1": t, "dir": 1 if start > 0 else -1, "n": 0,
                              "notional0": 0.0, "max_notional": abs(start) * px, "px0": None, "pnl": 0.0,
                              "entries_maker": 0, "entries_taker": 0, "liq": False}
        c["n"] += 1
        c["t1"] = t
        c["pnl"] += closed
        c["max_notional"] = max(c["max_notional"], abs(end) * px)
        c["liq"] = c["liq"] or bool(is_liq)
        if start * end < 0 or abs(end) <= eps:
            if c["t0"] is not None:
                out.append(c)
            cur.pop(coin)
            if start * end < 0:
                cur[coin] = {"coin": coin, "t0": t, "t1": t, "dir": 1 if end > 0 else -1, "n": 1,
                             "notional0": abs(end) * px, "max_notional": abs(end) * px, "px0": px, "pnl": 0.0,
                             "entries_maker": 0 if crossed else 1, "entries_taker": 1 if crossed else 0, "liq": bool(is_liq)}
        elif abs(start) < abs(end) - eps:
            if crossed:
                c["entries_taker"] += 1
            else:
                c["entries_maker"] += 1
    return out


def summarise_group(wallets, label):
    hold_h, notionals, makers, lev, hours, coins, pnls = [], [], [], [], [], Counter(), []
    n_liq = 0
    n_trips = 0
    core_share = []
    for w in wallets:
        for t in w.get("trips") or []:
            n_trips += 1
            if t.get("t0") and t.get("t1") and t["t1"] >= t["t0"]:
                hold_h.append((t["t1"] - t["t0"]) / 3_600_000)
            if t.get("notional0"):
                notionals.append(t["notional0"])
            m, tk = t.get("entries_maker", 0), t.get("entries_taker", 0)
            if m + tk:
                makers.append(m / (m + tk))
            if t.get("liq"):
                n_liq += 1
            coins[t["coin"]] += 1
            if t.get("pnl") is not None:
                pnls.append(t["pnl"])
        for h, n in (w.get("hour_fills") or {}).items():
            hours.extend([int(h)] * n)
        if w.get("core_notional_share") is not None:
            core_share.append(w["core_notional_share"])
        if w.get("median_lev") is not None:
            lev.append(w["median_lev"])
    win = sum(1 for x in pnls if x > 0)
    return {
        "label": label,
        "wallets": len(wallets),
        "trips": n_trips,
        "liquidated_trips": n_liq,
        "median_hold_hours": med(hold_h),
        "p25_hold_hours": pct(hold_h, 25),
        "p75_hold_hours": pct(hold_h, 75),
        "median_entry_usd": med(notionals),
        "median_maker_entry_share": med(makers),
        "median_leverage_if_known": med(lev),
        "trip_win_rate": (win / len(pnls)) if pnls else None,
        "median_trip_pnl_usd": med(pnls),
        "hype_sol_notional_share_median": med(core_share),
        "top_coins": coins.most_common(8),
        "hour_utc_hist": dict(Counter(hours)),
        "asia_share": (sum(1 for h in hours if h < 8) / len(hours)) if hours else None,
        "us_share": (sum(1 for h in hours if 13 <= h < 21) / len(hours)) if hours else None,
    }


def load_members():
    c = sqlite3.connect(f"file:{ROOT / 'data/universe/fastscan.sqlite'}?mode=ro", uri=True)
    rows = list(c.execute(
        "select address,status,equity,pnl_month,roi,hscore,hp,q,pnl30d,hreason,nreason "
        "from wallets where status in ('real_human','probable')"))
    q = {}
    qp = ROOT / "data/universe/state/quality.json"
    if qp.exists():
        q = json.loads(qp.read_text())
    out = []
    for a, st, eq, pm, roi, hs, hp, qq, p30, hr, nr in rows:
        s = q.get(a) or {}
        stats = s.get("stats") or {}
        human = s.get("human") or {}
        out.append({
            "address": a, "tier": "verified" if st == "real_human" else "probable",
            "equity": eq, "pnl_month": pm, "roi": roi, "hscore": hs, "human_prob": hp,
            "quality": qq, "pnl30d": p30, "hreason": hr, "nreason": nr,
            "fills_per_day": stats.get("fills_per_day"), "maker_share": s.get("maker"),
            "win_rate": stats.get("win_rate"), "profit_factor": stats.get("pf"),
            "sleep_run_h": human.get("sleep_run_h"), "active_days": stats.get("active_days"),
        })
    return out


def load_fills(addrs):
    import duckdb
    if not HF.exists():
        return {}
    files = sorted(HF.glob("fills_*.parquet"))
    if not files:
        return {}
    glob = str(HF / "fills_*.parquet")
    con = duckdb.connect()
    con.execute("create table addrs(a varchar)")
    con.executemany("insert into addrs values (?)", [(a,) for a in addrs])
    df = con.execute(f"""
        select lower(address) as a, coin,
               epoch_ms(timestamp) as t,
               case when lower(side) in ('b','buy') then 1 else -1 end * cast(size as double) as signed_sz,
               cast(price as double) as px,
               cast(start_position as double) as start_pos,
               coalesce(cast(realized_pnl as double), 0) as closed,
               coalesce(is_liquidation, false) as is_liq,
               coalesce(crossed, true) as crossed,
               direction
        from read_parquet('{glob}')
        where lower(address) in (select a from addrs)
          and asset_class = 'perp'
    """).fetchall()
    by = defaultdict(list)
    for row in df:
        by[row[0]].append(row[1:])
    for a in by:
        by[a].sort(key=lambda r: (r[0], r[1] if False else 0, r[1]))  # t, coin already
        by[a].sort(key=lambda r: (r[1], r[0]) if False else (r[0],))  # timestamp first; coin later in trips
        by[a].sort(key=lambda r: r[1])  # wait, r[0] is coin after slice
    # row after slice: coin, t, signed_sz, px, start, closed, is_liq, crossed, direction
    # sort by t then coin
    out = {}
    for a, rs in by.items():
        rs = sorted(rs, key=lambda r: (r[1], r[0]))
        out[a] = rs
    return out


def main():
    members = load_members()
    print("members", len(members), flush=True)
    fills = load_fills([w["address"] for w in members])
    print("wallets with fills", len(fills), flush=True)
    for w in members:
        rows = fills.get(w["address"]) or []
        trip_rows = [(r[1], r[0], r[2], r[3], r[4], r[5], r[6], r[7]) for r in rows]
        # (t, coin, signed_sz, px, start, closed, is_liq, crossed)
        w["n_fills_window"] = len(rows)
        w["trips"] = trips_from_fills(trip_rows)
        hour = Counter()
        coin_notional = Counter()
        core = 0.0
        total = 0.0
        for r in rows:
            coin, t, sz, px = r[0], r[1], r[2], r[3]
            hour[datetime.fromtimestamp(t / 1000, timezone.utc).hour] += 1
            ntl = abs(sz) * px
            coin_notional[coin] += ntl
            total += ntl
            if coin in CORES:
                core += ntl
        w["hour_fills"] = {str(k): v for k, v in hour.items()}
        w["coin_notional"] = dict(coin_notional)
        w["core_notional_share"] = (core / total) if total else None
        eq = w.get("equity") or 0
        levs = []
        for t in w["trips"]:
            if eq > 0 and t.get("max_notional"):
                levs.append(t["max_notional"] / eq)
        w["median_lev"] = med(levs)
        w["n_trips"] = len(w["trips"])
        w["n_liq_trips"] = sum(1 for t in w["trips"] if t.get("liq"))
        holds = [(t["t1"] - t["t0"]) / 3_600_000 for t in w["trips"] if t.get("t0") and t.get("t1") and t["t1"] >= t["t0"]]
        w["median_hold_hours"] = med(holds)
        w["trades_hype_sol"] = any(t["coin"] in CORES for t in w["trips"]) or any(c in CORES for c in coin_notional)
        # shrink trips for the saved file (keep aggregates plus a short sample)
        sample = sorted(w["trips"], key=lambda t: -abs(t.get("pnl") or 0))[:8]
        w["trip_sample"] = [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in t.items()} for t in sample]

    winners = [w for w in members if (w.get("pnl_month") or 0) > 0 or (w.get("pnl30d") or 0) > 0]
    core_w = [w for w in winners if w.get("trades_hype_sol")]
    ver = [w for w in members if w["tier"] == "verified"]
    prob = [w for w in members if w["tier"] == "probable"]
    ver_w = [w for w in winners if w["tier"] == "verified"]
    groups = {
        "verified_all": summarise_group(ver, "verified (strict)"),
        "probable_all": summarise_group(prob, "probable"),
        "winners_any_coin": summarise_group(winners, "winners (positive month or 30-day PnL)"),
        "winners_hype_sol": summarise_group(core_w, "winners who traded HYPE or SOL in the public window"),
        "verified_winners": summarise_group(ver_w, "verified winners"),
    }
    for w in members:
        if "trips" in w:
            del w["trips"]
    # drop bulky per-wallet hour/coin maps from the public file? keep them, but shorten addresses in docs only
    slim = []
    for w in members:
        slim.append({k: v for k, v in w.items() if k not in ("hour_fills", "coin_notional", "trip_sample")} |
                    {"hour_fills": w.get("hour_fills"), "top_coins": sorted((w.get("coin_notional") or {}).items(), key=lambda kv: -kv[1])[:6],
                     "trip_sample": w.get("trip_sample")})
    out = {
        "updated_ist": ist_now(),
        "updated_unix": time.time(),
        "window": "public fill files 19 Oct 2026 to 17 Nov 2026 (30 days)",
        "note": "Descriptive only. Limit/maker use is reported, never used as a reject. This is not a trading rule and is not evidence of a copyable edge.",
        "counts": {
            "verified": len(ver), "probable": len(prob),
            "winners": len(winners), "winners_hype_sol": len(core_w),
            "with_fills_in_window": sum(1 for w in members if w.get("n_fills_window")),
        },
        "groups": groups,
        "wallets": slim,
    }
    OUT.write_text(json.dumps(out, indent=1, default=str))
    write_doc(out)
    print("wrote", OUT, "and", DOC, "winners", len(winners), "hype/sol winners", len(core_w), flush=True)


def fmt(x, nd=2, suffix=""):
    if x is None:
        return "n/a"
    if isinstance(x, float):
        return f"{x:.{nd}f}{suffix}"
    return f"{x}{suffix}"


def write_doc(out):
    g = out["groups"]
    c = out["counts"]
    lines = [
        "# Wallet strategy profiles",
        "",
        f"Updated {out['updated_ist']}. Public fill window: {out['window']}.",
        "",
        "Descriptive profiles of wallets that already passed the scored human model "
        "(verified = strict checks, probable = scored model). Limit-order use is reported as style, never as a penalty. "
        "Nothing here is a trading rule, and nothing here is evidence of a copyable edge.",
        "",
        f"- Verified: {c['verified']}. Probable: {c['probable']}.",
        f"- With a positive month or 30-day PnL (winners): {c['winners']}.",
        f"- Winners who traded HYPE or SOL in the public window: {c['winners_hype_sol']}.",
        f"- Wallets with fills in the public window: {c['with_fills_in_window']}.",
        "",
        "## Group summaries",
        "",
        "| Group | Wallets | Trips | Median hold (hours) | Median entry | Median maker-entry share | Trip win rate | Median trip PnL | HYPE+SOL notional share | Liquidated trips |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, sg in g.items():
        lines.append(
            f"| {sg['label']} | {sg['wallets']} | {sg['trips']} | {fmt(sg['median_hold_hours'])} "
            f"(p25 {fmt(sg['p25_hold_hours'])}, p75 {fmt(sg['p75_hold_hours'])}) | "
            f"${fmt(sg['median_entry_usd'], 0)} | {fmt(sg['median_maker_entry_share'], 2)} | "
            f"{fmt((sg['trip_win_rate'] or 0)*100 if sg['trip_win_rate'] is not None else None, 0, '%') if sg['trip_win_rate'] is not None else 'n/a'} | "
            f"${fmt(sg['median_trip_pnl_usd'], 2)} | {fmt((sg['hype_sol_notional_share_median'] or 0)*100 if sg['hype_sol_notional_share_median'] is not None else None, 0, '%') if sg['hype_sol_notional_share_median'] is not None else 'n/a'} | "
            f"{sg['liquidated_trips']} |"
        )
    lines += [
        "",
        "## How to read this",
        "",
        "- Hold time is from the first fill that opens a position to the fill that closes or flips it, on one coin.",
        "- Maker-entry share is the share of adding fills that rested (the `crossed` flag is false). This is a style fact, not a score.",
        "- Leverage is max trip notional divided by the latest account value, only when that value is known; it is a rough figure.",
        "- Time-of-day buckets are UTC hours of fills. Asia is 00:00 to 08:00 UTC; US is 13:00 to 21:00 UTC.",
        "- A later, preregistered test of any idea suggested by these numbers lives in `docs/wallet-profile-prereg.md`. Until that test is run and passes out of sample, there is no edge to claim.",
        "",
    ]
    for k, sg in g.items():
        asia = fmt((sg["asia_share"] or 0) * 100, 0, "%") if sg["asia_share"] is not None else "n/a"
        us = fmt((sg["us_share"] or 0) * 100, 0, "%") if sg["us_share"] is not None else "n/a"
        coins = ", ".join(f"{n} {c}" for c, n in sg["top_coins"][:6]) or "n/a"
        lines += [f"### {sg['label']}", "",
                  f"Fills in the Asia window: {asia}. Fills in the US window: {us}. Most-traded coins by trip count: {coins}.",
                  ""]
    lines += [
        "## Files",
        "",
        "- `data/wallet_profiles.json` — group summaries and one row per wallet (short trip sample, not the full fill list).",
        "- Source: `research/wallet_profiles.py`, public Hyperliquid fills via the Hydromancer Reservoir files (CC BY 4.0) and `data/universe/state/quality.json`.",
        "",
    ]
    DOC.write_text("\n".join(lines))


if __name__ == "__main__":
    main()
