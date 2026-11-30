# Active Hyperliquid wallets, 30-day count

Updated 30 Nov 2026, 17:26 IST (UTC+5:30).

## Question

How many wallets actually traded on Hyperliquid in the last 30 days? Active is defined as at least 5 fills in 30 days, on any market, not only HYPE or SOL. Also counted: at least 1 fill and at least 50 fills, and how many of those wallets were profitable after fees.

## Source and window

Source: [Hydromancer/hyperliquid-reservoir](https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir), CC BY 4.0.

Window: **19 October 2026 to 17 November 2026** (UTC, 30 calendar days, inclusive). This is the latest 30 complete days in the published archive as of 30 November 2026. The archive itself still ends on 17 November 2026; **18–30 November are not published yet**. Every day in the 19 Oct–17 Nov window is present (no gaps).

Coverage: Hyperliquid's own perps (every coin), the HIP-3 perp venues that still had files in this window (xyz, io, para, mkts), every spot fill, and HIP-4 prediction-market fills. Five older HIP-3 venues (cash, flx, hyna, km, vntl) had no files in this window. TWAP fills already appear in the regular fill files and were not counted twice. Funding is not in these files.

## The number (at least 5 fills)

| Set | ≥1 fill | ≥5 fills (active) | ≥50 fills |
|---|---:|---:|---:|
| Hyperliquid's own perps, all 179 coins | 257,982 | **180,353** | 72,026 |
| All perp venues (Hyperliquid + HIP-3) | 329,668 | **232,205** | 96,858 |
| Perps + spot | 372,808 | **252,180** | 101,479 |
| Perps + spot + HIP-4 | 376,951 | **255,520** | 104,153 |

The user's 5–10 million guess is far above the real figure. A full published year of Hyperliquid perp fills (18 Nov 2025 to 17 Nov 2026) contains **941,174** distinct wallets. Even the widest 30-day count, any venue including spot and HIP-4, is **376,951** wallets with at least one fill and **255,520** with at least five.

## Profitable after fees

Net is realised PnL minus the fee column. Funding, builder fees and deployer fees are not subtracted. On every perp venue and on HIP-4, the fee token is USDC on every fill. Spot fees are charged in many tokens, so a single after-fee profit rate is not reported for spot or for the all-venue union.

**Hyperliquid's own perps**

- ≥1 fill: 63,321 of 257,982 profitable after fees (**24.54%**)
- ≥5 fills: 46,387 of 180,353 (**25.72%**)
- ≥50 fills: 19,046 of 72,026 (**26.44%**)

These counts were checked twice: once from the ingested daily table and once from the local day parquet files. They agree exactly. 183,205,670 fills.

**All perp venues (Hyperliquid + HIP-3)**

- ≥1 fill: 81,206 of 329,668 (**24.63%**)
- ≥5 fills: 60,610 of 232,205 (**26.10%**)
- ≥50 fills: 26,608 of 96,858 (**27.47%**)

347,433,398 fills.

HIP-4 on its own, same window: 7,170 wallets with at least one fill, 5,169 with at least five; 1,799 and 1,300 of those were profitable after fees (25.09% and 25.15%). 4,143 of the HIP-4 wallets did not appear in the perp or spot files.

## What these wallets are

Every address that filled, including bots, market makers, vaults and humans. This is not a count of verified real traders (those live in the fastscan funnel).

## Files

- `data/hl_active_30d.json` and `site/data/hl_active_30d.json`
