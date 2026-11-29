"""Second Hugging Face pass, step 1 (docs/fastbt-hf2-prereg.md): per coin and 15-minute bucket, taker buy and sell dollars and liquidated long and short dollars,
from the public Hydromancer fill files (one file at a time, downloaded and deleted). Output data/wf/flow/<day>.parquet. Resumable.

  python -m research.wf_flow --from 2025-11-18 --to 2026-11-17 [--jobs 4]
"""
from __future__ import annotations
import argparse, datetime as dt, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]; W = ROOT / "data/wf"; TMP = W / "tmp"
U = "https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir/resolve/main"


def one(day: str) -> str:
    out = W / "flow" / f"{day}.parquet"
    if out.exists(): return "have"
    src = ROOT / f"data/hf/fills_{day}.parquet"; tmp = TMP / f"flow_{day}.parquet"; use = src
    if not src.exists() or src.stat().st_size < 1_000_000:
        for _ in range(3):
            if subprocess.run(["curl", "-sfL", "-o", str(tmp), f"{U}/fills_perp/hyperliquid/fills_perp_hyperliquid_{day}.parquet"]).returncode == 0: break
            time.sleep(2)
        else: return "missing"
        use = tmp
    d = duckdb.connect(); d.execute("set memory_limit='2500MB'"); d.execute("set threads=2")
    d.execute(f"""copy (select coin, epoch_ms(timestamp) // 900000 b,
        sum(case when crossed and side = 'buy' then cast(price as double) * cast(size as double) else 0 end) tb,
        sum(case when crossed and side = 'sell' then cast(price as double) * cast(size as double) else 0 end) ts,
        sum(case when is_liquidation and side = 'sell' then cast(price as double) * cast(size as double) else 0 end) ll,
        sum(case when is_liquidation and side = 'buy' then cast(price as double) * cast(size as double) else 0 end) ls
        from read_parquet('{use}') where coin in ('HYPE', 'SOL') group by coin, b order by coin, b) to '{out}' (format parquet)""")
    d.close(); tmp.unlink(missing_ok=True)
    return "done"


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--from", dest="a", default="2025-11-18"); ap.add_argument("--to", default="2026-11-17"); ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args(); (W / "flow").mkdir(parents=True, exist_ok=True); TMP.mkdir(parents=True, exist_ok=True)
    d0, d1 = dt.date.fromisoformat(a.a), dt.date.fromisoformat(a.to); days = [(d0 + dt.timedelta(i)).isoformat() for i in range((d1 - d0).days + 1)]; t0 = time.time(); n = 0
    with ThreadPoolExecutor(a.jobs) as ex:
        for day, r in zip(days, ex.map(one, days)):
            n += 1
            if r not in ("done", "have"): print(day, r, flush=True)
            if n % 10 == 0: print(f"{n}/{len(days)} {time.time() - t0:.0f}s", flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
