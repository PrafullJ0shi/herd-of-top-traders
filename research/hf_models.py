"""Preregistered Hugging Face model tests (TimesFM 2.5, Chronos-2, TabPFN if present).

See docs/hf-models-prereg.md, locked at 30 Nov 2026, 16:25 IST, before this run.
Costs and the live-call execution spec are those in research/fastbt.py.

  python -m research.hf_models
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from research.fastbt import (
    CACHE,
    COINS,
    DAY,
    H1,
    M15,
    ROOT,
    daily_series,
    herds,
    hf_days,
    iso,
    load_market,
    position_matrix,
    build_positions,
    reality_check,
    simulate,
    summarize,
    ts,
)
from app.bars import atr as atr_fn, tf_bars

IST = timezone(timedelta(hours=5, minutes=30))
DOC_PREREG = ROOT / "docs/hf-models-prereg.md"
OUT = ROOT / "data/hf_models.json"
DOC = ROOT / "docs/hf-models-results.md"
SITE = ROOT / "site/data/hf_models.json"
A0, A1, OOS0 = ts("2026-10-19"), ts("2026-11-03"), ts("2026-11-03")
CTX, HORIZON, THRESH = 512, 4, 0.005
TAB_P = 0.60


def ist_now() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)")


def hour_closes(c15: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    by = {}
    for x in c15:
        t = (int(x["t"]) // H1) * H1
        by[t] = x["c"]
    ts_ = np.array(sorted(by), dtype=np.int64)
    return ts_, np.array([by[t] for t in ts_], dtype=float)


def decision_times(t_from: int, t_to: int) -> np.ndarray:
    """00:00 UTC instants in [t_from, t_to)."""
    d0 = ((t_from + DAY - 1) // DAY) * DAY
    if d0 < t_from:
        d0 += DAY
    out = np.arange(d0, t_to, DAY, dtype=np.int64)
    return out


def first_per_day(i, d, p, nv, T) -> pd.DataFrame:
    if not len(i):
        return pd.DataFrame(columns=["i", "d", "p", "nv"])
    order = np.argsort(i)
    i, d, p, nv = i[order], d[order], p[order], nv[order]
    keep = np.unique(T[i] // DAY, return_index=True)[1]
    return pd.DataFrame({"i": i[keep], "d": d[keep], "p": p[keep], "nv": nv[keep]})


def candle_index(T: np.ndarray, tdec: int) -> int | None:
    """Index of the 15m candle whose close is tdec (bar open = tdec - 15m)."""
    i = int(np.searchsorted(T, tdec))
    if i < len(T) and T[i] == tdec:
        return i
    i = int(np.searchsorted(T, tdec, side="right") - 1)
    return i if 0 <= i < len(T) else None


def ctx_at(ht: np.ndarray, hc: np.ndarray, tdec: int) -> np.ndarray | None:
    """1h closes with hour end <= tdec (hour starting tdec-1h has closed at tdec)."""
    j = int(np.searchsorted(ht + H1, tdec, side="right") - 1)
    if j < 8:  # need a short but usable history
        return None
    sl = hc[max(0, j - CTX + 1): j + 1]
    if np.any(~np.isfinite(sl)) or len(sl) < 8:
        return None
    return sl.astype(float)


def forecast_return_timesfm(model, ctx: np.ndarray) -> float | None:
    point, _ = model.forecast(HORIZON, [ctx])
    arr = np.asarray(point)
    if arr.ndim == 2:
        last = float(arr[0, -1])
    else:
        last = float(np.ravel(arr)[-1])
    if not np.isfinite(last) or ctx[-1] == 0:
        return None
    return last / ctx[-1] - 1.0


def forecast_return_chronos(pipe, ctx: np.ndarray) -> float | None:
    out = pipe.predict([ctx.astype(np.float32)], prediction_length=HORIZON)
    # list of tensors; take the first series, mean over samples
    x = out[0]
    if hasattr(x, "detach"):
        x = x.detach().cpu().numpy()
    x = np.asarray(x)
    # shapes: (samples, horizon) or (horizon,) or (1, samples, horizon)
    if x.ndim == 3:
        mean = x.mean(axis=1)[0] if x.shape[0] == 1 else x.mean(axis=0).mean(axis=0)
        last = float(np.ravel(mean)[-1] if np.ndim(mean) else mean)
        # safer:
        last = float(x.reshape(x.shape[0] * (x.shape[1] if x.ndim == 3 else 1), -1).mean(0)[-1]) if False else float(x.mean(axis=tuple(range(x.ndim - 1)))[-1])
    elif x.ndim == 2:
        last = float(x.mean(axis=0)[-1])
    else:
        last = float(x[-1])
    if not np.isfinite(last) or ctx[-1] == 0:
        return None
    return last / ctx[-1] - 1.0


def signal_from_ret(ret: float | None) -> tuple[int, float]:
    if ret is None or abs(ret) < THRESH:
        return 0, 0.0
    return (1 if ret > 0 else -1), float(abs(ret))


def latest_third_positive(daily: np.ndarray) -> bool | None:
    if daily.size < 3:
        return None
    part = daily[daily.size - max(1, daily.size // 3):]
    return bool(part.sum() > 0)


def pass_fresh(summ: dict, daily: np.ndarray, rc_p: float | None) -> tuple[bool, str]:
    filled = summ.get("filled") or 0
    mean = summ.get("mean_usd")
    if filled < 15:
        return False, "insufficient FRESH fills (need 15)"
    if mean is None or mean <= 0:
        return False, "FRESH mean $100 outcome is not positive"
    if latest_third_positive(daily) is not True:
        return False, "latest third of FRESH is not positive"
    if rc_p is None or rc_p >= 0.05:
        return False, "family reality check on FRESH is not below 0.05"
    return True, "passes the preregistered FRESH rule"


def write_doc(out: dict) -> None:
    lines = [
        "# Hugging Face model tests (preregistered)",
        "",
        f"Run at {out['built_at_ist']}. Preregistration: `docs/hf-models-prereg.md` "
        f"(locked 30 Nov 2026, 16:25 IST, before this run). Official checkpoints: "
        f"`google/timesfm-2.5-200m-pytorch` and `amazon/chronos-2`, used zero-shot. "
        + ("TabPFN was fit on period A only." if out.get("tabpfn_used") else "TabPFN was not importable and was skipped, as preregistered.")
        + " Costs, slippage and funding are on. No edge is claimed unless a variant meets the pass rule on FRESH.",
        "",
        out["lookahead_note"],
        "",
        "| Variant | Segment | Signals | Filled | Void% | Win% | Mean $ | Total $ | Gross $ | t |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, segs in out["results"].items():
        for s, r in segs.items():
            void = "" if r.get("void_rate") is None else f"{100 * r['void_rate']:.0f}%"
            win = "" if r.get("win_rate") is None else f"{100 * r['win_rate']:.0f}%"
            mean = "" if r.get("mean_usd") is None else f"{r['mean_usd']:.3f}"
            t = "" if r.get("t") is None else f"{r['t']:.2f}"
            g = "" if r.get("gross") is None else f"{r['gross']:.2f}"
            lines.append(
                f"| {k} | {s} | {r.get('signals', 0)} | {r.get('filled', 0)} | {void} | {win} | {mean} | "
                f"{r.get('total_usd', 0):.2f} | {g} | {t} |"
            )
    lines += [
        "",
        "Reality check (White; family of the run variants; HYPE and SOL added on the same day):",
        "",
        "```",
        json.dumps(out["reality_check"], indent=1),
        "```",
        "",
        f"**Verdict:** {out['verdict']}",
        "",
    ]
    for k, note in (out.get("variant_notes") or {}).items():
        lines.append(f"- **{k}:** {note}")
    lines.append("")
    DOC.write_text("\n".join(lines) + "\n")


def load_timesfm():
    from timesfm import TimesFM_2p5_200M_torch, ForecastConfig
    # avoid a long torch.compile on first run
    try:
        m = TimesFM_2p5_200M_torch.from_pretrained(
            "google/timesfm-2.5-200m-pytorch", local_files_only=True, torch_compile=False
        )
    except TypeError:
        m = TimesFM_2p5_200M_torch.from_pretrained("google/timesfm-2.5-200m-pytorch", local_files_only=True)
    m.compile(ForecastConfig(max_context=CTX, max_horizon=HORIZON, normalize_inputs=True, per_core_batch_size=1))
    return m


def load_chronos():
    import torch
    from chronos import Chronos2Pipeline
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    return Chronos2Pipeline.from_pretrained("amazon/chronos-2", device_map=dev, local_files_only=True)


def try_tabpfn():
    try:
        from tabpfn import TabPFNClassifier
        return TabPFNClassifier
    except Exception:
        return None


def main() -> None:
    t0 = time.time()
    if not DOC_PREREG.exists():
        raise SystemExit("preregistration file is missing; will not run")
    M = load_market()
    days = hf_days()
    hf_end = ts(days[-1]) + DAY if days else 0
    end_ms = min(int(x["t"]) for c in COINS for x in [M[c]["c15"][-1]]) + M15
    segs = {
        "IS": (A0, min(OOS0, end_ms + M15)),
        "OOS": (OOS0, min(hf_end, end_ms + M15)),
        "FRESH": (max(hf_end, OOS0), end_ms + M15),
    }
    hour = {c: hour_closes(M[c]["c15"]) for c in COINS}
    T15 = {c: np.array([x["t"] for x in M[c]["c15"]], np.int64) + M15 for c in COINS}

    print("loading TimesFM and Chronos-2 from the local Hugging Face cache", flush=True)
    models = {}
    errors = {}
    try:
        models["HF-TS-1"] = ("timesfm", load_timesfm())
        print("TimesFM ready", flush=True)
    except Exception as e:
        errors["HF-TS-1"] = f"{type(e).__name__}: {e}"
        print("TimesFM failed", errors["HF-TS-1"], flush=True)
    try:
        models["HF-TS-2"] = ("chronos", load_chronos())
        print("Chronos-2 ready", flush=True)
    except Exception as e:
        errors["HF-TS-2"] = f"{type(e).__name__}: {e}"
        print("Chronos-2 failed", errors["HF-TS-2"], flush=True)

    TabCls = try_tabpfn()
    tabpfn_used = TabCls is not None
    tab_clf = None
    herd_feat = {}
    if tabpfn_used:
        print("TabPFN is importable; building period-A features", flush=True)
        # verified herd lean at 15m, then 1h
        H = herds()
        v2 = H["v2"]
        pos = build_positions(v2)
        fresh = json.loads((CACHE / "fresh.json").read_text()) if (CACHE / "fresh.json").exists() else {}
        hf_start = ts(days[0]) if days else A0
        GRID = np.arange(hf_start, end_ms + M15, M15, dtype=np.int64)
        for c in COINS:
            t = np.array([x["t"] for x in M[c]["c15"]], np.int64)
            px = np.interp(GRID, t + M15, np.array([x["c"] for x in M[c]["c15"]]))
            mat = position_matrix(v2, c, GRID, pos, fresh, hf_end, px)
            nv = ((mat != 0) & ~np.isnan(mat)).sum(0)
            nl = (mat > 0).sum(0)
            p = np.where(nv > 0, nl / np.maximum(nv, 1), np.nan)
            herd_feat[c] = (GRID, p, nv)

    def features_at(coin: str, tdec: int) -> np.ndarray | None:
        ht, hc = hour[coin]
        ctx = ctx_at(ht, hc, tdec)
        if ctx is None or len(ctx) < 24:
            return None
        r1 = ctx[-1] / ctx[-2] - 1 if ctx[-2] else 0.0
        r4 = ctx[-1] / ctx[-5] - 1 if len(ctx) >= 5 and ctx[-5] else 0.0
        r24 = ctx[-1] / ctx[-25] - 1 if len(ctx) >= 25 and ctx[-25] else 0.0
        # ATR / price from 15m -> 1h
        c15 = M[coin]["c15"]
        t = np.array([x["t"] for x in c15], np.int64)
        O, Hh, L, C = (np.array([x[k] for x in c15]) for k in "ohlc")
        b = tf_bars(t, O, Hh, L, C, "1h")
        A = atr_fn(b)
        bi = int(np.searchsorted(b["t"] + H1, tdec, side="right") - 1)
        atrp = float(A[bi] / ctx[-1]) if bi >= 0 and ctx[-1] and np.isfinite(A[bi]) else 0.0
        fund = np.array(M[coin]["fund"])
        ft, fr = fund[:, 0].astype(np.int64), fund[:, 1]
        fi = int(np.searchsorted(ft, tdec, side="right") - 1)
        f_now = float(fr[fi]) if fi >= 0 else 0.0
        win = fr[max(0, fi - 168): fi] if fi >= 0 else np.array([])
        frank = float((win < f_now).mean()) if len(win) else 0.5
        p_long, nv = np.nan, 0
        if coin in herd_feat:
            G, P, N = herd_feat[coin]
            gi = int(np.searchsorted(G, tdec, side="right") - 1)
            if gi >= 0:
                p_long, nv = float(P[gi]) if np.isfinite(P[gi]) else 0.5, int(N[gi])
        else:
            p_long, nv = 0.5, 0
        if not np.isfinite(p_long):
            p_long = 0.5
        return np.array([r1, r4, r24, atrp, f_now, frank, p_long, nv], float)

    def next4_sign(coin: str, tdec: int) -> int | None:
        ht, hc = hour[coin]
        j = int(np.searchsorted(ht + H1, tdec, side="right") - 1)
        if j < 0 or j + HORIZON >= len(hc) or hc[j] == 0:
            return None
        ret = hc[j + HORIZON] / hc[j] - 1.0
        if ret == 0 or not np.isfinite(ret):
            return None
        return 1 if ret > 0 else 0  # class 1 = up, 0 = down

    if tabpfn_used:
        X, y = [], []
        for c in COINS:
            ht, _ = hour[c]
            for t_end in (ht + H1):
                if not (A0 <= t_end < A1):
                    continue
                feat = features_at(c, int(t_end))
                lab = next4_sign(c, int(t_end))
                if feat is None or lab is None:
                    continue
                X.append(feat)
                y.append(lab)
        print(f"TabPFN training rows {len(X)}", flush=True)
        if len(X) >= 10 and len(set(y)) == 2:
            try:
                clf = TabCls()
                clf.fit(np.vstack(X), np.array(y))
                tab_clf = clf
            except Exception as e:
                tabpfn_used = False
                errors["HF-TAB-1"] = f"{type(e).__name__}: {e}"
                print("TabPFN fit failed; skipping as preregistered", errors["HF-TAB-1"], flush=True)
        else:
            tabpfn_used = False
            errors["HF-TAB-1"] = f"not enough period-A rows to fit ({len(X)})"
            print(errors["HF-TAB-1"], flush=True)

    def sigs_for(name, t_from, t_to, coin):
        T = T15[coin]
        ht, hc = hour[coin]
        decs = decision_times(t_from, t_to)
        ii, dd, pp, nn = [], [], [], []
        for tdec in decs:
            i = candle_index(T, int(tdec))
            if i is None:
                continue
            side, conf = 0, 0.0
            if name in ("HF-TS-1", "HF-TS-2"):
                ctx = ctx_at(ht, hc, int(tdec))
                if ctx is None:
                    continue
                try:
                    if name == "HF-TS-1" and "HF-TS-1" in models:
                        ret = forecast_return_timesfm(models["HF-TS-1"][1], ctx)
                    elif name == "HF-TS-2" and "HF-TS-2" in models:
                        ret = forecast_return_chronos(models["HF-TS-2"][1], ctx)
                    else:
                        continue
                except Exception as e:
                    errors.setdefault(name, str(e))
                    continue
                side, conf = signal_from_ret(ret)
            elif name == "HF-TAB-1" and tab_clf is not None:
                feat = features_at(coin, int(tdec))
                if feat is None:
                    continue
                proba = tab_clf.predict_proba(feat.reshape(1, -1))[0]
                # classes may be [0,1] down/up
                classes = list(tab_clf.classes_)
                idx_up = classes.index(1) if 1 in classes else int(np.argmax(classes))
                p_up = float(proba[idx_up])
                if p_up >= TAB_P:
                    side, conf = 1, p_up
                elif (1 - p_up) >= TAB_P:
                    side, conf = -1, 1 - p_up
            if side == 0:
                continue
            ii.append(i); dd.append(side); pp.append(conf); nn.append(1)
        return first_per_day(np.array(ii, np.int64), np.array(dd, float),
                             np.array(pp, float), np.array(nn, int), T)

    variant_names = [n for n in ("HF-TS-1", "HF-TS-2", "HF-TAB-1") if (n in models) or (n == "HF-TAB-1" and tab_clf is not None)]
    results, trades = {}, {}
    for name in variant_names:
        for sname, (a0, a1) in segs.items():
            if a1 <= a0:
                continue
            parts = []
            for c in COINS:
                sg = sigs_for(name, a0, a1, c)
                tr = simulate(c, M, sg, costs=True)
                tr_g = simulate(c, M, sg, costs=False)
                parts.append((tr, tr_g))
            tr = pd.concat([p[0] for p in parts], ignore_index=True) if parts else pd.DataFrame()
            tr_g = pd.concat([p[1] for p in parts], ignore_index=True) if parts else pd.DataFrame()
            summ = summarize(tr)
            summ["gross"] = summarize(tr_g).get("total_usd")
            results.setdefault(name, {})[sname] = summ
            trades[name, sname] = tr
            print(name, sname, "filled", summ.get("filled"), "mean", summ.get("mean_usd"), flush=True)

    out_rc, daily_store = {}, {}
    for sname, (a0, a1) in segs.items():
        if a1 <= a0 or not variant_names:
            continue
        d0, d1 = a0 // DAY, (a1 - 1) // DAY
        dd = np.arange(d0, d1 + 1)
        cols = []
        for name in variant_names:
            series = daily_series(trades.get((name, sname), pd.DataFrame()), dd)
            cols.append(series)
            daily_store[name, sname] = series
        S = np.column_stack(cols)
        rc = reality_check(S)
        if rc.get("best") is not None:
            rc["best_variant"] = variant_names[rc["best"]]
            rc.pop("best", None)
        out_rc[sname] = rc

    fr_p = (out_rc.get("FRESH") or {}).get("p")
    notes, any_pass = {}, False
    for name in variant_names:
        ok, why = pass_fresh((results.get(name) or {}).get("FRESH") or {"filled": 0}, daily_store.get((name, "FRESH"), np.array([])), fr_p)
        notes[name] = why
        any_pass = any_pass or ok
    for name, err in errors.items():
        notes.setdefault(name, f"not run: {err}")
    if not variant_names:
        verdict = "EDGE NOT SHOWN: no variant could be run (model load or fit failed)."
    elif any_pass:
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
        "prereg": "docs/hf-models-prereg.md",
        "models": {
            "HF-TS-1": "google/timesfm-2.5-200m-pytorch (zero-shot, local cache)",
            "HF-TS-2": "amazon/chronos-2 (zero-shot, local cache)",
            "HF-TAB-1": "tabpfn.TabPFNClassifier fit on period A" if tab_clf is not None else "skipped",
        },
        "tabpfn_used": bool(tab_clf is not None),
        "spec": {"context": CTX, "horizon_h": HORIZON, "threshold": THRESH, "tabpfn_p": TAB_P, "costs": True},
        "segments": {k: [iso(v[0]), iso(v[1])] for k, v in segs.items() if v[1] > v[0]},
        "lookahead_note": (
            "TimesFM and Chronos-2 are used zero-shot; the context at each decision is only past 1-hour closes. "
            "TabPFN, when run, is fit on period A only. Verified-herd features used by TabPFN come from today's "
            "verified set, so OOS still carries membership look-ahead. FRESH is the only clean segment and the only "
            "segment that can pass. Moirai was not in the environment and was not added after the fact."
        ),
        "results": results,
        "reality_check": out_rc,
        "variant_notes": notes,
        "load_errors": errors,
        "verdict": verdict,
        "seconds": round(time.time() - t0, 2),
    }
    OUT.write_text(json.dumps(out, indent=1))
    SITE.parent.mkdir(parents=True, exist_ok=True)
    SITE.write_text(json.dumps(out, separators=(",", ":")))
    write_doc(out)
    print(json.dumps({"models": out["models"], "results": {
        k: {s: {kk: r.get(kk) for kk in ("signals", "filled", "mean_usd", "total_usd", "t", "win_rate", "gross")} for s, r in segs.items()}
        for k, segs in results.items()}, "reality_check": out_rc, "notes": notes, "verdict": verdict, "seconds": out["seconds"]}, indent=1), flush=True)


if __name__ == "__main__":
    main()
