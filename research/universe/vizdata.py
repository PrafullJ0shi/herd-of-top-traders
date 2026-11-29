"""Writes site/data/viz.json: the verified and probable traders from the fastscan database (for the scatter chart and the trader table on the site),
the universe counts, and the out-of-sample backtest cells for the cell chart. Public handles are never added here; wallets are shown as short addresses. Measured values only."""
from __future__ import annotations
import json, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def build() -> dict:
    nodes = []
    db = ROOT / "data/universe/fastscan.sqlite"
    if db.exists():
        c = sqlite3.connect(db)
        for a, st, eq, pm, roi, hp, q in c.execute(
                "select address,status,equity,pnl_month,roi,hp,q from wallets where status in ('real_human','probable') and equity>0 order by roi desc limit 1000"):
            nodes.append({"a": f"{a[:6]}…{a[-4:]}", "t": "V" if st == "real_human" else "P", "eq": round(eq or 0), "pnl": round(pm or 0), "roi": round(roi or 0, 3),
                          "hp": round(hp, 3) if hp is not None else None, "q": round(q, 3) if q is not None else None})
    bars = []
    fb = ROOT / "site/data/final_backtest.json"
    if fb.exists():
        f = json.loads(fb.read_text())
        names = {"legacy_market": "Old rule", "quality_market": "Quality votes", "limit": "Final", "limit_ema": "Final + EMA", "limit_pool": "Final + pool", "limit_pool_ema": "Final + pool + EMA"}
        for vk, cells in f.get("cells", {}).items():
            for ck, v in cells.items():
                o = v.get("oos") or {}
                if o.get("n"):
                    bars.append({"v": names.get(vk, vk), "c": ck, "ret": round(o["ret"], 4), "n": o["n"]})
    meta = {}
    if db.exists():
        c = sqlite3.connect(db)
        meta = {"universe": c.execute("select count(*) from wallets").fetchone()[0], "verified": c.execute("select count(*) from wallets where status='real_human'").fetchone()[0],
                "probable": c.execute("select count(*) from wallets where status='probable'").fetchone()[0],
                "hf_candidates": c.execute("select count(*) from wallets where sources like '%hf:reservoir%' and stage<9").fetchone()[0]}
    return {"meta": meta, "nodes": nodes, "bars": bars, "window_days": (json.loads(fb.read_text()).get("window_days") if fb.exists() else None)}


def main() -> None:
    d = build()
    s = json.dumps(d, separators=(",", ":"))
    (ROOT / "site/data/viz.json").write_text(s)
    print("viz", len(d["nodes"]), "nodes", len(d["bars"]), "bars", len(s), "bytes")


if __name__ == "__main__":
    main()
