# Meter: results

Rules: [meter-prereg.md](meter-prereg.md), written 30 Nov 2026 at 17:38 IST (UTC+5:30) and amended at 17:41 IST, both before the first backtest run at 17:43 IST. Code: `research/meter.py`. Numbers below are copied from `data/meter_backtest.json` (built 30 Nov 2026); the live reading is in `data/meter.json` and on the page.

**Verdict: the meter does not pass the preregistered rule. It stays labelled "paper / untested, not advice". No edge is claimed.**

## What could be tested

Only 7 of the 16 inputs have history. They were tested together on 15-minute candles from 18 Dec 2025 to 17 Nov 2026 (335 days), with decisions on the hour:

- Persistent traders, count (point-in-time persistent bias from the Reservoir fills)
- Verified traders, count (proxy: the whole tracked top-wallet set from the same history)
- Funding, contrarian (Hyperliquid funding history)
- Open interest flow (Ironflow OI, which stops on 31 Jul 2026, so it is missing for most of the holdout)
- Liquidation skew, contrarian (Reservoir liquidations; there is no live feed, so live readings leave it out)
- Trend 1h and trend 4h (EMA20 against EMA50, scaled by ATR)

Not testable, live only: persistent and verified size, the live herd (count and size), fresh entries, $100k+ entries, herd entry against the mark, stop clusters, named public wallets. The live meter averages more inputs than the backtest did, so the backtest says nothing about those.

Costs in every trade: 0.045% taker fee on entry and every exit, slippage 0.03% (HYPE) or 0.02% (SOL) each side, and funding while open. Results are in R, where 1R is the stop distance.

## Results

| Variant | Trades | Hit rate | Expectancy | Total | Holdout trades | Holdout expectancy | Holdout total |
|---|---|---|---|---|---|---|---|
| Threshold 30 (primary) | 264 | 40.2% | −0.022R | −5.9R | 120 | −0.057R | −6.9R |
| Threshold 20 | 385 | 40.5% | −0.016R | −6.3R | 151 | −0.073R | −11.0R |
| Threshold 40 | 138 | 44.2% | +0.109R | +15.1R | 77 | +0.129R | +9.9R |

Holdout = the last 40% of days, from 7 Jul 2026.

Pass rule for the primary variant:

| Check | Result | Verdict |
|---|---|---|
| Holdout expectancy above 0R | −0.057R | fail |
| At least 30 holdout trades | 120 | pass |
| Bootstrap p of the holdout mean below 0.05 | 0.686 | fail |
| Total above the 95th percentile of 500 random-direction runs | −5.9R against +30.9R | fail |
| Deflated Sharpe ratio (3 trials) at least 0.95 | 0.206 | fail |
| Reality check over the 3 thresholds below 0.05 | 0.41 | fail |

The threshold-40 variant came out positive, but it is one of three variants and the reality check over all three (p 0.41) says a result that good is easy to get by chance. Switching to it after seeing the numbers would be exactly the kind of picking the preregistration is there to stop, so it is not used.

## Each input alone (information only)

How often each tested input pointed the right way over the next 24 hours, when it was at least 0.1 from zero. This was not used to set weights.

| Input | Right direction, next 24h | Hours | Coverage |
|---|---|---|---|
| Persistent traders, count | 49.0% | 12,812 | 95.8% |
| Verified traders, count (proxy) | 48.7% | 12,810 | 95.8% |
| Funding, contrarian | 49.2% | 13,185 | 100% |
| Open interest flow | 50.0% | 9,217 | 67.5% |
| Liquidation skew, contrarian | 52.9% | 12,785 | 81.9% |
| Trend 1h | 47.0% | 13,805 | 100% |
| Trend 4h | 48.9% | 14,077 | 100% |

None of them is far from a coin flip.

## Live scorecard

Every BUY or SELL is logged in `data/meter_log.json` at the mark, with the plan printed at that moment, and resolved on later 15-minute candles (stop, stop at entry after TP1, TP2, or the 48-hour time stop) with the same costs. After a call closes, the next one on that coin waits 4 hours, as in the backtest. The page and the README show the running count.

## Meter v2 (30 Nov 2026)

Ten more inputs (order flow, liquidation flush, TimesFM forecast, funding z, herd scalp trigger, top-ranked traders, smart-money flow, order book depth, mark premium, liquidation map) and history for four old ones were preregistered in [`meter-v2-prereg.md`](meter-v2-prereg.md) and tested in [`meter-v2.md`](meter-v2.md). Neither v2 variant passed (equal weight: 303 trades, 38.3% hit, -0.067 R per trade, 1 of 6 checks; track-record weights: no input earned a weight, 0 trades). v1 stays the live score; the new inputs are shown next to it, not in it.
