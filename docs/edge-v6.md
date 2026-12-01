# Edge v6: cross-exchange positioning, forward test

Preregistration: [`research/prereg/edge-v6-prereg.md`](../research/prereg/edge-v6-prereg.md) (copy in [`docs/edge-v6-prereg.md`](edge-v6-prereg.md)), commit a275a7b, pushed before any v6 rule was computed. Paper and untested, not financial advice.

## Status

**No result yet.** The test window starts 18 Nov 2026 (data no earlier round has used). The first honest read is on **15 Jan 2027**, and a variant needs at least 30 closed trades to be judged; the final read is 31 Mar 2027. Until then `data/edge_v6_forward.json` is a log, not a result, and nothing in it changes the rules.

## Rules (6, frozen)

All hourly, point in time (a row is used only from its period end + 5 min), trailing 30 days, edge-triggered, Prafull's style engine (limit entry 0.25 ATR, stop 1.5 ATR, half off at 2R and stop to entry, runner to 4R, 48h time stop, 1 trade per coin per UTC day, 0.045% per side, slippage, real Hyperliquid funding). Trades are on Hyperliquid prices.

| Id | Rule |
|---|---|
| X1 | Crowd account long/short ratio, OKX + Gate composite z beyond 2: fade |
| X2 | Top-trader position ratio minus crowd account ratio (composite z) beyond 2: follow the top traders |
| X3 | OKX + Gate open interest 4h change at the 99th percentile: trade against the 4h move |
| X4 | Same at the 1st percentile (flush): trade against the 4h move |
| X5 | Gate liquidations of one side in the last hour at the 99th percentile: follow the liquidation direction |
| X6 | Hyperliquid funding minus OKX/Gate funding (hourly) at the 95th / 5th percentile: fade the Hyperliquid crowd |

Pass rule: at least 30 closed trades, mean R and net % above 0 after costs, both halves positive, bootstrap p < 0.05/6, random-timing p < 0.05, White and SPA p < 0.05 over all 6.

## Data collected (`research/xex_collector.py`)

Every 5 minutes into `data/xex/xex.sqlite` (not committed; coverage in `data/xex_status.json`). The collector resumes after a restart and fills any gap the APIs still hold. `scripts/xex_loop.sh` keeps it running, runs the tracker hourly and commits the two JSON logs every 6 hours; `scripts/signals_loop.sh` restarts the loop if it is gone.

| Source | Series | History on 1 Dec 2026 |
|---|---|---|
| Gate | OI, account ratio, top-trader ratios, taker ratio, long/short liquidations, mark price | 1h: 179 days; 5m: 174 days |
| Gate | funding | 179 days |
| OKX | OI, account ratio, top-trader account and position ratios, taker buy/sell | 1h: 60 days; 5m: 5 days |
| OKX | funding; liquidation orders | 91 days; recent orders only, forward |
| Hyperliquid | 15m candles; hourly funding; OI, mark, premium snapshots; Binance and Bybit predicted funding (via `predictedFundings`) | 52 days; 400 days; forward only |
| Bitget | account, position and top-trader ratios, taker buy/sell, OI snapshot | about 2.5 hours (forward only); funding 16 to 33 days |
| Binance | none | blocked from this location (HTTP 451) |
| Bybit | none | blocked from this location (HTTP 403) |

Coinalyze needs an API key (free, sign-up required, not done). A key would add Binance and Bybit open interest, funding, predicted funding, liquidations, long/short ratios and buy/sell volume, but intraday history is only 1,500 to 2,000 points per series (5m about 5 to 7 days, 1h about 2 to 3 months); only daily data is kept long term. Its website also blocks the box, so the sign-up would have to be done by Prafull.

## Honest limits

- Hyperliquid, OKX and Gate are a part of the market; Binance and Bybit, the largest venues, are missing.
- From the first 13 days of the log, X1, X3 and X4 fire rarely and may not reach 30 closed trades by 31 Mar 2027; then they are dead by the preregistered rule, not extended.
- Gate's 1h timestamps may mark the period end rather than the start; the 5-minute lag rule then delays the input by one more hour, which is conservative and never looks ahead.
