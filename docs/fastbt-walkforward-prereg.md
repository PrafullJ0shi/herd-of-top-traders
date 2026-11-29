# fastbt walk-forward: preregistration

Written and pushed **before the walk-forward was built or run**. The six-day test in `docs/fastbt-ideas.md` could not show anything (at most a dozen calls per variant). This test uses a year of public fills so that 300+ days and hundreds of calls are available. Nothing below may be changed after the first run; a code bug may be fixed, but then the run is repeated unchanged and the fix is recorded in the results document.

## Data

- Hydromancer Reservoir on Hugging Face (CC BY 4.0): daily perp fill files, 18 Nov 2025 to 17 Nov 2026 (365 days), and the 1-minute candles of the same repo, rolled up to 15-minute candles for HYPE and SOL. Hourly funding from the Hyperliquid API.
- Walk-forward: the first trading day is 18 Dec 2025 (30 full days of history), the last is 17 Nov 2026: **335 trading days**. The latest third is the last 112 of them.

## Point-in-time herd (rebuilt every day, only days t-30 to t-1 are used to decide the herd of day t)

A wallet is a member on day t when, over the 30 days before t:
1. it was active on at least 10 days;
2. fills per active day are at most 1,000, and when above 300 the edge per fill (net PnL after fees divided by fills) is at least $1 and the buy share is outside 45% to 55% (the market-maker and wash signatures of the live filter);
3. it is not a scheduled bot: no single UTC hour holds more than 70% of its fills;
4. net PnL after fees is at least $1,000;
5. at least half of its active days were green and the t-statistic of its daily net PnL (over active days) is at least 2.0.

Limit-order (maker) share is never used. The 150 members with the highest t-statistic are kept. Equity is not used (it is not in the public fills), so this is the bulk screen of `research/bulkscan_hf.py`, not the full scored model of the live herd.
Persistent subset on day t: members whose net PnL over t-7 to t-1 is positive.

## Positions and decisions

Positions of members are exact (start position plus signed size) at every 15-minute close; a voter holds at least $100 of the coin. A decision is the close of a 15-minute candle from 00:15 to 23:45 UTC; the first qualifying decision of the UTC day is the call, at most one per coin per day.

## The 12 variants (frozen), HYPE and SOL pooled

CL constant long; CS constant short; RA live rule A on this herd (funding at its 7-day extreme and herd stacked on the paying side, fade, at least 3 voters); E2 and E3 entry-copy (at least 2 or 3 distinct members opened a position from flat in the same direction within the last hour and none in the other direction; copy); E2F and E3F the same with filter F (skip when funding is at its 7-day extreme either side, or when the herd is split: at least 3 voters and P(long) between 0.40 and 0.60); PV persistent vote (at least 2 persistent voters and P(long) at least 0.60 or at most 0.40; follow); PVF the same with F; H7 (at least 5 voters and P(long) at least 0.70 or at most 0.30; follow); H7X its opposite; H7P persistent voters only (at least 3, same 0.70 and 0.30; follow).

## Trade spec and costs

The live call spec from `data/calls.json`: limit entry at the last close valid 1 hour, stop 3 ATR(1h), TP1 2R, TP2 4R, half each, breakeven after TP1, 24 hour expiry, 10x, $2 risk on $100, not compounded. Fees (0.015% maker, 0.045% taker), slippage (0.03% HYPE, 0.02% SOL) and real hourly funding charged, as in `research/fastbt.py`.

## Metrics

Filled calls, void rate, total and mean dollars, maximum drawdown, totals of each third of the period, hit rate of the called side after 1 hour, 4 hours and 24 hours with the exact binomial p and a permutation p (shuffled sides on the same decision times), Bonferroni over 12 variants x 3 horizons; and White's reality check over all 12 variants (daily dollars, both coins pooled, stationary bootstrap, 5,000 resamples, mean block 5 days).

## Pass rule (for the best variant by mean daily dollars)

All of: reality check p below 0.05; mean per filled call positive after costs; at least 30 filled calls; total result in the latest third positive. If one passes, it is added as a versioned forward paper rule (tag `WF-<variant>-v1`), graded only on calls made after that commit, and described only as "passed a walk-forward", never as profitable. If none passes: nothing is added; FHF, BBC and FZE stay frozen either way.

## Limits stated up front

Equity and the full wallet scoring are not available point-in-time, so the herd is a cruder screen than the live one. The herd is selected on realised PnL, so survivorship is controlled (selection uses only past days) but a regime change can still hit any rule. The 1-minute candles come from the same public repo, not from the candle API the live grader uses.
