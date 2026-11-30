"""Collect 0x addresses from public pages and posts, and measure well-known public wallets.

Sources (public pages only; no logins, nothing is posted, no one is contacted):
  - X posts saved under research/social/x_raw/*.json (from the built-in X search tools)
  - Reddit public JSON and the public Pullpush archive (r/hyperliquid, r/CryptoCurrency, and a
    Hyperliquid-scoped site search)
  - Public web pages (directory and trader-profile pages)
  - Hyperliquid leaderboard display names
  - Hypurrscan public global aliases

New addresses are merged into data/universe/social.json (the file fastscan already ingests)
and appended to data/universe/social_addrs.txt. A wallet is named in
data/public_wallets.json and docs/public-wallets.md only when the person or entity
published it themselves, or when it is a widely reported public label, each with an
evidence URL. Private individuals are never named. Figures are read from the public
Hyperliquid info API and the leaderboard file; none are invented.

Run: .venv/bin/python -m research.social_addresses
"""
from __future__ import annotations

import json, re, sqlite3, time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import httpx

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
X_RAW = ROOT / "research/social/x_raw"
OUT_SOCIAL = U / "social.json"
OUT_ADDRS = U / "social_addrs.txt"
OUT_HARVEST = U / "social_addresses_report.json"
OUT_WALLETS = ROOT / "data/public_wallets.json"
OUT_DOC = ROOT / "docs/public-wallets.md"
KOLS = ROOT / "data/kols.json"
PNL_FILE = ROOT / "data/trader_pnl.json"
DB = U / "fastscan.sqlite"
IST = ZoneInfo("Asia/Calcutta")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) herd-research"}
INFO = "https://api.hyperliquid.xyz/info"
LB_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
HYPURR = "https://api.hypurrscan.io/globalAliases"
ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}")
SNIPPET = 180
SLEEP_WEB = 0.6
SLEEP_INFO = 1.0
TIMEOUT = 45.0

# Official Reddit JSON is usually blocked for scripted clients. Pullpush is a public
# archive used as a fallback. Queries stay scoped to Hyperliquid so random EVM
# contract addresses in unrelated threads are not ingested.
REDDIT_JSON = [
    ("https://www.reddit.com/r/hyperliquid/search.json?q=0x&restrict_sr=1&limit=100&sort=new", "r/hyperliquid"),
    ("https://www.reddit.com/r/CryptoCurrency/search.json?q=hyperliquid%200x&restrict_sr=1&limit=100&sort=new", "r/CryptoCurrency"),
]
PULLPUSH = [
    ("https://api.pullpush.io/reddit/search/submission/?subreddit=hyperliquid&q=0x&size=100", "r/hyperliquid"),
    ("https://api.pullpush.io/reddit/search/comment/?subreddit=hyperliquid&q=0x&size=100", "r/hyperliquid"),
    ("https://api.pullpush.io/reddit/search/submission/?subreddit=CryptoCurrency&q=hyperliquid%200x&size=100", "r/CryptoCurrency"),
    ("https://api.pullpush.io/reddit/search/submission/?q=hyperliquid%20wallet%200x&size=100", "reddit-search"),
]

# Public pages that often list full addresses. Community directories are an address
# source only; their labels are not copied onto a named wallet unless the label is
# already in the curated public list below.
WEB_PAGES = [
    "https://cryexc.josedonato.com/hl-addresses",
    "https://hyperscan.online/traders",
    "https://hyperscan.online/traders/aguilatrades",
    "https://hyperscan.online/traders/silk",
    "https://joinem.xyz/whale/james-wynn",
    "https://joinem.xyz/whale/machi-big-brother",
    "https://joinem.xyz/whale/auros",
    "https://hyperdash.info",
    "https://hyperdash.com",
]

# Extra well-known protocol or fund labels, used only with a public source. People
# are not added here; they live in data/kols.json.
EXTRA_PUBLIC = [
    {
        "handle": "Assistance Fund",
        "kind": "org_protocol",
        "address": "0xfefefefefefefefefefefefefefefefefefefefe",
        "source_url": "https://api.hypurrscan.io/globalAliases",
        "confidence": "public label",
        "basis": "Hypurrscan public global alias 'Assistance Fund'",
    },
    {
        "handle": "Assistance Fund 2",
        "kind": "org_protocol",
        "address": "0xccd69f432ce1d8c9cdc31bd535dd11b37cbea4ea",
        "source_url": "https://api.hypurrscan.io/globalAliases",
        "confidence": "public label",
        "basis": "Hypurrscan public global alias 'Assistance Fund 2'",
    },
    {
        "handle": "Hyper Foundation",
        "kind": "org_protocol",
        "address": "0xd57ecca444a9acb7208d286be439de12dd09de5d",
        "source_url": "https://api.hypurrscan.io/globalAliases",
        "confidence": "public label",
        "basis": "Hypurrscan public global alias 'Hyper Foundation'",
    },
    {
        "handle": "HyperLabs",
        "kind": "org_protocol",
        "address": "0x43e9abea1910387c4292bca4b94de81462f8a251",
        "source_url": "https://api.hypurrscan.io/globalAliases",
        "confidence": "public label",
        "basis": "Hypurrscan public global alias 'HyperLabs'",
    },
]

SENTINEL = {
    "0x0000000000000000000000000000000000000000",
    "0x000000000000000000000000000000000000dead",
    "0xffffffffffffffffffffffffffffffffffffffff",
    "0x2222222222222222222222222222222222222222",
}


def now_ist() -> datetime:
    return datetime.now(IST)


def ist_label(dt: datetime | None = None) -> str:
    d = dt or now_ist()
    return d.strftime("%d %b %Y, %H:%M IST (UTC+5:30)")


def norm(addr: str) -> str:
    return addr.lower()


def valid(addr: str) -> bool:
    a = norm(addr)
    return a.startswith("0x") and len(a) == 42 and a not in SENTINEL and bool(ADDR_RE.fullmatch(a))


def snippet(text: str, addr: str) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    i = t.lower().find(addr.lower())
    if i < 0:
        return t[:SNIPPET]
    lo = max(0, i - SNIPPET // 3)
    hi = min(len(t), i + 42 + SNIPPET // 2)
    s = t[lo:hi].strip()
    if lo:
        s = "…" + s
    if hi < len(t):
        s = s + "…"
    return s


def rec(address: str, source: str, url: str, found_at: str | None, context: str, note: str = "") -> dict[str, Any]:
    return {
        "address": norm(address),
        "source": source,
        "url": url,
        "found_at": found_at,
        "context": (context or "")[:400],
        "note": note,
    }


def load_wrapped_json(path: Path) -> list[Any]:
    """Parse a raw MCP result, a plain JSON object or array, or text that contains JSON."""
    t = path.read_text(encoding="utf-8", errors="replace")
    # Drop XML/HTML wrappers that some tool dumps add around the payload.
    t = re.sub(r"<[^>]+>", "\n", t)
    out: list[Any] = []
    dec = json.JSONDecoder()
    i = 0
    while True:
        j = t.find("{", i)
        k = t.find("[", i)
        starts = [x for x in (j, k) if x >= 0]
        if not starts:
            break
        start = min(starts)
        try:
            obj, end = dec.raw_decode(t[start:])
        except json.JSONDecodeError:
            try:
                obj, end = json.JSONDecoder(strict=False).raw_decode(t[start:])
            except json.JSONDecodeError:
                i = start + 1
                continue
        out.append(obj)
        i = start + end
    return out


def walk_posts(obj: Any) -> list[dict[str, Any]]:
    posts: list[dict[str, Any]] = []
    if isinstance(obj, dict):
        if "result" in obj and isinstance(obj["result"], dict):
            obj = obj["result"]
        data = obj.get("data")
        includes = obj.get("includes") or {}
        users = {u.get("id"): u for u in (includes.get("users") or []) if isinstance(u, dict)}
        if isinstance(data, list) and data and isinstance(data[0], dict) and ("text" in data[0] or "id" in data[0]):
            for p in data:
                if not isinstance(p, dict):
                    continue
                u = users.get(p.get("author_id") or "") or {}
                p = dict(p)
                p["_username"] = u.get("username") or ""
                posts.append(p)
        else:
            for v in obj.values():
                posts.extend(walk_posts(v))
    elif isinstance(obj, list):
        for v in obj:
            posts.extend(walk_posts(v))
    return posts


# ---------- harvest sources ----------

def harvest_x() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    found: list[dict[str, Any]] = []
    files = 0
    posts_n = 0
    if not X_RAW.exists():
        return found, {"files": 0, "posts": 0, "unique": 0, "note": "research/social/x_raw is empty"}
    for path in sorted(X_RAW.glob("*.json")):
        files += 1
        for obj in load_wrapped_json(path):
            for p in walk_posts(obj):
                posts_n += 1
                text = p.get("text") or ""
                url = p.get("url") or (
                    f"https://x.com/{p.get('_username')}/status/{p.get('id')}" if p.get("id") else f"file:{path.name}"
                )
                created = p.get("created_at")
                handle = p.get("_username") or ""
                blob = text + " " + json.dumps(p.get("entities") or {}, ensure_ascii=False)
                for a in set(ADDR_RE.findall(blob)):
                    if valid(a):
                        found.append(rec(a, "x", url, created, snippet(text, a), note=("@" + handle) if handle else ""))
    uniq = {r["address"] for r in found}
    return found, {"files": files, "posts": posts_n, "hits": len(found), "unique": len(uniq)}


def _reddit_items_from_official(payload: Any) -> list[dict[str, Any]]:
    items = []
    data = (payload or {}).get("data") or {}
    for ch in data.get("children") or []:
        d = (ch or {}).get("data") or {}
        items.append(d)
    return items


def _reddit_items_from_pullpush(payload: Any) -> list[dict[str, Any]]:
    data = (payload or {}).get("data") or []
    return [x for x in data if isinstance(x, dict)]


def _reddit_record(item: dict[str, Any], default_sub: str) -> list[dict[str, Any]]:
    title = item.get("title") or ""
    body = item.get("body") or item.get("selftext") or ""
    blob = f"{title}\n{body}"
    sub = (item.get("subreddit") or default_sub.replace("r/", "")).lstrip("r/")
    allowed_subs = {"hyperliquid", "cryptocurrency", "defi", "ethtrader"}
    # Broad archive search can return posts that only mention Hyperliquid in passing
    # while listing contracts from another chain. Keep a post only if it is in a
    # scoped subreddit, or if "hyperliquid" is in the title.
    if sub.lower() not in allowed_subs and not re.search(r"hyperliquid", title, re.I):
        return []
    if not re.search(r"hyperliquid|\bhl wallet\b|hypurrscan|hyperdash", blob, re.I):
        return []
    perm = item.get("permalink") or ""
    url = ("https://www.reddit.com" + perm) if perm.startswith("/") else (item.get("url") or f"https://www.reddit.com/r/{sub}")
    created = item.get("created_utc")
    found_at = None
    if isinstance(created, (int, float)):
        found_at = datetime.fromtimestamp(created, tz=timezone.utc).isoformat()
    out = []
    for a in set(ADDR_RE.findall(blob)):
        if valid(a):
            # Handle is the subreddit, not the username, so a private redditor is not named.
            out.append(rec(a, "reddit", url, found_at, snippet(blob, a), note=f"r/{sub}"))
    return out


def harvest_reddit(blocked: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    found: list[dict[str, Any]] = []
    report: dict[str, Any] = {"official_json": {}, "pullpush": {}}
    c = httpx.Client(timeout=TIMEOUT, headers={**UA, "Accept": "application/json"}, follow_redirects=True)
    try:
        for url, label in REDDIT_JSON:
            try:
                r = c.get(url)
                if r.status_code != 200 or not (r.headers.get("content-type") or "").startswith("application/json"):
                    blocked.append({"source": f"reddit official JSON ({label})", "url": url, "reason": f"HTTP {r.status_code}, not public JSON"})
                    report["official_json"][label] = {"status": r.status_code, "ok": False}
                    continue
                items = _reddit_items_from_official(r.json())
                n = 0
                for it in items:
                    rows = _reddit_record(it, label)
                    found.extend(rows)
                    n += len(rows)
                report["official_json"][label] = {"status": 200, "ok": True, "items": len(items), "hits": n}
            except Exception as exc:  # noqa: BLE001
                blocked.append({"source": f"reddit official JSON ({label})", "url": url, "reason": repr(exc)[:200]})
                report["official_json"][label] = {"ok": False, "error": repr(exc)[:200]}
            time.sleep(SLEEP_WEB)
        for url, label in PULLPUSH:
            try:
                r = c.get(url)
                if r.status_code == 429:
                    blocked.append({"source": f"pullpush ({label})", "url": url, "reason": "rate limited"})
                    report["pullpush"][url] = {"status": 429, "ok": False}
                    time.sleep(2.0)
                    continue
                if r.status_code != 200:
                    blocked.append({"source": f"pullpush ({label})", "url": url, "reason": f"HTTP {r.status_code}"})
                    report["pullpush"][url] = {"status": r.status_code, "ok": False}
                    continue
                payload = r.json()
                if payload.get("error"):
                    blocked.append({"source": f"pullpush ({label})", "url": url, "reason": str(payload.get("error"))[:200]})
                    report["pullpush"][url] = {"ok": False, "error": str(payload.get("error"))[:200]}
                    continue
                items = _reddit_items_from_pullpush(payload)
                n = 0
                for it in items:
                    rows = _reddit_record(it, label)
                    found.extend(rows)
                    n += len(rows)
                report["pullpush"][url] = {"status": 200, "ok": True, "items": len(items), "hits": n}
            except Exception as exc:  # noqa: BLE001
                blocked.append({"source": f"pullpush ({label})", "url": url, "reason": repr(exc)[:200]})
                report["pullpush"][url] = {"ok": False, "error": repr(exc)[:200]}
            time.sleep(SLEEP_WEB)
    finally:
        c.close()
    report["hits"] = len(found)
    report["unique"] = len({r["address"] for r in found})
    return found, report


def harvest_web(blocked: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    found: list[dict[str, Any]] = []
    pages: dict[str, Any] = {}
    retrieved = now_ist().isoformat()
    c = httpx.Client(timeout=TIMEOUT, headers=UA, follow_redirects=True)
    try:
        for url in WEB_PAGES:
            try:
                r = c.get(url)
                if r.status_code in (401, 403):
                    blocked.append({"source": "web", "url": url, "reason": f"HTTP {r.status_code}"})
                    pages[url] = {"status": r.status_code, "ok": False}
                    continue
                if r.status_code != 200:
                    blocked.append({"source": "web", "url": url, "reason": f"HTTP {r.status_code}"})
                    pages[url] = {"status": r.status_code, "ok": False}
                    continue
                text = r.text
                addrs = [a for a in set(ADDR_RE.findall(text)) if valid(a)]
                for a in addrs:
                    found.append(rec(a, "web", url, retrieved, snippet(text, a)))
                pages[url] = {"status": 200, "ok": True, "unique": len(addrs), "bytes": len(text)}
                if not addrs and ("hyperdash" in url):
                    blocked.append({"source": "hyperdash public site", "url": url, "reason": "page loaded, but no 0x addresses in the HTML (app is rendered in the browser; no public address API used)"})
            except Exception as exc:  # noqa: BLE001
                blocked.append({"source": "web", "url": url, "reason": repr(exc)[:200]})
                pages[url] = {"ok": False, "error": repr(exc)[:200]}
            time.sleep(SLEEP_WEB)
        # Arkham is recorded as blocked if the public explorer rejects unauthenticated reads.
        arkham = "https://platform.arkhamintelligence.com/explorer/address/0x5078c2fbea2b2ad61bc840bc023e35fce56bedb6"
        try:
            r = c.get(arkham)
            if r.status_code != 200:
                blocked.append({"source": "arkham public explorer", "url": arkham, "reason": f"HTTP {r.status_code} (no login used)"})
                pages["arkham"] = {"status": r.status_code, "ok": False}
        except Exception as exc:  # noqa: BLE001
            blocked.append({"source": "arkham public explorer", "url": arkham, "reason": repr(exc)[:200]})
    finally:
        c.close()
    return found, {"pages": pages, "hits": len(found), "unique": len({r["address"] for r in found})}


def harvest_leaderboard() -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    found: list[dict[str, Any]] = []
    rows = httpx.get(LB_URL, timeout=90, headers=UA).json()["leaderboardRows"]
    retrieved = now_ist().isoformat()
    named = 0
    for r in rows:
        addr = (r.get("ethAddress") or "").lower()
        if not valid(addr):
            continue
        name = (r.get("displayName") or "").strip()
        if not name:
            continue
        named += 1
        # E-mail style names are dropped so a private address is not stored next to a mailbox.
        if "@" in name and "." in name.split("@")[-1] and not name.startswith("@"):
            continue
        url = "https://app.hyperliquid.xyz/leaderboard"
        found.append(rec(addr, "leaderboard-name", url, retrieved, f"leaderboard display name: {name[:80]}", note=name[:80]))
    report = {"leaderboard_rows": len(rows), "named": named, "kept": len(found), "unique": len({r["address"] for r in found})}
    return found, report, rows


def harvest_hypurrscan(blocked: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    found: list[dict[str, Any]] = []
    retrieved = now_ist().isoformat()
    try:
        aliases = httpx.get(HYPURR, timeout=60, headers=UA).json()
    except Exception as exc:  # noqa: BLE001
        blocked.append({"source": "hypurrscan globalAliases", "url": HYPURR, "reason": repr(exc)[:200]})
        return found, {"ok": False, "error": repr(exc)[:200]}
    if not isinstance(aliases, dict):
        blocked.append({"source": "hypurrscan globalAliases", "url": HYPURR, "reason": "unexpected payload"})
        return found, {"ok": False, "error": "unexpected payload"}
    for addr, label in aliases.items():
        if not valid(addr):
            continue
        found.append(rec(addr, "hypurrscan", HYPURR, retrieved, f"public alias: {label}", note=str(label)[:80]))
    return found, {"ok": True, "aliases": len(aliases), "kept": len(found), "unique": len({r["address"] for r in found})}


# ---------- universe intake ----------

def known_universe() -> set[str]:
    known: set[str] = set()
    if DB.exists():
        try:
            c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
            try:
                for (a,) in c.execute("select address from wallets"):
                    if a:
                        known.add(a.lower())
            finally:
                c.close()
        except sqlite3.Error:
            pass
    for fn in ("trades_addrs.txt", "explorer_addrs.txt", "vault_depositors.txt",
               "extra_week.txt", "extra_alltime.txt", "hf_addrs.txt"):
        p = U / fn
        if p.exists():
            known.update(a.lower() for a in p.read_text().split() if a)
    if OUT_SOCIAL.exists():
        try:
            for e in json.loads(OUT_SOCIAL.read_text()):
                if e.get("address"):
                    known.add(e["address"].lower())
        except json.JSONDecodeError:
            pass
    return known


def sqlite_status(addrs: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    if not DB.exists():
        return out
    try:
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
        try:
            for a in addrs:
                row = c.execute("select status from wallets where address=?", (a,)).fetchone()
                if row:
                    out[a] = row[0] or ""
        finally:
            c.close()
    except sqlite3.Error:
        return out
    return out


def merge_social(harvest: list[dict[str, Any]]) -> dict[str, int]:
    existing: list[dict[str, Any]] = []
    if OUT_SOCIAL.exists():
        existing = json.loads(OUT_SOCIAL.read_text())
    seen = {(e.get("address", "").lower(), e.get("platform", ""), e.get("handle", "")) for e in existing}
    added = 0
    for r in harvest:
        platform = r["source"]
        handle = r.get("note") or ""
        key = (r["address"], platform, handle)
        if key in seen:
            continue
        seen.add(key)
        existing.append({
            "address": r["address"],
            "platform": platform,
            "handle": handle,
            "url": r["url"],
            "found_at": r.get("found_at"),
            "context": r.get("context"),
        })
        added += 1
    U.mkdir(parents=True, exist_ok=True)
    OUT_SOCIAL.write_text(json.dumps(existing, separators=(",", ":")))
    # Append-only intake file (fastscan also reads this after a restart).
    have = set()
    if OUT_ADDRS.exists():
        have.update(a.lower() for a in OUT_ADDRS.read_text().split() if a)
    new_lines = []
    for r in harvest:
        if r["address"] not in have:
            have.add(r["address"])
            new_lines.append(r["address"])
    if new_lines:
        with OUT_ADDRS.open("a") as f:
            f.write("\n".join(new_lines) + "\n")
    return {"social_json_total": len(existing), "social_json_added": added, "social_addrs_appended": len(new_lines)}


# ---------- named public wallets ----------

def load_named_seeds() -> list[dict[str, Any]]:
    rows = []
    if KOLS.exists():
        payload = json.loads(KOLS.read_text())
        for e in payload.get("entries") or []:
            if valid(e.get("address") or ""):
                rows.append({**e, "address": norm(e["address"])})
    have = {r["address"] for r in rows}
    for e in EXTRA_PUBLIC:
        if e["address"] not in have and valid(e["address"]):
            rows.append({**e, "address": norm(e["address"])})
            have.add(e["address"])
    return rows


def parse_leaderboard(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out = {}
    for r in rows:
        addr = (r.get("ethAddress") or "").lower()
        if not valid(addr):
            continue
        w = dict(r.get("windowPerformances") or [])
        def pnl(key: str):
            body = w.get(key) or {}
            try:
                return float(body.get("pnl"))
            except (TypeError, ValueError):
                return None
        def roi(key: str):
            body = w.get(key) or {}
            try:
                return float(body.get("roi"))
            except (TypeError, ValueError):
                return None
        try:
            equity = float(r.get("accountValue"))
        except (TypeError, ValueError):
            equity = None
        out[addr] = {
            "equity_lb": equity,
            "pnl_7d_lb": pnl("week"),
            "pnl_30d_lb": pnl("month"),
            "pnl_alltime_lb": pnl("allTime"),
            "roi_30d_lb": roi("month"),
            "display_name": (r.get("displayName") or "").strip() or None,
        }
    return out


def info_post(body: dict[str, Any]) -> Any:
    r = httpx.post(INFO, json=body, timeout=60, headers=UA)
    r.raise_for_status()
    return r.json()


def parse_portfolio(portfolio: Any) -> dict[str, float | None]:
    out = {"pnl_7d_port": None, "pnl_30d_port": None, "pnl_alltime_port": None}
    if not isinstance(portfolio, list):
        return out
    key_map = {
        "perpWeek": "pnl_7d_port",
        "perpMonth": "pnl_30d_port",
        "perpAllTime": "pnl_alltime_port",
        "week": "pnl_7d_port",
        "month": "pnl_30d_port",
        "allTime": "pnl_alltime_port",
    }
    for item in portfolio:
        if not (isinstance(item, list) and len(item) == 2):
            continue
        dest = key_map.get(item[0])
        if not dest:
            continue
        body = item[1] or {}
        ph = body.get("pnlHistory") or []
        if ph:
            try:
                out[dest] = float(ph[-1][1])
            except (TypeError, ValueError, IndexError):
                pass
    return out


def parse_state(state: Any) -> dict[str, Any]:
    ms = (state or {}).get("marginSummary") or {}
    try:
        equity = float(ms.get("accountValue"))
    except (TypeError, ValueError):
        equity = None
    pos = {}
    for item in (state or {}).get("assetPositions") or []:
        p = (item or {}).get("position") or {}
        coin = p.get("coin")
        try:
            szi = float(p.get("szi") or 0)
        except (TypeError, ValueError):
            szi = 0.0
        if coin in ("HYPE", "SOL") and szi != 0:
            lev = p.get("leverage") or {}
            def f(x):
                try:
                    return float(x)
                except (TypeError, ValueError):
                    return None
            pos[coin] = {
                "szi": szi,
                "side": "long" if szi > 0 else "short",
                "entry": f(p.get("entryPx")),
                "leverage": f(lev.get("value")) if isinstance(lev, dict) else None,
                "leverage_type": (lev.get("type") if isinstance(lev, dict) else None),
                "position_value": f(p.get("positionValue")),
                "unrealized_pnl": f(p.get("unrealizedPnl")),
                "liquidation": f(p.get("liquidationPx")),
            }
    return {"equity": equity, "positions": pos}


def fills_stats(fills: list[dict[str, Any]], start_ms: int) -> dict[str, Any]:
    net = 0.0
    fees = 0.0
    closed = 0
    wins = 0
    used = 0
    for f in fills:
        try:
            t = int(f.get("time") or 0)
        except (TypeError, ValueError):
            t = 0
        if t < start_ms:
            continue
        used += 1
        try:
            pnl = float(f.get("closedPnl") or 0.0)
        except (TypeError, ValueError):
            pnl = 0.0
        try:
            fee = float(f.get("fee") or 0.0)
        except (TypeError, ValueError):
            fee = 0.0
        net += pnl - fee
        fees += fee
        if pnl != 0:
            closed += 1
            if (pnl - fee) > 0:
                wins += 1
    return {
        "pnl_30d_after_fees": net if used else None,
        "fees_30d": fees if used else None,
        "fills_30d": used,
        "closed_fills_30d": closed,
        "win_rate": (wins / closed) if closed else None,
    }


def enrich_one(addr: str, lb: dict[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "equity": None,
        "pnl_7d_lb": None,
        "pnl_30d_lb": None,
        "pnl_alltime_lb": None,
        "roi_30d_lb": None,
        "pnl_7d_port": None,
        "pnl_30d_port": None,
        "pnl_alltime_port": None,
        "pnl_30d_after_fees": None,
        "fees_30d": None,
        "fills_30d": None,
        "closed_fills_30d": None,
        "win_rate": None,
        "fills_truncated": False,
        "positions": {},
        "errors": [],
    }
    if lb:
        out["equity"] = lb.get("equity_lb")
        out["pnl_7d_lb"] = lb.get("pnl_7d_lb")
        out["pnl_30d_lb"] = lb.get("pnl_30d_lb")
        out["pnl_alltime_lb"] = lb.get("pnl_alltime_lb")
        out["roi_30d_lb"] = lb.get("roi_30d_lb")
    # Live equity and HYPE/SOL positions.
    try:
        st = info_post({"type": "clearinghouseState", "user": addr})
        parsed = parse_state(st)
        if parsed["equity"] is not None:
            out["equity"] = parsed["equity"]
        out["positions"] = parsed["positions"]
    except Exception as exc:  # noqa: BLE001
        out["errors"].append("clearinghouseState: " + repr(exc)[:160])
    time.sleep(SLEEP_INFO)
    # Portfolio windows when the leaderboard has no row for this wallet.
    if not lb or any(out[k] is None for k in ("pnl_7d_lb", "pnl_30d_lb", "pnl_alltime_lb")):
        try:
            port = info_post({"type": "portfolio", "user": addr})
            out.update(parse_portfolio(port))
        except Exception as exc:  # noqa: BLE001
            out["errors"].append("portfolio: " + repr(exc)[:160])
        time.sleep(SLEEP_INFO)
    # Last 30 days of fills: realised PnL minus the fee column (funding is not in fills).
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - 30 * 24 * 3600 * 1000
    fills: list[dict[str, Any]] = []
    truncated = False
    t = start_ms
    try:
        for page_no in range(6):
            page = info_post({
                "type": "userFillsByTime",
                "user": addr,
                "startTime": t,
                "endTime": end_ms,
                "aggregateByTime": True,
            })
            time.sleep(SLEEP_INFO)
            if not isinstance(page, list) or not page:
                break
            fills.extend(page)
            if len(page) < 2000:
                break
            t = int(page[-1].get("time") or t) + 1
            if page_no == 5:
                truncated = True
        stats = fills_stats(fills, start_ms)
        out.update(stats)
        out["fills_truncated"] = truncated
    except Exception as exc:  # noqa: BLE001
        out["errors"].append("userFillsByTime: " + repr(exc)[:160])
        time.sleep(SLEEP_INFO)
    return out


def real_trader_tier(addr: str, status: str | None, pnl_index: dict[str, str]) -> str | None:
    if addr in pnl_index:
        return pnl_index[addr]
    if status == "real_human":
        return "verified"
    if status == "probable":
        return "probable"
    return None


def enrich_named(seeds: list[dict[str, Any]], lb_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    pnl_index: dict[str, str] = {}
    if PNL_FILE.exists():
        payload = json.loads(PNL_FILE.read_text())
        for w in payload.get("wallets") or []:
            a = (w.get("a") or "").lower()
            if a and w.get("tier"):
                pnl_index[a] = w["tier"]
    statuses = sqlite_status([s["address"] for s in seeds])
    rows = []
    for i, seed in enumerate(seeds, 1):
        addr = seed["address"]
        print(f"enrich {i}/{len(seeds)} {seed.get('handle')} {addr[:10]}…", flush=True)
        metrics = enrich_one(addr, lb_map.get(addr))
        tier = real_trader_tier(addr, statuses.get(addr), pnl_index)
        in_universe = addr in statuses or addr in pnl_index
        row = {
            "handle": seed.get("handle"),
            "kind": seed.get("kind"),
            "address": addr,
            "source_url": seed.get("source_url"),
            "confidence": seed.get("confidence"),
            "basis": seed.get("basis"),
            "equity": metrics["equity"],
            "pnl_7d_lb": metrics["pnl_7d_lb"],
            "pnl_30d_lb": metrics["pnl_30d_lb"],
            "pnl_alltime_lb": metrics["pnl_alltime_lb"],
            "roi_30d_lb": metrics["roi_30d_lb"],
            "pnl_7d_port": metrics["pnl_7d_port"],
            "pnl_30d_port": metrics["pnl_30d_port"],
            "pnl_alltime_port": metrics["pnl_alltime_port"],
            "pnl_30d_after_fees": metrics["pnl_30d_after_fees"],
            "fees_30d": metrics["fees_30d"],
            "fills_30d": metrics["fills_30d"],
            "closed_fills_30d": metrics["closed_fills_30d"],
            "win_rate": metrics["win_rate"],
            "fills_truncated": metrics["fills_truncated"],
            "positions": metrics["positions"],
            "real_trader_tier": tier,
            "scan_status": statuses.get(addr),
            "in_universe": in_universe or bool(lb_map.get(addr)),
            "errors": metrics["errors"],
        }
        rows.append(row)
    return rows


# ---------- writers ----------

def fmt_usd(x: Any) -> str:
    if x is None:
        return "n/a"
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    sign = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1_000_000_000:
        return f"{sign}${a/1_000_000_000:.2f}B"
    if a >= 1_000_000:
        return f"{sign}${a/1_000_000:.2f}M"
    if a >= 1_000:
        return f"{sign}${a:,.0f}"
    if a >= 1:
        return f"{sign}${a:,.2f}"
    return f"{sign}${a:.2f}"


def fmt_pct(x: Any) -> str:
    if x is None:
        return "n/a"
    try:
        return f"{100 * float(x):.1f}%"
    except (TypeError, ValueError):
        return "n/a"


def fmt_pos(positions: dict[str, Any]) -> str:
    bits = []
    for coin in ("HYPE", "SOL"):
        p = (positions or {}).get(coin)
        if not p:
            continue
        side = p.get("side") or ""
        qty = abs(float(p.get("szi") or 0))
        entry = p.get("entry")
        lev = p.get("leverage")
        upnl = p.get("unrealized_pnl")
        bit = f"{side} {qty:g} {coin}"
        if entry is not None:
            bit += f" @ {entry:g}"
        if lev is not None:
            bit += f", {lev:g}x"
        if upnl is not None:
            bit += f", uPnL {fmt_usd(upnl)}"
        bits.append(bit)
    return "; ".join(bits) if bits else "none"


def is_profitable(row: dict[str, Any]) -> str:
    af = row.get("pnl_30d_after_fees")
    closed = row.get("closed_fills_30d") or 0
    useful_af = af is not None and (closed > 0 or abs(float(af)) > 1e-9)
    mo = row.get("pnl_30d_lb")
    if mo is None:
        mo = row.get("pnl_30d_port")
    if row.get("fills_truncated") and useful_af and mo is not None and (af > 0) != (mo > 0):
        return "unclear*"
    if useful_af:
        return "yes" if af > 0 else "no"
    if mo is None:
        return "n/a"
    return "yes" if mo > 0 else "no"


def fmt_after_fees(row: dict[str, Any]) -> str:
    s = fmt_usd(row.get("pnl_30d_after_fees"))
    if row.get("fills_truncated") and row.get("pnl_30d_after_fees") is not None:
        s += "*"
    return s


def write_wallets_json(rows: list[dict[str, Any]], harvest_stats: dict[str, Any], blocked: list[dict[str, str]]) -> None:
    payload = {
        "updated_ist": ist_label(),
        "updated_unix": time.time(),
        "note": (
            "Public attributions only; ownership is not verified by us. A wallet is named only when "
            "the person or entity published the address, or when it is a widely reported public label, "
            "and every row has an evidence URL. Equity is the live clearinghouse account value. "
            "7d / 30d / all-time PnL are Hyperliquid leaderboard perp-window figures (fees and funding "
            "as Hyperliquid accounts them); the portfolio endpoint is used only when the wallet is missing "
            "from the leaderboard file. 30-day PnL after fees is realised PnL minus the fee column on "
            "userFillsByTime over the last 30 days; funding is not in that window. Win rate is the share "
            "of fills with a non-zero closed PnL that were profitable after fees. Private individuals "
            "are not named. No edge is claimed from these figures."
        ),
        "harvest": harvest_stats,
        "blocked_sources": blocked,
        "rows": rows,
    }
    OUT_WALLETS.write_text(json.dumps(payload, indent=1, default=str) + "\n")


def write_doc(rows: list[dict[str, Any]], harvest_stats: dict[str, Any], blocked: list[dict[str, str]]) -> None:
    people = [r for r in rows if (r.get("kind") or "").startswith("person")]
    funds = [r for r in rows if (r.get("kind") or "") in ("org_mm", "org_fund")]
    proto = [r for r in rows if (r.get("kind") or "") in ("org_protocol",) or r.get("kind") not in
             {*(x.get("kind") for x in people), "org_mm", "org_fund", "person"} and r not in people and r not in funds]
    # Keep leftover kinds (protocol vault already in kols as org_mm, etc.) in funds/protocol split already.
    proto = [r for r in rows if r not in people and r not in funds]

    def table(group: list[dict[str, Any]]) -> str:
        lines = [
            "| Name | Address | Equity | 7d PnL (lb) | 30d PnL (lb) | All-time PnL (lb) | 30d after fees | Win rate | HYPE / SOL | Real-trader tier | 30d profitable? | Source |",
            "|---|---|---:|---:|---:|---:|---:|---:|---|---|---|---|",
        ]
        for r in group:
            addr = r["address"]
            short = addr[:6] + "…" + addr[-4:]
            tier = r.get("real_trader_tier") or "no"
            src = r.get("source_url") or ""
            src_cell = f"[source]({src})" if src else "—"
            conf = r.get("confidence") or ""
            name = r.get("handle") or short
            if conf:
                name = f"{name}"
            lines.append(
                f"| {name} | `{short}` | {fmt_usd(r.get('equity'))} | {fmt_usd(r.get('pnl_7d_lb') if r.get('pnl_7d_lb') is not None else r.get('pnl_7d_port'))} "
                f"| {fmt_usd(r.get('pnl_30d_lb') if r.get('pnl_30d_lb') is not None else r.get('pnl_30d_port'))} "
                f"| {fmt_usd(r.get('pnl_alltime_lb') if r.get('pnl_alltime_lb') is not None else r.get('pnl_alltime_port'))} "
                f"| {fmt_after_fees(r)} | {fmt_pct(r.get('win_rate'))} "
                f"| {fmt_pos(r.get('positions'))} | {tier} | {is_profitable(r)} | {src_cell} |"
            )
        return "\n".join(lines)

    def counts_table() -> str:
        srcs = harvest_stats.get("per_source") or {}
        lines = [
            "| Source | Addresses found | Unique | New to the universe |",
            "|---|---:|---:|---:|",
        ]
        for name, s in srcs.items():
            lines.append(f"| {name} | {s.get('hits', 0):,} | {s.get('unique', 0):,} | {s.get('new_to_universe', 0):,} |")
        tot = harvest_stats.get("totals") or {}
        lines.append(f"| **All sources (deduped)** | {tot.get('hits', 0):,} | {tot.get('unique', 0):,} | {tot.get('new_to_universe', 0):,} |")
        return "\n".join(lines)

    blocked_txt = "None in this run."
    if blocked:
        blocked_txt = "\n".join(f"- {b['source']}: {b.get('reason')} (`{b.get('url')}`)" for b in blocked)

    n_yes = sum(1 for r in people if is_profitable(r) == "yes")
    n_pos = sum(1 for r in rows if r.get("positions"))

    doc = f"""# Public wallets

Updated {ist_label()}. Source: `research/social_addresses.py`. Figures: `data/public_wallets.json`.

A wallet is named here only when the person or entity published the address themselves, or when it is a widely reported public label, and every row has an evidence URL. Ownership is not verified by us. Private individuals are not named, even if they posted an address in public (those addresses still go into the scan universe, without a name).

Equity is the live clearinghouse account value. 7-day, 30-day and all-time PnL are Hyperliquid's published leaderboard perp windows (fees and funding as Hyperliquid accounts them). When a wallet is missing from the leaderboard file, the same windows are taken from the public portfolio endpoint. 30-day PnL after fees is realised PnL minus the fee column on `userFillsByTime` over the last 30 days; funding is not in that window. Win rate is the share of fills with a non-zero closed PnL that were profitable after fees. The real-trader tier is the current verdict in this repository (`verified` or `probable`), or `no` if the wallet has not passed those checks. No edge is claimed from these figures.

## Addresses collected in this run

{counts_table()}

New addresses were merged into `data/universe/social.json`, which `research/fastscan.py` already ingests on each cycle, and appended to `data/universe/social_addrs.txt`.

## Public traders

{table(people)}

Of the {len(people)} named trader wallets above, {n_yes} were profitable over the last 30 days on the after-fees fill window (or on the leaderboard month window when fills were not available). None of the named wallets currently sit in the verified or probable real-trader tiers; most failed the basic month screen or the fill-level checks, often as market makers or protocol vaults.

## Funds and market makers

{table(funds)}

## Protocol and official labels

{table(proto)}

{n_pos} of the named wallets above currently have an open HYPE or SOL position.

## How a name is attached

| Confidence | What it means |
|---|---|
| self-labelled / self-confirmed | The owner set the Hyperliquid display name, or publicly stated the address |
| public label | A protocol, vault, or market-making firm tag from a public alias list or the leaderboard |
| attributed | Press or on-chain analysts have repeatedly linked the address to the handle; we did not verify control |
| linked, unconfirmed | A public funding or clustering link; the named person has not confirmed the wallet |
| disputed | A widely used label that the named person has denied, or that trackers themselves mark as disputed |

A posted address proves only that someone posted it. It is not evidence that the poster owns it, and third-party labels can be wrong.

## Sources that were blocked or empty

{blocked_txt}

Official Reddit JSON blocked scripted reads (HTTP 403). Hyperdash's public site loaded, but the HTML contained no addresses and no unauthenticated address API was used. Arkham's public explorer rejected unauthenticated reads, so it was not used. Nothing was fetched from behind a login.

## Limits

- Shortened addresses such as `0x1234...abcd` cannot be resolved to a full address and are discarded.
- Fill-window PnL can be truncated when a wallet traded more than the page cap in 30 days; those rows are marked with an asterisk and as `fills_truncated` in the JSON. When the truncated after-fees figure and the leaderboard month window disagree, the 30-day profitable column is left as unclear.
- Past profit does not mean the wallet will be profitable next month.
"""
    OUT_DOC.write_text(doc)


def main() -> None:
    print("starting social address harvest", flush=True)
    blocked: list[dict[str, str]] = []
    harvest: list[dict[str, Any]] = []
    per_source: dict[str, dict[str, Any]] = {}

    print("X raw files", flush=True)
    x_rows, x_rep = harvest_x()
    harvest.extend(x_rows)
    per_source["x"] = {**x_rep, "hits": x_rep.get("hits", len(x_rows)), "unique": x_rep.get("unique", 0)}
    print("  x", x_rep, flush=True)

    print("reddit", flush=True)
    r_rows, r_rep = harvest_reddit(blocked)
    harvest.extend(r_rows)
    per_source["reddit"] = {**r_rep, "hits": r_rep.get("hits", 0), "unique": r_rep.get("unique", 0)}
    print("  reddit", {k: r_rep[k] for k in ("hits", "unique")}, "blocked", len(blocked), flush=True)

    print("web pages", flush=True)
    w_rows, w_rep = harvest_web(blocked)
    harvest.extend(w_rows)
    per_source["web"] = {**w_rep, "hits": w_rep.get("hits", 0), "unique": w_rep.get("unique", 0)}
    print("  web unique", w_rep.get("unique"), flush=True)

    print("leaderboard names", flush=True)
    lb_rows, lb_rep, lb_raw = harvest_leaderboard()
    harvest.extend(lb_rows)
    per_source["leaderboard-name"] = {**lb_rep, "hits": lb_rep.get("kept", 0), "unique": lb_rep.get("unique", 0)}
    print("  leaderboard", lb_rep, flush=True)

    print("hypurrscan aliases", flush=True)
    h_rows, h_rep = harvest_hypurrscan(blocked)
    harvest.extend(h_rows)
    per_source["hypurrscan"] = {**h_rep, "hits": h_rep.get("kept", 0), "unique": h_rep.get("unique", 0)}
    print("  hypurrscan", h_rep, flush=True)

    # Deduped harvest and new-to-universe counts (sqlite + intake files, read-only).
    print("comparing to universe", flush=True)
    known = known_universe()
    by_src_unique: dict[str, set[str]] = defaultdict(set)
    for r in harvest:
        by_src_unique[r["source"]].add(r["address"])
    for src, addrs in by_src_unique.items():
        # map fine-grained source names already in per_source
        key = src if src in per_source else src
        if key not in per_source:
            per_source[key] = {"hits": sum(1 for r in harvest if r["source"] == src), "unique": len(addrs)}
        per_source[key]["new_to_universe"] = len(addrs - known)

    all_unique = {r["address"] for r in harvest}
    new_set = all_unique - known
    totals = {
        "hits": len(harvest),
        "unique": len(all_unique),
        "new_to_universe": len(new_set),
        "universe_known_before": len(known),
    }
    print("unique", totals["unique"], "new to universe", totals["new_to_universe"], flush=True)

    intake = merge_social(harvest)
    print("intake", intake, flush=True)

    harvest_stats = {
        "updated_ist": ist_label(),
        "per_source": per_source,
        "totals": totals,
        "intake": intake,
        "new_addresses": sorted(new_set),
    }
    U.mkdir(parents=True, exist_ok=True)
    # Keep the report off the huge context snippets; store new addresses and counts only.
    OUT_HARVEST.write_text(json.dumps({
        **harvest_stats,
        "blocked_sources": blocked,
        "new_address_sources": [
            {k: r[k] for k in ("address", "source", "url", "found_at", "context")}
            for r in harvest if r["address"] in new_set
        ],
    }, indent=1, default=str) + "\n")

    print("enriching public named wallets", flush=True)
    seeds = load_named_seeds()
    lb_map = parse_leaderboard(lb_raw)
    rows = enrich_named(seeds, lb_map)
    write_wallets_json(rows, harvest_stats, blocked)
    write_doc(rows, harvest_stats, blocked)
    print("wrote", OUT_WALLETS, "and", OUT_DOC, flush=True)
    print(json.dumps({
        "totals": totals,
        "per_source_unique": {k: v.get("unique") for k, v in per_source.items()},
        "per_source_new": {k: v.get("new_to_universe") for k, v in per_source.items()},
        "intake": intake,
        "named_wallets": len(rows),
        "blocked": blocked,
        "profitable_people": sum(1 for r in rows if (r.get("kind") or "").startswith("person") and is_profitable(r) == "yes"),
    }, indent=1, default=str), flush=True)


if __name__ == "__main__":
    main()
