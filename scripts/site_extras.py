"""Copy data files the page needs into site/data in a slim, public form. Run by scripts/publish_pages.sh.

public_wallets.json: named public wallets (from research/social_addresses.py) with shortened addresses and live HYPE/SOL positions."""
import json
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
    out = {"updated_ist": d.get("updated_ist"), "updated_unix": d.get("updated_unix"), "note": "Public attributions only; ownership is not verified here. Account value and positions are live; 30-day figures as described in docs/public-wallets.md. No edge is claimed.", "rows": rows}
    (ROOT / "site" / "data" / "public_wallets.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    public_wallets()
    print("site extras written")
