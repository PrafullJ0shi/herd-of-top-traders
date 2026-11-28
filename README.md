<p align="center"><img src="docs/banner.svg" alt="Herd of Top Traders" width="100%"></p>

<p align="center">
  <a href="https://prafullj0shi.github.io/herd-of-top-traders/"><img alt="site" src="https://img.shields.io/badge/site-live-26743B"></a>
  <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/actions/workflows/sweep.yml"><img alt="refresh" src="https://img.shields.io/badge/refresh-every%2030%20min-2B4FB8"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-23201B">
  <img alt="backtest" src="https://img.shields.io/badge/backtest-not%20profitable-C8321E">
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-56503F"></a>
</p>

# Herd of Top Traders

Scalp signals for **HYPE** and **SOL** perps on Hyperliquid, built by watching what the top 500 wallets are actually holding and asking the only question that matters: is the herd smart, or just loud?

It reads public data only. No keys, no orders, no wallet connect. It trades nothing.

![The Live tab](docs/screenshot.png)

## What it does

- **Live.** For HYPE and SOL, the weighted herd lean over the last 30 minutes, 1 hour and 4 hours, how it moved, and a probability call. `P(long) ≥ 0.60` is a LONG, `≤ 0.40` is a SHORT, anything between is "sit on your hands". Each call comes with a bootstrap interval and a $100 trade plan: size, stop loss in dollars, take-profit targets.
- **Strategy.** The exact rules of *Herd of Top Traders*: follow the herd at 10x, ATR stop capped inside the liquidation distance, partial take-profit ladder, stop to breakeven, trailing stop, time stop, exit when the herd flips.
- **Backtest.** 30m, 1h, 4h and 1d, per asset, always starting from $100. Fees, slippage, hourly funding and isolated-margin liquidation are all charged.
- **Method.** What is rebuilt from what, and every bias I know about.

## The honest result

**Not profitable.** On 450 randomly drawn active wallets, 22 Oct to 28 Nov 2026 (37.5 days), following the herd at 10x lost money in all 8 asset and timeframe cells, and the best of them kept $3.15 of the $100. The herd's direction was up-right slightly less than half the time (HYPE and SOL both fell over the window), and fees and slippage at 10x on every trade did the rest.

| Asset | Timeframe | Trades | Win rate | $100 becomes | Second half only |
|---|---|---:|---:|---:|---:|
| HYPE | 30m | 365 | 44% | $0.01 | $1.20 |
| HYPE | 1h | 185 | 43% | $0.05 | $7.32 |
| HYPE | 4h | 49 | 41% | $0.70 | $6.61 |
| HYPE | 1d | 22 | 36% | $3.15 | $19.32 |
| SOL | 30m | 398 | 47% | $0.05 | $0.44 |
| SOL | 1h | 195 | 47% | $0.59 | $6.25 |
| SOL | 4h | 51 | 41% | $1.99 | $5.97 |
| SOL | 1d | 14 | 29% | $0.00 | $0.00 |

Exit model: ladder + breakeven + trail (picked on the first half of the data; no exit model grew the account on the second half). Coin-flip entries with the same exits lose too on the short timeframes, so the herd is not the problem so much as 10x all-in on a month this ugly. Full tables, equity curves in dollars, baselines, three worked trades ($1,000 notional each, with liquidation price, fees and funding) and the bias tests are on the Backtest tab.

Treat it as a sketch, not a verdict on copy-trading in general. It is one short, one-regime window.

## How it is built

![Architecture](docs/architecture.svg)

| Piece | Where |
|---|---|
| Live sweep (leaderboard, positions, fills, lean) | `app/` |
| Backtest fetch, engine, runner | `research/backtest/` |
| Static site | `site/` |
| Handwriting set (rendered with [ductus](https://github.com/PrafullJ0shi/ductus)) | `site/hand/`, `scripts/hand_render.py` |
| Refresh workflow | `docs/github-workflow-sweep.yml` |
| Design spec | `DESIGN.md` |

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.sweep --force-cohort      # live reading -> data/ and site/data/
.venv/bin/python research/backtest/fetch.py       # pull the wallet pool (slow, rate limited)
.venv/bin/python research/backtest/run.py         # rebuild the backtest
.venv/bin/python -m pytest
python -m http.server -d site 8000
```

## Not financial advice

This is a research project that reads public data. It is not a recommendation to buy or sell anything. 10x perps can wipe out your whole margin in a couple of candles, and the backtest above says the idea, as built, does not make money. Do not ape in because a crayon told you to.

MIT licensed.
