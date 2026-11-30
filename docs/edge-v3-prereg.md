# Edge v3: preregistration ("points we are missing")

Written and committed **before any of the code below was written or run** (30 Nov 2026, IST). Nothing in this file may change after the first run. A code bug may be fixed; the run is then repeated unchanged and the fix is written in `docs/edge-v3.md`. Paper and untested, not financial advice.

## Why a v3

Everything before failed out of sample: herd lean follow/fade (p 0.944 / 0.857), OI + funding (p 0.37), PBO 0.775, persistence AUC 0.405, meter v1 (264 trades, 40.2%, -0.022R), meter v2 (worse), 27 candidate rules (0 survive FDR), 82 variants (best reality-check p 0.55). All of those **averaged** the herd over every hour. v3 tests six things we have not tested: conditioning on regimes, single big-wallet events, per-wallet per-coin skill, fading the losing cohort, exit design on its own, and a confirmation of the one flagged lead (SOL 4h EMA fade).

## Data (fixed)

`data/wf/` built from the Hydromancer Reservoir public fills on Hugging Face (CC BY 4.0), 18 Nov 2025 to 17 Nov 2026 (365 days): 15-minute HYPE and SOL candles, per-bucket taker buy/sell dollars and liquidated long/short dollars (`flow`), per-wallet per-bucket HYPE/SOL position before and after the bucket's fills (`pos`), per-wallet daily net PnL after fees for all coins (`daily`), point-in-time herd membership (`wf.duckdb` table `mem`, rules in `docs/fastbt-walkforward-prereg.md`), hourly funding (`funding.json`). This is the "longer sample" from the Reservoir: 365 days instead of 30.

## Split (fixed)

- **Dev**: decisions from 18 Dec 2025 00:00 UTC to 31 Jul 2026 23:59 UTC. Used to pick at most one variant per hypothesis.
- **Holdout**: decisions from 1 Aug 2026 00:00 UTC to 17 Nov 2026 (about 109 days). Run **once**, only for the picked variants, after the picks are committed to `data/edge_v3_picks.json`.
- Every feature is point-in-time: it uses only data closed before the decision bar closes. Trailing percentiles use the 30 days before the decision.

## One trade engine for every entry hypothesis (Prafull's exit, "PX")

- Decision at the close of a 15-minute bar; entry at the next bar's open as a taker, price worse by slippage (HYPE 0.03%, SOL 0.02%).
- Stop: 1.5 x ATR(14) of completed 1-hour bars (built from the 15-minute candles) away from entry. 1R = that distance.
- TP1 at 2R: half off, stop of the rest moves to entry. Runner: TP2 at 4R. Time stop 48 hours (exit at that bar's close).
- If one 15-minute bar touches the stop and a target, the stop counts first. Stop and time exits are taker with slippage; targets are taker without slippage (conservative on fees, neutral on fills).
- Fees 0.045% per side on each exit leg and the entry. Real hourly funding charged on the open notional.
- Result in R = net return on notional / (1R distance / entry price). One open trade per coin at a time; signals while a trade on that coin is open are ignored. HYPE and SOL pooled.

## Hypotheses and variants (35 in total, all listed here)

**H1 Regime-conditioned herd (10).** Herd lean = share of point-in-time herd members (`mem`, day's 150) holding at least $100 long among those holding at least $100 either way, at the bar close; needs at least 5 holders. Signal when lean >= 0.70 (long) or <= 0.30 (short) **and** the regime is on. Regimes: R1 funding extreme (latest hourly funding in the top or bottom 10% of the trailing 30 days); R2 post-liquidation flush (liquidated dollars, long + short, over the last 4 bars at or above the 99th percentile of the trailing 30 days of 4-bar sums); R3 low-vol compression (ATR(14,1h) / price in the bottom 20% of the trailing 30 days); R4 weekend (Saturday or Sunday UTC); R5 session open (decision bar closing 00:15 to 01:00, 07:15 to 08:00 or 13:15 to 14:00 UTC). Each regime in two directions: follow the lean (H1-Rk-F) and fade it (H1-Rk-X).

**H2 Big-wallet opening events (8).** Event = in one 15-minute bucket a wallet goes from under $10k to at least $100k notional in HYPE or SOL (price = bucket close). Cohorts at the event day (point-in-time): C-all any wallet; C-prof trailing-30-day net PnL (all coins, after fees) >= $10k and at least half of active days green (>= 10 active days); C-herd member of that day's `mem`; C-pers persistent member (`mem.pers`). Follow (H2-C-F) and fade (H2-C-X) for each. Also reported, not a pass family: event-study mean signed forward return at 1h, 4h, 24h net of a 0.15% round trip (HYPE) / 0.13% (SOL).

**H3 Per-wallet per-coin skill (4).** Entry of a wallet on a coin = bucket where it goes from under $1k to at least $20k notional. Its forward 4h signed return is known 4h later. On day t a wallet is skilled on a coin if over the 90 days ending 24h before day t it made at least 8 entries on that coin with mean forward 4h signed return > 0 and t-stat >= 2.0 (S2); or the same with t-stat >= 2.0 and mean >= 0.30% (S2M). Follow each new entry of a skilled wallet. Exit: PX (H3-S2-PX, H3-S2M-PX) or mirror (H3-S2-MX, H3-S2M-MX): close at the first later bucket where that wallet's position on the coin is under $1k or flips sign, with the PX stop still active, and 48h cap; no TP.

**H4 Fade the losing cohort (3).** Losers on day t: >= 10 active days and trailing-30-day net PnL <= -$1,000. Loser flow = sum over losers of (position after - position before) x close, per coin per bucket, summed over the last 16 buckets (4h). z = (flow - trailing 30d mean) / trailing 30d sd. H4-Z2: fade when |z| >= 2; H4-Z3: |z| >= 3. H4-LVL: losers' total net notional (from the latest known position of every loser on that coin) in the top or bottom 10% of the trailing 30 days -> fade.

**H5 Exit design on random entries (9).** Entries: one per coin per UTC day at a uniformly random 15-minute bar, random side, 200 seeded repetitions (seed 7). Exits: stop 0.75 / 1.5 / 3 ATR x {PX, single TP at 2R, single TP at 4R} (time stop 48h, breakeven only in PX). The number reported is the mean over repetitions. This measures the cost drag and the tail shape of each exit; an exit can pass only if random entries make money with it (which would mean the payoff shape itself carries edge).

**H6 SOL 4h EMA fade, confirmation (1).** 4-hour bars of SOL (UTC 00/04/08/...). At each 4h close: close above EMA(50) of 4h closes and the previous close was below (cross up) -> short; cross down -> long. PX exit. HYPE is reported but outside the family.

## Picking on dev (per hypothesis, one at most)

A variant can be picked if on dev it has at least 30 trades, mean R > 0, and one-sided stationary-bootstrap p < 0.10 (daily R sums, mean block 5 days, 5,000 resamples, seed 11). Among those, the one with the highest dev mean R. H5 is picked the same way on the mean over repetitions (its p is the share of repetitions with mean R <= 0). If none qualifies, that hypothesis is dead and its holdout is not spent.

## Pass rule (holdout, run once)

A picked variant passes only if **all** hold on holdout:
1. at least 20 trades;
2. mean net R > 0 and total net R > 0 in each half of the holdout;
3. one-sided bootstrap p < 0.05 / k (Bonferroni over the k picked variants);
4. deflated Sharpe ratio (Bailey and Lopez de Prado) of the holdout daily R series >= 0.95, with the number of trials N = 35 and the variance of trial Sharpes taken from the 35 dev daily Sharpes.

Dev results are also corrected with Benjamini-Hochberg (q = 0.10) over all 35 and reported, but the pass rule above is the only thing that can call something an edge. If something passes it becomes a versioned forward paper rule (`EV3-<variant>-v1`), graded only on calls after that commit, and described as "passed a holdout", never as "profitable". If nothing passes, nothing is added and the meter v1 stays as it is.

## Our own calls (validation track, no pass rule)

Every signal sent in chat (`data/signal_manual.json`) and every meter/live call (`data/signal_record.json`, built by the site worker) is graded from public Hyperliquid 15-minute candles by `research/edge_v3/own_calls.py`, with the rules recorded in the signal. For chat trades without a recorded stop, the actual fill-to-fill % is reported as the result; a PX counterfactual (stop 1.5 ATR(1h) at the signal time) is reported next to it and clearly marked as counterfactual. Results go to `data/own_calls_grade.json`. This is a track record, not a test: it gets a verdict only after 30 graded calls.

## Limits stated up front

Herd membership uses realised PnL from fills only (no equity). Positions in `pos` exist only for buckets where a wallet traded; between them the last known position is carried. Liquidation dollars count fills flagged as liquidations. Same-bar order inside 15 minutes is unknown (stop first). The holdout is one market period of about 3.5 months.
