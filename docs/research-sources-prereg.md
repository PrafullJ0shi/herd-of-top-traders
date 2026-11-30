# Research-sources pass: preregistration

Written 30 Nov 2026, 17:27 IST (UTC+5:30), **before any of the three tests below was run**. Nothing here may change after the first run. A code bug may be fixed and the run repeated unchanged, with the fix recorded in the results document. No edge is claimed unless a test meets its pass rule on the held-out slice.

This pass searches GitHub, Hugging Face, Kaggle, arXiv/SSRN and public docs for datasets, methods and formulas that can help the herd project, then tries three items that were not already settled in `docs/related-work.md` or `docs/hf-sources.md`.

## Why these three

- Funding-only fade rules, order-flow imbalance, liquidation-cascade continuation/fade, and TimesFM/Chronos-2 were already tested. None passed a reality check after costs. They are not re-opened here.
- **Test 1** uses a source we have not used: Ironflow's hourly open-interest history (CC BY-NC 4.0). Combined with official funding and 4h candles already on disk, it tests whether positioning (OI) plus funding crowding has an edge at a 24-hour hold.
- **Test 2** adds a method the repo does not yet compute: the probability of backtest overfitting (PBO) via combinatorially symmetric cross-validation (Bailey, Borwein, López de Prado and Zhu). Deflated Sharpe and White's reality check already exist in `research/edge/stats.py`. PBO is applied to (a) the new open-interest family and (b) the already-published 33-variant family in `research/long/long_lab.py`.
- **Test 3** applies the weekly profitability-persistence logistic method from "Beyond Profit Rankings" (arXiv 2610.34754) to Hyperliquid fills we already have (Hydromancer Reservoir, CC BY 4.0, 19 Oct–17 Nov 2026). The earlier 15/15-day t-stat split in `docs/related-work.md` is a different design; this is the weekly, time-ordered classification test.

## Test 1 — Open interest plus funding (new dataset)

**Data.** `ironflow/hyperliquid-open-interest` on Hugging Face, CC BY-NC 4.0. Hourly `open_interest_usd`, mark and oracle, 20 May 2023–31 Jul 2026. Files are downloaded to `data/research_sources/raw/` and are **not committed** (non-commercial licence; credit: Ironflow, ironflow.sh). Recent months are withheld by the publisher (90-day delay), so the test ends on 31 Jul 2026. Official Hyperliquid `fundingHistory` and 4h candles already in `research/long/raw/` (not redistributed from Ironflow). Coins: HYPE and SOL, native perps only (`coin` in {HYPE, SOL} and empty/`hyperliquid` dex).

**Alignment.** A 4h bar starts at `t` and closes at `t+4h`. The decision is the bar close. The last Ironflow hour that may be used is the hour whose `timestamp` (hour start) equals `t+3h`, because that hour's last reading is known at `t+4h`. Features use only readings at or before that hour. The position set at the close of bar `i` is earned over bar `i+1`, the same as `research/long/long_lab.py`.

**Costs and sizing (frozen, same as long_lab).** Leverage 2. Taker fee 0.00045 plus slippage 0.0003 (HYPE) or 0.0002 (SOL), charged on the notional of a position change, times leverage. Real funding: the sum of official hourly `fundingRate` values that fall inside the bar is paid by the side held during that bar. If leveraged adverse excursion inside the bar reaches 90%, the bar return is set to −0.95 (wipe-out).

**Features, known at the close of bar i.**

- `oi` = `open_interest_usd` at the last usable hour.
- `doi24` = `oi` minus `oi` 24 hours earlier (six 4h bars). Undefined if either value is missing or not positive.
- `z_oi` = (`doi24` − mean) / standard deviation of the previous 30 days (180 bars) of `doi24`, excluding the current bar. Undefined unless that window has at least 120 finite values and a positive standard deviation.
- `f24` and `fz` as in `long_lab.py`: mean of official hourly funding rates over the 24 hours ending at the bar close, and its z-score against the prior 30 days of that series (at least 60 finite values).
- `q_f` = percentile rank of `f24` in the prior 30 days of `f24` (same window rule as `fz`).

**Variants (six, frozen).** A signal is an entry in {−1, 0, +1} at the bar close. `hold(entry, 6)` keeps the position for six 4h bars (24 hours) and does not stack. Undefined features produce a 0 entry. No other thresholds, windows or holds will be tried.

| Name | Entry |
|---|---|
| OI_MOM | +1 when `z_oi` ≥ 2, −1 when `z_oi` ≤ −2 (follow a 24h OI move) |
| OI_FADE | the opposite of OI_MOM |
| CROWD | −1 when `q_f` ≥ 0.90 and `doi24` > 0; +1 when `q_f` ≤ 0.10 and `doi24` < 0 (fade crowded positioning) |
| CROWDX | the opposite of CROWD |
| BH | always +1 (baseline) |
| SH | always −1 (baseline) |

**Window.** First 4h bar where the coin's candles and OI both exist, through the 4h bar that starts at 2026-07-31 20:00 UTC (last complete bar on the last Ironflow day). In-sample (IS): bar closes before 2026-03-01 00:00 UTC. Out-of-sample (OOS): bar closes from 2026-03-01 00:00 UTC through the window end. HYPE and SOL are pooled by averaging the two coins' bar returns on a shared timestamp when both exist; otherwise the one coin that exists is used.

**Metrics.** After-cost mean bar return, annualised Sharpe (`mean/std * sqrt(6*365)`), trade count (a trade is a newly opened non-zero position), hit rate of open-to-close for those trades, maximum drawdown of a $100 compounded path, and totals of three equal OOS thirds (by bar count). White's reality check and DSR as already implemented in `research/edge/stats.py`, on the OOS pooled daily series (sum the 4h returns in each UTC day) of all six variants; 2,000 stationary-bootstrap reps, mean block 3 days, seed 11. PBO (Test 2) is also reported on this family.

**Pass rule (OOS only).** The best variant by OOS mean bar return must have: positive OOS mean after costs, at least 30 trades, the latest OOS third positive, and family reality-check p below 0.05. If it fails, no edge is claimed. IS numbers are descriptive only.

**Limits stated up front.** The OI history ends 31 Jul 2026, four months before this writing, so nothing here speaks to the market after that date. Ironflow's licence is non-commercial; results may be described, the files may not be redistributed. A 24-hour hold with costs is a hard test for a positioning signal. Six variants still need a family correction.

## Test 2 — Probability of backtest overfitting (CSCV)

**Method.** Bailey, Borwein, López de Prado and Zhu, "The Probability of Backtest Overfitting", formula (2.2) and Algorithm 2.3 (CSCV), PDF: https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf (link verified 30 Nov 2026). Implemented in this repo from the paper (no new dependency). Deflated Sharpe as already in `research/edge/stats.py` (Bailey and López de Prado, https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf).

**CSCV steps (frozen).** Form a matrix M of T synchronous observations by N variants. Truncate T to a multiple of S=16 equal contiguous blocks. For every combination of 8 blocks as the in-sample set (the other 8 out-of-sample), pick the variant with the highest IS Sharpe (`mean/std`; if std is 0, Sharpe is 0 unless the mean is also 0, in which case it is 0). On the OOS block, rank all N variants by the same Sharpe, average ranks for ties, with higher Sharpe getting a higher rank. Relative rank ω = rank / N (best has ω=1, worst has ω=1/N). PBO is the fraction of combinations with ω ≤ 0.5. Combinations use `itertools.combinations` in lexicographic order; no random seed is required.

**Families.**

1. **OI family:** the six Test 1 variants, OOS pooled 4h series only (from 2026-03-01).
2. **long_lab family:** the same 33 variants, costs, leverage and OOS start (2025-06-01 UTC) as `research/long/long_lab.py`, pooled HYPE+SOL bar returns on the SOL clock. This is a method check on an already-published search, not a hunt for a new rule.

**How to read it.** PBO near 0.5 means picking the IS winner is no better than chance out of sample. PBO above 0.5 means the selection process is actively harmful. A low PBO is not by itself an edge: the selected rule still has to pass Test 1's pass rule (family 1) or the already-reported long_lab reality check (family 2, which did not pass).

## Test 3 — Weekly copy-persistence logistic (Reservoir fills)

**Data.** Public Hydromancer Reservoir daily fill files already on disk, `data/hf/fills_2026-10-19.parquet` through `fills_2026-11-17.parquet`, CC BY 4.0. Native Hyperliquid perps only.

**Weeks (UTC, frozen).**

- W1: 2026-10-19 00:00 to 2026-10-26 00:00
- W2: 2026-10-26 00:00 to 2026-11-02 00:00
- W3: 2026-11-02 00:00 to 2026-11-09 00:00
- W4: 2026-11-09 00:00 to 2026-11-16 00:00

Fills from 16–17 Nov 2026 are dropped (incomplete week). Pairs: (W1→W2), (W2→W3), (W3→W4).

**Wallet-week features (from the feature week only).** Net PnL = sum(`realized_pnl`) − sum(`fee`) − sum of non-null `builder_fee` − sum of non-null `deployer_fee`. A wallet is eligible in a pair only if it has at least 5 fills and at least $1,000 of notional (`sum(abs(price*size))`) in **both** weeks. Features of week t: `green` = 1 if net > 0, `net`, `n_fills`, `notional`, `win_rate` = share of fills with `realized_pnl` > 0 (fills with realised PnL = 0 do not count as wins). Label of week t+1: `Y` = 1 if net_{t+1} > 0.

**Models (frozen).** Logistic regression (sklearn, L2, C=1.0, `lbfgs`, max_iter=1000, random_state=0), fit only on earlier pairs:

- M0: intercept only (base rate).
- M1: intercept + `green`.
- M2: intercept + `green`, `net`, `n_fills`, `notional`, `win_rate`.

Train on (W1→W2) and (W2→W3). The only evaluation slice is (W3→W4). A simple rule is also reported, not part of the logistic family: among eligible wallets, those with `green`=1 in W3; compare their W4 median net and green rate to all eligible wallets in that pair.

**Metrics on W3→W4 only.** Brier score, AUC, number of wallets. For M2, the top 10% by predicted probability versus everyone eligible: green rate, median net, mean net. A 1,000-rep bootstrap of AUC (resample test rows, seed 11) gives a 95% interval.

**Pass rule.** All of: OOS AUC 95% bootstrap interval lies entirely above 0.5, and the M2 top-decile group has a positive median net on W4. If either fails, there is no demonstrated copyable edge. A higher green rate than the base rate, by itself, is not enough (the 15/15 split already showed that: more often green, still a negative median).

**Limits.** Thirty days and three week-pairs is a short panel. Net PnL from fills excludes funding and deposits. Eligibility on both weeks conditions on survival and continued trading. The member set is every eligible fill-file wallet, not the scored herd; this is a test of the method, not of the published verified list (that list is chosen with the whole window in view).

## What will be written after the run

`docs/research-sources-results.md` with the numbers, and `docs/research-sources.md` with the source catalog, licences, verified links, the formulas we would use, and pointers to these tests. Downloaded Ironflow files stay in `data/research_sources/raw/` and out of git.
