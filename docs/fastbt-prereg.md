# fastbt ideas: preregistration

Written and committed **before any of these variants was run**. Nothing below was looked at on data: the only results seen so far are the ones in `docs/fastbt.md` (the live rule and the three controls, with look-ahead herds). Variants, thresholds and pass rules are fixed here; changing them after the run is not allowed, and any later change would be a new, separately named test.

## Data and windows

- Clean window only: positions and fills from **18 Nov 2026 00:00 UTC** onward (API fills, after the public fill files end). Candles and funding as in `research/fastbt.py`.
- Verified traders: herd v2 wallets (the strict filter, limit orders neutral) that traded HYPE or SOL in the public window and have post-17 Nov fills in `data/fastbt_cache/fresh.json`.
- **Ranking window** 18 Nov 00:00 to 24 Nov 00:00 UTC. **Test window** 24 Nov 00:00 UTC to the run time. Ranking never uses a day inside the test window.
- Persistent set = verified wallets whose account PnL (portfolio history, includes funding, excludes deposits) rose over the ranking window and whose return on the account value at 18 Nov is positive.
- Final holdout = calls made after this commit is pushed (from 30 Nov 2026 00:00 UTC), graded by the daily rerun. A variant is only promoted to a forward paper rule if it passes the test window **and** the holdout later keeps it positive after costs; this run can only produce candidates.

## Trade spec (unchanged)

The live call spec from `data/calls.json`: limit entry at the last close valid 1 hour, stop 3 ATR(1h), TP1 2R, TP2 4R, half each, breakeven after TP1, 24 hour expiry, 10x, $2 risk on $100, one call per coin per UTC day (the first qualifying 15-minute decision). Fees, slippage and funding as in fastbt.

## Definitions

- **Open event**: a verified wallet goes from flat (under $100 in the coin) to holding it at a 15-minute close. Direction = sign of the position.
- **Entry-copy trigger (K)**: in the trailing 60 minutes at least K distinct wallets opened in the same direction and none opened in the other direction. The call copies that direction.
- **Filter F**: skip the call when funding is at its 7-day extreme (90th or 10th percentile, either side), or when the herd is split (herd v2 voters at least 3 and P(long) between 0.40 and 0.60).
- **Persistent vote (PV)**: among persistent wallets holding the coin, at least 2 voters and P(long) at least 0.60 (long) or at most 0.40 (short); copy that side.

## The 15 variants (each pooled over HYPE and SOL)

| Tag | Rule | Idea |
|---|---|---|
| CL | constant long, first decision of each UTC day | baseline |
| CS | constant short, first decision of each UTC day | baseline |
| RA | live rule A on herd v2 (funding extreme and herd stacked, fade) | control |
| E2, E3 | entry-copy with K = 2, K = 3 (verified wallets) | 1 |
| E2F, E3F | E2, E3 with filter F | 1 + 3 |
| P1, P2 | entry-copy with at least 1 or 2 openers from the persistent set | 2 |
| P1F, P2F | P1, P2 with filter F | 2 + 3 |
| PV, PVF | persistent vote, without and with F | 2 (+3) |
| E2P, E2PF | E2 where at least one opener is persistent, without and with F | 1 + 2 (+3) |

Variants using the persistent set can fire only from 24 Nov 00:00 UTC. All 15 are scored on the test window; the entry-copy and filter variants without the persistent set are also shown on 18 Nov onward, as description only (no p-value, no selection).

## Pass rule (all must hold, for the best variant by mean daily dollars)

1. White's reality check across all 15 variants on the test window (daily dollars, both coins pooled, stationary bootstrap, 5,000 resamples, mean block 3 days): p < 0.05.
2. Mean result per filled call positive after fees, slippage and funding.
3. At least 10 filled calls in the test window.
4. Beats both constant baselines on mean per call.

If no variant passes: no new rule is added. FHF, BBC and FZE stay frozen either way. If one passes, it is added as a forward paper rule with its own version tag and is graded only on calls made after the commit; it is never described as profitable until the holdout is positive.

## Known limits, stated up front

The test window is about six days, so at most about 12 calls per variant: the reality check has very little power and a pass is unlikely even for a real edge. Failing to pass is not evidence that an idea is wrong; it is evidence that it is not shown.

## Addendum 1 (12:42 PM IST, still before any of these variants was run)

Added at Prafull's request: not trading, trading less, or just picking the right side also counts as useful. The 15 variants above stay; three selective variants are added, which makes **18** in every reality check. Nothing was looked at on data between the first preregistration and this addendum.

### (a) Selective variants (trade only on strong conviction, otherwise no trade)

| Tag | Rule |
|---|---|
| H7 | verified herd (the same wallets as E2): at least 5 voters holding the coin and P(long) at least 0.70 (long) or at most 0.30 (short); copy that side. From 24 Nov for the test, shown from 18 Nov as description |
| H7X | the opposite side of H7 (a control; it is in the reality check too) |
| H7P | persistent set only: at least 3 voters and P(long) at least 0.70 or at most 0.30; copy that side; from 24 Nov |

E3 (three or more openers in the same direction) and E3F were already selective by construction.

### (b) Direction accuracy

For every variant, each signal (the first qualifying decision of the day per coin; fill is not needed for this metric) is scored as a hit if the coin's close at decision time plus 1 hour, 4 hours and 24 hours is on the called side of the decision close. Signals whose horizon is not yet in the candle data are left out of that horizon. Reported pooled over HYPE and SOL, in the test window:

- hit rate against 50%, and against the constant-long and constant-short hit rates at the very same decision times (the larger of the two is the baseline to beat);
- p-values: exact one-sided binomial against 50%, and a permutation p (5,000 random side assignments on the same decision times) against the same-time constant baselines' null;
- family-wise correction: Bonferroni over 18 variants x 3 horizons = 54 tests.

A variant counts as "right side shown" only if the corrected permutation p is below 0.05 and its hit rate beats both constant-side hit rates at the same times.

### (c) Losses avoided and drawdown

For each variant: total net dollars, maximum drawdown of the cumulative daily result in dollars, and, against the "trade every day" baselines CL and CS: the dollars lost by CL and CS on the days the variant stayed out (losses avoided), the dollars they would have won on those days (wins missed), and the net difference to the baseline. Days without a call are zero.

**"Decent" rule (capital preservation, labelled as such and never as an edge):** total net after costs at least $0 in the test window, maximum drawdown smaller than both CL and CS, and at least 5 filled calls (so that doing nothing does not count). Meeting it adds no paper rule on its own; only the original pass rule (reality check p below 0.05 over all 18, positive mean after costs, at least 10 filled calls, beats both baselines) can do that.

### Wiring fastscan into fastbt

`research.fastbt` already reads the herds from `data/universe/fastscan.sqlite` on every run, so a wallet that fastscan verifies enters v2 and the expanded herd at the next run: its positions are rebuilt from the public fill files and, for the clean window, its API fills are fetched (resumable). The run records which members are new since the previous run. `fastscan run` starts a background fastbt refresh when 25 or more verified wallets have been added since the last one. A new member joins the *future* runs of every variant; the persistence ranking of 18 to 23 Nov is computed for it at that time from its own history, never from the test window.
