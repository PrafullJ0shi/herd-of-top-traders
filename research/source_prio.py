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


def apply_source_prio(c: sqlite3.Connection) -> dict:
    y = source_yields(c)
    rows = []
    for a, s, p in c.execute("select address, sources, coalesce(prio, 0) from wallets where stage=0 and coalesce(prio, 0) < 2000000"):
        best = max((y.get(src.strip(), 0.0) for src in (s or "").split(",")), default=0.0)
        v = round(SCALE * best, 3)
        if v > p:
            rows.append((v, a))
    c.executemany("update wallets set prio=? where address=? and stage=0", rows)
    c.commit()
    return {"updated_unix": time.time(), "rows_raised": len(rows), "yield_pct": {k: round(100 * v, 3) for k, v in sorted(y.items(), key=lambda kv: -kv[1])}}


if __name__ == "__main__":
    con = sqlite3.connect(DB, timeout=60)
    info = apply_source_prio(con)
    if "--quiet" not in sys.argv:
        print(json.dumps(info, indent=1))
    else:
        print("source_prio raised", info["rows_raised"])
