"""Verified traders meter: long / short / doing nothing across every verified wallet.

Separate from the live meter v1-30 and from the preregistered v3 meter. Counts only.
Paper / untested, not advice. Public output has no wallet addresses.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

COINS = ("HYPE", "SOL")
NAME = "Verified traders meter"
LABEL = "paper / untested, not advice"
IST = timezone(timedelta(hours=5, minutes=30))
PRIVATE_DIR = Path("/workspace/herd-private/verified_daily")
DB = ROOT / "data/universe/fastscan.sqlite"
AV_JSON = ROOT / "data/all_verified_holders.json"
OUT = ROOT / "data/verified_meter.json"
SITE_OUT = ROOT / "site/data/verified_meter.json"
NOTE = (
    "Counts every fastscan real_human and probable wallet (the all_verified_holders set), "
    "not only the preregistered HYPE or SOL set used by the live meter. "
    "This is not a BUY or SELL call and is not an input to the live meter v1-30 or the preregistered v3 meter. "
    "Wallets not yet read are pending, not flat. Paper and untested, not advice."
)


def ist_dt(unix: float | None = None) -> datetime:
    if unix is None:
        return datetime.now(IST)
    return datetime.fromtimestamp(unix, IST)


def ist_fmt(unix: float | None = None) -> str:
    return ist_dt(unix).strftime("%d %b, %H:%M IST")


def _share(n: int, tot: int) -> float | None:
    return round(n / tot, 4) if tot else None


def from_all_verified(av: dict) -> dict:
    """Build the public meter object from an all_verified_holders record. No addresses."""
    wallets = int(av["wallets"])
    coins = {}
    for c in COINS:
        st = av[c]
        tot = int(st.get("tier_total") or wallets)
        pending = int(st.get("pending") or 0)
        coins[c] = {
            "long": int(st["long"]),
            "short": int(st["short"]),
            "flat": int(st["flat"]),
            "pending": pending,
            "long_usd": int(st["long_usd"]),
            "short_usd": int(st["short_usd"]),
            "net_usd": int(st["net_usd"]),
            "long_share": _share(int(st["long"]), tot),
            "short_share": _share(int(st["short"]), tot),
            "flat_share": _share(int(st["flat"]), tot),
            "pending_share": _share(pending, tot),
            "holders": int(st.get("voters") or (st["long"] + st["short"])),
            "share_of_holders_long": st.get("p_long"),
            "cached": int(st.get("cached") if st.get("cached") is not None else tot - pending),
        }
    unix = av.get("updated_unix")
    built = av.get("updated_ist") or av.get("built_at_ist") or ist_fmt(unix)
    return {
        "name": NAME,
        "label": LABEL,
        "note": NOTE,
        "built_at_ist": built,
        "built_at_unix": unix,
        "wallets": wallets,
        "strict": int(av.get("strict") or 0),
        "probable": int(av.get("probable") or 0),
        "cached": int(av.get("cached") or 0),
        "pending": int(av.get("pending") or 0),
        "source": "all_verified_holders",
        "coins": coins,
    }


def load_all_verified(path: Path | None = None) -> dict:
    p = path or AV_JSON
    return json.loads(p.read_text())


def status_map(db: Path | None = None) -> dict[str, str]:
    path = db or DB
    if not path.exists():
        return {}
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
        try:
            rows = con.execute(
                "select address, status from wallets where status in ('real_human','probable')"
            ).fetchall()
        finally:
            con.close()
    except Exception:  # noqa: BLE001
        return {}
    return {a: s for a, s in rows}


def record_daily(meter: dict, statuses: dict[str, str], private_dir: Path | None = None) -> dict:
    """Private daily line and new-wallet ids. Never written to the public repo or site/."""
    d = Path(private_dir or PRIVATE_DIR)
    d.mkdir(parents=True, exist_ok=True)
    (d / "snapshots").mkdir(exist_ok=True)
    unix = meter.get("built_at_unix")
    when = ist_dt(unix)
    today = when.strftime("%Y-%m-%d")
    addrs = dict(statuses)
    current_path = d / "current.json"
    prev = json.loads(current_path.read_text()) if current_path.exists() else {}
    prev_addrs = set((prev.get("addrs") or {}).keys())
    newly = sorted(a for a in addrs if a not in prev_addrs) if prev_addrs else []
    dropped = sorted(a for a in prev_addrs if a not in addrs)

    if newly:
        with (d / "new_wallets.jsonl").open("a") as f:
            for a in newly:
                f.write(json.dumps({
                    "date": today,
                    "ist": meter.get("built_at_ist"),
                    "address": a,
                    "status": addrs.get(a),
                }) + "\n")

    current = {
        "date": today,
        "updated_ist": meter.get("built_at_ist"),
        "wallets": meter["wallets"],
        "strict": meter["strict"],
        "probable": meter["probable"],
        "addrs": addrs,
    }
    current_path.write_text(json.dumps(current, separators=(",", ":")))
    (d / "snapshots" / f"{today}.json").write_text(json.dumps({
        "date": today,
        "wallets": meter["wallets"],
        "strict": meter["strict"],
        "probable": meter["probable"],
        "addrs": addrs,
    }, separators=(",", ":")))

    prev_day = None
    for p in sorted((d / "snapshots").glob("????-??-??.json")):
        if p.stem < today:
            prev_day = p
    added_since_prev = None
    prev_total = None
    if prev_day is not None:
        y = json.loads(prev_day.read_text())
        prev_total = y.get("wallets")
        added_since_prev = len(set(addrs) - set((y.get("addrs") or {}).keys()))

    line = {
        "date": today,
        "ist": meter.get("built_at_ist"),
        "verified_total": meter["wallets"],
        "strict": meter["strict"],
        "probable": meter["probable"],
        "added_since_previous_day": added_since_prev,
        "previous_day": prev_day.stem if prev_day is not None else None,
        "previous_total": prev_total,
        "dropped_since_previous_day": (
            len(set((json.loads(prev_day.read_text()).get("addrs") or {}).keys()) - set(addrs))
            if prev_day is not None else None
        ),
        "new_since_last_write": len(newly) if prev_addrs else None,
        "dropped_since_last_write": len(dropped) if prev_addrs else None,
        "first_snapshot": prev_day is None and not prev_addrs,
    }
    daily = d / "daily.jsonl"
    rows = []
    if daily.exists():
        rows = [json.loads(x) for x in daily.read_text().splitlines() if x.strip()]
    if rows and rows[-1].get("date") == today:
        rows[-1] = line
    else:
        rows.append(line)
    daily.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
    return line


def write_public(meter: dict) -> None:
    text = json.dumps(meter, indent=1, ensure_ascii=False) + "\n"
    for p in (OUT, SITE_OUT):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def matches_signals_now(meter: dict, signals: dict) -> list[str]:
    """Return a list of mismatch descriptions; empty means the numbers agree."""
    bad = []
    av = signals.get("all_verified_holders") or {}
    if av.get("wallets") != meter.get("wallets"):
        bad.append(f"wallets {meter.get('wallets')} != signals_now {av.get('wallets')}")
    for c in COINS:
        src = (signals.get("coins") or {}).get(c, {}).get("all_verified_holders") or av.get(c) or {}
        dst = meter["coins"][c]
        for k, sk in (("long", "long"), ("short", "short"), ("flat", "flat"),
                      ("long_usd", "long_usd"), ("short_usd", "short_usd"), ("net_usd", "net_usd")):
            if src.get(sk) is not None and dst.get(k) != src.get(sk):
                bad.append(f"{c} {k} {dst.get(k)} != {src.get(sk)}")
    return bad


def publish(av: dict | None = None, private_dir: Path | None = None, statuses: dict[str, str] | None = None, log_private: bool = True) -> dict:
    if av is None:
        av = load_all_verified()
    meter = from_all_verified(av)
    write_public(meter)
    if log_private:
        if statuses is None:
            statuses = status_map()
        if statuses:
            record_daily(meter, statuses, private_dir=private_dir)
    return meter


def main() -> None:
    meter = publish()
    sig_path = ROOT / "data/signals_now.json"
    extra = ""
    if sig_path.exists():
        bad = matches_signals_now(meter, json.loads(sig_path.read_text()))
        extra = " matches signals_now" if not bad else " MISMATCH: " + "; ".join(bad)
    print(json.dumps({
        "name": meter["name"],
        "wallets": meter["wallets"],
        "strict": meter["strict"],
        "probable": meter["probable"],
        "built_at_ist": meter["built_at_ist"],
        "HYPE": {k: meter["coins"]["HYPE"][k] for k in ("long", "short", "flat", "long_usd", "short_usd", "net_usd")},
        "SOL": {k: meter["coins"]["SOL"][k] for k in ("long", "short", "flat", "long_usd", "short_usd", "net_usd")},
        "check": extra.strip() or "ok",
    }, separators=(",", ":")))


if __name__ == "__main__":
    main()
