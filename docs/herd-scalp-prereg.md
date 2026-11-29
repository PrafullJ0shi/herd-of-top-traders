# Herd scalp: preregistration (written 29 Nov 2026, about 14:55 IST, before any trade of these rules was simulated)

Status: frozen. Nothing below changes after the first backtest run. If a rule or number has to change, the change is a new, separately named version tested on data it has not seen.
Paper and untested, not financial advice.

## Idea
The persistent-herd lean (the kind the SOL short at 13:17 IST on 29 Nov was) is the direction. A low-timeframe trigger decides when to enter, so the stop is small and the trade is manageable.
The direction filter is not the new claim; whether the entry timing adds anything after costs is.

## What can and cannot be tested here
- History: 335 days (UTC 18 Dec 2025 to 17 Nov 2026), HYPE and SOL, 15 minute candles rebuilt from public fills (no volume), hourly funding from the API, point-in-time herd from the same public fills (same herd rules as `docs/fastbt-walkforward-prereg.md`: ranked on the 30 days before each day, "persistent" = net PnL over the prior 7 days above zero).
- Not testable on this history: 5 minute triggers (no 5 minute history that old), VWAP (no volume), the cluster's visible stops/TPs and its average entry (only known live). These may appear as information in live setups but are not part of the tested rule.
- Look-ahead risk: herd membership each day uses only the 30 days before; positions are as of the last 15 minute close before the decision. The live "persistent" set (wallets up over 18 to 23 Nov) is a different, cruder definition. The backtest therefore tests the idea, not the exact live set.

## Common rules (all variants)
- Coins: HYPE, SOL. Decision at each 15 minute close.
- Bias: persistent herd members holding at least $100 of the coin, at least 3 of them; long share >= 70% gives LONG bias, <= 30% gives SHORT bias; otherwise no trade.
- Funding veto: no trade when funding is at its own 7-day extreme (90th/10th percentile of 168 hourly records) on the side the bias is on (the bias side pays).
- At most 2 trades per coin per UTC day, one open at a time per coin; no new trade while a trade or unfilled limit is open.
- ATR = 14-bar simple mean of true range on 15 minute bars, measured at the trigger bar.
- Entry: limit at the trigger bar's close, valid for the next 2 bars; fills only if a later bar trades through it (long: low < limit; short: high > limit). Unfilled counts as void, no cost.
- Size: risk $2 on a $100 account, notional = 2 / stop distance (fraction), capped at 10x ($1,000).
- Exits: half at TP1 (limit). After TP1 the stop moves to the entry price. The other half is stopped by a trailing stop that sits TRAIL x ATR from the best price reached after TP1, using the previous bar's extreme (no intrabar look-ahead). Time stop: close at the 16th bar after entry (4 hours).
- If a bar touches both the stop and a target, the stop is taken first. TP1 is not checked in the entry bar; the stop is.
- Costs: maker 0.015% on entry and TP fills, taker 0.045% on stop and time exits, slippage on taker exits HYPE 0.03%, SOL 0.02%; hourly funding charged at the real rates for the hours held (longs pay positive rates).

## Variants (3, frozen)
- SP-A, EMA pullback: EMA20 and EMA50 of 15 minute closes. LONG: EMA20 > EMA50, trigger bar low <= EMA20, close > EMA20 and close > open. SHORT mirrored. Stop 1.25 x ATR from the entry. TP1 at 1.5R. TRAIL = 1.5 x ATR.
- SP-B, structure break: swings are 2-left/2-right fractals, confirmed 2 bars later, looked for in the last 48 bars. SHORT needs the latest confirmed swing high lower than the one before (lower high) and the trigger bar to close below the latest confirmed swing low while the previous close was at or above it. LONG is the mirror (higher low, close above the latest swing high, first close above). Stop beyond the latest confirmed opposite swing (swing high for a short) by 0.1 x ATR, with the distance clipped to between 0.8 and 2.5 x ATR. TP1 at 2R. TRAIL = 1.5 x ATR.
- SP-C, wick sweep and reclaim: LONG when the trigger bar's low is below the lowest low of the previous 8 bars, its close is back above that prior lowest low, and close > open. SHORT mirrored. Stop beyond the wick extreme by 0.1 x ATR, distance clipped to 0.8 to 2.5 x ATR. TP1 at 1.5R. TRAIL = 1.5 x ATR.

## Pass rule (all must hold, evaluated once on the 335 days, pooled HYPE + SOL, best of the 3 by total net PnL)
1. White's reality check over the 3 variants' daily PnL series (stationary bootstrap, mean block 5 days, 5,000 resamples): p < 0.05.
2. Total net PnL after costs > 0 and mean per filled trade > 0.
3. At least 60 filled trades.
4. PnL of the latest third of the days (days 224 to 335) > 0.
5. Beats a random-direction control: same bias-on bars, same trigger geometry mirrored at random, same exits and costs, direction chosen by a fair coin per bar, 200 runs (seed 7); the variant's total must exceed the control's 95th percentile.
If it passes, it becomes a forward paper rule only ("herd scalp"), not a proven edge. If it fails, the live setups stay labelled untested and no rule is added.

## Forward
From 29 Nov 2026 the live generator in `research/signals_now.py` emits setups from the same rules (15 minute triggers only; 5 minute is informational). Every setup that triggers is appended to `data/scalp_log.json` (append-only, never edited) and scored by replaying the same exit logic on the 15 minute candles after it. Forward evaluation is on 28 Feb 2027 or at 60 forward filled trades, whichever is later. Same pass rules 2 and 3 plus a binomial/permutation check against random direction on the forward bars.
