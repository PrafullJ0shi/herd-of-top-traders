"""Edge v3 features (docs/edge-v3-prereg.md), all point-in-time, cached in data/wf/edge_v3.duckdb (git-ignored).

  python -m research.edge_v3.features
"""
from __future__ import annotations
import time
import numpy as np, duckdb
from .common import W, ROOT, DEV, HOLD

DB = W / "edge_v3.duckdb"; T0, T1 = DEV[0], HOLD[1]


def build() -> None:
    con = duckdb.connect(str(DB)); con.execute("set memory_limit='7GB'"); con.execute("set threads=6")
    con.execute(f"attach '{W}/wf.duckdb' as wf (read_only)")
    t = time.time()
    con.execute(f"create or replace table px as select coin, b, c from read_parquet('{W}/candles/*.parquet')")
    con.execute(f"""create or replace table pos as select p.a, p.coin, p.b, p.sp_first sp, p.pos_last pl, x.c px
                    from read_parquet('{W}/pos/*.parquet') p join px x using (coin, b)""")
    print("pos", con.execute("select count(*) from pos").fetchone(), f"{time.time()-t:.0f}s", flush=True)
    # trailing-30-day wallet stats, only wallets that ever touched HYPE/SOL, kept when loser (<= -1000) or profitable (>= 10000)
    con.execute("create or replace table d as select a, dn, net from wf.daily where a in (select distinct a from pos)")
    con.execute("create or replace table wst (t integer, a ubigint, net double, nd bigint, green double)")
    for day in range(T0, T1 + 1):
        con.execute(f"""insert into wst select {day}, a, sum(net), count(*), avg((net > 0)::int) from d where dn >= {day - 30} and dn < {day}
                        group by a having count(*) >= 10 and (sum(net) <= -1000 or sum(net) >= 10000)""")
    print("wst", con.execute("select count(*), sum((net <= -1000)::int) from wst").fetchone(), f"{time.time()-t:.0f}s", flush=True)
    # row-level states for mirror exits: state = sign of position when notional >= $1k else 0
    con.execute("""create or replace table st as select a, coin, b, sp, pl, px, abs(sp) * px nb, abs(pl) * px na,
                   case when abs(pl) * px >= 1000 then sign(pl) else 0 end s from pos""")
    con.execute("""create or replace table st2 as select *, sum(chg) over (partition by a, coin order by b rows unbounded preceding) rid from
                   (select *, (s is distinct from lag(s) over (partition by a, coin order by b))::int chg from st)""")
    con.execute("create or replace table runs as select a, coin, rid, min(b) b0 from st2 group by a, coin, rid")
    # H3 entries (<$1k -> >=$20k) and H2 events (<$10k -> >=$100k) with the bucket where that run ends (mirror exit)
    con.execute("""create or replace table ent as select e.a, e.coin, e.b, sign(e.pl)::int side, e.na, e.nb, r.b0 b_end
                   from st2 e left join runs r on r.a = e.a and r.coin = e.coin and r.rid = e.rid + 1
                   where (e.nb < 1000 and e.na >= 20000) or (e.nb < 10000 and e.na >= 100000)""")
    print("ent", con.execute("select count(*) from ent").fetchone(), f"{time.time()-t:.0f}s", flush=True)
    # loser flow per coin and bucket, and losers' start-of-day position level
    con.execute("create or replace table lose as select t, a from wst where net <= -1000")
    con.execute("""create or replace table lflow as select p.coin, p.b, sum((p.pl - p.sp) * p.px) flow, sum(p.pl - p.sp) dunits
                   from pos p join lose l on l.a = p.a and l.t = p.b // 96 group by p.coin, p.b""")
    con.execute("""create or replace table lstart as select l.t, c.coin, sum(coalesce(p.pl, 0)) units from lose l cross join (values ('HYPE'), ('SOL')) c(coin)
                   asof left join (select a, coin, b, pl from pos) p on p.a = l.a and p.coin = c.coin and l.t * 96 > p.b group by l.t, c.coin""")
    print("loser tables", f"{time.time()-t:.0f}s", flush=True)
    con.close()


if __name__ == "__main__":
    build()
