# Do the verified traders stay profitable? Forward test: preregistration

Written 2 Dec 2026, about 15:10 IST (UTC+5:30), before the frozen lists were drawn and before any baseline was read. Nothing below may change after this commit. Paper and untested.

## Question

The herd idea rests on one claim: wallets that pass the real-trader funnel keep making money afterwards. Earlier checks used fill files that end on 17 Nov 2026 (`data/universe/hf_persistence.json`). This test uses only the future: 3 Dec 2026 to 2 Feb 2027.

## Groups (frozen once, right after this commit, by `research/skill_forward.py --freeze`)

- **Verified:** 400 wallets drawn at random (seed 23) from fastscan status `real_human` or `probable` at freeze time, sorted by address first.
- **Control:** 400 wallets drawn at random (seed 29) from status `C_fail` or `B_fail` with stored equity of at least $2,000 (active traders that did not pass).
- The lists and their SHA-256 are written to `data/skill_forward/frozen.json`. No wallet is added or removed later.

## Measure

- Baseline: Hyperliquid `portfolio` for each wallet, the all-time PnL and account value, read once after the freeze (paced slowly so the running scans keep their API budget).
- End: the same read once, on or after 2 Feb 2027 00:00 UTC.
- dPnL = all-time PnL at end - all-time PnL at baseline (deposits and withdrawals do not enter PnL). ROI = dPnL / max(baseline account value, $2,000).
- Active = dPnL is not 0. Green = dPnL > 0. Wallets with no baseline read are dropped and counted.

## Pass rule (all must hold)

1. At least 100 active wallets in each group.
2. Verified share green (among active) > 50%, one-sided binomial p < 0.01.
3. Verified share green minus control share green >= 5 percentage points, one-sided two-proportion z test p < 0.01.
4. Verified median ROI (among active) > 0 and > control median ROI, one-sided Mann-Whitney p < 0.01.

## What a result means

A pass means the funnel picks wallets that tend to stay profitable over the next two months. It is not a trading rule and not an edge; any rule built on it needs its own preregistration. A fail is published with every number.
