# Forward test of three new signal sources: preregistration

Written and pushed **before the collector for these sources was started**. None of these sources has any history in a public, free form (the API serves no order-book, open-interest or per-trade history, and the Hugging Face files end on 17 Nov 2026), so they can only be tested on data collected from now on. Nothing below may change after this commit.

## Sources and what is recorded (`research/feat_collector.py`, public websocket, no API weight)

- **Order book** (`l2Book`, HYPE and SOL): once a minute, the dollar depth of bids and of asks within 0.3% of the mid price.
- **Asset context** (`activeAssetCtx`): once a minute, open interest (in coin units), funding, premium, mark and oracle price.
- **Wallet-tagged trades** (`trades`, which carry buyer and seller addresses): per 15-minute bucket and coin, dollars bought and sold by the verified set (fastscan `real_human`) and by the persistent subset, with the number of distinct wallets and the size of each set at the time. The sets are re-read hourly, so a wallet counts only from the time it was verified.
- A 15-minute bucket is usable only if the collector was connected for all of it, and for the snapshot sources only if it holds at least 10 of its 15 one-minute snapshots. Missing buckets are never filled.

## The eight variants (frozen), HYPE and SOL pooled

Decisions are the close of each full hour from 01:00 to 23:00 UTC; the first qualifying decision of the UTC day is the call, at most one per coin per day, live call spec with fees, slippage and funding exactly as in `research/fastbt.py`. A z-score is (x - mean) / standard deviation of x over the previous 672 values (7 days of 15-minute buckets, the current one included) and needs at least 600 usable values.

1. **BI, book imbalance:** x = mean over the last hour of (bid depth - ask depth) / (bid depth + ask depth) from the one-minute snapshots. Long when z >= 2, short when z <= -2. **BIX**: the opposite side.
2. **OIP, open-interest build with price:** x = open interest now divided by open interest 4 hours ago, minus 1. When z >= 2, follow the price direction of the last 4 hours (long if the 4-hour return is positive, short if negative). **OIPX**: the opposite side. No call if the 4-hour return is zero.
3. **VW, verified-wallet flow:** x = dollars bought minus dollars sold by the verified set over the last 4 buckets, divided by the dollars they traded in those buckets; used only when at least 3 distinct verified wallets traded in the hour. Long when z >= 2, short when z <= -2 (follow). **VWX**: the opposite side.
4. **CL, CS:** constant long and short on the first decision of each day (01:00 UTC).

## One evaluation

On **26 Jan 2027 at 00:00 UTC**, on every decision before that moment, by `python -m research.feat_forward --evaluate` (it refuses earlier, writes `data/feat_forward_result.json` once, never reruns on the same data). Until then only coverage is reported.

**Pass rule for the best variant by mean daily dollars (all of):** White's reality check across the 8 variants (daily pooled dollars, stationary bootstrap, 5,000 resamples, mean block 5 days) below 0.05; at least 30 filled calls; mean per filled call above zero and total above zero after fees, slippage and funding; total in the latest third of the period above zero; and, for the 6 non-baseline variants, the called side matches the price move after 4 hours in at least 53% of calls with a permutation p below 0.0083 (0.05 divided by 6). If one passes it is added as a forward paper rule `FEAT-<variant>-v1`, graded only on calls made after that commit, and described only as "passed a forward test". If none passes nothing is added and the result is reported as not shown. FHF, BBC and FZE stay frozen either way.

## Limits stated up front

Eight weeks of collection gives on the order of 100 to 200 calls per variant at best, and a gap in the websocket shrinks the sample. The three sources are each a reasonable guess about order flow; the prior that any of them survives costs at a 24-hour hold is low. Feature definitions use only what is known at the decision time.

## Addendum 1 (implementation notes, 29 Nov 2026, written before any data was read; no rule changed)

- The order book is subscribed with 3 significant figures so that the 20 levels per side the feed sends reach beyond 0.3% of the mid; depth is then summed over the levels inside 0.3% of the mid as aggregated by the feed.
- "Distinct verified wallets in the hour" is counted from the wallet lists stored per bucket (first 10 characters of each address); the collector was restarted once, 2 minutes after its first start, to add those lists, and its first files were discarded before the evaluation script could have read anything.
