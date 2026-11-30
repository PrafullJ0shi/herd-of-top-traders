# Meter v2: preregistration

Written 30 Nov 2026, 18:30 IST (UTC+5:30), before any meter v2 input history was built and before any v2 backtest was run (parent commit d547c8a). Nothing below was tuned on test data. If a rule changes later, the change gets a new dated section here and the earlier result stays published.

The v1 rules (`docs/meter-prereg.md`) and the v1 result (`data/meter_backtest.json`: 264 trades, 40.2% hit, -0.022 R per trade, 1 of 6 checks) are unchanged and stay published.

## What is already known (stated so nobody reads it as a fresh finding)

- The v1 backtest published a per-input "points the right way over the next 24 h" rate on the whole period, holdout included (all between 0.47 and 0.53). Those numbers were seen before this file was written. They are not used to pick a direction or a weight below: every new input keeps the direction its source document gives it (textbook or the original test's primary rule), and the track-record variant fits its weights in code on the training window only.
- The source tests of several new inputs (order flow, liquidation flush, TimesFM, herd scalp, OI and funding) were run on the same 335 days and none passed. Adding them to the meter is a new combination, not new evidence.

## Inputs

v2 = the 16 v1 inputs, unchanged, plus the 10 below. Every input is a number from -1 to +1 (plus points long). An input with no data, or an event input with no event, is left out (it does not count as zero).

| # | Key | Input | Formula | History for the backtest | Live source |
|---|---|---|---|---|---|
| 17 | ofi_1h | Order flow, last hour | I = (taker buy USD - taker sell USD) / (sum) over the last 4 fifteen-minute buckets; input = clip(I / 0.25). Follows the flow (Cont, Kukanov and Stoikov trade-tape form, docs/research-sources.md formula 3) | Yes: Reservoir taker flow, `data/wf/flow` | `data/ofx_forward/flow.jsonl`, only if all 4 buckets are covered |
| 18 | liq_flush | Liquidation flush (fade) | L_long, L_short = USD of long / short positions liquidated in the last hour. A side triggers when its L is at or above the 99th percentile of the same quantity over the previous 7 days (672 values) and at least $50k; if both, the larger. After a long flush +1, after a short flush -1 (LQF of docs/fastbt-hf2-prereg.md). No trigger: left out | Yes: `data/wf/flow` | None (no live liquidation feed), so left out live |
| 19 | timesfm_4h | TimesFM 2.5 zero-shot | r = forecast close 16 bars (4 h) ahead / last close - 1, from the last 512 fifteen-minute closes; input = clip(r / (2 x ATR14(1h) / price)) | Yes: cached hourly forecasts `data/wf/tf_<coin>.npy` | Same model, once per hour, cached in `data/meter_tf_live.json` |
| 20 | funding_z | Funding crowding z (contrarian) | f24 = mean hourly funding over the last 24 records; z = (f24 - mean) / sd of f24 over the previous 720 hourly values; input = -clip(z / 2) (docs/research-sources.md formula 1) | Yes | Hyperliquid funding history, 32 days |
| 21 | scalp_trigger | Herd scalp trigger | Persistent bias on (p_long >= 0.70 or <= 0.30 with 3+ holders) and an SP-A, SP-B or SP-C trigger (research/scalp.py, unchanged) in the bias direction on any of the last 4 completed 15-minute bars: +1 or -1. Otherwise left out | Yes: `data/wf/scalp_bias.npz` and candles | Live persistent split + 15-minute candles |
| 22 | top_ranked | Top-ranked traders, count | 2 x p_long - 1 among holders, 3+ holders, over the 30 best-ranked wallets | Point-in-time herd rank 1 to 30 (t-statistic of daily PnL over the prior 30 days, research/wf_run.py) | The 30 highest `score` wallets in `data/trader_pnl.json`, positions from the tracked-wallet snapshot |
| 23 | herd_flow_4h | Smart-money flow, 4 h | (bought USD - sold USD) / (bought + sold) by tracked wallets over the last 4 h, $50k+ gross | Proxy: change in point-in-time herd positions over 16 bars x price | `data/feat_forward/flow.jsonl` (verified + persistent buys and sells), 16 buckets |
| 24 | book_imbalance | Order book depth | (bid USD - ask USD) / (sum) within 0.3% of mid; input = clip(x / 0.5) | No, live only | Latest `data/feat_forward/snap.jsonl` row, at most 10 minutes old |
| 25 | premium | Mark premium vs its day (contrarian) | -clip((premium - median premium of the previous 24 h of snapshots) / 0.0005); needs 12 h of snapshots | No, live only | `data/feat_forward/snap.jsonl` |
| 26 | liq_magnet | Liquidation map pull | S = notional of short liquidation clusters 0 to 5% above the mark, L = long clusters 0 to 5% below; input = (S - L) / (S + L), $1M+ total (price is drawn toward the bigger pool) | No, live only | `data/liquidity.json` liq_map |

History also added for four v1 inputs that were live only (proxies from the point-in-time herd positions in `data/wf/wf.duckdb`, 150 ranked wallets a day; persistent = up over the prior 7 days):

- 2 Persistent traders, size: net USD / gross USD of persistent holders, $50k+ gross.
- 4 Verified traders, size: the same over all 150 ranked wallets.
- 7 Fresh entries, last 60 min: wallets that went from flat to a position in the last 4 bars, weighted by USD at the bar they opened.
- 8 Entries of $100k+, last 60 min: the same, opens of $100k or more only.

Still no history (left out of the backtest): 5, 6 (live herd v2), 9 (herd entry vs mark), 10 (stop cluster), 16 (named public wallets), 24, 25, 26.

Methods looked at and not added as inputs, with the reason:
- Herd asymmetric (research/asym.py), candidate engines (cand_wf), herd variants H7/E2/E3/PV, PF-3: same herd direction as inputs 1, 3, 7; they differ only in exits or thresholds.
- OI + funding test (research_sources test 1): OI momentum is input 12; the fade is its mirror.
- PF-1 early-right wallets, PF-2 maker winners: tags are fit on one 30-day window that overlaps the live set; no point-in-time history.
- Chronos-2, TabPFN, Kronos, Moirai: one foundation model is enough (TimesFM has cached history); TabPFN weights need a licence step not available here.
- Weekly persistence, PBO, Kelly, wallet profiles, census, quality scores: wallet selection or sizing tools, not a market direction.

## Variants (the only ones that will run)

- **v2-EQ-30** (primary): equal-weight mean of the inputs that have data x 100, x 0.75 in the top-20% volatility regime, BUY at +30, SELL at -30. Same as v1, more inputs.
- **v2-EQ-20**, **v2-EQ-40**: same, thresholds 20 and 40 (sensitivity, as v1).
- **v2-TR-30** (track-record weighted): for each input k, on training hours only, hit_k = share of hours with |x_k| >= 0.1 where sign(x_k) = sign(next 24 h return), n_k = those hours, n_eff = n_k / 24. Weight w_k = 2 x (hit_k - 0.5) if n_k >= 200 and |hit_k - 0.5| >= 1.96 x 0.5 / sqrt(n_eff), else 0 (a negative weight flips the input). Score = 100 x sum(w_k x_k) / sum(|w_k|) over inputs with data and w_k != 0, same regime multiplier, BUY +30 / SELL -30. Walk-forward: the holdout is split into calendar months; for each month, weights are refit on every hour from the start of the data to 2 days before the month starts (the 24 h label plus a 1-day embargo). Trades are only taken in the holdout, so the first 60% has no v2-TR trades.

Trial count for the deflated Sharpe: 7 (the 3 v1 variants plus these 4). White's reality check runs over the same 7 daily R series.

## Backtest (same as v1)

Data 18 Dec 2025 to 17 Nov 2026, hourly decisions, entry at the decision close plus slippage, stop 3 x ATR14(1h) capped at 0.6 of the 10x liquidation distance, TP1 2R (half), stop to entry, TP2 4R, time stop 48 h, one open trade per coin, 4 h pause after an exit. Costs: 0.045% taker fee on entry and every exit, slippage 0.03% HYPE / 0.02% SOL each side, real funding while open. Results in R. Holdout from 7 Jul 2026 (last 40% of 335 days).

## Pass rule (all must hold)

For v2-EQ-30 (identical to v1, trial count 7):
1. Holdout expectancy after costs above 0 R.
2. At least 30 holdout trades.
3. Bootstrap p of the holdout mean R below 0.05.
4. Full-period total R above the 95th percentile of 500 random-direction runs on the same entry times.
5. Deflated Sharpe (7 trials) of the daily R series at least 0.95.
6. Reality check over the 7 variants, p below 0.05.

For v2-TR-30 the same six, with check 4 run on holdout trades (random direction on the holdout entry times) and check 5 on the holdout daily series, since it has no out-of-sample trades before 7 Jul.

## What goes live

- If v2-EQ-30 or v2-TR-30 passes all six checks, that variant scores the live meter (if both pass, v2-TR-30 only if its holdout expectancy is higher). Even then it is labelled a paper signal until the live scorecard agrees.
- If neither passes, **v1 stays the live score**. The v2 inputs are still read and shown on the inputs list, marked as not used in the score, and a v2 reading is published alongside as a shadow, labelled untested. No edge is claimed.
