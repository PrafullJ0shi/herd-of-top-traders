# How the winners trade

A study of the verified real traders in the census: what their fills look like, which entry conditions repeat across several of them, and whether those conditions become a rule that makes money. Public data only.

## Method

1. **Fills.** `research/winners/fetch.py` pulls up to 10,000 recent fills per real trader (`userFillsByTime`). Raw files stay local.
2. **Round trips.** `research/winners/episodes.py` rebuilds flat-to-flat episodes per coin from `startPosition`, size and side: entry and exit price, hold time, number of opening and closing fills, maker share (`crossed = false`), and realised profit.
3. **Entry context.** `research/winners/features.py` computes 13 binary conditions at each entry on HYPE, SOL, BTC and ETH (1h candles, 4h EMA200, hourly funding), using only bars closed before the entry. The baseline is every other hour on the same coin and side over the same weeks. The gap is bootstrapped over traders, so one busy trader cannot carry a result.
4. **Rules.** Conditions that repeat are written as three fixed rules and tested by `research/winners/clone_backtest.py` on 4h bars.

## What the fills show

| Measure | Value |
| --- | --- |
| Traders with at least 8 round trips | 14 (1,686 round trips) |
| Median hold, median trader | 30 hours |
| Under 1 hour / 1 to 24 hours / 1 day or more | 24% / 36% / 40% |
| Win rate, pooled | 39% (average win 6.0%, average loss 4.2%) |
| Opening volume placed as resting orders, median trader | 4% |
| Trades built in several fills / closed in several fills | 49% / 41% |
| Entries in the 13:00 to 21:00 UTC window, scheduled trader excluded | 50% (33% expected) |

One trader enters 100% of its 381 round trips in the 00:00 UTC hour. That looks scheduled, and it is flagged for review rather than counted as a time-of-day habit.

## Conditions that repeat

![Entry conditions of the winners against all hours](winners-lift.svg)

Three of thirteen conditions have an interval that excludes zero, a fourth leans the same way, and the check is not corrected for thirteen looks, so treat them as hypotheses:

* price more than 1 ATR from the 1h EMA20 (54% of entries against 41%; 9 of 10 traders above baseline)
* after a 24h move of 2% or more against the trade (28% against 19%; 8 of 10)
* funding more than one standard deviation against the trade (14% against 9%; 7 of 10)
* US session (46% against 33%; 7 of 10; the interval includes zero)

Sweep-and-reclaim, prior-day-range location, EMA stack and trend agreement do not separate their entries from random hours.

## Rules and result

All rules fade a stretch (long below the 4h EMA20, short above). Entry is a post-only limit 0.15 ATR inside the open that rests for one bar; unfilled means no trade. Stop 1.5 ATR, target the EMA20 (maker), time stop 24 hours. One trade per UTC day per asset. $100 at 10x, maker 0.015%, taker 0.045% plus slippage, funding included. Parameters were fixed before testing.

* **A flush fade:** stretch of 1 ATR and a 24h move of 3% against the trade.
* **B crowd fade:** stretch of 1 ATR and funding z below -1 against the trade.
* **C stretch fade:** stretch of 1.5 ATR.

The fills cover only August to November 2026, so the 705 days before 2026-08-01 are out of sample for the rules. See `research/winners/clone_backtest.json` for every cell.

The result: all six HYPE and SOL cells lose money out of sample, reality-check p 0.98, deflated Sharpe probability 0.02. Inside the study window four cells are positive, which is the period the conditions were read from and proves nothing. **No rule passes, none is frozen into the forward test, and no edge is claimed.**

## Limits

* 14 traders, two of them 60% of the round trips. The winners do not trade HYPE and SOL much (HYPE 116 and SOL 49 round trips).
* Fills are capped at 10,000 and 120 days; realised profit excludes unrealised positions.
* Candle features are hourly. A trader reacting to a 1-minute sweep is invisible at this resolution.
* The simulator assumes a resting order fills when price trades through it. That favours the rules, and they still lose.
