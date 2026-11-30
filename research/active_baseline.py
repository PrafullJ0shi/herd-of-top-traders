"""Baseline: how every wallet with perp fills in the public 30-day fill files did, after fees.

Writes data/active_baseline.json and site/data/active_baseline.json. Realised PnL minus fees per address,
summed over the public Hydromancer fill files (funding is not in those files).
"""
import glob, json, time
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
files = sorted(glob.glob(str(ROOT / "data/hf/fills_*.parquet")))
con = duckdb.connect()
con.execute("PRAGMA threads=2; PRAGMA memory_limit='3GB'")
q = f"""
with w as (
  select address, sum(cast(realized_pnl as double) - cast(fee as double)) as net, count(*) as n
  from read_parquet({json.dumps(files)})
  group by address)
select count(*), sum(case when net>0 then 1 else 0 end), median(net),
       sum(case when n>=10 then 1 else 0 end),
       sum(case when n>=10 and net>0 then 1 else 0 end),
       median(case when n>=10 then net end)
from w
"""
n, pos, med, n10, pos10, med10 = con.execute(q).fetchone()
out = {
    "updated_unix": time.time(),
    "window_fills": f"{Path(files[0]).stem[6:]} to {Path(files[-1]).stem[6:]}",
    "files": len(files),
    "definition": "Every address with at least one perp fill in the public fill files; net = realised PnL minus fees, funding not included.",
    "all": {"n": n, "n_positive": pos, "share_positive": pos / n if n else None, "median_net_usd": med},
    "min_10_fills": {"n": n10, "n_positive": pos10, "share_positive": pos10 / n10 if n10 else None, "median_net_usd": med10},
}
for p in ("data/active_baseline.json", "site/data/active_baseline.json"):
    (ROOT / p).write_text(json.dumps(out, indent=1))
print(json.dumps(out))
