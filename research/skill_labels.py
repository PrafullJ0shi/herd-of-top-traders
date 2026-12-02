"""Private skill labels for the wallet database, at three depths. Profiling only.

Writes parquet files OUTSIDE the repository (default /workspace/herd-private/labels, override with HERD_PRIVATE). Nothing here is published,
committed or fed into a meter, a call or a copy list. A label describes how a wallet traded in the recorded window; it does not say it will win.
Maker or limit-order use is only described ("mostly resting orders"), never penalised.

  deep  : wallets with stored quality detail (data/universe/state/quality.json + data/quality.json): pace, order style, sleep, timing, size habits, person-like or automated-like
  mid   : wallets with 30-day fill features (data/universe/prio_30d_features.parquet, 19 Oct to 17 Nov 2026)
  year  : wallets with daily PnL for 18 Nov 2025 to 17 Nov 2026 (data/universe/hf_year_stats.parquet)
Run:  .venv/bin/python -m research.skill_labels
"""
from __future__ import annotations
import datetime as dt, json, os, sqlite3, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
OUT = Path(os.environ.get("HERD_PRIVATE", "/workspace/herd-private")) / "labels"
END = dt.date(2026, 11, 17)


def band(x, cuts, names):
    if x is None or pd.isna(x): return "unknown"
    for c, n in zip(cuts, names):
        if x < c: return n
    return names[-1] if len(names) == len(cuts) else names[len(cuts)]


def status_map() -> dict:
    c = sqlite3.connect(f"file:{ROOT}/data/universe/fastscan.sqlite?mode=ro", uri=True, timeout=60)
    m = {a: (s, (hr or nr or "")) for a, s, hr, nr in c.execute("select address, status, hreason, nreason from wallets")}
    c.close(); return m


def deep(sm) -> pd.DataFrame:
    from app.quality import human_reason
    q = json.loads((ROOT / "data/universe/state/quality.json").read_text()); q.update(json.loads((ROOT / "data/quality.json").read_text()))
    rows = []
    for a, d in q.items():
        s, h = d.get("stats") or {}, d.get("human") or {}
        fpd = s.get("fills_per_day"); mk = d.get("maker")
        hr = human_reason(h, mk, fpd or 0.0) if fpd is not None else None
        person = "too few fills" if not h.get("enough") else "automated-like" if hr else "person-like"
        rows.append({"address": a, "n_fills": d.get("n"), "fills_per_day": fpd, "maker_share": mk, "buy_share": h.get("buy_share"), "sleep_run_h": h.get("sleep_run_h"), "gap_cv": h.get("gap_cv"),
                     "size_repeat": h.get("size_repeat"), "hour_entropy": h.get("hour_entropy"), "active_days": s.get("active_days"), "pos_day_share": s.get("pos_day_share"),
                     "win_rate": s.get("win_rate"), "profit_factor": s.get("pf"), "sharpe": s.get("sharpe"),
                     "pace": band(fpd, (5, 30, 100), ("slow", "steady", "busy", "very busy")),
                     "order_style": band(mk, (0.2, 0.6), ("mostly takes", "mixed", "mostly resting orders")),
                     "sleep": band(h.get("sleep_run_h"), (4, 8), ("short or none", "4 to 7 h", "8 h or more")),
                     "timing": band(h.get("gap_cv"), (0.9, 2.5), ("metronome-like", "regular", "bursty")),
                     "person_or_automated": person, "automated_reason": hr or "", "stage_status": sm.get(a.lower(), ("unknown", ""))[0]})
    return pd.DataFrame(rows)


def mid(sm) -> pd.DataFrame:
    f = pd.read_parquet(ROOT / "data/universe/prio_30d_features.parquet")
    f["pace"] = f["fpd"].map(lambda x: band(x, (5, 30, 100), ("slow", "steady", "busy", "very busy")))
    f["activity"] = f["days"].map(lambda x: band(x, (5, 15), ("1 to 4 days", "5 to 14 days", "15 to 30 days")))
    f["volume"] = f["vol"].map(lambda x: band(x, (1e4, 1e5, 1e6), ("under 10k", "10k to 100k", "100k to 1m", "over 1m")))
    f["order_style"] = f["taker"].map(lambda x: band(1 - x if x == x else x, (0.2, 0.6), ("mostly takes", "mixed", "mostly resting orders")))
    f["result_30d"] = f["net"].map(lambda x: "unknown" if x != x else "net positive" if x > 0 else "net negative")
    f["green_days"] = f["green"].map(lambda x: band(x, (0.4, 0.6), ("under 40%", "40 to 60%", "over 60%")))
    f["stage_status"] = f["address"].map(lambda a: sm.get(a, ("unknown", ""))[0]); f["stage_reason"] = f["address"].map(lambda a: sm.get(a, ("", ""))[1])
    return f


def year(sm) -> pd.DataFrame:
    f = pd.read_parquet(ROOT / "data/universe/hf_year_stats.parquet")
    f["dormant_days"] = f["last_d"].map(lambda d: (END - d).days)
    f["recency"] = f["dormant_days"].map(lambda x: band(x, (7, 30, 90), ("active in the last week", "last month", "last 3 months", "dormant over 3 months")))
    f["active"] = f["days"].map(lambda x: band(x, (5, 30, 120), ("1 to 4 days", "5 to 29 days", "30 to 119 days", "120 days or more")))
    f["green_days"] = f["green"].map(lambda x: band(x, (0.4, 0.55), ("under 40%", "40 to 55%", "over 55%")))
    f["year_result"] = f["net_after_fees"].map(lambda x: "net positive" if x > 0 else "net negative")
    f["stage_status"] = f["address"].map(lambda a: sm.get(a, ("unknown", ""))[0])
    return f


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True); sm = status_map(); out = {}
    for name, fn in (("deep", deep), ("mid", mid), ("year", year)):
        d = fn(sm); d.to_parquet(OUT / f"{name}.parquet", index=False); out[name] = len(d); print(name, len(d), flush=True)
    (OUT / "README.txt").write_text("Private. Not for the repository or the site. Profiling labels only; not meter inputs and not copy lists.\nbuilt " + dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC") + "\n" + json.dumps(out) + "\n")


if __name__ == "__main__":
    main()
