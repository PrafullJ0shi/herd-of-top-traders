# Edge v6: preregistration (crowd and open-interest positioning across exchanges, forward only)

Written and committed **before any v6 rule was computed on any data** (1 Dec 2026, IST). Nothing in this file may change after the commit. A code bug may be fixed; the tracker is then rerun unchanged from the start of the test window and the fix is written in `docs/edge-v6.md`. Paper and untested, not financial advice. A copy is kept at `docs/edge-v6-prereg.md`.

## Why v6

Edge v5 (`docs/edge-v5.md`) found no edge. The only family with positive dev results was crowd and open-interest positioning (v5 A, B, F), measured on Hyperliquid alone, and the old holdout (Aug to Nov 2026) has been used by v3, v4 and v5. v6 measures the same kind of positioning **across exchanges** and tests it **only on data after 17 Nov 2026**, which no earlier round has used for any rule.

## Data (fixed)

Collected by `research/xex_collector.py` into `data/xex/xex.sqlite` from public keyless APIs. Reachable from the box: OKX, Gate, Bitget, Hyperliquid. Binance (HTTP 451) and Bybit (HTTP 403) are blocked from this location and are not used; Coinalyze needs an API key and is not used.

Inputs used by the rules (all hourly, `period = 1H`, timestamp = period start):
- OKX `HYPE-USDT-SWAP`, `SOL-USDT-SWAP`: open interest in USD (`oi_usd`), long/short account ratio (`acct_ratio`), top-trader long/short position ratio (`top_pos_ratio`), settled funding (`funding`).
- Gate `HYPE_USDT`, `SOL_USDT` (`contract_stats`, 1h): `open_interest_usd`, `lsr_account`, `top_lsr_size`, `long_liq_usd`, `short_liq_usd`, settled funding.
- Hyperliquid: 15-minute candles (prices for every trade), hourly funding history (funding charged on trades and used in X6).

Logged but **not** used by any v6 rule: all 5-minute series, Bitget, OKX liquidation orders, OKX taker volume, Hyperliquid open-interest snapshots, Binance and Bybit predicted funding from Hyperliquid's `predictedFundings`.

**Point in time.** A row with period start T and length P is usable only from T + P + 5 minutes. Decisions are made at the close of the Hyperliquid 15-minute bar that starts at each full hour H (decision time H:15); at that time the latest usable hourly row is the hour starting H-1. Settled funding is usable from its settlement time. Trailing windows use the 720 hourly values (30 days) before the decision; a window needs at least 600 non-missing values, otherwise no signal.

## Test window

Decisions from **18 Nov 2026 00:00 UTC** onward. Data before that date is used only to fill the trailing 30-day windows. The 18 Nov to 1 Dec 2026 part of the window is already in the past at commit time but has never been used to design or run these rules; it is computed for the first time by the tracker after this commit. No v6 rule is run on data before 18 Nov 2026 for any purpose.

## Shared definitions

- z of a series at hour h: (x_h - mean) / sd over the trailing window. For ratios, x = ln(ratio).
- Composite z: the mean of the OKX z and the Gate z; both must exist.
- Trailing percentile: the share of trailing-window values at or below the current value.
- Edge-triggered: a signal fires on the first decision at which a condition turns true.
- 4h price move: HL close at the decision bar vs the close 16 bars earlier.

## Rules (6 variants; nothing else is a candidate)

- **X1 Crowd account ratio fade.** Composite z of the account long/short ratio (OKX `acct_ratio`, Gate `lsr_account`). z >= +2 -> short; z <= -2 -> long.
- **X2 Top traders against the crowd.** d = composite z of the top-trader position ratio (OKX `top_pos_ratio`, Gate `top_lsr_size`) minus composite z of the account ratio. d >= +2 -> long; d <= -2 -> short (follow the top traders).
- **X3 Cross-venue OI build-up fade.** OI = OKX `oi_usd` + Gate `open_interest_usd`. g = OI(h) / OI(h-4) - 1. g at or above its 99th trailing percentile -> trade against the sign of the 4h price move.
- **X4 Cross-venue OI flush fade.** g at or below its 1st trailing percentile -> trade against the sign of the 4h price move.
- **X5 Liquidation continuation.** Gate `long_liq_usd` of the last usable hour at or above its 99th trailing percentile and above $0 -> short; `short_liq_usd` likewise -> long. If both fire, no signal.
- **X6 Funding spread fade.** s = HL latest hourly funding minus the mean of OKX and Gate latest settled funding, each converted to an hourly rate (rate divided by the hours between its last two settlements). s at or above its 95th trailing percentile -> short; at or below its 5th -> long.

## Trade engine (Prafull's style, same as v5 "PXL")

- Limit order at the decision bar's close - side x 0.25 ATR(14) of completed HL 1-hour bars, valid for the next 4 fifteen-minute bars. It fills in the first bar whose low is strictly below (long) or high strictly above (short) the limit, at the limit or at that bar's open if the open is already through. Unfilled orders expire.
- Stop 1.5 ATR from the fill (1R). TP1 2R: half off and the stop of the rest moves to entry. TP2 4R. Time stop 48 hours. Stop first when a bar touches both. Targets start the bar after the fill.
- Fee 0.045% per side on the entry and every exit leg; slippage on stop and time exits HYPE 0.03%, SOL 0.02%; real HL hourly funding on open notional.
- At most 1 trade per coin per UTC day (day of the fill), one open trade or pending order per coin. HYPE and SOL pooled per variant. Trades still open are not counted until they close.

## Reads and pass rule

- **First honest read: 15 Jan 2027** (the first tracker run on or after that UTC date, about 8 weeks of test window). A variant needs **at least 30 closed trades** to be judged; with fewer it is "not enough trades" and is read again every 2 weeks. **Final read: 31 Mar 2027**; anything below 30 closed trades then is dead.
- A variant passes only if all hold on the test window: at least 30 closed trades; mean R > 0; total net % > 0 after all costs; total R > 0 in each chronological half of its trades; one-sided stationary-bootstrap p of daily R < 0.05 / 6 (mean block 5 days, 5,000 resamples, seed 11); random-timing permutation p < 0.05 (same number of trades per coin and sides at random decision times in the window, same engine and day rule, 500 repetitions, seed 17); and the family White reality check p < 0.05 and Hansen SPA p < 0.05 over all 6 daily-R series (2,000 resamples, block 5, seed 13).
- Results between reads are logged to `data/edge_v6_forward.json` and may be looked at, but no rule, threshold or variant changes because of them, and no variant is read as passing before 15 Jan 2027.

## What happens next

- Pass: frozen as a paper rule `EV6-<variant>-v1`, forward-tracked; no pings to Prafull; described as "passed a forward test", never as "profitable".
- No pass by 31 Mar 2027: v6 is written up as a dead end with every number.
