# Second Hugging Face pass: preregistration

Written and pushed **before any of the three methods below was built into a signal or run**. Same discipline as `fastbt-walkforward-prereg.md`: nothing here may change after the first run; a code bug may be fixed and the run repeated unchanged, with the fix recorded in the results document.

## What was looked at

| Source | What it has | Used? |
|---|---|---|
| Hydromancer Reservoir, `fills_perp` (CC BY 4.0) | every perp fill with taker flag, direction, `is_liquidation`, `liquidation_method`, 365 days | **yes**: order flow and liquidations come from it, so no new download source |
| Hydromancer Reservoir, `liquidations` (monthly), `orderbooks_perps`, `snapshots`, `adl`, `twap_fills` | liquidations with addresses; order-book snapshots on 338 days | not used: the same liquidations are already flagged in `fills_perp`; order books are too large for the time available |
| `ironflow/hyperliquid-liquidations` (CC BY-NC 4.0) | liquidation events, no wallet addresses, to 31 Jul 2026 | not used: non-commercial licence, shorter span, no benefit over Reservoir |
| `QuantFeatures/hyperliquid-features` | hourly and 10-minute features for six coins including HYPE, no SOL | not used: no SOL, sample only |
| Ironflow wallet labels (API) | top-100 whales and smart money, vaults | not used: an API, current labels only, no point-in-time history; the herd screen in `fastbt-walkforward-prereg.md` already labels wallets point-in-time |
| Hyperliquid funding | already used (`research/fastbt.py`) | already in every test |
| Kronos (`NeoQuasar/Kronos-small`, `-base`, MIT) and Moirai-2 (`Salesforce/moirai-2.0-R-small`) zero-shot | time-series foundation models | **not run**: one foundation model is enough for this pass and TimesFM installs and runs on this CPU box in seconds; an independent April 2026 write-up found both no better than a last-value forecast on BTC 1-hour bars, which is a reason to put them last, not a result of ours |
| TimesFM 2.5 (`google/timesfm-2.5-200m-pytorch`, Apache-2.0) zero-shot | forecasts of the next 4 hours from 512 candles | **yes** |

## Data and frame

The same 335 trading days as the walk-forward (18 Dec 2025 to 17 Nov 2026), HYPE and SOL pooled, the same live call spec, costs, funding and reality check. A **decision** is the close of each full hour from 01:00 to 23:00 UTC (23 a day); the first qualifying decision of the UTC day is the call, at most one per coin per day. (Hourly instead of 15-minute decisions keeps the foundation-model run to about 16,000 forecasts.) Everything a signal uses ends at the decision time.

From the fills, per coin and 15-minute bucket: taker buy dollars and taker sell dollars (rows with `crossed = true`; the row's side is the taker's side), dollars of long positions liquidated (`is_liquidation` with side sell) and of short positions liquidated (side buy). Candles are the 15-minute roll-up already used.

## The three methods and eight variants (frozen)

1. **Order-flow imbalance.** I = (taker buys - taker sells) / (taker buys + taker sells) over the last hour (4 buckets). z = (I - mean) / standard deviation of the same quantity over the previous 7 days (sampled every 15 minutes, 672 values, ending at the decision). **OF**: long when z >= 2, short when z <= -2 (follow the flow). **OFX**: the opposite side (fade the flow).
2. **Liquidation cascade.** L_long and L_short = dollars liquidated in the last hour. A side triggers when its L is at or above the 99th percentile of the same quantity over the previous 7 days (sampled every 15 minutes) and at least $50,000. If both trigger, the larger one counts. **LQF** (fade the flush): after long liquidations go long, after short liquidations go short. **LQC** (continuation): after long liquidations go short, after short liquidations go long.
3. **TimesFM zero-shot.** At each decision, the last 512 15-minute closes go into TimesFM 2.5 (200M, CPU, normalised inputs, flip invariance on, positive-series inference on, horizon 16 steps = 4 hours). r = median forecast at step 16 divided by the last close, minus 1. z = (r - mean) / standard deviation of r over the previous 168 hourly decisions (forecasts start 11 Dec 2025 so the first trading day has a full history). **TF**: long when z >= 1, short when z <= -1. **TFX**: the opposite side.
4. **Baselines**: CL and CS, constant long and constant short on the first decision of each day (01:00 UTC).

Eight variants in all; White's reality check covers all eight. No thresholds, windows, horizons or decision times will be tried beyond those written above.

## Metrics and pass rule

As in the walk-forward: filled calls, void rate, total and mean dollars, maximum drawdown, totals of the three parts (first 111 days, next 112, last 112), hit rate of the called side after 1, 4 and 24 hours with a permutation p (Bonferroni over 8 variants x 3 horizons = 24 tests), and White's reality check (daily dollars, stationary bootstrap, 5,000 resamples, mean block 5 days). Pass rule for the best variant by mean daily dollars: reality check p below 0.05, mean per filled call positive after costs, at least 30 filled calls, latest part positive. If one passes it is added as a forward paper rule `HF2-<variant>-v1`, graded only on calls made after that commit, and described only as "passed a walk-forward". If none passes nothing is added; FHF, BBC and FZE stay frozen either way.

## Limits stated up front

Foundation-model forecasts of a random-walk-like series carry little information, and the prior from published tests is that they will not beat a last-value forecast, so the expected result for TF is nothing. Order-flow and liquidation signals are known to work over seconds to minutes; at one-hour decisions with a 24-hour trade and costs that is not where they are strongest. The test is whether anything survives costs at the live call's horizon.
