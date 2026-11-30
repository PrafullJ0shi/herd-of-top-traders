# Edge v4: results (1 Dec 2026)

Preregistration: [`research/prereg/edge-v4-prereg.md`](../research/prereg/edge-v4-prereg.md), commit d188a9e, pushed before any v4 code was written or run. Code: `research/edge_v4/run.py`. Data: `data/edge_v4_picks.json`, `data/edge_v4.json`. Paper and untested, not financial advice.

## Verdict

**No edge.** None of the 7 variants met the dev pick rule (at least 30 trades, mean R > 0, bootstrap p < 0.10), so per the preregistration no holdout was spent and nothing is wired into the meter, not even as a shadow input. The family's White reality check on dev gives p = 0.76: the best of the seven is what you would expect from luck.

## Cohort

- Persistent winners (PW): rebuilt every Monday from the 90 days before; green in each of three 30-day blocks and top 10% by 90-day net PnL among eligible HYPE/SOL wallets. 44 of 49 weeks had at least 10 members; the first usable week starts 2026-01-19 (the Reservoir file starts 18 Nov 2025, so the first 90-day window closes then). Median cohort size 1322 wallets; 11,570 distinct wallets were PW at some point.
- Early-and-consistently-right (EC): median 181 wallets a week, 1,324 distinct.
- The PW cohort turned out much larger than the 'small cohort' the idea assumed (three green months plus top decile still leaves about 1,300 wallets a week). That is reported, not changed: the rule was fixed before the run.

## Dev (decisions 18 Dec 2025 to 31 Jul 2026, signals from 19 Jan 2026), after fees, slippage and funding

Trade engine for every variant: next-bar taker entry (slippage HYPE 0.03%, SOL 0.02%), stop 1.5 × ATR(14, 1h), TP1 2R half off and stop to entry, runner TP2 4R, 48h time stop, fees 0.045% per side, real hourly funding. p = one-sided stationary bootstrap of daily R. Perm p = random-timing placebo (same trades per coin and sides at random bars, 500 repetitions).

| Variant | What | Trades | Hit | Mean R | Total R | p | Perm p | HYPE mean R (n) | SOL mean R (n) | Halves (R) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| N1-K2 | PW cluster entry, 2+ members, same side, 30 min | 333 | 37.8% | +0.063 | +21.1 | 0.265 | 0.120 | +0.177 (182) | -0.074 (151) | -8.9 / +30.0 |
| N1-K3 | PW cluster entry, 3+ members | 184 | 35.3% | -0.011 | -2.0 | 0.545 | 0.371 | +0.059 (120) | -0.141 (64) | -3.0 / +1.0 |
| N2-1H | PW net flow z ≥ 2, 1h sum | 294 | 34.7% | -0.052 | -15.2 | 0.719 | 0.425 | +0.003 (153) | -0.112 (141) | +2.7 / -18.0 |
| N2-4H | PW net flow z ≥ 2, 4h sum | 189 | 33.9% | -0.037 | -7.1 | 0.631 | 0.377 | -0.014 (99) | -0.063 (90) | -7.1 / +0.0 |
| N3-L20 | Funding extreme, fade the crowd when PW lean agrees (lean size ≥ 0.2) | 226 | 29.2% | -0.221 | -49.9 | 0.974 | 0.938 | -0.280 (127) | -0.145 (99) | -7.5 / -42.3 |
| N3-L50 | Same, lean size ≥ 0.5 | 94 | 30.9% | -0.144 | -13.5 | 0.852 | 0.671 | -0.194 (68) | -0.013 (26) | -1.6 / -11.9 |
| N4-EC | Copy early-and-consistently-right wallets | 553 | 36.2% | -0.017 | -9.5 | 0.614 | 0.265 | -0.133 (283) | +0.104 (270) | -8.3 / -1.1 |

White reality check over the 7 dev series: p = 0.758. Picks: none.

## Walk-forward folds (information only, not a pass family)

The cohorts are rebuilt weekly from past data, so every fold is out of sample for the cohort that made the signal. Mean R per trade (trades):

| Variant | Q1 18 Dec-31 Mar | Q2 Apr-Jun | Q3 Jul-Sep | Q4 Oct-17 Nov |
|---|---:|---:|---:|---:|
| N1-K2 | -0.056 (122) | +0.103 (169) | -0.022 (154) | +0.017 (94) |
| N1-K3 | -0.109 (54) | +0.008 (104) | +0.023 (85) | -0.211 (58) |
| N2-1H | +0.071 (99) | -0.182 (165) | +0.008 (128) | -0.074 (72) |
| N2-4H | -0.225 (68) | +0.057 (99) | +0.179 (86) | -0.117 (52) |
| N3-L20 | +0.017 (77) | -0.225 (107) | -0.456 (96) | -0.340 (41) |
| N3-L50 | -0.028 (57) | -0.280 (22) | -0.409 (31) | -0.183 (28) |
| N4-EC | -0.038 (258) | +0.090 (219) | -0.060 (234) | +0.060 (128) |

No variant is positive in all four folds. N1-K2, the closest to a lead on dev (+0.063R, p 0.27), is negative in two of four folds and positive on HYPE only; N3 (funding contrarian with winner lean) lost in three of four folds, so the funding fade conditioned on winners is worse than random timing (perm p 0.94).

## What it taught us

- Wallets that were green every month and in the top decile do stay better than average as **traders** (see `docs/wallet-analysis.md`: the top Sharpe decile stays top 26% of the time against 10% by chance), but that skill does not show up in the next hours of HYPE or SOL price after their entries or their combined flow, once fees, slippage and funding are paid.
- Clusters of winners entering together (N1) were the least bad idea and only on HYPE; it is a candidate for forward logging at most, not an edge.
- Dead ends: following winners' net flow (N2), funding-contrarian conditioned on winners' lean (N3), copying early-and-right wallets (N4).
