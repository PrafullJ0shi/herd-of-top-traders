"""Pass 1 of the walk-forward (docs/fastbt-walkforward-prereg.md): one public daily fill file at a time (Hydromancer Reservoir, CC BY 4.0, Hugging Face) is
downloaded, reduced to three small tables and deleted, so a year of fills (about 150 GB) never has to sit on disk.

  data/wf/daily/<day>.parquet    per wallet: fills, net PnL after fees, buys, taker fills, fills per UTC hour (all coins)
  data/wf/pos/<day>.parquet      per wallet, coin (HYPE, SOL) and 15-minute bucket: position before the first fill and after the last fill of the bucket
  data/wf/candles/<day>.parquet  15-minute candles of HYPE and SOL rolled up from the 1-minute file

  python -m research.wf_extract --from 2025-11-18 --to 2026-11-17 [--jobs 4]
Wallet addresses are kept as a 64-bit hash (DuckDB hash()) to keep the tables small; the same hash is used everywhere. Resumable.
"""
from __future__ import annotations
import argparse, datetime as dt, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]; W = ROOT / "data/wf"; TMP = W / "tmp"
U = "https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir/resolve/main"
HOURS = ", ".join(f"sum((h = {i})::int) h{i}" for i in range(24))


def one(day: str) -> str:
    if (W / "candles" / f"{day}.parquet").exists() and (W / "pos" / f"{day}.parquet").exists() and (W / "daily" / f"{day}.parquet").exists():
        return "have"
    src = ROOT / f"data/hf/fills_{day}.parquet"; tmp = TMP / f"fills_{day}.parquet"; use = src
    if not src.exists() or src.stat().st_size < 1_000_000:
        for k in range(3):
            r = subprocess.run(["curl", "-sfL", "-o", str(tmp), f"{U}/fills_perp/hyperliquid/fills_perp_hyperliquid_{day}.parquet"])
            if r.returncode == 0: break
            time.sleep(2)
        else:
            return "missing"
        use = tmp
    cf = TMP / f"c_{day}.parquet"
    r = subprocess.run(["curl", "-sfL", "-o", str(cf), f"{U}/candles_1m/candles_1m_{day}.parquet"])
    if r.returncode != 0: return "no candles"
    d = duckdb.connect(); d.execute("set memory_limit='2500MB'"); d.execute("set threads=2")
    d.execute(f"""create temp table f as select hash(address) a, coin, epoch_ms(timestamp) t, side = 'buy' buy, crossed,
        cast(realized_pnl as double) - cast(fee as double) net, cast(start_position as double) sp, cast(size as double) sz, trade_id, hour(timestamp) h
        from read_parquet('{use}')""")
    d.execute(f"copy (select a, count(*) n, sum(net) net, sum(buy::int) buys, sum(crossed::int) taker, {HOURS} from f group by a) to '{W}/daily/{day}.parquet' (format parquet)")
    d.execute(f"""copy (select a, coin, t // 900000 b, arg_min(sp, (t, trade_id)) sp_first, arg_max(sp + (case when buy then 1 else -1 end) * sz, (t, trade_id)) pos_last
        from f where coin in ('HYPE', 'SOL') group by a, coin, b) to '{W}/pos/{day}.parquet' (format parquet)""")
    d.execute(f"""copy (select coin, epoch_ms(minute) // 900000 b, arg_min(cast(open as double), minute) o, max(cast(high as double)) h, min(cast(low as double)) l,
        arg_max(cast(close as double), minute) c, count(*) m from read_parquet('{cf}') where coin in ('HYPE', 'SOL') and dex = 'hyperliquid' group by coin, b order by coin, b) to '{W}/candles/{day}.parquet' (format parquet)""")
    d.close(); tmp.unlink(missing_ok=True); cf.unlink(missing_ok=True)
    return "done"


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--from", dest="a", default="2025-11-18"); ap.add_argument("--to", default="2026-11-17"); ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    for s in ("daily", "pos", "candles", "tmp"): (W / s).mkdir(parents=True, exist_ok=True)
    d0, d1 = dt.date.fromisoformat(a.a), dt.date.fromisoformat(a.to)
    days = [(d0 + dt.timedelta(i)).isoformat() for i in range((d1 - d0).days + 1)]
    t0 = time.time(); n = 0
    with ThreadPoolExecutor(a.jobs) as ex:
        for day, r in zip(days, ex.map(one, days)):
            n += 1
            if r not in ("done", "have"): print(day, r, flush=True)
            if n % 10 == 0: print(f"{n}/{len(days)} {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
