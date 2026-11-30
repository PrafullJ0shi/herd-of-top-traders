# Research-sources tests: results

Run 30 Nov 2026, 17:31 IST (UTC+5:30). Preregistration: `docs/research-sources-prereg.md` (locked 30 Nov 2026, 17:27 IST, before this run). Code: `research/research_sources_tests.py`. Machine-readable copy: `data/research_sources_results.json`. No edge is claimed. None of the three tests met its pass rule.

## Test 1 — Open interest plus funding

Ironflow hourly open interest (CC BY-NC 4.0, credit Ironflow, ironflow.sh) for HYPE and SOL, official Hyperliquid funding and 4h candles, costs and 2x leverage as in `research/long/long_lab.py`. Window ends 31 Jul 2026 20:00 UTC (last complete 4h bar on the last published Ironflow month). IS: bar closes before 1 Mar 2026. OOS: 1 Mar 2026 through that end (918 pooled 4h bars, 154 UTC days). The Ironflow files were downloaded to `data/research_sources/raw/` and are not in git.

After-cost pooled HYPE+SOL results:

| Variant | IS Sharpe | IS trades | OOS mean (bar) | OOS Sharpe | OOS trades | OOS hit rate | OOS growth of $100 | OOS last third (sum) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| OI_MOM | −0.864 | 124 | −0.0133% | −0.605 | 33 | 45.5% | 84.28 | +0.0283 |
| OI_FADE | +0.463 | 124 | +0.0025% | +0.115 | 33 | 54.5% | 97.46 | −0.0443 |
| CROWD | −0.072 | 166 | +0.0161% | +0.661 | 61 | 57.4% | 109.22 | −0.0526 |
| CROWDX | −0.338 | 166 | −0.0351% | −1.438 | 61 | 42.6% | 68.22 | +0.0134 |
| BH (always long) | +0.658 | 2 | +0.0745% | +1.293 | 0 | — | 142.10 | +0.1986 |
| SH (always short) | −0.660 | 2 | −0.0748% | −1.299 | 0 | — | 35.94 | −0.2014 |

The best OOS mean is **BH**, the always-long baseline (HYPE and SOL rose over the OOS window). It has no new OOS entries because the position was already open from the IS, so the “30 trades” clause fails. White's reality check on the six daily OOS series: **p = 0.3738**. Deflated Sharpe of that selected best, using the variance of the six daily Sharpes: **DSR = 0.460**. Latest OOS third of BH was positive, but the family test is not.

**Verdict: EDGE NOT SHOWN.** The pass rule needed a positive OOS mean, at least 30 OOS trades, a positive latest third, and reality-check p below 0.05. Reality-check p is 0.37, and the leading mean is the buy-and-hold baseline, not an open-interest rule. CROWD had a small positive OOS mean and 61 trades, but its latest third was negative, and it is not the pre-registered “best.” Nothing here is added as a live rule. The series also ends four months before this writing.

## Test 2 — Probability of backtest overfitting (CSCV)

Implemented from Bailey, Borwein, López de Prado and Zhu, Algorithm 2.3, S = 16 (12,870 combinations). Relative rank ω = average-rank / N with higher Sharpe better; PBO is the share of splits with ω ≤ 0.5.

| Family | Variants | Observations used | PBO | Median ω | Notes |
|---|---:|---:|---:|---:|---|
| Test 1 OI family, OOS 4h bars | 6 | 912 of 918 | **0.5089** | 0.500 | Chance. Picking the IS winner does not help. |
| Published `long_lab` family, OOS from 1 Jun 2025, HYPE+SOL | 33 | 3,264 of 3,275 | **0.7750** | 0.303 | Selection is harmful: the IS winner lands in the worse half out of sample in 77.5% of splits. |

On the same long_lab OOS window, White's reality check on daily summed returns was p = 0.9325, and the DSR of the best daily Sharpe (`rsi14_rev_chop`) was 0.554. The published `long.json` figures used 4h bars rather than daily sums (reality-check p = 0.918, DSR = 0.324, n = 3,275 bars, same best name). Both cuts say the same thing: the 33-variant search does not survive a multiple-testing correction. The new information is the PBO of 0.775, which is why that family should not be mined for a “best” rule to copy.

PBO near or above 0.5 is not itself a trading signal.

## Test 3 — Weekly copy-persistence logistic

Hydromancer Reservoir fills, 19 Oct–15 Nov 2026 (16–17 Nov dropped). Eligible wallets had at least 5 fills and $1,000 notional in both weeks of a pair. Train on (W1→W2) and (W2→W3), 80,073 pairs. Evaluate only on (W3→W4), 41,272 wallets. Pair sizes: W1→W2 38,965; W2→W3 41,108; W3→W4 41,272.

| Model | Features | OOS Brier | OOS AUC |
|---|---|---:|---:|
| M0 | intercept only | 0.2033 | 0.500 |
| M1 | previous week green | 0.1940 | 0.6085 |
| M2 | green, net, fills, notional, win rate | 0.2046 | 0.4050 |

M2 is the model the pass rule uses. Its 1,000-rep bootstrap 95% interval for AUC is **0.3988 to 0.4114**, entirely *below* 0.5, and worse than the intercept-only Brier. That is not a reason to invert M2: flipping a model after seeing the test set is the thing the preregistration exists to stop.

On W3→W4:

| Group | Wallets | Next-week green rate | Median next-week net | Mean next-week net |
|---|---:|---:|---:|---:|
| All eligible | 41,272 | 27.16% | −$43.71 | −$178.94 |
| Green in W3 (simple rule) | 14,143 | 39.68% | −$17.92 | +$11,563.76 |
| M2 top decile by predicted p | 4,127 | 25.85% | −$62.76 | +$28,518.95 |

The means are pulled around by a few very large wallets; the median is the number that matters. Last week's winners are green more often next week (39.7% against 27.2%), which matches the earlier 15/15-day fill-file split, but the median net is still negative. The M2 top decile is worse than the unfiltered set on both green rate and median.

**Verdict: EDGE NOT SHOWN.** The pass rule needed the M2 AUC interval entirely above 0.5 and a positive top-decile median net. Both failed. There is a short-term association in the simple green flag (M1 AUC 0.6085), but it does not produce a positive median in the next week after fees, so it is not a copyable edge. Net PnL here excludes funding.

## Bottom line

Three items were actually tried: a new open-interest history, a PBO implementation, and a weekly persistence logistic on a large wallet panel. None produced a rule that passed its pre-registered test. The useful outputs are the catalog and formulas in `docs/research-sources.md`, the reusable CSCV code in `research/research_sources_tests.py` (`pbo_cscv`), and the confirmation that last week's winners are not, by themselves, next week's payday.
