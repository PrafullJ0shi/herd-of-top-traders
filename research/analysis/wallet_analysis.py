"""Analysis of every scored wallet (stage C decided) -> docs/wallet-analysis.md, data/wallet_analysis.json, docs/img/wallet-analysis-*.svg/png.

Reads data/analysis/wallet_features.parquet (research/analysis/wallet_features.py), the Reservoir daily PnL file for persistence,
and data/universe/fastscan_stats.json for the funnel. Descriptive only: nothing here is a trading rule or evidence of an edge.
Run: .venv/bin/python -m research.analysis.wallet_analysis
"""
from __future__ import annotations
import json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import duckdb, numpy as np, pandas as pd
from scipy.stats import mannwhitneyu, spearmanr
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

ROOT = Path(__file__).resolve().parents[2]; U = ROOT / "data/universe"; IMG = ROOT / "docs/img"; IMG.mkdir(parents=True, exist_ok=True)
IST = timezone(timedelta(hours=5, minutes=30))
PAPER, INK, MUTED, RULE, ACCENT, SOFT = "#F6F2EA", "#1B1A18", "#5D5A53", "#D2CBBC", "#A3123A", "#B9B2A5"
for f in fm.findSystemFonts():
    if "IBMPlexSans" in f.replace(" ", ""): fm.fontManager.addfont(f)
plt.rcParams.update({"font.family": ["IBM Plex Sans", "DejaVu Sans"], "font.size": 11, "axes.edgecolor": RULE, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.facecolor": PAPER, "figure.facecolor": PAPER, "savefig.facecolor": PAPER,
                     "axes.spines.top": False, "axes.spines.right": False, "svg.fonttype": "none"})


def hold_s(h): return 'n/a' if h is None else f'{h:.1f}'
def short(a): return a[:6] + "…" + a[-4:]
def pct(x): return f"{100 * x:.1f}%"
def money(x):
    if x is None or not np.isfinite(x): return "n/a"
    s = "-" if x <= -0.5 else ""; x = abs(x)
    return f"{s}${x/1e6:.2f}M" if x >= 1e6 else (f"{s}${x/1e3:.1f}k" if x >= 1e3 else f"{s}${x:.0f}")


def save(fig, name, title, desc):
    fig.savefig(IMG / f"{name}.png", dpi=160, bbox_inches="tight"); fig.savefig(IMG / f"{name}.svg", bbox_inches="tight")
    svg = (IMG / f"{name}.svg").read_text()
    svg = svg.replace("<svg ", f'<svg role="img" aria-labelledby="{name}-title {name}-desc" ', 1)
    i = svg.index(">", svg.index("<svg ")) + 1
    svg = svg[:i] + f'<title id="{name}-title">{title}</title><desc id="{name}-desc">{desc}</desc>' + svg[i:]
    (IMG / f"{name}.svg").write_text(svg); plt.close(fig)


def persistence():
    """Quarter-to-quarter and month-to-month persistence over the whole Reservoir universe (not only scored wallets)."""
    con = duckdb.connect(); con.execute("set memory_limit='3GB'")
    q = con.execute(f"""select a,
        sum(case when d > date '2026-05-18' and d <= date '2026-08-17' then net end) q3, count(case when d > date '2026-05-18' and d <= date '2026-08-17' then 1 end) n3,
        sum(case when d > date '2026-08-17' then net end) q4, count(case when d > date '2026-08-17' then 1 end) n4,
        sum(case when d > date '2026-09-17' and d <= date '2026-10-18' then net end) m1, count(case when d > date '2026-09-17' and d <= date '2026-10-18' then 1 end) c1,
        sum(case when d > date '2026-10-18' then net end) m2, count(case when d > date '2026-10-18' then 1 end) c2,
        avg(case when d > date '2026-05-18' and d <= date '2026-08-17' then net end) / nullif(stddev_samp(case when d > date '2026-05-18' and d <= date '2026-08-17' then net end), 0) s3,
        avg(case when d > date '2026-08-17' then net end) / nullif(stddev_samp(case when d > date '2026-08-17' then net end), 0) s4,
        avg(case when d > date '2026-09-17' and d <= date '2026-10-18' then net end) / nullif(stddev_samp(case when d > date '2026-09-17' and d <= date '2026-10-18' then net end), 0) s1,
        avg(case when d > date '2026-10-18' then net end) / nullif(stddev_samp(case when d > date '2026-10-18' then net end), 0) s2
        from '{U}/hf_year_daily.parquet' group by a""").df()
    out = {}
    for (x, y, nx, ny, lab, sx, sy) in (("q3", "q4", "n3", "n4", "quarter", "s3", "s4"), ("m1", "m2", "c1", "c2", "month", "s1", "s2")):
        z = q[(q[nx] >= 10) & (q[ny] >= 10)].copy()
        r = {"wallets": int(len(z)), "profitable_first": float((z[x] > 0).mean()), "profitable_both": float(((z[x] > 0) & (z[y] > 0)).mean()),
             "p_profitable_next_given_profitable": float((z[z[x] > 0][y] > 0).mean()), "p_profitable_next_given_loss": float((z[z[x] <= 0][y] > 0).mean())}
        for key, (a_, b_) in (("dollar", (x, y)), ("sharpe", (sx, sy))):
            zz = z[z[a_].notna() & z[b_].notna()].copy()
            zz["dx"] = pd.qcut(zz[a_].rank(method="first"), 10, labels=False); zz["dy"] = pd.qcut(zz[b_].rank(method="first"), 10, labels=False)
            r[key] = {"wallets": int(len(zz)), "spearman": float(spearmanr(zz[a_], zz[b_]).statistic),
                      "p_top_decile_next_by_decile": zz.groupby("dx").apply(lambda g: float((g.dy == 9).mean()), include_groups=False).tolist(),
                      "p_profitable_next_by_decile": zz.groupby("dx").apply(lambda g: float((g[y] > 0).mean()), include_groups=False).tolist()}
        out[lab] = r
    con.close(); return out


def main():
    df = pd.read_parquet(ROOT / "data/analysis/wallet_features.parquet"); st = json.loads((U / "fastscan_stats.json").read_text())
    df["group"] = df.status.map({"real_human": "verified (strict)", "probable": "probable", "C_fail": "screened out at C"})
    df["verified"] = df.status.isin(["real_human", "probable"])
    R = {"updated_ist": datetime.now(IST).strftime("%d %b %Y, %H:%M IST (UTC+5:30)"), "updated_unix": time.time(), "scored": int(len(df)),
         "by_status": df.status.value_counts().to_dict(), "universe": st["total"], "verified_strict": st["verified_strict"], "probable": st["by_status"].get("probable", 0)}
    # 1 profitability
    prof = {}
    for g, x in [("all scored", df), ("verified (strict)", df[df.status == "real_human"]), ("probable", df[df.status == "probable"]), ("screened out at C", df[df.status == "C_fail"])]:
        row = {"wallets": int(len(x))}
        for col, lab in (("q_total", "live_30d"), ("pnl_month", "official_month"), ("net30", "hf_30d"), ("net90", "hf_90d"), ("net365", "hf_365d")):
            v = x[col].dropna(); v = v[v != 0] if col in ("q_total", "pnl_month") else v
            row[lab] = {"n": int(len(v)), "profitable": float((v > 0).mean()) if len(v) else None, "median": float(v.median()) if len(v) else None,
                        "p10": float(v.quantile(.1)) if len(v) else None, "p90": float(v.quantile(.9)) if len(v) else None, "sum": float(v.sum())}
        roi = x.roi.dropna(); row["roi_month"] = {"n": int(len(roi)), "median": float(roi.median()) if len(roi) else None}
        prof[g] = row
    R["profitability"] = prof
    # concentration: share of total 365d profit from the top 1% of profitable wallets
    p365 = df.net365.dropna(); pos = p365[p365 > 0].sort_values(ascending=False)
    R["concentration_365d_top1pct_of_winners"] = float(pos.head(max(1, len(pos) // 100)).sum() / pos.sum()) if len(pos) else None
    # 2 style facts
    f = df[df.n_fills30.notna()].copy(); R["with_fills_30d"] = int(len(f))
    def dist(col, sub=None):
        v = (sub if sub is not None else f)[col].replace([np.inf, -np.inf], np.nan).dropna()
        return {"n": int(len(v)), "p25": float(v.quantile(.25)), "median": float(v.median()), "p75": float(v.quantile(.75))} if len(v) else None
    R["style"] = {c: dist(c) for c in ("q_hour_win", "trip_win", "hold_med_h", "maker_share", "long_open_share", "hypesol_share", "btceth_share", "top_coin_share", "n_coins", "trips", "trip_ntl_med")}
    R["style"]["lev_now"] = dist("lev_now", df[(df.lev_now > 0)]); R["style"]["lev_hist"] = dist("lev_hist", df[(df.lev_hist > 0) & (df.lev_hist < 200)])
    R["top_coins"] = f.top_coin.value_counts().head(10).to_dict()
    lb = f.long_open_share.dropna(); R["bias"] = {"long_heavy_ge_0.7": float((lb >= .7).mean()), "short_heavy_le_0.3": float((lb <= .3).mean()), "balanced": float(((lb > .3) & (lb < .7)).mean())}
    # 3 persistence
    P = persistence(); R["persistence"] = P
    sc = df[(df.days90 >= 20)].copy()
    R["persistence_scored"] = {"wallets": int(len(sc)), "green_all_three_months_share": None}
    # 4 winners vs losers (Reservoir 30-day window, same window as the style features)
    w = f[f.net30.notna() & (f.net30 != 0)].copy(); w["win"] = w.net30 > 0
    comp = []
    for col, lab in (("maker_share", "maker share"), ("hold_med_h", "median hold (h)"), ("trip_win", "trip win rate"), ("hypesol_share", "HYPE+SOL share"),
                     ("btceth_share", "BTC+ETH share"), ("top_coin_share", "top-coin share"), ("long_open_share", "long share of opens"), ("n_coins", "coins traded"),
                     ("trips", "trips in 30 days"), ("trip_ntl_med", "median trip size ($)"), ("fill_days", "active days"), ("q_hp", None)):
        if col not in w or lab is None: continue
        a = w[w.win][col].dropna(); b = w[~w.win][col].dropna()
        if len(a) < 30 or len(b) < 30: continue
        u = mannwhitneyu(a, b); auc = u.statistic / (len(a) * len(b))
        comp.append({"feature": lab, "winners_median": float(a.median()), "losers_median": float(b.median()), "auc": float(auc), "p": float(u.pvalue), "n_w": int(len(a)), "n_l": int(len(b))})
    R["winners_vs_losers"] = {"winners": int(w.win.sum()), "losers": int((~w.win).sum()), "features": comp}
    # 5 archetypes
    feats = ["trips_per_day", "hold", "maker_share", "hypesol_share", "btceth_share", "top_coin_share", "long_open_share", "size"]
    k = f[f.hold_med_h.notna() & f.long_open_share.notna()].copy()
    k["trips_per_day"] = np.log10(k.trips / 30 + 1e-3); k["hold"] = np.log10(k.hold_med_h + 0.01); k["size"] = np.log10(k.trip_ntl_med.clip(lower=1))
    X = StandardScaler().fit_transform(k[feats].fillna(0)); km = KMeans(6, n_init=20, random_state=7).fit(X); k["cl"] = km.labels_
    arch = []
    for c_, g in k.groupby("cl"):
        arch.append({"cluster": int(c_), "wallets": int(len(g)), "trips_per_day": float((g.trips / 30).median()), "hold_h": float(g.hold_med_h.median()),
                     "maker": float(g.maker_share.median()), "hypesol": float(g.hypesol_share.median()), "btceth": float(g.btceth_share.median()),
                     "top_coin_share": float(g.top_coin_share.median()), "long_share": float(g.long_open_share.median()), "trip_size": float(g.trip_ntl_med.median()),
                     "profitable_30d": float((g.net30 > 0).mean()), "median_net30": float(g.net30.median()), "verified_share": float(g.verified.mean()),
                     "profitable_90d": float((g.net90.dropna() > 0).mean()), "top_coin": g.top_coin.value_counts().index[0]})
    def name(a):
        if a["trips_per_day"] >= 5 and a["hold_h"] < 0.5: return "High-frequency scalper" + (" (maker)" if a["maker"] >= 0.5 else " (taker)")
        if a["hypesol"] >= 0.5: return "HYPE/SOL specialist"
        if a["btceth"] >= 0.6: return "BTC/ETH " + ("long-biased" if a["long_share"] >= 0.5 else "short-biased")
        if a["long_share"] >= 0.8: return "Long-only accumulator"
        if a["long_share"] <= 0.25: return "Short-biased"
        if a["hold_h"] >= 12: return "Swing trader (multi-day)"
        return "Diversified altcoin trader"
    for a in arch: a["name"] = name(a)
    R["archetypes"] = sorted(arch, key=lambda a: -a["wallets"])
    # 6 top 25 by risk-adjusted ROI (verified only, >= 10 active days in the live 30-day window)
    v = df[df.verified & (df.q_active_days >= 15)].copy()
    base = v.mean_av.where(v.mean_av > 0, v.equity)
    v["roi_m"] = v.roi.where(v.roi.notna(), v.pnl_month / base)
    v["dd_pct"] = v.q_dd / base
    v["rar"] = v.q_sharpe * np.sqrt(30)          # 30-day Sharpe of daily PnL: scale-free, so it is a risk-adjusted return on whatever capital was used
    v = v[(v.roi_m > 0) & v.rar.notna() & (v.equity >= 10000)]
    top = v.sort_values("rar", ascending=False).head(25)
    R["top25"] = [{"address": short(r.address), "status": r.status, "roi_month": float(r.roi_m), "max_dd_pct": float(r.dd_pct), "rar": float(r.rar),
                   "pnl_30d": float(r.q_total), "active_days": int(r.q_active_days), "green_days": None if pd.isna(r.q_pos_day) else float(r.q_pos_day),
                   "hour_win": None if pd.isna(r.q_hour_win) else float(r.q_hour_win), "maker": None if pd.isna(r.q_maker) else float(r.q_maker),
                   "top_coin": None if pd.isna(r.top_coin) else r.top_coin, "hold_h": None if pd.isna(r.hold_med_h) else float(r.hold_med_h),
                   "profitable_90d": None if pd.isna(r.net90) else bool(r.net90 > 0)} for r in top.itertuples()]
    R["top25_pool"] = int(len(v))
    mv = duckdb.sql(f"""select coin, arg_min(c, b) c0, arg_max(c, b) c1 from read_parquet('{ROOT}/data/wf/candles/*.parquet')
                        where b >= {int(pd.Timestamp('2026-10-19').timestamp()) // 900} and b < {int(pd.Timestamp('2026-11-18').timestamp()) // 900} group by coin""").df()
    R["window_move"] = {r.coin: float(r.c1 / r.c0 - 1) for r in mv.itertuples()}
    (ROOT / "data/wallet_analysis.json").write_text(json.dumps(R, indent=1, default=float))
    charts(R, df)
    doc(R)


def charts(R, df):
    # A: share profitable by window and group
    groups = ["verified (strict)", "probable", "screened out at C"]; wins = [("hf_30d", "30 days"), ("hf_90d", "90 days"), ("hf_365d", "365 days")]
    fig, ax = plt.subplots(figsize=(8.4, 4.2)); x = np.arange(len(wins)); bw = 0.26
    for i, g in enumerate(groups):
        vals = [R["profitability"][g][w]["profitable"] or 0 for w, _ in wins]
        col = ACCENT if i == 0 else (MUTED if i == 1 else SOFT)
        bars = ax.bar(x + (i - 1) * bw, vals, bw - 0.03, color=col, label=g)
        for b_, v_ in zip(bars, vals): ax.text(b_.get_x() + b_.get_width() / 2, v_ + 0.012, f"{100*v_:.0f}%", ha="center", va="bottom", fontsize=9, color=INK)
    ax.set_xticks(x, [l for _, l in wins]); ax.set_ylim(0, 1.1); ax.set_yticks(np.linspace(0, 1, 6)); ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_ylabel("share of wallets in profit after fees"); ax.axhline(0.5, color=RULE, lw=1, ls=(0, (4, 3)))
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.12)); ax.set_title("Who is in profit, by window (public fills to 17 Nov 2026)", loc="left", color=INK, fontsize=13, pad=12)
    save(fig, "wallet-analysis-profitable", "Share of scored wallets in profit by window", "Bar chart of the share of verified, probable and screened-out wallets with positive net PnL after fees over 30, 90 and 365 days.")
    # B: persistence
    pq = R["persistence"]["quarter"]["sharpe"]["p_top_decile_next_by_decile"]
    fig, ax = plt.subplots(figsize=(8.4, 3.9)); cols = [SOFT] * 9 + [ACCENT]
    bars = ax.bar(np.arange(1, 11), pq, color=cols, width=0.7)
    for b_, v_ in zip(bars, pq): ax.text(b_.get_x() + b_.get_width() / 2, v_ + 0.006, f"{100*v_:.0f}%", ha="center", va="bottom", fontsize=9, color=INK)
    ax.axhline(0.10, color=MUTED, lw=1, ls=(0, (4, 3))); ax.text(0.6, 0.107, "chance: 10%", color=MUTED, fontsize=9)
    ax.set_xticks(np.arange(1, 11)); ax.set_xlabel("decile of daily PnL Sharpe (mean / sd), 18 May to 17 Aug 2026 (10 = best)"); ax.set_ylabel("top Sharpe decile next quarter")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0)); ax.set_ylim(0, max(pq) * 1.25)
    ax.set_title(f"Do winners stay winners? {R['persistence']['quarter']['sharpe']['wallets']:,} wallets active in both quarters", loc="left", color=INK, fontsize=13, pad=12)
    save(fig, "wallet-analysis-persistence", "Persistence of winners across quarters", "Bar chart: for each decile of net PnL in one quarter, the share of wallets that land in the top decile the next quarter.")
    # C: winners vs losers AUC
    comp = sorted(R["winners_vs_losers"]["features"], key=lambda c: abs(c["auc"] - 0.5))
    fig, ax = plt.subplots(figsize=(8.4, 4.4)); y = np.arange(len(comp)); vals = [c["auc"] - 0.5 for c in comp]
    big = int(np.argmax(np.abs(vals))); cols = [ACCENT if i == big else MUTED for i in range(len(comp))]
    ax.barh(y, vals, color=cols, height=0.6); ax.axvline(0, color=INK, lw=1)
    ax.set_yticks(y, [c["feature"] for c in comp]); ax.set_xlabel("AUC − 0.5 (right: higher in winners, left: higher in losers)")
    for yi, v_ in zip(y, vals): ax.text(v_ + (0.004 if v_ >= 0 else -0.004), yi, f"{v_+0.5:.2f}", va="center", ha="left" if v_ >= 0 else "right", fontsize=9, color=INK)
    lim = max(0.05, max(abs(v) for v in vals) * 1.3); ax.set_xlim(-lim, lim)
    ax.set_title("What separates 30-day winners from losers", loc="left", color=INK, fontsize=13, pad=12)
    save(fig, "wallet-analysis-winners-losers", "What separates winners from losers", "Horizontal bars of the AUC of each style feature for telling 30-day winners from losers; 0.5 means no separation.")


def doc(R):
    P = R["profitability"]; S = R["style"]; Q = R["persistence"]
    L = [f"# Wallet analysis: every scored wallet", "", f"Updated {R['updated_ist']}. Descriptive only: nothing here is a trading rule or evidence of a copyable edge. Paper research, not financial advice.", "",
         "## What was analysed", "",
         f"- Universe in the scanner: {R['universe']:,} addresses. Scored at stage C (fills and human checks done): {R['scored']:,} wallets, of which {R['by_status'].get('real_human',0):,} verified (strict), {R['by_status'].get('probable',0):,} probable and {R['by_status'].get('C_fail',0):,} screened out.",
         f"- Live 30-day fill statistics come from the stage-C quality cache (public `userFills`). Hold time, maker share, coin mix and long/short bias come from the public Hydromancer Reservoir fills, 19 Oct to 17 Nov 2026 ({R['with_fills_30d']:,} scored wallets traded in that window). 90- and 365-day PnL come from the Reservoir daily file (18 Nov 2025 to 17 Nov 2026). Leverage now = open notional / account value from the latest clearinghouse read.",
         "- Maker (limit-order) share is reported as style, never as a penalty.", "",
         "## Key findings", "",
         f"- Only {pct(P['all scored']['hf_365d']['profitable'])} of scored wallets with a full-year record made money over 365 days after fees; even among verified (strict) wallets, which were picked on a green month, {pct(P['verified (strict)']['hf_365d']['profitable'])} were green over the year and {pct(P['verified (strict)']['hf_90d']['profitable'])} over 90 days.",
         f"- Winning persists, but weakly: the size-free Sharpe rank correlates {Q['quarter']['sharpe']['spearman']:.2f} from one quarter to the next, and {pct(Q['quarter']['sharpe']['p_top_decile_next_by_decile'][9])} of the top Sharpe decile stays in the top decile (chance 10%). By dollars the picture is mostly account size: {pct(Q['quarter']['dollar']['p_top_decile_next_by_decile'][0])} of the biggest dollar losers land in the top dollar decile next quarter.",
         f"- Profit is concentrated: the top 1% of profitable wallets made {pct(R['concentration_365d_top1pct_of_winners'])} of the profit over 365 days.",
         f"- Most often profitable archetypes in the 30-day window: " + ", ".join(f"{a['name']} {pct(a['profitable_30d'])}" for a in sorted(R['archetypes'], key=lambda a: -a['profitable_30d'])[:3]) + "; least: " + ", ".join(f"{a['name']} {pct(a['profitable_30d'])}" for a in sorted(R['archetypes'], key=lambda a: a['profitable_30d'])[:2]) + f", in a window where HYPE moved {pct(R['window_move'].get('HYPE', 0))} and SOL {pct(R['window_move'].get('SOL', 0))}. Direction is regime, not skill.",
         "- The strongest separator of winners from losers is trip win rate (partly mechanical: winners win trips), then a lower long share (the regime), smaller trips and a higher maker share. Hold time barely separates them.", "",
         "## 1. Profitability", "",
         "| Group | Wallets | Live 30d in profit | Reservoir 30d in profit | 90d in profit | 365d in profit | Median 30d PnL | Median 365d PnL |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for g, r in P.items():
        L.append(f"| {g} | {r['wallets']:,} | {pct(r['live_30d']['profitable'] or 0)} (n {r['live_30d']['n']:,}) | {pct(r['hf_30d']['profitable'] or 0)} (n {r['hf_30d']['n']:,}) | {pct(r['hf_90d']['profitable'] or 0)} (n {r['hf_90d']['n']:,}) | {pct(r['hf_365d']['profitable'] or 0)} (n {r['hf_365d']['n']:,}) | {money(r['hf_30d']['median'])} | {money(r['hf_365d']['median'])} |")
    L += ["", f"- The verified groups are selected on a profitable month, so their live 30-day share is high by construction; the 90- and 365-day columns are the honest check.",
          f"- Profit is concentrated: the top 1% of wallets that made money over 365 days hold {pct(R['concentration_365d_top1pct_of_winners'])} of all the profit made by profitable scored wallets.",
          f"- Median official month ROI (verified strict): {pct(P['verified (strict)']['roi_month']['median'] or 0)} (n {P['verified (strict)']['roi_month']['n']:,}); probable: {pct(P['probable']['roi_month']['median'] or 0)} (n {P['probable']['roi_month']['n']:,}).", "",
          "![Share of wallets in profit by window](img/wallet-analysis-profitable.png)", "",
          "## 2. How they trade", "",
          "| Measure | p25 | Median | p75 | Wallets |", "|---|---:|---:|---:|---:|"]
    labels = {"q_hour_win": "Hour win rate (live 30d)", "trip_win": "Trip win rate (closed trips)", "hold_med_h": "Median hold per trip (hours)", "maker_share": "Maker share of fills",
              "long_open_share": "Long share of opening notional", "hypesol_share": "HYPE+SOL share of volume", "btceth_share": "BTC+ETH share of volume", "top_coin_share": "Top coin share of volume",
              "n_coins": "Coins traded", "trips": "Trips in 30 days", "trip_ntl_med": "Median trip size ($)", "lev_now": "Leverage now (open notional / account)", "lev_hist": "Peak trip notional / account now"}
    for k_, lab in labels.items():
        d = S.get(k_)
        if not d: continue
        fmt = (lambda z: f"{z:,.0f}") if k_ in ("trips", "trip_ntl_med", "n_coins") else ((lambda z: f"{z:.2f}") if k_ in ("hold_med_h", "lev_now", "lev_hist") else (lambda z: pct(z)))
        L.append(f"| {lab} | {fmt(d['p25'])} | {fmt(d['median'])} | {fmt(d['p75'])} | {d['n']:,} |")
    B = R["bias"]
    L += ["", f"- Most-traded coin per wallet: " + ", ".join(f"{c} {n:,}" for c, n in R["top_coins"].items()) + ".",
          f"- Direction: {pct(B['long_heavy_ge_0.7'])} of wallets put at least 70% of opening notional on longs, {pct(B['short_heavy_le_0.3'])} at most 30%, {pct(B['balanced'])} in between.", "",
          "## 3. Do winners stay winners?", "",
          f"Measured on the whole Reservoir universe (not only scored wallets), wallets with at least 10 active days in both windows.", "",
          "Ranked two ways: by dollar net PnL (which mostly measures account size: big accounts land in the top **and** bottom deciles) and by a size-free daily Sharpe (mean daily net PnL / its standard deviation).", "",
          "| Windows | Wallets | Rank corr. dollars | Rank corr. Sharpe | Top dollar decile stays top | Bottom dollar decile jumps to top | Top Sharpe decile stays top | In profit next, if in profit | In profit next, if not |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for lab, nm in (("quarter", "18 May–17 Aug → 18 Aug–17 Nov 2026"), ("month", "18 Sep–18 Oct → 19 Oct–17 Nov 2026")):
        q = Q[lab]; dl, sh = q["dollar"], q["sharpe"]
        L.append(f"| {nm} | {q['wallets']:,} | {dl['spearman']:.2f} | {sh['spearman']:.2f} | {pct(dl['p_top_decile_next_by_decile'][9])} | {pct(dl['p_top_decile_next_by_decile'][0])} | {pct(sh['p_top_decile_next_by_decile'][9])} (chance 10%) | {pct(q['p_profitable_next_given_profitable'])} | {pct(q['p_profitable_next_given_loss'])} |")
    L += ["", "![Persistence of winners across quarters](img/wallet-analysis-persistence.png)", "",
          "## 4. Strategy archetypes", "", "k-means (k = 6, seed 7) on trips per day, hold time, maker share, HYPE+SOL share, BTC+ETH share, top-coin share, long share and trip size (log scales where skewed). Names are given from the cluster medians.", "",
          "| Archetype | Wallets | Trips/day | Median hold (h) | Maker | HYPE+SOL | Long share | Median trip | Top coin | In profit 30d | In profit 90d | Median 30d PnL | Verified share |", "|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|"]
    for a in R["archetypes"]:
        L.append(f"| {a['name']} | {a['wallets']:,} | {a['trips_per_day']:.1f} | {a['hold_h']:.2f} | {pct(a['maker'])} | {pct(a['hypesol'])} | {pct(a['long_share'])} | {money(a['trip_size'])} | {a['top_coin']} | {pct(a['profitable_30d'])} | {pct(a['profitable_90d'])} | {money(a['median_net30'])} | {pct(a['verified_share'])} |")
    L += ["", "## 5. Top 25 by risk-adjusted ROI", "",
          f"Pool: verified (strict or probable) wallets with at least 15 active days in the live 30-day window, account value at least $10k and a positive month ROI ({R['top25_pool']:,} wallets). Ranked by the 30-day Sharpe of daily PnL (mean / sd × √30), which does not depend on account size, so it is a risk-adjusted return on the capital actually used. Month ROI is the official perp-month PnL over mean account value; deposits during the month can inflate it. Max DD is the drawdown of the hourly PnL curve as a share of account value. Addresses are shortened.", "",
          "| # | Wallet | Label | Month ROI | Max DD | 30d Sharpe | 30d PnL | Active days | Green days | Hour win | Maker | Top coin | Hold (h) | 90d in profit |", "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|"]
    for i, t in enumerate(R["top25"], 1):
        f2 = lambda z: "n/a" if z is None else pct(z)
        L.append(f"| {i} | `{t['address']}` | {'verified' if t['status']=='real_human' else 'probable'} | {pct(t['roi_month'])} | {pct(t['max_dd_pct'])} | {t['rar']:.2f} | {money(t['pnl_30d'])} | {t['active_days']} | {f2(t['green_days'])} | {f2(t['hour_win'])} | {f2(t['maker'])} | {t['top_coin'] or 'n/a'} | {hold_s(t['hold_h'])} | {'n/a' if t['profitable_90d'] is None else ('yes' if t['profitable_90d'] else 'no')} |")
    W = R["winners_vs_losers"]
    L += ["", "## 6. What separates winners from losers", "", f"Reservoir window 19 Oct to 17 Nov 2026: {W['winners']:,} scored wallets with positive net PnL after fees against {W['losers']:,} with a loss. AUC is the chance a random winner has a higher value than a random loser (0.5 = no difference). p is Mann-Whitney.", "",
          f"Trip win rate is partly mechanical (a wallet that wins its trips has positive PnL). Long share depends on the market: in this window HYPE moved {pct(R['window_move'].get('HYPE', 0))} and SOL {pct(R['window_move'].get('SOL', 0))}, so long-heavy wallets lost; it is not a stable trait of good traders. Maker share is higher in winners and is never used as a penalty.", "",
          "| Feature | Winners median | Losers median | AUC | p |", "|---|---:|---:|---:|---:|"]
    for c in sorted(W["features"], key=lambda c: -abs(c["auc"] - 0.5)):
        L.append(f"| {c['feature']} | {c['winners_median']:.3g} | {c['losers_median']:.3g} | {c['auc']:.3f} | {c['p']:.1e} |")
    L += ["", "![What separates winners from losers](img/wallet-analysis-winners-losers.png)", "",
          "## Caveats", "", "- Trip win rate counts a trip as closed when the position returns to zero or flips; trips still open on 17 Nov are left out of win rate and hold time.",
          "- Leverage now is only known for wallets with a recent clearinghouse read; the peak-trip figure divides a past notional by today's account value and is rough.",
          "- The Reservoir files end on 17 Nov 2026, so 90- and 365-day numbers stop there; the live 30-day numbers run to the stage-C read.",
          "- Being a past winner is not the same as being copyable: see `docs/edge-v4.md` for the preregistered tests of copying the persistent winners.", "",
          "Files: `data/wallet_analysis.json`, `data/analysis/wallet_features.parquet` (git-ignored if large), code `research/analysis/`."]
    (ROOT / "docs/wallet-analysis.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
