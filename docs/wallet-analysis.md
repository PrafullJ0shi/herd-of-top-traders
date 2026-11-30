# Wallet analysis: every scored wallet

Updated 01 Dec 2026, 01:29 IST (UTC+5:30). Descriptive only: nothing here is a trading rule or evidence of a copyable edge. Paper research, not financial advice.

## What was analysed

- Universe in the scanner: 1,849,759 addresses. Scored at stage C (fills and human checks done): 18,287 wallets, of which 768 verified (strict), 1,025 probable and 16,494 screened out.
- Live 30-day fill statistics come from the stage-C quality cache (public `userFills`). Hold time, maker share, coin mix and long/short bias come from the public Hydromancer Reservoir fills, 19 Oct to 17 Nov 2026 (9,260 scored wallets traded in that window). 90- and 365-day PnL come from the Reservoir daily file (18 Nov 2025 to 17 Nov 2026). Leverage now = open notional / account value from the latest clearinghouse read.
- Maker (limit-order) share is reported as style, never as a penalty.

## Key findings

- Only 48.0% of scored wallets with a full-year record made money over 365 days after fees; even among verified (strict) wallets, which were picked on a green month, 62.0% were green over the year and 72.1% over 90 days.
- Winning persists, but weakly: the size-free Sharpe rank correlates 0.22 from one quarter to the next, and 26.4% of the top Sharpe decile stays in the top decile (chance 10%). By dollars the picture is mostly account size: 25.5% of the biggest dollar losers land in the top dollar decile next quarter.
- Profit is concentrated: the top 1% of profitable wallets made 58.6% of the profit over 365 days.
- Most often profitable archetypes in the 30-day window: BTC/ETH short-biased 70.2%, Swing trader (multi-day) 69.7%, High-frequency scalper (maker) 69.3%; least: BTC/ETH long-biased 30.9%, Long-only accumulator 34.2%, in a window where HYPE moved -11.3% and SOL -27.8%. Direction is regime, not skill.
- The strongest separator of winners from losers is trip win rate (partly mechanical: winners win trips), then a lower long share (the regime), smaller trips and a higher maker share. Hold time barely separates them.

## 1. Profitability

| Group | Wallets | Live 30d in profit | Reservoir 30d in profit | 90d in profit | 365d in profit | Median 30d PnL | Median 365d PnL |
|---|---:|---:|---:|---:|---:|---:|---:|
| all scored | 18,287 | 48.0% (n 12,476) | 50.0% (n 9,260) | 50.6% (n 11,059) | 48.0% (n 13,060) | $0 | -$20 |
| verified (strict) | 768 | 95.1% (n 768) | 88.7% (n 621) | 72.1% (n 660) | 62.0% (n 695) | $1.9k | $1.1k |
| probable | 1,025 | 100.0% (n 1,025) | 97.4% (n 810) | 77.6% (n 870) | 70.3% (n 905) | $2.6k | $2.0k |
| screened out at C | 16,494 | 39.6% (n 10,683) | 42.0% (n 7,829) | 46.6% (n 9,529) | 45.4% (n 11,460) | -$102 | -$113 |

- The verified groups are selected on a profitable month, so their live 30-day share is high by construction; the 90- and 365-day columns are the honest check.
- Profit is concentrated: the top 1% of wallets that made money over 365 days hold 58.6% of all the profit made by profitable scored wallets.
- Median official month ROI (verified strict): 17.5% (n 418); probable: 23.9% (n 854).

![Share of wallets in profit by window](img/wallet-analysis-profitable.png)

## 2. How they trade

| Measure | p25 | Median | p75 | Wallets |
|---|---:|---:|---:|---:|
| Hour win rate (live 30d) | 13.0% | 27.6% | 43.8% | 9,221 |
| Trip win rate (closed trips) | 28.6% | 50.0% | 74.4% | 7,015 |
| Median hold per trip (hours) | 1.92 | 11.84 | 42.80 | 7,015 |
| Maker share of fills | 0.0% | 12.5% | 53.8% | 9,260 |
| Long share of opening notional | 23.6% | 61.1% | 100.0% | 8,824 |
| HYPE+SOL share of volume | 0.0% | 5.8% | 35.9% | 9,260 |
| BTC+ETH share of volume | 0.0% | 25.7% | 80.7% | 9,260 |
| Top coin share of volume | 43.6% | 69.7% | 100.0% | 9,260 |
| Coins traded | 1 | 3 | 8 | 9,260 |
| Trips in 30 days | 3 | 9 | 33 | 8,322 |
| Median trip size ($) | 4,350 | 21,198 | 91,196 | 8,322 |
| Leverage now (open notional / account) | 1.23 | 2.81 | 5.22 | 460 |
| Peak trip notional / account now | 0.60 | 1.70 | 3.86 | 370 |

- Most-traded coin per wallet: BTC 3,311, HYPE 2,041, ETH 833, ZEC 548, SOL 269, XMR 213, LIT 206, NEAR 198, BNB 112, PUMP 98.
- Direction: 44.5% of wallets put at least 70% of opening notional on longs, 27.7% at most 30%, 27.8% in between.

## 3. Do winners stay winners?

Measured on the whole Reservoir universe (not only scored wallets), wallets with at least 10 active days in both windows.

Ranked two ways: by dollar net PnL (which mostly measures account size: big accounts land in the top **and** bottom deciles) and by a size-free daily Sharpe (mean daily net PnL / its standard deviation).

| Windows | Wallets | Rank corr. dollars | Rank corr. Sharpe | Top dollar decile stays top | Bottom dollar decile jumps to top | Top Sharpe decile stays top | In profit next, if in profit | In profit next, if not |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 18 May–17 Aug → 18 Aug–17 Nov 2026 | 48,668 | 0.12 | 0.22 | 39.5% | 25.5% | 26.4% (chance 10%) | 40.6% | 28.1% |
| 18 Sep–18 Oct → 19 Oct–17 Nov 2026 | 30,678 | 0.08 | 0.18 | 33.5% | 24.2% | 33.3% (chance 10%) | 33.4% | 21.8% |

![Persistence of winners across quarters](img/wallet-analysis-persistence.png)

## 4. Strategy archetypes

k-means (k = 6, seed 7) on trips per day, hold time, maker share, HYPE+SOL share, BTC+ETH share, top-coin share, long share and trip size (log scales where skewed). Names are given from the cluster medians.

| Archetype | Wallets | Trips/day | Median hold (h) | Maker | HYPE+SOL | Long share | Median trip | Top coin | In profit 30d | In profit 90d | Median 30d PnL | Verified share |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| Long-only accumulator | 1,732 | 0.3 | 23.84 | 11.1% | 18.2% | 92.9% | $33.3k | BTC | 34.2% | 50.9% | -$2.0k | 11.7% |
| BTC/ETH long-biased | 1,230 | 0.3 | 8.60 | 8.4% | 0.0% | 90.4% | $40.8k | BTC | 30.9% | 36.5% | -$1.3k | 10.3% |
| Swing trader (multi-day) | 1,228 | 1.1 | 19.95 | 4.0% | 8.3% | 34.3% | $3.8k | BTC | 69.7% | 61.5% | $814 | 27.0% |
| BTC/ETH short-biased | 1,138 | 0.2 | 14.59 | 20.6% | 0.0% | 16.3% | $47.4k | BTC | 70.2% | 60.5% | $1.3k | 28.6% |
| HYPE/SOL specialist | 932 | 0.2 | 8.44 | 13.9% | 95.9% | 83.0% | $24.6k | HYPE | 49.7% | 52.9% | $0 | 15.0% |
| High-frequency scalper (maker) | 753 | 8.1 | 0.08 | 70.0% | 2.5% | 51.9% | $1.7k | BTC | 69.3% | 69.3% | $1.0k | 21.1% |

## 5. Top 25 by risk-adjusted ROI

Pool: verified (strict or probable) wallets with at least 15 active days in the live 30-day window, account value at least $10k and a positive month ROI (550 wallets). Ranked by the 30-day Sharpe of daily PnL (mean / sd × √30), which does not depend on account size, so it is a risk-adjusted return on the capital actually used. Month ROI is the official perp-month PnL over mean account value; deposits during the month can inflate it. Max DD is the drawdown of the hourly PnL curve as a share of account value. Addresses are shortened.

| # | Wallet | Label | Month ROI | Max DD | 30d Sharpe | 30d PnL | Active days | Green days | Hour win | Maker | Top coin | Hold (h) | 90d in profit |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|
| 1 | `0xee44…f976` | verified | 19.8% | 0.1% | 13.55 | $2.4k | 23 | 100.0% | 56.4% | 100.0% | BTC | 1.7 | no |
| 2 | `0x82c2…2cc8` | probable | 67.1% | 0.0% | 12.24 | $1.2k | 30 | 100.0% | 90.6% | 98.9% | BTC | n/a | yes |
| 3 | `0x0abf…c764` | probable | 34.9% | 1.8% | 6.47 | $40.0k | 22 | 86.4% | 49.5% | 8.6% | n/a | n/a | n/a |
| 4 | `0x8832…5872` | probable | 23.6% | 3.3% | 5.93 | $5.2k | 18 | 83.3% | 50.0% | 50.0% | n/a | n/a | n/a |
| 5 | `0xa266…1312` | probable | 8.8% | 1.6% | 5.88 | $1.3k | 18 | 100.0% | 53.3% | 57.1% | LIT | 1.4 | yes |
| 6 | `0xc4b5…c9a8` | probable | 3.8% | 0.5% | 5.69 | $4.8k | 24 | 83.3% | 81.8% | 0.0% | XMR | 0.0 | yes |
| 7 | `0x97e1…b7ec` | verified | 18.8% | 0.0% | 5.61 | $20.4k | 16 | 68.8% | 51.6% | 0.0% | XPL | 13.5 | yes |
| 8 | `0x7473…36ed` | probable | 83.3% | 0.1% | 5.21 | $692 | 15 | 66.7% | 57.1% | 7.5% | HYPE | n/a | no |
| 9 | `0x6434…cdd5` | probable | 61.7% | 0.6% | 5.07 | $119.7k | 15 | 73.3% | 51.7% | 2.1% | ETH | 383.9 | yes |
| 10 | `0xce7c…e3e4` | probable | 46.8% | 3.1% | 5.06 | $57.7k | 26 | 73.1% | 44.8% | 0.8% | BTC | 2.3 | yes |
| 11 | `0x6fde…107e` | probable | 95.5% | 0.0% | 5.04 | $6.5k | 22 | 90.9% | 43.2% | 99.9% | HYPE | 0.2 | no |
| 12 | `0x1094…d80f` | verified | 28.0% | 1.5% | 4.92 | $7.2k | 17 | 64.7% | 63.3% | 0.0% | n/a | n/a | n/a |
| 13 | `0x6e68…5cfb` | verified | 46.6% | 0.0% | 4.90 | $4.4k | 15 | 60.0% | 45.5% | 44.2% | ETH | 39.2 | no |
| 14 | `0xe2ba…bad7` | probable | 12.2% | 0.2% | 4.77 | $952 | 23 | 87.0% | 55.0% | 0.0% | LIT | 1.3 | yes |
| 15 | `0x7f6c…69f1` | probable | 21.7% | 2.7% | 4.76 | $388.1k | 20 | 90.0% | 71.5% | 88.1% | n/a | n/a | n/a |
| 16 | `0xfd04…72fe` | probable | 46.9% | 2.9% | 4.67 | $24.3k | 15 | 53.3% | 38.5% | 28.0% | BTC | 24.0 | yes |
| 17 | `0x6392…cffc` | probable | 13.2% | 0.3% | 4.64 | $3.4k | 15 | 80.0% | 71.4% | 75.0% | TRUMP | 0.0 | yes |
| 18 | `0x6a03…c8d5` | probable | 39.9% | 1.2% | 4.53 | $11.0k | 25 | 76.0% | 48.4% | 70.0% | HYPE | n/a | no |
| 19 | `0xd94b…9917` | probable | 5.5% | 0.3% | 4.53 | $2.2k | 15 | 66.7% | 29.5% | 54.9% | 0G | n/a | yes |
| 20 | `0x490a…2349` | probable | 8.2% | 0.5% | 4.52 | $1.9k | 21 | 85.7% | 57.0% | 66.0% | ENA | 2.1 | yes |
| 21 | `0x06a7…1c75` | probable | 157.6% | 5.1% | 4.38 | $3.98M | 17 | 76.5% | 63.2% | 24.5% | BTC | 103.8 | yes |
| 22 | `0x1271…b05f` | verified | 26.5% | 0.0% | 4.33 | $44.0k | 16 | 62.5% | 55.2% | 96.3% | EIGEN | 66.1 | yes |
| 23 | `0x9ea9…b4e4` | verified | 29.4% | 0.1% | 4.29 | $21.4k | 20 | 65.0% | 52.8% | 0.0% | n/a | n/a | no |
| 24 | `0x557b…f84c` | verified | 36.2% | 0.9% | 4.23 | $7.1k | 26 | 76.9% | 41.5% | 16.7% | BTC | 3.1 | yes |
| 25 | `0x68e0…0501` | verified | 2.6% | 0.0% | 4.18 | $2.6k | 17 | 82.4% | 28.3% | 53.7% | HYPE | 9.9 | no |

## 6. What separates winners from losers

Reservoir window 19 Oct to 17 Nov 2026: 4,627 scored wallets with positive net PnL after fees against 4,633 with a loss. AUC is the chance a random winner has a higher value than a random loser (0.5 = no difference). p is Mann-Whitney.

Trip win rate is partly mechanical (a wallet that wins its trips has positive PnL). Long share depends on the market: in this window HYPE moved -11.3% and SOL -27.8%, so long-heavy wallets lost; it is not a stable trait of good traders. Maker share is higher in winners and is never used as a penalty.

| Feature | Winners median | Losers median | AUC | p |
|---|---:|---:|---:|---:|
| trip win rate | 0.646 | 0.333 | 0.763 | 0.0e+00 |
| long share of opens | 0.432 | 0.836 | 0.319 | 2.2e-194 |
| median trip size ($) | 1.47e+04 | 3.1e+04 | 0.411 | 3.1e-45 |
| maker share | 0.203 | 0.0684 | 0.568 | 2.7e-30 |
| active days | 10 | 8 | 0.567 | 1.1e-28 |
| top-coin share | 0.651 | 0.732 | 0.451 | 1.3e-16 |
| coins traded | 3 | 3 | 0.542 | 1.9e-12 |
| trips in 30 days | 10 | 9 | 0.538 | 1.2e-09 |
| HYPE+SOL share | 0.045 | 0.0753 | 0.477 | 9.5e-05 |
| median hold (h) | 11.5 | 12 | 0.488 | 7.5e-02 |
| BTC+ETH share | 0.221 | 0.293 | 0.492 | 1.8e-01 |

![What separates winners from losers](img/wallet-analysis-winners-losers.png)

## Caveats

- Trip win rate counts a trip as closed when the position returns to zero or flips; trips still open on 17 Nov are left out of win rate and hold time.
- Leverage now is only known for wallets with a recent clearinghouse read; the peak-trip figure divides a past notional by today's account value and is rough.
- The Reservoir files end on 17 Nov 2026, so 90- and 365-day numbers stop there; the live 30-day numbers run to the stage-C read.
- Being a past winner is not the same as being copyable: see `docs/edge-v4.md` for the preregistered tests of copying the persistent winners.

Files: `data/wallet_analysis.json`, `data/analysis/wallet_features.parquet` (git-ignored if large), code `research/analysis/`.
