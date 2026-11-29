# fastbt ideas: results

Test of the ideas in [fastbt-prereg.md](fastbt-prereg.md), run once, after the preregistration and its addendum were pushed (commits `c76f087` and `c14a520`). Code: `research/fastbt_ideas.py`. Nothing was changed after seeing the result. Run time of the whole set: about 4 seconds on cached data.

## Setup

Clean window only: fills from the API after 17 Nov. 176 verified wallets (herd v2 with post-17 Nov fills); 105 of them were up on 18 to 23 Nov and form the persistent set (account PnL from the portfolio history, ranked before the test window). Test window 24 Nov 00:00 UTC to 29 Nov 07:15 UTC (about 12:45 PM IST), six days. 18 variants, HYPE and SOL pooled, the live call spec ($2 risk on $100, limit entry, 3 ATR stop, 2R and 4R, breakeven, 24 hour expiry), costs and funding charged.

## Results (test window, after costs)

Total and drawdown are dollars on the $100 account. The direction columns are the hit rate of the called side after 1, 4 and 24 hours. The last column is what "constant long every day" lost on the days the variant stayed out, and what it would have won.

| Variant | Filled / signals | Total | Per call | Max drawdown | Side 1h | Side 4h | Side 24h | CL lost / won on days out |
|---|---|---|---|---|---|---|---|---|
| CL | 10/10 | -8.49 | -0.85 | 9.96 | 67% of 12 | 50% of 12 | 60% of 10 | 0.00 / 0.00 |
| CS | 9/10 | +0.93 | +0.10 | 6.67 | 33% of 12 | 50% of 12 | 40% of 10 | 2.06 / 0.00 |
| RA | 7/7 | -3.55 | -0.51 | 4.11 | 50% of 8 | 25% of 8 | 57% of 7 | 3.24 / 0.80 |
| E2 | 8/8 | +3.32 | +0.41 | 7.04 | 75% of 8 | 88% of 8 | 62% of 8 | 1.17 / 0.80 |
| E3 | 3/3 | -0.80 | -0.27 | 2.07 | 33% of 3 | 67% of 3 | 33% of 3 | 8.16 / 1.12 |
| E2F | 1/1 | -2.06 | -2.06 | 2.06 | 100% of 1 | 0% of 1 | 0% of 1 | 12.29 / 3.47 |
| E3F | 0/0 | +0.00 |  | 0.00 | - | - | - | 12.29 / 3.80 |
| P1 | 10/10 | -8.26 | -0.83 | 8.57 | 70% of 10 | 50% of 10 | 50% of 10 | 0.00 / 0.00 |
| P2 | 3/3 | -2.32 | -0.78 | 2.96 | 33% of 3 | 33% of 3 | 33% of 3 | 6.11 / 3.80 |
| P1F | 4/4 | -1.18 | -0.29 | 4.12 | 75% of 4 | 50% of 4 | 50% of 4 | 7.04 / 3.47 |
| P2F | 1/1 | -0.90 | -0.90 | 0.90 | 100% of 1 | 100% of 1 | 0% of 1 | 10.26 / 3.80 |
| PV | 8/8 | +5.67 | +0.71 | 2.36 | 40% of 10 | 50% of 10 | 62% of 8 | 4.14 / 0.00 |
| PVF | 5/5 | -1.91 | -0.38 | 4.48 | 33% of 6 | 50% of 6 | 40% of 5 | 7.04 / 2.68 |
| E2P | 5/5 | -9.10 | -1.82 | 9.10 | 80% of 5 | 60% of 5 | 20% of 5 | 7.31 / 0.80 |
| E2PF | 1/1 | -2.06 | -2.06 | 2.06 | 100% of 1 | 0% of 1 | 0% of 1 | 12.29 / 3.47 |
| H7 | 5/5 | -1.16 | -0.23 | 3.72 | 33% of 6 | 50% of 6 | 40% of 5 | 7.04 / 2.68 |
| H7X | 5/5 | -4.12 | -0.82 | 4.12 | 67% of 6 | 50% of 6 | 60% of 5 | 7.04 / 2.68 |
| H7P | 5/5 | -1.16 | -0.23 | 3.72 | 33% of 6 | 50% of 6 | 40% of 5 | 7.04 / 2.68 |

Reality check over all 18 variants (White, daily dollars, 5,000 stationary-bootstrap resamples): **p = 0.47** (best variant PV, mean +$0.95 a day, 6 days).

## Verdict

- **Pass rule (p < 0.05, positive after costs, at least 10 filled calls, beats both baselines): nobody passes.** PV (the persistent herd, at least 2 voters and 60% or more on one side) is the best variant: +$5.67 on 8 filled calls, 62% winners, but p = 0.47 and only 8 calls. **No new forward paper rule is added.** FHF, BBC and FZE stay frozen.
- **Right side shown (corrected permutation p below 0.05, beats both constant sides): none.** The best hit rates (E2 at 4h: 7 of 8) rest on 8 signals; the corrected p is far above 0.05. PV earns through the 2R and 4R payoff, not by picking the side: its hit rate is 40% at 1h, 50% at 4h and 62% at 24h on 6 to 10 signals.
- **"Decent" (capital preservation: total at least $0, smaller drawdown than both baselines, at least 5 filled calls):** only PV. This describes six days; it is not an edge.
- Entry-copy (E2, E3) and the filters (F) mostly cut the number of calls: E3 gave 3, E2F gave 1, E3F none. No conclusion is possible from so few.
- The constant baselines show the regime: constant long lost $8.49 and constant short made $0.93 over the six days.
- The persistence ranking is not shown to help: P1 and P2 lost money. PV, which also uses the persistent set, is the one positive variant.

## What this does and does not say

Six days and a dozen calls per variant cannot confirm or kill an idea; the reality check has almost no power. What was done honestly: variants fixed first, ranking before test, costs and funding in, baselines, a family-wise correction. What it found: no demonstrated profit. Nothing here is graded profit; the only graded record remains `data/grades.json`.

## Final holdout

From 30 Nov 00:00 UTC every daily rerun (`scripts/box_loop.sh` calls `fastbt --refresh`, `fastbt_ideas --fetch` and `fastbt_ideas`) fills a `HOLDOUT` entry per variant in `data/fastbt_ideas.json` and on the Backtest tab. A variant becomes a candidate forward paper rule only if it passes the pass rule on the test window and stays positive after costs on the holdout with at least 10 filled calls. Today none is a candidate.

## New members

`fastscan run` starts a background refresh (`fastbt --refresh`, `fastbt_ideas --fetch`, `fastbt_ideas`) when 25 or more wallets are newly verified; `fastbt_ideas.json` records `new_members_since_last_run`. Each new member enters v2, gets its API fills fetched, and its persistence rank from its own 18 to 23 Nov record.
