# entry_copy floor (paper / untested, not advice)

`entry_copy` fires when two or more verified or persistent wallets open the same side within 60 minutes and none the other. Many of these are tiny.

Floor, fixed before the replay (`research/entry_copy_floor_replay.py`, result `data/entry_copy_floor_replay.json`):

1. Combined fresh notional of the same-side entries in the 60 minutes before the alert is at least $100k.
2. At least one of them is a persistent or verified wallet (true for every entry_copy alert by construction).
3. The stable meter label (`research/label_stability.py`) for that coin does not point the other way. NEUTRAL is no conflict.

Live: `research/signals_now.py` adds `combined_usd`, `floor` and `plan` (entry, stop, TP1, TP2; half off at TP1, then stop to entry) to each entry_copy alert. Alerts below the floor are still listed, tagged "below the floor, not a signal", so the append-only log stays complete.

## Replay on the 67 stored entry_copy alerts (29 Nov to 8 Dec 2026)

Outcome = direction of the mark move after 4 h and 24 h, before costs.

| Set | Alerts | 4 h hit | 4 h mean move | 24 h hit | 24 h mean move |
| --- | --- | --- | --- | --- | --- |
| All entry_copy (before) | 67 | 44.6% (65 scored) | -0.33% | 50.0% (56 scored) | -1.07% |
| Combined >= $100k only | 18 | 29.4% (17) | -1.12% | 46.7% (15) | -1.50% |
| No stable-label conflict only | 66 | 45.3% (64) | -0.30% | 50.9% (55) | -0.84% |
| Full floor (after) | 18 | 29.4% (17) | -1.12% | 46.7% (15) | -1.50% |
| Full floor and stable label agrees | 1 | 0% (1) | -0.11% | 100% (1) | +5.77% |

## Honest reading

The floor cuts the alert count by 73% (67 to 18), but the alerts it keeps did worse, not better: 4 h hit rate 29% against 45%. Bigger fresh entries were followed by moves against the copied side in this sample. So the floor reduces noise, but it does not make entry_copy a better signal, and entry_copy should not be sent as a signal on its own. The stable label was NEUTRAL at 60 of the 64 alerts where it is known, so the direction check rarely bites.
