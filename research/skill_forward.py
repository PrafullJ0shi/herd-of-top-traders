"""Forward test of docs/skill-forward-prereg.md: do verified traders stay profitable (3 Dec 2026 to 2 Feb 2027)?

  python -m research.skill_forward --freeze      draw the two frozen lists once (refuses if they exist)
  python -m research.skill_forward --baseline    read portfolio for every frozen wallet once, slowly, resumable
  python -m research.skill_forward --evaluate    single end read and the pass rule; refuses before 2 Feb 2027 00:00 UTC
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, random, sqlite3, sys, time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/skill_forward"; FROZEN = OUT / "frozen.json"; BASE = OUT / "baseline.json"; RESULT = OUT / "result.json"
EVAL_AT = dt.datetime(2027, 2, 2, tzinfo=dt.timezone.utc).timestamp(); N = 400; FLOOR = 2000.0; PAUSE = 6.0
URL = "https://api.hyperliquid.xyz/info"; PRIVATE = ROOT / "private/exclude_addrs.txt"


def freeze() -> None:
    if FROZEN.exists(): sys.exit("Already frozen; not redrawing.")
    c = sqlite3.connect(f"file:{ROOT}/data/universe/fastscan.sqlite?mode=ro", uri=True, timeout=60)
    skip = set(PRIVATE.read_text().split()) if PRIVATE.exists() else set()
    ver = sorted(a for (a,) in c.execute("select address from wallets where status in ('real_human','probable')") if a not in skip)
    ctl = sorted(a for (a,) in c.execute("select address from wallets where status in ('C_fail','B_fail') and coalesce(equity,0)>=?", (FLOOR,)) if a not in skip)
    g = {"verified": sorted(random.Random(23).sample(ver, N)), "control": sorted(random.Random(29).sample(ctl, N))}
    body = json.dumps(g, sort_keys=True)
    OUT.mkdir(parents=True, exist_ok=True)
    FROZEN.write_text(json.dumps({"prereg": "docs/skill-forward-prereg.md", "frozen_unix": time.time(), "pool_sizes": {"verified": len(ver), "control": len(ctl)},
                                  "sha256": hashlib.sha256(body.encode()).hexdigest(), "groups": g}, indent=1))
    print(json.dumps({"verified_pool": len(ver), "control_pool": len(ctl)}))


def read(cl: httpx.Client, a: str) -> dict | None:
    for k in range(4):
        try:
            r = cl.post(URL, json={"type": "portfolio", "user": a}, timeout=30)
            if r.status_code == 429: time.sleep(20 * (k + 1)); continue
            r.raise_for_status(); d = dict(r.json()).get("allTime") or {}
            pnl = d.get("pnlHistory") or []; av = d.get("accountValueHistory") or []
            return {"pnl": float(pnl[-1][1]) if pnl else 0.0, "av": float(av[-1][1]) if av else 0.0, "t": time.time()}
        except Exception:  # noqa: BLE001
            time.sleep(10)
    return None


def run_reads(path: Path) -> None:
    g = json.loads(FROZEN.read_text())["groups"]; have = json.loads(path.read_text()) if path.exists() else {}
    with httpx.Client() as cl:
        for grp in ("verified", "control"):
            for a in g[grp]:
                if a in have: continue
                r = read(cl, a)
                if r is not None: have[a] = r; path.write_text(json.dumps(have))
                time.sleep(PAUSE)
    print(json.dumps({"read": len(have)}))


def evaluate() -> None:
    if RESULT.exists(): sys.exit("Already evaluated once; not rerunning.")
    if time.time() < EVAL_AT: sys.exit("Not before 2 Feb 2027 00:00 UTC (preregistered single read).")
    import numpy as np
    from scipy import stats
    end = OUT / "end.json"; run_reads(end)
    g = json.loads(FROZEN.read_text())["groups"]; b = json.loads(BASE.read_text()); e = json.loads(end.read_text()); res = {}
    for grp in ("verified", "control"):
        d = [(e[a]["pnl"] - b[a]["pnl"], max(b[a]["av"], FLOOR)) for a in g[grp] if a in b and a in e]
        act = [(x, x / v) for x, v in d if x != 0]
        res[grp] = {"with_reads": len(d), "dropped": len(g[grp]) - len(d), "active": len(act), "green": sum(1 for x, _ in act if x > 0),
                    "roi": [r for _, r in act]}
    v, c = res["verified"], res["control"]
    pv = v["green"] / v["active"] if v["active"] else 0; pc = c["green"] / c["active"] if c["active"] else 0
    p_bin = stats.binomtest(v["green"], v["active"], 0.5, alternative="greater").pvalue if v["active"] else 1.0
    pp = (v["green"] + c["green"]) / max(v["active"] + c["active"], 1); se = (pp * (1 - pp) * (1 / max(v["active"], 1) + 1 / max(c["active"], 1))) ** 0.5
    p_z = float(1 - stats.norm.cdf(((pv - pc) - 0.0) / se)) if se else 1.0
    p_mw = float(stats.mannwhitneyu(v["roi"], c["roi"], alternative="greater").pvalue) if v["roi"] and c["roi"] else 1.0
    mv, mc = (float(np.median(v["roi"])) if v["roi"] else None), (float(np.median(c["roi"])) if c["roi"] else None)
    checks = {"active_ge_100_each": v["active"] >= 100 and c["active"] >= 100, "verified_green_gt_50_p_lt_0.01": pv > 0.5 and p_bin < 0.01,
              "green_gap_ge_5pp_p_lt_0.01": (pv - pc) >= 0.05 and p_z < 0.01, "median_roi_gt_0_and_control_p_lt_0.01": mv is not None and mc is not None and mv > 0 and mv > mc and p_mw < 0.01}
    for k in res: res[k].pop("roi")
    out = {"prereg": "docs/skill-forward-prereg.md", "groups": res, "share_green": {"verified": pv, "control": pc}, "median_roi": {"verified": mv, "control": mc},
           "p": {"binomial": p_bin, "two_proportion": p_z, "mann_whitney": p_mw}, "checks": checks, "passed": all(checks.values())}
    RESULT.write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--freeze", action="store_true"); ap.add_argument("--baseline", action="store_true"); ap.add_argument("--evaluate", action="store_true")
    a = ap.parse_args()
    if a.freeze: freeze()
    elif a.baseline: run_reads(BASE)
    elif a.evaluate: evaluate()
