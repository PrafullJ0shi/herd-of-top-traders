# Edge v3: results (30 Nov 2026)

Preregistration: [`edge-v3-prereg.md`](edge-v3-prereg.md), commit 905a13e (30 Nov 2026, 18:50 IST), before any code. Dev run and holdout picks locked in commit b6267bd (18:56 IST) before the holdout was run. Holdout run once at 18:57 IST. Code: `research/edge_v3/`. Data: `data/edge_v3_picks.json`, `data/edge_v3.json`, `data/own_calls_grade.json`. Paper and untested, not financial advice.

## Verdict

**No edge.** One of 35 variants qualified on dev (H1-R2-X, fade the herd after a liquidation flush). On holdout it lost: 44 trades, 18.2% hit, -0.589R per trade, -25.9R total, bootstrap p 0.998, deflated Sharpe about 0. Nothing is added; meter v1 stays as it is. No dev variant survives Benjamini-Hochberg at q = 0.10 either.

## Holdout (1 Aug to 17 Nov 2026, run once)

| Variant | Trades | Hit | Mean R | Total R | p (one-sided) | DSR | Halves (R) | Pass |
|---|---|---|---|---|---|---|---|---|
| H1-R2-X | 44 (HYPE 22, SOL 22) | 18.2% | -0.589 | -25.9 | 0.998 | 0.00 | -8.9 / -17.0 | **fail** |

On dev the same rule made +0.382R on 35 trades, but by coin it was HYPE -0.063R (25 trades) and SOL +1.49R (10 trades): a 10-trade result carried the pick, which is the pattern a holdout is there to catch.

## Dev (18 Dec 2025 to 31 Jul 2026), all variants, after fees, slippage and funding

Trade engine for every entry: next-bar taker entry, stop 1.5 x ATR(14, 1h), TP1 2R half off, stop to entry, runner TP2 4R, 48h time stop (H3-MX: exit when the wallet exits; H5: exits as named). p = one-sided stationary bootstrap of daily R. Pick rule: >= 30 trades, mean R > 0, p < 0.10.

| Variant | Trades | Hit | Mean R | p | |
|---|---|---|---|---|---|
| H1-R1-F | 220 | 30.9% | -0.181 | 0.942 |  |
| H1-R1-X | 184 | 37.0% | +0.085 | 0.242 |  |
| H1-R2-F | 49 | 26.5% | -0.294 | 0.872 |  |
| H1-R2-X | 35 | 45.7% | +0.382 | 0.091 | picked |
| H1-R3-F | 100 | 37.0% | +0.038 | 0.413 |  |
| H1-R3-X | 106 | 32.1% | -0.062 | 0.664 |  |
| H1-R4-F | 53 | 43.4% | +0.296 | 0.125 |  |
| H1-R4-X | 62 | 29.0% | -0.176 | 0.796 |  |
| H1-R5-F | 186 | 29.6% | -0.192 | 0.951 |  |
| H1-R5-X | 156 | 39.1% | +0.118 | 0.184 |  |
| H2-all-F | 608 | 35.2% | -0.037 | 0.751 |  |
| H2-all-X | 667 | 31.9% | -0.144 | 0.991 |  |
| H2-prof-F | 557 | 35.4% | -0.050 | 0.798 |  |
| H2-prof-X | 568 | 36.3% | -0.011 | 0.561 |  |
| H2-herd-F | 90 | 33.3% | -0.094 | 0.709 |  |
| H2-herd-X | 93 | 39.8% | +0.209 | 0.128 |  |
| H2-pers-F | 87 | 34.5% | -0.061 | 0.636 |  |
| H2-pers-X | 91 | 36.3% | +0.144 | 0.216 |  |
| H3-S2-PX | 398 | 33.7% | -0.071 | 0.815 |  |
| H3-S2-MX | 589 | 37.0% | -0.061 | 0.881 |  |
| H3-S2M-PX | 178 | 37.6% | +0.061 | 0.285 |  |
| H3-S2M-MX | 243 | 35.8% | -0.165 | 0.993 |  |
| H4-Z2 | 239 | 36.4% | -0.002 | 0.496 |  |
| H4-Z3 | 136 | 37.5% | -0.002 | 0.483 |  |
| H4-LVL | 309 | 31.1% | -0.170 | 0.946 |  |
| H6-HYPE | 64 | 34.4% | -0.051 | 0.601 |  |
| H6-SOL | 62 | 37.1% | +0.082 | 0.357 |  |
| H5-0.75-PX | 422 | n/a | -0.179 | 0.990 |  |
| H5-0.75-TP2 | 438 | n/a | -0.189 | 1.000 |  |
| H5-0.75-TP4 | 413 | n/a | -0.174 | 0.955 |  |
| H5-1.5-PX | 318 | n/a | -0.074 | 0.855 |  |
| H5-1.5-TP2 | 364 | n/a | -0.090 | 0.910 |  |
| H5-1.5-TP4 | 308 | n/a | -0.077 | 0.815 |  |
| H5-3.0-PX | 228 | n/a | -0.032 | 0.660 |  |
| H5-3.0-TP2 | 242 | n/a | -0.046 | 0.720 |  |
| H5-3.0-TP4 | 228 | n/a | -0.024 | 0.610 |  |
H1 regimes: R1 funding extreme, R2 liquidation flush, R3 low volatility, R4 weekend, R5 session open; F = follow the herd, X = fade it. H2 cohorts: all wallets, profitable (30-day net >= $10k), herd members, persistent members. H3: S2 = t >= 2, S2M = t >= 2 and mean >= 0.30%; PX = Prafull exit, MX = exit with the wallet. H6-HYPE is outside the family (reported only).

## What each idea showed

- **Conditioning (H1).** Best looking pockets on dev were fading the herd after liquidation flushes (+0.38R, 35 trades) and following it on weekends (+0.30R, 53 trades, p 0.125). The flush fade broke on holdout. Regimes cut the sample to tens of trades, which is exactly where luck looks like edge.
- **Big wallets opening $100k+ (H2).** 21,743 dev events. Mean signed move after costs (round trip 0.15% HYPE / 0.13% SOL):

| Cohort | Dev 1h | Dev 4h | Dev 24h | Holdout 1h | Holdout 4h | Holdout 24h |
|---|---|---|---|---|---|---|
| All wallets | -0.13% (n 21,743) | -0.14% | -0.13% | -0.11% (n 10,146) | -0.05% | +0.07% |
| Profitable wallets | -0.12% (5,438) | -0.13% | -0.11% | -0.15% (2,864) | -0.18% | -0.04% |
| Herd members | -0.23% (123) | -0.31% | -0.94% | -0.34% (36) | +0.30% | +0.54% |
| Persistent members | -0.21% (119) | -0.26% | -0.95% | -0.33% (34) | +0.38% | +0.71% |

  Before costs the moves are about zero, so following a big opening just pays the spread. Herd-member openings were wrong by ~0.9% over 24h on dev and right by ~0.5% on holdout: the sign flips, so there is nothing to copy or fade.
- **Per-wallet coin skill (H3).** Wallets with their own proven record on a coin (t >= 2 over 90 days) did not keep it: -0.07R (S2), +0.06R (S2M, p 0.29). Following their exits made it worse (-0.06R and -0.17R): their exits come after the move.
- **Fading losers (H4).** Flat (-0.002R at |z| >= 2 and 3) and the position-level version lost (-0.17R). The losing 75% are not a reliable contrarian signal at this horizon.
- **Exit design (H5).** With random entries every exit loses, and the loss is the cost drag: tight 0.75 ATR stops cost about 0.18R per trade, 1.5 ATR about 0.07R, 3 ATR about 0.03R. **Small SL / big TP does not create edge by itself; with tight stops it makes costs a bigger share of 1R.** The exit only multiplies an entry edge if one exists.
- **SOL 4h EMA fade (H6).** +0.082R on 62 dev trades, p 0.36: the flagged lead does not confirm. HYPE -0.05R.

## Fixes and deviations (recorded as the prereg requires)

1. H5's "daily Sharpe" was first the Sharpe of the 200-run average series (far less noisy than a single strategy), which inflated the trial-Sharpe variance used by DSR (0.063). Fixed to the mean of the per-run Sharpes (variance 0.0051), dev re-run unchanged. Picks were the same before and after (they do not use it).
2. H6-HYPE was included in the BH and DSR trial count, so N = 36, not 35. Makes the tests slightly stricter; no effect on the verdict.
3. The `built` time labels in the JSON files were written as IST but were UTC (box clock); relabelled. Numbers unchanged.

## Our own calls (track record, no verdict until 30 graded calls)

`python -m research.edge_v3.own_calls` grades every chat signal and every logged call from 5-minute Hyperliquid candles, before and after costs (taker 0.045% per side, slippage, real funding). As of 30 Nov 2026, 18:57 IST:

| Signal | Sent | Result | PX counterfactual (stop 1.5 ATR, not traded) |
|---|---|---|---|
| SOL short 70.959 (persistent herd 13 of 15 short) | 29 Nov, 13:08 IST | closed 69.976 at 14:21 IST: +1.39% gross, about +1.26% after costs | TP1 then breakeven: +0.87R net |
| HYPE short 67.654 | 30 Nov, 09:16 IST | closed 65.365 at 17:58 IST: +3.38% gross, about +3.23% after costs | still open, marked +1.40R net |
| SOL meter SELL 71.259, stop 73.469, TP1 66.839, TP2 62.418 | 30 Nov, 18:20 IST | open, marked -0.04R net | (has its own stop) |
| 2 live limit calls (28 and 29 Nov) | | void, limit not reached | |
| 6 automatic scalp setups (29 to 30 Nov) | | all stopped: -6.0R gross, -7.5R after costs | |

The two chat trades made money, and the scalp setups lost all six. Five graded outcomes cannot tell skill from luck; the scorecard keeps running, and the first verdict comes at 30 graded calls.

## Points we were missing (what this run taught)

1. **Costs are the enemy of small stops.** At 1.5 ATR(1h), costs are about 0.07R per trade; at 0.75 ATR about 0.18R. Any entry needs a raw hit-rate edge bigger than that before the exit structure helps.
2. **Splitting into regimes multiplies variants and shrinks samples.** Every pocket that looked good on dev had fewer than 60 trades and was carried by one coin.
3. **Hyperliquid wallet flow (herd, big openings, skilled wallets, losers) has no stable sign after costs** on 15-minute to 24-hour horizons over this year, with point-in-time selection.
4. **The live track record is now the only test left that can pass**, because every historical idea we can build from public fills has been used. That is why the own-calls grader exists.
