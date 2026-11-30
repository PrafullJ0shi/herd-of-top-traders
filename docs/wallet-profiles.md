# Wallet strategy profiles

Updated 30 Nov 2026, 16:02 IST (UTC+5:30). Public fill window: public fill files 19 Oct 2026 to 17 Nov 2026 (30 days).

Descriptive profiles of wallets that already passed the scored human model (verified = strict checks, probable = scored model). Limit-order use is reported as style, never as a penalty. Nothing here is a trading rule, and nothing here is evidence of a copyable edge.

- Verified: 328. Probable: 649.
- With a positive month or 30-day PnL (winners): 977.
- Winners who traded HYPE or SOL in the public window: 472.
- Wallets with fills in the public window: 743.

## Group summaries

| Group | Wallets | Trips | Median hold (hours) | Median entry | Median maker-entry share | Trip win rate | Median trip PnL | HYPE+SOL notional share | Liquidated trips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| verified (strict) | 328 | 6672 | 3.99 (p25 0.29, p75 24.56) | $499 | 0.00 | 57% | $2.44 | 8% | 44 |
| probable | 649 | 25521 | 0.92 (p25 0.05, p75 10.72) | $200 | 0.80 | 73% | $1.79 | 5% | 34 |
| winners (positive month or 30-day PnL) | 977 | 32193 | 1.26 (p25 0.07, p75 13.75) | $250 | 0.57 | 70% | $1.84 | 5% | 78 |
| winners who traded HYPE or SOL in the public window | 472 | 24329 | 2.30 (p25 0.12, p75 20.57) | $181 | 0.20 | 69% | $1.26 | 17% | 69 |
| verified winners | 328 | 6672 | 3.99 (p25 0.29, p75 24.56) | $499 | 0.00 | 57% | $2.44 | 8% | 44 |

## How to read this

- Hold time is from the first fill that opens a position to the fill that closes or flips it, on one coin.
- Maker-entry share is the share of adding fills that rested (the `crossed` flag is false). This is a style fact, not a score.
- Leverage is max trip notional divided by the latest account value, only when that value is known; it is a rough figure.
- Time-of-day buckets are UTC hours of fills. Asia is 00:00 to 08:00 UTC; US is 13:00 to 21:00 UTC.
- A later, preregistered test of any idea suggested by these numbers lives in `docs/wallet-profile-prereg.md`. Until that test is run and passes out of sample, there is no edge to claim.

### verified (strict)

Fills in the Asia window: 26%. Fills in the US window: 38%. Most-traded coins by trip count: 1033 BTC, 894 HYPE, 461 ETH, 372 ZEC, 192 LIT, 191 NEAR.

### probable

Fills in the Asia window: 29%. Fills in the US window: 39%. Most-traded coins by trip count: 2395 BTC, 1987 HYPE, 1785 ZEC, 1344 ETH, 1002 LIT, 694 SOL.

### winners (positive month or 30-day PnL)

Fills in the Asia window: 29%. Fills in the US window: 39%. Most-traded coins by trip count: 3428 BTC, 2881 HYPE, 2157 ZEC, 1805 ETH, 1194 LIT, 854 SOL.

### winners who traded HYPE or SOL in the public window

Fills in the Asia window: 28%. Fills in the US window: 39%. Most-traded coins by trip count: 2881 HYPE, 1819 BTC, 1387 ZEC, 1011 ETH, 854 SOL, 796 LIT.

### verified winners

Fills in the Asia window: 26%. Fills in the US window: 38%. Most-traded coins by trip count: 1033 BTC, 894 HYPE, 461 ETH, 372 ZEC, 192 LIT, 191 NEAR.

## Files

- `data/wallet_profiles.json` — group summaries and one row per wallet (short trip sample, not the full fill list).
- Source: `research/wallet_profiles.py`, public Hyperliquid fills via the Hydromancer Reservoir files (CC BY 4.0) and `data/universe/state/quality.json`.
