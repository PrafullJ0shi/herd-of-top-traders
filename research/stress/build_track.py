"""Backtest side of the Track Record: the call format run on the 1h cells (the timeframe the live calls use), at most one trade a day per coin.
Written to site/data/track_backtest.json. Kept apart from live-forward calls."""
import json, math, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
IST = timezone(timedelta(hours=5, minutes=30))
s = json.loads((HERE / "calls_spec.json").read_text())
tr = sorted([t for t in s["trades"] if t["tf"] == "1h"], key=lambda t: t["t_out"])
eq, peak, mdd, curve, rows = 100.0, 100.0, 0.0, [], []
for t in tr:
    eq *= 1 + t["ret"]; peak = max(peak, eq); mdd = max(mdd, 1 - eq / peak); curve.append([t["t_out"], round(eq, 3)])
    st = "TP2" if t["reason"] == "tp" else ("TP1 then breakeven" if t["reason"] == "stop" and t["tp_hits"] >= 1 else ("SL" if t["reason"] == "stop" else ("expired after TP1" if t["tp_hits"] >= 1 else "expired")))
    rows.append({"coin": t["coin"], "when": datetime.fromtimestamp(t["t_in"] / 1000, IST).strftime("%d %b, %H:%M IST"), "t_in": t["t_in"], "side": t["side"], "status": st, "roi_usd": t["ret"] * 100})
wins = [t for t in tr if t["ret"] > 0]; ls = [t for t in tr if t["ret"] <= 0]
tm = json.loads((ROOT / "site" / "data" / "backtest.json").read_text())["window"]["split_ms"]
h2 = [t for t in tr if t["t_in"] >= tm]
e2, pk2, dd2 = 100.0, 100.0, 0.0
for t in h2:
    e2 *= 1 + t["ret"]; pk2 = max(pk2, e2); dd2 = max(dd2, 1 - e2 / pk2)
second = {"n": len(h2), "win_rate": sum(1 for t in h2 if t["ret"] > 0) / max(1, len(h2)), "roi_total_pct": (e2 / 100 - 1) * 100, "max_drawdown_pct": dd2 * 100, "note": "the second half is the only part not used to pick the format"}
out = {"label": "Backtest, NOT live: the same call format replayed on the 39 days of 15m candles, 1h decisions, at most one trade a day per coin",
       "n": len(tr), "wins": len(wins), "win_rate": len(wins) / len(tr), "roi_total_pct": (eq / 100 - 1) * 100, "final_balance": eq, "max_drawdown_pct": mdd * 100,
       "avg_roi_usd": float(np.mean([t["ret"] for t in tr]) * 100), "payoff": float(np.mean([t["ret"] for t in wins]) / -np.mean([t["ret"] for t in ls])) if wins and ls else None,
       "second_half": second, "split_ms": tm, "curve": curve, "trades": rows[::-1], "format": s["picked_on_first_half"], "all_cells_second_half": s["pick_detail"]["oos"]}
(ROOT / "site" / "data" / "track_backtest.json").write_text(json.dumps(out, indent=1))
print({k: v for k, v in out.items() if k not in ("curve", "trades")})
