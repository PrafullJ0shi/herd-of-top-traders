# Preregistration: Hugging Face time-series and tabular models

Date locked: 30 Nov 2026, 16:25 IST (UTC+5:30), written before the first run of these variants.

This note freezes three model-based variants that use official Hugging Face checkpoints already in this environment, or TabPFN if it can be imported before the run starts. No model is fine-tuned on the out-of-sample or fresh windows. Costs, funding, post-only limits, one call per coin per UTC day, a $100 account at 10x and $2 risk, stop 3 ATR (1h), take-profits at 2R and 4R with half each, stop to breakeven after the first take-profit, and a 24-hour expiry are the same as the live call and `research/fastbt.py`.

Moirai / uni2ts is not in the environment and is not part of this frozen family. It will not be added after seeing results.

## Windows and decision time

- **Period A / in-sample (TabPFN fit only):** 19 Oct 2026 00:00 UTC through 2 Nov 2026 23:59 UTC.
- **OOS:** 3 Nov 2026 00:00 UTC through the end of the public fill files (17 Nov 2026).
- **FRESH:** after the public fill files, using the same market cache as fastbt, for as long as that cache covers.

For every variant, a decision is taken at the close of the last 15-minute bar of the previous UTC day (decision time 00:00 UTC). At most one call per coin per UTC day. The 1-hour close series and every feature used at that time are taken only from bars and funding records that have already closed.

## Variants

**HF-TS-1 — TimesFM 2.5 200M, zero-shot.** Official checkpoint `google/timesfm-2.5-200m-pytorch`. Context: the most recent 512 1-hour closes (or fewer if the series is shorter). Horizon: the next 4 hourly closes. If the forecasted 4-hour return (last forecasted close / last observed close − 1) has absolute value of at least 0.5%, take that side. No fine-tuning.

**HF-TS-2 — Chronos-2, zero-shot.** Official checkpoint `amazon/chronos-2`. Same decision time, context length, horizon, 0.5% threshold and execution spec. The point forecast is the mean of the predicted trajectories. No fine-tuning.

**HF-TAB-1 — TabPFN, fit on period A only.** If `tabpfn` cannot be imported when the run starts, or it cannot fit because a license acceptance or model weight download is required and is not available, this variant is skipped and the skip is recorded; the family reality check then uses the remaining variants. Features at each 1-hour close, from data up to that close only: 1-hour, 4-hour and 24-hour close-to-close returns; 1-hour ATR divided by price; hourly funding; the rank of that funding rate in the previous 168 hours; verified-herd p_long and voter count on that coin (the current verified set, so membership look-ahead on OOS is declared, the same caveat as fastbt). Label on period A: sign of the next 4-hour close-to-close return; zero-return rows are dropped. The classifier is fit once on every 1-hour close in period A, both coins. On OOS and FRESH it is not refit. At the daily 00:00 decision, if the predicted side has probability of at least 0.60, take that side with the same execution spec.

## Pass rule

The primary test is FRESH. A variant passes only if, on FRESH:

- mean $100 outcome is positive after fees, slippage and funding,
- at least 15 filled trades,
- the latest third of that segment is also positive,
- and White's reality check, applied to the family of these variants (each variant is one daily PnL series, HYPE and SOL added on the same day when both trade), has p below 0.05.

Failure of any one of those is a fail. OOS is reported in full, including costs, but is not enough to claim an edge. If FRESH has fewer than 15 filled trades, the variant fails for an insufficient sample. If every variant fails, the write-up says so and no paper rule is added.

Past fastbt, scalp, asymmetric, walk-forward, wallet-profile, top-consistency, and profitability-idea tests that already failed stay failed.
