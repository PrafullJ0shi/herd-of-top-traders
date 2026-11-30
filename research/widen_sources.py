"""Widen the fastscan address list without touching the live SQLite file (the scanner owns that).

Sources:
  - leaderboard week and all-time windows (profitable in that window, equity at least the census floor)
  - vault depositors (followers) of the largest open non-HLP vaults, plus their leaders

Writes address lists that research.fastscan ingest will pick up, and data/widen_stats.json.
Run: .venv/bin/python -m research.widen_sources
"""
from __future__ import annotations
import json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
IST = timezone(timedelta(hours=5, minutes=30))
LEADERBOARD = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
VAULTS = "https://stats-data.hyperliquid.xyz/Mainnet/vaults"
INFO = "https://api.hyperliquid.xyz/info"
MIN_EQ = 2000.0
HLP_MARK = ("hlp", "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303", "0x677d831aef5328190852e24f13c46cac05f984e7")
MAX_VAULTS = 400


def fnum(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def is_hlp(summary: dict) -> bool:
    name = (summary.get("name") or "").lower()
    leader = (summary.get("leader") or "").lower()
    addr = (summary.get("vaultAddress") or "").lower()
    if "hlp" in name:
        return True
    return leader in HLP_MARK or addr in HLP_MARK


def known_addresses() -> set[str]:
    import sqlite3
    db = U / "fastscan.sqlite"
    if not db.exists():
        return set()
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    return {r[0] for r in c.execute("select address from wallets")}


def write_txt(path: Path, addrs):
    clean = sorted(set(a.lower() for a in addrs if a and a.startswith("0x") and len(a) == 42))
    path.write_text("\n".join(clean) + ("\n" if clean else ""))
    return len(clean)


def leaderboard_windows(rows):
    week, alltime, month_ok = set(), set(), set()
    for r in rows:
        a = (r.get("ethAddress") or "").lower()
        if not a:
            continue
        eq = fnum(r.get("accountValue"))
        if eq < MIN_EQ:
            continue
        w = dict(r.get("windowPerformances") or [])
        if fnum((w.get("month") or {}).get("pnl")) > 0:
            month_ok.add(a)
        if fnum((w.get("week") or {}).get("pnl")) > 0:
            week.add(a)
        if fnum((w.get("allTime") or {}).get("pnl")) > 0:
            alltime.add(a)
    return week, alltime, month_ok


def vault_depositors(n_vaults=MAX_VAULTS):
    vs = httpx.get(VAULTS, timeout=90).json()
    open_vs = []
    for v in vs:
        s = v.get("summary") or {}
        if s.get("isClosed") or is_hlp(s):
            continue
        open_vs.append((fnum(s.get("tvl")), s))
    open_vs.sort(reverse=True, key=lambda x: x[0])
    picked = [s for _, s in open_vs[:n_vaults]]
    followers, leaders = set(), set()
    ok = 0
    for i, s in enumerate(picked, 1):
        leaders.add((s.get("leader") or "").lower())
        try:
            d = httpx.post(INFO, json={"type": "vaultDetails", "vaultAddress": s["vaultAddress"]}, timeout=60).json()
        except Exception as exc:  # noqa: BLE001
            print("vault fail", s.get("vaultAddress"), exc, flush=True)
            time.sleep(1)
            continue
        if not isinstance(d, dict):
            continue
        ok += 1
        for f in d.get("followers") or []:
            u = (f.get("user") or "").lower()
            if u.startswith("0x"):
                followers.add(u)
        if i % 10 == 0:
            print(f"vaults {i}/{len(picked)} followers so far {len(followers)}", flush=True)
        time.sleep(0.25)  # gentle; vaultDetails is a light info call
    return followers, leaders, ok, len(open_vs)


def main():
    known = known_addresses()
    print("known", len(known), flush=True)
    rows = httpx.get(LEADERBOARD, timeout=90).json()["leaderboardRows"]
    week, alltime, month_ok = leaderboard_windows(rows)
    week_only = week - month_ok
    all_only = alltime - month_ok
    write_txt(U / "extra_week.txt", week)
    write_txt(U / "extra_alltime.txt", alltime)
    print("week profitable & >=$2k", len(week), "of which not month-green", len(week_only), "new to db", len(week - known), flush=True)
    print("all-time profitable & >=$2k", len(alltime), "of which not month-green", len(all_only), "new to db", len(alltime - known), flush=True)
    followers, leaders, n_ok, n_open = vault_depositors()
    prev = set()
    vf = U / "vault_depositors.txt"
    if vf.exists():
        prev = {a.lower() for a in vf.read_text().split() if a}
    n_vault = write_txt(vf, prev | followers | leaders)
    new_f = (followers | leaders) - known
    print("vault depositors", len(followers), "new", len(new_f), "leaders", len(leaders), "vaults ok", n_ok, "open non-HLP", n_open, flush=True)
    stats = {
        "updated_ist": datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)"),
        "updated_unix": time.time(),
        "known_before": len(known),
        "leaderboard_rows": len(rows),
        "week_profitable_ge_2k": len(week),
        "week_not_month_green": len(week_only),
        "week_new_to_db": len(week - known),
        "alltime_profitable_ge_2k": len(alltime),
        "alltime_not_month_green": len(all_only),
        "alltime_new_to_db": len(alltime - known),
        "vault_depositors": len(followers),
        "vault_depositors_new_to_db": len(new_f),
        "vaults_queried": n_ok,
        "open_non_hlp_vaults": n_open,
        "addresses_written": n_vault,
        "new_vs_previous_file": len((followers | leaders) - prev),
        "note": "Address lists only. Wallets still have to pass the same stage A/B/C human checks. HLP and closed vaults were skipped.",
    }
    (ROOT / "data/widen_stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1), flush=True)


if __name__ == "__main__":
    main()
