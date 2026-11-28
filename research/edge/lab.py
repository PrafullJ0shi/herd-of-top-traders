"""Shared set-up for the edge research: market, wallets, quality screen, herd features on the 15m grid.

Two cohorts are built from the same wallets and the same weights:
  raw    the original herd: top 25% of the covered pool by realised PnL over the prior 7 days
  clean  every wallet that passes app/quality.py at that moment (no PnL top-fraction needed)
"""
from __future__ import annotations
import json, sys, time
from bisect import bisect_right
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "research" / "backtest"))
sys.path.insert(0, str(ROOT / "research" / "why"))
sys.path.insert(0, str(ROOT))
import engine as E  # noqa: E402
import profile as PR  # noqa: E402
from app import quality as Q  # noqa: E402
from app.lean import equity_shrink, skill_weight, conviction  # noqa: E402

M15, H1, DAY, MIN = E.M15, E.H1, E.DAY, E.MIN
STEP = 2  # re-screen every 2 grid steps (30 minutes)


class Lab:
    def __init__(self):
        self.mk, self.raw = E.load_market()
        start_ms, now_ms = int(self.raw["start_ms"]), int(self.raw["fetched_ms"])
        self.wallets, self.quality = E.load_wallets(start_ms, now_ms)
        first_candle = max(int(m.t[0]) for m in self.mk.values())
        last_end = min(int(m.t[-1]) + M15 for m in self.mk.values())
        t_lo = max(start_ms + E.LOOKBACK_MS, first_candle)
        self.t_lo = ((t_lo + DAY - 1) // DAY) * DAY
        self.t_hi = (last_end // H1) * H1
        self.grid = np.arange(self.t_lo, self.t_hi + 1, M15, dtype=np.int64)
        self.t_mid = self.t_lo + ((self.t_hi - self.t_lo) // 2 // DAY) * DAY
        self.days = (self.t_hi - self.t_lo) / DAY
        self.recs = {}
        for p in sorted((E.RAW / "wallets").glob("*.json")):
            r = json.loads(p.read_text())
            self.recs[r["address"]] = r
        self._prep()

    def _prep(self):
        self.pv = {}
        self.trips = {}
        self.fpd = {}
        rows_by = {c: {} for c in ("HYPE", "SOL")}
        for w in self.wallets:
            r = self.recs[w.addr]
            self.pv[w.addr] = np.diff(np.concatenate([[0.0], w.pnl_cum])) if len(w.pnl_cum) else np.zeros(0)
            pbt = {}
            for t, v in r["pnl"]:
                pbt[t] = pbt.get(t, 0.0) + v
            tr = [x for x in PR.trips(r["asset"], pbt) if x.get("t0") and x.get("t1")]
            self.trips[w.addr] = (np.array([x["t1"] for x in tr], dtype=np.int64),
                                  np.array([(x["t1"] - x["t0"]) / MIN for x in tr]))
            for t, coin, sz, px, st in r["asset"]:
                rows_by[coin].setdefault(w.addr, []).append((t, sz, px))
        self.link_at = {}
        for coin, rb in rows_by.items():
            for a, k in Q.linked_pairs({a: sorted(v) for a, v in rb.items()}).items():
                self.link_at[a] = min(self.link_at.get(a, k), k)

    # ------------------------------------------------------------------ screen
    def verdict(self, w, t):
        pt = w.pnl_t
        v = self.pv[w.addr]
        t1, hold = self.trips[w.addr]
        i1 = bisect_right(t1, t); i0 = bisect_right(t1, t - Q.WINDOW)
        n_tr = i1 - i0
        med = float(np.median(hold[i0:i1])) if n_tr else None
        ex = {"linked": w.addr in self.link_at and self.link_at[w.addr] <= t}
        return Q.screen(pt, v, t, median_hold_min=med, n_trips=n_tr, extra=ex)

    def screen_table(self, wallets=None):
        """verd[addr] = array over 30-minute steps of (ok, score, reason index)."""
        wallets = wallets or self.wallets
        steps = self.grid[::STEP]
        out = {}
        for w in wallets:
            ok = np.zeros(len(steps), bool); sc = np.zeros(len(steps)); rs = np.full(len(steps), -1, int)
            for k, t in enumerate(steps):
                t = int(t)
                if not (w.cover_start <= t - E.LOOKBACK_MS and w.cover_end >= t):
                    rs[k] = -2; continue
                vd = self.verdict(w, t)
                ok[k] = vd.ok; sc[k] = vd.score
                rs[k] = -1 if vd.ok else Q.REASONS.index(vd.reason)
            out[w.addr] = (ok, sc, rs)
        return out

    # ------------------------------------------------------------------ herd
    def herd(self, cohort="raw", screen=None, top_frac=E.TOP_FRAC, hedge_drop=True):
        """Per coin arrays on the 15m grid: p, nv, nl, ns, net, gross, plus count-lean."""
        n = len(self.grid)
        keys = ("p", "nv", "nl", "ns", "net", "gross", "pc")
        out = {c: {k: (np.full(n, np.nan) if k in ("p", "pc") else np.zeros(n)) for k in keys} for c in self.mk}
        idx = {w.addr: i for i, w in enumerate(self.wallets)}
        for gi, t in enumerate(self.grid):
            t = int(t)
            cov = [w for w in self.wallets if w.cover_start <= t - E.LOOKBACK_MS and w.cover_end >= t]
            if not cov:
                continue
            if cohort == "raw":
                sc = [(E.trailing_pnl(w, t), w) for w in cov]
                sc.sort(key=lambda x: -x[0])
                k = max(1, int(round(top_frac * len(sc))))
                top = [(s, w) for s, w in sc[:k] if s > 0]
            elif cohort == "roi_raw":
                # ranked by 7-day realised return on account value (pool already needs equity >= $10k)
                sc = [(100.0 * E.trailing_pnl(w, t) / max(1.0, w.equity), w) for w in cov]
                sc.sort(key=lambda x: -x[0])
                k = max(1, int(round(top_frac * len(sc))))
                top = [(s, w) for s, w in sc[:k] if s > 0]
            elif cohort == "roi_clean":
                k2 = gi // STEP
                sc = [(100.0 * E.trailing_pnl(w, t) / max(1.0, w.equity), w) for w in cov if screen[w.addr][0][k2]]
                sc.sort(key=lambda x: -x[0])
                top = [(s, w) for s, w in sc[:max(1, int(round(0.5 * len(sc))))] if s > 0]
            else:
                top = []
                k2 = gi // STEP
                for w in cov:
                    ok, scs, rs = screen[w.addr]
                    if ok[k2]:
                        # "real": same passers, but weighted by consistency score instead of trailing PnL
                        top.append((100.0 * scs[k2] if cohort == "real" else E.trailing_pnl(w, t), w))
            px = {}
            for coin, m in self.mk.items():
                ci = bisect_right(m.t, t - 1) - 1
                if ci >= 0:
                    px[coin] = float(m.c[ci]) if m.t[ci] + M15 <= t else float(m.o[ci])
            for coin in self.mk:
                if coin not in px:
                    continue
                wl = ws = 0.0; nl = ns = 0; net = gross = 0.0
                for s, w in top:
                    pos = w.tapes[coin].at(t)
                    if not pos:
                        continue
                    if cohort in ("clean", "roi_clean", "real") and hedge_drop:
                        other = {c: (w.tapes[c].at(t) or 0.0) for c in self.mk}
                        if Q.hedged_now(other, px):
                            continue
                    ntl = pos * px[coin]
                    wt = skill_weight(s) * equity_shrink(w.equity) * conviction(ntl, w.equity)
                    net += ntl; gross += abs(ntl)
                    if pos > 0: nl += 1; wl += wt
                    else: ns += 1; ws += wt
                o = out[coin]
                o["nv"][gi], o["nl"][gi], o["ns"][gi], o["net"][gi], o["gross"][gi] = nl + ns, nl, ns, net, gross
                if wl + ws > 0: o["p"][gi] = wl / (wl + ws)
                if nl + ns > 0: o["pc"][gi] = nl / (nl + ns)
        return out
