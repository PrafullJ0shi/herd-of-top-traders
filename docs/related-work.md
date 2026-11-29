# Related work and free data

Searched on Hugging Face (datasets, models), GitHub and arXiv on 29 Nov 2026. Papers with Code was not a separate source: its listings now live on Hugging Face. Licences are quoted from each page; check the page before reusing anything. "Used" means it ran in this repo.

## 1. Hyperliquid fill data (the answer to the paid S3 archives)

| Find | Licence | What it offers | Helps? |
| --- | --- | --- | --- |
| [Hydromancer/hyperliquid-reservoir](https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir) (Hugging Face) | CC BY 4.0, not gated | One Parquet file per day of **every perp fill with the wallet address**, 18 Nov 2025 to 17 Nov 2026, also spot, HIP-3 venues, liquidations, ADL, 1-minute candles, order books. About 355 MB a day for Hyperliquid perps. | **Yes, used.** Downloaded 30 days (12 GB) in 20 s without an AWS account. See section 4. |
| [ProbioticFarmer/hyperliquid-augmented-copytrading](https://huggingface.co/datasets/ProbioticFarmer/hyperliquid-augmented-copytrading) | MIT | 249 GB: perp and spot fills since genesis, **daily account values for about 460k accounts**, 1 s candles, order books, liquidations. A student project. | Probably. The account values would replace the portfolio calls of fastscan stage B. Not downloaded (size); not verified. |
| [ironflow/hyperliquid-trades](https://huggingface.co/datasets/ironflow/hyperliquid-trades) | CC BY-NC 4.0 for new files (older files CC BY 4.0) | One row per trade, 210M trades from 3 Oct 2026. New files carry **no wallet addresses**. | Little: no wallets, non-commercial. |
| [ironflow/hyperliquid-liquidations](https://huggingface.co/datasets/ironflow/hyperliquid-liquidations), `-funding`, `-sample-day` | CC BY-NC 4.0 | Liquidations to Jul 2026, hourly funding and open interest since May 2023. | Useful for funding research, not for wallets. Not used. |
| [QuantFeatures/hyperliquid-features](https://huggingface.co/datasets/QuantFeatures/hyperliquid-features) | see the card | Hourly and 10-minute features for six coins including HYPE, daily to 10 Nov 2026. | Maybe for HYPE features. Not used. |
| [gionuibk/hyperliquid-node-fills-by-block](https://huggingface.co/datasets/gionuibk/hyperliquid-node-fills-by-block) | see the card | 141M rows of raw node fills by block. | Unknown quality, not used. |
| Hyperliquid's own S3 buckets | Requester Pays | Official archives. | No: needs AWS credentials, so skipped (see `docs/bulkscan.md`). |

## 2. Wallet and bot classification

| Find | Licence | What it offers | Helps? |
| --- | --- | --- | --- |
| [ssanin82/hyperliquid-copy-trader](https://github.com/ssanin82/hyperliquid-copy-trader) | see the repo | Records Hyperliquid streams, trains a multi-task PyTorch model on 36 features for bot probability, profitability, risk and style. | Idea only. It has no public labels, so the "bot" targets are its own heuristics. Our scored model does the same job with stated rules. Not run. |
| Hydromancer `walletLabels` and `userPnlSummary` (a `humanScore` of 0 to 100) | paid add-on for the PnL endpoints | About 250k labelled wallets: trader style, market maker, delta neutral. | A useful cross-check, but a paid API. Not used. |
| Ironflow wallet labels API | free tier exists | Top 100 "smart money" wallets by 30-day PnL, top volume, vaults. | Tiny list. Not used. |
| arXiv, [Who Loses and Why? Market Microstructure of Perpetual Futures](https://drops.dagstuhl.de/storage/00lipics/lipics-vol395-aft2026/LIPIcs.AFT.2026.36/LIPIcs.AFT.2026.36.pdf) | see the paper | 729,540 wallets classified as market makers, front-end traders and algorithmic takers. Front-end traders lose $1.11B, market makers gain $208M, algorithmic takers about break even. | Supports our caution: most retail wallets lose, so a green wallet is rare and probably luck. |
| arXiv 2611.05218, [Beyond Anonymous Order Flow](https://arxiv.org/abs/2611.05218) | see the paper | Wallet identity as a feature: markout rankings persist across adjacent ten-day windows (Spearman 0.52) and add 13% to one-second out-of-sample R². | Shows skill persists at the **seconds** horizon, which a human copier cannot trade. Our own test (section 4) finds only weak persistence in daily PnL. |
| arXiv 2606.15715, [Trading in the Sunshine or in the Shade](https://arxiv.org/html/2606.15715v1) | see the paper | 4.3M hidden metaorders on Hyperliquid, market impact and adverse selection. | Background. |

## 3. Time-series foundation models and liquidation research

| Find | Licence | What it offers | Helps? |
| --- | --- | --- | --- |
| [amazon/chronos-2](https://huggingface.co/amazon/chronos-2), arXiv 2510.15821 | Apache-2.0 | Zero-shot forecaster, 120M parameters, quantile output. Reported ahead of TimesFM-2.5 and Moirai-2 on its benchmark and best on crypto in FinVerse (arXiv 2608.03259). | **Tested, no edge.** See below. |
| TimesFM 2.5 (Google), Moirai-2, TiRex, Lag-Llama | see each card | Other zero-shot forecasters. | Not run: the Chronos result gives no reason to expect a different outcome from the same kind of model. A gap, not a verdict. |
| arXiv 2608.03616, 2512.01112 | see the papers | Hyperliquid liquidation cascades (87.8% of forced selling in the first 30 minutes) and autodeleveraging on 10 Oct 2025. | Context for the liquidation map. Not used. |

### Chronos-2 zero-shot test (`research/foundation_test.py`)

HYPE and SOL, 1-hour candles from the public API, one call a day per coin at 00:00 UTC, the same rules as the live calls (post-only limit at the last close for 1 hour, stop 3 ATR, TP1 2R and TP2 4R 50/50, breakeven after TP1, 24 hour expiry, 2% risk, 10x cap, maker and taker fees plus slippage, stop first inside a bar). The model sees only the past 1,024 hours and is never trained on these candles. 164 days, 2026-06-17 to 2026-11-27. Four variants were pre-registered and all count in the reality check.

| Variant | Mean per day, % of account | Total, % | t | Green days |
| --- | --- | --- | --- | --- |
| Chronos-2 sign of the 24 h median | -0.89 | -146 | -3.8 | 35% |
| Chronos-2, only when the median is clear of the band (20 trades) | -0.08 | -13 | -1.4 | 4% |
| Momentum (sign of the last 24 h) | -0.15 | -24 | -0.6 | 48% |
| Always long | -0.35 | -58 | -1.3 | 40% |

The direction was right 43% of the time over 328 forecasts, below a coin flip. Reality check on the best of the four: p = 0.99. **Result: no edge; the model's direction lost money after costs.** Do not read the below-50% hit rate as a signal to invert it: that would be choosing a variant after looking, which the reality check exists to stop. Limits: one 164-day window, hourly bars so intra-hour fills are approximated, two coins, and the simulation is a quick harness, not the full pipeline.

## 4. What the free fill files changed here

1. **A bulk scan of every wallet.** `research/bulkscan_hf.py` reads 30 days of daily fill files (2026-10-19 to 2026-11-17) with DuckDB and scores all **257,982 wallets and 183,205,670 fills in 12.8 seconds**, with no API calls and no AWS. It rejects only clear signatures (fills per day over 1,000, over 300 with under $1 edge per fill or a 45 to 55% buy share, scheduled bots); limit-order use is never a reject. It rejected 4,614 wallets and left 2,493 candidates (5+ active days, positive net after fees, 55%+ green days, $50k+ volume, t-stat above 1). All wallets join the universe (now about 298,000) and the candidates get top priority in fastscan.
2. **Stage C without the fills API.** `research/hf_seed.py` builds the 30-day fill statistics the scored model needs from the same files, so a wallet at stage C costs 2 weight (its state) instead of 20 to 60. The window ends on the last published day (17 Nov 2026), not today; entries are marked `hf`.
3. **A persistence test** (`research/hf_persistence.py`). Wallets picked on days 1 to 15 with the bulk rules were judged on days 16 to 30 (net realised PnL after fees, funding excluded):

| Group | Wallets | Green in the second half | Median net | Mean net |
| --- | --- | --- | --- | --- |
| Anyone eligible in both halves | 12,290 | 26% | $-549 | $-4,994 |
| Picked on the first half | 1,570 | 41% | $-298 | $-5,014 |
| Top 300 by t-stat | 300 | 44% | $-227 | $-2,388 |

The rank correlation of the t-statistic between the halves is 0.28. **Honest reading:** past green wallets are more likely to be green again (41% against 26% for anyone, and a random pick of the same size gave 23 to 28%), so the screen does find something. But the picked group still loses money in the next half on median and on average, so this is not yet an edge you can copy. Only wallets with at least $50k of volume and 300 or fewer fills a day in both halves are counted, which drops 88% of the wallets.

## 5. Daily account values (`ProbioticFarmer/hyperliquid-augmented-copytrading`, MIT)

Tested 29 Nov 2026. The repo holds 391 daily files of account value per wallet and dex (18 GB) plus much more (candles, order books, funding; 249 GB in total). The newest account-value day is **13 Oct 2026**, 47 days behind the Hugging Face fill files, so it cannot give today's equity, month PnL or deposits, and it did not replace the stage B portfolio call. What it did give: 1,614,420 accounts on that day, 42,397 with at least $1,000; 29,592 were already in the universe and 12,805 were new. Those were added as `av_dormant` (no perp fills in the 19 Oct to 17 Nov window, so no current trading, no API calls). Net effect: universe coverage, not new verified traders. Code: `research/av_ingest.py`. The same dataset's fills and candle tables might be worth testing for the forward period if its fill files catch up.

## 6. Second Hugging Face pass (29 Nov 2026)

Searched Hugging Face for perp fills, liquidations, funding, wallet labels and zero-shot forecasters. Used: the Hydromancer Reservoir fills (taker flag and `is_liquidation` give order flow and liquidations with no new source) and TimesFM 2.5 (Apache-2.0). Looked at and not used: Ironflow's liquidations dataset (CC BY-NC, no wallet addresses, to July 2026), QuantFeatures' features (six coins, no SOL), Ironflow's wallet-label API (current labels only), Kronos and Moirai-2 (not run; an independent April 2026 write-up found both no better than a last-value forecast on BTC 1-hour bars). Three methods were preregistered in [`fastbt-hf2-prereg.md`](fastbt-hf2-prereg.md) and tested on the 335-day walk-forward frame: order-flow imbalance, liquidation cascade and TimesFM zero-shot. Result in [`fastbt-hf2.md`](fastbt-hf2.md): reality check p = 0.9908, no variant passes, nothing added.
