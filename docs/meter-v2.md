# Meter v2: result of the preregistered backtest

Run on 30 Nov, 18:29 IST (UTC+5:30) after the rules were committed in `docs/meter-v2-prereg.md` (commit 3737aa7). Code: `research/meter_v2.py`. Data: `data/meter_v2_backtest.json`. Paper and untested, not advice.

Timeline (IST, UTC+5:30): rules committed 18:26 (commit 3737aa7), input history built 18:28, backtest run 18:29. Correction: the preregistration header says it was written at 18:30; it was committed at 18:26, before the history and the backtest. The file itself is left unchanged.

## Verdict

**Neither v2 variant passes. v1 stays the live score.** v2 adds 10 new inputs and gives history to 4 old ones, but the equal-weight v2 lost more than v1, and the track-record version found no input with a reliable record, so it never traded. No edge is claimed.

## v1 against v2 (2025-12-18 to 2026-11-17, 335 days, HYPE and SOL, after fees, slippage and funding; holdout from 2026-07-07)

| Variant | Trades | Hit rate | Avg R | Total R | Holdout trades | Holdout hit | Holdout avg R | Checks passed |
|---|---|---|---|---|---|---|---|---|
| v1-30 | 264 | 40.2% | -0.022 | -5.89 | 120 | 39.2% | -0.057 | 1/6 |
| v1-20 | 385 | 40.5% | -0.016 | -6.28 | 151 | 41.7% | -0.073 | - |
| v1-40 | 138 | 44.2% | 0.109 | 15.1 | 77 | 48.1% | 0.129 | - |
| v2-EQ-30 | 303 | 38.3% | -0.067 | -20.24 | 129 | 38.0% | -0.158 | 1/6 |
| v2-EQ-20 | 413 | 38.0% | -0.096 | -39.56 | 165 | 37.6% | -0.146 | - |
| v2-EQ-40 | 168 | 35.1% | -0.172 | -28.87 | 96 | 39.6% | -0.115 | - |
| v2-TR-30 | 0 | - | - | - | 0 | - | - | 0/6 |

v1 numbers match the first meter run exactly (264 trades, 40.2%, -0.022 R). Its deflated Sharpe is lower here (0.066 instead of 0.206) because the trial count is now 7, not 3. Checks are only counted for the variants the rule names (v1-30, v2-EQ-30, v2-TR-30).

## The six checks

| Variant | Holdout avg R (> 0) | Holdout trades (>= 30) | Bootstrap p (< 0.05) | Total vs random p95 | Deflated Sharpe, 7 trials (>= 0.95) | Reality check, 7 variants (< 0.05) | Passed |
|---|---|---|---|---|---|---|---|
| v1-30 | -0.057 R | 120 | 0.6863 | -5.89 R vs 30.91 R (all entries) | 0.0662 | 0.5559 | **1/6** |
| v2-EQ-30 | -0.158 R | 129 | 0.9392 | -20.24 R vs 18.02 R (all entries) | 0.0191 | 0.5559 | **1/6** |
| v2-TR-30 | - R | 0 | None | 0.0 R vs 0.0 R (holdout entries) | None | 0.5559 | **0/6** |

## Why v2-TR made no trades

For each holdout month the weights were fit on the hours before it (training window only, 2-day gap). An input got a weight only if its hit rate was clearly away from 50% after allowing for the overlap of 24-hour windows. In all 5 monthly fits, no input cleared that bar, so every weight was 0 and the score stayed at 0. In plain words: none of our methods had a track record strong enough to lean on. That is a result, not a bug, and the rule was fixed before the run.

## Each input alone (information only, not used for any weight)

Share of hours where the input (at least 0.1 from zero) pointed the same way as the next 24 hours of price.

| Input | In | Whole period | Holdout only | Hours | Coverage |
|---|---|---|---|---|---|
| Persistent traders, count | v1 and v2 | 49.0% | 47.7% | 12,812 | 95.8% |
| Verified traders, count | v1 and v2 | 48.7% | 47.7% | 12,810 | 95.8% |
| Funding (contrarian) | v1 and v2 | 49.2% | 50.4% | 13,185 | 100.0% |
| Open interest flow | v1 and v2 | 50.0% | 51.0% | 9,217 | 67.5% |
| Liquidation skew (contrarian) | v1 and v2 | 52.9% | 52.1% | 12,785 | 81.9% |
| Trend 1h | v1 and v2 | 47.0% | 47.9% | 13,805 | 100.0% |
| Trend 4h | v1 and v2 | 48.9% | 51.0% | 14,077 | 100.0% |
| Persistent traders, size | v2 | 49.0% | 48.1% | 13,978 | 95.8% |
| Verified traders, size | v2 | 49.7% | 47.9% | 13,761 | 95.8% |
| Fresh entries, last 60 min | v2 | 49.4% | 47.3% | 5,414 | 34.1% |
| Entries of $100k+, last 60 min | v2 | 59.6% | 50.0% | 94 | 0.6% |
| Order flow, last hour | v2 | 50.3% | 49.7% | 14,798 | 100.0% |
| Liquidation flush (fade) | v2 | 46.6% | 52.3% | 431 | 2.7% |
| TimesFM 4h forecast | v2 | 47.5% | 48.0% | 6,463 | 100.0% |
| Funding crowding z (contrarian) | v2 | 49.4% | 50.6% | 13,301 | 100.0% |
| Herd scalp trigger | v2 | 44.7% | 43.1% | 2,446 | 15.2% |
| Top-ranked traders, count | v2 | 47.2% | 46.7% | 13,491 | 95.6% |
| Smart-money flow, 4h | v2 | 50.4% | 52.0% | 8,135 | 52.7% |

All are close to a coin flip. The new ones are no better than the old ones.

## Inputs with no history (live only, shown but not tested)

Live herd, count, Live herd, size, Herd entry vs mark, Stop cluster near the mark, Named public wallets, Order book depth, Mark premium vs its day (contrarian), Liquidation map pull.

## Limits

- Four v1 inputs and two new ones use proxies: the herd in the backtest is the point-in-time 150 best-ranked wallets from the public fill files, not today's verified list.
- Order book depth, mark premium and the liquidation map have no history at all; they are shown live but nothing is known about them.
- Top-ranked traders, live: only a few of the 30 best-scored wallets are in the tracked position snapshot, so that input is often empty.
- The source tests behind most new inputs (order flow, liquidation flush, TimesFM, herd scalp) had already failed on these same days, so this was a new combination of weak parts, not new evidence.

## What is live now

`data/meter.json` keeps its fields. The live score and label come from v1 (16 inputs). The 10 new inputs are added to each coin's inputs list with `"used": false`, `"added_in": "v2"` and a `v2_contribution`, and each coin has a `shadow_v2` reading (score and label from all 26 inputs, equal weight), marked untested. A top-level `v2` block holds this comparison.
