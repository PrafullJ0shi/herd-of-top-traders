"""Merge the leaderboard census (data/census.json, written by research.census) with the new-source census
(data/census_extra.json, research.census_extra) into data/census_all.json and site/data/census_all.json.
One address counts once. Ranking: month ROI % on one basis for everyone (month perp PnL / mean account value, Hyperliquid portfolio perpMonth).
Run: .venv/bin/python -m research.census_merge"""
from __future__ import annotations
import asyncio, json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from app import config
from app.hl_client import HyperliquidClient
from app.rate_limit import WeightBucket

ROOT = config.ROOT
CACHE = ROOT / "data/census_work_extra/roi.json"


def jload(p: Path, default=None):
    for _ in range(3):
        try:
            return json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            time.sleep(1)
    return default


async def main() -> None:
    L, E = jload(ROOT / "data/census.json"), jload(ROOT / "data/census_extra.json", {})
    fix = (datetime.fromtimestamp(L["updated_unix"], timezone.utc) + timedelta(hours=5, minutes=30)).strftime("%d %b %Y, %H:%M") + " IST"
    if L.get("updated_ist") != fix:                      # the running census process may still carry an old label: derive it from the unix time (UTC + 5:30)
        L["updated_ist"] = fix
        for p in ("data/census.json", "site/data/census.json"):
            (ROOT / p).write_text(json.dumps(L, separators=(",", ":")))
    async with HyperliquidClient() as client:
        client.bucket = WeightBucket(capacity=300, refill_per_minute=300)
        rows = await client.fetch_leaderboard()
        by_short: dict[str, list[str]] = {}
        for r in rows:
            a = r["ethAddress"].lower(); by_short.setdefault(a[:6] + "…" + a[-4:], []).append(a)
        people: dict[str, dict] = {}
        for r in L["top"]:
            full = by_short.get(r["a"], [None])
            if len(full) != 1 or full[0] is None:
                continue
            people[full[0]] = {"address": full[0], "a": r["a"], "sources": ["leaderboard"], "score": r["score"], "pnl30d": r["pnl30d"], "roi_hl": r["roi"]}
        for r in E.get("passers", []):
            p = people.setdefault(r["address"], {"address": r["address"], "a": r["a"], "sources": [], "score": r["score"], "pnl30d": r["pnl30d"], "roi_hl": r.get("roi_hl")})
            on_lb = r["kind"] == "in_pool"
            for s in (["leaderboard"] if on_lb else []) + r["tags"]:
                if s not in p["sources"]:
                    p["sources"].append(s)
        cache = jload(CACHE, {}) or {}
        async def pf(a):
            if a in cache:
                return
            try:
                body = next((i[1] for i in await client.portfolio(a) if i[0] == "perpMonth"), {})
                av = [float(x[1]) for x in body.get("accountValueHistory") or []]; ph = body.get("pnlHistory") or []
                cache[a] = (float(ph[-1][1]) / (sum(av) / len(av))) if av and ph and sum(av) > 0 else None
            except Exception:  # noqa: BLE001
                pass
        await asyncio.gather(*[pf(a) for a in people])
        CACHE.write_text(json.dumps(cache))
    from research.audit import model as NM
    qcs = {}
    for d in ("census_work", "census_work_extra"):
        qcs.update(jload(ROOT / f"data/{d}/quality.json", {}) or {})
    sched = [a for a in list(people) if (qcs.get(a) or {}).get("stats") and NM.hard_reject(qcs[a]["stats"], qcs[a].get("maker"), qcs[a].get("human"), {}) == "scheduled_bot"]
    for a in sched:
        people.pop(a)
    for a, p in people.items():
        p["roi_month"] = cache.get(a)
    ranked = sorted(people.values(), key=lambda p: -(p["roi_month"] if p["roi_month"] is not None else -9))
    ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    per_src = {"leaderboard": {"found": L["universe"], "screened": L["screened"], "passed": L["real_humans"], "new_passed": L["real_humans"]}}
    new_union = {a for a, p in people.items() if p["sources"] and "leaderboard" not in p["sources"]}
    for t, s in (E.get("per_source") or {}).items():
        per_src[t] = {"found": s["found"], "off_leaderboard": s["off_leaderboard"] + s.get("lb_window", 0), "in_pool": s["in_pool"], "screened": s["screened"], "passed": s["passed"], "new_passed": s["passed_new"],
                      "already_rejected_by_basic_screen": s["lb_rejected"] + s["basic_fail"]}
    out = {"updated_unix": time.time(), "updated_ist": ist.strftime("%d %b %Y, %H:%M") + " IST", "target": 100,
           "real_humans": len(people), "excluded_scheduled_bots": len(sched), "from_leaderboard_only": sum(1 for p in people.values() if p["sources"] == ["leaderboard"]), "from_new_sources_only": len(new_union),
           "leaderboard": {"universe": L["universe"], "screened": L["screened"], "passed": L["real_humans"], "complete": L["complete"]},
           "per_source": per_src, "reasons_new_sources": E.get("reasons"), "roi_basis": "month perp PnL divided by mean account value over the month",
           "top": [{"a": p["a"], "roi": p["roi_month"], "pnl30d": p["pnl30d"], "score": p["score"], "source": p["sources"][0] if len(p["sources"]) == 1 else "+".join(p["sources"])} for p in ranked[:100]],
           "note": "Same fixed human and quality checks for every source; none loosened. A wallet found by several sources counts once."}
    for p in ("data/census_all.json", "site/data/census_all.json"):
        (ROOT / p).write_text(json.dumps(out, separators=(",", ":")))
    fs, col, soc = jload(ROOT / "data/universe/fastscan_stats.json"), jload(ROOT / "data/universe/collector.json", {}), jload(ROOT / "data/universe/social_report.json", {})
    if fs:
        st = fs["by_status"]; n = lambda *k: sum(st.get(x, 0) for x in k)
        uni = {"updated_unix": time.time(), "total": fs["total"], "by_source": fs["by_source"], "trade_feed_wallets": col.get("addresses"), "explorer_wallets": (jload(ROOT / "data/universe/explorer.json", {}) or {}).get("addresses"), "bulkscan": jload(ROOT / "data/universe/bulkscan.json", {}), "social": soc.get("unique_addresses_by_platform"),
               "leaderboard_pool": n("census_pool"), "leaderboard_basic_fail": n("lb_basic_fail"), "stage_a_pass": n("A_pass", "B_pass", "B_fail", "C_fail", "real_human", "probable"), "stage_a_tiny": n("A_tiny"),
               "stage_b_pass": n("B_pass", "C_fail", "real_human", "probable"), "stage_b_fail": n("B_fail"), "real_humans_fastscan": n("real_human"), "probable_fastscan": n("probable"), "unscreened": n("new", "B_pass", "A_pass"), "rates_per_min": fs["meta"],
               "real_humans_total": n("real_human") + n("probable"), "census_only_real_humans": len(people)}
        au = jload(ROOT / "data/audit/audit.json", {}).get("bulk", {})
        uni.update({"scored_pass": n("real_human") + n("probable"), "scored_screened": au.get("wallets_with_cached_fills"), "strict_pass_screened": n("real_human")})
        (ROOT / "site/data/universe.json").write_text(json.dumps(uni, separators=(",", ":")))
    try:
        from research.universe import vizdata
        vizdata.main()                                 # data for the scatter chart and the trader table on the site
    except Exception as exc:  # noqa: BLE001
        print("vizdata skipped:", exc)
    print("merged:", out["real_humans"], "real humans;", out["from_new_sources_only"], "only via new sources")


if __name__ == "__main__":
    asyncio.run(main())
