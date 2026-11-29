"""Collect the winners study into site/data/winners.json, draw docs/winners-lift.svg and refresh the README block.
Run: .venv/bin/python -m research.winners.publish"""
import json, re
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
LABEL = {"stretched_1atr_from_ema20": "Price more than 1 ATR from the 1h EMA20", "after_24h_move_against_side": "After a 24h move against the trade (2% or more)", "funding_z_against_side": "Funding extreme against the trade (z below -1)",
         "us_session_13_21utc": "US session, 13:00 to 21:00 UTC", "buy_low_sell_high_in_prior_day_range": "Near the far end of yesterday's range", "sweep_and_reclaim_12h": "Sweep and reclaim in the last 12h",
         "with_4h_ema200": "Trade direction agrees with 4h EMA200", "stack_aligned": "EMA20, 50, 200 stacked in trade direction", "pullback_to_ema20": "Price already pulled back through EMA20",
         "receiving_funding": "Position receives funding", "breakout_past_prior_day_extreme": "Breakout past yesterday's high or low", "after_24h_move_with_side": "After a 24h move with the trade (2% or more)", "asia_session_00_08utc": "Asia session, 00:00 to 08:00 UTC"}


def traits():
    E = json.load(open(HERE / "episodes.json")); tr = {k: v for k, v in E.items() if len(v) >= 8}; al = [x for v in tr.values() for x in v]; r = np.array([x["ret"] for x in al])
    sched = [k for k, v in tr.items() if np.mean([int((x["first_entry_t"] // 3.6e6) % 24) == 0 for x in v]) > 0.9]
    rest = [x for k, v in tr.items() if k not in sched for x in v]
    med = lambda f: float(np.median([f(v) for v in tr.values()]))
    return {"traders": len(tr), "episodes": len(al), "win_rate_pooled": float((r > 0).mean()), "win_rate_median_trader": med(lambda v: np.mean([x["ret"] > 0 for x in v])),
            "avg_win_pct": float(r[r > 0].mean() * 100), "avg_loss_pct": float(r[r <= 0].mean() * 100), "median_hold_h_median_trader": med(lambda v: np.median([x["hold_h"] for x in v])),
            "hold_lt_1h": float(np.mean([x["hold_h"] < 1 for x in al])), "hold_1_24h": float(np.mean([1 <= x["hold_h"] < 24 for x in al])), "hold_ge_24h": float(np.mean([x["hold_h"] >= 24 for x in al])),
            "maker_entry_share_median_trader": med(lambda v: np.mean([x["maker_entry"] for x in v])), "episodes_mostly_maker_entry": float(np.mean([x["maker_entry"] > 0.5 for x in al])),
            "scale_in_share": float(np.mean([x["n_open"] > 1 for x in al])), "scale_out_share": float(np.mean([x["n_close"] > 1 for x in al])),
            "long_share_median_trader": med(lambda v: np.mean([x["side"] == "long" for x in v])),
            "us_session_share_excl_scheduled": float(np.mean([13 <= int((x["first_entry_t"] // 3.6e6) % 24) < 21 for x in rest])), "scheduled_00utc_traders": len(sched)}


def svg(F):
    rows = sorted(F.items(), key=lambda kv: -(kv[1]["observed"] - kv[1]["baseline"])); W, rh, top = 760, 28, 56; Hh = top + rh * len(rows) + 40; X0, X1 = 330, 700
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {Hh}" width="{W}" height="{Hh}" role="img" aria-labelledby="t d"><title id="t">How often the winners\' entries show each condition, against all hours</title>'
         f'<desc id="d">For each of 13 entry conditions, a dot marks the share of the winners\' entries that had it and a hollow ring the share of all hours on the same coin and side that had it.</desc>'
         '<style>.p{fill:#F6F2E9}.i{fill:#23201B;font:13px "IBM Plex Sans",Arial,sans-serif}.m{fill:#7A7468;font:11px "IBM Plex Sans",Arial,sans-serif}.g{stroke:#7A7468;stroke-opacity:.35}@media(prefers-color-scheme:dark){.p{fill:#1C1A16}.i{fill:#EDE7DA}.m{fill:#A69F90}}</style>'
         f'<rect class="p" width="{W}" height="{Hh}"/><text class="i" x="16" y="26" font-weight="600">Share of entries with each condition, winners vs all hours</text>'
         f'<text class="m" x="16" y="44">Filled dot: winners. Ring: baseline (same coin, same side, every other hour). Range: 95% bootstrap interval of the gap across traders.</text>']
    for p in (0, .25, .5, .75, 1): x = X0 + (X1 - X0) * p; s.append(f'<line class="g" x1="{x}" x2="{x}" y1="{top}" y2="{top + rh * len(rows)}"/><text class="m" x="{x}" y="{top + rh * len(rows) + 16}" text-anchor="middle">{int(p * 100)}%</text>')
    for n, (k, v) in enumerate(rows):
        y = top + rh * n + rh / 2; xo = X0 + (X1 - X0) * v["observed"]; xb = X0 + (X1 - X0) * v["baseline"]; lo, hi = v["diff_ci95"]; sig = lo > 0
        s.append(f'<text class="i" x="16" y="{y + 4}"{" font-weight=\"600\"" if sig else ""}>{LABEL[k]}</text>')
        s.append(f'<line x1="{X0 + (X1 - X0) * (v["baseline"] + lo)}" x2="{X0 + (X1 - X0) * (v["baseline"] + hi)}" y1="{y}" y2="{y}" stroke="#2B4FB8" stroke-width="2" opacity=".55"/>')
        s.append(f'<circle cx="{xb}" cy="{y}" r="5" fill="none" stroke="#7A7468" stroke-width="1.5"/><circle cx="{xo}" cy="{y}" r="5" fill="{"#2B4FB8" if sig else "#23201B"}"/>')
        s.append(f'<text class="m" x="{W - 14}" y="{y + 4}" text-anchor="end">{v["traders_above_baseline"]}/{v["traders"]}</text>')
    s.append(f'<text class="m" x="{W - 14}" y="{top - 8}" text-anchor="end">traders above</text></svg>'); return "".join(s)


def main():
    F = json.load(open(HERE / "features.json")); B = json.load(open(HERE / "clone_backtest.json")); T = traits()
    sv = svg(F["features"]); (ROOT / "docs/winners-lift.svg").write_text(sv); (ROOT / "site/winners-lift.svg").write_text(sv)
    oos = {k.split("|", 1)[1]: v for k, v in B["cells"].items() if k.startswith("out_of_sample") and isinstance(v, dict)}
    der = {k.split("|", 1)[1]: v for k, v in B["cells"].items() if k.startswith("derivation") and isinstance(v, dict)}
    cells = [{"cell": k, "oos_fills": oos[k].get("fills"), "oos_total_usd": oos[k].get("total_net_usd"), "oos_sharpe": oos[k].get("sharpe_daily_ann"), "oos_win": oos[k].get("win"), "window_fills": der[k].get("fills"), "window_total_usd": der[k].get("total_net_usd")} for k in oos]
    sig = [{"feature": k, "label": LABEL[k], **{a: v[a] for a in ("observed", "baseline", "lift", "diff_ci95", "traders_above_baseline", "traders")}} for k, v in F["features"].items()]
    out = {"traits": T, "features": sig, "entries": F["n_entries"], "entry_traders": F["n_traders"], "rules": cells, "reality_check_p": B["reality_check_p"], "deflated_sharpe_prob": B["deflated_sharpe_prob"], "best_cell_oos": B["best_cell_oos"],
           "passes": bool(B["reality_check_p"]["out_of_sample_pre_2026_08"] < 0.05 and B["deflated_sharpe_prob"] > 0.95 and all(c["oos_total_usd"] > 0 for c in cells))}
    (ROOT / "site/data/winners.json").write_text(json.dumps(out, separators=(",", ":"), default=float))
    t = T; neg = sum(1 for c in cells if c["oos_total_usd"] < 0)
    md = (f"Fills of {t['traders']} verified real traders ({t['episodes']:,} round trips, last 120 days). They hold a median of {t['median_hold_h_median_trader']:.0f} hours; {t['hold_lt_1h']*100:.0f}% of trades last under an hour, {t['hold_ge_24h']*100:.0f}% a day or more. "
          f"Pooled win rate {t['win_rate_pooled']*100:.0f}% with an average win of {t['avg_win_pct']:.1f}% against an average loss of {abs(t['avg_loss_pct']):.1f}%. They are takers: the median trader opens {t['maker_entry_share_median_trader']*100:.0f}% of volume with resting orders, "
          f"and {t['scale_in_share']*100:.0f}% of trades are built in several fills. Three conditions repeat across traders (stretched from the EMA20, after a 24h move against the trade, funding against the trade). "
          f"Turned into three fixed rules and tested on 2 years of HYPE and SOL before the study window: {neg} of {len(cells)} cells lose money, reality-check p = {B['reality_check_p']['out_of_sample_pre_2026_08']:.2f}, deflated Sharpe probability {B['deflated_sharpe_prob']:.2f}. No rule passes, none is frozen. [Details](docs/winners.md).")
    rd = (ROOT / "README.md").read_text()
    blk = f"<!--WINNERS-->\n{md}\n<!--/WINNERS-->"
    rd = re.sub(r"<!--WINNERS-->.*?<!--/WINNERS-->", lambda m: blk, rd, flags=re.S) if "<!--WINNERS-->" in rd else rd
    (ROOT / "README.md").write_text(rd); print(md)


if __name__ == "__main__":
    main()
