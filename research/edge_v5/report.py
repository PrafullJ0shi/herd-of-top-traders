"""Edge v5 charts and write-up: data/edge_v5.json -> docs/edge-v5.md, docs/img/edge-v5-*.svg/png."""
from __future__ import annotations
import json, glob
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

ROOT = Path(__file__).resolve().parents[2]; IMG = ROOT / "docs/img"; IMG.mkdir(exist_ok=True)
PAPER, INK, MUTED, RULE, ACCENT, SOFT = "#F6F2EA", "#1B1A18", "#5D5A53", "#D2CBBC", "#A3123A", "#B9B2A5"
for f in glob.glob("/usr/share/fonts/**/*.ttf", recursive=True) + glob.glob(str(ROOT / "site/fonts/*.ttf")):
    if "IBMPlexSans" in f.replace(" ", ""): fm.fontManager.addfont(f)
plt.rcParams.update({"font.family": ["IBM Plex Sans", "DejaVu Sans"], "font.size": 11, "axes.edgecolor": RULE, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "figure.facecolor": PAPER, "axes.facecolor": PAPER,
                     "axes.spines.top": False, "axes.spines.right": False, "svg.fonttype": "none"})
P = json.loads((ROOT / "data/edge_v5.json").read_text())
NAMES = {"A1": "Small-crowd head count, fade extremes", "A2": "All-wallet head count, fade extremes", "B1": "Small-crowd head-count shock, fade",
         "C1": "Top 1% entries, follow", "C2": "Top 1% cluster (2+ in 4h), follow", "C3": "Top 1% adds, follow",
         "D1": "Top 1% against the crowd, follow top 1%", "E1": "Liquidation cascade, fade", "E2": "Liquidation cascade + 2 ATR move, fade",
         "F1": "OI build-up shock, fade the move", "F2": "OI flush shock, fade the move"}


def save(fig, name, title, desc):
    fig.savefig(IMG / f"{name}.png", dpi=160, bbox_inches="tight"); fig.savefig(IMG / f"{name}.svg", bbox_inches="tight")
    svg = (IMG / f"{name}.svg").read_text(); svg = svg.replace("<svg ", f'<svg role="img" aria-labelledby="{name}-title {name}-desc" ', 1)
    i = svg.index(">", svg.index("<svg ")) + 1
    (IMG / f"{name}.svg").write_text(svg[:i] + f'<title id="{name}-title">{title}</title><desc id="{name}-desc">{desc}</desc>' + svg[i:]); plt.close(fig)


def chart_dev():
    dev = P["dev"]; ks = list(NAMES)[::-1]; vals = [dev[k]["mean_R"] for k in ks]; pick = set(P["picks"].values())
    fig, ax = plt.subplots(figsize=(8.6, 4.6)); y = np.arange(len(ks))
    ax.barh(y, vals, color=[ACCENT if k in pick else SOFT for k in ks], height=0.62)
    ax.axvline(0, color=MUTED, lw=1)
    for yi, k, v in zip(y, ks, vals):
        ax.text(v + (0.012 if v >= 0 else -0.012), yi, f"{v:+.2f}R  n {dev[k]['trades']}  p {dev[k]['p']:.2f}", va="center",
                ha="left" if v >= 0 else "right", fontsize=8.5, color=INK)
    ax.set_yticks(y, [f"{k}  {NAMES[k]}" for k in ks], fontsize=9); ax.set_xlim(-0.75, 0.75)
    ax.set_xlabel("Mean R per trade on dev, after fees, slippage and funding")
    ax.set_title(f"Edge v5 on dev (18 Dec 2025 to 31 Jul 2026): White p {P['white_rc_p_dev']:.2f}, SPA p {P['hansen_spa_p_dev']:.2f}", loc="left", color=INK, fontsize=12.5, pad=12)
    save(fig, "edge-v5-dev", "Edge v5 dev results by variant", "Mean R per trade on dev for the 11 preregistered edge v5 variants; the one dev pick, F1, is highlighted.")


def chart_f1():
    from research.edge_v5.run import build, run_variant
    S, _ = build()
    from research.edge_v3.common import DEV, HOLD
    name = list(P["picks"].values())[0]
    d = run_variant(S[name], DEV).sort_values(["day", "i"]); h = run_variant(S[name], HOLD).sort_values(["day", "i"])
    cd = d.R.cumsum().to_numpy(); ch = cd[-1] + h.R.cumsum().to_numpy()
    fig, ax = plt.subplots(figsize=(8.4, 3.8))
    ax.plot(np.arange(1, len(cd) + 1), cd, color=MUTED, lw=1.8)
    ax.plot(np.arange(len(cd), len(cd) + len(ch) + 1), np.r_[cd[-1], ch], color=ACCENT, lw=2.2)
    ax.axvline(len(cd) + 0.5, color=RULE, lw=1, ls=(0, (4, 3))); ax.axhline(0, color=RULE, lw=1)
    ax.text(len(cd) * 0.45, cd.max() * 0.92, f"dev: {len(cd)} trades, {cd[-1]:+.1f}R", color=MUTED, fontsize=9.5)
    ax.text(len(cd) + 3, cd.max() * 0.25, f"holdout: {len(h)} trades, {h.R.sum():+.1f}R", color=ACCENT, fontsize=9.5)
    ax.set_xlabel("Trade number"); ax.set_ylabel("Cumulative R")
    ax.set_title(f"{name}, the one dev pick: the dev gain did not carry into the holdout", loc="left", color=INK, fontsize=12.5, pad=12)
    save(fig, "edge-v5-f1", f"Edge v5 {name} dev versus holdout", f"Cumulative R of {name} trades on dev and then on the holdout, where it went flat.")
    return name


def fmt(x, nd=3, sign=True):
    return "n/a" if x is None else (f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}")


def write(name):
    dev, F = P["dev"], P["folds"]; info = P["info"]; H = P["holdout"][name]
    L = ["# Edge v5: results (1 Dec 2026)", "",
         f"Preregistration: [`research/prereg/edge-v5-prereg.md`](../research/prereg/edge-v5-prereg.md) (copy in [`docs/edge-v5-prereg.md`](edge-v5-prereg.md)), commit {P['prereg_commit']}, pushed before any v5 code was written or run. Code: `research/edge_v5/run.py`, `research/edge_v5/report.py`. Data: `data/edge_v5_picks.json` (dev, committed before the holdout), `data/edge_v5.json`. Paper and untested, not financial advice.", "",
         "## Verdict", "",
         f"**No edge.** One variant met the dev pick rule ({name}, open-interest build-up shock, fade the move: {dev[name]['trades']} trades, {fmt(dev[name]['mean_R'])}R a trade, p {dev[name]['p']:.3f}). On the holdout it was flat: {H['trades']} trades, {fmt(H['mean_R'])}R a trade, bootstrap p {H['p']:.2f}, random-timing p {H['perm_p']:.2f}. The family tests on dev also fail: White reality check p {P['white_rc_p_dev']:.2f} and Hansen SPA p {P['hansen_spa_p_dev']:.2f} over all 11 variants, against a bar of 0.05. Nothing is frozen and nothing is wired into the meter or the calls.", "",
         "![Edge v5 on dev](img/edge-v5-dev.png)", "",
         "## What was tested", "",
         "Six hypotheses, 11 variants, all fixed in the preregistration. Data: the Hydromancer Reservoir public fills, 18 Nov 2025 to 17 Nov 2026, about 300k wallets per coin with HYPE or SOL positions (HYPE 301,979, SOL 324,196), all point in time. Today's verified labels are not used; the crowd is defined by size and the top 1% by trailing PnL only.", "",
         "| Id | Rule |", "|---|---|",
         "| A1 / A2 | Share of small (A1, $100 to $50k) or all (A2) accounts that are long, by head count; fade when it is in the top or bottom 5% of the last 30 days |",
         "| B1 | 4h change in that small-account share, z of 2 or more; fade |",
         f"| C1 / C2 / C3 | Top 1% by 90-day net PnL, rebuilt every Monday ({info['t1_valid_weeks']} weeks; the first weeks use the shorter history available since 18 Nov 2025, median {info['t1_size_median']:.0f} wallets, {info['t1_unique']:,} distinct): follow every entry (C1), 2 or more entering together within 4h (C2), or adds of 50% or more to a $20k+ position (C3) |",
         "| D1 | Top 1% 4h net flow z of 1.5 or more while the small-account long share falls by z 1.5 or more (and the mirror); follow the top 1% |",
         "| E1 / E2 | One side's liquidations over the last hour at the 99th percentile of 30 days and at least $100k; fade (E2 also needs a 2 ATR move) |",
         "| F1 / F2 | Open-interest change over 4h at the 99th (F1, build-up) or 1st (F2, flush) percentile of 30 days; trade against the 4h price move |", "",
         "Trade engine for all (Prafull's style): limit entry 0.25 ATR(1h) better than the signal close, valid 1 hour; stop 1.5 ATR; half off at TP1 2R and stop to entry; runner to TP2 4R; 48h time stop; at most 1 trade per coin per UTC day; fee 0.045% per side on every leg (taker rate even on the limit fill), slippage on stop and time exits (HYPE 0.03%, SOL 0.02%), real hourly funding.", "",
         "## Dev (decisions 18 Dec 2025 to 31 Jul 2026)", "",
         "Net % is the sum of net returns per trade on notional, after all costs; it can differ in sign from R because R divides by each trade's stop distance. p = one-sided stationary bootstrap of daily R. Perm p = the same number of trades and sides at random times through the same engine (500 repetitions).", "",
         "| Variant | Trades | Unfilled orders | Hit | Mean R | Total R | Net % | p | Perm p | HYPE mean R (n) | SOL mean R (n) |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for k in NAMES:
        r = dev[k]; bc = r["by_coin"]
        L.append(f"| {k} | {r['trades']} | {r['unfilled_orders']} | {100*(r['hit'] or 0):.1f}% | {fmt(r['mean_R'])} | {r['total_R']:+.1f} | {r['net_pct_total']:+.1f}% | {r['p']:.3f} | {r['perm_p']:.3f} | "
                 f"{fmt(bc['HYPE']['mean_R'])} ({bc['HYPE']['trades']}) | {fmt(bc['SOL']['mean_R'])} ({bc['SOL']['trades']}) |")
    L += ["", f"Family over all 11 dev series: White reality check p = {P['white_rc_p_dev']:.3f}, Hansen SPA p = {P['hansen_spa_p_dev']:.3f}. Picks: {', '.join(f'{a} -> {b}' for a, b in P['picks'].items()) or 'none'}.", "",
          "## Holdout (1 Aug to 17 Nov 2026, run once, pick only)", "",
          "| Variant | Trades | Hit | Mean R | Total R | Net % | Halves (R) | p | Perm p | Walk-forward folds > 0 | Pass |", "|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|",
          f"| {name} | {H['trades']} | {100*H['hit']:.1f}% | {fmt(H['mean_R'])} | {H['total_R']:+.1f} | {H['net_pct_total']:+.1f}% | {H['half_total_R'][0]:+.1f} / {H['half_total_R'][1]:+.1f} | {H['p']:.3f} | {H['perm_p']:.3f} | {H['wf_positive_folds']} of 4 | {'yes' if H['pass'] else 'no'} |", "",
          f"Failed checks: mean R not above 0, first half negative, bootstrap p {H['p']:.2f} (needed below 0.05), random-timing p {H['perm_p']:.2f} (needed below 0.05), White and SPA family p above 0.05. Net % is positive ({H['net_pct_total']:+.1f}%) while mean R is slightly negative because wide-stop trades weigh more in % than in R; neither is significant. By coin: HYPE {fmt(H['by_coin']['HYPE']['mean_R'])}R ({H['by_coin']['HYPE']['trades']}), SOL {fmt(H['by_coin']['SOL']['mean_R'])}R ({H['by_coin']['SOL']['trades']}).", "",
          "![F1 dev versus holdout](img/edge-v5-f1.png)", "",
          "## Walk-forward folds (all 11, information)", "",
          "Computed only after the picks were committed (the last two folds overlap the holdout). Mean R per trade (trades).", "",
          "| Variant | " + " | ".join(F) + " |", "|---|" + "---:|" * len(F)]
    for k in NAMES:
        L.append(f"| {k} | " + " | ".join(f"{fmt(F[q][k]['mean_R'])} ({F[q][k]['trades']})" for q in F) + " |")
    pos3 = [k for k in NAMES if sum(1 for q in F if (F[q][k]['mean_R'] or -1) > 0) >= 3]
    L += ["", f"Positive in at least 3 of 4 folds: {', '.join(pos3) if pos3 else 'none'}. None of these has a significant dev p or passes the family tests, so they are noted, not promoted.", "",
          "## Does the top 1% persist better than the top decile? (descriptive)", "",
          "Non-overlapping 90-day windows, wallets with at least 20 active days in both, ranked by dollar net PnL after fees.", "",
          "| First window starts | Next window starts | Wallets | Top 1% stays top 1% (chance 1%) | Top 1% in profit next | Top 10% stays top 10% (chance 10%) | Top 10% in profit next | Everyone in profit next |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in P["persistence"]:
        L.append(f"| {r['from'][0]} | {r['to'][0]} | {r['wallets']:,} | {100*r['top1']['stay_same_group']:.1f}% | {100*r['top1']['in_profit_next']:.1f}% | {100*r['top10']['stay_same_group']:.1f}% | {100*r['top10']['in_profit_next']:.1f}% | {100*r['all_in_profit_next']:.1f}% |")
    L += ["", "The top 1% by dollars does stay near the top far more than chance and is more often green next quarter (57% to 59%) than the top decile (47% to 53%) or everyone (33% to 38%). Dollar rank is mostly account size, though, and C1 to C3 show that this persistence does not turn into a tradable signal on HYPE or SOL: following their entries, clusters or adds had negative mean R on dev after costs (net % was mixed: C1 -31.9%, C2 +8.3%, C3 +10.6%), and none came near significance.", "",
          "## What it taught us", "",
          "- Copying the money in any form is dead again: top 1% entries, clusters and adds (C1 to C3) and top 1% against the crowd (D1) all had negative mean R on dev, none significant. Together with v3 and v4 that is every cohort cut we have tried.",
          "- Fading liquidation cascades (E1, E2) lost, and lost worse with a bigger move (E2, -0.45R): after a cascade on HYPE or SOL the move tends to continue for the next hours, not snap back.",
          "- The only positive family on dev was crowd and open-interest positioning (A, B, F). The one that qualified (F1) went flat on the holdout, and the family as a whole is what luck would give (White p 0.63).",
          "- The holdout period (Aug to Nov 2026) has now been used by v3, v4 and v5. Any new idea needs data after 17 Nov 2026 for an honest out-of-sample test.", "",
          "## Next best data source", "",
          "Cross-venue positioning: open interest, liquidations and funding for HYPE and SOL on Binance, Bybit and OKX (public exchange APIs, or a longer history from an aggregator such as Coinalyze), lined up with the Reservoir. The crowd and open-interest family was the only one with positive dev results, and Hyperliquid is only part of SOL's market, so the same rules on whole-market positioning are the most promising retest. It should be preregistered again and tested on data after 17 Nov 2026 (new Reservoir days as they are published, and our own forward collectors) so the holdout is truly fresh."]
    (ROOT / "docs/edge-v5.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    chart_dev(); n = chart_f1(); write(n); print("ok")
