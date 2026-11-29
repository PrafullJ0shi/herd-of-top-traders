# Herd asymmetric: result of the preregistered backtest (29 Nov 2026)

Rules and pass rule: `docs/herd-asymmetric-prereg.md` (commit a928a58, before any simulation). Code: `research/asym.py`. Data: `data/asym_wf.json`. Paper and untested, not financial advice.

## Verdict
No variant passes. The primary (AS-1) fails every criterion. No rule is added; the live setup is logged as untested.

## Numbers (335 days, persistent-herd bias, HYPE + SOL pooled, after fees, slippage, funding)
| Variant | Filled | Win rate | Avg win | Avg loss | Payoff | Expectancy/trade | In R | Total | Latest third |
|---|---|---|---|---|---|---|---|---|---|
| AS-1 (primary) | 196 | 21.9% | $5.19 | -$2.45 | 2.12 | -$0.78 | -0.42R | -$152.12 | -$107.95 |
| AS-2 | 316 | 23.1% | $5.68 | -$2.42 | 2.35 | -$0.55 | -0.28R | -$172.19 | -$79.83 |
| AS-3 | 223 | 22.9% | $5.19 | -$2.37 | 2.19 | -$0.64 | -0.34R | -$142.93 | -$85.48 |

- AS-1 trade-level bootstrap p for a positive mean: 1.000. White's reality check over the three: p = 0.9998.
- Random-direction control (200 runs): the variants beat 78.5% (AS-1), 93% (AS-2) and 83% (AS-3) of runs, but every total is negative, so none beats the 95th percentile.
- By bias side: AS-1 had 0 short trades; AS-2 10 shorts (-$13.12); AS-3 6 shorts (+$3.18). Samples of 0 to 10 trades say nothing. Short-bias behaviour is not tested by this history.
- Broad-herd bias (exploratory, outside the pass family): AS-1 201 trades, -$195.26; AS-2 -$167.29; AS-3 -$135.93. No better.

## Why it fails
- Only about 22% of trades reached TP1 (3R) and about 10% reached TP2 (5R). Breakeven needs roughly 32% at the realised payoff of about 2.1.
- Average win is about 2.1 times the average loss, not 3 to 5: only 40% of the position exits at 3R, 30% at 5R, and the runner is often stopped at entry.
- Average loss ($2.4 to $2.5) is larger than the $2 risk because of fees and stop slippage. Fees were $89 to $134 over the run.
- Tight stops (0.75 ATR is often 0.2% to 0.5% of price) make round-trip costs a large share of 1R. The 10x cap binds on 9% to 17% of trades, so 1R is then below $2.
- Same-bar order is unknown at 15 minutes; stop is taken first, so results are conservative on that point.

## Not tested
5 minute triggers (no history), the cluster's visible TPs and average entry as targets (known only live; shown as information in live setups).
