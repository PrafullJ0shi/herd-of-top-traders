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

**Not profitable.** Hard rules everywhere: at most ONE trade per day per asset, or none; entries are post-only limit orders (an unfilled order is no trade); votes are weighted by trader quality, never by account or position size. The numbers below are regenerated from the latest data by `research/backtest/run.py` and `final_rerun.py`; nothing here is typed by hand.

<!--BT-->
On 450 randomly drawn active wallets, 37.5 days of public fills (latest data), following the quality-weighted herd with the final rules (one trade a day, post-only limit entry with maker fees, exit model **full**, 10x, funding charged) gave 0 profitable cells out of 8 that held up. The first decision bar of the UTC day on which the herd leans at least 75% one way is the day's only trade, and only if its limit fills.

| Asset | Timeframe | Trades | Trades/day | Win rate | Payoff | $100 becomes |
|---|---|---:|---:|---:|---:|---:|
| HYPE | 30m | 1 | 0.03 | 0% | n/a | $84.83 |
| HYPE | 1h | 1 | 0.03 | 0% | n/a | $73.53 |
| HYPE | 4h | 0 | 0.00 | n/a | n/a | $100.00 |
| HYPE | 1d | 0 | 0.00 | n/a | n/a | $100.00 |
| SOL | 30m | 14 | 0.37 | 57% | 1.46 | $145.73 |
| SOL | 1h | 13 | 0.35 | 46% | 0.99 | $77.51 |
| SOL | 4h | 13 | 0.35 | 46% | 0.82 | $34.10 |
| SOL | 1d | 5 | 0.13 | 40% | 1.04 | $35.50 |

Exit model picked on the first half only. Full tables, equity curves, baselines, worked trades and bias tests are on the Backtest tab. With quality-only votes the 75% lean on HYPE is rarely reached, so HYPE has almost no trades: that is the honest count.
<!--/BT-->

<!--FINAL-->
**Final-rules re-run** (`research/backtest/final_rerun.py`, $100 at 10x, one trade a day, trades in brackets): 

| Variant | HYPE 30m | HYPE 1h | HYPE 4h | HYPE 1d | SOL 30m | SOL 1h | SOL 4h | SOL 1d | Fill rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Old rule (taker entry, size-weighted votes) | $52 (18) | $48 (18) | $16 (14) | $17 (9) | $76 (20) | $59 (19) | $0 (16) | $11 (7) | n/a |
| Quality-only votes, taker entry | $85 (1) | $73 (1) | $100 (0) | $100 (0) | $117 (14) | $84 (13) | $32 (13) | $35 (5) | n/a |
| **Final: quality votes + post-only limit** | $85 (1) | $74 (1) | $100 (0) | $100 (0) | $146 (14) | $78 (13) | $34 (13) | $35 (5) | 94% (47 of 50) |
| Final + 4h EMA 200 gate | $85 (1) | $74 (1) | $100 (0) | $100 (0) | $146 (14) | $78 (13) | $34 (13) | $35 (5) | 94% (47 of 50) |
| Final + limit beyond the stop pool | $85 (1) | $74 (1) | $100 (0) | $100 (0) | $162 (14) | $136 (13) | $97 (11) | $342 (3) | 64% (43 of 67) |
| Final + pool limit + EMA 200 gate | $85 (1) | $74 (1) | $100 (0) | $100 (0) | $162 (14) | $136 (13) | $97 (11) | $342 (3) | 64% (43 of 67) |

Walk-forward: picked on the first half, **Final + limit beyond the stop pool**; second-half geometric mean per cell: Old rule $13; Quality-only votes, taker entry $73; Final: quality votes + post-only limit $73; Final + 4h EMA 200 gate $73; Final + limit beyond the stop pool $102; Final + pool limit + EMA 200 gate $102. Reality check over 48 variant-by-cell series (38 days): studentised p = 0.27, raw p = 0.19. Costs on the final rule (geometric mean per cell): base $74, fees doubled $71, fees doubled and slippage tripled $70. No edge is proven.
<!--/FINAL-->

**Live calls and Track Record.** The Live tab shows one card per coin: LONG, SHORT or NO TRADE, with one post-only limit price and a fill-by time (cancel if not filled, do not chase), the stop and TP1/TP2 with the booking split, $ risk and reward on $100 at 10x, R:R, a Strong or Weak confidence tag, a three-step what-to-do and a collapsed "Why this call" (liquidity map, EMAs, trap risk, frozen parameters). Calls are appended to `data/calls.json` and never edited; `python -m app.calls` grades them from public candles into `data/grades.json`; the Track Record tab shows the live record (table, filters, equity curve, max drawdown), kept apart from every backtest. Two rules are frozen and forward-tested, each with its own record: **A** funding extreme plus real-trader herd, fade; **B** big-bar continuation (`data/frozen_rules.json`).

**Smart money, S/R and EMAs.** Liquidity levels come from public data only: l2Book walls, liquidation clusters of the tracked wallets, prior-day and today's high/low, round numbers. Over about 2 years on 20 coins a plain post-only limit at the last close matches a market entry (fill rate 98%); a limit placed beyond the nearest stop pool fills only 52% to 67% of the time and does not beat it per signal. The 4h EMA 200 trend filter raises R per signal for both signals but does not pass the reality check (studentised p 0.19 over 168 variants), so it only feeds the Strong/Weak tag. Trap risk is shown as a caution.

**The real-trader funnel.** Votes come from real human traders only, ranked by ROI % and weighted by quality (ROI consistency, win rate times payoff, drawdown control, number of good periods, the human screens), not by size. The Live tab opens with the funnel, regenerated on every sweep:

<!--FUNNEL-->
> **46,949 wallets scanned → 4,262 pass the basic screen → 966 hold HYPE or SOL now → only 12 real traders.**
>
> Dropped among the 966 holders: market-making bots 429, too few trades 184, not profitable 111, deposit games 110, one-hit wonders 50, hedgers 45, wash 17, other bots 8. Degen caption: the leaderboard is mostly bots farming rebates; copy the few humans.
<!--/FUNNEL-->

![Funnel](docs/funnel.svg)

The target of 100 real human traders is **not** reached, and it is not being forced: the filters (market-maker, hedger, wash, one-hit, bot tests) are not loosened, and the public API does not expose trade-level addresses, so large HYPE/SOL/BTC/ETH fills cannot be traced to wallets.

**Memes.** Ten original degen cards pop up now and then (tab switch or 60% scroll, at most one every two minutes and three a session, with a "no more memes" toggle). Source: `research/memes/`, files in `site/memes/`.

**Research verdict so far.** Nothing passes the bar (out of sample, one trade a day, walk-forward, reality check, costs). Strongest candidates: the funding-extreme plus herd fade (good over 20 days, bad on two years of funding alone), and big-bar continuation on 4h bars (mildly positive on 16 fresh coins, interval includes zero, $94 median with doubled costs).

Treat it as a sketch, not a verdict on copy-trading in general. It is one short, one-regime window.

## How it is built

![Architecture](docs/architecture.svg)

| Piece | Where |
|---|---|
| Live sweep (leaderboard, positions, fills, lean) | `app/` |
| Backtest fetch, engine, runner | `research/backtest/` |
| Static site | `site/` |
| Handwriting set (rendered with [ductus](https://github.com/PrafullJ0shi/ductus)) | `site/hand/`, `scripts/hand_render.py` |
| Call engine, liquidity map, grading | `app/calls.py`, `app/liquidity.py` |
| Refresh workflow | `docs/github-workflow-sweep.yml` |
| Flags (`JOURNAL_UNLOCKED`) | `flags.json`, `scripts/apply_flags.py` |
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
