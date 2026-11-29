"""Does past profit persist? Out-of-sample test on the public Hugging Face fill files (Hydromancer Reservoir, CC BY 4.0).
Window A = the first 15 of the last 30 days, window B = the next 15. Wallets are picked on A only with the bulk rules (research/bulkscan_hf.py),
then judged on B. Compared with all wallets that traded on both windows (the 'anyone' baseline) and with the wallets that were only green by luck in A.
Realised PnL after fees (funding excluded). Writes data/universe/hf_persistence.json."""
from __future__ import annotations
import json
from pathlib import Path
import duckdb, numpy as np

ROOT = Path(__file__).resolve().parents[1]
files = sorted((ROOT / "data/hf").glob("fills_*.parquet"))[-30:]
A, B = files[:15], files[15:]
q = lambda fs: "[" + ", ".join(f"'{f}'" for f in fs) + "]"
SQL = """with f as (select address, cast(timestamp as date) d, cast(realized_pnl as double) - cast(fee as double) net, cast(price*size as double) ntl from read_parquet({g})),
dd as (select address, d, count(*) n, sum(net) net, sum(ntl) ntl from f group by 1,2)
select address, count(*) ndays, sum(n) fills, sum(net) net, sum(ntl) vol, avg(net) mn, stddev_samp(net) sd, avg((net>0)::int) green from dd group by 1"""
con = duckdb.connect(); con.execute("set threads to 8")
def load(fs):
    return {r[0]: dict(days=r[1], fills=r[2], net=r[3], vol=r[4], t=(r[5] / (r[6] / np.sqrt(r[1])) if r[6] and r[6] > 0 else 0.0), green=r[7]) for r in con.execute(SQL.format(g=q(fs))).fetchall()}
a, b = load(A), load(B)
both = [k for k in a if k in b]
def ok(w):
    fpd = w["fills"] / w["days"]
    return fpd <= 300 and w["days"] >= 4 and w["vol"] >= 50_000
def stats(keys):
    n = np.array([b[k]["net"] for k in keys]); r = np.array([b[k]["net"] / max(b[k]["vol"], 1) * 1e4 for k in keys])
    return {"n": len(keys), "share_green_in_B": float((n > 0).mean()), "median_net_B_usd": float(np.median(n)), "mean_net_B_usd": float(n.mean()), "median_bps_of_volume_B": float(np.median(r))}
base = [k for k in both if ok(a[k]) and ok(b[k])]
sel = [k for k in base if a[k]["net"] > 0 and a[k]["green"] >= 0.55 and a[k]["t"] > 1.0]
top = sorted(sel, key=lambda k: -a[k]["t"])[:300]
rng = np.random.default_rng(7)
na = np.array([a[k]["net"] for k in base]); nb = np.array([b[k]["net"] for k in base])
def rank(x): return np.argsort(np.argsort(x)).astype(float)
rho = float(np.corrcoef(rank([a[k]["t"] for k in base]), rank([b[k]["t"] for k in base]))[0, 1])
out = {"window_A": [A[0].stem[-10:], A[-1].stem[-10:]], "window_B": [B[0].stem[-10:], B[-1].stem[-10:]],
       "wallets_A": len(a), "wallets_B": len(b), "in_both": len(both), "eligible_both": len(base),
       "anyone": stats(base), "picked_on_A_rules": stats(sel), "top300_by_t_on_A": stats(top),
       "spearman_t_A_vs_t_B": rho,
       "random_same_size_as_picked": [stats(list(rng.choice(base, len(sel), replace=False)))["share_green_in_B"] for _ in range(5)]}
(ROOT / "data/universe/hf_persistence.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
