# fastbt

A small, fast, vectorised backtest of the live call. It replays the exact spec in `data/calls.json` on HYPE and SOL, under three herd definitions, and reports in-sample, out-of-sample and fresh results apart, with a reality check over every variant tried.

![How fastbt replays the live call](fastbt-flow.svg)

## Run

```
python -m research.fastbt                                   # all coins, herds and segments; writes data/fastbt.json and site/data/fastbt.json
python -m research.fastbt --coin HYPE --herd v2 --from 2026-10-21 --to 2026-11-17
python -m research.fastbt --refresh                         # first: new candles and funding, fills after the public files, then the run
python -m research.fastbt --check                           # replay the same signals through research/v2/sim.py and compare
```

Options: `--coin HYPE|SOL|all`, `--herd v1|v2|expanded|all`, `--from` and `--to` (UTC dates), `--split` (date that separates in-sample from out-of-sample). A full run takes **3 seconds** on cached data (position cache, candles, funding). `--refresh` adds the API calls for new candles and the post-17 Nov fills. `scripts/box_loop.sh` runs `--refresh` once per UTC day, then commits `data/fastbt.json` and the copy the Backtest tab reads (`site/data/fastbt.json`).

## What it replays

The call spec from `data/calls.json`: one limit entry at the last close, valid for 1 hour (4 candles of 15 minutes); stop 3 ATR(1h) away, capped at 60% of the liquidation distance; TP1 at 2R and TP2 at 4R with half the position each; stop to breakeven after TP1; 24 hour expiry (the rest leaves at the open after 97 candles); 10x isolated; $2 risk on a $100 account; at most one call per coin per UTC day. Not compounded.

Costs: maker fee 0.015% on the entry and take-profits, taker fee 0.045% on stop and time exits, slippage 0.03% (HYPE) and 0.02% (SOL) on stop and time exits, and the real hourly funding over the holding time. A call that is not filled inside its hour is **void** and not graded. Inside a candle the order is worst case first: liquidation, stop, then take-profits.

The simulator loops over the 97 candles of a call and is vectorised over all calls at once. `--check` replays 600 random signals through the loop-based reference simulator (`research/v2/sim.py`): the largest difference is $0.00000000.

## The herd vote

Positions of each wallet are rebuilt at every 15-minute close from public fills: position after a fill = start position plus the signed size. Until 17 Nov the fills come from the public Hugging Face files (CC BY 4.0, `docs/bulkscan.md`); after that from the API (`userFillsByTime`) for the wallets of herd v2 that traded HYPE or SOL in the public window. Voters are wallets holding at least $100 of the coin; at least 3 voters are needed (the live minimum); every voter counts once (the live herd weights by trader quality, this does not). Funding is at an extreme when the latest hourly record is at or above the 90th percentile of the 168 before it and positive (longs pay), or at or below the 10th and negative. Rule A fires when the herd leans to the paying side; the call fades it. The first qualifying decision of the day is the call.

| Herd | Definition | Wallets now |
|---|---|---|
| v1 | the strict filter with the old maker-share reject (more than 50% resting orders) | 176 |
| v2 | the strict filter, limit orders neutral (the herd live since 12:10 PM IST on 29 Nov 2026) | 321 |
| expanded | v2 plus the probable tier (test only, not live) | 944 |

v1 and v2 are the same two rules applied to today's universe, so the sizes are larger than the 44 and 123 that were live on 29 Nov; the exact original lists were not saved.

Controls in the same reality check: `fund_only` (the funding half of the rule alone), `herd_follow` and `herd_fade` (the herd side at 60% or more, no funding). On SOL the herd is short almost every day, so these two reduce to "short SOL at the start of each day": they measure the price drift, not the herd.

## Segments and the reality check

Decisions are split by time: in-sample (IS) 21 Oct to 3 Nov, out-of-sample (OOS) 4 to 17 Nov, and FRESH from 18 Nov (positions from the API). **The herd members were chosen with the whole 19 Oct to 17 Nov window in view, so IS and OOS both carry selection look-ahead.** Only FRESH is clean, and it is short.

The reality check is White's test with a stationary bootstrap (5,000 resamples, mean block 3 days) on the daily dollar result of all 20 variants (6 live, 2 funding-only, 12 herd-only). H0: no variant has a positive mean. The p-value is the share of resamples whose best variant beats the observed best.

## Result of the run (29 Nov 2026, 12:34 PM IST)

Live rule (fills out of signals; average dollars per filled call on $100, after costs):

| Coin | Herd | IS | OOS | FRESH |
|---|---|---|---|---|
| HYPE | v1 | 12/12, -0.72 | 8/8, -1.05 | 8/8, -0.86 |
| HYPE | v2 | 12/12, -0.65 | 9/9, -0.15 | 7/8, -0.68 |
| HYPE | expanded | 8/8, -0.92 | 9/9, +0.28 | 7/8, -0.68 |
| SOL | all three | 6/6, -1.33 | 11/12, -0.17 | 7/7, -0.47 |

Void (no-fill) rate over all 476 signals tried: 4.4%. Fees, slippage and funding cost about $0.04 to $0.07 per filled call at this size (the gross total of every cell is in `data/fastbt.json`), so costs are not what sinks the live rule.

Reality check across the 20 variants: IS p = 0.10, **OOS p = 0.25**, FRESH p = 0.11. The best variants (SOL `herd_follow`, in IS and OOS) are the price drift on a falling coin, not a herd edge, and they do not survive the check.

**Verdict: no edge shown.** The live rule has a negative average on both coins in every segment except HYPE expanded OOS (+0.28 on 9 calls, t = 0.3). With 6 to 14 calls per cell, a result is only noise-level evidence either way. This tool neither supports nor refutes the forward test; it says the claim "the herd plus funding makes money" has not passed.

## Cross-check with the live call

The live call of 28 Nov 2026 (HYPE LONG, 11 voters, herd 47% long) matches the direction fastbt gives for that day (a long, herd 37 to 42% long, 35 to 66 voters). The time differs (live 23:46 IST, fastbt first fires at 00:15 UTC) because the live herd is the wallets of the current leaderboard cohort that hold the coin, weighted by quality, and the sweep runs hourly.

## Limits

- 6 to 14 calls per cell. No cell can carry a verdict alone.
- Look-ahead in herd membership (see above). FRESH is clean but covers 11 days, and its herd positions exist for v2 wallets only (`expanded` equals v2 there).
- Wallets that held a coin without trading it in the public window do not vote; the live herd would count them.
- One market regime (a falling HYPE and SOL over the window).
