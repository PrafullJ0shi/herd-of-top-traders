"""Public-wallet table: every wallet in data/kols.json with its month ROI, the old verdict and the new scored verdict, plus the source link.
Writes data/public_traders.json and site/data/public_traders.json.  Public handles and public sources only.
Run: .venv/bin/python -m research.audit.public_table"""
import asyncio, json, time
from pathlib import Path
import httpx
from research.audit import model as M, audit as A
ROOT = Path(__file__).resolve().parents[2]; URL = "https://api.hyperliquid.xyz/info"


async def month_roi(c, a):
    for att in range(4):
        r = await c.post(URL, json={"type": "portfolio", "user": a})
        if r.status_code == 200:
            body = next((i[1] for i in r.json() if i[0] == "perpMonth"), {}); av = [float(x[1]) for x in body.get("accountValueHistory") or []]; ph = body.get("pnlHistory") or []
            return (float(ph[-1][1]) / (sum(av) / len(av)) if av and ph and sum(av) > 0 else None), (float(ph[-1][1]) if ph else None)
        await asyncio.sleep(5 * (att + 1))
    return None, None


async def main():
    K = json.load(open(ROOT / "data/kols.json"))["entries"]; S = json.load(open(ROOT / "data/audit/kol_stats.json")); rows = []
    async with httpx.AsyncClient(timeout=30) as c:
        for k in K:
            x = S.get(k["address"], {}); roi, pnl = await month_roi(c, k["address"]); await asyncio.sleep(2)
            row = {"handle": k["handle"], "kind": k["kind"], "address_short": k["address"][:6] + "…" + k["address"][-4:], "source_url": k["source_url"], "confidence": k["confidence"], "roi_month_pct": None if roi is None else round(roi * 100, 1), "pnl_month_usd": None if pnl is None else round(pnl)}
            if not x.get("n") or x["stats"]["n_fills"] == 0:
                row.update(old="no fills", new="no fills on record (vault or sub-account)", human_prob=None, quality=None)
            else:
                s_, mk, hu = x["stats"], x["maker"], x["human"]; f = A.old_failures(s_, mk, hu, None); m = M.judge(s_, mk, hu, None, None, pnl)
                row.update(old="pass" if not f else "reject: " + f[0], human_prob=m["human_prob"], quality=m["quality"], fills_per_day=round(s_["fills_per_day"], 1), maker=None if mk is None else round(mk, 2),
                           window_end_unix=x["last_fill_unix"], new="real trader" if m["ok"] else {"mm_fill_rate": "market-maker fill rate", "bot_sizes": "bot-like sizes", "scheduled_bot": "scheduled bot (entries in one hour of the day)", "low_human_prob": "unclear: low human probability", "not_profitable": "human-like, not profitable in window", "low_quality": "human-like, weak profit quality"}.get(m["reason"], m["reason"]))
            if row.get("window_end_unix") and time.time() - row["window_end_unix"] > 30 * 86400:
                row["new"] += f" (window ended {int((time.time() - row['window_end_unix']) / 86400)} days ago)"
            rows.append(row)
    out = {"updated_unix": time.time(), "note": "Public attributions only; ownership is not verified by us. The fill window is the 30 days ending at each wallet's last recorded fill (latest 2,000 fills). ROI is last-30-day perp PnL over mean account value.", "rows": rows}
    for p in ("data/public_traders.json", "site/data/public_traders.json"): (ROOT / p).write_text(json.dumps(out, separators=(",", ":")))
    for r in rows: print(r["handle"][:28], r["roi_month_pct"], r["old"], "|", r["new"], r["human_prob"], r["quality"])


asyncio.run(main())
