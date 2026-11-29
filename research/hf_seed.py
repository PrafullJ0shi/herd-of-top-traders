"""Stage C without the fills API: build the same 30-day fill statistics the scored model needs from the public Hugging Face fill files
(Hydromancer Reservoir, CC BY 4.0; see research/bulkscan_hf.py), for every wallet waiting at stage C, and write them into fastscan's quality cache.
fastscan then only spends 2 weight per wallet (clearinghouse state) instead of ~20 to ~60 for the fill history.
The window is the newest 30 published days (it ends on the last published day, not today); entries are marked source "hf".
  python -m research.hf_seed            seeds data/universe/state/quality.json for stage-2 wallets"""
from __future__ import annotations
import json, sqlite3, time
from pathlib import Path
import duckdb, numpy as np
from app import quality as Q

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
DAY = 86_400_000


def main(limit: int = 100000) -> int:
    files = sorted((ROOT / "data/hf").glob("fills_*.parquet"))[-30:]
    if not files: return 0
    c = sqlite3.connect(U / "fastscan.sqlite")
    addrs = [r[0] for r in c.execute("select address from wallets where stage=2 order by coalesce(prio,0) desc, roi desc limit ?", (limit,))]
    qj = U / "state/quality.json"; qj.parent.mkdir(parents=True, exist_ok=True)
    cur = json.loads(qj.read_text()) if qj.exists() else {}
    need = [a for a in addrs if a not in cur or cur[a].get("src") != "hf" and time.time() * 1000 - cur[a].get("t", 0) > 12 * 3600_000]
    if not need: return 0
    con = duckdb.connect(); con.execute("set threads to 4"); con.execute("set memory_limit='3GB'")
    g = "[" + ", ".join(f"'{f}'" for f in files) + "]"
    t0 = time.time(); CAP = 10_000
    end_ms = int((np.datetime64(files[-1].stem[-10:]) + np.timedelta64(1, "D")).astype("datetime64[ms]").astype(np.int64))
    span = 30 * DAY; n = 0; nrows = 0
    for s in range(0, len(need), 200):
        chunk = need[s:s + 200]
        con.execute("create or replace table w(address varchar)"); con.executemany("insert into w values (?)", [(a,) for a in chunk])
        rows = con.execute(f"""select address, t, v, sz, coin, side, crossed from (
              select f.address, epoch_ms(f.timestamp) t, cast(f.realized_pnl as double) - cast(f.fee as double) v, cast(f.size as varchar) sz, f.coin, f.side, f.crossed,
                     row_number() over (partition by f.address order by f.timestamp desc) rn
              from read_parquet({g}) f join w using (address)) where rn <= {CAP} order by address, t""").fetchall()
        nrows += len(rows); by: dict = {}
        for r in rows: by.setdefault(r[0], []).append(r)
        for a, rs in by.items():
            t = np.array([x[1] for x in rs], dtype=np.int64); v = np.array([x[2] for x in rs])
            trunc = len(rs) >= CAP
            now_eff, sp = (end_ms, end_ms - int(t[0])) if trunc else (end_ms, span)
            stats = Q.window_stats(t, v, now_eff, max(sp, 3600_000))
            crossed = [x[6] for x in rs if x[6] is not None]
            maker = (1.0 - sum(1 for x in crossed if x) / len(crossed)) if crossed else None
            human = Q.human_stats(t, [x[3] for x in rs], [x[4] for x in rs], ["B" if x[5] == "buy" else "A" for x in rs])
            cur[a] = {"t": int(time.time() * 1000), "stats": stats, "maker": maker, "truncated": bool(trunc), "n": len(rs), "w": 30, "human": human, "h": 1, "src": "hf", "window_end_ms": end_ms}
            n += 1
        del rows, by
        qj.write_text(json.dumps(cur, separators=(",", ":")))
    print(f"hf_seed: {n} of {len(need)} wallets seeded from {nrows:,} fills in {time.time() - t0:.1f}s")
    return n


if __name__ == "__main__":
    main()
