# Copying verified traders' new entries: forward test, preregistration

Written 2 Dec 2026, about 16:05 IST (UTC+5:30), before any entry was logged for this test and before any copy trade was simulated. Nothing below may change after this commit. A code bug may be fixed; the fix is written in `docs/copy-forward.md` and the simulation is rerun unchanged from the start. Paper and untested, not advice.

## Why a forward test

Every earlier check of "follow the verified traders" used fill files that end on 17 Nov 2026 (`docs/edge-v3.md`, `docs/edge-v4.md`, `docs/edge-v5.md`, the persistence checks). That window is used up. This test uses only entries that happen after this commit, read from the live position snapshots the box already takes every cycle (`data/fastbt_cache/signals_state.json`, clearinghouseState of each wallet). No fill file is used.

## The copy set (frozen once, right after this commit, by `research/copy_forward.py --freeze`)

The wallets in `research.signals_now.tracked()` (strict real_human traders who traded HYPE or SOL recently, read at least every 12 minutes), minus any wallet that meter v3 leaves out as market-maker/hedging or fake/automated (`docs/meter-v3-prereg.md`). The list and its SHA-256 go to `data/copy_forward/frozen.json`. No wallet is added or removed later. Maker or limit-order use is never a reason to leave a wallet out.

## What is logged

Each cycle, for each copy-set wallet whose position was read, `research/copy_forward.py --log` appends a row to `data/copy_forward/pos.jsonl` when the HYPE or SOL position changed since the last logged row (sign change, or size change above 5%): read time, wallet (short hash only in any public output), coin, signed USD notional. Nothing else.

## Entry events (HYPE and SOL only)

An **entry** is a logged change where the wallet's notional goes from under $100 (flat) to at least $2,000 on one side, or flips side to at least $2,000 on the new side. Detection time = the position read time. A wallet that already holds when the set is frozen produces no event until it goes flat first.

## Variants (3; nothing else is a candidate)

- **K1** copy every entry, same side.
- **K2** copy only when at least 2 different wallets enter the same coin on the same side within 60 minutes; the trade starts at the second wallet's detection.
- **K3** copy only entries of at least $20,000.

## Trade engine (same costs as edge v6)

Market entry at the open of the first Hyperliquid 15-minute bar that starts at least 1 minute after the detection time. Stop 1.5 ATR(14) of completed 1-hour bars from the entry (1R). TP1 at 2R: half off, the stop of the rest moves to entry. TP2 at 4R. Time stop 48 hours. Stop first when a bar touches both. Fee 0.045% per side on the entry and every exit leg; slippage on entry, stop and time exits HYPE 0.03%, SOL 0.02%; real hourly funding on open notional. At most 1 trade per coin per UTC day (day of entry), one open trade per coin. HYPE and SOL pooled per variant. Trades still open are not counted until they close. Prices and funding come from the public Hyperliquid candle and funding endpoints at read time.

## Reads and pass rule

- **First honest read: 1 Apr 2027** (first run on or after that UTC date). A variant needs at least 30 closed trades to be judged; with fewer it is "not enough trades" and is read again every 2 weeks. **Final read 30 Jun 2027**; below 30 closed trades then is dead.
- A variant passes only if all hold: at least 30 closed trades; mean R > 0; total net % > 0 after all costs; total R > 0 in each chronological half of its trades; one-sided stationary-bootstrap p of daily R < 0.05 / 3 (mean block 5 days, 5,000 resamples, seed 11); random-timing permutation p < 0.05 (same number of trades per coin and sides at random times in the window, same engine and day rule, 500 repetitions, seed 17); and the family White reality check p < 0.05 and Hansen SPA p < 0.05 over the 3 daily-R series (2,000 resamples, block 5, seed 13).
- The simulation code (`research/copy_forward.py --evaluate`) is committed before 1 Apr 2027 and refuses to print a verdict before that date. Counts of logged entries may be shown on the site before then; no result is read.

## What happens next

Pass: frozen as a paper rule `CP-<variant>-v1`, forward-tracked, described as "passed a forward test", never as "profitable". No pass by 30 Jun 2027: written up as a dead end with every number.
