# Two candidates from the Backtest-tab table: results

Preregistration: [`backtest-candidates-prereg.md`](backtest-candidates-prereg.md), pushed at commit 061e012 before any run. Code: `research/cand_wf.py` (Backtest engine, unchanged, on the 335-day point-in-time herd). Output: `data/cand_wf.json`. Run once; 2,000 random-direction runs per candidate.

## Where the table comes from

The README table (`<!--BT-->`) and the Backtest tab, from `research/backtest/run.py`: 450 random wallets, 37.8 days (22 Oct to 27 Nov 2026), herd leaning at least 75% one way, one trade a day, post-only limit entry, exit model "Single TP", 10x. **The last column is the final balance of $100, not profit**: HYPE 1h $152.81 is +$52.81 on 14 trades, SOL 1d $135.71 is +$35.71 on 5 trades, HYPE 30m $99.48 is a $0.52 loss, HYPE 4h and 1d $0.00 are wiped accounts. Two of eight cells ended above $100; they were picked after the fact, so any p-value has to pay for eight looks (threshold 0.05 / 8 = 0.00625).

## Walk-forward on 335 days (18 Dec 2025 to 17 Nov 2026)

| | HYPE 1h | SOL 1d |
|---|---|---|
| Trades | 155 (of 3099 signal bars) | 28 (of 78 signal days) |
| Win rate / payoff | 38.7% / 1.18 | 28.6% / 1.42 |
| $100 becomes | $0.00 | $0.03 |
| Max drawdown | -100.0% | -100.0% |
| Thirds (return) | -100.0%, -93.2%, -82.7% | +0.0%, -75.2%, -99.9% |
| Random-direction runs: median / 95th percentile | -99.2% / -56.2% | -98.2% / +16.9% |
| **Random-direction p** | **1.000** | **0.942** |
| Passes (needs 30 trades, return above 0, latest third above 0, p < 0.00625) | no | no (28 trades) |

**Verdict: neither candidate passes.** The herd's direction was no better than a coin flip on the same signal bars (p = 1.00 and 0.94). All-in compounding at 10x over a year ruins nearly any rule (constant long and constant short on HYPE 1h also end at about $0), so the comparison with random direction, not the dollar figure, is the test. Nothing is added.

One observation that is **not** a result: on SOL 1d the opposite direction (fade) returned +138.7% on 18 trades. It was not preregistered, comes from one cell out of many, and would need its own preregistration and fresh data.

## Caveats

The herd here is the cruder point-in-time herd of the walk-forward (no account-value ranking possible a year back), not the quality-weighted herd of the original 37.8-day table, so this tests the rule's shape, not that exact herd. The 37.8 days were used to pick the candidates and are in no test. Forward test: the live herd's readings are logged from now (`data/cand_forward/herd_series.jsonl`) and replayed once on 28 Feb 2027; SOL 1d will not reach 30 trades by then, and that is stated in the preregistration.
