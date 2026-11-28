"""Real-trader census: run the SAME wallet checks (app/quality.py, hok verdict) on the whole 4,261-wallet universe,
not only on wallets that hold HYPE or SOL right now, so we learn how many real human traders exist in the pool.
Filters are not touched. Wallets are screened best month ROI % first; results are written after every chunk, and the run
resumes from its own cache. Own work dir (data/census_work) so it never fights the live sweep over cache files.
Run:  setsid nohup .venv/bin/python -m research.census >> /tmp/census.log 2>&1 &"""
from __future__ import annotations
import asyncio, json, logging, shutil, sys, time
from pathlib import Path
import numpy as np
from app import config, quality as Q, sweep as S
from app.hl_client import HyperliquidClient
from app.rate_limit import WeightBucket

ROOT = config.ROOT
WORK = ROOT / "data/census_work"
OUT = ROOT / "data/census.json"
SITE_OUT = ROOT / "site/data/census.json"
CHUNK = 250
PER_MIN = 500          # share of the 1,200/min per-IP budget; the live sweep keeps the rest
log = logging.getLogger("census")


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    WORK.mkdir(parents=True, exist_ok=True)
    for name in ("quality.json", "portfolio.json"):          # seed with what the live sweep already knows
        if not (WORK / name).exists() and (ROOT / "data" / name).exists():
            shutil.copy(ROOT / "data" / name, WORK / name)
    config.DATA_DIR = WORK
    config.QUALITY_JSON = WORK / "quality.json"
    config.QUALITY_MAX_REFRESH = 10**9
    async with HyperliquidClient() as client:
        client.bucket = WeightBucket(capacity=PER_MIN, refill_per_minute=PER_MIN)
        rows = await client.fetch_leaderboard()
        wide = S.filter_leaderboard(rows, config.REAL_MIN_EQUITY)
        wide.sort(key=lambda r: -(r.get("roi") or 0.0))
        ctxs = await client.meta_and_asset_ctxs()
        uni = [a["name"] for a in ctxs[0]["universe"]]
        marks = {c: S._f(ctxs[1][uni.index(c)].get("markPx")) for c in config.ASSETS}
        total = len(wide)
        verdict: dict[str, dict] = {}
        info: dict[str, dict] = {}
        done = 0
        started = time.time()
        for i in range(0, total, CHUNK):
            chunk = wide[i:i + CHUNK]
            now_ms = int(time.time() * 1000)

            async def st(r):
                try:
                    return {**r, **S.extract(await client.clearinghouse_state(r["address"])), "ok": True}
                except Exception as exc:  # noqa: BLE001
                    log.warning("state failed %s: %s", r["address"][:10], exc)
                    return {**r, "pos": {}, "ok": False}
            obs = [o for o in await S._gather("state", chunk, st, every=1000) if o["ok"]]
            pc = await S.refresh_portfolios(client, obs, now_ms)
            for o in obs:
                p = pc.get(o["address"]) or {}
                o["perp_month_pnl"], o["flow_ratio"] = p.get("pnl"), p.get("flow")
            qc = await S.refresh_quality(client, obs, now_ms)
            v = S.judge_wallets(obs, qc, marks)
            for o in obs:
                a = o["address"]; verdict[a] = v[a]
                info[a] = {"a": a[:6] + "…" + a[-4:], "roi": round(float(o.get("roi") or 0.0), 4), "eq": round(o["equity"]),
                           "score": v[a]["hscore"], "pnl30d": round((qc.get(a) or {}).get("stats", {}).get("total", 0.0), 1),
                           "holds": sorted(o["pos"])}
            done = i + len(chunk)
            ok = [a for a in verdict if verdict[a]["hok"]]
            reasons: dict[str, int] = {}
            for a, x in verdict.items():
                if not x["hok"]:
                    reasons[x["hreason"]] = reasons.get(x["hreason"], 0) + 1
            top = sorted(ok, key=lambda a: -info[a]["roi"])[:100]
            payload = {"updated_unix": time.time(), "updated_ist": time.strftime("%d %b %Y, %H:%M IST", time.gmtime(time.time() + 19800)),
                       "universe": total, "screened": len(verdict), "real_humans": len(ok), "target": 100, "complete": done >= total,
                       "reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1])), "ranked_by": "month ROI % on account value (size gives no weight)",
                       "top": [info[a] for a in top], "elapsed_min": round((time.time() - started) / 60, 1),
                       "note": "Same checks as the live herd (market-maker, hedger, wash, one-hit, bot-timing, deposit games, profit consistency), none loosened. The census covers every wallet on the leaderboard that passes the basic screen, whether or not it holds HYPE or SOL right now."}
            for p in (OUT, SITE_OUT):
                p.write_text(json.dumps(payload, separators=(",", ":")))
            log.info("census %d/%d screened, %d real humans so far", done, total, len(ok))


if __name__ == "__main__":
    asyncio.run(main())
