# Edge v5: results (1 Dec 2026)

Preregistration: [`research/prereg/edge-v5-prereg.md`](../research/prereg/edge-v5-prereg.md) (copy in [`docs/edge-v5-prereg.md`](edge-v5-prereg.md)), commit 89d15d1, pushed before any v5 code was written or run. Code: `research/edge_v5/run.py`, `research/edge_v5/report.py`. Data: `data/edge_v5_picks.json` (dev, committed before the holdout), `data/edge_v5.json`. Paper and untested, not financial advice.

## Verdict

**No edge.** One variant met the dev pick rule (F1, open-interest build-up shock, fade the move: 41 trades, +0.309R a trade, p 0.085). On the holdout it was flat: 23 trades, -0.010R a trade, bootstrap p 0.50, random-timing p 0.41. The family tests on dev also fail: White reality check p 0.63 and Hansen SPA p 0.50 over all 11 variants, against a bar of 0.05. Nothing is frozen and nothing is wired into the meter or the calls.

![Edge v5 on dev](img/edge-v5-dev.png)

## What was tested

Six hypotheses, 11 variants, all fixed in the preregistration. Data: the Hydromancer Reservoir public fills, 18 Nov 2025 to 17 Nov 2026, about 300k wallets per coin with HYPE or SOL positions (HYPE 301,979, SOL 324,196), all point in time. Today's verified labels are not used; the crowd is defined by size and the top 1% by trailing PnL only.

| Id | Rule |
|---|---|
| A1 / A2 | Share of small (A1, $100 to $50k) or all (A2) accounts that are long, by head count; fade when it is in the top or bottom 5% of the last 30 days |
| B1 | 4h change in that small-account share, z of 2 or more; fade |
| C1 / C2 / C3 | Top 1% by 90-day net PnL, rebuilt every Monday (49 weeks; the first weeks use the shorter history available since 18 Nov 2025, median 372 wallets, 1,985 distinct): follow every entry (C1), 2 or more entering together within 4h (C2), or adds of 50% or more to a $20k+ position (C3) |
| D1 | Top 1% 4h net flow z of 1.5 or more while the small-account long share falls by z 1.5 or more (and the mirror); follow the top 1% |
| E1 / E2 | One side's liquidations over the last hour at the 99th percentile of 30 days and at least $100k; fade (E2 also needs a 2 ATR move) |
| F1 / F2 | Open-interest change over 4h at the 99th (F1, build-up) or 1st (F2, flush) percentile of 30 days; trade against the 4h price move |

Trade engine for all (Prafull's style): limit entry 0.25 ATR(1h) better than the signal close, valid 1 hour; stop 1.5 ATR; half off at TP1 2R and stop to entry; runner to TP2 4R; 48h time stop; at most 1 trade per coin per UTC day; fee 0.045% per side on every leg (taker rate even on the limit fill), slippage on stop and time exits (HYPE 0.03%, SOL 0.02%), real hourly funding.

## Dev (decisions 18 Dec 2025 to 31 Jul 2026)

Net % is the sum of net returns per trade on notional, after all costs; it can differ in sign from R because R divides by each trade's stop distance. p = one-sided stationary bootstrap of daily R. Perm p = the same number of trades and sides at random times through the same engine (500 repetitions).

| Variant | Trades | Unfilled orders | Hit | Mean R | Total R | Net % | p | Perm p | HYPE mean R (n) | SOL mean R (n) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| A1 | 101 | 49 | 37.6% | +0.073 | +7.4 | +8.0% | 0.315 | 0.263 | +0.201 (50) | -0.053 (51) |
| A2 | 97 | 59 | 38.1% | +0.131 | +12.7 | +13.3% | 0.171 | 0.190 | +0.106 (45) | +0.154 (52) |
| B1 | 113 | 52 | 39.8% | +0.196 | +22.2 | +37.3% | 0.121 | 0.094 | +0.603 (47) | -0.094 (66) |
| C1 | 385 | 210 | 34.8% | -0.042 | -16.3 | -31.9% | 0.746 | 0.465 | -0.075 (192) | -0.010 (193) |
| C2 | 330 | 143 | 34.8% | -0.021 | -7.1 | +8.3% | 0.604 | 0.375 | +0.020 (163) | -0.061 (167) |
| C3 | 392 | 259 | 33.9% | -0.054 | -21.2 | +10.6% | 0.732 | 0.459 | -0.001 (194) | -0.106 (198) |
| D1 | 51 | 28 | 29.4% | -0.177 | -9.0 | -4.6% | 0.809 | 0.649 | +0.030 (20) | -0.311 (31) |
| E1 | 126 | 28 | 34.1% | -0.132 | -16.6 | -34.7% | 0.844 | 0.667 | -0.273 (59) | -0.007 (67) |
| E2 | 56 | 14 | 23.2% | -0.451 | -25.3 | -47.9% | 0.990 | 0.952 | -1.063 (18) | -0.161 (38) |
| F1 | 41 | 13 | 41.5% | +0.309 | +12.7 | +35.3% | 0.085 | 0.104 | +0.543 (21) | +0.064 (20) |
| F2 | 54 | 20 | 40.7% | +0.173 | +9.3 | +27.7% | 0.228 | 0.176 | +0.771 (26) | -0.382 (28) |

Family over all 11 dev series: White reality check p = 0.629, Hansen SPA p = 0.497. Picks: F -> F1.

## Holdout (1 Aug to 17 Nov 2026, run once, pick only)

| Variant | Trades | Hit | Mean R | Total R | Net % | Halves (R) | p | Perm p | Walk-forward folds > 0 | Pass |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| F1 | 23 | 34.8% | -0.010 | -0.2 | +9.0% | -2.8 / +2.6 | 0.499 | 0.405 | 3 of 4 | no |

Failed checks: mean R not above 0, first half negative, bootstrap p 0.50 (needed below 0.05), random-timing p 0.41 (needed below 0.05), White and SPA family p above 0.05. Net % is positive (+9.0%) while mean R is slightly negative because wide-stop trades weigh more in % than in R; neither is significant. By coin: HYPE +0.244R (11), SOL -0.243R (12).

![F1 dev versus holdout](img/edge-v5-f1.png)

## Walk-forward folds (all 11, information)

Computed only after the picks were committed (the last two folds overlap the holdout). Mean R per trade (trades).

| Variant | Q1 18 Dec-31 Mar | Q2 Apr-Jun | Q3 Jul-Sep | Q4 Oct-17 Nov |
|---|---:|---:|---:|---:|
| A1 | +0.070 (40) | -0.023 (44) | +0.056 (59) | +0.098 (27) |
| A2 | +0.084 (37) | +0.091 (45) | -0.116 (58) | +0.247 (29) |
| B1 | +0.360 (49) | +0.144 (50) | -0.303 (46) | -0.321 (32) |
| C1 | -0.034 (177) | -0.034 (159) | -0.050 (151) | -0.081 (79) |
| C2 | -0.059 (150) | -0.052 (142) | -0.003 (124) | +0.122 (67) |
| C3 | -0.052 (176) | +0.102 (162) | -0.296 (165) | -0.074 (85) |
| D1 | -0.183 (16) | -0.340 (30) | +0.341 (15) | -0.138 (19) |
| E1 | -0.089 (54) | -0.218 (58) | +0.094 (52) | -0.276 (27) |
| E2 | -0.498 (27) | -0.407 (26) | +0.016 (21) | -0.279 (19) |
| F1 | +0.413 (18) | +0.159 (21) | +0.133 (15) | -0.034 (10) |
| F2 | -0.017 (21) | +0.254 (31) | -0.189 (14) | +0.311 (12) |

Positive in at least 3 of 4 folds: A1, A2, F1. None of these has a significant dev p or passes the family tests, so they are noted, not promoted.

## Does the top 1% persist better than the top decile? (descriptive)

Non-overlapping 90-day windows, wallets with at least 20 active days in both, ranked by dollar net PnL after fees.

| First window starts | Next window starts | Wallets | Top 1% stays top 1% (chance 1%) | Top 1% in profit next | Top 10% stays top 10% (chance 10%) | Top 10% in profit next | Everyone in profit next |
|---|---|---:|---:|---:|---:|---:|---:|
| 2025-11-18 | 2026-02-16 | 16,465 | 46.1% | 59.4% | 39.6% | 47.1% | 33.0% |
| 2026-02-16 | 2026-05-17 | 19,564 | 37.8% | 58.7% | 42.4% | 52.7% | 32.7% |
| 2026-05-17 | 2026-08-15 | 23,061 | 37.2% | 56.7% | 42.0% | 53.0% | 38.4% |

The top 1% by dollars does stay near the top far more than chance and is more often green next quarter (57% to 59%) than the top decile (47% to 53%) or everyone (33% to 38%). Dollar rank is mostly account size, though, and C1 to C3 show that this persistence does not turn into a tradable signal on HYPE or SOL: following their entries, clusters or adds had negative mean R on dev after costs (net % was mixed: C1 -31.9%, C2 +8.3%, C3 +10.6%), and none came near significance.

## What it taught us

- Copying the money in any form is dead again: top 1% entries, clusters and adds (C1 to C3) and top 1% against the crowd (D1) all had negative mean R on dev, none significant. Together with v3 and v4 that is every cohort cut we have tried.
- Fading liquidation cascades (E1, E2) lost, and lost worse with a bigger move (E2, -0.45R): after a cascade on HYPE or SOL the move tends to continue for the next hours, not snap back.
- The only positive family on dev was crowd and open-interest positioning (A, B, F). The one that qualified (F1) went flat on the holdout, and the family as a whole is what luck would give (White p 0.63).
- The holdout period (Aug to Nov 2026) has now been used by v3, v4 and v5. Any new idea needs data after 17 Nov 2026 for an honest out-of-sample test.

## Next best data source

Cross-venue positioning: open interest, liquidations and funding for HYPE and SOL on Binance, Bybit and OKX (public exchange APIs, or a longer history from an aggregator such as Coinalyze), lined up with the Reservoir. The crowd and open-interest family was the only one with positive dev results, and Hyperliquid is only part of SOL's market, so the same rules on whole-market positioning are the most promising retest. It should be preregistered again and tested on data after 17 Nov 2026 (new Reservoir days as they are published, and our own forward collectors) so the holdout is truly fresh.
