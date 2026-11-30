"""Write site/data/universe.json from the live fastscan SQLite table.

The old path used data/universe/fastscan_stats.json, which is only rewritten after a
full scanner loop (or an explicit `python -m research.fastscan stats`). That file can
lag the table by hours, so the GitHub Pages funnel kept showing an old total.

This module reads the live table (total and by_status) in under a second, keeps
by_source and rates from the last stats file when present, and writes the site file.
It does not call the API.

  python -m research.universe_snapshot
"""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/universe/fastscan.sqlite"
STATS = ROOT / "data/universe/fastscan_stats.json"
OUT = ROOT / "site/data/universe.json"
IST = timezone(timedelta(hours=5, minutes=30))


def _load(p: Path, default=None):
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return default


def live_counts() -> tuple[int, dict] | None:
    if not DB.exists():
        return None
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=10)
    c.execute("pragma busy_timeout=8000")
    total = c.execute("select count(*) from wallets").fetchone()[0]
    by_status = dict(c.execute("select status, count(*) from wallets group by 1"))
    return int(total), by_status


def snapshot() -> dict:
    fs = _load(STATS, {}) or {}
    live = live_counts()
    if live:
        total, st = live
    elif fs.get("total") is not None:
        total, st = int(fs["total"]), fs.get("by_status") or {}
    else:
        raise SystemExit("no fastscan table or stats file")
    n = lambda *k: sum(st.get(x, 0) for x in k)
    col = _load(ROOT / "data/universe/collector.json", {}) or {}
    exp = _load(ROOT / "data/universe/explorer.json", {}) or {}
    soc = _load(ROOT / "data/universe/social_report.json", {}) or {}
    au = (_load(ROOT / "data/audit/audit.json", {}) or {}).get("bulk") or {}
    prev = _load(OUT, {}) or {}
    census_all = _load(ROOT / "data/census_all.json", {}) or {}
    uni = {
        "updated_unix": time.time(),
        "updated_ist": datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)"),
        "total": total,
        "by_source": fs.get("by_source") or prev.get("by_source") or {},
        "trade_feed_wallets": col.get("addresses"),
        "explorer_wallets": exp.get("addresses"),
        "bulkscan": _load(ROOT / "data/universe/bulkscan.json", {}) or {},
        "social": soc.get("unique_addresses_by_platform"),
        "leaderboard_pool": n("census_pool"),
        "leaderboard_basic_fail": n("lb_basic_fail"),
        "stage_a_pass": n("A_pass", "B_pass", "B_fail", "C_fail", "real_human", "probable"),
        "stage_a_tiny": n("A_tiny"),
        "stage_b_pass": n("B_pass", "C_fail", "real_human", "probable"),
        "stage_b_fail": n("B_fail"),
        "real_humans_fastscan": n("real_human"),
        "probable_fastscan": n("probable"),
        "unscreened": n("new", "B_pass", "A_pass"),
        "rates_per_min": (fs.get("meta") or prev.get("rates_per_min") or {}),
        "real_humans_total": n("real_human") + n("probable"),
        "census_only_real_humans": census_all.get("real_humans", prev.get("census_only_real_humans")),
        "scored_pass": n("real_human") + n("probable"),
        "scored_screened": au.get("wallets_with_cached_fills"),
        "strict_pass_screened": n("real_human"),
        "source": "live fastscan table" if live else "fastscan_stats.json",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(uni, separators=(",", ":")))
    # keep the stats file's totals in step so other tools do not reread a stale count
    if live and STATS.exists():
        fs["total"] = total
        fs["by_status"] = st
        fs["updated_unix"] = uni["updated_unix"]
        STATS.write_text(json.dumps(fs, indent=1))
    return uni


def main() -> None:
    uni = snapshot()
    print(f"universe.json total={uni['total']:,} verified={uni['real_humans_fastscan']} probable={uni['probable_fastscan']} source={uni['source']} {uni['updated_ist']}", flush=True)


if __name__ == "__main__":
    main()
