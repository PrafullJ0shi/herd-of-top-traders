"""Preregistered tests of three profitability-study ideas (PF-1, PF-2, PF-3).

See docs/profit-ideas-prereg.md, locked at 30 Nov 2026, 16:20 IST, and amended
for the PF-2 leverage definition before this module was first run.

Costs, one call per coin per UTC day, and the live-call execution spec are those
in research/fastbt.py. Limit-order use is never a reject.

  python -m research.profit_ideas
"""
from __future__ import annotations

import json
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from research.fastbt import (
    CACHE,
    COINS,
    DAY,
    H1,
    HF,
    M15,
    ROOT,
    SPEC,
    build_positions,
    daily_series,
    herds,
    hf_days,
    iso,
    load_market,
    position_matrix,
    reality_check,
    simulate,
    summarize,
    ts,
)

IST = timezone(timedelta(hours=5, minutes=30))
DOC_PREREG = ROOT / "docs/profit-ideas-prereg.md"
OUT = ROOT / "data/profit_ideas.json"
DOC = ROOT / "docs/profit-ideas-results.md"
SITE = ROOT / "site/data/profit_ideas.json"
A0, A1 = ts("2026-10-19"), ts("2026-11-03")
OOS0 = ts("2026-11-03")


def ist_now() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)")


def hour_bars(c15: list[dict]) -> list[dict]:
    by: dict[int, list] = defaultdict(list)
    for x in c15:
        by[(int(x["t"]) // H1) * H1].append(x)
    out = []
    for t in sorted(by):
        xs = by[t]
        o, h, l, c = xs[0]["o"], max(x["h"] for x in xs), min(x["l"] for x in xs), xs[-1]["c"]
        ret = (c / o - 1) if o else 0.0
        out.append({"t": t, "end": t + H1, "o": o, "c": c, "ret": ret})
    return out


def early_right_tags(addrs: list[str], M: dict) -> dict[str, dict]:
    """Tag wallets on period A only. Same 3% / 3-event / 70% rule as the study."""
    events = []
    for coin in COINS:
        if coin not in M:
            continue
        for b in hour_bars(M[coin]["c15"]):
            if abs(b["ret"]) >= 0.03 and A0 <= b["t"] < A1:
                events.append((coin, b["t"], 1 if b["ret"] > 0 else -1, b["ret"]))
    if not events or not addrs:
        return {}
    import duckdb

    files = ",".join(f"'{p}'" for p in sorted(HF.glob("fills_*.parquet")))
    if not files:
        return {}
    con = duckdb.connect()
    con.execute("create table addrs(a varchar)")
    con.executemany("insert into addrs values (?)", [(a,) for a in addrs])
    fills = con.execute(f"""
        select lower(address) a, coin, epoch_ms(timestamp) t,
               cast(start_position as double)
               + case when lower(side) in ('b','buy') then 1 else -1 end * cast(size as double) as pos_after
        from read_parquet([{files}])
        where lower(address) in (select a from addrs) and coin in ('HYPE','SOL')
          and epoch_ms(timestamp) < {A1}
        order by 1, 2, 3
    """).fetchall()
    pos: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for a, coin, t, p in fills:
        pos[a][coin].append((int(t), float(p)))

    def pos_at(series, t):
        lo, hi, ans, found = 0, len(series), 0.0, False
        while lo < hi:
            mid = (lo + hi) // 2
            if series[mid][0] < t:
                found = True
                ans = series[mid][1]
                lo = mid + 1
            else:
                hi = mid
        return ans if found else 0.0

    out = {}
    for a in addrs:
        n = n_right = 0
        for coin, t_open, d, _ret in events:
            series = pos[a].get(coin) or []
            p = pos_at(series, t_open)
            if p == 0:
                continue
            n += 1
            if (p > 0 and d > 0) or (p < 0 and d < 0):
                n_right += 1
        acc = (n_right / n) if n else None
        out[a] = {
            "events": n,
            "right": n_right,
            "accuracy": acc,
            "tag": bool(n >= 3 and acc is not None and acc >= 0.7),
        }
    return out


def period_a_style(addrs: list[str], equity: dict[str, float]) -> dict[str, dict]:
    """Maker share, net PnL, peak notional and end-of-A equity proxy, period A only."""
    import duckdb

    files = [str(p) for p in sorted(HF.glob("fills_*.parquet"))]
    if not files or not addrs:
        return {}
    con = duckdb.connect()
    con.execute("create table addrs(a varchar)")
    con.executemany("insert into addrs values (?)", [(a,) for a in addrs])
    rows = con.execute(f"""
        select lower(address) a, coin, epoch_ms(timestamp) t,
               lower(side) side, cast(size as double) sz, cast(price as double) px,
               cast(start_position as double) start_pos,
               coalesce(cast(realized_pnl as double),0) pnl,
               coalesce(cast(fee as double),0) fee,
               coalesce(crossed, true) crossed,
               asset_class
        from read_parquet({files})
        where lower(address) in (select a from addrs)
          and epoch_ms(timestamp) >= {A0} and epoch_ms(timestamp) < {ts('2026-11-18')}
        order by 1, 3
    """).fetchall()
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)

    out = {}
    for a in addrs:
        rs = by.get(a) or []
        a_rows = [r for r in rs if r[2] < A1]
        after = [r for r in rs if r[2] >= OOS0]
        fills_a = len(a_rows)
        net_a = sum(r[7] - r[8] for r in a_rows)
        net_after = sum(r[7] - r[8] for r in after)
        adding = maker = 0
        pos = {}
        peak = 0.0
        for _a, coin, t, side, sz, px, start, pnl, fee, crossed, _ac in a_rows:
            signed = sz if side in ("b", "buy") else -sz
            after_pos = (start if start is not None else pos.get(coin, 0.0)) + signed
            if abs(after_pos) > abs(start if start is not None else 0.0) + 1e-12:
                adding += 1
                if not crossed:
                    maker += 1
            pos[coin] = after_pos
            ntl = sum(abs(p) * (px if c == coin else 0.0) for c, p in pos.items())
            # only the updated coin has a price on this fill; keep last px per coin
            # recompute properly below
        # second pass for peak notional with last-known price per coin
        pos, last_px, peak = {}, {}, 0.0
        for _a, coin, t, side, sz, px, start, pnl, fee, crossed, _ac in a_rows:
            signed = sz if side in ("b", "buy") else -sz
            start_pos = start if start is not None else pos.get(coin, 0.0)
            pos[coin] = start_pos + signed
            if px:
                last_px[coin] = px
            ntl = sum(abs(pos[c]) * last_px[c] for c in pos if c in last_px)
            if ntl > peak:
                peak = ntl
        eq_now = equity.get(a) or 0.0
        proxy = eq_now - net_after if eq_now > 0 else None
        lev = (peak / proxy) if proxy and proxy > 0 else None
        maker_share = (maker / adding) if adding else None
        out[a] = {
            "fills_a": fills_a,
            "net_a": net_a,
            "maker_share": maker_share,
            "adding": adding,
            "peak_notional_a": peak,
            "equity_now": eq_now or None,
            "net_after_a": net_after,
            "equity_proxy_a": proxy,
            "lev_proxy": lev,
            "tag": bool(
                fills_a >= 12
                and net_a > 0
                and maker_share is not None
                and maker_share >= 0.5
                and lev is not None
                and lev <= 0.30
            ),
        }
    return out


def first_per_day(i: np.ndarray, d: np.ndarray, p: np.ndarray, nv: np.ndarray, T: np.ndarray) -> pd.DataFrame:
    if not len(i):
        return pd.DataFrame(columns=["i", "d", "p", "nv"])
    day = T[i] // DAY
    first = i[np.unique(day, return_index=True)[1]]
    # map back to values; unique keeps first occurrence in encounter order of i (sorted)
    order = np.argsort(i)
    i_s, d_s, p_s, nv_s = i[order], d[order], p[order], nv[order]
    day_s = T[i_s] // DAY
    keep = np.unique(day_s, return_index=True)[1]
    return pd.DataFrame({"i": i_s[keep], "d": d_s[keep], "p": p_s[keep], "nv": nv_s[keep]})


def pf1_signals(coin: str, M: dict, mat: np.ndarray, px: np.ndarray, GRID: np.ndarray, t_from: int, t_to: int) -> pd.DataFrame:
    c15 = M[coin]["c15"]
    t = np.array([x["t"] for x in c15], np.int64)
    T = t + M15
    bars = [b for b in hour_bars(c15) if abs(b["ret"]) >= 0.03 and t_from <= b["end"] < t_to]
    if mat.size == 0 or not bars:
        return pd.DataFrame(columns=["i", "d", "p", "nv"])
    dust = SPEC["dust_usd"]
    # fresh-entry sign at each grid step
    n_w, n_g = mat.shape
    signs = np.zeros((n_w, n_g), dtype=np.int8)
    for k in range(1, n_g):
        prev, cur = mat[:, k - 1], mat[:, k]
        p0, p1 = px[k - 1], px[k]
        known = ~np.isnan(prev) & ~np.isnan(cur)
        was_flat = known & (np.abs(prev) * p0 < dust)
        now_long = known & (cur > 0) & (np.abs(cur) * p1 >= dust)
        now_short = known & (cur < 0) & (np.abs(cur) * p1 >= dust)
        signs[was_flat & now_long, k] = 1
        signs[was_flat & now_short, k] = -1
    gmap = {int(g): j for j, g in enumerate(GRID)}
    cand_i, cand_d, cand_p, cand_nv = [], [], [], []
    for b in bars:
        d_bar = 1 if b["ret"] > 0 else -1
        t0, t1 = b["end"], b["end"] + 4 * H1
        # grid points in (t0, min(t1, t_to)]
        j0 = int(np.searchsorted(GRID, t0, side="right"))
        j1 = int(np.searchsorted(GRID, min(t1, t_to), side="right"))
        for j in range(j0, j1):
            col = signs[:, j]
            n_same = int((col == d_bar).sum())
            n_opp = int((col == -d_bar).sum())
            if n_same >= 1 and n_same > n_opp:
                # map GRID[j] to candle index i where T[i] == GRID[j]
                ti = int(GRID[j])
                ii = int(np.searchsorted(T, ti))
                if ii >= len(T) or T[ii] != ti:
                    # nearest close at or before grid
                    ii = int(np.searchsorted(T, ti, side="right") - 1)
                if 0 <= ii < len(T) and t_from <= T[ii] < t_to:
                    cand_i.append(ii)
                    cand_d.append(d_bar)
                    nv = n_same + n_opp
                    cand_nv.append(nv)
                    cand_p.append(n_same / nv)
                break
    return first_per_day(np.array(cand_i, np.int64), np.array(cand_d, float),
                         np.array(cand_p, float), np.array(cand_nv, int), T)


def lean_signals(coin: str, M: dict, mat: np.ndarray, t_from: int, t_to: int, nmin: int, thresh: float) -> pd.DataFrame:
    c15 = M[coin]["c15"]
    t = np.array([x["t"] for x in c15], np.int64)
    T = t + M15
    if mat is None or mat.size == 0:
        return pd.DataFrame(columns=["i", "d", "p", "nv"])
    # align mat (on GRID) to candle closes T: caller passes mat already on T grid? we'll pass a T-indexed view
    # here mat is already (wallets, len(T)) aligned to T
    nv = ((mat != 0) & ~np.isnan(mat)).sum(0)
    nl = (mat > 0).sum(0)
    p = np.where(nv > 0, nl / np.maximum(nv, 1), np.nan)
    hs = np.where(p >= thresh, 1, np.where(p <= 1 - thresh, -1, 0))
    d = np.where((T >= t_from) & (T < t_to) & (nv >= nmin) & (hs != 0), hs, 0)
    cand = np.nonzero(d != 0)[0]
    return first_per_day(cand, d[cand].astype(float), p[cand], nv[cand], T)


def mat_on_T(mat_grid: np.ndarray, GRID: np.ndarray, T: np.ndarray) -> np.ndarray:
    idx = np.searchsorted(GRID, T)
    ok = (idx < len(GRID)) & (GRID[np.minimum(idx, len(GRID) - 1)] == T)
    out = np.full((mat_grid.shape[0], len(T)), np.nan)
    out[:, ok] = mat_grid[:, idx[ok]]
    return out


def latest_third_positive(daily: np.ndarray) -> bool | None:
    if daily.size < 3:
        return None
    part = daily[daily.size - max(1, daily.size // 3) :]
    return bool(part.sum() > 0)


def pass_fresh(summ: dict, daily: np.ndarray, rc_p: float | None) -> tuple[bool, str]:
    filled = summ.get("filled") or 0
    mean = summ.get("mean_usd")
    if filled < 15:
        return False, "insufficient FRESH fills (need 15)"
    if mean is None or mean <= 0:
        return False, "FRESH mean $100 outcome is not positive"
    lt = latest_third_positive(daily)
    if lt is not True:
        return False, "latest third of FRESH is not positive"
    if rc_p is None or rc_p >= 0.05:
        return False, "family reality check on FRESH is not below 0.05"
    return True, "passes the preregistered FRESH rule"


def write_doc(out: dict) -> None:
    lines = [
        "# Profitability-idea tests (preregistered)",
        "",
        f"Run at {out['built_at_ist']}. Preregistration: `docs/profit-ideas-prereg.md` "
        f"(locked 30 Nov 2026, 16:20 IST, before this run). Costs, slippage and funding are on. "
        f"One call per coin per UTC day, live-call execution spec. No edge is claimed unless a variant meets the pass rule on FRESH.",
        "",
        out["lookahead_note"],
        "",
        f"Tagged on period A (19 Oct–2 Nov 2026): PF-1 early-and-consistently-right "
        f"{out['tags']['pf1_n']} of {out['tags']['pool']}; "
        f"PF-2 maker-heavy modest-leverage winners {out['tags']['pf2_n']} of {out['tags']['pool']}. "
        f"PF-3 uses the current verified herd ({out['tags']['verified_n']} wallets) on SOL only.",
        "",
        "| Variant | Segment | Signals | Filled | Void% | Win% | Mean $ | Total $ | Gross $ | t |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, segs in out["results"].items():
        for s, r in segs.items():
            if s == "gross_note":
                continue
            void = "" if r.get("void_rate") is None else f"{100 * r['void_rate']:.0f}%"
            win = "" if r.get("win_rate") is None else f"{100 * r['win_rate']:.0f}%"
            mean = "" if r.get("mean_usd") is None else f"{r['mean_usd']:.3f}"
            t = "" if r.get("t") is None else f"{r['t']:.2f}"
            gross = r.get("gross")
            g = "" if gross is None else f"{gross:.2f}"
            lines.append(
                f"| {k} | {s} | {r.get('signals', 0)} | {r.get('filled', 0)} | {void} | {win} | {mean} | "
                f"{r.get('total_usd', 0):.2f} | {g} | {t} |"
            )
    lines += [
        "",
        "Reality check (White; family of the three variants; HYPE and SOL added on the same day):",
        "",
        "```",
        json.dumps(out["reality_check"], indent=1),
        "```",
        "",
        f"**Verdict:** {out['verdict']}",
        "",
        "Failure of the pass rule means the idea is not added as a paper rule. "
        "Earlier failed tests stay failed. The early-and-consistently-right tag is still not an insider label.",
        "",
    ]
    for k, note in (out.get("variant_notes") or {}).items():
        lines.append(f"- **{k}:** {note}")
    DOC.write_text("\n".join(lines) + "\n")


def main() -> None:
    t0 = time.time()
    if not DOC_PREREG.exists():
        raise SystemExit("preregistration file is missing; will not run")
    M = load_market()
    H = herds()
    days = hf_days()
    hf_end = ts(days[-1]) + DAY if days else 0
    hf_start = ts(days[0]) if days else 0
    pool = sorted(set(H["expanded"]))
    verified = sorted(H["v2"])
    db = sqlite3.connect(f"file:{ROOT / 'data/universe/fastscan.sqlite'}?mode=ro", uri=True)
    equity = {r[0]: float(r[1]) for r in db.execute(
        "select address, equity from wallets where equity is not null and address in (%s)"
        % ",".join("?" * len(pool)), pool) if r[1] is not None} if pool else {}

    print("tagging PF-1 / PF-2 on period A,", len(pool), "wallets", flush=True)
    er = early_right_tags(pool, M)
    st = period_a_style(pool, equity)
    pf1 = [a for a in pool if (er.get(a) or {}).get("tag")]
    pf2 = [a for a in pool if (st.get(a) or {}).get("tag")]
    print("PF-1 tagged", len(pf1), "PF-2 tagged", len(pf2), "verified", len(verified), flush=True)

    allw = sorted(set(pool) | set(verified))
    pos = build_positions(allw)
    fp = CACHE / "fresh.json"
    fresh = json.loads(fp.read_text()) if fp.exists() else {}
    t_all = {c: np.array([x["t"] for x in M[c]["c15"]], np.int64) for c in COINS}
    end_ms = min(int(t[-1]) for t in t_all.values()) + M15
    GRID = np.arange(hf_start, end_ms + M15, M15, dtype=np.int64)
    segs = {
        "IS": (A0, min(OOS0, end_ms + M15)),  # reported only; tags were formed here
        "OOS": (OOS0, min(hf_end, end_ms + M15)),
        "FRESH": (max(hf_end, OOS0), end_ms + M15),
    }
    px = {c: np.interp(GRID, t_all[c] + M15, np.array([x["c"] for x in M[c]["c15"]])) for c in COINS}

    mats = {}
    for label, addrs in (("pf1", pf1), ("pf2", pf2), ("v2", verified)):
        for c in COINS:
            if not addrs:
                mats[label, c] = np.zeros((0, len(GRID)))
            else:
                mats[label, c] = position_matrix(addrs, c, GRID, pos, fresh, hf_end, px[c])

    variants = [
        ("PF-1", "pf1", "both", 0.0, 0),  # custom signals
        ("PF-2", "pf2", "both", 0.70, 3),
        ("PF-3", "v2", "SOL", 0.90, 5),
    ]
    results, trades = {}, {}
    for name, lab, coins, thresh, nmin in variants:
        coin_list = COINS if coins == "both" else (coins,)
        for sname, (a0, a1) in segs.items():
            if a1 <= a0:
                continue
            parts = []
            for c in coin_list:
                T = t_all[c] + M15
                mg = mats[lab, c]
                if name == "PF-1":
                    sg = pf1_signals(c, M, mg, px[c], GRID, a0, a1)
                else:
                    mt = mat_on_T(mg, GRID, T)
                    sg = lean_signals(c, M, mt, a0, a1, nmin, thresh)
                tr = simulate(c, M, sg, costs=True)
                tr_g = simulate(c, M, sg, costs=False)
                parts.append((tr, tr_g))
            # combine coins for the variant segment
            tr = pd.concat([p[0] for p in parts], ignore_index=True) if parts else pd.DataFrame()
            tr_g = pd.concat([p[1] for p in parts], ignore_index=True) if parts else pd.DataFrame()
            summ = summarize(tr)
            summ["gross"] = summarize(tr_g).get("total_usd")
            results.setdefault(name, {})[sname] = summ
            trades[name, sname] = tr

    out_rc = {}
    daily_store = {}
    for sname, (a0, a1) in segs.items():
        if a1 <= a0:
            continue
        d0, d1 = a0 // DAY, (a1 - 1) // DAY
        dd = np.arange(d0, d1 + 1)
        cols = []
        for name, *_ in variants:
            series = daily_series(trades.get((name, sname), pd.DataFrame()), dd)
            cols.append(series)
            daily_store[name, sname] = series
        S = np.column_stack(cols) if cols else np.zeros((0, 0))
        rc = reality_check(S)
        if rc.get("best") is not None:
            rc["best_variant"] = variants[rc["best"]][0]
            rc.pop("best", None)
        out_rc[sname] = rc

    notes = {}
    fr_p = (out_rc.get("FRESH") or {}).get("p")
    any_pass = False
    for name, *_ in variants:
        summ = (results.get(name) or {}).get("FRESH") or {"filled": 0, "mean_usd": None}
        daily = daily_store.get((name, "FRESH"), np.array([]))
        ok, why = pass_fresh(summ, daily, fr_p)
        notes[name] = why
        any_pass = any_pass or ok
    if any_pass:
        # still require the family RC; pass_fresh already includes it, but only the passing
        # variant(s) may be described as having passed. If RC failed, none pass.
        verdict = "At least one variant meets the preregistered FRESH rule. See the notes. Sample is still small."
    else:
        verdict = (
            "EDGE NOT SHOWN: no variant meets the preregistered FRESH pass rule "
            "(positive mean after costs, at least 15 fills, latest third positive, "
            "and family reality-check p below 0.05). OOS is reported but is not enough to claim an edge."
        )

    out = {
        "built_at_ist": ist_now(),
        "built_at_unix": time.time(),
        "prereg": "docs/profit-ideas-prereg.md",
        "spec": {"costs": True, "account": 100, "lev": 10, "risk": 2, "stop_atr": 3, "tps": [2, 4], "expiry_h": 24},
        "segments": {k: [iso(v[0]), iso(v[1])] for k, v in segs.items() if v[1] > v[0]},
        "tags": {
            "pool": len(pool),
            "verified_n": len(verified),
            "pf1_n": len(pf1),
            "pf2_n": len(pf2),
            "pf1_accuracy_median": (
                float(np.median([er[a]["accuracy"] for a in pf1 if er[a].get("accuracy") is not None]))
                if pf1 else None
            ),
        },
        "lookahead_note": (
            "PF-1 and PF-2 feature tags use period A only (19 Oct–2 Nov). "
            "The member pool is today's verified and probable set, chosen with the whole "
            "19 Oct–17 Nov window in view, so IS and OOS carry membership look-ahead. "
            "FRESH (after the public fill files, positions from the API) is the only clean segment "
            "and is the only segment that can pass. PF-2 leverage uses an end-of-A equity proxy "
            "that starts from today's account value and subtracts later fill-file PnL; it assumes "
            "no deposits or withdrawals after period A."
        ),
        "results": results,
        "reality_check": out_rc,
        "variant_notes": notes,
        "verdict": verdict,
        "seconds": round(time.time() - t0, 2),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1))
    SITE.parent.mkdir(parents=True, exist_ok=True)
    SITE.write_text(json.dumps(out, separators=(",", ":")))
    write_doc(out)
    print(json.dumps({
        "tags": out["tags"],
        "results": {k: {s: {kk: vv for kk, vv in r.items() if kk in ('signals','filled','mean_usd','total_usd','t','win_rate','gross')} for s, r in segs.items()} for k, segs in results.items()},
        "reality_check": out_rc,
        "notes": notes,
        "verdict": verdict,
        "seconds": out["seconds"],
    }, indent=1), flush=True)


if __name__ == "__main__":
    main()
