"""Prioritize 30-day active Hyperliquid wallets in the fastscan table.

The Hugging Face bulk pre-filter (research/bulkscan_hf.py) only pushed a short
'candidate' list into the official funnel and marked everyone else hf_screened.
That candidate rule (5+ active days, 55% green days, $50k volume, t-stat > 1)
is stricter than stages A/B/C and is not the real-trader bar.

This module re-queues wallets that:

  - had at least 5 fills in the latest published 30-day Reservoir window
  - were profitable after fees in that window
  - did not trip the hard bot or market-maker rejects already in bulkscan_hf
  - are still sitting at status hf_screened

They then go through the same stage A/B/C checks as everyone else. Rows already
decided by those checks (A_tiny, B_fail, C_fail, lb_basic_fail, real_human,
probable) are left alone.

It also writes a prio score used to order stages A, B and C, so active
profitable wallets (including those already waiting at stage C) are checked
first. Source: Hydromancer/hyperliquid-reservoir, CC BY 4.0, window of the
newest 30 published days.

Run: .venv/bin/python -m research.prio_active
Called from research.fastscan ingest as well.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
FEAT = U / "prio_30d_features.parquet"
SUM = U / "prio_30d.json"
IST = timezone(timedelta(hours=5, minutes=30))

# Same hard rejects as research/bulkscan_hf.py. Do not loosen these.
MIN_FILLS = 5


def reject_reason(fpd, edge, buy, days, ent, top) -> str | None:
    if fpd is not None and fpd > 1000:
        return "mm_fill_rate"
    if fpd is not None and fpd > 300 and abs(edge or 0) < 1:
        return "mm_tiny_edge"
    if fpd is not None and fpd > 300 and buy is not None and 0.45 <= buy <= 0.55:
        return "mm_two_sided"
    if days is not None and days >= 5 and ((ent or 1) <= 0.15 or (top or 0) > 0.7):
        return "scheduled_bot"
    return None


def prio_score(fills, net, rejected: bool) -> float:
    """Higher is checked first. Rejected bots stay at 0. Profitable active wallets sit above everything else."""
    if rejected:
        return 0.0
    fills = float(fills or 0)
    net = float(net or 0)
    if fills >= MIN_FILLS and net > 0:
        return 2_000_000.0 + min(fills, 100_000.0) + min(net, 1_000_000.0) / 100.0
    if fills >= MIN_FILLS:
        return 200_000.0 + min(fills, 100_000.0)
    return 0.0


def eligible_to_promote(status, fills, net, rejected: bool) -> bool:
    return (status == "hf_screened" and not rejected and (fills or 0) >= MIN_FILLS and (net or 0) > 0)


def build_features(force: bool = False) -> Path:
    """Aggregate the 30 local Reservoir day files. Skips if the parquet is newer than the day files."""
    if not force and FEAT.exists():
        days = sorted((ROOT / "data/hf").glob("fills_*.parquet"))[-30:]
        if days and FEAT.stat().st_mtime >= max(p.stat().st_mtime for p in days):
            return FEAT
    import duckdb
    files = sorted((ROOT / "data/hf").glob("fills_*.parquet"))[-30:]
    if not files:
        raise FileNotFoundError("no data/hf/fills_*.parquet files")
    con = duckdb.connect()
    con.execute("set threads to 8")
    con.execute("set memory_limit='6GB'")
    glob = ", ".join(f"'{f}'" for f in files)
    con.execute(f"""
    copy (
      with f as (
        select lower(address) address, cast(timestamp as date) d, hour(timestamp) h, cast(price*size as double) ntl,
               cast(realized_pnl as double) pnl, cast(fee as double) fee, crossed, side = 'buy' as buy
        from read_parquet([{glob}])
      ),
      day as (select address, d, count(*) n, sum(pnl - fee) net from f group by 1, 2),
      dstat as (select address, count(*) ndays, sum(n) fills, sum(net) net, avg(net) mn, stddev_samp(net) sd, avg((net > 0)::int) green from day group by 1),
      hr as (select address, h, count(*) c from f group by 1, 2),
      hent as (select address, -sum((c / t) * ln(c / t)) / ln(24) ent, max(c / t) top from (select *, sum(c) over (partition by address) t from hr) group by 1),
      agg as (select address, sum(ntl) vol, avg(crossed::int) taker, avg(buy::int) buy, avg(pnl - fee) edge from f group by 1)
      select a.address, d.ndays as days, d.fills, d.fills / d.ndays as fpd, a.vol, a.taker, a.buy, a.edge, d.net, d.green,
             case when d.sd > 0 then d.mn / (d.sd / sqrt(d.ndays)) else null end tstat, h.ent, h.top,
             case
               when d.fills / d.ndays > 1000 then 'mm_fill_rate'
               when d.fills / d.ndays > 300 and abs(coalesce(a.edge,0)) < 1 then 'mm_tiny_edge'
               when d.fills / d.ndays > 300 and a.buy between 0.45 and 0.55 then 'mm_two_sided'
               when d.ndays >= 5 and (coalesce(h.ent,1) <= 0.15 or coalesce(h.top,0) > 0.7) then 'scheduled_bot'
               else null
             end as reject
      from agg a join dstat d using (address) join hent h using (address)
    ) to '{FEAT}' (format parquet)
    """)
    return FEAT


def apply_active_prio(c, force: bool = False) -> dict:
    """Update prio scores and re-queue eligible hf_screened rows. Safe to call from ingest."""
    meta = dict(c.execute("select k,v from meta").fetchall())
    if not force:
        last = float(meta.get("prio_applied_unix") or 0)
        if last and time.time() - last < 6 * 3600:
            return {"skipped": True, "age_sec": time.time() - last}
    try:
        path = build_features()
    except FileNotFoundError:
        return {"skipped": True, "reason": "no_hf_files"}
    import pandas as pd
    feat = pd.read_parquet(path)
    feat["address"] = feat["address"].str.lower()
    now = time.time()
    prio_rows = []
    promo = []
    known = {r[0]: r[1] for r in c.execute("select address, status from wallets")}
    n_score = 0
    # pandas uses NaN for "no reject"; bool(nan) is True in Python, so use notna
    reject_flag = feat["reject"].notna() if "reject" in feat.columns else False
    for row, rejected in zip(feat.itertuples(index=False), reject_flag):
        rejected = bool(rejected)
        score = prio_score(row.fills, row.net, rejected)
        if score > 0:
            prio_rows.append((score, now, row.address))
            n_score += 1
        status = known.get(row.address)
        if eligible_to_promote(status, row.fills, row.net, rejected):
            promo.append((score, now, row.address))
    if prio_rows:
        c.executemany(
            "update wallets set prio=max(coalesce(prio,0), ?), updated=? where address=?",
            prio_rows,
        )
    if promo:
        c.executemany(
            "update wallets set stage=0, status='new', prio=max(coalesce(prio,0), ?), updated=? where address=? and status='hf_screened'",
            promo,
        )
    c.execute("insert or replace into meta values('prio_applied_unix', ?)", (str(now),))
    c.commit()
    files = sorted((ROOT / "data/hf").glob("fills_*.parquet"))[-30:]
    out = {
        "updated_ist": datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)"),
        "updated_unix": now,
        "window": {"from": files[0].stem[-10:] if files else None, "to": files[-1].stem[-10:] if files else None, "days": len(files)},
        "source": "Hydromancer/hyperliquid-reservoir (CC BY 4.0)",
        "wallets_in_features": int(len(feat)),
        "scored": n_score,
        "promoted_from_hf_screened": len(promo),
        "hard_rejects": {k: int(v) for k, v in feat["reject"].value_counts(dropna=True).items()} if "reject" in feat else {},
        "ge5": int((feat["fills"] >= 5).sum()),
        "ge5_profitable": int(((feat["fills"] >= 5) & (feat["net"] > 0)).sum()),
        "ge5_profitable_not_rejected": int(((feat["fills"] >= 5) & (feat["net"] > 0) & feat["reject"].isna()).sum()),
        "note": "Promoted wallets still have to pass the same stage A/B/C human checks. Hard bot rejects were not re-queued. Official criteria were not loosened.",
    }
    SUM.write_text(json.dumps(out, indent=1))
    return out


def main() -> None:
    import sqlite3
    from app import config  # noqa: F401  # keeps the same ROOT
    DB = U / "fastscan.sqlite"
    c = sqlite3.connect(DB)
    print(json.dumps(apply_active_prio(c, force=True), indent=1), flush=True)


if __name__ == "__main__":
    main()
