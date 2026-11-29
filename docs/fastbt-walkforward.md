# fastbt walk-forward: results

Preregistration: [`fastbt-walkforward-prereg.md`](fastbt-walkforward-prereg.md), committed and pushed before anything was built or run. Code: `research/wf_extract.py` (one pass over the 365 daily fill files), `research/wf_run.py` (herd selection, positions, 12 variants, statistics). Output: `data/wf_results.json`. Run time of the second pass: about 80 seconds. Nothing in the variant list or the pass rule was changed after the first run, and the first run is the run reported here.

## What was done

- **Data:** Hydromancer Reservoir public perp fills, 18 Nov 2025 to 17 Nov 2026 (365 days), 1-minute candles rolled up to 15 minutes, hourly funding from the API.
- **Point-in-time herd:** on each of the 335 trading days (18 Dec 2025 to 17 Nov 2026) the herd is chosen using only the 30 days before it (screen in the preregistration), top 150 by t-statistic. On average 150 members a day, 140 of them persistent (net PnL positive over the last 7 days); about 76 hold HYPE at any decision.
- **Positions:** exact, from start position and signed size at every 15-minute close; a voter holds at least $100.
- **Trades:** the live call spec through `research/fastbt.py` (`simulate`), HYPE and SOL pooled, with fees, slippage and real funding.

## Results (all 335 days, $100 account, one call per coin per day)

| Variant | Signals | Filled | Void | Win | Per call $ | Total $ | Max drawdown $ | Thirds $ | Hit 1h (p) | Hit 4h (p) | Hit 24h (p) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CL | 668 | 651 | 2.5% | 41.2% | -0.088 | -57.49 | 96.64 | -10.5 / -16.5 / -30.5 | 49.3% (1.0) | 48.1% (1.0) | 49.9% (1.0) |
| CS | 668 | 641 | 4.0% | 43.2% | -0.105 | -67.45 | 118.41 | -35.2 / -27.8 / -4.5 | 50.7% (1.0) | 51.9% (1.0) | 50.1% (1.0) |
| RA | 548 | 523 | 4.6% | 41.9% | -0.127 | -66.48 | 109.78 | -19.6 / -40.3 / -6.5 | 48.8% (0.8404) | 49.6% (0.9604) | 50.0% (0.5991) |
| E2 | 502 | 480 | 4.4% | 42.5% | -0.019 | -9.31 | 66.23 | -35.9 / +6.0 / +20.6 | 48.8% (0.4647) | 47.7% (0.6181) | 51.6% (0.1654) |
| E3 | 304 | 292 | 3.9% | 47.9% | +0.160 | +46.79 | 28.94 | +12.4 / +24.1 / +10.3 | 52.6% (0.7648) | 54.4% (0.3603) | 53.9% (0.4905) |
| E2F | 203 | 194 | 4.4% | 44.8% | +0.025 | +4.91 | 30.59 | +6.4 / -8.9 / +7.4 | 49.0% (0.5519) | 49.3% (0.7662) | 57.1% (0.231) |
| E3F | 107 | 105 | 1.9% | 43.8% | +0.080 | +8.44 | 23.99 | +6.5 / -13.5 / +15.4 | 53.8% (1.0) | 48.6% (0.8212) | 55.1% (0.7393) |
| PV | 536 | 517 | 3.5% | 40.2% | -0.152 | -78.66 | 109.36 | -19.4 / -21.0 / -38.3 | 49.4% (0.2675) | 46.9% (0.7049) | 50.4% (0.4449) |
| PVF | 394 | 380 | 3.6% | 40.0% | -0.190 | -72.12 | 100.52 | -8.5 / -28.0 / -35.7 | 50.6% (0.2014) | 48.2% (0.9522) | 49.2% (0.8844) |
| H7 | 329 | 322 | 2.1% | 41.3% | -0.074 | -23.84 | 46.36 | +6.2 / -3.2 / -26.9 | 46.6% (0.9888) | 49.2% (0.6759) | 51.4% (0.8712) |
| H7X | 329 | 313 | 4.9% | 44.1% | -0.005 | -1.50 | 43.11 | -4.2 / -4.3 / +7.0 | 53.4% (0.087) | 50.8% (0.6455) | 48.6% (0.3761) |
| H7P | 337 | 327 | 3.0% | 40.7% | -0.144 | -47.05 | 54.74 | -14.7 / -3.2 / -29.2 | 47.0% (0.994) | 47.5% (0.8132) | 50.7% (0.9284) |

Hit rate is the share of calls whose side matched the price move after 1, 4 and 24 hours; the p-value is a permutation test (sides shuffled on the same decision times). Constant long and constant short sit at about 50%, as they should.

## Reality check and verdict

White's reality check over the 12 variants (daily dollars, both coins pooled, stationary bootstrap, 5,000 resamples, mean block 5 days): **p = 0.7451**; best variant by mean daily dollars is **E3** (+0.14 $/day).

| Pass-rule test | Result |
|---|---|
| Reality check p below 0.05 | no (0.7451) |
| Mean per filled call positive after costs | yes |
| At least 30 filled calls | yes |
| Latest third positive | yes |

**Verdict: No variant passes the preregistered walk-forward rule. Nothing is added; FHF, BBC and FZE stay frozen.** E3 is positive in each third, but a best-of-12 result of this size is what chance produces about three times in four (p = 0.7451), so it is not evidence of an edge. No hit rate survives the Bonferroni cut over 36 tests (the smallest permutation p is 0.087, H7X at 1 hour). The persistent-vote and herd-follow variants (PV, PVF, H7, H7P) lose money on this year of data; the herd-fade H7X is close to flat. No forward paper rule is added.

## What this does and does not say

- It is a much larger sample than the six-day test (hundreds of calls per variant instead of a dozen), and the herd is rebuilt without looking forward, so the earlier look-ahead is removed.
- The herd is a cruder screen than the live one (no equity, no full scoring), and the candles are the repository's 1-minute data rolled up, not the candle API the live grader uses. A rule that needed the full live herd could still behave differently, which is why the live forward test continues unchanged.
- Entry-copy with at least 3 members (E3) is the only variant with a positive total after costs and a drawdown below the baselines; it is recorded as a lead, not a result. Testing it again on new data (the repository stops at 17 Nov 2026) is the only way to learn more, and it would need its own preregistration.

## Rerun

`python -m research.wf_extract --jobs 4` (resumable, skips finished days) then `python -m research.wf_run --funding` and `python -m research.wf_run`.
