"""Fresh address sources for the fastscan universe. Writes list files that
research.fastscan ingest picks up; does not open the live SQLite file for writes.

Sources:
  - recent large public trades (info API recentTrades, every perp coin)
  - vault leaders and depositors of more open non-HLP vaults (same rules as widen_sources)
  - public_wallets.json and kols.json (already curated, copied into a list file)
  - a check for a newer Reservoir day on Hugging Face (no download here)

Run: .venv/bin/python -m research.intake_more
Gentle on the info API: one vaultDetails call at a time with a short pause.
"""
from __future__ import annotations

import json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
IST = timezone(timedelta(hours=5, minutes=30))
INFO = "https://api.hyperliquid.xyz/info"
VAULTS = "https://stats-data.hyperliquid.xyz/Mainnet/vaults"
UA = {"User-Agent": "herd-of-top-traders/0.1 (+https://github.com/PrafullJ0shi/herd-of-top-traders)"}
HLP_MARK = ("hlp", "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303", "0x677d831aef5328190852e24f13c46cac05f984e7")
MAX_VAULTS = 200
LARGE_NTL = 5_000.0  # notional in USD; recentTrades only returns about 10 prints per coin


def fnum(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def is_addr(a: str) -> bool:
    a = (a or "").lower()
    return a.startswith("0x") and len(a) == 42


def write_txt(path: Path, addrs) -> int:
    clean = sorted({a.lower() for a in addrs if is_addr(a)})
    path.write_text("\n".join(clean) + ("\n" if clean else ""))
    return len(clean)


def coins(client: httpx.Client) -> list[str]:
    uni = client.post(INFO, json={"type": "meta"}, timeout=30).json()["universe"]
    return [a["name"] for a in uni if not a.get("isDelisted")]


def large_trades(client: httpx.Client) -> tuple[set[str], dict]:
    names = coins(client)
    found: set[str] = set()
    trades = 0
    large = 0
    for i, coin in enumerate(names, 1):
        try:
            rows = client.post(INFO, json={"type": "recentTrades", "coin": coin}, timeout=30).json()
        except Exception:
            time.sleep(0.4)
            continue
        if not isinstance(rows, list):
            continue
        for t in rows:
            trades += 1
            px, sz = fnum(t.get("px")), fnum(t.get("sz"))
            ntl = px * sz
            users = t.get("users") or []
            if ntl >= LARGE_NTL:
                large += 1
                for u in users:
                    if is_addr(u):
                        found.add(u.lower())
        if i % 40 == 0:
            time.sleep(0.2)
    return found, {"coins": len(names), "trades_seen": trades, "large_trades": large, "min_notional": LARGE_NTL, "addresses": len(found)}


def vaults(client: httpx.Client) -> tuple[set[str], set[str], dict]:
    vs = client.get(VAULTS, timeout=90).json()
    open_vs = []
    for v in vs:
        s = v.get("summary") or {}
        if s.get("isClosed"):
            continue
        name = (s.get("name") or "").lower()
        leader = (s.get("leader") or "").lower()
        addr = (s.get("vaultAddress") or "").lower()
        if "hlp" in name or leader in HLP_MARK or addr in HLP_MARK:
            continue
        open_vs.append((fnum(s.get("tvl")), s))
    open_vs.sort(reverse=True, key=lambda x: x[0])
    picked = [s for _, s in open_vs[:MAX_VAULTS]]
    followers, leaders = set(), set()
    ok = 0
    for i, s in enumerate(picked, 1):
        if is_addr(s.get("leader") or ""):
            leaders.add(s["leader"].lower())
        try:
            d = client.post(INFO, json={"type": "vaultDetails", "vaultAddress": s["vaultAddress"]}, timeout=60).json()
        except Exception:
            time.sleep(0.8)
            continue
        if not isinstance(d, dict):
            continue
        ok += 1
        for f in d.get("followers") or []:
            u = (f.get("user") or "").lower()
            if is_addr(u):
                followers.add(u)
        time.sleep(0.25)
    return followers, leaders, {"vaults_queried": ok, "open_non_hlp": len(open_vs), "capped_at": MAX_VAULTS, "depositors": len(followers), "leaders": len(leaders)}


def curated() -> set[str]:
    out: set[str] = set()
    pw = ROOT / "data/public_wallets.json"
    if pw.exists():
        for e in json.loads(pw.read_text()).get("rows") or []:
            if is_addr(e.get("address") or ""):
                out.add(e["address"].lower())
    kf = ROOT / "data/kols.json"
    if kf.exists():
        for e in json.loads(kf.read_text()).get("entries") or []:
            if is_addr(e.get("address") or ""):
                out.add(e["address"].lower())
    pt = ROOT / "data/public_traders.json"
    if pt.exists():
        rows = json.loads(pt.read_text())
        if isinstance(rows, dict):
            rows = rows.get("rows") or rows.get("entries") or []
        for e in rows:
            a = e.get("address") if isinstance(e, dict) else ""
            if is_addr(a or ""):
                out.add(a.lower())
    return out


def newest_hf_day() -> str | None:
    try:
        r = httpx.get("https://huggingface.co/api/datasets/Hydromancer/hyperliquid-reservoir/tree/main/fills_perp/hyperliquid", timeout=60).json()
        return max(x["path"].rsplit("_", 1)[1][:10] for x in r if x.get("path", "").endswith(".parquet"))
    except Exception:
        return None


def known_count() -> int:
    import sqlite3
    db = U / "fastscan.sqlite"
    if not db.exists():
        return 0
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    n = c.execute("select count(*) from wallets").fetchone()[0]
    c.close()
    return n


def main() -> None:
    U.mkdir(parents=True, exist_ok=True)
    stats = {"updated_ist": datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)"), "updated_unix": time.time(), "universe_known": known_count()}
    with httpx.Client(headers=UA, follow_redirects=True, timeout=60) as client:
        large, st = large_trades(client)
        write_txt(U / "large_trades.txt", large)
        stats["large_trades"] = st
        # merge with any previous vault list
        prev = set((U / "vault_depositors.txt").read_text().split()) if (U / "vault_depositors.txt").exists() else set()
        fol, lead, vst = vaults(client)
        n_vault = write_txt(U / "vault_depositors.txt", prev | fol | lead)
        vst["addresses_written"] = n_vault
        vst["new_vs_previous_file"] = len((fol | lead) - prev)
        stats["vaults"] = vst
    cur = curated()
    stats["curated_public"] = write_txt(U / "curated_public.txt", cur)
    # one intake file for anything new this run (large trades + new vault addresses)
    intake = set(large) | fol | lead | cur
    stats["intake_written"] = write_txt(U / "intake_addrs.txt", intake)
    hf = newest_hf_day()
    local = None
    days = sorted((ROOT / "data/hf").glob("fills_*.parquet"))
    if days:
        local = days[-1].stem[-10:]
    stats["hf_newest_published"] = hf
    stats["hf_newest_local"] = local
    stats["hf_new_day_available"] = bool(hf and local and hf > local)
    (U / "intake_more.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1), flush=True)


if __name__ == "__main__":
    main()
