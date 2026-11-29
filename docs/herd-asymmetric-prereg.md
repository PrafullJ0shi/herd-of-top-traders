# Herd asymmetric (small stop, big targets): preregistration (29 Nov 2026, about 15:05 IST, before any simulation)

Status: frozen. Paper and untested, not financial advice. Same data, bias, funding veto, entry mechanics, costs, size and caps as `docs/herd-scalp-prereg.md`; only the stops and exits below change.

## Idea
Direction from the top traders (persistent herd at least 70% one side), a tight stop, large targets. A low win rate is acceptable if the average win is several times the average loss. Entries are limit (maker) orders; stops are market orders.

## Frozen rules
- Bias: persistent herd >= 70% one side, at least 3 holders (primary). Exploratory only, outside the pass family: the broad herd (all ranked members, the closest point-in-time stand-in for "verified") >= 70%.
- Entry: 15 minute trigger in the bias direction, limit at the trigger close, valid 2 bars, filled only if a later bar trades through it. 5 minute triggers are not backtested (no history that old).
- Legs (all variants): 40% at TP1 = 3R, 30% at TP2 = 5R, 30% runner. After TP1 the stop moves to entry. The runner is stopped by a trailing stop 2 x 15m ATR behind the best price after TP1 (previous bar's extreme). Time stop at the 32nd bar after the fill (8 hours). Stop is taken first when a bar touches stop and target; TP1 not checked in the entry bar; TP2 may fill in the same bar as TP1.
- Size: risk $2 on a $100 account, notional = 2 / stop distance, capped at 10x; where the cap binds, 1R is below $2 (reported).
- Costs: maker 0.015% on entry and target legs, taker 0.045% plus slippage (HYPE 0.03%, SOL 0.02%) on stop, trail and time exits, real funding for the hours held. Max 2 trades per coin per UTC day.

## Variants (3)
- AS-1 (primary): SP-A trigger (EMA20 > EMA50 for long, bar low <= EMA20, close above EMA20 and open; mirrored for short). Stop 0.75 x ATR.
- AS-2: SP-C trigger (sweep of the previous 8 bars' extreme, reclaimed on the close). Stop beyond the wick by 0.1 x ATR, distance clipped to 0.5 to 1.0 x ATR.
- AS-3: SP-B trigger (lower high / higher low then break of the latest swing). Stop beyond the latest opposite swing by 0.1 x ATR, clipped to 0.5 to 1.0 x ATR.

## Pass rule (evaluated once, persistent bias, pooled HYPE + SOL)
AS-1 is the primary and is the only variant that can become the live setup type. It passes if all hold: (1) trade-level bootstrap p for mean PnL per trade > 0 is below 0.05 (5,000 resamples, seed 11); (2) total and mean after costs > 0; (3) at least 60 filled trades; (4) latest third of days (224 to 335) PnL > 0; (5) total above the 95th percentile of a random-direction control (same bias-on bars, coin-flip direction, 200 runs, seed 7).
AS-2 and AS-3 are secondary: they need the same five, with White's reality check over all 3 (block 5 days, 5,000 resamples) p < 0.05 in place of (1).
Also reported, not part of the pass rule: results by bias side (long / short), win rate, average win, average loss, payoff, expectancy in $ and R, the exploratory broad-herd bias run.
Failing means no rule is added. The live "Herd asymmetric" setup is still emitted, labelled untested, for forward paper logging only (evaluation 28 Feb 2027 or 60 filled forward trades).
