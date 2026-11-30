"""Point-in-time herd lean per coin and 15-minute bar (H1), from the walk-forward herd in data/wf/wf.duckdb. Cached to data/wf/edge_v3_lean.npz."""
from __future__ import annotations
import numpy as np, duckdb
from .common import W, COINS, DEV, HOLD, market

OUT = W / "edge_v3_lean.npz"


def build() -> None:
    M = market(); con = duckdb.connect(str(W / "wf.duckdb"), read_only=True)
    df = con.execute("""select g.t, g.coin, g.k, g.bq, coalesce(p.pos_last, f.sp0, 0.0) pos from (select * from grid where k between 1 and 96) g
                        asof left join posf p on g.a = p.a and g.coin = p.coin and g.bq >= p.b
                        left join first_ f on f.a = g.a and f.coin = g.coin""").df()
    out = {}
    for coin in COINS:
        m = M[coin]; x = df[df.coin == coin]; b0 = m["b"][0]
        i = (x.bq.to_numpy() - b0).astype(np.int64); val = x.pos.to_numpy() * m["c"][i]
        nl = np.zeros(len(m["b"])); ns = np.zeros(len(m["b"]))
        np.add.at(nl, i, val >= 100); np.add.at(ns, i, val <= -100)
        out[f"{coin}_nl"] = nl; out[f"{coin}_ns"] = ns
    np.savez(OUT, **out); print({k: float(v.sum()) for k, v in out.items()})


if __name__ == "__main__":
    build()
