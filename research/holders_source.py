"""Holders of HYPE, UBTC, UETH and USOL on Hyperliquid spot (public Hypurrscan holder lists) as a fastscan address source.

Keeps holders whose balance is worth at least $2,000 at the current perp mid (the same floor as stage A), so the queue
is not flooded with dust. Writes data/universe/holders_<TOKEN>.txt and data/universe/holders.json. Address lists only:
every wallet still has to pass the unchanged stage A/B/C checks. Run: .venv/bin/python -m research.holders_source
"""
from __future__ import annotations
import json, time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]; U = ROOT / "data/universe"
TOKENS = {"HYPE": "HYPE", "UBTC": "BTC", "UETH": "ETH", "USOL": "SOL"}
MIN_USD = 2000.0


def main() -> None:
    mids = httpx.post("https://api.hyperliquid.xyz/info", json={"type": "allMids"}, timeout=30).json()
    out = {"updated_unix": time.time(), "min_usd": MIN_USD, "tokens": {}}
    for tok, perp in TOKENS.items():
        px = float(mids[perp]); d = httpx.get(f"https://api.hypurrscan.io/holders/{tok}", timeout=120).json()
        h = d.get("holders") or {}
        keep = sorted(a.lower() for a, bal in h.items() if a.startswith("0x") and len(a) == 42 and float(bal) * px >= MIN_USD)
        (U / f"holders_{tok}.txt").write_text("\n".join(keep) + "\n")
        out["tokens"][tok] = {"holders": len(h), "kept_ge_2k": len(keep), "px": px}
        print(tok, len(h), len(keep), flush=True); time.sleep(2)
    (U / "holders.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
