"""Refresh equity and HYPE/SOL positions of the named public wallets in data/public_wallets.json.

The full harvest (research/social_addresses.py) runs rarely, but the meter reads these positions live (v1 input 16).
This re-reads only clearinghouseState (weight 2 per wallet, about 31 wallets) at most every 10 minutes and stamps
positions_updated_unix / positions_updated_ist. Names, sources and PnL figures are not touched.

Run:  .venv/bin/python -m research.public_positions
"""
from __future__ import annotations
import datetime as dt, json, time
from pathlib import Path
from research.social_addresses import info_post, parse_state

ROOT = Path(__file__).resolve().parents[1]; F = ROOT / "data/public_wallets.json"; MIN_AGE = 600
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def main() -> None:
    d = json.loads(F.read_text())
    if time.time() - float(d.get("positions_updated_unix") or 0) < MIN_AGE:
        print("public positions fresh"); return
    ok = 0
    for r in d.get("rows") or []:
        try:
            p = parse_state(info_post({"type": "clearinghouseState", "user": r["address"]}))
            r["positions"] = p["positions"]
            if p["equity"] is not None: r["equity"] = p["equity"]
            ok += 1
        except Exception:  # noqa: BLE001  keep the last read for this row
            pass
        time.sleep(0.2)
    if ok:
        now = time.time(); d["positions_updated_unix"] = now
        d["positions_updated_ist"] = dt.datetime.fromtimestamp(now, IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)")
        tmp = F.with_suffix(".tmp"); tmp.write_text(json.dumps(d, indent=1)); tmp.replace(F)
    print("public positions refreshed", ok)


if __name__ == "__main__":
    main()
