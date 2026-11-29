# Second Hugging Face pass: results

Preregistration: [`fastbt-hf2-prereg.md`](fastbt-hf2-prereg.md), pushed before any of this was run (commit 0cfdfa8). Code: `research/wf_flow.py` (taker flow and liquidations per 15-minute bucket from the public Hydromancer fills), `research/wf_hf2.py` (TimesFM forecasts, variants, statistics). Output: `data/wf_hf2.json`. The first run is the run reported here; nothing was tuned.

## Results (335 trading days, 18 Dec 2025 to 17 Nov 2026, HYPE and SOL pooled, $100 account, live call spec, after fees, slippage and funding)

| Variant | Signals | Filled | Void | Win | Per call $ | Total $ | Max drawdown $ | Parts $ | Hit 1h (p) | Hit 4h (p) | Hit 24h (p) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CL | 668 | 641 | 4.0% | 42.1% | -0.094 | -60.08 | 82.67 | -15.5 / -5.4 / -39.2 | 49.2% (1.0) | 48.4% (1.0) | 50.1% (1.0) |
| CS | 668 | 642 | 3.9% | 43.0% | -0.079 | -50.79 | 97.28 | -36.7 / -11.1 / -3.1 | 50.8% (1.0) | 51.6% (1.0) | 49.9% (1.0) |
| OF | 381 | 369 | 3.1% | 40.7% | -0.246 | -90.67 | 94.45 | -43.6 / -23.7 / -23.4 | 50.7% (0.4399) | 43.5% (0.9976) | 49.6% (0.6081) |
| OFX | 381 | 364 | 4.5% | 42.9% | -0.062 | -22.66 | 52.74 | -3.6 / +2.6 / -21.6 | 49.3% (0.6395) | 56.5% (0.0054) | 50.4% (0.4731) |
| LQF | 254 | 249 | 2.0% | 36.9% | -0.368 | -91.55 | 103.29 | -38.9 / -33.2 / -19.4 | 49.8% (0.6237) | 50.2% (0.5355) | 44.9% (0.957) |
| LQC | 254 | 250 | 1.6% | 47.2% | +0.044 | +10.98 | 22.72 | +7.2 / +12.7 / -8.9 | 50.2% (0.4805) | 49.8% (0.5689) | 55.1% (0.0704) |
| TF | 581 | 568 | 2.2% | 38.9% | -0.244 | -138.65 | 147.13 | -66.9 / -55.7 / -16.0 | 47.4% (0.9014) | 48.7% (0.753) | 46.5% (0.9554) |
| TFX | 581 | 562 | 3.3% | 45.4% | -0.006 | -3.54 | 36.98 | -13.9 / +24.9 / -14.5 | 52.6% (0.1276) | 51.3% (0.3077) | 53.5% (0.0618) |

Variants: OF follow taker-flow imbalance (z of the last hour at least 2); OFX fade it; LQF buy after long liquidations and sell after short liquidations (99th percentile of the last 7 days and at least $50,000); LQC the opposite; TF follow the TimesFM 2.5 zero-shot 4-hour forecast (z at least 1 over the last 168 forecasts); TFX the opposite; CL and CS constant long and short on the first decision of each day. Hit-rate p-values are permutation p-values, not corrected.

## Verdict

White's reality check over the 8 variants: **p = 0.9908**; the best variant by mean daily dollars is **LQC** (+0.033 $/day, +$10.98 over 250 calls) and its latest third is negative (-$8.86), so it fails the pass rule on two counts. **No variant passes. Nothing is added; FHF, BBC and FZE stay frozen.**

- **TimesFM zero-shot:** following the forecast loses (-138.65, hit rates below 50% at every horizon); doing the opposite is flat (-3.54). As expected, no information.
- **Liquidation cascade:** buying after long-liquidation flushes (LQF) loses -91.55; continuation (LQC) is slightly positive but not in the latest third and not significant.
- **Order-flow imbalance:** following the flow loses (-90.67). Fading it (OFX) is called the right way after 4 hours 56.5% of the time on 382 calls (uncorrected permutation p = 0.0054), which is the one number here worth a second look; with 24 hit-rate tests the Bonferroni limit is 0.0021, so it does not clear it, and OFX loses -22.66 after costs under the live call spec (stop 3 ATR, targets 2R and 4R, 24 hours). It is a lead, not a result; it would need its own preregistration on data after 17 Nov 2026.

## Limits

One foundation model and one setting each; Kronos and Moirai-2 were not run (see the preregistration). Decisions are hourly. The 99th-percentile liquidation trigger and the z thresholds were fixed in advance and are not the only reasonable choices; trying others now would be tuning on this sample.
