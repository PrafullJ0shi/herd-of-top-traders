# Own-calls weekly review, proposals, 06 Dec 2026

Label: paper / untested, not advice. Written before any test. The live meter is not changed.

Track record (data/own_calls_grade.json, built 06 Dec 2026 11:11 IST): 33 graded automatic signals (calls, meter, scalp), 15 wins, net +8.77 R after costs. Fewer than 30 graded per group for most groups, and no group passes the 30-call bar except none yet, so no conclusion.

## Proposal 1: log every meter input at signal time
Problem: data/meter_log.json stores only score, stop and targets, not the 16 inputs, so no input can be graded against outcomes.
Rule: from the next signal, append the input list (key, contribution) to the signal row. Logging only, no change to score.
Test: after 30 graded signals with inputs, per input, count how often its sign matched the winning direction. Keep an input only if it matched in more than 50% with at least 20 non-zero readings. First read: when 30 graded signals exist.

## Proposal 2: scalp setups on probation
Observed: 15 graded scalp setups, 4 wins, net -7.77 R after costs.
Rule: stop sending scalp setups as signals and keep logging them as shadow rows only. Re-enable only if shadow rows reach 30 graded with net R above 0 after costs.
