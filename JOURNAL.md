# Journal: Herd of Top Traders

From the first ask to now, in order, with the real numbers. Every chapter says what we asked, what we did, what the data said and what it taught us, including the dead ends. Times are IST on 28 Nov 2026. New batches get appended as the work continues.

**Variants tried so far: 1,300.** Best reality-check p so far: 0.24 (needs 0.05). No proven edge.

*Not financial advice.*

## Chapter 1: The idea: ask the best traders which way they lean
*28 Nov 2026, 19:39 IST*

**The question.** Prafull's ask: take the top 500 traders on Hyperliquid, see if they are long or short HYPE and SOL on 30 minutes, 1 hour and 4 hours, turn that into a probability, and backtest a strategy called Herd of Top Traders with 10x leverage, take-profit and stop-loss, on 30m, 1h, 4h and 1 day. Is it profitable? Scalp only. Do not connect to anything.

**What we did**

- Pulled the public leaderboard, then each wallet's open positions (clearinghouseState) and fills. Every fill carries startPosition, so a wallet's position at any past moment can be rebuilt exactly.
- Defined the herd's lean as P(long): wallets weighted by log(1 + month PnL), shrunk by account size, scaled by conviction.
- Built a backtest engine with taker fees of 4.5 bps, slippage of 3 bps (HYPE) and 2 bps (SOL), real hourly funding, isolated 10x liquidation and 15-minute intrabar fills. Everything reported on a $100 account.
- Hyperliquid keeps no archive of what the top 500 held, so the backtest rebuilds history for a seeded random pool of 450 active wallets: 37.5 days of fills.

**The real numbers**

- 46,950 leaderboard rows read
- 450 wallets in the backtest pool, 37.5 days, $100 account
- fees 0.045%, slippage 0.03% HYPE / 0.02% SOL, funding paid hourly, 10x isolated liquidation

**What it taught us.** History for the top 500 does not exist as a download. Any backtest of this idea is a sample, and a sample of random active wallets flatters the herd if anything. We said that up front and kept going.

![The pipeline: leaderboard to herd lean to rule to a backtest with real costs.](research/journal/img/01-idea.svg)
*The pipeline: leaderboard to herd lean to rule to a backtest with real costs.*

## Chapter 2: v1: $100 into every cell, and every cell lost
*28 Nov 2026, 20:13 IST*

**The question.** Does following the herd with 10x, TP and SL make money on HYPE and SOL at 30m, 1h, 4h and 1d?

**What we did**

- Ran the herd-following rule through all 8 cells (2 coins x 4 timeframes) on the 450-wallet pool.
- HYPE 30m took 7 trades, won 29% of them with a profit factor of 0.35, and turned $100 into $74.35.
- Compounding all-in at 10x on a near coin-flip direction, after fees and slippage, is a machine for going to zero.

**The real numbers**

- HYPE 30m: 7 trades, $74.35
- HYPE 1h: 7 trades, $56.03
- HYPE 4h: 7 trades, $57.44
- HYPE 1d: 1 trades, $123.06
- SOL 30m: 22 trades, $111.58
- SOL 1h: 22 trades, $155.72
- SOL 4h: 17 trades, $117.57
- SOL 1d: 7 trades, $0.00

**What it taught us.** All 8 cells lose. The best result kept $3.15 of the $100 (HYPE, 1 day, 22 trades). At 10x with costs, a herd lean that is no better than 50/50 cannot survive. No amount of exit tuning rescues a signal that has no direction in it.

**Dead end.** Tuning the exit ladder (full TP ladder, break-even stop, trail). It changed how fast we died, not whether.

![Eight $100 equity curves on a log scale. Dashed line is the $100 start.](research/journal/img/02-v1-equity.svg)
*Eight $100 equity curves on a log scale. Dashed line is the $100 start.*

## Chapter 3: Why the winners win, and why copying late does nothing
*28 Nov 2026, 20:42 IST*

**The question.** Top wallets are profitable and copying them lost. What do the winners do differently, and does copying them with a delay keep any of it?

**What we did**

- Split the 450-wallet pool into 201 winners and 235 losers on realised PnL and measured their round trips from fills.
- Measured what happens if you copy a top wallet's new position after 0, 5, 15, 30 and 60 minutes.
- Only 10.9% of the winners look like market makers, so the winners are mostly real directional traders.

**The real numbers**

- payoff (average win / average loss): winners 5.57, losers 0.24
- win rate per round trip: winners 67%, losers 57%
- median hold: winners 237 min, losers 197 min
- copying 536 new-position events: hit rate 49.3% with no delay (1h horizon), 49.4% after 15 minutes, every 95% range straddles 50%

**What it taught us.** The winners do not win more often. They win BIG and lose small (payoff 5.6 against 0.24), they scale into positions and give trades room. That is trade management, not direction. A late copy of their direction is a coin flip, so the thing to copy is how they size and exit, not what they buy.

**Dead end.** Copy-trading with a lag: about 50% hit rate at every delay and horizon.

![Payoff ratio of winning and losing wallets.](research/journal/img/03a-payoff.svg)
*Payoff ratio of winning and losing wallets.*

![Hit rate of copying with a delay, 95% ranges.](research/journal/img/03b-lag.svg)
*Hit rate of copying with a delay, 95% ranges.*

## Chapter 4: The quality screen: about half the top 500 are market makers, 3 are clean
*28 Nov 2026, 20:52 IST*

**The question.** Are the top 500 wallets by PnL even real directional traders? Prafull wanted hedgers, market makers, wash traders, lucky one-hit wonders, tiny accounts and deposit games out, and the rest scored on consistency.

**What we did**

- Wrote a screen with pre-registered thresholds: fill rate and maker share (market maker), offsetting HYPE/SOL or delta-neutral books (hedger), volume with no profit per dollar (wash), no gain in the window, too few trades, best single hour over half of gross profit, mostly red days, open-profit-only gains, big deposits or withdrawals.
- Applied it with no lookahead in the backtest and live, and counted each dropped wallet once, under the first check it failed.
- In the backtest pool, 29 of 444 wallets passed at the end of the window (7% on average).

**The real numbers**

- live sweep 1: 500 screened, 3 passed
- market-maker pace: 241 of 500 (48%)
- no gain in 7 days: 170; too few trades: 35; one lucky hour: 19; deposit games: 12
- backtest pool end of window: not profitable 246, one-hit 72, too few trades 37, market maker 28, passed 29

**What it taught us.** The PnL leaderboard is mostly market makers, lucky single hours and unprofitable-this-week names. Only 3 of the top 500 are clean directional traders, which is far too few to be a herd. A herd needs voters; this screen starves it.

**Dead end.** Using the raw top 500 by PnL as 'the herd'. About half of it is market makers quoting both sides.

![From 46,931 leaderboard rows to 3 clean wallets in the top 500.](research/journal/img/04-funnel.svg)
*From 46,931 leaderboard rows to 3 clean wallets in the top 500.*

## Chapter 5: Prafull's ROI pushback: 386 of the top 500 made 40%+ in a month
*28 Nov 2026, 21:03 IST*

**The question.** 'None of those top traders made 20 to 40% from their trades.' Is that true? Build a herd from traders with high percentage returns instead.

**What we did**

- Read the leaderboard's own month and week return on account value for every wallet with at least $10k.
- Built an ROI-ranked top 500 (best month ROI, positive week) and measured realised return per closed trade from fills.
- Re-ran the state table, the edge tests and the backtest for five herds: PnL top 500 and ROI top 500, each raw and after the wallet screen, plus the later wide-search herd.

**The real numbers**

- PnL top 500: 451 made 20%+ in the month, 386 made 40%+ (median month ROI 89%)
- all 3,973 eligible wallets: 1,517 (38%) made 40%+
- ROI top 500: median month ROI 197%, but the middle wallet's median TRADE returned 0.01% on notional
- raw: second-half log growth -0.082
- clean: second-half log growth -0.142
- roi_raw: second-half log growth -0.097
- roi_clean: second-half log growth -0.148
- real: second-half log growth -0.170

**What it taught us.** The pushback was fair: month ROI on the leaderboard really is huge for most of the top 500. But ROI-ranking the herd did not make its calls any better. All five herds lose on the second half, the least bad (ROI top 500 after the screen) lost 0.16 log growth. Big account returns come from sizing and a few big winners, not from a lean we can read off positions.

**Dead end.** ROI-ranked herd: a thin set of voters, and no better than the PnL herd.

![Share of wallets by month ROI, PnL top 500 against everyone eligible.](research/journal/img/05-roi.svg)
*Share of wallets by month ROI, PnL top 500 against everyone eligible.*

![Second-half result of the five herds.](research/journal/img/05b-cohorts.svg)
*Second-half result of the five herds.*

## Chapter 6: v2: 220 variants and a reality check of 0.90
*28 Nov 2026, 21:25 IST*

**The question.** Can copying how the winners trade (scale in, wide stops, trailing exits, small fixed risk, maker entries, only A+ setups) turn the herd into a profitable strategy? And what about non-herd signals?

**What we did**

- Pre-declared 82 herd-rule variants (cohort x direction x gate x exit) and 138 signal x management variants (herd, EMA trend, Donchian, funding extreme, liquidation-cascade proxy x six management styles).
- Judged only on the second half; the winner was picked on the first half. Added a 3-fold walk-forward, White's reality check and a deflated Sharpe because trying many things and keeping the best one inflates the result.

**The real numbers**

- first pass, 82 herd-rule variants: reality check p = 0.81, deflated Sharpe of the best 0.053
- extended to 220 variants with the signal and management families (as logged at the time): reality check p = 0.90 (a real edge needs 0.05 or less), deflated Sharpe of the best 0.013
- the rule picked on the first half traded 66 times out of sample over 39 days of data
- closest miss, the funding fade with scale-in (fund:|scale3_2): +5.7% log growth on the second half, bootstrap p = 0.078 before counting the other variants

**What it taught us.** No variant cleared the bar: positive out-of-sample growth, a significant p-value, a deflated Sharpe above 0.95 and beating random direction and the market's drift. Managing trades like the winners helped at the margin and did not create direction that was not there. One idea kept showing up near the top: fading extreme funding.

**Dead end.** Herd-follow with winner-style management; the first liquidation-cascade proxy (rarely fired).

![First-half against second-half growth of the first 220 variants.](research/journal/img/06-variants.svg)
*First-half against second-half growth of the first 220 variants.*

## Chapter 7: Teaching a machine: AUC up to 0.61, and the engine cross-check
*28 Nov 2026, 21:08 IST*

**The question.** Can machine learning find patterns the rules missed? Features: herd lean and its change, size-weighted lean, funding, volatility, momentum at several lags, time of day, BTC lead. Labels: triple-barrier win. Models: ridge logistic and gradient boosting, purged walk-forward, trade only when P(win) beats break-even, size with fractional Kelly.

**What we did**

- Borrowed methods from open source and credited them: Alpha158-style features (Qlib), triple-barrier labelling, meta-labelling and purged walk-forward with an embargo (Lopez de Prado), backtesting.py for a cross-check.
- Trained on 5,848 rows with 30 ML variants in the count.
- Cross-checked my backtest engine against backtesting.py on a simple EMA cross: the engine agrees.

**The real numbers**

- out-of-sample AUC: logistic 0.52 to 0.61, gradient boosting 0.41 to 0.58 (0.50 is a coin flip)
- top features: size_lean_pc, cnt_lean_pc, p_pc (clean-herd lean), roc24 (one-day momentum)
- reality check over 216 variants at that point: p = 0.23
- always-short at the same entries beat the model on HYPE 30m ($127 against $99) and was close at 1h ($121 against $124)
- engine cross-check: HYPE 0.634x against 0.652x, SOL 1.006x against 1.023x

**What it taught us.** The models ranked trades a little better than chance, mostly because the market was falling and shorts won: the features that mattered were the herd's size lean and momentum, i.e. drift. Always-shorting beat the model on the fastest cell. And the backtest engine itself is sound (within 3%), so the losses are real, not a bug.

**Dead end.** Meta-labelling the herd's direction with a second model: AUC about 0.5.

![Out-of-sample AUC and top features of the first ML pass.](research/journal/img/07-ml.svg)
*Out-of-sample AUC and top features of the first ML pass.*

![My engine against backtesting.py.](research/journal/img/07b-crosscheck.svg)
*My engine against backtesting.py.*

## Chapter 8: One or two shots a day, hard max 4
*28 Nov 2026, 22:31 IST*

**The question.** '365 trades on HYPE 30m is far too many.' Trade very selectively: at most one open trade, a cooldown, normally 1 to 2 trades a day, a hard maximum of 4, nothing on days without a strong setup, and a higher conviction bar for trades 3 and 4.

**What we did**

- Added the cap to the simulator: first signals of the UTC day that actually get taken, no lookahead; one position at a time; a 30-minute cooldown after every exit.
- Tiered rule: trades 1 and 2 need one confirmation (EMA trend, trending market, clean herd strongly on our side, funding at an extreme); trades 3 and 4 need three; never more than 4.
- Re-ran all 40 signals x 6 management styles x 4 cap modes (960 variants) out of sample on $100, every timeframe, with trades per day shown.

**The real numbers**

- follow:pc with scale-in exits: no cap 0.61/day -4.7%, cap 1 0.52/day -4.8%, cap 2 0.61/day -4.7%, tiered 0.55/day -3.9%
- aplus:pc with scale-in exits: no cap 0.25/day -1.3%, cap 1 0.25/day -1.3%, cap 2 0.25/day -1.3%, tiered 0.25/day -1.3%
- fundH:rl with scale-in exits: no cap 0.69/day +11.7%, cap 1 0.58/day +11.5%, cap 2 0.69/day +11.8%, tiered 0.64/day +12.1%
- funding + herd fade, tiered cap, second half on $100: HYPE 30m $122, HYPE 1h $119, HYPE 4h $103, SOL 30m $119, SOL 1h $110, SOL 4h $105
- reality check over the 1042 Edge-tab variants: p = 0.24

**What it taught us.** The edge-triggered signals were already selective (well under one trade per day per cell), so capping changes little: herd-following still loses, with or without the cap. The only family that stays positive in all six cells is the funding-plus-herd fade, at 0.3 to 1.0 trades a day. Selective mode is the default plan on the Live tab, labelled promising, not proven.

**Dead end.** Capping a losing rule. Fewer trades of a bad bet is a smaller loss, not a profit.

![Trades per day and second-half result for each cap mode.](research/journal/img/08-cap.svg)
*Trades per day and second-half result for each cap mode.*

## Chapter 8b: One trade a day: the Backtest tab, rebuilt with the hard cap
*28 Nov 2026, 23:35 IST*

**The question.** '330+ trades on HYPE 30m looks like bs.' New hard rule everywhere: at most ONE trade per day per asset, or no trade, and only the first setup of the day that clears a high bar, with no lookahead. Re-run the Backtest tab for 30m, 1h, 4h and 1d, HYPE and SOL, $100, 10x.

**What we did**

- Pre-committed the bar before running: the herd must lean at least 0.75 long or 0.25 short (the old rule acted at 0.60 and 0.40). Never tuned.
- Added the cap to the engine: the first decision bar of the UTC day that clears the bar is the day's only trade; later signals that day are skipped. Checked bar by bar in order, so there is no lookahead. The exit model is still picked on the first half only.
- Replaced every number in the Backtest tab. The old uncapped table is kept in an archive section at the bottom, labelled as not the strategy.

**The real numbers**

- HYPE 30m: 18 trades, 0.48 a day, win rate 33%, payoff 1.28, $100 became $63.73
- HYPE 1h: 18 trades, 0.48 a day, win rate 28%, payoff 1.58, $100 became $46.19
- HYPE 4h: 13 trades, 0.35 a day, win rate 31%, payoff 1.14, $100 became $23.48
- HYPE 1d: 8 trades, 0.21 a day, win rate 25%, payoff 1.38, $100 became $21.19
- SOL 30m: 20 trades, 0.53 a day, win rate 30%, payoff 1.25, $100 became $56.01
- SOL 1h: 20 trades, 0.53 a day, win rate 35%, payoff 1.30, $100 became $53.37
- SOL 4h: 16 trades, 0.43 a day, win rate 50%, payoff 1.00, $100 became $0.00
- SOL 1d: 7 trades, 0.19 a day, win rate 29%, payoff 1.45, $100 became $13.02
- before: HYPE 30m took 365 trades and SOL 30m 398; now 18 and 20
- 7 of 7 cells with 8 or more trades lost money; 0 printed
- conviction bar (information only), pooled $100 outcomes: 0.60: 0 of 8 cells positive, 245 trades; 0.65: 0 of 8 cells positive, 217 trades; 0.70: 0 of 8 cells positive, 174 trades; 0.75: 0 of 8 cells positive, 120 trades; 0.80: 3 of 8 cells positive, 60 trades

**What it taught us.** Cutting the trade count from hundreds to about 20 a cell cut the damage: the worst cells now keep $0 to $23 instead of $0.01, and the 30m cells keep $56 to $64. But the cap does not create a direction. Win rates sit near 30% with payoffs of 1.0 to 1.6, so the herd's lean still loses to costs and noise even when it is extreme. A cap on a signal with no edge is a smaller loss, not a profit.

**Dead end.** Herd v1 with a conviction bar and a one-a-day cap: still loses in every cell.

![The uncapped equity curves, for contrast.](research/journal/img/02-v1-equity.svg)
*The uncapped equity curves, for contrast.*

## Chapter 9: Real human traders only: 12 of 966 wallets holding HYPE or SOL
*29 Nov 2026, 00:47 IST*

**The question.** 'Find real human traders, not bots.' Make the filter strict across the full leaderboard: drop high fill rates, wallets with no sleep gap, metronome timing, high maker share, tiny holds, hedged books and API-like order sizes.

**What we did**

- Scanned open positions of all 4,262 leaderboard wallets that survive the base filters; 966 hold or recently held HYPE or SOL, and only those can vote.
- Fetched 30 days of fills for each holder (the 7-day window starved swing traders of trades) and tested: fills per day over 100, maker share over 50%, no daily quiet stretch of 4 hours, gap-timing coefficient of variation under 0.9, over 35% of fills at an identical size, plus hedged or delta-neutral books and the earlier checks.
- The default herd on the Live tab becomes this human cohort once it has at least 8 voters in both coins.

**The real numbers**

- universe 4,262; scanned 4,262; holders 966; passed 12
- dropped for market_maker: 416
- dropped for too_few_trades: 163
- dropped for not_profitable: 111
- dropped for cash_flow: 110
- dropped for one_hit: 50
- dropped for hedger: 45
- dropped for short_record: 21
- dropped for wash: 17
- dropped for maker share: 10
- dropped for no sleep gap: 7
- dropped for fill rate: 3
- dropped for API-like sizes: 1

**What it taught us.** Most 'traders' on the leaderboard are not people at a screen: they are market makers and scripts. What is left is small, which is the point. The live human herd has no backtest of its own yet (history for it cannot be rebuilt past about 5 weeks), so its calls are shown, not trusted.

![From the whole leaderboard to real human traders.](research/journal/img/12-human.svg)
*From the whole leaderboard to real human traders.*

## Batch A: Funding fade, refined: positive in both halves, still unproven
*28 Nov 2026, 22:04 IST*

**The question.** Follow the near miss. Does fading extreme funding work, and does the herd add to it? Also trend-short, session effects, BTC lead-lag, size-weighted lean and a stricter liquidation proxy.

**What we did**

- Added new signals: funding at the 5th/95th percentile, funding plus a clean herd stacked on the paying side, size-weighted lean, short in a downtrend, 2.5 ATR cascades, BTC lag and lead, first-half-picked sessions, then refinements of the funding-plus-herd rule after seeing the first results.
- Counted all of them, including the refinements written after looking.

**The real numbers**

- fund:: first half +2.0%, second half +5.7%
- fund5:: first half +0.8%, second half +10.2%
- fundH:pc: first half +3.8%, second half +10.5%
- fundH:rl: first half +4.3%, second half +11.7%
- fundH:rc: first half +2.1%, second half +7.0%
- fundHtrend:pc: first half +1.2%, second half +10.1%
- size-weighted lean, BTC follow and BTC fade: negative or flat; 2.5 ATR cascades fired once

**What it taught us.** Funding extremes with the herd stacked on the paying side were positive in both halves for every herd definition we tried, and the tiered version finishes above $100 in 6 of 6 cells. That is the most consistent thing we found. It is also a small sample (75 pooled trades), picked after looking, so after counting every variant tried the reality check is p 0.24, nowhere near 0.05.

**Dead end.** Size-weighted lean as a filter, BTC lead-lag (follow loses, fade is flat), 2.5 ATR cascade reversals (1 trade), session effects (small and picked on the first half).

![Funding-fade family, first half against second half.](research/journal/img/09-funding.svg)
*Funding-fade family, first half against second half.*

## Batch B: Two years of candles: the walk-forward pick lost 81%
*28 Nov 2026, 22:14 IST*

**The question.** Is there anything durable that does not need the herd? Candles and funding go back about 2.3 years, so test trend, momentum, mean reversion, funding fade, BTC lead and time-of-week on 4-hour bars with real funding, at 2x leverage, in 60-day walk-forward blocks.

**What we did**

- Pulled 5,001 four-hour bars of SOL, BTC, ETH and 4,341 of HYPE plus full funding history.
- 33 rules, pre-declared. Training before 1 Jun 2025, exam after. At every 60-day block, pick the rule with the best training Sharpe and trade it.
- Added 8 HYPE-against-SOL spread variants.

**The real numbers**

- walk-forward pick: $100 became $19; random picks: median $43 (5th to 95th: $10 to $150)
- reality check p = 0.92 over 33 rules; spread trade p = 0.82
- buy and hold at 2x: HYPE $67, SOL $10; short and hold: HYPE $1, SOL $75
- funding fade on the long history had a NEGATIVE training Sharpe (-1.8) and a positive exam: a regime flip, not stability
- HYPE-against-SOL spread: the fade variant had a training Sharpe of -1.97 and a test Sharpe of +0.65; the follow variants flipped the other way

**What it taught us.** Nothing generic persists across 17 months of exam. Rules that looked good were bad in training and good on the exam, which is a regime accident. The 5-week funding-plus-herd result needs to be read next to this: the plain funding fade did not hold on the longer history, so treat it as a regime bet.

**Dead end.** All 33 long-history rules and all 8 spread variants.

![Training against exam Sharpe of the eight best rules.](research/journal/img/10-long.svg)
*Training against exam Sharpe of the eight best rules.*

## Batch C: Better machine learning on a bigger sample: AUC 0.48 to 0.51
*28 Nov 2026, 22:16 IST*

**The question.** Was the first ML pass limited by 5,848 rows? Give it 18,988 rows from four coins, 44 features and meta-labelling on funding fade and momentum, with ensembles.

**What we did**

- Features: momentum at seven horizons, moving-average ratios, volatility, candle shape, RSI, Bollinger and Donchian position, volume ratio, funding level and its change, BTC, ETH and HYPE moves, time of week.
- Triple-barrier labels (2 ATR target, 1.5 ATR stop, 18 bars), purged expanding walk-forward in 60-day blocks, logistic, gradient boosting and their average, direct and meta-labelled, with and without a one-per-day cap.
- 54 variants in total.

**The real numbers**

- out-of-sample AUC range 0.480 to 0.508
- best variant meta_fund|ens|m0.03: $106 from $100 in 543 days, reality check p = 0.98, deflated Sharpe 0.08
- top gradient-boosting features: fz, std60, btc_r6, f24, hype_r1

**What it taught us.** With four times the data the AUC falls to a coin flip. The 0.55 to 0.61 from the small herd dataset was drift and a short bias in a falling market. More features, ensembles and meta-labelling did not change that. If there is an edge it is not in price, momentum, volatility or funding level alone.

**Dead end.** Ensembles and meta-labelling on funding fade and momentum.

![AUC of every long-history ML variant and the spread trade's sign flip.](research/journal/img/11-ml-long.svg)
*AUC of every long-history ML variant and the spread trade's sign flip.*

## Batch D: Stress test of the one lead: it survives the nudges, not the long history
*28 Nov 2026, 23:19 IST*

**The question.** Does the funding plus herd fade survive being poked? Try other thresholds, stops, holds and costs, put a confidence interval on the $100 result, and run the funding half on every candle we have.

**What we did**

- Pinned the rule first (fundH, wide real-trader herd, funding at the 10/90 percentile, scale-in exits, tiered cap) and changed one knob at a time: funding percentile, herd lean, minimum voters, stop, hold, trail, entry ladder, risk, fees, slippage and the daily cap. 53 settings, all counted as variants.
- Bootstrapped the second half 4,000 times at trade level and in 3-day blocks, and ran 150 placebos each with random times and random sides under the same management and cap.
- Ran the funding half on the full history (4,341 four-hour bars of HYPE, 5,001 of SOL): 24 funding-fade variants plus 12 cost runs, with fees and slippage charged and real funding. The herd half cannot be tested there because wallet fills only reach back about five weeks.
- Added every new series to the reality check: 1,042 before, 1,095 after.

**The real numbers**

- pinned rule, second half: HYPE 30m $122, HYPE 1h $119, HYPE 4h $103, SOL 30m $119, SOL 1h $110, SOL 4h $105; 75 trades
- 52 of 53 settings stayed positive in the second half; worst: min voters 12 at -0.5% log growth (1 of 6 cells above $100, 19 trades)
- funding percentile 5 to 25: +10.0% to +13.7%; herd lean 0.50 to 0.80: +8.5% to +13.0%; stop 2 to 5 ATR: +9.9% to +15.5%
- costs: fees 3x gives +11.1%, slippage 5x gives +11.2%, fees 2x with slippage 3x gives +11.1% (the rule trades about 0.55 times a day per cell, so costs are small)
- minimum voters: 3 gives +12.1%, 8 gives +8.8%, 12 gives -0.5% on 19 trades: a stricter voter minimum leaves too few trades to say anything
- bootstrap, trade level: mean trade +1.00% of the account, 95% range +0.41% to +1.62%, n = 75; average six-cell balance $113, 90% range $107 to $121
- bootstrap, 3-day blocks: mean day +0.60%, 95% range +0.15% to +1.18% over 21 days
- placebos with the same management and cap: random times matched or beat the rule in 0 of 150 draws, random sides in 0 of 150
- funding half on all history, live setting (10/90, 24 hour hold, 2x): HYPE $100 became $2 over 191 trades, SOL $11 over 309; in the last 39 days the same rule made $126 and $152, in the stretch before that $1 and $7
- on all history, random bars with the same count and side mix beat the funding fade Sharpe in 12% (HYPE) and 42% (SOL) of 500 draws; reality check on the 12 long-history funding variants p = 0.85
- reality check, all 1,095 Edge-tab series: studentised p = 0.37 (before the new settings 0.44); the older unscaled version gives 0.04 with the risk-size settings and 0.09 without them, but the risk settings only rescale the same bets, so the studentised number is the fair one; deflated Sharpe of the best 0.0002

**What it taught us.** Inside the 20 day window the lead is sturdy: thresholds, stops, holds and costs barely move it, the bootstrap range sits above $100 and no placebo beats it. That is what a real edge and a lucky regime both look like from the inside. The long history decides it: the funding half alone lost almost everything over two years and the last 39 days were its best stretch, so this window flatters it. The herd gate may add something, but it cannot be tested before the wallet history is longer. Reality-check p stays far from 0.05 once the search is counted. Verdict: still a promising, unproven lead, and a regime bet.

**Dead end.** Reading the bootstrap as proof: it measures luck inside the window, not whether the window is typical.

![Range of the second-half result as each setting is changed.](research/journal/img/13-sensitivity.svg)
*Range of the second-half result as each setting is changed.*

![Bootstrap of the average second-half balance, with trade-level and day-block ranges.](research/journal/img/14-bootstrap.svg)
*Bootstrap of the average second-half balance, with trade-level and day-block ranges.*

![The funding half alone on the full history against the herd window.](research/journal/img/14b-long-funding.svg)
*The funding half alone on the full history against the herd window.*

## Chapter 10: Calls with a price, and a Track Record nobody can edit
*29 Nov 2026, 00:20 IST*

**The question.** 'Be a good caller with real calls and real ROI.' Every call needs a side, entry zone, stop, two targets with the booking split, 10x, dollars at risk and at reward on $100, the risk to reward, a probability and an expected ROI after fees, how long it stays valid and what invalidates it. Log every call with a timestamp, grade it automatically from public candles and keep the live record apart from any backtest.

**What we did**

- Pinned a single call format before grading anything: a limit at the last close valid for an hour, a stop 3 ATR away, half off at 2R, half at 4R, the stop to breakeven after the first target, a 24 hour expiry, 2% of the account risked at 10x. The format was picked on the first half of 39 days only.
- Wrote the call rule: funding at an extreme and the real-trader herd stacked on the paying side, then fade both. At most one call a day per coin; otherwise the page says NO CALL and why.
- Calls are appended to a file that is never edited. Each call is graded by replaying the public 15 minute candles with the same simulator as the backtest, and its final grade is written once. The Track Record tab shows live calls and, separately, the backtest of the same format labelled as a backtest.

**The real numbers**

- backtest of the format (not live), 39 days, both coins, 1 per day cap: 43 filled trades, 49% winners, payoff 2.07, $100 became $136, max drawdown 7.1%
- second half, the only part that did not choose the format: 23 trades, 52% winners, +24.4%
- live record at launch: 0 calls. Both coins read NO CALL at the first check, so the live win rate and ROI are empty until real calls close

**What it taught us.** A call is only worth something with a record that cannot be improved afterwards. The backtest number is a prior, not a forecast: 20 days, one regime, chosen after looking. The first real evidence is whatever the live Track Record shows after enough closed calls.

![A call priced on a ladder: entry, stop, two targets, breakeven, and the dollars at risk and at reward.](research/journal/img/15-call-ticket.svg)
*A call priced on a ladder: entry, stop, two targets, breakeven, and the dollars at risk and at reward.*

## Chapter 11: The hunt under the one-a-day cap: nothing passes, one family is worth watching
*29 Nov 2026, 00:50 IST*

**The question.** Find the best strategy that is profitable out of sample with at most one trade a day per coin, validated walk-forward, with a reality check and costs. If nothing passes, say so, name the strongest candidate and say what would confirm it.

**What we did**

- Built a new one-trade-a-day tester on every 4 hour bar there is (724 days of HYPE and SOL; BTC and ETH only as cross-checks), with real funding, fees, slippage, 2% risk per trade, notional capped at 3x.
- Tried six families not run in this form before: volatility squeeze breakout, prior-day high/low sweep reversal, big-bar continuation and reversal, RSI extremes, and the funding fade with and without a trend or chop gate: 128 variants, all counted.
- Selection was walk-forward only: 60 day blocks, pick the best training Sharpe, trade the next block. Then a studentised reality check, deflated Sharpe, doubled costs, a random-side placebo, and BTC and ETH as coins the choice never saw.

**The real numbers**

- walk-forward pick: $100 became $103; random picks: median $95 (5th to 95th $79 to $113)
- reality check over 128 variants: raw p = 0.79, studentised p = 0.23; deflated Sharpe of the best = 0.12
- by family, median Sharpe in the second period: bigbar_cont +0.96, bigbar_rev -1.43, fundfade -0.44, fundfade_chop -1.29, fundfade_trend -0.18, rsi -0.89, squeeze +0.32, sweep +0.26
- never positive in the exam: big-bar reversal, RSI extremes, the funding fade with and without a chop gate. The trend-gated funding fade was positive in only 31% of settings
- strongest candidate: big-bar continuation (a 4 hour bar closing 1.5 ATR or more from its open, trade the same way; stop 2.5 ATR, target 3R, 48 hour limit): HYPE $136 in 88 trades, SOL $114 in 143; on BTC $109 and ETH $167, coins it was never tuned on
- the same candidate with costs doubled and slippage tripled: HYPE $129, SOL $101, BTC $89, ETH $146
- the 2.5 ATR version: only 11 HYPE and 19 SOL trades in two years; placebo with random sides matched or beat HYPE in 0.7% of draws
- both sides pay: long and short legs were each positive on HYPE and ETH, so it is not a bull-market lean (HYPE rose 4.6x over the window)

**What it taught us.** Nothing here passes the bar. The walk-forward pick did no better than random picks, and after counting 128 variants the reality check is nowhere near 0.05. The one family that keeps showing up positive is continuation after a very large 4 hour bar. Over the whole window it is positive on all four coins in the 1.5 ATR version, and on both the long and the short side for HYPE and ETH. But SOL and BTC lost in the second half, BTC loses a little with costs doubled, the trade-level confidence intervals on BTC and ETH still reach zero, and the family was found by looking. Only a forward sample of its own, with the rule frozen first, can confirm it.

**Dead end.** Squeeze breakouts, prior-day sweep fades, big-bar reversals, RSI extremes, and the funding fade without the herd: none beat random.

![Median second-period Sharpe of the eight families.](research/journal/img/16-families.svg)
*Median second-period Sharpe of the eight families.*

![Big-bar continuation by coin, at base and stressed costs.](research/journal/img/16b-bigbar.svg)
*Big-bar continuation by coin, at base and stressed costs.*

## Chapter 12: Be the smart money: limit entries, liquidity pools, EMAs and trap risk
*29 Nov 2026, 01:13 IST*

**The question.** Does entering with a post-only limit at a smart level (just beyond a stop pool, after a sweep and reclaim) beat a market entry for the same signals? Do EMAs 20, 50 and 200 help as a trend filter? Can we flag trap risk? Limit orders only, with maker fees, and unfilled orders count as no trade.

**What we did**

- Built a liquidity snapshot from public data only: the l2Book resting walls, the liquidation prices of the wallets we already track (binned into 0.4%-of-price clusters), prior-day and today's high and low, equal highs and lows, round numbers, and EMAs 20, 50 and 200 on 1h and 4h.
- Replayed two signals (big-bar continuation and the funding fade) on 20 coins and about 2 years of 4h bars, with three entries each: a market entry, a plain post-only limit at the last close, and a limit just beyond the nearest stop pool (wait for the sweep, then enter on the reclaim). Limits fill only when price trades through; stop first in the fill bar; maker 0.015%, taker 0.045% plus slippage, real funding.
- Counted all 40 variants in the reality check, on top of the earlier 128 (168 in total).

**The real numbers**

- big bar, market: +0.048 R a trade; plain limit at the close: +0.045 R, fills 98%, 43 missed; pool limit: +0.073 R a trade but fills only 67% (966 missed), so +0.049 R per signal
- funding fade, market: -0.022 R; plain limit: -0.022 R, fills 99%; pool limit: +0.012 R, fills 52% (1332 missed), +0.006 R per signal
- the trades the pool limit missed were the good ones: a market entry on them would have averaged +0.38 R (big bar) and +0.35 R (funding fade)
- EMA 200 alignment (long above, short below the 4h EMA 200), plain limit: funding fade -0.022 R to +0.124 R on 493 trades (win 49%), big bar +0.045 R to +0.065 R; $100 pooled 106 and 114
- the reality check over all 168 variants: raw p = 0.23, studentised p = 0.19, so EMA 200 is not a proven filter
- strongest candidate so far, funding fade only with the 4h EMA 200 trend (plain limit): 493 trades, 49% winners, +0.124 R, mean +0.25% of the account (95% interval +0.06 to +0.42); first half +0.204 R, second half +0.045 R (interval -0.17 to +0.34, includes zero); 13 of 20 coins positive; costs doubled and slippage tripled +0.104 R
- trap risk (price sitting right before a big pool in the trade's direction) lowered the average R of the flagged big-bar trades (0.023 against 0.074), so it is shown as a caution on the card

**What it taught us.** A plain post-only limit at the last close gives the same R as a market entry, fills 98% of the time and pays maker fees, so every live call now uses it. Waiting for a sweep sounds smart but the best trades often never sweep: the missed ones were the winners. EMA 200 alignment raises R per signal in both signals, which is why it feeds the Strong or Weak tag on the card, but it does not pass the reality check, so it is not a gate. Nothing here is a proven edge.

**Dead end.** Sweep-and-reclaim limit entries beyond a pool: lower fill rate, no better R per signal. Not promoted.

![R per signal for a market entry, a limit at the close and a pool limit.](research/journal/img/17-limits.svg)
*R per signal for a market entry, a limit at the close and a pool limit.*

![R per signal with and without the EMA trend filter.](research/journal/img/17b-ema.svg)
*R per signal with and without the EMA trend filter.*

![The liquidity map around the HYPE call: stop pools, EMAs and the call levels.](research/journal/img/17d-liquidity-map.svg)
*The liquidity map around the HYPE call: stop pools, EMAs and the call levels.*

## Chapter 13: Sixteen fresh coins: the frozen big-bar rule, opening-range breakout and relative strength
*29 Nov 2026, 01:13 IST*

**The question.** With the big-bar rule frozen, does it still work on coins that were never used to choose anything? Do two new families, an opening-range breakout and relative strength between coins, have an edge under the one-a-day cap?

**What we did**

- Fetched about 2 years of 15m and 4h candles for 16 more coins (AAVE, ADA, APT, ARB, AVAX, BNB, DOGE, INJ, LINK, LTC, NEAR, OP, SUI, TIA, WLD, XRP) from the public API and ran the frozen rule exactly as it is, with no tuning.
- Ran an opening-range breakout and relative-strength follow and fade on the same coins with the same costs, plus a random-side placebo and a doubled-cost, tripled-slippage stress.
- Froze both live rules in the Track Record with their parameters and a timestamp, so any change would count as a new rule starting from an empty record.

**The real numbers**

- big-bar continuation on 16 fresh coins: 2261 trades, win 43%, mean +0.057% of the account per trade, 95% interval -0.030% to +0.146% (includes zero); 9 of 16 coins ended up; median $100 became $104.6, and $94.1 with costs doubled and slippage tripled (4 coins up)
- opening-range breakout: 5933 trades, mean +0.025%, interval -0.026% to +0.072%; median $107.7 base, $77.6 stressed. Edge gone under stress
- relative strength follow: 114 trades, mean +0.132%, interval -0.30% to +0.60%; fade: 123 trades, mean +0.010%. Random sides beat the actual result in 35% and 62% of placebo runs: no edge
- frozen rules in the Track Record: A = funding extreme plus real-trader herd, fade (1h ATR stop 3, TP1 2R, TP2 4R, breakeven after TP1, 24h expiry); B = a 4h bar of 1.5 ATR or more, continue (stop 2.5 ATR, 3R target, 48h limit, entry a post-only limit valid 8h)

**What it taught us.** The big-bar rule is the only family that stays on the right side of zero on coins it never saw, but the margin is thin: the interval includes zero and it fades toward $94 when costs double. That is a candidate worth watching forward, not an edge. The opening-range breakout and relative strength add nothing. The live Track Record is now the real test.

**Dead end.** Opening-range breakout and relative strength, follow or fade: no edge on 16 fresh coins.

![Mean profit per trade with the 95% interval on 16 fresh coins.](research/journal/img/17c-oos.svg)
*Mean profit per trade with the 95% interval on 16 fresh coins.*

## Chapter 14: Counting real traders: 46,949 wallets in, 12 out, weighted by quality
*29 Nov 2026, 01:13 IST*

**The question.** Grow the cohort of real, human, good traders (the target was 100) without loosening the bot, hedger and wash filters, rank them by ROI % rather than dollars, and weight their votes by trader quality, never by account or position size.

**What we did**

- Scanned the whole leaderboard across the all-time, month and week windows, not just the top 500, and every wallet that survives the base screen gets a current-positions check and a 30-day fill record check. The scan runs in the background with rate limits and a disk cache, so an interrupted run resumes.
- Kept every filter as it was: market-maker, hedger, wash, one-hit, deposit-game and bot tests, plus a minimum account size that only keeps out dust.
- Ranked survivors by their return on account value (ROI %, net of deposits and withdrawals) and weight votes by quality: ROI consistency, win rate times payoff, drawdown control, number of good periods and the human screens. Account size and position size do not enter the weight.
- Put the funnel on the Live tab as a headline with a live counter, updated on every sweep.

**The real numbers**

- 46,949 wallets on the leaderboard, 3,980 pass the basic screen, 966 hold HYPE or SOL now, 12 pass as real human traders
- dropped, by first failing test: market_maker 416, too_few_trades 163, not_profitable 111, cash_flow 110, one_hit 50, hedger 45, short_record 21, wash 17, maker share 10, no sleep gap 7, fill rate 3, API-like sizes 1
- 12 of the target 100: 88 short. The leaderboard has no more wallets that pass the filters, and the public API does not expose trade-level addresses, so large HYPE/SOL/BTC/ETH fills cannot be traced to wallets. Lowering the account floor to $2,000 adds only about 290 wallets

**What it taught us.** 100 real human good traders is not reachable honestly today: most holders are market-making bots, and the humans who pass are rare. Loosening the filters would reach 100 by letting bots and wash traders back in, which would make the herd worse. So the number stays small, shown plainly, and the herd votes by quality.

**Dead end.** Reaching 100 by widening: the extra wallets were bots, hedgers or one-hit accounts.

![The funnel from leaderboard wallets to real human traders, and why the rest were dropped.](research/journal/img/19-funnel.svg)
*The funnel from leaderboard wallets to real human traders, and why the rest were dropped.*

## Chapter 15: Memes, the one-card call and the Track Record table
*29 Nov 2026, 01:13 IST*

**The question.** Make the site easier to read and a bit more fun, and make what-to-do crystal clear on every call.

**What we did**

- Ten original degen meme cards (drawn motifs, monochrome with one crayon accent) in a non-blocking pop-up: on a tab switch or after 60% scroll, at most one every two minutes and three a session, no repeats until all have shown, and a no-more-memes toggle.
- One simple card per coin: the action line, one post-only limit with a fill-by time (cancel if not filled, do not chase), stop and TP1/TP2 with the $ on $100, confidence Strong or Weak, and a three-step what-to-do. Zones, the liquidity map, EMAs, trap risk and reasons are in a collapsed Why this call.
- A professional Track Record: a table with the time in IST, side, entry, stop, targets, result, ROI % and $, and R, filters by coin and rule, a summary strip (calls, win rate, total ROI, average R, max drawdown) and a live equity curve that only appears after two closed calls.

**The real numbers**

- frozen rules, forward-tested and counted separately: A (funding + herd fade) and B (big-bar continuation), each with its parameters fixed and timestamped
- the first live call, HYPE-20261128-1816, was logged at 23:46 IST on 28 Nov 2026 and is never edited; its result is graded from public candles

**What it taught us.** The honest part of the product is the Track Record: forward calls, logged before the outcome, void when the limit never fills. The cards are for clarity only; neither rule is proven.

![A call as a ticket: entry, stop, targets and the dollars on $100.](research/journal/img/15-call-ticket.svg)
*A call as a ticket: entry, stop, targets and the dollars on $100.*
