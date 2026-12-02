"""Meter v3: real human traders only (docs/meter-v3-prereg.md). Paper and untested.

Called from research/meter.py live() each signals cycle; v1 stays the live meter.
  python -m research.meter_v3 --counts    universe counts only (no score), prints JSON
"""
from __future__ import annotations
import json, sqlite3, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/universe/fastscan.sqlite"
STATE = ROOT / "data/fastbt_cache/signals_state.json"
OUT = ROOT / "data/meter_v3"; LOG = ROOT / "data/meter_v3_log.json"
PREREG = "docs/meter-v3-prereg.md"; LABEL = "paper / untested, not advice"
MM = {"market_maker", "mm_two_sided", "mm_tiny_edge", "mm_fill_rate", "fill rate", "hedger"}
FAKE = {"scheduled_bot", "bot_sizes", "API-like sizes", "no sleep gap", "wash", "cash_flow"}
COINS = ("HYPE", "SOL"); DUST = 100.0; CAP = 500_000.0; FRESH_MS = 90 * 60 * 1000; MIN_FRESH = 0.70; BUY, SELL = 30.0, -30.0


def first(r): return (r or "").split(";")[0].split(":")[0].strip()


def kind(hr, nr):
    rs = {first(hr), first(nr)}
    if rs & MM: return "mm"
    if rs & FAKE: return "fake"
    return None


def voters_and_counts():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=60)
    cnt = {"universe": 0, "unscreened": 0, "excluded_mm": 0, "excluded_fake": 0, "not_qualified_other": 0, "passed_funnel": 0, "voters": 0,
           "passed_but_mm": 0, "passed_but_fake": 0}
    voters = {}
    for st, stage, hr, nr, q, a in c.execute("select status, stage, hreason, nreason, q, address from wallets"):
        cnt["universe"] += 1
        k = kind(hr, nr)
        if st in ("real_human", "probable"):
            cnt["passed_funnel"] += 1
            if k == "mm": cnt["passed_but_mm"] += 1; cnt["excluded_mm"] += 1
            elif k == "fake": cnt["passed_but_fake"] += 1; cnt["excluded_fake"] += 1
            else: voters[a] = float(q) if q is not None and q > 0 else 1.0
        elif stage in (0, 1, 2): cnt["unscreened"] += 1
        elif k == "mm": cnt["excluded_mm"] += 1
        elif k == "fake": cnt["excluded_fake"] += 1
        else: cnt["not_qualified_other"] += 1
    c.close(); cnt["voters"] = len(voters)
    try:
        b = json.loads((ROOT / "data/universe/bulkscan.json").read_text())
        cnt["bulk_file_flags"] = {"wallets": b.get("wallets"), "market_maker_economics": b.get("market_maker_economics"), "wash": b.get("wash"),
                                  "note": "flags from the bulk leaderboard-file pass; those rows are decided without a stored per-row reason, so they sit in not_qualified_other"}
    except Exception: pass
    return voters, cnt


def score(voters, now):
    st = json.loads(STATE.read_text()); pos, fa = st.get("pos") or {}, st.get("fetched_at") or {}
    fresh = [a for a in voters if a in pos and now - int(fa.get(a, 0)) <= FRESH_MS]
    out = {"fresh_reads": len(fresh), "voters": len(voters), "fresh_share": round(len(fresh) / len(voters), 3) if voters else 0}
    for c in COINS:
        h = [(a, float(pos[a].get(c, 0.0))) for a in fresh if abs(float(pos[a].get(c, 0.0))) >= DUST]
        nl = sum(1 for _, x in h if x > 0); ns = len(h) - nl
        lo = sum(min(x, CAP) for _, x in h if x > 0); sh = sum(min(-x, CAP) for _, x in h if x < 0)
        qs = sum(voters[a] for a, _ in h); qn = sum(voters[a] * (1 if x > 0 else -1) for a, x in h)
        inp = {"count": (2 * nl / len(h) - 1) if len(h) >= 3 else None,
               "size_capped": ((lo - sh) / (lo + sh)) if lo + sh >= 50_000 else None,
               "quality_count": (qn / qs) if len(h) >= 3 and qs > 0 else None}
        used = [v for v in inp.values() if v is not None]
        ok = out["fresh_share"] >= MIN_FRESH and used
        s = round(100 * sum(used) / len(used), 1) if ok else None
        out[c] = {"score": s, "label": None if s is None else "BUY" if s >= BUY else "SELL" if s <= SELL else "NEUTRAL", "long": nl, "short": ns,
                  "long_usd_capped": round(lo), "short_usd_capped": round(sh), "inputs": {k: None if v is None else round(v, 3) for k, v in inp.items()},
                  "why_none": None if ok else ("fewer than 70% of voters read in the last 90 minutes" if out["fresh_share"] < MIN_FRESH else "no input has data")}
    return out


def build(now_ms, marks, atrs, mkt):
    """One v3 reading; logs it and grades v3 calls with the unchanged v1 plan and grader. Returns the dict for meter.json."""
    import research.meter as M
    voters, cnt = voters_and_counts(); sc = score(voters, now_ms)
    OUT.mkdir(parents=True, exist_ok=True)
    readings = {}
    for c in COINS:
        r = sc[c]; lab = r["label"] or "NEUTRAL"
        readings[c] = {"score": r["score"], "plan": M._plan(c, lab, float(marks[c]), float(atrs[c])) if r["score"] is not None else None}
    with (OUT / "readings.jsonl").open("a") as f:
        f.write(json.dumps({"t": now_ms, "fresh_share": sc["fresh_share"], **{c: {"score": sc[c]["score"], "label": sc[c]["label"], "inputs": sc[c]["inputs"], "long": sc[c]["long"], "short": sc[c]["short"]} for c in COINS}}) + "\n")
    old = M.LOG
    try:
        M.LOG = LOG; card = M.scorecard(readings, mkt, now_ms)
    finally:
        M.LOG = old
    return {"label": LABEL, "prereg": PREREG, "built_at_unix": now_ms / 1000, "first_read": "2027-03-01", "min_closed_calls": 30,
            "method": "Only wallets that passed the real-trader funnel, minus market-maker/hedging and fake/automated reasons. Inputs: holder count, size capped at $500k per wallet, quality-weighted count. No market inputs. Maker or limit-order use is never a reason to drop a wallet.",
            "universe": cnt, "reads": {k: sc[k] for k in ("fresh_reads", "voters", "fresh_share")}, "coins": {c: sc[c] for c in COINS}, "scorecard": card}


if __name__ == "__main__":
    if "--counts" in sys.argv:
        print(json.dumps(voters_and_counts()[1], indent=1))
