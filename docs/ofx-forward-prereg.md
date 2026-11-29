# OFX (fade taker flow): forward preregistration

Written and pushed **before any data after 17 Nov 2026 was collected or looked at**. OFX came out of the second Hugging Face pass (`fastbt-hf2.md`) as the one lead: after a taker-flow burst, fading it was called the right way after 4 hours on 56.5% of 382 calls (uncorrected permutation p = 0.0054, above the Bonferroni limit of 0.0021 for 24 tests), and it lost money under the live call spec. A lead found by trying 24 things is exactly what needs fresh data. Nothing below may change after this commit.

## The rule (exactly as run in the second pass)

- Coins: HYPE and SOL, pooled.
- Taker flow per 15-minute bucket: taker buy dollars and taker sell dollars (a trade's side is the taker's side). B = buys and S = sells summed over the last 4 buckets (one hour) ending at the decision; I = (B - S) / (B + S).
- z = (I - mean) / standard deviation of I over the previous 672 values (7 days, one value per 15-minute bucket, the current one included).
- Decisions: the close of each full hour from 01:00 to 23:00 UTC. The first decision of the UTC day with |z| >= 2 is the call, at most one per coin per day. **Fade**: z >= 2 gives a SHORT, z <= -2 gives a LONG.
- Trade: the live call spec from `data/calls.json` (limit at the last close valid 1 hour, stop 3 ATR(1h), TP1 2R, TP2 4R, half each, breakeven after TP1, 24-hour expiry, 10x, $2 risk on a $100 account), fees 0.015% maker and 0.045% taker, slippage 0.03% HYPE and 0.02% SOL, real hourly funding, all as in `research/fastbt.py`.

## Two tests

**Test B (the only one that can pass): real taker flow, collected forward.** The public API serves only the last 10 trades and no trade history, so true taker flow after 17 Nov 2026 can only be collected live. `research/ofx_collector.py` subscribes to the public trades websocket for HYPE and SOL and writes taker buy and sell dollars per 15-minute bucket to `data/ofx_forward/flow.jsonl`, with a coverage flag per bucket (a bucket counts as covered only if the connection was up for all of it). Candles and funding come from the API.
- A decision is skipped unless the last 4 buckets are covered and at least 600 of the 672 buckets before it are covered. With a 7-day warm-up the first decisions are expected around 6 Dec 2026.
- **One evaluation, on 12 Jan 2027 at 00:00 UTC**, on every decision before that moment, by `python -m research.ofx_forward --evaluate`. It refuses to run earlier and writes `data/ofx_forward_result.json` once; it is never rerun on the same data. No interim look at results: the collector only reports coverage.
- **Pass rule (all of):** at least 30 filled calls; after 4 hours the called side matches the price move in at least 53% of calls with a one-sided exact binomial p below 0.05 against 50% (ties excluded); mean result per filled call above zero after fees, slippage and funding; total result above zero; a one-sided stationary-bootstrap p (5,000 resamples, mean block 5 days, daily pooled dollars) below 0.05 for the mean daily result being positive. This is one preregistered hypothesis, so there is no multiplicity correction.
- If it passes: a forward paper rule `OFX-v1` is added to the live track record, graded only on calls made after that commit, described only as "passed a forward test", never as profitable. If it fails or has fewer than 30 filled calls, nothing is added and it is reported as not shown. FHF, BBC and FZE stay frozen either way.

**Test A (informational, cannot pass): a candle proxy on 18 to 28 Nov 2026.** No taker flow exists for these 11 days, so a proxy from the API's 15-minute candles is used: P = volume x (2 x close - high - low) / (high - low) (0 when high equals low), and I = sum of P over the last 4 buckets divided by the sum of volume over the same buckets; z and the rest of the rule are unchanged. A proxy is only worth reporting if it tracks real flow, so first a gate is measured on days before 18 Nov: Spearman correlation between the proxy I and the true taker I, computed on the hourly values from 15 Oct to 17 Nov 2026 (the true flow is from the Hydromancer fills, the proxy from API candles), both coins. **Gate: at least 0.50.** If the gate fails, Test A is reported as "proxy does not track taker flow" and its trades are not shown as evidence. Test A is run once, on decisions from 18 Nov 01:00 UTC to 28 Nov 23:00 UTC, with trades that are still open at the end of the data excluded. About 11 days gives roughly 10 to 12 calls, so it cannot support any rule; it only says whether the proxy path is worth continuing.

## Limits stated up front

Test B needs about five weeks before it can say anything; until then the answer is "not yet". The websocket can drop; gaps shrink the sample rather than being filled. A positive hit rate with a losing trade result would be reported as exactly that. The 53% bar is a minimum of interest, not a forecast.
