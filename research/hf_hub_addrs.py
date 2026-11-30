"""Pull unique 0x addresses from Hugging Face Hub datasets other than Reservoir.

Writes data/universe/hf_hub_addrs.txt and data/universe/hf_hub_stats.json.
Does not keep the downloaded day files. Public datasets only.
Run: .venv/bin/python -m research.hf_hub_addrs
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from huggingface_hub import hf_hub_download, HfApi

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
TMP = U / "hf_hub_tmp"
OUT = U / "hf_hub_addrs.txt"
STATS = U / "hf_hub_stats.json"
IST = timezone(timedelta(hours=5, minutes=30))
ADDR = re.compile(r"0x[a-fA-F0-9]{40}")


def addrs_from_text(s: str) -> set[str]:
    return {m.group(0).lower() for m in ADDR.finditer(s)}


def addrs_from_path(p: Path) -> set[str]:
    found: set[str] = set()
    name = p.name.lower()
    if name.endswith((".csv", ".txt", ".json", ".jsonl", ".md")):
        try:
            found |= addrs_from_text(p.read_text(errors="ignore"))
        except Exception:
            found |= addrs_from_text(p.read_bytes().decode("latin-1", "ignore"))
        return found
    if name.endswith(".parquet"):
        import duckdb
        con = duckdb.connect()
        cols = [r[0] for r in con.execute(f"describe select * from read_parquet('{p}')").fetchall()]
        cand = [c for c in cols if any(k in c.lower() for k in ("addr", "account", "user", "wallet", "trader", "owner"))]
        # always try string-like columns named loosely; also scan all varchar if needed
        if not cand:
            types = {r[0]: (r[1] or "") for r in con.execute(f"describe select * from read_parquet('{p}')").fetchall()}
            cand = [c for c, t in types.items() if "CHAR" in t.upper() or "STR" in t.upper() or "VARCHAR" in t.upper()]
        for c in cand:
            try:
                rows = con.execute(f"select distinct cast({c} as varchar) from read_parquet('{p}') where {c} is not null").fetchall()
            except Exception:
                continue
            for (v,) in rows:
                if not v:
                    continue
                found |= addrs_from_text(str(v))
        return found
    return found


def grab(repo: str, path: str) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)
    return Path(hf_hub_download(repo, path, repo_type="dataset", local_dir=None))


def main() -> None:
    t0 = time.time()
    sources = []
    all_addrs: set[str] = set()

    def record(name, repo, files, found, note=""):
        sources.append({
            "name": name, "repo": repo, "files": files,
            "unique": len(found), "new_vs_running": None, "note": note,
        })
        all_addrs.update(found)
        print(f"{name}: {len(found)} addresses from {len(files)} file(s)", flush=True)

    # 1. AlphaYou copyability snapshot (100 wallets, CC BY 4.0)
    p = grab("vanshb95/alphayou-hyperliquid-copyability-2026-09-17", "data.csv")
    found = addrs_from_path(p)
    record("alphayou-copyability-2026-09-17", "vanshb95/alphayou-hyperliquid-copyability-2026-09-17",
           ["data.csv"], found, "CC BY 4.0; frozen 100-wallet snapshot.")

    # 2. Builder liquidation panel account lists (ODC-BY)
    panel_files = ["cells/class_accounts.csv", "BLD_LOSSCUT_ACCT.csv", "PANEL.parquet"]
    panel_found: set[str] = set()
    got = []
    for fn in panel_files:
        try:
            fp = grab("craftify2221/hyperliquid-builder-liquidation-panel", fn)
            panel_found |= addrs_from_path(fp)
            got.append(fn)
        except Exception as e:
            print("skip", fn, e, flush=True)
    record("builder-liquidation-panel", "craftify2221/hyperliquid-builder-liquidation-panel",
           got, panel_found, "ODC-BY; account-day panel and account lists. Large monthly av_/dir_ files were not downloaded.")

    # 3. ProbioticFarmer account-value snapshots (MIT): first, mid, last day
    api = HfApi()
    info = api.dataset_info("ProbioticFarmer/hyperliquid-augmented-copytrading", files_metadata=True)
    avs = [s for s in (info.siblings or []) if s.rfilename.startswith("account_values/date=")]
    by_day = {}
    for s in avs:
        day = s.rfilename.split("date=")[1].split("/")[0]
        by_day.setdefault(day, []).append(s)
    days = sorted(by_day)
    pick = []
    if days:
        pick.append(days[0])
        pick.append(days[len(days) // 2])
        pick.append(days[-1])
        pick = list(dict.fromkeys(pick))
    av_found: set[str] = set()
    got = []
    for day in pick:
        # smallest file that day if several
        s = sorted(by_day[day], key=lambda x: x.size or 0)[0]
        try:
            fp = grab("ProbioticFarmer/hyperliquid-augmented-copytrading", s.rfilename)
            n = addrs_from_path(fp)
            av_found |= n
            got.append(s.rfilename)
            print(f"  av {day}: {len(n)} addrs, file {(s.size or 0)/1e6:.1f} MB", flush=True)
        except Exception as e:
            print("skip av", day, e, flush=True)
    record("probiotic-account-values", "ProbioticFarmer/hyperliquid-augmented-copytrading",
           got, av_found, "MIT; three account-value snapshots (first, mid, last published day), not the full 19 GB of daily files.")

    # existing reservoir / sqlite overlap
    year = U / "hf_year_addrs.txt"
    have: set[str] = set()
    if year.exists():
        have = {ln.strip().lower() for ln in year.read_text().split() if ln.strip().startswith("0x")}
    new_vs_year = all_addrs - have
    import sqlite3
    dbp = U / "fastscan.sqlite"
    in_db = 0
    if dbp.exists() and all_addrs:
        c = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True)
        # chunk
        missing = 0
        addrs = list(all_addrs)
        for i in range(0, len(addrs), 900):
            chunk = addrs[i:i + 900]
            q = ",".join("?" * len(chunk))
            n = c.execute(f"select count(*) from wallets where address in ({q})", chunk).fetchone()[0]
            in_db += n
        new_vs_db = len(all_addrs) - in_db
    else:
        new_vs_db = len(all_addrs)

    U.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(sorted(all_addrs)) + ("\n" if all_addrs else ""))
    stats = {
        "updated_ist": datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)"),
        "updated_unix": time.time(),
        "sources": sources,
        "unique_wallets": len(all_addrs),
        "already_in_reservoir_year": len(all_addrs & have),
        "new_vs_reservoir_year": len(new_vs_year),
        "already_in_fastscan": in_db,
        "new_vs_fastscan": new_vs_db,
        "skipped": [
            {"repo": "Hydromancer/hyperliquid-reservoir", "why": "already fully ingested (365 fill days)."},
            {"repo": "ironflow/hyperliquid-trades", "why": "README states there are no wallet addresses (CC BY-NC)."},
            {"repo": "ironflow/hyperliquid-liquidations", "why": "README states there are no wallet addresses (CC BY-NC)."},
            {"repo": "craftify2221/hyperliquid-fills-raw", "why": "about 371 GB (duplicated paths); not pulled in this pass. Account lists were taken from the same author's smaller liquidation panel instead."},
            {"repo": "gionuibk/hyperliquid-node-fills-by-block", "why": "about 114 GB; not pulled in this pass."},
            {"repo": "gionuibk/hyperliquid-node-trades", "why": "about 37 GB public trades; typically no user addresses; not pulled."},
            {"repo": "gionuibk/hyperliquidL2Book-v2", "why": "L2 order book, no wallet universe."},
            {"repo": "QuantFeatures/hyperliquid-features", "why": "market-microstructure features, sample-evaluation licence, no wallet list."},
            {"repo": "asiletto81/hyperliquid", "why": "asset_ctxs (market context), no documented wallet list."},
            {"repo": "GregM/hyperliquid-perp-open-data", "why": "initialized only; no data published yet."},
            {"repo": "ProbioticFarmer/hyperliquid-hip3-dex-copytrading", "why": "tiny three-day sample, March 2025."},
            {"repo": "ProbioticFarmer/hyperliquid-s3-node-orders-copytrading", "why": "tiny three-day sample, March 2025."},
        ],
        "note": "Addresses only. Downloaded day or panel files are not kept as inputs to the live site. Licences are recorded per source.",
        "seconds": round(time.time() - t0, 1),
    }
    for s in sources:
        s["new_vs_running"] = None
    STATS.write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: stats[k] for k in ("unique_wallets", "new_vs_reservoir_year", "new_vs_fastscan", "seconds")}, indent=1), flush=True)


if __name__ == "__main__":
    main()
