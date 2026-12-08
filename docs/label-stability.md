# Label stability (paper / untested, not advice)

The raw meter label flips whenever the score crosses +-30. A SOL score hovering near -30 gives SELL, NEUTRAL, SELL within hours, and every flip is an alert. Two rules, fixed before the replay was run:

- **Enter** BUY or SELL only after the score has stayed beyond +-30 on the same side for 60 minutes of reads.
- **Leave** only when the score is back inside +-15.

The code is `research/label_stability.py`. The live meter writes the result next to the raw reading in `data/meter.json` as `stable_label`, `stable_since_ist`, `stable_plan` and `stable_pending`, and logs each change to `data/meter_label_log.jsonl`. The raw `score`, `label`, `plan`, the preregistered scorecard and the public site are untouched. Alerts and chat pings should read `stable_label`.

## Replay

`python -m research.label_stability_replay` replays the stored hourly v1 inputs (18 Dec 2025 to 17 Nov 2026, 8,040 reads per coin; the inputs that have history) through the raw rule and the debounced rule, with the same plan, costs and 4 h cooldown as the preregistered backtest. Result in `data/label_stability_replay.json`, chart in `docs/img/label-stability-before-after.png`.

| | Label changes | Flip-flops (back to the same side in 6 h) | Median episode | 24 h direction hit | Trades | Trade hit rate | Total R |
| --- | --- | --- | --- | --- | --- | --- | --- |
| HYPE raw | 596 | 161 | 2 h | 46.2% | 119 | 37% | -2.0 |
| HYPE debounced | 198 | 19 | 14 h | 47.0% | 72 | 35% | -7.0 |
| SOL raw | 602 | 134 | 2 h | 52.3% | 116 | 43% | +2.0 |
| SOL debounced | 198 | 12 | 8 h | 49.9% | 67 | 39% | -4.9 |

## What this does and does not show

It removes noise: label changes fall by two thirds and flip-flops by about 90%. It does not add an edge. Hit rates stay near 50% before and after and total R is slightly lower after, within noise for these trade counts. The meter still does not pass its preregistered rule. The live meter also has live-only inputs that the replay cannot see, so live flip counts will differ.
