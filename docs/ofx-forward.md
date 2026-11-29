# OFX (fade taker flow): forward test status and Test A

Preregistration: [`ofx-forward-prereg.md`](ofx-forward-prereg.md), pushed at commit 13bff51 before any data after 17 Nov 2026 was collected or read. Code: `research/ofx_collector.py` (live collector), `research/ofx_forward.py` (gate, Test A, coverage, the single evaluation).

## What data exists after 17 Nov 2026

The Hyperliquid public API serves only the last 10 trades and no trade history, and the Hugging Face fill files end on 17 Nov 2026, so **true taker flow for 18 Nov to now cannot be obtained**. What the API does serve is 15-minute candles (with volume) and funding. Two paths follow from that:

- **Test B (can pass):** a websocket collector started on 29 Nov 2026 at 13:22 IST (07:52 UTC) records taker buy and sell dollars per 15-minute bucket, with a coverage flag. It is evaluated once, on 12 Jan 2027 00:00 UTC. Until then the only thing reported is coverage.
- **Test A (informational):** a candle proxy for taker flow on 18 to 28 Nov 2026.

## Proxy gate (preregistered, measured on 15 Oct to 17 Nov 2026)

Spearman correlation between the hourly proxy imbalance (from API candles) and the true taker imbalance (from the Hydromancer fills): HYPE 0.526, SOL 0.311, pooled **0.414** on 1,632 hours. The bar was 0.50, so **the gate is not met**: the candle proxy does not track taker flow well enough.

## Test A, run once (18 to 28 Nov 2026, same rule on the proxy)

15 decisions (HYPE 7, SOL 8), 14 filled under the live call spec, +$19.06 after fees, slippage and funding, win rate 64%, one call still open and excluded, called the right side after 4 hours on 12 of 15. These numbers are reported because the test was run, but under the preregistration they are **not evidence about OFX**: the proxy failed its gate, the sample is eleven days, and a bootstrap over eleven daily values (p = 0.0008) is not a meaningful p-value at that size. Nothing is added.

## Test B

Collecting. Coverage is shown on the Backtest tab and in `data/ofx_forward.json`. The pass rule (at least 30 filled calls, 4-hour hit rate at least 53% with one-sided binomial p below 0.05, positive mean and total after costs, bootstrap p below 0.05) is in the preregistration and will be applied once.
