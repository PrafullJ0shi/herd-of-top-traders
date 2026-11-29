"""Harvest FULL 0x addresses tied to public handles (public data only; nothing is posted, no one is contacted).
Sources: Hyperliquid leaderboard display names (owner-chosen, 1,400+ named wallets, some with an X handle), public Telegram channel web previews (t.me/s/<channel>, paged),
GitHub repo files, and X posts saved from the X MCP read tools (research/social/x_raw/*.json, see --x). Output data/universe/social.json:
  [{address, platform, handle, url, note}]. Only public handles are kept (e-mail style names are dropped). Run: .venv/bin/python -m research.social_finder [--x]"""
import json, re, sys, time, glob
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / "data/universe/social.json"
A = re.compile(r"0x[0-9a-fA-F]{40}"); UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) herd-research"}
TG = ["HyperliquidWhaleAlert", "hyperliquidwhales", "onchainlens", "HyperliquidTrades", "hl_whales", "hyperliquid_whales", "hyperliquid_whale_alert"]
HANDLE = re.compile(r"(?:x\.com/|twitter\.com/|@)([A-Za-z0-9_]{3,15})\b", re.I)
GH_QUERIES = ["hyperliquid copy trading wallets", "hyperliquid top traders wallets", "hyperliquid smart money wallets", "hyperliquid whale addresses"]


def leaderboard_names(out):
    rows = httpx.get("https://stats-data.hyperliquid.xyz/Mainnet/leaderboard", timeout=90, headers=UA).json()["leaderboardRows"]
    n = 0
    for r in rows:
        name = (r.get("displayName") or "").strip()
        if not name or "@" in name and "." in name.split("@")[-1] and not name.startswith("@"):   # drop e-mail style names
            continue
        m = HANDLE.search(name)
        out.append({"address": r["ethAddress"].lower(), "platform": "leaderboard-name", "handle": ("@" + m.group(1)) if m else name[:40],
                    "url": ("https://x.com/" + m.group(1)) if m else "https://app.hyperliquid.xyz/leaderboard", "x_handle": bool(m)}); n += 1
    return n


def telegram(out, pages=25):
    c = httpx.Client(timeout=30, headers=UA, follow_redirects=True); counts = {}
    for ch in TG:
        before = None; k = 0
        for _ in range(pages):
            r = c.get(f"https://t.me/s/{ch}" + (f"?before={before}" if before else ""))
            if r.status_code != 200:
                break
            ids = [int(i) for i in re.findall(rf'data-post="{ch}/(\d+)"', r.text, re.I)]
            if not ids:
                break
            for blk in re.split(r'(?=data-post=")', r.text)[1:]:
                m = re.match(rf'data-post="({ch}/\d+)"', blk, re.I)
                for a in set(A.findall(blk)):
                    out.append({"address": a.lower(), "platform": "telegram", "handle": "t.me/" + ch, "url": f"https://t.me/{m.group(1)}" if m else f"https://t.me/s/{ch}"}); k += 1
            before = min(ids); time.sleep(0.4)
        counts[ch] = k
    return counts


def github(out, budget=40):
    c = httpx.Client(timeout=30, headers=UA); used = 0; repos = {}
    for q in GH_QUERIES:
        r = c.get("https://api.github.com/search/repositories", params={"q": q, "per_page": 20}); used += 1
        if r.status_code != 200:
            break
        for i in r.json().get("items", []):
            repos[i["full_name"]] = i["default_branch"]
    n = 0
    for full, br in repos.items():
        if used >= budget:
            break
        t = c.get(f"https://api.github.com/repos/{full}/git/trees/{br}?recursive=1"); used += 1
        if t.status_code != 200:
            continue
        files = [x["path"] for x in t.json().get("tree", []) if x["type"] == "blob" and x.get("size", 0) < 400_000 and x["path"].lower().endswith((".md", ".json", ".csv", ".txt", ".py", ".yaml", ".yml", ".ts"))][:40]
        for p in files:
            raw = c.get(f"https://raw.githubusercontent.com/{full}/{br}/{p}")
            for a in set(A.findall(raw.text)):
                out.append({"address": a.lower(), "platform": "github", "handle": full.split("/")[0], "url": f"https://github.com/{full}/blob/{br}/{p}"}); n += 1
    return n, len(repos), used


def x_files(out):
    n = 0
    for f in glob.glob(str(ROOT / "research/social/x_raw/*.json")):
        txt = Path(f).read_text()
        for m in re.finditer(r'"text":"((?:[^"\\]|\\.)*)","url":"(https://x\.com/([A-Za-z0-9_]+)/status/\d+)"', txt):
            for a in set(A.findall(m.group(1))):
                out.append({"address": a.lower(), "platform": "x", "handle": "@" + m.group(3), "url": m.group(2)}); n += 1
    return n


def main():
    out, rep = [], {}
    rep["leaderboard_names"] = leaderboard_names(out)
    rep["telegram"] = telegram(out)
    rep["github"] = github(out)
    if "--x" in sys.argv or glob.glob(str(ROOT / "research/social/x_raw/*.json")):
        rep["x_posts_addresses"] = x_files(out)
    seen, uniq = set(), []
    for e in out:
        k = (e["address"], e["platform"], e["handle"])
        if k not in seen:
            seen.add(k); uniq.append(e)
    OUT.parent.mkdir(parents=True, exist_ok=True); OUT.write_text(json.dumps(uniq, separators=(",", ":")))
    by = {}
    for e in uniq:
        by.setdefault(e["platform"], set()).add(e["address"])
    rep["unique_addresses_by_platform"] = {k: len(v) for k, v in by.items()}; rep["total_unique_addresses"] = len({e["address"] for e in uniq})
    (ROOT / "data/universe/social_report.json").write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
