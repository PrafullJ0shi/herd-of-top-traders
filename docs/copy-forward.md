# Copy-forward test: implementation notes

The preregistration is `docs/copy-forward-prereg.md` and is frozen. This file only describes the code. Paper and untested, not advice. No result is read here.

## Commands

- `python -m research.copy_forward --log` appends HYPE and SOL position changes for the frozen copy set, as already hooked from `scripts/publish_pages.sh`.
- `python -m research.copy_forward --status` prints counts of logged rows and entry events only.
- `python -m research.copy_forward --evaluate` runs the trade engine and the pass rule in the prereg. It exits with `Not before 1 Apr 2027 00:00 UTC (preregistered first read).` and writes no `data/copy_forward/result.json` if called before that instant. After that date it may print a verdict; before 30 Jun 2027 a variant with fewer than 30 closed trades is "not enough trades".

## Engine (matches the prereg)

Market entry at the open of the first 15-minute Hyperliquid bar that starts at least one minute after detection. Stop 1.5 ATR(14) of completed hourly bars from the entry (1R). TP1 at 2R (half off, stop of the rest to entry), TP2 at 4R, time stop 48 hours, stop first when a bar touches both. Fee 0.045% per side on the entry and every exit leg; slippage on entry, stop and time exits (HYPE 0.03%, SOL 0.02%); hourly funding on open notional. At most one trade per coin per UTC day (day of entry) and one open trade per coin. Still-open trades are not counted. Prices and funding are fetched from the public Hyperliquid candle and funding endpoints at read time, not from the 19 Oct–17 Nov 2026 fill files.

A later bug fix belongs in this file; the simulation is then rerun unchanged from the start. The prereg itself is not edited.
