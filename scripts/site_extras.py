"""Copy data files the page needs into site/data in a slim, public form. Run by scripts/publish_pages.sh.

public_wallets.json: named public wallets (from research/social_addresses.py) with shortened addresses and live HYPE/SOL positions.
research_sources_results.json: the three preregistered research-source tests (copied as is).
research_sources.json: the source catalog table from docs/research-sources.md, parsed into rows."""
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEEP = ("handle", "kind", "source_url", "confidence", "equity", "pnl_7d_lb", "pnl_30d_lb", "pnl_30d_after_fees", "win_rate", "fills_30d", "real_trader_tier")
POS = ("side", "szi", "entry", "leverage", "position_value", "unrealized_pnl")


def short(a):
    return f"{a[:6]}…{a[-4:]}" if a and len(a) > 12 else a


def public_wallets():
    src = ROOT / "data" / "public_wallets.json"
    if not src.exists():
        return
    d = json.loads(src.read_text())
    rows = []
    for r in d.get("rows", []):
        o = {k: r.get(k) for k in KEEP}
        o["a"] = short(r.get("address"))
        o["positions"] = {c: {k: p.get(k) for k in POS} for c, p in (r.get("positions") or {}).items() if c in ("HYPE", "SOL")}
        rows.append(o)
    out = {"updated_ist": d.get("updated_ist"), "updated_unix": d.get("updated_unix"), "positions_updated_ist": d.get("positions_updated_ist"), "positions_updated_unix": d.get("positions_updated_unix"), "note": "Public attributions only; ownership is not verified here. Account value and positions are live; 30-day figures as described in docs/public-wallets.md. No edge is claimed.", "rows": rows}
    (ROOT / "site" / "data" / "public_wallets.json").write_text(json.dumps(out, separators=(",", ":")))


def research_sources():
    res = ROOT / "data" / "research_sources_results.json"
    if res.exists():
        shutil.copyfile(res, ROOT / "site" / "data" / "research_sources_results.json")
    ev3 = ROOT / "data" / "edge_v3.json"   # edge v3 (preregistered): slim copy for the tests fold
    if ev3.exists():
        e = json.loads(ev3.read_text())
        slim = {"n_trials": e.get("n_trials"), "dev_n": len(e.get("dev") or {}), "picks": e.get("picks"),
                "dev_bh_q10": sum(1 for v in (e.get("dev") or {}).values() if v.get("bh_q10")),
                "holdout": {k: {kk: v.get(kk) for kk in ("trades", "hit", "mean_R", "total_R", "p", "dsr", "pass")} for k, v in (e.get("holdout") or {}).items()}}
        (ROOT / "site" / "data" / "edge_v3.json").write_text(json.dumps(slim))
    doc = ROOT / "docs" / "research-sources.md"
    if not doc.exists():
        return
    text = doc.read_text()
    m = re.search(r"^## Catalog.*?$(.*?)^## ", text, flags=re.S | re.M)
    if not m:
        return
    link = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
    rows = []
    for line in m.group(1).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 7 or not cells[0].isdigit():
            continue
        links = link.findall(cells[2])
        rows.append({
            "n": int(cells[0]), "name": re.sub(r"[*`]", "", cells[1]),
            "links": [{"label": a, "url": u} for a, u in links if u.startswith("http")],
            "what": re.sub(r"[*`]", "", link.sub(r"\1", cells[3])), "licence": re.sub(r"[*`]", "", cells[4]),
            "use": re.sub(r"[*`]", "", link.sub(r"\1", cells[5])), "priority": re.sub(r"[*`]", "", cells[6]),
        })
    written = re.search(r"Written ([^.]+)\.", text)
    out = {"written": written.group(1) if written else None, "doc": "docs/research-sources.md", "rows": rows}
    (ROOT / "site" / "data" / "research_sources.json").write_text(json.dumps(out, separators=(",", ":")))


def verified_meter():
    src = ROOT / "data" / "verified_meter.json"
    if src.exists():
        shutil.copyfile(src, ROOT / "site" / "data" / "verified_meter.json")


if __name__ == "__main__":
    public_wallets()
    research_sources()
    verified_meter()
    print("site extras written")
