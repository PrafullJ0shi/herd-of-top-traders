# Meter v3: real human traders only

Rules: `docs/meter-v3-prereg.md` (committed f5d3bee before any v3 score was computed). Code: `research/meter_v3.py`, called from `research/meter.py` every signals cycle. Shown on the site under the v1 meter. Paper and untested; v1 stays the live meter.

## Who votes (first build, 2 Dec 2026, 15:00 IST)

| | Wallets |
|---|---|
| Universe (fastscan table) | 1,861,496 |
| Still waiting in the scan queue | 545,140 |
| Taken out as market-maker or hedging accounts | 957 (99 of them had passed the funnel as probable on a fill-rate flag) |
| Taken out as fake or automated accounts | 1,349 (519 of them had passed the funnel as probable or strict) |
| Did not qualify for other reasons (dust, too few trades, not profitable, bulk file flags) | 1,312,775 |
| Passed the funnel | 1,893 |
| **Vote in v3** | **1,275** |

The bulk leaderboard-file pass also flags 13,841 wallets for market-maker economics and 12,205 for wash trading; that pass does not store a per-row reason, so those rows sit in "did not qualify". Maker and limit-order use is never a reason to take a wallet out.

## Read freshness

v3 scores only when at least 70% of voters were read in the last 90 minutes. On 2 Dec 2026 the all-verified rotation in `research/signals_now.py` refreshed holders every 15 minutes but flat wallets only every 5 to 6 hours, so the first builds had no score (about 60% fresh). The rotation now refreshes every verified wallet oldest-first at least every 75 minutes before the 15-minute holder refresh, with the snapshot deadline raised from 240 to 270 seconds. This changes data collection only, not a rule.
