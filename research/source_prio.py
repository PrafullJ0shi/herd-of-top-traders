"""Order the stage A queue by how often each source has produced real traders.

Stage A (one account-value read per wallet) is capped by the public API weight budget at
about 530 wallets a minute. With every unscreened wallet at priority 0, the queue was spending
that budget on hf:hub addresses (0.14% end up real or probable) while trade-feed wallets
(about 1.7%), explorer wallets and spot holders waited behind them.

This only sets wallets.prio for stage-0 rows, using the measured yield of their best source
(real_human + probable over all decided rows from that source). It never changes a screen,
never rejects anyone and never touches the top tier (prio >= 2,000,000).

Run:  .venv/bin/python -m research.source_prio
"""
from __future__ import annotations

import collections
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/universe/fastscan.sqlite"
MIN_DECIDED = 200          # a source needs this many decided wallets before its yield is trusted
SCALE = 1000.0             # prio = SCALE * yield, so 1.7% -> 17; well below every other prio tier that matters


def source_yields(c: sqlite3.Connection) -> dict[str, float]:
    tot, good = collections.Counter(), collections.Counter()
    for s, st in c.execute("select sources, status from wallets where stage not in (0, 1, 2)"):
        for src in (s or "").split(","):
            src = src.strip()
            if not src:
                continue
            tot[src] += 1
            if st in ("real_human", "probable"):
                good[src] += 1
    return {k: good[k] / n for k, n in tot.items() if n >= MIN_DECIDED}


AV_FILE = ROOT / "data/hf/av/last.parquet"


def _av_bucket(r):
    """Stored account value (13 Oct 2026 file, stale but free) -> bucket. r is (account_value, notional) or None."""
    if r is None: return "no_row"
    v, n = r
    b = "0" if v <= 0 else "<10" if v < 10 else "<100" if v < 100 else "<1000" if v < 1000 else ">=1000"
    return b + ("+pos" if n and n > 0 else "")


def hub_only_rates(c: sqlite3.Connection) -> tuple[dict, dict]:
    """For wallets whose only source is the Hugging Face hub list: share that cleared stage A (equity above the floor), by stored-account-value bucket.
    Order only. Every wallet is still read and screened; no screen changes."""
    if not AV_FILE.exists(): return {}, {}
    import duckdb
    avd = {u: (v, n) for u, v, n in duckdb.connect().execute(f"select lower(user), sum(account_value), sum(total_long_notional+total_short_notional) from read_parquet('{AV_FILE}') group by 1").fetchall()}
    tot, ok = collections.Counter(), collections.Counter()
    for a, st in c.execute("select address, status from wallets where sources='hf:hub' and stage not in (0, 1, 2) and status not in ('hf_screened','av_dormant','lb_basic_fail')"):
        b = _av_bucket(avd.get(a)); tot[b] += 1
        if st != "A_tiny": ok[b] += 1
    return avd, {b: ok[b] / n for b, n in tot.items() if n >= MIN_DECIDED}


def apply_source_prio(c: sqlite3.Connection) -> dict:
    y = source_yields(c)
    avd, hub = hub_only_rates(c)
    rows = []
    for a, s, p in c.execute("select address, sources, coalesce(prio, 0) from wallets where stage=0 and coalesce(prio, 0) < 2000000"):
        if s == "hf:hub" and hub:       # the hub list alone has produced no verified trader in 335k screened wallets: order by the stored-value bucket's stage A pass rate
            best = hub.get(_av_bucket(avd.get(a)), 0.0)
        else:
            best = max((y.get(src.strip(), 0.0) for src in (s or "").split(",")), default=0.0)
        v = round(SCALE * best, 3)
        if v > p or (s == "hf:hub" and hub and v != p):
            rows.append((v, a))
    c.executemany("update wallets set prio=? where address=? and stage=0", rows)
    c.commit()
    return {"updated_unix": time.time(), "rows_raised": len(rows), "hub_only_stageA_pass_by_stored_av": {k: round(100 * v, 4) for k, v in hub.items()}, "yield_pct": {k: round(100 * v, 3) for k, v in sorted(y.items(), key=lambda kv: -kv[1])}}


if __name__ == "__main__":
    con = sqlite3.connect(DB, timeout=60)
    info = apply_source_prio(con)
    if "--quiet" not in sys.argv:
        print(json.dumps(info, indent=1))
    else:
        print("source_prio raised", info["rows_raised"])
