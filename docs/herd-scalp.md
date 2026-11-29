# Herd scalp: result of the preregistered backtest (29 Nov 2026)

Rules, variants and the pass rule: `docs/herd-scalp-prereg.md` (commit 0f100e2, written before any simulation). Code: `research/scalp.py`. Data: `data/scalp_wf.json`. Paper and untested, not financial advice.

## Verdict
No variant passes. Nothing is added as a rule; the live setups stay labelled untested.

## Numbers (335 days, 18 Dec 2025 to 17 Nov 2026, HYPE + SOL pooled, after fees, slippage and real funding)
| Variant | Filled | Win rate | Mean per trade | Total | Thirds (first, middle, last) | Max drawdown |
|---|---|---|---|---|---|---|
| SP-A EMA pullback | 193 | 38.3% | -$0.45 | -$86.58 | -0.22, -18.70, -67.66 | $93.34 |
| SP-B structure break | 214 | 39.7% | -$0.11 | -$22.54 | -0.93, -13.63, -7.98 | $40.35 |
| SP-C wick sweep | 315 | 37.8% | -$0.43 | -$134.52 | -13.01, -55.09, -66.42 | $139.88 |

- White's reality check over the 3 variants: p = 0.9514 (best variant SP-B, mean -$0.067 per day).
- Random-direction control (same bias-on bars, coin-flip direction, 200 runs): the variants beat 81%, 83.5% and 85% of control runs, but every total is negative, so none beats the 95th percentile and none is positive.
- Costs matter at this timeframe: fees plus slippage were $59 (SP-A), $46 (SP-B) and $105 (SP-C) over the run, against stops of roughly 0.3% to 1% of price.

## Limits that matter more than the verdict
- The point-in-time persistent herd (net PnL over the previous 7 days above zero) was long-biased almost all the time: HYPE had a long bias on 52.9% of bars and a short bias on 0.0%; SOL 31.4% long and 1.0% short. Short-side behaviour such as today's SOL lean is essentially untested here. The backtest is therefore a test of "long bias plus a 15 minute pullback entry" in a year that mostly fell.
- The live persistent set (wallets up over 18 to 23 Nov) is a different, cruder definition than the point-in-time one.
- Not tested for lack of history: 5 minute triggers, VWAP (no volume in candles rebuilt from fills), the cluster's visible stops/TPs and its average entry.
- The simulator checks stop first when a bar touches both levels, fills a limit only if a later bar trades through it, and takes TP1 only after the entry bar. Same-bar order is unknown at 15 minutes, so results are approximate.
- Reading the table: rule 5 (random-direction control) compares totals, not mean per trade. Both are negative here.

## Forward
`research/signals_now.py` runs `live_setups()` every 12 minutes and writes `setups`, `setups_status`, `scalp_scorecard` and `scalp_backtest` into `data/signals_now.json`. Triggered setups are appended once to `data/scalp_log.json` and scored once their 4 hour window has passed. Forward evaluation: 28 Feb 2027 or 60 filled trades, whichever is later.
