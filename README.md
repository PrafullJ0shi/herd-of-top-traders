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

**Not profitable.** Hard rule everywhere: at most ONE trade per day per asset, or none. On 450 randomly drawn active wallets, 22 Oct to 28 Nov 2026 (37.5 days), following the herd at 10x lost money in 7 of 8 asset and timeframe cells (SOL 4h is flat, 16 trades), and the cells that printed are not significant. The first decision bar of the UTC day on which the herd leans at least 75% one way is the day's only trade (bar fixed before running, no lookahead). The old uncapped table (365 trades on HYPE 30m) is archived on the Backtest tab and is not the strategy.

| Asset | Timeframe | Trades | Trades/day | Win rate | Payoff | $100 becomes |
|---|---|---:|---:|---:|---:|---:|
| HYPE | 30m | 18 | 0.48 | 33% | 1.28 | $63.73 |
| HYPE | 1h | 18 | 0.48 | 28% | 1.58 | $46.19 |
| HYPE | 4h | 13 | 0.35 | 31% | 1.14 | $23.48 |
| HYPE | 1d | 8 | 0.21 | 25% | 1.38 | $21.19 |
| SOL | 30m | 20 | 0.53 | 30% | 1.25 | $56.01 |
| SOL | 1h | 20 | 0.53 | 35% | 1.30 | $53.37 |
| SOL | 4h | 16 | 0.43 | 50% | 1.00 | $0.00 |
| SOL | 1d | 7 | 0.19 | 29% | 1.45 | $13.02 |

Exit model picked on the first half only. Full tables, equity curves in dollars, baselines, worked trades and bias tests are on the Backtest tab.

**Live calls and Track Record.** The Live tab shows today's call (side, entry zone, stop, TP1/TP2 with the booking split, 10x, $ risk and reward on $100, R:R, probability and expected ROI after fees, validity, invalidation) or NO CALL. Calls are appended to `data/calls.json` and never edited; `python -m app.calls` grades them from public candles into `data/grades.json`; the Track Record tab shows the live record, kept separate from the backtest of the same format.

**Research verdict so far.** Nothing passes the bar (out of sample, one trade a day, walk-forward, reality check, costs). Strongest candidates: the funding-extreme plus herd fade (good over 20 days, bad on two years of funding alone) and big-bar continuation on 4h bars. See the Journal.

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
