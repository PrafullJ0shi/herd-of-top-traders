"""Grow the universe with unique wallet addresses from the public Hydromancer Reservoir
fill files (CC BY 4.0), beyond the 30 days already on disk.

Downloads one day at a time, records distinct addresses and daily net PnL after fees,
then deletes the day file so a full year can be scanned without keeping ~130 GB.

Writes:
  data/universe/hf_year_addrs.txt
  data/universe/hf_year_stats.parquet  (address, days, fills, net_after_fees)
  data/universe/hf_expand.json

Run: .venv/bin/python -m research.hf_expand_addrs --workers 4
"""
from __future__ import annotations
import argparse, concurrent.futures, json, os, re, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import duckdb

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
HF = ROOT / "data/hf"
URL = "https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir/resolve/main/fills_perp/hyperliquid/fills_perp_hyperliquid_{d}.parquet"
API = "https://huggingface.co/api/datasets/Hydromancer/hyperliquid-reservoir/tree/main/fills_perp/hyperliquid"
IST = timezone(timedelta(hours=5, minutes=30))
TMP = Path(tempfile.gettempdir()) / "hf_expand"
OUT_TXT = U / "hf_year_addrs.txt"
OUT_PARQ = U / "hf_year_daily.parquet"
OUT_SUM = U / "hf_year_stats.parquet"
OUT_JSON = U / "hf_expand.json"


def list_days() -> list[str]:
    r = httpx.get(API, timeout=90)
    r.raise_for_status()
    days = []
    for e in r.json():
        m = re.search(r"(20\d{2}-\d{2}-\d{2})", e.get("path") or "")
        if m and str(e.get("path", "")).endswith(".parquet"):
            days.append(m.group(1))
    return sorted(set(days))


def already_local() -> set[str]:
    return {p.stem.replace("fills_", "") for p in HF.glob("fills_*.parquet")}


def fetch_day(day: str) -> Path | None:
    TMP.mkdir(parents=True, exist_ok=True)
    dest = TMP / f"fills_{day}.parquet"
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    url = URL.format(d=day)
    try:
        with httpx.stream("GET", url, timeout=180, follow_redirects=True) as r:
            r.raise_for_status()
            tmp = dest.with_suffix(".part")
            with tmp.open("wb") as f:
                for chunk in r.iter_bytes(1024 * 1024):
                    f.write(chunk)
            tmp.replace(dest)
        return dest
    except Exception as exc:  # noqa: BLE001
        print("fail", day, exc, flush=True)
        return None


def extract(day: str, path: Path, con) -> int:
    before = con.execute("select count(*) from daily").fetchone()[0]
    con.execute(f"""
        insert into daily
        select lower(address) a, '{day}'::date d,
               count(*) fills,
               sum(coalesce(cast(realized_pnl as double),0) - coalesce(cast(fee as double),0)) net
        from read_parquet('{path}')
        where address is not null and starts_with(lower(address),'0x')
        group by 1
    """)
    after = con.execute("select count(*) from daily").fetchone()[0]
    return after - before


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="max extra days (0 = all remote days)")
    args = ap.parse_args()
    days = list_days()
    local = already_local()
    todo = [d for d in days if d not in local]
    if args.limit:
        missing = [d for d in days if d not in local]
        # extend the local window backwards so daily PnL stays one contiguous series
        if local:
            lo = min(local)
            before = [d for d in missing if d < lo]
            after = [d for d in missing if d > max(local)]
            todo = (before[-args.limit:] + after) if before else missing[: args.limit]
            if len(todo) > args.limit:
                todo = todo[-args.limit:] if after and not before else todo[: args.limit]
        else:
            todo = missing[-args.limit:]
    print(f"remote {len(days)} local {len(local)} todo {len(todo)}", flush=True)
    U.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(U / "hf_expand.duckdb"))
    con.execute("create table if not exists daily (a varchar, d date, fills bigint, net double)")
    # seed from local 30d if daily is empty
    n0 = con.execute("select count(*) from daily").fetchone()[0]
    if n0 == 0 and local:
        files = [str(HF / f"fills_{d}.parquet") for d in sorted(local)]
        print("seeding daily stats from", len(files), "local files", flush=True)
        for f, d in zip(files, sorted(local)):
            con.execute(f"""
                insert into daily
                select lower(address), '{d}'::date, count(*),
                       sum(coalesce(cast(realized_pnl as double),0) - coalesce(cast(fee as double),0))
                from read_parquet('{f}')
                where address is not null and starts_with(lower(address),'0x')
                group by 1
            """)
        print("seeded", con.execute("select count(distinct a) from daily").fetchone()[0], "wallets", flush=True)

    done = {r[0].isoformat() for r in con.execute("select distinct d from daily").fetchall()}
    todo = [d for d in todo if d not in done]
    print("still to fetch", len(todo), flush=True)

    def one(d):
        p = fetch_day(d)
        return d, p

    ok = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for i in range(0, len(todo), args.workers):
            batch = todo[i:i + args.workers]
            for d, p in ex.map(lambda x: one(x), batch):
                if not p:
                    continue
                try:
                    extract(d, p, con)
                    ok += 1
                finally:
                    try:
                        p.unlink()
                    except FileNotFoundError:
                        pass
            if (i + args.workers) % 8 == 0 or i + args.workers >= len(todo):
                nw = con.execute("select count(distinct a) from daily").fetchone()[0]
                print(f"fetched {min(i+args.workers,len(todo))}/{len(todo)} unique wallets so far {nw}", flush=True)
                con.execute("checkpoint")

    con.execute(f"copy (select distinct a from daily) to '{OUT_TXT}' (header false)")
    con.execute(f"""
        copy (
          select a as address, count(*) as days, sum(fills) as fills, sum(net) as net_after_fees,
                 avg((net>0)::int) as green, min(d) as first_d, max(d) as last_d
          from daily group by 1
        ) to '{OUT_SUM}' (format parquet)
    """)
    # also keep daily for later consistency work
    con.execute(f"copy daily to '{OUT_PARQ}' (format parquet)")
    n_w = con.execute("select count(distinct a) from daily").fetchone()[0]
    n_d = con.execute("select count(distinct d) from daily").fetchone()[0]
    stats = {
        "updated_ist": datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)"),
        "updated_unix": time.time(),
        "remote_days": len(days),
        "days_in_table": n_d,
        "unique_wallets": n_w,
        "source": "Hydromancer/hyperliquid-reservoir fills_perp, CC BY 4.0",
        "note": "Addresses of wallets that traded perps on at least one published day. Day files are not kept. Net is realised PnL minus the fee column (funding is not in this file).",
    }
    OUT_JSON.write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1), flush=True)


if __name__ == "__main__":
    main()
