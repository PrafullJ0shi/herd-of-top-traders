<p align="center"><img src="docs/banner.svg" alt="Herd of Top Traders" width="100%"></p>

<p align="center">
  <a href="https://prafullj0shi.github.io/herd-of-top-traders/"><img alt="Live site" src="https://img.shields.io/badge/site-live-A3123A"></a>
  <a href="https://youtu.be/7sDw-0JPlyU"><img alt="Intro video" src="https://img.shields.io/badge/video-intro-1B1A18"></a>
  <a href="#results"><img alt="Edge" src="https://img.shields.io/badge/edge-not%20shown-5D5A53"></a>
  <img alt="Data" src="https://img.shields.io/badge/data-public%20only-5D5A53">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-MIT-5D5A53"></a>
</p>

# Herd of Top Traders

**What screened, real Hyperliquid traders hold in HYPE and SOL right now, how they were found, and every test of whether copying them pays.**

Most wallets on Hyperliquid lose money. A small set keeps making it. This project collects every address that has traded on Hyperliquid, screens out bots, market makers, hedgers and one-off winners, and shows what the remaining real traders hold. It also tests, with rules fixed in advance, whether following them makes money. So far it does not, and the page says so.

It reads public data only. No keys, no wallet connection, no orders.

**Live page:** https://prafullj0shi.github.io/herd-of-top-traders/ · **Intro video:** https://youtu.be/7sDw-0JPlyU

<p align="center"><a href="https://prafullj0shi.github.io/herd-of-top-traders/"><img src="docs/screenshot.png" alt="The live page: herd lean for HYPE and SOL with the position table for each tier" width="900"></a></p>

## Live numbers

<!--STATS-->
Updated 01 Dec, 05:58 IST. Refreshed from `site/data/` on every publish.

| Measure | Value |
|---|---|
| Addresses collected | 1,855,715 |
| Screened so far | 493,246 (1,362,469 still in the queue) |
| Real traders (strict + probable) | **1,878** (796 strict, 1,082 probable), 0.10% of all addresses |
| Real traders with 30-day fill data | 1,097: 92.0% in profit after fees, median +$3,288, median 30-day ROI 20.3% |
| Every wallet with a Hyperliquid perp fill (2026-10-19 to 2026-11-17) | 257,982 with ≥1 fill, 24.54% profitable after fees; 180,353 with ≥5 fills, 25.72% profitable after fees (see docs/hl-active-30d.md) |
| Same window, all published venues (perps, spot, HIP-4) | 376,951 with ≥1 fill, 255,520 with ≥5 fills |
| Live tiers | 450 tracked, 195 persistent, 25 on the current live-herd sweep |
| HYPE, persistent traders | no lean: 23 long / 27 short of 50 holders (46% long) |
| SOL, persistent traders | short lean: 6 long / 15 short of 21 holders (29% long) |
| Copying them | No test has shown an edge (latest copy test: permutation p 0.9441, passed: no) |
<!--/STATS-->

## Meter

One reading per coin, BUY, SELL or NEUTRAL, built from every input the project has: the three trader tiers by count and by size, fresh and $100k+ entries, where the herd entered against the mark, their stop clusters, funding, open interest, liquidations, the 1h and 4h trend, and the named public wallets. Each input is scaled from -1 (short) to +1 (long) and the inputs are averaged with equal weights, fixed in [docs/meter-prereg.md](docs/meter-prereg.md) before any test. BUY at +30 or more, SELL at -30 or less. When it is not neutral, it prints a plan: stop 3 × the 1-hour ATR, TP1 at 2R (take half, stop to entry), TP2 at 4R. Results: [docs/meter.md](docs/meter.md).

<!--METER-->
Built 01 Dec, 08:09 IST. Label: **paper / untested, not advice**.

| Coin | Reading | Score | Inputs with data | Strongest reason | Trade plan |
|---|---|---|---|---|---|
| HYPE | **NEUTRAL** | +2.0 | 13 of 16 | Entries of $100k+, last 60 min: long $151k by a verified wallet at 01 Dec, 05:01 IST (points long, +6) | none (neutral band) |
| SOL | **SELL** | -37.7 | 14 of 16 | Herd entry vs mark: persistent traders lean short from 84.74, +15.0% in profit (points short, -7) | short at 72.02, stop 74.32, TP1 67.42, TP2 62.83 |

Backtest of the 7 inputs that have history (2025-12-18 to 2026-11-17, costs included): 264 trades, hit rate 40%, -0.022R per trade; does not pass the preregistered rule. Live scorecard: 1 calls logged, 1 resolved, average -1.03R.
<!--/METER-->

## How to use it

The first screen of the page answers one question: what to do with HYPE and SOL right now. Each coin gets one card that says **BUY**, **SELL** or **WAIT**, one plain line on why, and, when it is not WAIT, the entry, stop, TP1 and TP2 drawn on a 3-day price chart.

1. **Check the card.** If it says WAIT, do nothing.
2. **Place the trade on Hyperliquid** with all three prices at once: entry, stop and take-profit. Risk a small fixed amount and keep liquidation well beyond the stop.
3. **At TP1, take half off** and move the stop to your entry price. Let the rest run to TP2 or the stop.

The stop sits 3 × the 1-hour ATR from entry (that distance is 1R); TP1 is at 2R and TP2 at 4R. Every term on the card has a short tooltip, and the page has a small glossary.

<p align="center"><img src="docs/trade-plan.svg" alt="Trade plan: stop at minus 1R, entry, TP1 at plus 2R where half is taken and the stop moves to entry, TP2 at plus 4R" width="520"></p>

The lean describes what these wallets hold. It is not a forecast, and none of the tests below shows that following it pays.

## Method

1. **Collect.** Every address that appears in the Hyperliquid leaderboard, the live trade feed, vaults, the block explorer, public posts that pair a handle with an address, and public Hugging Face datasets of Hyperliquid fills and account values.
2. **Screen.** Cheap checks first (account at least $2,000, month profit), then a fill-by-fill check on the survivors. It drops wash trading, market makers, hedgers, scheduled bots, one-off wins and wallets that are not profitable after fees. Limit-order use is never a reason to reject.
3. **Tier.** Wallets that pass every strict check are *verified*. Wallets that pass a scored model of the same checks are *probable*. Account size never adds weight.
4. **Read positions.** Every 10 to 15 minutes, the HYPE and SOL positions of the tracked wallets are read from the public info API. *Persistent* traders are the ones that kept making money after they were picked.
5. **Test.** Every idea gets a written pass rule before it sees the test data: positive after fees, slippage and funding, enough trades, and better than random entries (reality check, p below 0.05).

![Screening stages](docs/fastscan-stages.svg)

Long write-ups: [the screen](docs/fastscan.md) · [profitability study](docs/profitability-study.md) · [Hugging Face sources](docs/hf-sources.md) · [related work](docs/related-work.md)

## Results

The real traders are mostly profitable over the last 30 days. Every active wallet taken together is mostly not. That gap is what the screen selects for: it shows who has been good, not who will be good next month.

Copying them has not worked. Each row is one test with its pass rule fixed in advance; the verdicts are read from the result files.

<!--TESTS-->
**None of the 15 completed tests has shown an edge.**

| Test | Result | Verdict | |
|---|---|---|---|
| Copy the most consistent traders (picked 19 Oct to 2 Nov, tested 3 to 17 Nov) | green hours 46.4%, permutation p 0.9441 | no edge | [write-up](docs/profitability-study.md) |
| Same wallets, with fees and slippage | OOS 24 fills, total −$24; FRESH 12 fills, total −$5, reality-check p 0.7984 | no edge | [write-up](docs/profitability-study.md) |
| Picked traders against rejected profitable ones, from 18 Nov | median difference -16.7%, p 0.9996 for picked being better | no edge | [write-up](docs/fastscan.md) |
| Follow the herd lean (450 wallets, 38 days, 8 cells) | 0 of 8 cells pass | no edge | [write-up](docs/backtest-candidates.md) |
| Re-test the two best cells on 335 days | HYPE 1h: 155 trades, $100 to $0.00; SOL 1d: 28 trades, $100 to $0.03 | no edge | [write-up](docs/backtest-candidates.md) |
| Replay of the live call | fresh-data reality-check p 0.7491 | no edge | [write-up](docs/fastbt.md) |
| A year of public fills, walked forward | No variant passes the preregistered walk-forward rule | no edge | [write-up](docs/fastbt-walkforward.md) |
| Order flow and liquidations | No variant passes the preregistered rule | no edge | [write-up](docs/fastbt-hf2.md) |
| Ideas on the clean window | No variant passes the preregistered rule | no edge | [write-up](docs/fastbt-ideas.md) |
| Asymmetric herd rule | AS-1 (primary) does not pass the preregistered rule | no edge | [write-up](docs/herd-asymmetric.md) |
| Herd scalp setups | No variant passes the preregistered rule | no edge | [write-up](docs/herd-scalp.md) |
| Profitability-study ideas | No variant meets the preregistered FRESH pass rule (positive mean after costs, at least 15 fills, latest third positive, and family reality-check p below 0.05) | no edge | [write-up](docs/profit-ideas-results.md) |
| Turn the winners' habits into rules | reality-check p 0.98 | no edge | [write-up](docs/winners.md) |
| One meter from every input (equal weights, BUY/SELL at ±30) | 264 trades, -0.022R each after costs; holdout -0.057R, DSR 0.2062, reality-check p 0.4105 | no edge | [write-up](docs/meter.md) |
| TimesFM 2.5 and Chronos-2 forecasts (Hugging Face) | fresh-data reality-check p 0.0812 | no edge | [write-up](docs/hf-models-results.md) |
<!--/TESTS-->

## Data sources

| Source | What it gives | Licence |
|---|---|---|
| Hyperliquid info API and leaderboard | Positions, fills, account values, leaderboard PnL | Public API |
| [Hydromancer/hyperliquid-reservoir](https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir) | Daily files of every perp fill with the wallet address | CC BY 4.0 |
| [ProbioticFarmer/hyperliquid-augmented-copytrading](https://huggingface.co/datasets/ProbioticFarmer/hyperliquid-augmented-copytrading) | Daily account values | MIT |
| [craftify2221/hyperliquid-builder-liquidation-panel](https://huggingface.co/datasets/craftify2221/hyperliquid-builder-liquidation-panel) | Account lists | ODC-BY |
| [vanshb95/alphayou-hyperliquid-copyability-2026-09-17](https://huggingface.co/datasets/vanshb95/alphayou-hyperliquid-copyability-2026-09-17) | A 100-wallet snapshot | CC BY 4.0 |
| Public posts and tracker sites | Addresses that their owners published next to a handle | Public pages |
| [TimesFM 2.5](https://huggingface.co/google/timesfm-2.5-200m-pytorch), [Chronos-2](https://huggingface.co/amazon/chronos-2) | Zero-shot price forecasts for one of the tests | Model licences |

A wallet is named only when its owner linked it publicly, and ownership is not verified here. Named wallets, with live PnL and an evidence URL for each name, are listed in [docs/public-wallets.md](docs/public-wallets.md). Full addresses stay in the data files; the page shows them shortened.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m research.signals_now      # herd positions -> site/data/signals_now.json
.venv/bin/python -m research.fastscan run     # screen the wallet universe (resumable)
.venv/bin/python -m pytest
python -m http.server -d site 8000            # the page
bash scripts/publish_pages.sh                 # publish site/ to GitHub Pages
```

| Piece | Where |
|---|---|
| Page | `site/` (design notes in `DESIGN.md`) |
| Wallet screen | `research/fastscan.py`, `research/universe_snapshot.py` |
| Herd positions and signals | `research/signals_now.py`, `app/` |
| Tests | `research/fastbt*.py`, `research/profitability_study.py`, `research/backtest/` |
| README numbers | `scripts/readme_stats.py` |

### Built with

| Library | Used for | Licence |
|---|---|---|
| [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts) 5.3 | The price chart on each coin card, with entry, stop and targets as price lines | Apache-2.0 (vendored in `site/vendor/` with its licence) |
| [three.js](https://github.com/mrdoob/three.js) r160 | The 3D herd: one dot per real trader | MIT |

Layout ideas came from open-source Hyperliquid and trading dashboards: [drkxbt/whales](https://github.com/drkxbt/whales) (long against short counts per coin as one bar), [matthewrahm/hyper-track](https://github.com/matthewrahm/hyper-track) (an inline definition on every metric label, a plain leaderboard), and [FreqUI](https://github.com/freqtrade/frequi) with [frequi-dashboard](https://github.com/hddm-github/frequi-dashboard) (the trade drawn on the candle chart as entry, stop and take-profit lines). No code was copied from them.

## Not financial advice

This is a research project that reads public data. It is not a recommendation to buy or sell anything. Past profit of any wallet does not predict its future profit, and no test here has shown an edge. Leveraged perpetuals can lose the whole margin quickly.

MIT licensed.
