"""Relative-value family: HYPE vs SOL spread (dollar-neutral, each leg at LEV/2... gross LEV), 4h bars, fade or follow the spread z-score."""
import json, math, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "edge"))
import long_lab as LL, stats as S

H, So = LL.load("HYPE"), LL.load("SOL")
mt = {int(t): i for i, t in enumerate(So["t"])}
ix = [(i, mt[int(t)]) for i, t in enumerate(H["t"]) if int(t) in mt]
hi = np.array([a for a, _ in ix]); si = np.array([b for _, b in ix])
t = H["t"][hi]; ch, cs = H["c"][hi], So["c"][si]
sp = np.log(ch / cs); rh = np.concatenate([[0], ch[1:] / ch[:-1] - 1]); rs = np.concatenate([[0], cs[1:] / cs[:-1] - 1])
fh = H["fund"][hi]; fs = So["fund"][si]
n = len(t); out = {}
def run(nwin, thr, sgn, exit_z=0.5):
    z = np.full(n, np.nan)
    for i in range(nwin, n):
        w = sp[i - nwin:i]; z[i] = (sp[i] - w.mean()) / max(1e-12, w.std())
    pos = np.zeros(n, int); p = 0
    for i in range(n):
        if p != 0 and abs(z[i]) < exit_z: p = 0
        if p == 0 and not np.isnan(z[i]) and abs(z[i]) >= thr: p = int(-sgn * np.sign(z[i]))     # sgn=+1 fade (short the rich leg), -1 follow
        pos[i] = p
    pp = np.concatenate([[0], pos[:-1]]); prev = np.concatenate([[0], pp[:-1]])
    # pp=+1: long HYPE short SOL. Each leg half of gross LEV.
    gross = LL.LEV / 2 * (pp * (rh - rs) - pp * (fh - fs))
    cost = LL.LEV / 2 * ((LL.FEE + LL.SLIP["HYPE"]) + (LL.FEE + LL.SLIP["SOL"])) * np.abs(pp - prev)
    return gross - cost, int(((pp != prev) & (pp != 0)).sum())
oos = int(np.searchsorted(t, LL.OOS_START)); res = {}
series = {}
for nwin in (30, 60):
    for thr in (2.0, 2.5):
        for sgn, nm in ((1, "fade"), (-1, "follow")):
            r, tr = run(nwin, thr, sgn); series[f"pair_{nm}_n{nwin}_z{thr}"] = r[oos:]
            st = LL.stats(r[oos:]); st["trades"] = tr; st["train_sharpe"] = LL.stats(r[:oos])["sharpe"]; res[f"pair_{nm}_n{nwin}_z{thr}"] = st
names = list(series); Dm = np.stack([series[k] for k in names], 1)
rc = S.reality_check(Dm, n_boot=1000, block=18)
per = Dm.mean(0) / np.maximum(Dm.std(0), 1e-12); kb = int(np.argmax(per))
res_out = {"variants": res, "reality": {"n_variants": len(names), "reality_check_p": rc, "best": names[kb]}}
(HERE / "pairs.json").write_text(json.dumps(res_out, default=float))
for k, v in res.items(): print(k, round(v["sharpe"], 2), round(v["growth"], 1), v["trades"], "train", round(v["train_sharpe"], 2))
print(res_out["reality"])
