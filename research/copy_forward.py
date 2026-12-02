"""Forward test of docs/copy-forward-prereg.md: log position changes of a frozen copy set from the live snapshots.

  python -m research.copy_forward --freeze   draw the copy set once (refuses if it exists)
  python -m research.copy_forward --log      append position changes since the last logged row (called from scripts/publish_pages.sh)
  python -m research.copy_forward --status   counts only: wallets, rows, entry events so far (no simulation, no result)
The simulation (--evaluate) is added and committed before the first read on 1 Apr 2027.
"""
from __future__ import annotations
import argparse, hashlib, json, sqlite3, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
OUT = ROOT / "data/copy_forward"; FROZEN = OUT / "frozen.json"; LOGF = OUT / "pos.jsonl"; LAST = OUT / "last.json"
STATE = ROOT / "data/fastbt_cache/signals_state.json"; COINS = ("HYPE", "SOL"); FLAT = 100.0; ENTRY = 2000.0; MOVE = 0.05


def freeze() -> None:
    if FROZEN.exists(): sys.exit("Already frozen; not redrawing.")
    from research.signals_now import tracked
    from research.meter_v3 import voters_and_counts
    ver, _ = tracked(); voters, _ = voters_and_counts()
    skip = set((ROOT / "private/exclude_addrs.txt").read_text().split()) if (ROOT / "private/exclude_addrs.txt").exists() else set()
    s = sorted(a for a in ver if a in voters and a not in skip)
    OUT.mkdir(parents=True, exist_ok=True)
    FROZEN.write_text(json.dumps({"prereg": "docs/copy-forward-prereg.md", "frozen_unix": time.time(), "n": len(s), "sha256": hashlib.sha256(json.dumps(s).encode()).hexdigest(), "wallets": s}, indent=1))
    print(json.dumps({"copy_set": len(s), "tracked": len(ver), "dropped_by_v3_rules": len([a for a in ver if a not in voters])}))


def log() -> None:
    if not FROZEN.exists() or not STATE.exists(): return
    cs = json.loads(FROZEN.read_text())["wallets"]; st = json.loads(STATE.read_text()); pos, fa = st.get("pos") or {}, st.get("fetched_at") or {}
    last = json.loads(LAST.read_text()) if LAST.exists() else {}; rows = []
    for a in cs:
        if a not in pos or a not in fa: continue
        t = int(fa[a])
        for c in COINS:
            x = float(pos[a].get(c, 0.0)); x = 0.0 if abs(x) < FLAT else x; key = f"{a}|{c}"; p = last.get(key)
            if p is None:
                last[key] = [t, x]                    # first read: baseline only, never an entry event
                continue
            if t <= p[0]: continue
            if (x > 0) != (p[1] > 0) or (x == 0) != (p[1] == 0) or (x != 0 and abs(x - p[1]) / max(abs(p[1]), 1.0) > MOVE):
                rows.append({"t": t, "a": a, "coin": c, "usd": round(x), "prev_usd": round(p[1])})
            last[key] = [t, x]
    if rows:
        with LOGF.open("a") as f:
            for r in rows: f.write(json.dumps(r, separators=(",", ":")) + "\n")
    LAST.write_text(json.dumps(last, separators=(",", ":")))


def status() -> dict:
    n = sum(1 for _ in LOGF.open()) if LOGF.exists() else 0; ev = 0
    if LOGF.exists():
        for ln in LOGF.open():
            r = json.loads(ln); u, p = r["usd"], r["prev_usd"]
            if abs(u) >= ENTRY and (p == 0 or (u > 0) != (p > 0)): ev += 1
    d = {"copy_set": json.loads(FROZEN.read_text())["n"] if FROZEN.exists() else 0, "logged_changes": n, "entry_events": ev, "note": "counts only; no simulation and no result before 1 Apr 2027"}
    print(json.dumps(d)); return d


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--freeze", action="store_true"); ap.add_argument("--log", action="store_true"); ap.add_argument("--status", action="store_true"); a = ap.parse_args()
    freeze() if a.freeze else log() if a.log else status() if a.status else None
