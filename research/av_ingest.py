"""Daily account values from ProbioticFarmer/hyperliquid-augmented-copytrading (MIT, Hugging Face) -> universe.

One day-file (the newest, 13 Oct 2026) lists every account with value > 0 across all dexes. Wallets not yet in the universe are added so they are
counted and checked. They are NOT in the 19 Oct - 17 Nov fill files, so they did no perp trading in that window: they get stage 9 'av_dormant'
(no API calls). The file is 47 days behind the fill files, so it is used for coverage, not for current equity or ROI.
Usage: python -m research.av_ingest [min_usd]
"""
from __future__ import annotations
import sqlite3, sys, time, urllib.request
from pathlib import Path
import duckdb
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
F = ROOT / "data/hf/av/last.parquet"
URL = "https://huggingface.co/datasets/ProbioticFarmer/hyperliquid-augmented-copytrading/resolve/main/account_values/date=2026-10-13/1181670000_1791850169837.parquet"


def main(min_usd: float = 1000.0) -> dict:
    if not F.exists():
        F.parent.mkdir(parents=True, exist_ok=True); urllib.request.urlretrieve(URL, F)
    d = duckdb.connect()
    rows = d.execute(f"select lower(user) a, sum(account_value) v from read_parquet('{F}') group by 1 having sum(account_value) >= {min_usd}").fetchall()
    total = d.execute(f"select count(distinct user) from read_parquet('{F}')").fetchone()[0]
    c = sqlite3.connect(ROOT / "data/universe/fastscan.sqlite"); known = {r[0] for r in c.execute("select address from wallets")}
    now = time.time(); new = [(a, "hf:account_values", 9, v, "av_dormant", now) for a, v in rows if a not in known and a.startswith("0x") and len(a) == 42]
    c.executemany("insert into wallets(address,sources,stage,equity,status,updated) values(?,?,?,?,?,?)", new)
    seen = 0
    for a, v in rows:
        if a in known:
            c.execute("update wallets set sources=sources||',hf:account_values' where address=? and instr(sources,'hf:account_values')=0", (a,)); seen += 1
    c.commit()
    out = {"accounts_in_file": total, f"accounts_ge_{int(min_usd)}": len(rows), "already_known": seen, "added": len(new)}
    print(out); return out


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 1000.0)
