"""Private filter audit: wallets that passed the funnel (real_human or probable) but are left out of meter v3 as market-maker/hedging or fake/automated.

Output goes OUTSIDE the repository (default /workspace/herd-private/filter_audit.json) because it lists addresses. Does not change any rule.
Run:  .venv/bin/python -m research.filter_audit
"""
from __future__ import annotations
import collections, json, os, sqlite3, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from research.meter_v3 import MM, FAKE, first
OUT = Path(os.environ.get("HERD_PRIVATE", "/workspace/herd-private")) / "filter_audit.json"


def main() -> dict:
    q = json.loads((ROOT / "data/universe/state/quality.json").read_text()); q.update(json.loads((ROOT / "data/quality.json").read_text()))
    c = sqlite3.connect(f"file:{ROOT}/data/universe/fastscan.sqlite?mode=ro", uri=True, timeout=60)
    rows = c.execute("select address,status,hreason,nreason,equity from wallets where status in ('real_human','probable')").fetchall()
    groups = collections.defaultdict(list)
    for a, st, hr, nr, eq in rows:
        for r in ({first(hr), first(nr)} - {""}) & (MM | FAKE):
            groups[(("mm" if r in MM else "fake"), r)].append((a, st, eq))
    res = {"passed_funnel": len(rows), "groups": {}}
    for (kind, r), lst in groups.items():
        have = [q[a] for a, _, _ in lst if a in q]
        g = lambda f: [f(x) for x in have if f(x) is not None]
        fpd = g(lambda x: x["stats"].get("fills_per_day")); mk = g(lambda x: x.get("maker"))
        d = {"v3_group": kind, "wallets": len(lst), "strict": sum(1 for _, s, _ in lst if s == "real_human"), "probable": sum(1 for _, s, _ in lst if s == "probable"), "with_quality_detail": len(have),
             "median_fills_per_day": sorted(fpd)[len(fpd) // 2] if fpd else None, "median_maker_share": sorted(mk)[len(mk) // 2] if mk else None, "addresses": [a for a, _, _ in lst]}
        if r == "fill rate":
            clean = [x for x in have if x["stats"].get("fills_per_day", 1e9) < 200 and (x.get("human") or {}).get("sleep_run_h", 0) >= 4 and ((x.get("human") or {}).get("gap_cv") or 9) >= 0.9 and (x.get("human") or {}).get("size_repeat", 1) <= 0.35]
            d["under_200_fills_a_day_and_pass_every_other_human_test"] = len(clean)
            d["fills_per_day_buckets"] = dict(collections.Counter("100-150" if x < 150 else "150-300" if x < 300 else "300-1000" if x < 1000 else "1000+" for x in fpd))
        if r == "no sleep gap":
            d["sleep_run_3h_and_else_clean"] = sum(1 for x in have if (x.get("human") or {}).get("sleep_run_h", 0) >= 3 and x["stats"].get("fills_per_day", 999) <= 100 and ((x.get("human") or {}).get("gap_cv") or 9) >= 0.9)
        res["groups"][r] = d
    OUT.parent.mkdir(parents=True, exist_ok=True); OUT.write_text(json.dumps(res, indent=1))
    return {r: {k: v for k, v in d.items() if k != "addresses"} for r, d in res["groups"].items()}


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
