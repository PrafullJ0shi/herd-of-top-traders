# Meter v3 (real human traders only): preregistration

Written 2 Dec 2026, about 15:10 IST (UTC+5:30), before any v3 score was computed on any data. Nothing below may change after this commit. A code bug may be fixed; the fix is written in `docs/meter-v3.md` and the log is rebuilt only from readings already stored. Paper and untested, not advice.

v1 (`docs/meter-prereg.md`) stays the live meter and is not changed. v3 is shown beside it.

## Why v3

The v1 score mixes 16 inputs: market inputs (funding, open interest, trend) and several herd groups, one of which (the live herd) is not limited to screened wallets. v3 asks a narrower question: what do only the real human traders found in the whole scanned universe (about 1.86M wallets in `data/universe/fastscan.sqlite`) hold right now, after market makers and fake accounts are taken out?

## Who votes

Start: every row of `data/universe/fastscan.sqlite` (the universe).

1. Only wallets that passed the existing funnel count: status `real_human` or `probable`. Nothing new is added to the screens; the screens themselves are unchanged.
2. Then these are taken out, using the reasons the existing screens already store (`hreason`, `nreason`, first word):
   - **Market maker or hedging account:** `market_maker`, `mm_two_sided`, `mm_tiny_edge`, `mm_fill_rate`, `fill rate`, `hedger`. These are about two-sided quoting, cancel-heavy order flow and hedged books. They are not about limit orders.
   - **Fake or automated account:** `scheduled_bot`, `bot_sizes`, `API-like sizes`, `no sleep gap`, `wash`, `cash_flow` (deposit and withdrawal games).
3. **Maker and limit-order use is never a reason to take a wallet out and never lowers its weight.** No input below looks at maker share.

The universe counts reported with v3 (excluded as market maker, excluded as fake, still unscreened, did not qualify for other reasons, remaining) are counted from the same table: a row is "market maker" or "fake" if its stored first reason is in the lists above (or, for wallets decided by the bulk file pass, the bulk `market_maker_economics` and `wash` flags in `data/universe/bulkscan.json`, reported separately because the table does not keep a per-row reason for them).

## Inputs (only these three; no market inputs)

Positions come from the cached all-verified read in `data/fastbt_cache/signals_state.json` (clearinghouseState, refreshed by `research/signals_now.py`). A wallet counts only if its read is at most 90 minutes old. A position under $100 is flat.

1. **Count:** 2 x p_long - 1 among holders of the coin; needs 3 or more holders.
2. **Size, capped:** net USD / gross USD, each wallet's position capped at $500k so one account cannot carry the reading; needs $50k gross after the cap.
3. **Quality-weighted count:** sum(q x side) / sum(q) among holders, q = the wallet's stored quality weight `q` in the fastscan table (1 when missing). Quality never uses account or position size.

Score = 100 x mean of the inputs that have data. If fewer than 70% of the voting wallets have a read under 90 minutes old, there is no score this cycle. BUY at +30 or more, SELL at -30 or less, NEUTRAL between. No volatility multiplier.

## Forward test

- Every reading is appended to `data/meter_v3/readings.jsonl`. Calls go to `data/meter_v3_log.json` with the v1 trade plan and grader unchanged (`research/meter.py` `_plan`, `sim`, `scorecard`): entry at the mark, stop 3 x ATR14(1h) capped as in v1, half at TP1 (2R) and the stop to entry, rest to TP2 (4R), time stop 48 hours, one open call per coin, 4-hour pause after an exit, v1 costs.
- Window: from this commit on. Nothing before it exists (there is no position history for this voter set), so there is no backtest and no holdout.
- **First read: 1 Mar 2027.** Needs at least 30 closed calls (HYPE and SOL pooled). With fewer: "not enough calls", read again every 2 weeks; **final read 31 May 2027**, below 30 then means dead.
- **Pass (all must hold):** at least 30 closed calls; mean R > 0; total R > 0 in each chronological half of the calls; one-sided bootstrap p of mean R < 0.05 (10,000 resamples, seed 5); and the actual total R above the 95th percentile of 1,000 placebo runs that keep each call's time and plan but draw its side at random (seed 7).
- Until it passes, v3 is labelled "paper / untested" on the site, does not trigger any ping, and is never called an edge.
