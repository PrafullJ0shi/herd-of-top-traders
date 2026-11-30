"""Queue order only: score wallets by how often similar ones have passed official A/B/C.

This does not change the official pass or fail rules, the equity floor, or the meter
inputs. It only sets wallets.pass_prio so fastscan spends the API budget first on
wallets more likely to become verified.

Fitted from decided high-prio rows in data/universe/fastscan.sqlite on 30 Nov 2026
(IST). Among those wallets, live A-pass rose with 30-day net PnL after fees (2.4% in
the lowest net quintile, 40% in the highest) and, given an A pass, the official C
pass rate rose with the share of green days (7% in the lowest green quintile, 36%
in the highest). Among wallets that had already reached C, those with a non-positive
perp-month PnL passed only about 2% of the time, and a later C batch of that group
produced 0 verified in 15 minutes (650 C_fail at 20:30–20:45 IST). Wallets with a
positive official month PnL are therefore placed first at stage C.

Run:  .venv/bin/python -m research.pass_prio
"""
from __future__ import annotations
import math, sqlite3, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "data/universe"
FEATURES = U / "prio_30d_features.parquet"
HIGH_PRIO = 2_000_000.0
POSITIVE_PNL = 1_000_000.0


def stage0_score(net: float | None = None, green: float | None = None, sources: str | None = "") -> float:
    """Likelihood score from 30-day fill features available before any live API call."""
    n = max(float(net or 0.0), 0.0)
    g = min(max(float(green or 0.0), 0.0), 1.0)
    score = math.log1p(n) * 10.0 + g * 20.0
    tags = set((sources or "").split(","))
    if "trades" in tags:
        score += 3.0
    if "explorer" in tags:
        score += 1.0
    return score


def stage2_score(pnl_month: float | None, equity: float | None = None, roi: float | None = None) -> float:
    """Likelihood score at stage C, from official B (or leaderboard) fields already stored."""
    pnl = float(pnl_month or 0.0)
    if pnl > 0:
        score = POSITIVE_PNL + math.log1p(pnl) * 10.0
        eq = float(equity or 0.0)
        if 0 < eq < 50_000:
            score += 5.0
        if roi is not None and float(roi) > 0:
            score += min(float(roi), 5.0)
        return score
    # still screened, but after every positive-month wallet
    return pnl / 1_000_000.0


def _load_features(addrs: list[str]) -> dict[str, tuple[float, float]]:
    if not addrs or not FEATURES.exists():
        return {}
    import pandas as pd
    want = set(addrs)
    feat = pd.read_parquet(FEATURES, columns=["address", "net", "green"])
    feat = feat[feat["address"].isin(want)]
    return {r.address: (float(r.net or 0.0), float(r.green or 0.0)) for r in feat.itertuples(index=False)}


def apply_pass_prio(c: sqlite3.Connection) -> dict:
    """Write pass_prio for wallets still in the official funnel (stages 0, 1, 2)."""
    try:
        c.execute("alter table wallets add column pass_prio real")
    except sqlite3.OperationalError:
        pass
    now = time.time()
    n2 = n01 = 0
    rows2 = list(c.execute("select address, equity, pnl_month, roi from wallets where stage=2"))
    for a, eq, pnl, roi in rows2:
        c.execute("update wallets set pass_prio=? where address=?", (stage2_score(pnl, eq, roi), a))
        n2 += 1
    rows01 = list(c.execute(
        "select address, sources from wallets where stage=1 or (stage=0 and coalesce(prio,0)>=?)",
        (HIGH_PRIO,),
    ))
    feat = _load_features([a for a, _ in rows01])
    for a, sources in rows01:
        net, green = feat.get(a, (None, None))
        c.execute("update wallets set pass_prio=? where address=?", (stage0_score(net, green, sources), a))
        n01 += 1
    c.commit()
    return {"updated_unix": now, "stage2": n2, "stage0_or_1": n01}


def main() -> None:
    db = U / "fastscan.sqlite"
    c = sqlite3.connect(db)
    info = apply_pass_prio(c)
    pos = c.execute("select count(*) from wallets where stage=2 and coalesce(pnl_month,0)>0").fetchone()[0]
    neg = c.execute("select count(*) from wallets where stage=2 and coalesce(pnl_month,0)<=0").fetchone()[0]
    print({**info, "stage2_positive_month_pnl": pos, "stage2_nonpositive_month_pnl": neg})


if __name__ == "__main__":
    main()
