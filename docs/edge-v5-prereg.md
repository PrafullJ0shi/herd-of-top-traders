# Edge v5: preregistration (crowd, concentration, liquidations, open interest)

Written and committed **before any v5 code was written or run** (1 Dec 2026, IST). Nothing in this file may change after the first run. A code bug may be fixed; the run is then repeated unchanged and the fix is written in `docs/edge-v5.md`. Paper and untested, not financial advice. A copy of this file is kept at `docs/edge-v5-prereg.md`.

## Why v5, and what is not repeated

Dead ideas, not run again: herd lean follow/fade, OI + funding level, meter v1/v2, 27 candidate rules, 82 fastbt variants, edge v3 (35 variants: regimes, big-wallet events, per-wallet skill, fading losers' dollar flow and dollar level, exit design, SOL EMA fade), edge v4 (persistent-winner clusters, persistent-winner net flow, funding extreme with winner lean, early-and-right copy; White p 0.758), BBC (p 0.23), automatic scalps (0 of 6), TimesFM/Chronos. **Funding extremes combined with herd lean** is already dead twice (v3 H1-R1, v4 N3) and is not retested.

What the wallet analysis showed and v5 builds on: profit is very concentrated (top 1% of profitable wallets made 58.6% of the profit), top-decile persistence is weak (26.4%, chance 10%), and wallets screened out are still 45% green over a year. So v5 asks six new questions: (A) is the **head count** of small accounts (not their dollars) a contrarian signal, (B) is a fast change in that head count, (C) does the **top 1%** by dollars (not the top decile, not green-every-month) carry information, (D) does the top 1% moving against the crowd, (E) do liquidation cascades reverse, (F) do open-interest shocks reverse.

## Data (fixed, nothing new)

`data/wf/` built from the Hydromancer Reservoir public fills (Hugging Face, CC BY 4.0), 18 Nov 2025 to 17 Nov 2026: 15-minute HYPE and SOL candles, per-bucket liquidated long and short dollars (`flow`: `ll`, `ls`), per-wallet per-bucket position before (`sp`) and after (`pl`) the bucket's fills with the bucket price (`pos`, about 300k wallets per coin), entries from under $1k to at least $20k notional (`ent`), per-wallet daily net PnL after fees on all coins (`d`), hourly funding (`funding.json`).

Point in time: every feature at bar b uses only rows with bucket at most b (the bar is closed when the decision is made). Cohorts are rebuilt every Monday 00:00 UTC from days that closed before that Monday. Today's verified/probable labels are **not** used anywhere (they were chosen with hindsight); "crowd" is defined by size only, "top 1%" by trailing PnL only. A wallet is unknown until its first fill in the file; its state is carried from its last fill.

## Shared definitions

- Wallet state on a coin = sign and notional of its position after its last fill, valued at that fill's bucket price (`pl x px`). Small = notional at least $100 and at most $50,000.
- **Crowd ratio** at bar b: long / (long + short) counted over wallets in a state. Small-crowd ratio counts only small states; all-wallet ratio counts every state with notional at least $100. Computed from per-wallet state changes, cumulated over buckets.
- **Top 1% cohort (T1)**: on each Monday R, eligible = at least 20 active days in `d` in the 90 days before R and at least one HYPE or SOL `pos` row in those 90 days; T1 = eligible wallets whose 90-day net PnL is at or above the 99th percentile of eligible wallets and above $0. Weeks with fewer than 10 members give no T1 signals.
- **Trailing percentile / z**: over the 2,880 buckets (30 days) **before** b; a bar without a full 30-day window gives no signal.
- **Edge-triggered**: a signal fires on the first bar a condition turns true, not on every bar it stays true.
- **ATR**: ATR(14) of completed 1-hour bars (as in v3/v4).
- 4h = 16 buckets.

## Hypotheses and variants (6 hypotheses, 11 variants, all listed; nothing else is a candidate)

**A. Crowd head-count fade (2).** Short when the crowd ratio is at or above the 95th trailing percentile; long when at or below the 5th. A1: small-crowd ratio. A2: all-wallet ratio.

**B. Crowd head-count shock fade (1).** B1: x = small-crowd ratio minus its value 16 buckets earlier; z of x against the trailing 30 days of x. z >= +2 -> short, z <= -2 -> long.

**C. Top 1% follow (3).** C1: every T1 entry (`ent` row of a current T1 member), follow its side. C2: at least 2 distinct T1 members entered the same coin and side within the last 16 buckets, follow. C3: T1 add: a `pos` row of a current T1 member where |sp x px| >= $20k, pl has the same sign as sp and |pl| >= 1.5 |sp|; follow that side.

**D. Top 1% against the crowd (1).** D1: f = T1 net flow over the last 16 buckets (sum over current T1 members of (pl - sp) x px); g = 16-bucket change of the small-crowd ratio. z of each against its trailing 30 days. Long when z(f) >= +1.5 and z(g) <= -1.5; short when z(f) <= -1.5 and z(g) >= +1.5. Follow T1.

**E. Liquidation cascade reversal (2).** L4 = liquidated long dollars over the last 4 buckets (ll), S4 = the same for shorts (ls). E1: L4 at or above its 99th trailing percentile and at least $100k -> long; S4 likewise -> short. E2: E1 plus the 4-bucket move is in the liquidation direction by at least 2 ATR (for longs liquidated: close(b) <= close(b-4) - 2 ATR; mirror for shorts).

**F. Open-interest shock reversal (2).** OI change per bucket = sum over wallets of (|pl| - |sp|) / 2 x close (exact from fills, wallets that never traded in the file are absent, which does not affect changes). dOI4 = sum over the last 16 buckets. r4 = close(b) / close(b-16) - 1. F1 (crowding build-up): dOI4 at or above its 99th trailing percentile -> trade against the sign of r4. F2 (deleveraging flush): dOI4 at or below its 1st trailing percentile -> trade against the sign of r4. No signal when r4 = 0.

## Trade engine (Prafull's style, "PXL", limit entry)

- Decision at the close of 15-minute bar b. A **limit** order is placed at close(b) - side x 0.25 ATR (below for a long, above for a short), valid for the next 4 buckets (1 hour). It fills in the first bucket whose low is strictly below (long) or high strictly above (short) the limit; fill price = the limit, or the bucket open if the open is already through it. Unfilled orders expire: no trade.
- Stop 1.5 ATR from the fill (1R). TP1 at 2R: half off and the stop of the rest moves to entry. Runner TP2 at 4R. Time stop 48 hours from the fill bucket (exit at that bucket's close).
- In the fill bucket only the stop is checked (stop counts if that bucket also reaches it); targets start from the next bucket. When a later bucket touches stop and a target, the stop counts first.
- Costs: fee 0.045% per side on the entry and on every exit leg (taker rate charged even on the limit entry, which is conservative); slippage on stop and time exits HYPE 0.03%, SOL 0.02%; real hourly funding on the open notional.
- **At most 1 trade per coin per UTC day** (day of the fill) and one open trade per coin. Signals while an order is pending, a trade is open, or that coin already traded that UTC day are ignored. HYPE and SOL pooled. Results in R and in net % of notional.

## Split, picking and tests

- **Dev**: decisions 18 Dec 2025 to 31 Jul 2026. **Holdout**: 1 Aug to 17 Nov 2026, run **once**, only for picks written to `data/edge_v5_picks.json` and committed first. Honesty note: earlier rounds ran other rules on this holdout (v3 H1-R2-X used a liquidation regime with herd lean); none of the v5 rules has been run on it.
- Pick rule on dev, at most one per hypothesis (A to F): at least 30 trades, mean R > 0, one-sided stationary-bootstrap p < 0.10 (daily R sums, mean block 5 days, 5,000 resamples, seed 11); the highest dev mean R wins.
- Family tests on dev over all 11 daily-R series: White reality check (stationary bootstrap of the maximum of sqrt(n) x mean, centred, 2,000 resamples, block 5, seed 13) and Hansen SPA (studentized, consistent recentring, same bootstrap). Random-timing permutation p per variant (same trades per coin and sides at uniformly random bars in the same period, through the same engine and day rule, 500 repetitions, seed 17).
- Walk-forward: four quarters (Q1 18 Dec to 31 Mar, Q2 Apr to Jun, Q3 Jul to Sep, Q4 Oct to 17 Nov); cohorts and trailing windows are rolling, so every fold is out of sample for the inputs that made its signals. Reported for all 11.
- Descriptive (not a pass test): does the top 1% persist better than the top decile? Non-overlapping 90-day windows, wallets with at least 20 active days in both: share of the top 1% by net PnL that is top 1% in the next window (chance 1%) and share in profit next, next to the same for the top decile.

## Pass rule (all must hold)

A pick passes only if:
1. Holdout: at least 20 trades, mean R > 0, total net % > 0 after all costs, total R > 0 in both halves of the holdout.
2. Holdout bootstrap p < 0.05 / (number of picks) and holdout random-timing permutation p < 0.05.
3. Dev family White reality check p < 0.05 **and** dev Hansen SPA p < 0.05 over all 11 variants.
4. Walk-forward: mean R > 0 in at least 3 of the 4 quarters.

## What happens next

- If a pick passes: it is frozen as a paper rule (`EV5-<variant>-v1`) in `data/frozen_rules.json` and forward-tracked by the calls pipeline from the commit date only. No pings to Prafull from it; it is reported, and described as "passed a holdout", never as "profitable".
- If nothing passes: v5 is written up as a dead end with every number, and the most promising next data source is named.
