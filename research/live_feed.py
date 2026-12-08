"""Live move-watch for verified, profitable, and (on leftover budget) universe wallets.

Diffs clearinghouseState sizes (not mark-to-market value) and writes an append-only
event log plus a public snapshot for the site live feed. Paper / untested, not advice.
Never places or changes orders. Stays inside a capped slice of the public info API
so the 10 to 15 minute herd refresh still runs. Reuses the official ch_cache and the
previous snapshot instead of re-reading every wallet each time.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

IST = timezone(timedelta(hours=5, minutes=30))
LABEL = "paper / untested, not advice"
COINS = ("BTC", "HYPE", "SOL", "ETH")
INFO_URL = "https://api.hyperliquid.xyz/info"
USER_AGENT = "herd-of-top-traders/0.1 (+https://github.com/PrafullJ0shi/herd-of-top-traders)"
EXPLORER = "https://app.hyperliquid.xyz/explorer/address/"
WEIGHT_CLEARINGHOUSE = 2
WEIGHT_ALL_MIDS = 2
# Leave the 300/min all-verified signals slice and the rest of the 1,200/min budget alone.
WEIGHT_PER_MIN = 180
MAX_FETCH = 360
DEADLINE_SEC = 240
MAX_WORKERS = 6
# Refresh targets. Universe cannot be live on leftover weight; see coverage.cannot_cover.
TTL = {"verified": 15 * 60, "good": 45 * 60, "universe": 12 * 3600}
# Share of each run's fetch slots, in priority order, after skipping fresh cache hits.
SHARE = {"verified": 0.70, "good": 0.20, "universe": 0.10}
SZI_ABS = 1e-8
SZI_REL = 1e-6
SITE_EVENTS = 250
DB = ROOT / "data/universe/fastscan.sqlite"
COHORT = ROOT / "data/cohort.json"
CH_CACHE = ROOT / "data/universe/state/ch_cache.sqlite"
DEFAULT_STATE = Path("/workspace/ttwatch/state.json")
DEFAULT_EVENTS = Path("/workspace/ttwatch/events.jsonl")
OUT = ROOT / "data/live_feed.json"
SITE_OUT = ROOT / "site/data/live_feed.json"
NOTE = (
    "Opens, closes, flips, adds and cuts among wallets in our database, by change in position size, "
    "not by a change in mark-to-market value. Verified traders and wallets that passed a profit screen "
    "are polled most often. The rest of the universe is rotated only in leftover public API weight, "
    "so it is not a live tape of every wallet. Paper and untested, not advice."
)


def ist_dt(unix: float | None = None) -> datetime:
    if unix is None:
        return datetime.now(IST)
    return datetime.fromtimestamp(unix, IST)


def ist_fmt(unix: float | None = None) -> str:
    return ist_dt(unix).strftime("%d %b, %H:%M IST")


def short_addr(a: str) -> str:
    a = a or ""
    if len(a) < 12:
        return a
    return a[:6] + "…" + a[-4:]


def usd(x: float | None) -> str:
    if x is None:
        return "—"
    ax = abs(x)
    if ax >= 1e6:
        return f"${ax / 1e6:.2f}M"
    if ax >= 1e3:
        return f"${ax / 1e3:.1f}k"
    return f"${ax:.0f}"


def same_szi(a: float, b: float) -> bool:
    if abs(a) <= SZI_ABS and abs(b) <= SZI_ABS:
        return True
    return abs(a - b) <= max(SZI_ABS, SZI_REL * max(abs(a), abs(b)))


def side_of(szi: float) -> str:
    if szi > SZI_ABS:
        return "long"
    if szi < -SZI_ABS:
        return "short"
    return "flat"


def classify_szi(then: float, now: float) -> str:
    """open / close / flip / add / cut / same, from signed size, ignoring mark-to-market."""
    t0, n0 = same_szi(then, 0.0), same_szi(now, 0.0)
    if t0 and n0:
        return "same"
    if t0:
        return "open"
    if n0:
        return "close"
    if (then > 0) != (now > 0):
        return "flip"
    if same_szi(then, now):
        return "same"
    return "add" if abs(now) > abs(then) else "cut"


class WeightBucket:
    def __init__(self, capacity: float, refill_per_minute: float):
        self.capacity = float(capacity)
        self.refill = float(refill_per_minute)
        # Start with 30 seconds of credit, not a full minute, so a run does not burst the cap.
        self.tokens = min(float(capacity), float(refill_per_minute) * 0.5)
        self.t = time.monotonic()
        self.lock = threading.Lock()
        self.used = 0.0

    def take(self, weight: float, deadline: float | None = None) -> bool:
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                return False
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.capacity, self.tokens + (now - self.t) * self.refill / 60.0)
                self.t = now
                if self.tokens >= weight:
                    self.tokens -= weight
                    self.used += weight
                    return True
            time.sleep(0.05)


def post(body: dict, timeout: int = 15) -> dict | list:
    req = urllib.request.Request(
        INFO_URL,
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json", "user-agent": USER_AGENT},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def parse_positions(state: dict, coins: tuple[str, ...] = COINS, mids: dict | None = None) -> dict:
    """Extract signed sizes from a raw clearinghouseState (or an extract() cache row)."""
    out: dict[str, dict] = {}
    raw_pos = state.get("assetPositions")
    if raw_pos is None and isinstance(state.get("pos"), dict):
        # Official extract() cache: HYPE/SOL (and any later coins) already unpacked.
        for coin, row in state["pos"].items():
            if coin not in coins or not isinstance(row, dict):
                continue
            szi = float(row.get("szi") or 0.0)
            if same_szi(szi, 0.0):
                continue
            mid = (mids or {}).get(coin)
            entry = row.get("entry")
            notional = abs(szi) * float(mid) if mid else None
            out[coin] = {"szi": szi, "notional": notional, "entry": float(entry) if entry is not None else None}
        return out
    for item in raw_pos or []:
        p = (item or {}).get("position") or {}
        coin = p.get("coin")
        if coin not in coins:
            continue
        szi = float(p.get("szi") or 0.0)
        if same_szi(szi, 0.0):
            continue
        try:
            notional = abs(float(p.get("positionValue")))
        except (TypeError, ValueError):
            mid = (mids or {}).get(coin)
            notional = abs(szi) * float(mid) if mid else None
        try:
            entry = float(p.get("entryPx"))
        except (TypeError, ValueError):
            entry = None
        out[coin] = {"szi": szi, "notional": notional, "entry": entry}
    return out


def pos_from_legacy(row: dict) -> dict:
    """Convert the first ttwatch state shape {coin: [szi, value, entry]}."""
    out = {}
    for coin, v in (row or {}).items():
        if coin not in COINS:
            continue
        if isinstance(v, (list, tuple)) and len(v) >= 1:
            szi = float(v[0] or 0.0)
            if same_szi(szi, 0.0):
                continue
            notional = float(v[1]) if len(v) > 1 and v[1] is not None else None
            entry = float(v[2]) if len(v) > 2 and v[2] is not None else None
            out[coin] = {"szi": szi, "notional": notional, "entry": entry}
        elif isinstance(v, dict) and "szi" in v:
            szi = float(v.get("szi") or 0.0)
            if same_szi(szi, 0.0):
                continue
            out[coin] = {
                "szi": szi,
                "notional": v.get("notional"),
                "entry": v.get("entry"),
            }
    return out


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"version": 2, "wallets": {}, "last_full_pass": {}, "last_cache_t": 0.0, "migrated": False}
    raw = json.loads(path.read_text())
    if not isinstance(raw, dict):
        return {"version": 2, "wallets": {}, "last_full_pass": {}, "last_cache_t": 0.0, "migrated": False}
    if raw.get("version") == 2 and "wallets" in raw:
        raw.setdefault("last_full_pass", {})
        raw.setdefault("last_cache_t", 0.0)
        raw["migrated"] = False
        return raw
    # Legacy: {address: {coin: [szi, value, entry]}}
    wallets = {}
    for addr, row in raw.items():
        if not isinstance(addr, str) or not addr.startswith("0x") or not isinstance(row, dict):
            continue
        pos = pos_from_legacy(row)
        wallets[addr.lower()] = {"tier": None, "t": 0.0, "src": "legacy", "pos": pos, "tracked": ["BTC", "HYPE", "SOL"]}
    return {"version": 2, "wallets": wallets, "last_full_pass": {}, "last_cache_t": 0.0, "migrated": True}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = {
        "version": 2,
        "wallets": state.get("wallets") or {},
        "last_full_pass": state.get("last_full_pass") or {},
        "last_cache_t": state.get("last_cache_t") or 0.0,
        "pass_start": state.get("pass_start") or {},
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(out, separators=(",", ":")))
    tmp.replace(path)


def _cohort_addrs(path: Path | None = None) -> set[str]:
    p = path or COHORT
    if not p.exists():
        return set()
    data = json.loads(p.read_text())
    out: set[str] = set()
    for key in ("pnl", "roi"):
        for x in data.get(key) or []:
            a = x if isinstance(x, str) else (x.get("address") or x.get("ethAddress") or x.get("user") or "")
            if a:
                out.add(a.lower())
    return out


def load_tiers(db: Path | None = None, cohort: Path | None = None) -> tuple[dict[str, str], dict[str, int], int]:
    """Map hot-tier addresses only (verified, good). Anyone else is universe. Returns counts and db size."""
    path = db or DB
    tiers: dict[str, str] = {}
    good_seeds = _cohort_addrs(cohort)
    total = 0
    if path.exists():
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        try:
            total = int(con.execute("select count(*) from wallets").fetchone()[0])
            for a, in con.execute("select address from wallets where status in ('real_human','probable')"):
                tiers[a.lower()] = "verified"
            for a, in con.execute(
                "select address from wallets where status='C_fail' and coalesce(pnl_month,0)>0"
            ):
                addr = a.lower()
                if addr not in tiers:
                    tiers[addr] = "good"
        finally:
            con.close()
    hot_in_db = set(tiers)
    for a in good_seeds:
        if a not in tiers:
            tiers[a] = "good"
    counts = {"verified": 0, "good": 0, "universe": 0}
    for tname in tiers.values():
        counts[tname] = counts.get(tname, 0) + 1
    if total == 0:
        total = len(hot_in_db)
    # Universe is the rest of the database, not including cohort addresses that are not in it.
    counts["universe"] = max(0, total - sum(1 for a in hot_in_db if tiers.get(a) in ("verified", "good")))
    return tiers, counts, total


def universe_candidates(n: int, exclude: set[str], db: Path | None = None) -> list[str]:
    """A small leftover batch: recently touched wallets that are not in the hot tiers."""
    if n <= 0:
        return []
    path = db or DB
    if not path.exists():
        return []
    out: list[str] = []
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    try:
        for a, in con.execute(
            "select address from wallets where status not in ('real_human','probable') "
            "order by updated desc limit ?",
            (max(n * 8, n),),
        ):
            addr = a.lower()
            if addr in exclude:
                continue
            out.append(addr)
            if len(out) >= n:
                break
    finally:
        con.close()
    return out


def wallet_tier(addr: str, tiers: dict[str, str]) -> str:
    return tiers.get(addr.lower(), "universe")


def event_from_change(
    addr: str,
    coin: str,
    action: str,
    old: dict | None,
    new: dict | None,
    mid: float | None,
    now: float,
    tier: str,
) -> dict:
    old = old or {}
    new = new or {}
    szi = float(new.get("szi") or 0.0)
    szi_from = float(old.get("szi") or 0.0)
    notional = new.get("notional")
    if notional is None and mid is not None:
        notional = abs(szi) * mid
    entry = new.get("entry")
    side = side_of(szi) if action != "close" else side_of(szi_from)
    return {
        "ts_unix": now,
        "ts_ist": ist_fmt(now),
        "wallet": addr.lower(),
        "short": short_addr(addr.lower()),
        "tier": tier,
        "coin": coin,
        "action": action,
        "side": side,
        "side_from": side_of(szi_from),
        "size": szi,
        "size_from": szi_from,
        "notional": None if notional is None else round(float(notional), 4),
        "entry": entry,
        "price": mid,
    }


def tracked_of(row: dict | None, default: tuple[str, ...] | None = None) -> set[str]:
    """Coins already observed for this wallet. Empty means this is a first sighting (baseline only)."""
    if not row:
        return set()
    tr = row.get("tracked")
    if tr:
        return set(tr)
    if row.get("src") == "legacy":
        return {"BTC", "HYPE", "SOL"}
    # A placeholder row (t=0, no tracked set) is a first sighting, even if src was pre-filled.
    if not row.get("t"):
        return set()
    if row.get("src") == "cache":
        return {"HYPE", "SOL"}
    if row.get("src") == "api":
        return set(default or COINS)
    return set()


def diff_wallet(
    addr: str,
    old_pos: dict,
    new_pos: dict,
    mids: dict,
    now: float,
    tier: str,
    coins: tuple[str, ...] = COINS,
    tracked: set[str] | None = None,
) -> list[dict]:
    """Compare only coins already observed for this wallet, so a first sighting is a baseline, not an open."""
    ev = []
    watch = set(coins) if tracked is None else (set(coins) & set(tracked))
    for coin in watch:
        o = (old_pos or {}).get(coin) or {}
        n = (new_pos or {}).get(coin) or {}
        then = float(o.get("szi") or 0.0)
        cur = float(n.get("szi") or 0.0)
        action = classify_szi(then, cur)
        if action == "same":
            continue
        ev.append(event_from_change(addr, coin, action, o, n, mids.get(coin), now, tier))
    return ev


def dedupe_events(events: list[dict]) -> list[dict]:
    """Drop repeats of the same wallet, coin, action and size (cache then API in one run)."""
    seen: set[tuple] = set()
    out: list[dict] = []
    for e in events:
        key = (e.get("wallet"), e.get("coin"), e.get("action"), round(float(e.get("size") or 0.0), 8))
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out


def append_events(path: Path, events: list[dict]) -> None:
    if not events:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for e in events:
            f.write(json.dumps(e, separators=(",", ":"), ensure_ascii=False) + "\n")


def read_recent_events(path: Path, since: float) -> list[dict]:
    if not path.exists():
        return []
    out = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if float(e.get("ts_unix") or 0) >= since:
                out.append(e)
    return out


def counts_for(events: list[dict], now: float, coins: tuple[str, ...] = COINS) -> dict:
    windows = (("1h", now - 3600), ("24h", now - 86400))
    out = {}
    for coin in coins:
        out[coin] = {}
        for name, start in windows:
            bucket = {"open": 0, "close": 0, "flip": 0, "add": 0, "cut": 0, "long": 0, "short": 0}
            for e in events:
                if e.get("coin") != coin or float(e.get("ts_unix") or 0) < start:
                    continue
                act = e.get("action")
                if act in bucket:
                    bucket[act] += 1
                side = e.get("side")
                if side in ("long", "short"):
                    bucket[side] += 1
            out[coin][name] = bucket
    return out


def fetch_one(addr: str, bucket: WeightBucket, deadline: float | None) -> tuple[str, dict | None, str]:
    if not bucket.take(WEIGHT_CLEARINGHOUSE, deadline):
        return addr, None, "budget"
    for _ in range(2):
        try:
            raw = post({"type": "clearinghouseState", "user": addr})
            return addr, raw, "ok"
        except Exception:
            time.sleep(0.4)
    return addr, None, "error"


def plan_fetch(
    tiers: dict[str, str],
    state: dict,
    now: float,
    max_n: int,
    force: set[str] | None = None,
) -> list[str]:
    """Oldest-first per tier, skip wallets still inside their TTL, honour SHARE."""
    force = {a.lower() for a in (force or set())}
    wallets = state.get("wallets") or {}
    by = {"verified": [], "good": [], "universe": []}
    for addr, tier in tiers.items():
        row = wallets.get(addr)
        ts = float((row or {}).get("t") or 0.0)
        age = now - ts if ts else 1e18
        if addr in force or ts <= 0 or age >= TTL.get(tier, TTL["universe"]):
            by[tier].append((0 if addr in force else 1, -age if ts else -1e18, addr))
    # Universe is not stored in `tiers`. Pull a leftover batch, plus stale already-watched universe wallets.
    for addr, row in wallets.items():
        if wallet_tier(addr, tiers) != "universe":
            continue
        ts = float((row or {}).get("t") or 0.0)
        age = now - ts if ts else 1e18
        if addr in force or ts <= 0 or age >= TTL["universe"]:
            by["universe"].append((0 if addr in force else 1, -age if ts else -1e18, addr))
    for t in by:
        by[t].sort()
    out: list[str] = []
    seen: set[str] = set()

    def take(tier: str, n: int) -> None:
        for _, __, addr in by[tier]:
            if len(out) >= max_n or n <= 0:
                return
            if addr in seen:
                continue
            seen.add(addr)
            out.append(addr)
            n -= 1

    # Forced first (legacy top wallets that need a real diff this run).
    forced = [a for a in force if a in tiers or a in wallets]
    for a in forced:
        if a not in seen and len(out) < max_n:
            seen.add(a)
            out.append(a)
    remain = max_n - len(out)
    take("verified", int(remain * SHARE["verified"]))
    take("good", int(remain * SHARE["good"]))
    u_slots = max(int(remain * SHARE["universe"]), max_n - len(out) - int(remain * (SHARE["verified"] + SHARE["good"])))
    # Fill universe slots from already-stale watched wallets, then a fresh leftover batch.
    need_u = max(0, u_slots - len(by["universe"]))
    if need_u or (max_n - len(out) > 0):
        exclude = set(tiers) | set(seen) | {a for *_, a in by["universe"]}
        for addr in universe_candidates(max(need_u, 16), exclude):
            by["universe"].append((2, 0, addr))
    take("universe", u_slots)
    # Any leftover slots go down the priority list again.
    for tname in ("verified", "good", "universe"):
        take(tname, max_n - len(out))
    return out


def merge_cache(
    state: dict,
    tiers: dict[str, str],
    mids: dict,
    now: float,
    last_cache_t: float,
) -> tuple[list[dict], set[str]]:
    """Zero-weight: apply fresh official extract() rows for HYPE/SOL (what the cache stores)."""
    if not CH_CACHE.exists():
        return [], set()
    ev: list[dict] = []
    first_seen: set[str] = set()
    wallets = state.setdefault("wallets", {})
    newest = last_cache_t
    try:
        con = sqlite3.connect(f"file:{CH_CACHE}?mode=ro", uri=True, timeout=30)
        try:
            # First run would otherwise stream the whole cache. Only apply recent rows.
            floor = last_cache_t if last_cache_t > 0 else (now - 3600)
            rows = con.execute(
                "select address, t, payload from ch where t > ? order by t desc limit 4000",
                (floor,),
            ).fetchall()
            rows = list(reversed(rows))
        finally:
            con.close()
    except Exception:
        return [], set()
    for addr, t, blob in rows:
        newest = max(newest, float(t))
        try:
            payload = json.loads(blob)
        except json.JSONDecodeError:
            continue
        new_part = parse_positions(payload, coins=COINS, mids=mids)
        # Cache extract historically holds only HYPE/SOL; do not zero BTC/ETH.
        addr = addr.lower()
        row = wallets.get(addr) or {"tier": wallet_tier(addr, tiers), "t": 0.0, "src": "cache", "pos": {}}
        old = dict(row.get("pos") or {})
        merged = dict(old)
        for c in ("HYPE", "SOL"):
            if c in new_part:
                merged[c] = new_part[c]
            elif c in merged:
                merged.pop(c, None)
        prev_tracked = tracked_of(row)
        if prev_tracked:
            ev.extend(diff_wallet(addr, old, merged, mids, now, wallet_tier(addr, tiers), coins=("HYPE", "SOL"), tracked=prev_tracked))
        else:
            first_seen.add(addr)
        row["pos"] = merged
        row["t"] = max(float(row.get("t") or 0.0), float(t))
        row["src"] = "cache" if row.get("src") != "api" else "api"
        row["tier"] = wallet_tier(addr, tiers)
        row["tracked"] = sorted(prev_tracked | {"HYPE", "SOL"})
        wallets[addr] = row
    state["last_cache_t"] = newest
    return ev, first_seen


def mark_full_passes(state: dict, tiers: dict[str, str], now: float) -> None:
    """A full pass of a tier is complete when every wallet in the tier has been read at least once since the pass started.

    pass_start[tier] is when the current pass began. When the oldest read in the tier is newer than pass_start, every wallet
    was read during this pass: the pass is recorded as finished at the newest read, and the next pass starts there.
    The old rule asked for every wallet to be read within 2 x TTL (30 min for verified), but a verified cycle takes about
    30 to 50 min, so it could never complete and the site said "No full verified pass yet."
    Paper / untested, not advice. The 1.8M-wallet universe is never claimed as a live full pass.
    """
    wallets = state.get("wallets") or {}
    last = state.setdefault("last_full_pass", {})
    starts = state.setdefault("pass_start", {})
    by = {"verified": [], "good": [], "universe": []}
    for addr, tier in tiers.items():
        by[tier].append(addr)
    for tier, addrs in by.items():
        if tier == "universe":
            continue
        if not addrs:
            last[tier] = now
            continue
        ts = [float((wallets.get(a) or {}).get("t") or 0.0) for a in addrs]
        if tier not in starts:
            # First run under this rule: the pass starts at the oldest read on record, so a rotation already finished counts.
            starts[tier] = min([t for t in ts if t > 0] or [now]) - 1e-3
        if all(t > float(starts[tier]) for t in ts):
            last[tier] = max(ts)
            starts[tier] = max(ts)
        elif tier not in last:
            last[tier] = None


def coverage_block(
    tiers: dict[str, str],
    counts: dict[str, int],
    total: int,
    state: dict,
    now: float,
    fetched: int,
    weight: float,
    duration: float,
    cache_events: int,
) -> dict:
    wallets = state.get("wallets") or {}
    last = state.get("last_full_pass") or {}
    tier_out = {}
    for tier in ("verified", "good", "universe"):
        n = counts.get(tier) or 0
        if tier == "universe":
            ages = [now - float(row["t"]) for addr, row in wallets.items() if wallet_tier(addr, tiers) == "universe" and row.get("t")]
            watched = len(ages)
            oldest = max(ages) if ages else None
            fresh = sum(1 for a in ages if a <= TTL[tier])
            cached = watched
        else:
            addrs = [a for a, tname in tiers.items() if tname == tier]
            ts = [float((wallets.get(a) or {}).get("t") or 0.0) for a in addrs]
            watched = sum(1 for x in ts if x)
            ages = [now - x for x in ts if x]
            oldest = max(ages) if ages else None
            fresh = sum(1 for x in ts if x and (now - x) <= TTL[tier])
            cached = watched
        # Estimated cycle from leftover share and this job's rate (wallets/min).
        rate = (WEIGHT_PER_MIN / WEIGHT_CLEARINGHOUSE) * SHARE[tier]  # wallets / min
        est_min = None if rate <= 0 else n / rate
        if tier == "universe":
            est_label = "weeks to months on leftover weight; not live"
        elif est_min is None:
            est_label = None
        elif est_min < 90:
            est_label = f"about {int(round(est_min))} min at this job's cap"
        else:
            est_label = f"about {est_min / 60:.0f} h at this job's cap"
        fp = last.get(tier)
        tier_out[tier] = {
            "wallets": n,
            "watched": watched,
            "cached": cached,
            "fresh": fresh,
            "pending": max(0, n - watched),
            "target_refresh": { "verified": "15 min", "good": "45 min", "universe": "leftover only" }[tier],
            "est_cycle": est_label,
            "last_full_pass_ist": ist_fmt(fp) if fp else None,
            "last_full_pass_unix": fp,
            "oldest_ist": ist_fmt(now - oldest) if oldest else None,
        }
    cannot = (
        f"The {counts.get('universe', 0):,} remaining wallets cannot be kept live on the public info API. "
        f"clearinghouseState costs weight {WEIGHT_CLEARINGHOUSE} each, and the official cap is 1,200/min, "
        f"already shared with the 10 to 15 minute herd refresh (300/min reserved for the all-verified rotation). "
        f"This job caps itself at {WEIGHT_PER_MIN} weight/min ({WEIGHT_PER_MIN // WEIGHT_CLEARINGHOUSE} wallets/min). "
        f"At that rate a full pass of the universe would take months. Those wallets are rotated in leftover slots "
        f"and any fresh official cache rows, and the feed tags them universe so the lag is visible."
    )
    return {
        "universe_total": total,
        "watched": sum(1 for row in wallets.values() if row.get("t")),
        "tiers": tier_out,
        "last_full_pass_ist": ist_fmt(last["verified"]) if last.get("verified") else None,
        "cannot_cover": cannot,
        "budget": {
            "weight_per_min": WEIGHT_PER_MIN,
            "weight_this_run": round(weight, 1),
            "fetched_this_run": fetched,
            "cache_events_this_run": cache_events,
            "duration_sec": round(duration, 2),
        },
        "ttl_sec": TTL,
    }


def publish(snapshot: dict) -> None:
    text = json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n"
    for p in (OUT, SITE_OUT):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def notable(events: list[dict], n: int = 12) -> list[dict]:
    def score(e: dict) -> float:
        w = {"flip": 4, "open": 3, "close": 3, "add": 2, "cut": 2}.get(e.get("action"), 1)
        tier_w = {"verified": 3, "good": 2, "universe": 1}.get(e.get("tier"), 1)
        return (w * tier_w, float(e.get("notional") or 0.0))
    return sorted(events, key=score, reverse=True)[:n]


def format_event(e: dict) -> str:
    sz = e.get("size")
    side = e.get("side") or ""
    notional = usd(e.get("notional"))
    entry = e.get("entry")
    px = e.get("price")
    extra = []
    if entry is not None:
        extra.append(f"entry {entry:g}")
    if px is not None:
        extra.append(f"px {px:g}")
    return (
        f"{e.get('ts_ist')} {e.get('short')} [{e.get('tier')}] {e.get('coin')} "
        f"{e.get('action')} {side} {notional}"
        + (f" size {sz:g}" if sz else "")
        + ((" (" + ", ".join(extra) + ")") if extra else "")
    )


def run(
    root: Path | None = None,
    state_path: Path | None = None,
    events_path: Path | None = None,
    max_fetch: int = MAX_FETCH,
    weight_per_min: float = WEIGHT_PER_MIN,
    deadline_sec: float = DEADLINE_SEC,
    no_fetch: bool = False,
    force: set[str] | None = None,
) -> dict:
    t0 = time.monotonic()
    now = time.time()
    state_path = state_path or DEFAULT_STATE
    events_path = events_path or DEFAULT_EVENTS
    state = load_state(state_path)
    tiers, counts, total = load_tiers(DB if root is None else Path(root) / "data/universe/fastscan.sqlite")
    # Mid prices (weight 2). If this fails, keep going with empty mids.
    mids: dict[str, float] = {}
    bucket = WeightBucket(capacity=weight_per_min, refill_per_minute=weight_per_min)
    if not no_fetch:
        try:
            if bucket.take(WEIGHT_ALL_MIDS, time.monotonic() + 10):
                all_mids = post({"type": "allMids"})
                for c in COINS:
                    if c in all_mids:
                        mids[c] = float(all_mids[c])
        except Exception:
            mids = {}

    cache_events, first_seen = merge_cache(state, tiers, mids, now, float(state.get("last_cache_t") or 0.0))
    events: list[dict] = list(cache_events)

    force_set = set(force or set())
    if state.get("migrated"):
        force_set.update(state.get("wallets", {}).keys())

    fetched = 0
    failed = 0
    if not no_fetch and max_fetch > 0:
        want = plan_fetch(tiers, state, now, max_fetch, force=force_set)
        deadline = time.monotonic() + deadline_sec
        wallets = state.setdefault("wallets", {})
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            futs = [ex.submit(fetch_one, a, bucket, deadline) for a in want]
            for fut in as_completed(futs):
                addr, raw, status = fut.result()
                if status != "ok" or raw is None:
                    if status == "error":
                        failed += 1
                    continue
                fetched += 1
                new_pos = parse_positions(raw, coins=COINS, mids=mids)
                prev = wallets.get(addr.lower())
                old_pos = dict((prev or {}).get("pos") or {})
                prev_tracked = tracked_of(prev)
                if prev is not None and prev_tracked and addr.lower() not in first_seen:
                    events.extend(diff_wallet(addr.lower(), old_pos, new_pos, mids, now, wallet_tier(addr, tiers), tracked=prev_tracked))
                wallets[addr.lower()] = {
                    "tier": wallet_tier(addr, tiers),
                    "t": now,
                    "src": "api",
                    "pos": new_pos,
                    "tracked": list(COINS),
                }

    events = dedupe_events(events)
    mark_full_passes(state, tiers, now)
    save_state(state_path, state)
    append_events(events_path, events)
    recent = read_recent_events(events_path, now - 86400)
    duration = time.monotonic() - t0
    cov = coverage_block(tiers, counts, total, state, now, fetched, bucket.used, duration, len(cache_events))
    recent_sorted = sorted(recent, key=lambda e: float(e.get("ts_unix") or 0), reverse=True)
    snapshot = {
        "name": "Live feed",
        "label": LABEL,
        "note": NOTE,
        "updated_ist": ist_fmt(now),
        "updated_unix": now,
        "explorer": EXPLORER,
        "coins": list(COINS),
        "coverage": cov,
        "counts": counts_for(recent, now),
        "events": recent_sorted[:SITE_EVENTS],
        "run": {
            "events": len(events),
            "by_action": {k: sum(1 for e in events if e.get("action") == k) for k in ("open", "close", "flip", "add", "cut")},
            "by_tier": {k: sum(1 for e in events if e.get("tier") == k) for k in ("verified", "good", "universe")},
            "by_coin": {c: sum(1 for e in events if e.get("coin") == c) for c in COINS},
            "fetched": fetched,
            "failed": failed,
            "weight": round(bucket.used, 1),
            "duration_sec": round(duration, 2),
        },
    }
    publish(snapshot)
    return snapshot


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="Watch position changes of wallets in the herd database. Paper, not advice.")
    ap.add_argument("--state", type=Path, default=DEFAULT_STATE)
    ap.add_argument("--events", type=Path, default=DEFAULT_EVENTS)
    ap.add_argument("--max-fetch", type=int, default=MAX_FETCH)
    ap.add_argument("--weight-per-min", type=float, default=WEIGHT_PER_MIN)
    ap.add_argument("--deadline-sec", type=float, default=DEADLINE_SEC)
    ap.add_argument("--no-fetch", action="store_true")
    args = ap.parse_args()
    snap = run(
        state_path=args.state,
        events_path=args.events,
        max_fetch=args.max_fetch,
        weight_per_min=args.weight_per_min,
        deadline_sec=args.deadline_sec,
        no_fetch=args.no_fetch,
    )
    run_info = snap["run"]
    cov = snap["coverage"]
    print(json.dumps({
        "events": run_info["events"],
        "by_action": run_info["by_action"],
        "by_tier": run_info["by_tier"],
        "by_coin": run_info["by_coin"],
        "fetched": run_info["fetched"],
        "failed": run_info["failed"],
        "weight": run_info["weight"],
        "duration_sec": run_info["duration_sec"],
        "verified": cov["tiers"]["verified"]["wallets"],
        "good": cov["tiers"]["good"]["wallets"],
        "universe": cov["tiers"]["universe"]["wallets"],
        "watched": cov["watched"],
        "updated_ist": snap["updated_ist"],
    }, separators=(",", ":")))
    print(f"COVERAGE verified {cov['tiers']['verified']['watched']}/{cov['tiers']['verified']['wallets']} "
          f"fresh {cov['tiers']['verified']['fresh']}; "
          f"good {cov['tiers']['good']['watched']}/{cov['tiers']['good']['wallets']} "
          f"fresh {cov['tiers']['good']['fresh']}; "
          f"universe watched {cov['tiers']['universe']['watched']} of {cov['tiers']['universe']['wallets']} "
          f"(not live). Last verified full pass: {cov['tiers']['verified']['last_full_pass_ist'] or 'not yet'}.")
    evs = notable(snap.get("events") or [])
    # Prefer this run's events for the chat summary.
    print("CHANGES", run_info["events"])
    for e in notable(snap.get("events") or [], 12):
        print(format_event(e))
    if run_info["events"] == 0:
        print("no size changes this run")


if __name__ == "__main__":
    main()
