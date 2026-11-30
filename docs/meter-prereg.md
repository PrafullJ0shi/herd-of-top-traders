# Meter: preregistration

Written 30 Nov 2026, 17:38 IST (UTC+5:30), before any meter backtest was run (git commit ffc35f3). Nothing below was tuned on the test data. If a rule here changes later, the change gets a new dated section and the old result stays published.

## What the meter is

One reading per coin (HYPE, SOL) on a scale from -100 (all inputs say short) to +100 (all inputs say long). It is rebuilt every signals cycle (about every 12 minutes) by `research/meter.py`.

## Inputs

Every input is a number from -1 to +1. Plus means it points long, minus means it points short. An input with no data this cycle is left out (it does not count as zero).

| # | Input | Formula | History for a backtest? |
|---|---|---|---|
| 1 | Persistent traders, count | 2 x p_long - 1 among holders, only with 3+ holders | Yes (point-in-time persistent bias per 15 min bar, Dec 2025 to Nov 2026) |
| 2 | Persistent traders, size | net USD / (long USD + short USD), only with $50k+ gross | No, live only |
| 3 | Verified traders, count | 2 x p_long - 1, 3+ holders | Proxy only: the backtest uses the whole tracked top-wallet set from the same history |
| 4 | Verified traders, size | net USD / gross USD, $50k+ gross | No, live only |
| 5 | Live herd, count | 2 x p_long - 1, 3+ holders | No, live only |
| 6 | Live herd, size | net USD / gross USD, $50k+ gross | No, live only |
| 7 | Fresh entries, last 60 min | sum(side x USD) / sum(USD) over fresh verified and persistent entries | No, live only |
| 8 | Large entries ($100k+), last 60 min | same formula, entries of $100k or more only | No, live only |
| 9 | Herd entry vs mark | side of the leaning group x clip(open PnL % / 10%, -1, 1): a herd in profit is followed, a herd under water is faded | No, live only (only when a group leans and its average entry is read) |
| 10 | Stop cluster | if the leaning group's median stop is within 2 ATR(1h) of the mark: -side x (1 - distance / 2 ATR); otherwise 0 | No, live only |
| 11 | Funding (contrarian) | -(2 x pct - 1), pct = percentile of the latest hourly funding among the previous 168 records | Yes |
| 12 | Open interest flow | sign(24h price return) x clip(24h OI change / 5%, -1, 1): rising OI confirms the move, falling OI goes against it | Yes, until 31 Jul 2026 (Ironflow OI); live from our own OI snapshots |
| 13 | Liquidation skew (contrarian) | (long liquidations - short liquidations) / total over the last 24h, only with $100k+ total | Yes, Reservoir liquidations; no live feed, so live readings leave it out |
| 14 | Trend 1h | clip((EMA20 - EMA50) / ATR14 / 2, -1, 1) on 1h closes | Yes |
| 15 | Trend 4h | same on 4h closes | Yes |
| 16 | Named public wallets | net USD / gross USD of open positions of wallets of kind "person" in data/public_wallets.json (firms and market makers left out, since their positions are often hedges), $10k+ gross | No, live only |

## Combining

- Equal weights. Score = 100 x mean of the inputs that have data.
- Volatility regime: if ATR14(1h) / price is above its 80th percentile over the last 30 days, the score is multiplied by 0.75.
- BUY at +30 or more, SELL at -30 or less, NEUTRAL in between.

## Trade plan (only when BUY or SELL)

Entry at the mark. Stop 3 x ATR14(1h), capped at 0.6 of the liquidation distance at 10x (3.0% for HYPE, 4.5% for SOL), the same cap as the live call spec. TP1 at 2R, TP2 at 4R. Take half at TP1, then move the stop to entry. Time stop 48 hours.

## Backtest

- Data: 15 min candles and funding, 18 Dec 2025 to 17 Nov 2026 (`data/wf`). Inputs 1, 3, 11, 12, 13, 14, 15 and the regime multiplier. Inputs 2, 4 to 10 and 16 have no history and cannot be tested.
- Decisions on the hour. Entry at the close of the decision bar plus slippage. One open trade per coin; no new entry for 4 hours after an exit.
- Costs: 0.045% taker fee on entry and every exit, slippage 0.03% (HYPE) / 0.02% (SOL) each side, and funding paid or received while open. Results in R (1R = the stop distance).
- Primary variant: threshold 30. Two sensitivity variants, fixed now: thresholds 20 and 40. These three are the only variants run (trial count 3 for the deflated Sharpe and the reality check).
- Holdout: the last 40% of days (from 7 Jul 2026). The first 60% is shown for reference only.

## Pass rule (primary variant, all must hold)

1. Holdout expectancy after costs above 0 R.
2. At least 30 holdout trades.
3. Bootstrap p-value of the holdout mean R below 0.05.
4. Full-period total R above the 95th percentile of 500 random-direction runs on the same entry times.
5. Deflated Sharpe ratio (3 trials) of the daily R series at least 0.95.
6. White's reality check over the 3 variants, p below 0.05.

If any fails, the meter stays labelled "paper / untested, not advice" and no edge is claimed. A live scorecard logs every BUY or SELL call and resolves it on later candles (TP1, TP2, stop or time) with the same costs.

## Amendment, 30 Nov 2026, 17:41 IST, before any test ran (git commit 6ee002a)

Two fixes to the first version. The stop cap was 9%, which is outside the HYPE liquidation distance at 10x (about 5%), so it is now 0.6 of the liquidation distance, as in the live call spec. The holdout start date was miscounted; the last 40% of 335 days starts on 7 Jul 2026. No numbers had been computed when these were changed.
