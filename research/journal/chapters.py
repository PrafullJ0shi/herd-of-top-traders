"""The research journal, as data. Append a dict to CH after every batch, then run research/journal/build_journal.py.
Every number below is read from a result file in this repo (or printed from one) at build time. Times are IST."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
J = lambda p: json.loads((ROOT / p).read_text())


def total_variants(v2, lj, mj, pj):
    t = v2["n_variants_total"] + 30 + lj["reality"]["n_variants"] + mj["reality"]["n_variants"] + pj["reality"]["n_variants"]
    p = ROOT / "research/stress/stress_herd.json"
    if p.exists():
        sh = J("research/stress/stress_herd.json"); sl = J("research/stress/stress_long.json")
        t += sh["reality"]["n_new"] + len(sl["rows"]) + len(sl["costs"])
    return t


def chapters():
    rc = J("research/v2/v2.json")["reality_check_p"]
    bt = J("site/data/backtest.json"); why = J("research/why/why.json"); edge = J("site/data/edge.json"); v2 = J("research/v2/v2.json")
    ml = J("research/ml/ml.json"); cc = J("research/crosscheck/crosscheck.json"); lj = J("research/long/long.json"); mj = J("research/long/ml_long.json"); pj = J("research/long/pairs.json")
    ev = J("research/edge/edge_variants.json"); roi = edge["roi"]; qb = edge["quality_backtest"]
    q1 = json.load(open("/tmp/data_bak/data/herd.json"))["cohort"]["quality"] if Path("/tmp/data_bak/data/herd.json").exists() else None
    tp = why["trip_pnl"]; lag = why["lag"]["by_delay"]
    st = lambda c, t: bt["main"][c][t]["stats"]
    usd = lambda c, t: 100 * (1 + st(c, t)["total_return"])
    cells = ["30m", "1h", "4h", "1d"]
    CH = []
    CH.append(dict(id="idea", hand="h-ch1", ts="28 Nov 2026, 19:39 IST", batch="Chapter 1",
        title="The idea: ask the best traders which way they lean",
        question="Prafull's ask: take the top 500 traders on Hyperliquid, see if they are long or short HYPE and SOL on 30 minutes, 1 hour and 4 hours, turn that into a probability, and backtest a strategy called Herd of Top Traders with 10x leverage, take-profit and stop-loss, on 30m, 1h, 4h and 1 day. Is it profitable? Scalp only. Do not connect to anything.",
        did=["Pulled the public leaderboard, then each wallet's open positions (clearinghouseState) and fills. Every fill carries startPosition, so a wallet's position at any past moment can be rebuilt exactly.",
             "Defined the herd's lean as P(long): wallets weighted by log(1 + month PnL), shrunk by account size, scaled by conviction.",
             "Built a backtest engine with taker fees of 4.5 bps, slippage of 3 bps (HYPE) and 2 bps (SOL), real hourly funding, isolated 10x liquidation and 15-minute intrabar fills. Everything reported on a $100 account.",
             "Hyperliquid keeps no archive of what the top 500 held, so the backtest rebuilds history for a seeded random pool of 450 active wallets: 37.5 days of fills."],
        numbers=[f"{edge['roi']['leaderboard_rows']:,} leaderboard rows read", "450 wallets in the backtest pool, 37.5 days, $100 account", "fees 0.045%, slippage 0.03% HYPE / 0.02% SOL, funding paid hourly, 10x isolated liquidation"],
        taught="History for the top 500 does not exist as a download. Any backtest of this idea is a sample, and a sample of random active wallets flatters the herd if anything. We said that up front and kept going.",
        dead=None, images=[("01-idea.svg", "The pipeline: leaderboard to herd lean to rule to a backtest with real costs.")]))
    n30 = st("HYPE", "30m")
    CH.append(dict(id="v1", hand="h-ch2", ts="28 Nov 2026, 20:13 IST", batch="Chapter 2",
        title="v1: $100 into every cell, and every cell lost",
        question="Does following the herd with 10x, TP and SL make money on HYPE and SOL at 30m, 1h, 4h and 1d?",
        did=["Ran the herd-following rule through all 8 cells (2 coins x 4 timeframes) on the 450-wallet pool.",
             f"HYPE 30m took {n30['n']} trades, won {n30['win_rate']*100:.0f}% of them with a profit factor of {n30['profit_factor']:.2f}, and turned $100 into ${usd('HYPE','30m'):.2f}.",
             "Compounding all-in at 10x on a near coin-flip direction, after fees and slippage, is a machine for going to zero."],
        numbers=[f"{c} {t}: {st(c,t)['n']} trades, ${usd(c,t):.2f}" for c in ("HYPE", "SOL") for t in cells],
        taught="All 8 cells lose. The best result kept $3.15 of the $100 (HYPE, 1 day, 22 trades). At 10x with costs, a herd lean that is no better than 50/50 cannot survive. No amount of exit tuning rescues a signal that has no direction in it.",
        dead="Tuning the exit ladder (full TP ladder, break-even stop, trail). It changed how fast we died, not whether.",
        images=[("02-v1-equity.svg", "Eight $100 equity curves on a log scale. Dashed line is the $100 start.")]))
    CH.append(dict(id="winners", hand="h-ch3", ts="28 Nov 2026, 20:42 IST", batch="Chapter 3",
        title="Why the winners win, and why copying late does nothing",
        question="Top wallets are profitable and copying them lost. What do the winners do differently, and does copying them with a delay keep any of it?",
        did=[f"Split the 450-wallet pool into {why['winners']['n']} winners and {why['winners']['losers']} losers on realised PnL and measured their round trips from fills.",
             "Measured what happens if you copy a top wallet's new position after 0, 5, 15, 30 and 60 minutes.",
             f"Only {why['mm_like_share_of_winners']*100:.1f}% of the winners look like market makers, so the winners are mostly real directional traders."],
        numbers=[f"payoff (average win / average loss): winners {tp['winners']['payoff']:.2f}, losers {tp['losers']['payoff']:.2f}",
                 f"win rate per round trip: winners {tp['winners']['win_rate']*100:.0f}%, losers {tp['losers']['win_rate']*100:.0f}%",
                 f"median hold: winners {why['hold_minutes']['winners'][2]:.0f} min, losers {why['hold_minutes']['losers'][2]:.0f} min",
                 f"copying {why['lag']['events_from_top_wallets']} new-position events: hit rate {lag['0']['1h']['hit']*100:.1f}% with no delay (1h horizon), {lag['15m']['1h']['hit']*100:.1f}% after 15 minutes, every 95% range straddles 50%"],
        taught="The winners do not win more often. They win BIG and lose small (payoff 5.6 against 0.24), they scale into positions and give trades room. That is trade management, not direction. A late copy of their direction is a coin flip, so the thing to copy is how they size and exit, not what they buy.",
        dead="Copy-trading with a lag: about 50% hit rate at every delay and horizon.",
        images=[("03a-payoff.svg", "Payoff ratio of winning and losing wallets."), ("03b-lag.svg", "Hit rate of copying with a delay, 95% ranges.")]))
    qr = q1["reasons"] if q1 else {}
    CH.append(dict(id="quality", hand="h-ch4", ts="28 Nov 2026, 20:52 IST", batch="Chapter 4",
        title="The quality screen: about half the top 500 are market makers, 3 are clean",
        question="Are the top 500 wallets by PnL even real directional traders? Prafull wanted hedgers, market makers, wash traders, lucky one-hit wonders, tiny accounts and deposit games out, and the rest scored on consistency.",
        did=["Wrote a screen with pre-registered thresholds: fill rate and maker share (market maker), offsetting HYPE/SOL or delta-neutral books (hedger), volume with no profit per dollar (wash), no gain in the window, too few trades, best single hour over half of gross profit, mostly red days, open-profit-only gains, big deposits or withdrawals.",
             "Applied it with no lookahead in the backtest and live, and counted each dropped wallet once, under the first check it failed.",
             f"In the backtest pool, {qb['passing_at_end']} of {qb['covered_at_end']} wallets passed at the end of the window ({qb['pass_share_mean']*100:.0f}% on average)."],
        numbers=[f"live sweep 1: {q1['screened']} screened, {q1['passed']} passed" if q1 else "", f"market-maker pace: {qr.get('market_maker')} of 500 ({qr.get('market_maker',0)/5:.0f}%)" if q1 else "",
                 f"no gain in 7 days: {qr.get('not_profitable')}; too few trades: {qr.get('too_few_trades')}; one lucky hour: {qr.get('one_hit')}; deposit games: {qr.get('cash_flow')}" if q1 else "",
                 f"backtest pool end of window: not profitable {qb['reasons_at_end']['not_profitable']}, one-hit {qb['reasons_at_end']['one_hit']}, too few trades {qb['reasons_at_end']['too_few_trades']}, market maker {qb['reasons_at_end']['market_maker']}, passed {qb['reasons_at_end']['passed']}"],
        taught="The PnL leaderboard is mostly market makers, lucky single hours and unprofitable-this-week names. Only 3 of the top 500 are clean directional traders, which is far too few to be a herd. A herd needs voters; this screen starves it.",
        dead="Using the raw top 500 by PnL as 'the herd'. About half of it is market makers quoting both sides.",
        images=[("04-funnel.svg", "From 46,931 leaderboard rows to 3 clean wallets in the top 500.")]))
    p, a = roi["pnl_cohort"]["n_month_roi_ge"], roi["all_eligible"]["n_month_roi_ge"]
    CH.append(dict(id="roi", hand="h-ch5", ts="28 Nov 2026, 21:03 IST", batch="Chapter 5",
        title="Prafull's ROI pushback: 386 of the top 500 made 40%+ in a month",
        question="'None of those top traders made 20 to 40% from their trades.' Is that true? Build a herd from traders with high percentage returns instead.",
        did=["Read the leaderboard's own month and week return on account value for every wallet with at least $10k.",
             "Built an ROI-ranked top 500 (best month ROI, positive week) and measured realised return per closed trade from fills.",
             "Re-ran the state table, the edge tests and the backtest for five herds: PnL top 500 and ROI top 500, each raw and after the wallet screen, plus the later wide-search herd."],
        numbers=[f"PnL top 500: {p['0.2']} made 20%+ in the month, {p['0.4']} made 40%+ (median month ROI {roi['pnl_cohort']['month_roi_pctl'][2]*100:.0f}%)",
                 f"all {roi['eligible_turnover_ok']:,} eligible wallets: {a['0.4']:,} ({a['0.4']/roi['eligible_turnover_ok']*100:.0f}%) made 40%+",
                 f"ROI top 500: median month ROI {roi['roi_cohort_top500']['month_roi_pctl'][2]*100:.0f}%, but the middle wallet's median TRADE returned {roi['pool_trades']['median_trip_return_on_notional_pctl'][2]*100:.2f}% on notional",
                 *[f"{k}: second-half log growth {v['oos_log_growth']:+.3f}" for k, v in edge['cohort_compare']['cohorts'].items()]],
        taught="The pushback was fair: month ROI on the leaderboard really is huge for most of the top 500. But ROI-ranking the herd did not make its calls any better. All five herds lose on the second half, the least bad (ROI top 500 after the screen) lost 0.16 log growth. Big account returns come from sizing and a few big winners, not from a lean we can read off positions.",
        dead="ROI-ranked herd: a thin set of voters, and no better than the PnL herd.",
        images=[("05-roi.svg", "Share of wallets by month ROI, PnL top 500 against everyone eligible."), ("05b-cohorts.svg", "Second-half result of the five herds.")]))
    wf = [(c['picked'], c['test_lg']) for c in ev['walk_forward']] if isinstance(ev.get('walk_forward'), list) else []
    CH.append(dict(id="v2", hand="h-ch6", ts="28 Nov 2026, 21:25 IST", batch="Chapter 6",
        title="v2: 220 variants and a reality check of 0.90",
        question="Can copying how the winners trade (scale in, wide stops, trailing exits, small fixed risk, maker entries, only A+ setups) turn the herd into a profitable strategy? And what about non-herd signals?",
        did=[f"Pre-declared {ev['n_variants']} herd-rule variants (cohort x direction x gate x exit) and 138 signal x management variants (herd, EMA trend, Donchian, funding extreme, liquidation-cascade proxy x six management styles).",
             "Judged only on the second half; the winner was picked on the first half. Added a 3-fold walk-forward, White's reality check and a deflated Sharpe because trying many things and keeping the best one inflates the result."],
        numbers=[f"first pass, {ev['n_variants']} herd-rule variants: reality check p = {ev['reality_check_p']:.2f}, deflated Sharpe of the best {ev['dsr']:.3f}",
                 "extended to 220 variants with the signal and management families (as logged at the time): reality check p = 0.90 (a real edge needs 0.05 or less), deflated Sharpe of the best 0.013",
                 f"the rule picked on the first half traded {ev['picked_oos_trades']} times out of sample over {ev['days']} days of data",
                 "closest miss, the funding fade with scale-in (fund:|scale3_2): +5.7% log growth on the second half, bootstrap p = 0.078 before counting the other variants"],
        taught="No variant cleared the bar: positive out-of-sample growth, a significant p-value, a deflated Sharpe above 0.95 and beating random direction and the market's drift. Managing trades like the winners helped at the margin and did not create direction that was not there. One idea kept showing up near the top: fading extreme funding.",
        dead="Herd-follow with winner-style management; the first liquidation-cascade proxy (rarely fired).",
        images=[("06-variants.svg", "First-half against second-half growth of the first 220 variants.")]))
    ac = ml["auc"]
    lg_ = [d[k] for d in ac["dir:logit"].values() for k in ("long", "short") if d.get(k) is not None]
    gb_ = [d[k] for d in ac["dir:gbm"].values() for k in ("long", "short") if d.get(k) is not None]
    CH.append(dict(id="ml", hand="h-ch7", ts="28 Nov 2026, 21:08 IST", batch="Chapter 7",
        title="Teaching a machine: AUC up to 0.61, and the engine cross-check",
        question="Can machine learning find patterns the rules missed? Features: herd lean and its change, size-weighted lean, funding, volatility, momentum at several lags, time of day, BTC lead. Labels: triple-barrier win. Models: ridge logistic and gradient boosting, purged walk-forward, trade only when P(win) beats break-even, size with fractional Kelly.",
        did=["Borrowed methods from open source and credited them: Alpha158-style features (Qlib), triple-barrier labelling, meta-labelling and purged walk-forward with an embargo (Lopez de Prado), backtesting.py for a cross-check.",
             f"Trained on {ml['n_rows']:,} rows with 30 ML variants in the count.",
             "Cross-checked my backtest engine against backtesting.py on a simple EMA cross: the engine agrees."],
        numbers=[f"out-of-sample AUC: logistic {min(lg_):.2f} to {max(lg_):.2f}, gradient boosting {min(gb_):.2f} to {max(gb_):.2f} (0.50 is a coin flip)",
                 "top features: size_lean_pc, cnt_lean_pc, p_pc (clean-herd lean), roc24 (one-day momentum)",
                 f"reality check over {ml['robust']['n_variants_total_all_passes']} variants at that point: p = {ml['robust']['reality_check_p']:.2f}",
                 "always-short at the same entries beat the model on HYPE 30m ($127 against $99) and was close at 1h ($121 against $124)",
                 f"engine cross-check: HYPE {cc['HYPE']['my_multiple']:.3f}x against {cc['HYPE']['backtesting_py_multiple']:.3f}x, SOL {cc['SOL']['my_multiple']:.3f}x against {cc['SOL']['backtesting_py_multiple']:.3f}x"],
        taught="The models ranked trades a little better than chance, mostly because the market was falling and shorts won: the features that mattered were the herd's size lean and momentum, i.e. drift. Always-shorting beat the model on the fastest cell. And the backtest engine itself is sound (within 3%), so the losses are real, not a bug.",
        dead="Meta-labelling the herd's direction with a second model: AUC about 0.5.",
        images=[("07-ml.svg", "Out-of-sample AUC and top features of the first ML pass."), ("07b-crosscheck.svg", "My engine against backtesting.py.")]))
    cg = v2["cap_grid"]
    def capline(s):
        parts = []
        for c, lab in ((0, "no cap"), (1, "cap 1"), (2, "cap 2"), ("tier", "tiered")):
            x = cg[s]["scale3_2"][str(c)]
            parts.append(f"{lab} {x['tpd']:.2f}/day {x['oos_lg']*100:+.1f}%")
        return f"{s} with scale-in exits: " + ", ".join(parts)
    CH.append(dict(id="cap", hand="h-ch8", ts="28 Nov 2026, 22:31 IST", batch="Chapter 8",
        title="One or two shots a day, hard max 4",
        question="'365 trades on HYPE 30m is far too many.' Trade very selectively: at most one open trade, a cooldown, normally 1 to 2 trades a day, a hard maximum of 4, nothing on days without a strong setup, and a higher conviction bar for trades 3 and 4.",
        did=["Added the cap to the simulator: first signals of the UTC day that actually get taken, no lookahead; one position at a time; a 30-minute cooldown after every exit.",
             "Tiered rule: trades 1 and 2 need one confirmation (EMA trend, trending market, clean herd strongly on our side, funding at an extreme); trades 3 and 4 need three; never more than 4.",
             f"Re-ran all {len(v2['sigs'])} signals x 6 management styles x 4 cap modes ({v2['n_variants_new']} variants) out of sample on $100, every timeframe, with trades per day shown."],
        numbers=[capline(s) for s in ("follow:pc", "aplus:pc", "fundH:rl")] + [
                 "funding + herd fade, tiered cap, second half on $100: " + ", ".join(f"{k.replace('|', ' ')} ${c['oos_usd']:.0f}" for k, c in v2["detail"][v2["cap_pick"]["captier"]]["cells"].items()),
                 f"reality check over the {v2['n_variants_total']} Edge-tab variants: p = {v2['reality_check_p']:.2f}"],
        taught="The edge-triggered signals were already selective (well under one trade per day per cell), so capping changes little: herd-following still loses, with or without the cap. The only family that stays positive in all six cells is the funding-plus-herd fade, at 0.3 to 1.0 trades a day. Selective mode is the default plan on the Live tab, labelled promising, not proven.",
        dead="Capping a losing rule. Fewer trades of a bad bet is a smaller loss, not a profit.",
        images=[("08-cap.svg", "Trades per day and second-half result for each cap mode.")]))
    # chapter 9: humans (needs the live sweep)
    try:
        import datetime as _d
        _h = J("data/herd.json"); qh = _h["cohort"]["quality"]; hu = qh.get("human"); fl = qh.get("funnel_live")
        built_ist = (_d.datetime.fromtimestamp(_h["built_at_unix"], _d.timezone(_d.timedelta(hours=5, minutes=30)))).strftime("%d %b %Y, %H:%M IST")
    except Exception:
        hu = fl = None
    if hu:
        CH.append(dict(id="humans", hand="h-ch9", ts=built_ist, batch="Chapter 9",
            title=f"Real human traders only: {hu['passed']} of {hu['holders']} wallets holding HYPE or SOL",
            question="'Find real human traders, not bots.' Make the filter strict across the full leaderboard: drop high fill rates, wallets with no sleep gap, metronome timing, high maker share, tiny holds, hedged books and API-like order sizes.",
            did=[f"Scanned open positions of all {hu['universe']:,} leaderboard wallets that survive the base filters; {hu['holders']} hold or recently held HYPE or SOL, and only those can vote.",
                 f"Fetched 30 days of fills for each holder (the 7-day window starved swing traders of trades) and tested: fills per day over {hu['thresholds']['max_fills_per_day']:.0f}, maker share over {hu['thresholds']['max_maker']*100:.0f}%, no daily quiet stretch of {hu['thresholds']['min_sleep_h']} hours, gap-timing coefficient of variation under {hu['thresholds']['min_gap_cv']}, over {hu['thresholds']['max_size_repeat']*100:.0f}% of fills at an identical size, plus hedged or delta-neutral books and the earlier checks.",
                 "The default herd on the Live tab becomes this human cohort once it has at least 8 voters in both coins."],
            numbers=[f"universe {hu['universe']:,}; scanned {hu['scanned']:,}; holders {hu['holders']}; passed {hu['passed']}"] + [f"dropped for {k}: {v}" for k, v in sorted(hu['reasons'].items(), key=lambda kv: -kv[1])],
            taught="Most 'traders' on the leaderboard are not people at a screen: they are market makers and scripts. What is left is small, which is the point. The live human herd has no backtest of its own yet (history for it cannot be rebuilt past about 5 weeks), so its calls are shown, not trusted.",
            dead=None, images=[("12-human.svg", "From the whole leaderboard to real human traders.")]))
    sg = v2["grid"]
    CH.append(dict(id="funding", hand="h-ch10", ts="28 Nov 2026, 22:04 IST", batch="Batch A",
        title="Funding fade, refined: positive in both halves, still unproven",
        question="Follow the near miss. Does fading extreme funding work, and does the herd add to it? Also trend-short, session effects, BTC lead-lag, size-weighted lean and a stricter liquidation proxy.",
        did=["Added new signals: funding at the 5th/95th percentile, funding plus a clean herd stacked on the paying side, size-weighted lean, short in a downtrend, 2.5 ATR cascades, BTC lag and lead, first-half-picked sessions, then refinements of the funding-plus-herd rule after seeing the first results.",
             "Counted all of them, including the refinements written after looking."],
        numbers=[f"{s}: first half {sg[s]['scale3_2']['is_lg']*100:+.1f}%, second half {sg[s]['scale3_2']['oos_lg']*100:+.1f}%" for s in ("fund:", "fund5:", "fundH:pc", "fundH:rl", "fundH:rc", "fundHtrend:pc")] + ["size-weighted lean, BTC follow and BTC fade: negative or flat; 2.5 ATR cascades fired once"],
        taught=f"Funding extremes with the herd stacked on the paying side were positive in both halves for every herd definition we tried, and the tiered version finishes above $100 in 6 of 6 cells. That is the most consistent thing we found. It is also a small sample (75 pooled trades), picked after looking, so after counting every variant tried the reality check is p {rc:.2f}, nowhere near 0.05.",
        dead="Size-weighted lean as a filter, BTC lead-lag (follow loses, fade is flat), 2.5 ATR cascade reversals (1 trade), session effects (small and picked on the first half).",
        images=[("09-funding.svg", "Funding-fade family, first half against second half.")]))
    CH.append(dict(id="long", hand="h-ch11", ts="28 Nov 2026, 22:14 IST", batch="Batch B",
        title="Two years of candles: the walk-forward pick lost 81%",
        question="Is there anything durable that does not need the herd? Candles and funding go back about 2.3 years, so test trend, momentum, mean reversion, funding fade, BTC lead and time-of-week on 4-hour bars with real funding, at 2x leverage, in 60-day walk-forward blocks.",
        did=[f"Pulled {lj['window']['bars_4h']['SOL']:,} four-hour bars of SOL, BTC, ETH and {lj['window']['bars_4h']['HYPE']:,} of HYPE plus full funding history.",
             f"{lj['reality']['n_variants']} rules, pre-declared. Training before 1 Jun 2025, exam after. At every 60-day block, pick the rule with the best training Sharpe and trade it.",
             f"Added 8 HYPE-against-SOL spread variants."],
        numbers=[f"walk-forward pick: $100 became ${lj['walk_forward']['stats']['growth']:.0f}; random picks: median ${lj['walk_forward']['random_pick_growth_pctl'][1]:.0f} (5th to 95th: ${lj['walk_forward']['random_pick_growth_pctl'][0]:.0f} to ${lj['walk_forward']['random_pick_growth_pctl'][2]:.0f})",
                 f"reality check p = {lj['reality']['reality_check_p']:.2f} over {lj['reality']['n_variants']} rules; spread trade p = {pj['reality']['reality_check_p']:.2f}",
                 f"buy and hold at 2x: HYPE ${lj['bench']['buyhold|HYPE']['growth']:.0f}, SOL ${lj['bench']['buyhold|SOL']['growth']:.0f}; short and hold: HYPE ${lj['bench']['shorthold|HYPE']['growth']:.0f}, SOL ${lj['bench']['shorthold|SOL']['growth']:.0f}",
                 "funding fade on the long history had a NEGATIVE training Sharpe (-1.8) and a positive exam: a regime flip, not stability",
                 "HYPE-against-SOL spread: the fade variant had a training Sharpe of -1.97 and a test Sharpe of +0.65; the follow variants flipped the other way"],
        taught="Nothing generic persists across 17 months of exam. Rules that looked good were bad in training and good on the exam, which is a regime accident. The 5-week funding-plus-herd result needs to be read next to this: the plain funding fade did not hold on the longer history, so treat it as a regime bet.",
        dead="All 33 long-history rules and all 8 spread variants.",
        images=[("10-long.svg", "Training against exam Sharpe of the eight best rules.")]))
    CH.append(dict(id="mllong", hand="h-ch12", ts="28 Nov 2026, 22:16 IST", batch="Batch C",
        title="Better machine learning on a bigger sample: AUC 0.48 to 0.51",
        question="Was the first ML pass limited by 5,848 rows? Give it 18,988 rows from four coins, 44 features and meta-labelling on funding fade and momentum, with ensembles.",
        did=["Features: momentum at seven horizons, moving-average ratios, volatility, candle shape, RSI, Bollinger and Donchian position, volume ratio, funding level and its change, BTC, ETH and HYPE moves, time of week.",
             "Triple-barrier labels (2 ATR target, 1.5 ATR stop, 18 bars), purged expanding walk-forward in 60-day blocks, logistic, gradient boosting and their average, direct and meta-labelled, with and without a one-per-day cap.",
             f"{mj['reality']['n_variants']} variants in total."],
        numbers=[f"out-of-sample AUC range {min(v['auc_long_or_meta'] for v in mj['variants'].values() if v['auc_long_or_meta']):.3f} to {max(v['auc_long_or_meta'] for v in mj['variants'].values() if v['auc_long_or_meta']):.3f}",
                 f"best variant {mj['top'][0]}: ${mj['variants'][mj['top'][0]]['growth_hype_sol']:.0f} from $100 in 543 days, reality check p = {mj['reality']['reality_check_p']:.2f}, deflated Sharpe {mj['reality']['dsr_best']:.2f}",
                 "top gradient-boosting features: " + ", ".join(f['feature'] for f in mj['top_features']['gbm'][:5])],
        taught="With four times the data the AUC falls to a coin flip. The 0.55 to 0.61 from the small herd dataset was drift and a short bias in a falling market. More features, ensembles and meta-labelling did not change that. If there is an edge it is not in price, momentum, volatility or funding level alone.",
        dead="Ensembles and meta-labelling on funding fade and momentum.",
        images=[("11-ml-long.svg", "AUC of every long-history ML variant and the spread trade's sign flip.")]))
    if (ROOT / "research/stress/stress_herd.json").exists():
        sh = J("research/stress/stress_herd.json"); sl = J("research/stress/stress_long.json"); rr = sh["reality"]; bo = sh["boot"]; pm = bo["pooled_mean_balance"]; tm_ = bo["trade_mean"]; db = bo["day_block_second_half"]; pl = sh["placebo"]
        rows = sh["rows"]; worst = min(rows, key=lambda x: x["oos_lg"])
        grp = lambda g: [x for x in rows if x["group"] == g]
        up_all = sum(1 for x in rows if x["oos_lg"] > 0)
        hy = [x for x in sl["rows"] if x["coin"] == "HYPE" and x["pct"] == 10 and x["hold"] == 6][0]; so = [x for x in sl["rows"] if x["coin"] == "SOL" and x["pct"] == 10 and x["hold"] == 6][0]
        import datetime as _dt
        mt = _dt.datetime.fromtimestamp((ROOT / "research/stress/stress_herd.json").stat().st_mtime, _dt.timezone(_dt.timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %H:%M IST")
        CH.append(dict(id="stress", hand="h-ch13", ts=mt, batch="Batch D",
            title="Stress test of the one lead: it survives the nudges, not the long history",
            question="Does the funding plus herd fade survive being poked? Try other thresholds, stops, holds and costs, put a confidence interval on the $100 result, and run the funding half on every candle we have.",
            did=[f"Pinned the rule first (fundH, wide real-trader herd, funding at the 10/90 percentile, scale-in exits, tiered cap) and changed one knob at a time: funding percentile, herd lean, minimum voters, stop, hold, trail, entry ladder, risk, fees, slippage and the daily cap. {rr['n_new']} settings, all counted as variants.",
                 f"Bootstrapped the second half 4,000 times at trade level and in 3-day blocks, and ran {pl['random_time']['draws']} placebos each with random times and random sides under the same management and cap.",
                 f"Ran the funding half on the full history ({sl['window']['bars_4h']['HYPE']:,} four-hour bars of HYPE, {sl['window']['bars_4h']['SOL']:,} of SOL): {len(sl['rows'])} funding-fade variants plus {len(sl['costs'])} cost runs, with fees and slippage charged and real funding. The herd half cannot be tested there because wallet fills only reach back about five weeks.",
                 f"Added every new series to the reality check: {rr['n_before']:,} before, {rr['n_after']:,} after."],
            numbers=[f"pinned rule, second half: {', '.join(f'{k.replace(chr(124), chr(32))} ${v:.0f}' for k, v in sh['base']['oos_usd'].items())}; {sh['base']['n_oos']} trades",
                     f"{up_all} of {len(rows)} settings stayed positive in the second half; worst: {worst['group']} {worst['label']} at {worst['oos_lg']*100:+.1f}% log growth ({worst['cells_up']} of 6 cells above $100, {worst['n_oos']} trades)",
                     f"funding percentile 5 to 25: {min(x['oos_lg'] for x in grp('funding percentile'))*100:+.1f}% to {max(x['oos_lg'] for x in grp('funding percentile'))*100:+.1f}%; herd lean 0.50 to 0.80: {min(x['oos_lg'] for x in grp('herd lean needed'))*100:+.1f}% to {max(x['oos_lg'] for x in grp('herd lean needed'))*100:+.1f}%; stop 2 to 5 ATR: {min(x['oos_lg'] for x in grp('stop (ATR)'))*100:+.1f}% to {max(x['oos_lg'] for x in grp('stop (ATR)'))*100:+.1f}%",
                     f"costs: fees 3x gives {[x for x in rows if x['group']=='fees x' and x['label']=='3'][0]['oos_lg']*100:+.1f}%, slippage 5x gives {[x for x in rows if x['group']=='slippage x' and x['label']=='5'][0]['oos_lg']*100:+.1f}%, fees 2x with slippage 3x gives {[x for x in rows if x['label']=='fees 2x, slip 3x'][0]['oos_lg']*100:+.1f}% (the rule trades about {sh['base']['tpd']:.2f} times a day per cell, so costs are small)",
                     f"minimum voters: 3 gives {[x for x in rows if x['group']=='min voters' and x['label']=='3'][0]['oos_lg']*100:+.1f}%, 8 gives {[x for x in rows if x['group']=='min voters' and x['label']=='8'][0]['oos_lg']*100:+.1f}%, 12 gives {[x for x in rows if x['group']=='min voters' and x['label']=='12'][0]['oos_lg']*100:+.1f}% on {[x for x in rows if x['group']=='min voters' and x['label']=='12'][0]['n_oos']} trades: a stricter voter minimum leaves too few trades to say anything",
                     f"bootstrap, trade level: mean trade {tm_['mean']*100:+.2f}% of the account, 95% range {tm_['ci95'][0]*100:+.2f}% to {tm_['ci95'][1]*100:+.2f}%, n = {tm_['n']}; average six-cell balance ${pm['actual']:.0f}, 90% range ${pm['p05']:.0f} to ${pm['p95']:.0f}",
                     f"bootstrap, 3-day blocks: mean day {db['mean_daily']*100:+.2f}%, 95% range {db['ci95'][0]*100:+.2f}% to {db['ci95'][1]*100:+.2f}% over {db['days']} days",
                     f"placebos with the same management and cap: random times matched or beat the rule in {int(round(pl['random_time']['p_ge_actual']*pl['random_time']['draws']))} of {pl['random_time']['draws']} draws, random sides in {int(round(pl['random_side']['p_ge_actual']*pl['random_side']['draws']))} of {pl['random_side']['draws']}",
                     f"funding half on all history, live setting (10/90, 24 hour hold, 2x): HYPE $100 became ${hy['growth']:.0f} over {hy['trades']} trades, SOL ${so['growth']:.0f} over {so['trades']}; in the last 39 days the same rule made ${hy['last39d']['growth']:.0f} and ${so['last39d']['growth']:.0f}, in the stretch before that ${hy['before_last39d']['growth']:.0f} and ${so['before_last39d']['growth']:.0f}",
                     f"on all history, random bars with the same count and side mix beat the funding fade Sharpe in {sl['placebo']['HYPE']['p_random_ge_actual']*100:.0f}% (HYPE) and {sl['placebo']['SOL']['p_random_ge_actual']*100:.0f}% (SOL) of 500 draws; reality check on the {sl['reality_pooled']['n_series']} long-history funding variants p = {sl['reality_pooled']['p']:.2f}",
                     f"reality check, all {rr['n_after']:,} Edge-tab series: studentised p = {rr['studentised_p_after']:.2f} (before the new settings {rr['studentised_p_before']:.2f}); the older unscaled version gives {rr['p_after_raw']:.2f} with the risk-size settings and {rr['p_after_no_risk_rescales']:.2f} without them, but the risk settings only rescale the same bets, so the studentised number is the fair one; deflated Sharpe of the best {rr['dsr_best']:.4f}"],
            taught="Inside the 20 day window the lead is sturdy: thresholds, stops, holds and costs barely move it, the bootstrap range sits above $100 and no placebo beats it. That is what a real edge and a lucky regime both look like from the inside. The long history decides it: the funding half alone lost almost everything over two years and the last 39 days were its best stretch, so this window flatters it. The herd gate may add something, but it cannot be tested before the wallet history is longer. Reality-check p stays far from 0.05 once the search is counted. Verdict: still a promising, unproven lead, and a regime bet.",
            dead="Reading the bootstrap as proof: it measures luck inside the window, not whether the window is typical.",
            images=[("13-sensitivity.svg", "Range of the second-half result as each setting is changed."), ("14-bootstrap.svg", "Bootstrap of the average second-half balance, with trade-level and day-block ranges."), ("14b-long-funding.svg", "The funding half alone on the full history against the herd window.")]))
    return CH


INTRO = ("From the first ask to now, in order, with the real numbers. Every chapter says what we asked, what we did, what the data said and what it taught us, "
         "including the dead ends. Times are IST on 28 Nov 2026. New batches get appended as the work continues.")
