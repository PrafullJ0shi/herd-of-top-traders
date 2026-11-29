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
