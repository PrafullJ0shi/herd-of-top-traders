# Edge v4: preregistration (persistent winners as a cohort)

Written and committed **before any of the v4 code was written or run** (1 Dec 2026, IST). Nothing in this file may change after the first run. A code bug may be fixed; the run is then repeated unchanged and the fix is written in `docs/edge-v4.md`. Paper and untested, not financial advice.

## Why v4

Every earlier test failed out of sample (see `docs/edge-v3.md`: 35 variants, the one dev pick lost on holdout, p 0.998). Those tests used the whole herd, single big wallets, per-wallet per-coin skill, or the losing cohort. v4 asks a narrower question: does a small cohort of wallets that were profitable in **every** recent month, acting **together**, carry information about HYPE and SOL over the next hours? Four hypotheses, seven variants, listed in full below. No other variant will be run or reported as a candidate.

## Data (fixed)

Same files as v3, nothing new: `data/wf/` built from the Hydromancer Reservoir public fills (Hugging Face, CC BY 4.0), 18 Nov 2025 to 17 Nov 2026. 15-minute HYPE and SOL candles, per-wallet per-bucket position before and after the bucket's fills (`edge_v3.duckdb` table `pos`), entries from under $1k to at least $20k notional (`ent`), per-wallet daily net PnL after fees on all coins (`d`), hourly funding (`funding.json`).

## Persistent-winner cohort (PW), point in time

Rebuilt every Monday 00:00 UTC from data that closed before that moment, used for the 7 days that follow.
- Eligible: wallet has a HYPE or SOL position row in the 90 days before the rebuild and at least 20 active days (days with any net PnL row) in those 90 days.
- PW member: net PnL after fees > 0 in each of the three 30-day blocks of the 90 days, **and** 90-day net PnL in the top 10% of eligible wallets.
- A week with fewer than 10 PW members gives no signals.

## Hypotheses and variants (7)

**N1 PW cluster entry (2).** An entry is a row of `ent` (a wallet goes from under $1k to at least $20k notional on the coin in one bucket) by a current PW member. Signal at the close of bucket b when at least K distinct PW members made an entry on the same coin and side in buckets b-1 or b (30 minutes). Follow that side. N1-K2: K = 2. N1-K3: K = 3.

**N2 PW net flow change (2).** PW flow in bucket b = sum over current PW members of (position after - position before) x close, per coin. Rolling sum over the last 4 buckets (N2-1H) or 16 buckets (N2-4H). z = (rolling sum - mean) / sd of the same rolling sum over the 2,880 buckets (30 days) before b. Signal when z crosses from below +2 to at least +2 (long) or from above -2 to at most -2 (short). Follow.

**N3 Funding contrarian conditioned on PW lean (2).** PW lean on a coin at the close of b = (sum of long notional - sum of short notional) / (sum of long + short notional) over current PW members, positions carried forward from their last row; needs at least 3 members holding at least $1k on the coin. Funding extreme = latest hourly funding in the top 10% (crowd long, longs pay) or bottom 10% (crowd short) of the trailing 30 days of hourly funding. Short when funding is top-10% and lean <= -L; long when funding is bottom-10% and lean >= +L. Edge-triggered: a signal fires on the first bar the condition turns true. N3-L20: L = 0.20. N3-L50: L = 0.50.

**N4 Early-and-consistently-right cohort copy (1).** Rebuilt weekly with PW's calendar. For each wallet, its `ent` entries on HYPE or SOL in the 90 days before the rebuild whose forward 4-hour signed return (close of the entry bucket to close 16 buckets later) is known before the rebuild. EC member: at least 8 such entries, at least 55% with a positive signed 4h return, and mean signed 4h return at least +0.30%. Signal: every new `ent` entry of an EC member; follow it. (Close to v3's H3, but pooled over both coins and judged on hit share plus mean, not a t-stat per coin.)

## Trade engine (same as v3, "PX")

Decision at the close of a 15-minute bar; entry at the next bar's open as a taker, worse by slippage (HYPE 0.03%, SOL 0.02%). Stop 1.5 x ATR(14) of completed 1-hour bars; TP1 at 2R half off and the stop of the rest moves to entry; TP2 at 4R; time stop 48 hours. Stop-first when one bar touches both. Fees 0.045% per side on every leg, real hourly funding on open notional. One open trade per coin; signals while a trade on that coin is open are ignored. HYPE and SOL pooled. Result in R.

## Split, walk-forward and picking

- Cohorts are rebuilt weekly from past data only, so every signal is out of sample with respect to the cohort that produced it (rolling walk-forward).
- **Dev**: decisions 18 Dec 2025 to 31 Jul 2026. **Holdout**: 1 Aug 2026 to 17 Nov 2026, run once, only for picks written to `data/edge_v4_picks.json` and committed first.
- Pick rule on dev, at most one per hypothesis: at least 30 trades, mean R > 0, one-sided stationary-bootstrap p < 0.10 (daily R sums, mean block 5 days, 5,000 resamples, seed 11); the highest dev mean R wins.
- Also reported on dev for all 7: White reality check p for the family (stationary bootstrap of the maximum mean daily R across the 7 centred series, 2,000 resamples, seed 13), and a random-timing permutation p per variant (the same number of trades per coin and the same sides at uniformly random bars in the same period, 500 repetitions, seed 17; p = share of repetitions with mean R at least the actual).
- Walk-forward folds reported for information (not a pass family): four quarters, each with its trades, mean R and total R.

## Pass rule (holdout, run once)

A pick passes only if on holdout: at least 20 trades, mean R > 0, total R > 0 in both halves, bootstrap p < 0.05 / (number of picks), random-timing permutation p < 0.05, and the dev White reality check p < 0.10. Anything else fails and is reported as a failure.

## What happens next

- If a pick passes: it is added to the meter as a **shadow input only** (logged next to each reading, zero weight in the call) and forward-logged. Nothing about the live call changes.
- If nothing passes: v4 is written up as a dead end with its numbers, like v3.
