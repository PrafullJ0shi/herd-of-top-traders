<p align="center"><img src="docs/banner.svg" alt="Herd of Top Traders" width="100%"></p>

<p align="center">
  <a href="https://prafullj0shi.github.io/herd-of-top-traders/"><img alt="site" src="https://img.shields.io/badge/site-live-26743B"></a>
  <img alt="backtest" src="https://img.shields.io/badge/backtest-not%20profitable-C8321E">
  <img alt="data" src="https://img.shields.io/badge/data-public%20only-2B4FB8">
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-23201B">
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
On 450 randomly drawn active wallets, 37.8 days of public fills (latest data), following the quality-weighted herd with the final rules (one trade a day, post-only limit entry with maker fees, exit model **single**, 10x, funding charged) gave 0 of 8 cells that pass the bar (return above $100, positive in the second half, at least 15 trades, better than 90% of coin-flip runs). 2 cells end above $100 (HYPE 1h, SOL 1d), but each has too few trades or fails another test. The first decision bar of the UTC day on which the herd leans at least 75% one way is the day's only trade, and only if its limit fills.

| Asset | Timeframe | Trades | Trades/day | Win rate | Payoff | $100 becomes |
|---|---|---:|---:|---:|---:|---:|
| HYPE | 30m | 16 | 0.42 | 44% | 1.47 | $99.48 |
| HYPE | 1h | 14 | 0.37 | 57% | 1.35 | $152.81 |
| HYPE | 4h | 12 | 0.32 | 50% | 1.05 | $0.00 |
| HYPE | 1d | 7 | 0.19 | 43% | 0.92 | $0.00 |
| SOL | 30m | 23 | 0.61 | 39% | 1.49 | $83.38 |
| SOL | 1h | 23 | 0.61 | 48% | 1.20 | $91.95 |
| SOL | 4h | 18 | 0.48 | 44% | 1.24 | $51.07 |
| SOL | 1d | 5 | 0.13 | 60% | 1.45 | $135.71 |

**How to read this table:** the last column is the final balance of a $100 account, not profit ($0.00 is a wiped account). Each row is one of eight cells and the ones above $100 are the best of eight, picked after the fact, on 5 to 23 trades, so small samples and best-of-eight selection mean none of this is proven. Preregistered re-test of HYPE 1h and SOL 1d on 335 days: neither candidate passes the preregistered walk-forward rule (random-direction p 1.00 and 0.94) ([details](docs/backtest-candidates.md)).

Exit model picked on the first half only. Full tables, equity curves, baselines, worked trades and bias tests are on the Backtest tab.
<!--/BT-->

<!--FINAL-->
**Final-rules re-run** (`research/backtest/final_rerun.py`, $100 at 10x, one trade a day, trades in brackets): 

| Variant | HYPE 30m | HYPE 1h | HYPE 4h | HYPE 1d | SOL 30m | SOL 1h | SOL 4h | SOL 1d | Fill rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Old rule (taker entry, size-weighted votes) | $52 (15) | $71 (14) | $0 (11) | $65 (7) | $99 (29) | $238 (28) | $166 (24) | $196 (8) | n/a |
| Quality-only votes, taker entry | $91 (16) | $141 (14) | $0 (12) | $0 (7) | $73 (23) | $82 (23) | $48 (18) | $132 (5) | n/a |
| **Final: quality votes + post-only limit** | $99 (16) | $153 (14) | $0 (12) | $0 (7) | $83 (23) | $92 (23) | $51 (18) | $136 (5) | 98% (118 of 121) |
| Final + 4h EMA 200 gate | $99 (14) | $161 (12) | $0 (11) | $0 (6) | $83 (23) | $92 (23) | $51 (18) | $136 (5) | 97% (112 of 115) |
| Final + limit beyond the stop pool | $99 (16) | $71 (11) | $0 (8) | $69 (5) | $66 (22) | $66 (21) | $52 (11) | $172 (4) | 53% (98 of 185) |
| Final + pool limit + EMA 200 gate | $99 (14) | $75 (9) | $0 (8) | $99 (4) | $66 (22) | $66 (21) | $52 (11) | $172 (4) | 52% (93 of 178) |

Walk-forward: picked on the first half, **Final + pool limit + EMA 200 gate**; second half, mean $100 outcome per cell: Old rule $112 (median $99); Quality-only votes, taker entry $65 (median $81); Final: quality votes + post-only limit $68 (median $84); Final + 4h EMA 200 gate $68 (median $84); Final + limit beyond the stop pool $62 (median $68); Final + pool limit + EMA 200 gate $62 (median $68). Reality check over 48 variant-by-cell series (38 days): studentised p = 0.37, raw p = 0.22. Costs on the final rule (mean outcome per cell): base $77, fees doubled $71, fees doubled and slippage tripled $68. No edge is proven.
<!--/FINAL-->

**Live calls and Track Record.** The Live tab shows one card per coin: LONG, SHORT or NO TRADE, with one post-only limit price and a fill-by time (cancel if not filled, do not chase), the stop and TP1/TP2 with the booking split, $ risk and reward on $100 at 10x, R:R, a Strong or Weak confidence tag, a three-step what-to-do and a collapsed "Why this call" (liquidity map, EMAs, trap risk, frozen parameters). Calls are appended to `data/calls.json` and never edited; `python -m app.calls` grades them from public candles into `data/grades.json`; the Track Record tab shows the live record (table, filters, equity curve, max drawdown), kept apart from every backtest. Three rules are frozen and forward-tested, each with its own record: **A** funding extreme plus real-trader herd, fade; **B** big-bar continuation; **C** funding-extreme fade with the 4h EMA 200 (`data/frozen_rules.json`).

**Smart money, S/R and EMAs.** Liquidity levels come from public data only: l2Book walls, liquidation clusters of the tracked wallets, prior-day and today's high/low, round numbers. Over about 2 years on 20 coins a plain post-only limit at the last close matches a market entry (fill rate 98%); a limit placed beyond the nearest stop pool fills only 52% to 67% of the time and does not beat it per signal. The 4h EMA 200 trend filter raises R per signal for both signals but does not pass the reality check (studentised p 0.19 over 168 variants), so it only feeds the Strong/Weak tag. Trap risk is shown as a caution.

**The real-trader funnel.** Votes come from real human traders only, ranked by ROI % and weighted by quality (ROI consistency, win rate times payoff, drawdown control, number of good periods, the human screens), not by size. The Live tab opens with the funnel, regenerated on every sweep:

<!--FUNNEL-->
> **47,173 wallets scanned → 4,443 pass the basic screen → 982 hold HYPE or SOL now → only 36 real traders.**
>
> Dropped among the 982 holders: too few trades 311, deposit games 235, not profitable 187, one-hit wonders 90, hedgers 86, other bots 17, wash 13, market-making bots 7. Degen caption: the leaderboard is mostly bots farming rebates; copy the few humans.
<!--/FUNNEL-->

<!--CENSUS-->
> **Census: 29 real human traders found so far in the original source-by-source pass (early target 100)**, 8 of them only through the new sources. Leaderboard check: 1,500 of 4,262 wallets screened (still running). Per source: leaderboard 4262 found, 1500 screened, 19 real; X posts 3 found, 1 screened, 0 real; web: alphayou 100 found, 91 screened, 3 real; web: github 31 found, 13 screened, 0 real; web: hydromancer 10 found, 2 screened, 0 real; web: underhyper 176 found, 84 screened, 0 real; web: reddit 5 found, 0 screened, 0 real; vault leaders 362 found, 129 screened, 10 real; web: hypertide 180 found, 116 screened, 2 real; web: wangr 20 found, 0 screened, 0 real; leaderboard week+all-time 400 found, 400 screened, 1 real. Same fixed tests for every source, ranked by month ROI %, size gives no weight. Updated 30 Nov 2026, 17:20 IST. The current fastscan of the wider universe stands at 465 verified (strict) and 739 probable; those figures are the ones in the Universe and Herd now blocks.
<!--/CENSUS-->

![Funnel](docs/funnel.svg)

The old leaderboard-only census (the block above) is still incomplete and is not the live count. The full scan has already passed well over 100 wallets on the same fixed checks; the live numbers, including how many of those wallets are in the HYPE and SOL tiers right now, are in the **Herd now** line below. Filters are not loosened to hit a target.

**Memes.** Ten original degen cards plus the thousand-yard-stare meme (painting by Tom Lea, 1944, credited on the card) pop up now and then (tab switch or 60% scroll, at most one every two minutes and three a session, with a "no more memes" toggle). Source: `research/memes/`, files in `site/memes/`.

**Rule C (new, 29 Nov 2026).** The strongest backtest candidate, a funding-extreme fade (z-score 1.5 or more) taken only with the 4h EMA 200 trend and entered with a post-only limit, is now frozen and forward-tested as its own record (`FZE`, parameters in `data/frozen_rules.json`). Backtest, 20 coins over 2 years: 493 trades, 49% winners, +0.25% of the account per trade (95% interval +0.06 to +0.42), but only +0.09% in the second half (interval -0.17 to +0.34) and it does not pass the reality check once every variant is counted. It is a forward test, not an edge.

**Herd widened on 29 Nov 2026 (forward-test change).** The live herd that rule A votes on moved from the original maker-based strict filter (44 traders) to the maker-neutral filter (123 traders), because limit-order use is good practice and no longer counts against a trader (see `docs/filter-audit.md`). It takes effect at the next sweep after the change, and the exact IST time is stamped into `data/herd_versions.json` and shown on the Track Record tab. Every new rule A call carries a `herd_version` field (2 from then on); calls made before it have no field and count as version 1. Past entries in `data/calls.json` are never edited, so the two periods stay separable, and the track record of rule A should be read as two segments, not one.

**Research verdict so far (fresh re-run, 450-wallet pool, 29 Nov 2026).** Nothing passes the bar. Final-rules backtest (post-only limits, quality-only votes, one trade a day): walk-forward second-half mean $100 outcome per cell is $62 to $68 for the final variants, studentised reality check p = 0.37 (raw 0.22) over 48 variant-by-cell series, so no edge is proven. Strongest candidate: the funding-extreme fade with the 4h EMA 200 (2 years, 20 coins, 493 trades, +0.25% of the account per trade, interval +0.06 to +0.42, but +0.09% in the second half with an interval that includes zero); it is now forward-tested live as rule C. Big-bar continuation (rule B) is mildly positive on 16 fresh coins with an interval that includes zero.

Treat it as a sketch, not a verdict on copy-trading in general. It is one short, one-regime window.

<!--STARE-->
<p align="center"><img src="docs/memes/thousand-yard-stare.jpg" alt="me after watching the 10x backtest go to $0" width="420"><br><em>me after watching the 10x backtest go to $0</em><br><sub>Image: Tom Lea, 1944</sub></p>
<!--/STARE-->

## Finding real traders

Votes come only from wallets that pass the human and quality checks, so the size of that pool decides how good the herd can be. Two tools widen the search without loosening any check.

- **fastscan** ([docs/fastscan.md](docs/fastscan.md)): resumable staged scanner. Cheap screens first (account value, month profit), the expensive fill-history and human checks only for survivors. SQLite checkpoints, rate-limited to the public API's weight budget.
- **social finder** ([docs/social-finder.md](docs/social-finder.md)): full addresses that traders publish next to a public handle (leaderboard display names, public Telegram channels, GitHub files, X posts). Public handles only; it never posts or contacts anyone.

- **bulkscan** ([docs/bulkscan.md](docs/bulkscan.md)): scores all ~47,000 leaderboard wallets in one vectorised pass (under 2 seconds, no API calls) and orders the fill-level queue. Hyperliquid's fill archives are Requester Pays, so fills for everyone at once are not available without credentials.
- **hf bulk scan** ([docs/related-work.md](docs/related-work.md), `research/bulkscan_hf.py`): the free public daily fill files on Hugging Face (Hydromancer Reservoir, CC BY 4.0, wallet addresses included) replace the paid S3 archives. 30 days, 257,982 wallets and 183 million fills scored in 12.5 s with no API calls; the 2,493 wallets that pass the bulk checks go to the top of the fastscan queue, and `research/hf_seed.py` fills stage C from the same files. Limit orders are never a reject. Persistence test: wallets picked on the first 15 days were green again on the next 15 for 41% against 26% for anyone, but still lost money on median, so the screen finds something but no copyable edge yet. A zero-shot Chronos-2 forecast of HYPE and SOL under the live-call rules lost money out of sample (p = 0.99 on the reality check).
- **Stage C from public fills**: wallets seeded from those files cost 2 weight, not 20 to 40 or more. Stage C went from 13 to 18 wallets a minute to 475 to 1,240 on seeded wallets, and the backlog of 4,345 cleared in about 55 minutes: verified plus probable grew from 155 to 944. A forward check of the picked wallets (18 Nov onwards) found 76% positive but no better than rejected profitable wallets (permutation p = 0.9996). Details: [docs/fastscan.md](docs/fastscan.md).
- **fastbt** ([docs/fastbt.md](docs/fastbt.md), `research/fastbt.py`): a 3-second vectorised replay of the live call (the exact spec in `data/calls.json`) on HYPE and SOL with herd v1, v2 and an expanded herd, in-sample, out-of-sample and fresh results apart, with fees, slippage, funding, the no-fill rate and a White reality check over 20 variants. Result on 29 Nov 2026: no edge shown (OOS p = 0.25, fresh p = 0.11). It reruns daily from `scripts/box_loop.sh` and feeds the Backtest tab.
- **fastbt ideas** ([docs/fastbt-ideas.md](docs/fastbt-ideas.md), preregistered in [docs/fastbt-prereg.md](docs/fastbt-prereg.md)): 18 variants on the clean window (copying fresh entries of verified traders, a persistence ranking made before the test, funding and crowding filters, strong-conviction-only, constant long and short baselines), direction accuracy, losses avoided and drawdown. Result on 29 Nov 2026: no variant passes (reality check p = 0.47, best variant 8 calls), no new paper rule; the final holdout starts 30 Nov.
- **fastbt walk-forward** ([docs/fastbt-walkforward.md](docs/fastbt-walkforward.md), preregistered in [docs/fastbt-walkforward-prereg.md](docs/fastbt-walkforward-prereg.md)): a year of public fills (18 Nov 2025 to 17 Nov 2026), the herd rebuilt every day from the previous 30 days only, 12 frozen variants over 335 trading days with costs and funding. Result: no variant passes (best E3, +$46.79 on 292 calls, reality check p = 0.75); no new paper rule.
- **Second Hugging Face pass** ([docs/fastbt-hf2.md](docs/fastbt-hf2.md), preregistered in [docs/fastbt-hf2-prereg.md](docs/fastbt-hf2-prereg.md)): order-flow imbalance, liquidation cascade and TimesFM zero-shot on the same 335 days. Result: no variant passes (reality check p = 0.9908); nothing added.
- **OFX forward test** ([docs/ofx-forward.md](docs/ofx-forward.md), preregistered in [docs/ofx-forward-prereg.md](docs/ofx-forward-prereg.md)): the fade-taker-flow lead is tested on new data. A live websocket collector (`research/ofx_collector.py`) gathers real taker flow for one evaluation on 12 Jan 2027; the candle-proxy test for 18 to 28 Nov failed its own gate (0.41 against 0.50) and is not evidence. No paper rule.
- **Profitability study** ([docs/profitability-study.md](docs/profitability-study.md)): of the whole leaderboard and of the real-human set, how many are green over 7 days, 30 days and all-time, after fees on the public fill files; the funnel of why wallets drop; winners versus losers; whether last period's winners stay winners; an "early and consistently right" timing tag (not an insider label); a preregistered copy test of the top-consistency set (it failed). Per-wallet PnL, win rate, drawdown and fill counts are in `data/trader_pnl.json` and on the Live tab.
- **Wallet strategy profiles** ([docs/wallet-profiles.md](docs/wallet-profiles.md)): hold time, entry style, coin mix and time of day for verified and probable wallets. Limit-order use is reported as style, never as a penalty.
- **Wider Hugging Face sources** ([docs/hf-sources.md](docs/hf-sources.md)): after ingesting a full year of Reservoir fill days, other public Hub datasets were searched for wallet addresses (copyability snapshot, builder liquidation panel, account-value snapshots). Order-book and address-free trade feeds were recorded and not used as a wallet source.
- **Profitability-idea tests** ([docs/profit-ideas-results.md](docs/profit-ideas-results.md), preregistered in [docs/profit-ideas-prereg.md](docs/profit-ideas-prereg.md)): follow early-and-consistently-right fresh entries on 3% hours, maker-heavy modest-leverage winners' net flow, and a 90% SOL lean, with costs and a reality check. Result: no variant meets the FRESH pass rule; no paper rule is added. The early-right tag is not an insider label.
- **Hugging Face model tests** ([docs/hf-models-results.md](docs/hf-models-results.md), preregistered in [docs/hf-models-prereg.md](docs/hf-models-prereg.md)): zero-shot TimesFM 2.5 and Chronos-2 on HYPE and SOL, same live-call costs. TabPFN was skipped (license acceptance not available). Moirai was not in the environment. Result: no variant meets the FRESH pass rule; no paper rule is added.
- **Signals with reasons** (Live tab, `research/signals_now.py`, every 12 minutes by `scripts/signals_loop.sh`, which also republishes the site): every current signal (live call, persistent and verified herd lean, live herd, live call rule, fresh entries, entry copy) with a one-line reason built from the real counts, and an append-only history `data/signal_log.json` with the mark at the time and the 4h and 24h outcome once known. For each coin and group (persistent, verified, live herd v2) the Live tab also shows how many wallets are short, long, or flat (no position, or under $100), as a count and share of the whole group, plus the dollar size on each side and the lean among those who hold the coin (for example 63% short of the 30 that hold HYPE). Paper and untested, not advice.

![Fastscan staged funnel](docs/fastscan-stages.svg)

<!--UNIVERSE-->
> **Universe: 1,846,504 wallet addresses tracked** (hf:hub 1,689,088; hf:reservoir 941,174; trades 49,526; leaderboard 47,337; hf:account_values 42,397; lb:week 13,481; lb:alltime 11,553; vault_leader 6,846; explorer 4,738; social:github 4,148; vault_depositor 3,288; social:leaderboard-name 1,482). Trade-feed collector: 49,639 distinct wallets seen in public trades; explorer feed: 4,754 more. Fastscan counted 465 verified (strict) and 739 probable, 1204 in all. Fastscan so far: 18,201 cleared stage A (account value), 17,228 cleared stage B (month profit), 465 verified (strict) and 739 probable from this scan; rates per minute A 518.9, B 47.5, C 92.8. Reservoir fill year: 941,174 wallets over 365 published days. Other Hugging Face Hub address lists: 1,689,088 unique, 864,457 new to the table at ingest (see docs/hf-sources.md).
<!--/UNIVERSE-->

<!--NOW-->
> **Herd now (30 Nov, 17:09 IST).** Universe: 1,846,504 addresses. Fastscan: 465 verified (strict human checks), 739 probable (scored model). Live tiers: 271 verified wallets with a HYPE or SOL record, 105 persistent, 27 on the current live-herd sweep. HYPE — verified: 31 short / 32 long / 208 flat of 271; 51% long of the 63 that hold HYPE; persistent: 14 short / 16 long / 75 flat of 105; 53% long of the 30 that hold HYPE; live herd: 14 short / 9 long / 4 flat of 27; 61% short of the 23 that hold HYPE. SOL — verified: 21 short / 5 long / 245 flat of 271; 81% short of the 26 that hold SOL; persistent: 13 short / 1 long / 91 flat of 105; 93% short of the 14 that hold SOL; live herd: 8 short / 2 long / 17 flat of 27; 80% short of the 10 that hold SOL. Live track record: 2 calls graded, 0 filled, 2 no-fill, equity $100 of $100. Backtest status: no proven edge (0 of 8 quality-weighted cells pass the published bar; walk-forward, the reality check, the herd-lean replay on the larger verified set, the top-consistency copy test, the profitability-idea tests, and the Hugging Face TimesFM/Chronos-2 tests do not pass). Paper only, not advice.
<!--/NOW-->

## Filter audit and public traders

The first version of the human checks rejected most of the known human traders it was tested on, mainly because it read resting limit orders as market making. Limit orders are never a reject: resting orders are good practice, so maker share is neutral or a mild plus everywhere. Market makers are caught by fill rate over 1,000 a day, cents per fill, evenly split buys and sells, or a hedged book. The audit measures every check on public wallets with a source link, and replaces the hard kill switches with a human probability and a separate profit-quality score. Write-up: [docs/filter-audit.md](docs/filter-audit.md).

<!--AUDIT-->
Ground truth: 9 publicly attributed discretionary traders and 7 known market-making or bot wallets, all with fills on record. Share rejected by each old check:

| Old check | Humans | Bots |
| --- | --- | --- |
| Old market-maker rule (over 300 fills/day or maker share over 70%) | 56% | 71% |
| Maker share over 50% | 78% | 57% |
| Over 100 fills a day | 11% | 43% |
| No 4-hour quiet stretch | 22% | 29% |
| Fewer than 12 trading hours | 44% | 57% |
| Fewer than 7 active days | 56% | 71% |
| One hour holds over half the profit | 44% | 71% |
| Not profitable in window | 78% | 43% |

The old rules flagged 8 of 9 humans as non-human. The old market-maker rule hit 2,920 wallets; the median of them made 22 fills a day and 65% made 100 or fewer. The scored model flags 0 of 9 humans and 3 of 7 bots on behaviour alone, and passes 0 of 7 bots as real traders (AUC of human probability 0.83; small sample, so a sanity check, not a fit). Over the 10,867 wallets with fills on record: old rules 435 pass, new model 1646 pass (1275 new).
<!--/AUDIT-->

<!--PUBLIC-->
**Public traders** (14 publicly attributed wallets; handles and sources are public, ownership is not verified by us; ROI is last-30-day perp PnL over mean account value)

| Public handle | Month ROI | Old verdict | New verdict | Attribution |
| --- | --- | --- | --- | --- |
| JamesWynnReal | 66.8% | reject: no_sleep_gap | real trader | [attributed](https://optimistfi.com/perps/traders/james-wynn) |
| MachiBigBrother | -854.9% | reject: one_hit | human-like, not profitable in window | [attributed](https://hyperwatcher.xyz/wallet/0x020ca66c30bec2c4fe3861a94e4db4a498a35872) |
| AguilaTrades | 391.1% | reject: market_maker | unclear: low human probability | [attributed](https://www.panews.io/articles/ev0d83v5) |
| ParallelAiRev | n/a | reject: market_maker | human-like, not profitable in window (window ended 256 days ago) | [attributed](https://optimistfi.com/perps/traders/airev) |
| izebel_eth | n/a | reject: market_maker | human-like, not profitable in window (window ended 120 days ago) | [attributed](https://optimistfi.com/perps/traders/jez-izebel) |
| Qwatio | n/a | reject: maker_share>0.5 | human-like, not profitable in window (window ended 478 days ago) | [attributed](https://hyperscan.online/traders/qwatio) |
| Qwatio (second wallet) | n/a | reject: maker_share>0.5 | human-like, not profitable in window (window ended 423 days ago) | [attributed](https://perpex.co/copy-trading/0x9018960618eff55f5852e345b7cb5661fd2928e1) |
| SilkBtc | 364.8% | reject: market_maker | unclear: low human probability | [self-labelled](https://hyperscan.online/traders/silk) |
| loraclexyz | 223.2% | reject: market_maker | market-maker fill rate | [self-confirmed](https://hyperwatcher.xyz/wallet/0x8def9f50456c6c4e37fa5d3d57f108ed23992dae) |
| pension-usdt.eth | 0.0% | reject: market_maker | human-like, not profitable in window (window ended 93 days ago) | [attributed](https://mrnasdog.com/top-portfolios/pension-usdt-eth) |
| BobbyBigSize | 109.3% | reject: market_maker | market-maker fill rate | [self-labelled](https://in-crypto.app/famous/p/bobbybigsize) |
| Anti-CZ Whale | -365.3% | reject: market_maker | human-like, not profitable in window | [attributed](https://in-crypto.app/famous/p/anti-cz-whale) |
| Andrew Kang (funded address) | n/a | reject: no_sleep_gap | human-like, not profitable in window (window ended 426 days ago) | [linked, unconfirmed](https://optimistfi.com/perps/traders/andrew-kang) |
| Bitcoin OG | n/a | reject: market_maker | human-like, not profitable in window (window ended 301 days ago) | [disputed](https://cointelegraph.com/news/garrett-jin-whale-denies-allegations-shorting-bitcoin) |
<!--/PUBLIC-->

## How the winners trade

![Entry conditions of the winners against all hours](docs/winners-lift.svg)

<!--WINNERS-->
Fills of 14 verified real traders (1,686 round trips, last 120 days). They hold a median of 30 hours; 24% of trades last under an hour, 40% a day or more. Pooled win rate 39% with an average win of 6.0% against an average loss of 4.2%. They are takers: the median trader opens 4% of volume with resting orders, and 49% of trades are built in several fills. Three conditions repeat across traders (stretched from the EMA20, after a 24h move against the trade, funding against the trade). Turned into three fixed rules and tested on 2 years of HYPE and SOL before the study window: 6 of 6 cells lose money, reality-check p = 0.98, deflated Sharpe probability 0.02. No rule passes, none is frozen. [Details](docs/winners.md).
<!--/WINNERS-->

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
