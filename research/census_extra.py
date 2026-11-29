"""Census, new sources: screen wallets found OUTSIDE the leaderboard pool (X posts, public web lists, Reddit, GitHub, vault leaders)
with the SAME checks as research/census.py (app/quality.py human verdict, none loosened).
Candidate lists: data/census_src/candidates.json. Rules for a candidate:
  - on the leaderboard and inside the 4,262-wallet basic-screen pool  -> screened here too (tagged with the source that found it)
  - on the leaderboard but outside the pool                           -> already rejected by the basic screen, dropped (same rule)
  - not on the leaderboard                                            -> basic screen on live data (equity >= $2,000, month perp PnL > 0), then the same checks
Output data/census_extra.json (full result, resumable). Own work dir data/census_work_extra.
Run: setsid nohup .venv/bin/python -m research.census_extra >> /tmp/census_extra.log 2>&1 &"""
from __future__ import annotations
import asyncio, json, logging, shutil, time
from app import config, sweep as S
from app.hl_client import HyperliquidClient
from app.rate_limit import WeightBucket

ROOT = config.ROOT
WORK = ROOT / "data/census_work_extra"
OUT = ROOT / "data/census_extra.json"
PER_MIN = 450
log = logging.getLogger("census_extra")


def seed(name: str) -> None:
    dst = WORK / name
    if dst.exists():
        return
    for src in (ROOT / "data/census_work" / name, ROOT / "data" / name):
        try:
            json.loads(src.read_text()); shutil.copy(src, dst); return          # only seed from a complete JSON file
        except (OSError, json.JSONDecodeError):
            continue


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    WORK.mkdir(parents=True, exist_ok=True)
    for n in ("quality.json", "portfolio.json"):
        seed(n)
    config.DATA_DIR = WORK; config.QUALITY_JSON = WORK / "quality.json"; config.QUALITY_MAX_REFRESH = 10**9
    cands = json.loads((ROOT / "data/census_src/candidates.json").read_text())
    tags: dict[str, set[str]] = {}
    for tag, d in cands.items():
        for a in d["addresses"]:
            tags.setdefault(a.lower(), set()).add(tag)
    async with HyperliquidClient() as client:
        client.bucket = WeightBucket(capacity=PER_MIN, refill_per_minute=PER_MIN)
        rows = await client.fetch_leaderboard()
        lb_all = {r["ethAddress"].lower(): r for r in rows}
        pool = {r["address"]: r for r in S.filter_leaderboard(rows, config.REAL_MIN_EQUITY)}
        ctxs = await client.meta_and_asset_ctxs()
        uni = [a["name"] for a in ctxs[0]["universe"]]
        marks = {c: S._f(ctxs[1][uni.index(c)].get("markPx")) for c in config.ASSETS}
        stats = {t: {"found": len(set(d["addresses"])), "in_pool": 0, "lb_rejected": 0, "lb_window": 0, "off_leaderboard": 0, "basic_fail": 0, "screened": 0, "passed": 0, "passed_new": 0} for t, d in cands.items()}
        todo, dropped = [], {"lb_rejected": 0}
        for a, ts in tags.items():
            if a in pool:
                kind = "in_pool"; todo.append({**pool[a], "kind": kind})
            elif a in lb_all and "lb:allwindows" in ts:
                kind = "lb_window"; todo.append({"address": a, "equity": S._f(lb_all[a].get("accountValue")), "roi": 0.0, "kind": kind})
            elif a in lb_all:
                kind = "lb_rejected"; dropped["lb_rejected"] += 1
            else:
                kind = "off_leaderboard"; todo.append({"address": a, "equity": 0.0, "roi": 0.0, "kind": kind})
            for t in ts:
                stats[t][kind] += 1
        log.info("%d unique candidates, %d to screen (%d dropped as leaderboard-rejected)", len(tags), len(todo), dropped["lb_rejected"])
        now_ms = int(time.time() * 1000)

        async def st(r):
            try:
                return {**r, **S.extract(await client.clearinghouse_state(r["address"])), "ok": True}
            except Exception as exc:  # noqa: BLE001
                log.warning("state failed %s: %s", r["address"][:10], exc); return {**r, "pos": {}, "ok": False}
        obs = [o for o in await S._gather("state", todo, st, every=100) if o["ok"]]
        pc = await S.refresh_portfolios(client, obs, now_ms)
        for o in obs:
            p = pc.get(o["address"]) or {}; o["perp_month_pnl"], o["flow_ratio"] = p.get("pnl"), p.get("flow")
        keep, basic_fail = [], []
        for o in obs:                                  # basic screen, same numbers as filter_leaderboard
            if o["kind"] == "off_leaderboard" and not (o["equity"] >= config.REAL_MIN_EQUITY and (o.get("perp_month_pnl") or 0) > config.MIN_MONTH_PNL):
                basic_fail.append(o)
            else:
                keep.append(o)
        for o in basic_fail:
            for t in tags[o["address"]]:
                stats[t]["basic_fail"] += 1
        log.info("basic screen: %d off-leaderboard wallets fail (equity or month PnL)", len(basic_fail))
        qc = await S.refresh_quality(client, keep, now_ms)
        v = S.judge_wallets(keep, qc, marks)
        # month ROI on one basis for every wallet: month perp PnL over mean account value (portfolio perpMonth)
        passers = [o for o in keep if v[o["address"]]["hok"]]
        roi = {}
        async def pf(o):
            try:
                body = next((i[1] for i in await client.portfolio(o["address"]) if i[0] == "perpMonth"), {})
                av = [float(x[1]) for x in body.get("accountValueHistory") or []]; ph = body.get("pnlHistory") or []
                roi[o["address"]] = (float(ph[-1][1]) / (sum(av) / len(av))) if av and ph and sum(av) > 0 else None
            except Exception as exc:  # noqa: BLE001
                log.warning("roi failed %s: %s", o["address"][:10], exc)
        await S._gather("roi", passers, pf, every=50)
        res, reasons = [], {}
        for o in keep:
            a = o["address"]; x = v[a]
            for t in tags[a]:
                stats[t]["screened"] += 1
                if x["hok"]:
                    stats[t]["passed"] += 1; stats[t]["passed_new"] += (o["kind"] != "in_pool")
            if not x["hok"]:
                reasons[x["hreason"]] = reasons.get(x["hreason"], 0) + 1
            else:
                res.append({"address": a, "a": a[:6] + "…" + a[-4:], "kind": o["kind"], "tags": sorted(tags[a]), "roi_month": roi.get(a), "roi_hl": o.get("roi") or None,
                            "eq": round(o["equity"]), "score": x["hscore"], "pnl30d": round((qc.get(a) or {}).get("stats", {}).get("total", 0.0), 1)})
        payload = {"updated_unix": time.time(), "candidates_unique": len(tags), "screened": len(keep), "lb_rejected": dropped["lb_rejected"], "basic_fail": len(basic_fail),
                   "per_source": stats, "reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1])), "passers": res,
                   "roi_basis": "month perp PnL divided by mean account value over the month (Hyperliquid portfolio perpMonth)"}
        OUT.write_text(json.dumps(payload, separators=(",", ":")))
        log.info("done: %d screened, %d real humans (%d off the leaderboard)", len(keep), len(res), sum(1 for r in res if r["kind"] != "in_pool"))


if __name__ == "__main__":
    asyncio.run(main())
