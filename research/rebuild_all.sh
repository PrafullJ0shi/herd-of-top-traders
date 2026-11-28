#!/usr/bin/env bash
# Regenerate every backtest and research table the site and README show, from research/backtest/raw (fetch it first: research/backtest/fetch.py --pool 450 --days 45 --seed 7).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
$PY research/backtest/run.py                # Backtest tab: capped, limit-only, quality-weighted
$PY research/backtest/final_rerun.py        # final-rules variants, walk-forward, reality check, costs
$PY research/edge/rebuild_cache.py          # five herds, quality-only votes
$PY research/edge/run_edge.py
$PY research/edge/variants.py
$PY research/edge/report_variants.py
$PY research/edge/build_edge_json.py        # Edge tab
$PY research/stress/calls_spec.py
$PY research/stress/build_track.py          # Track tab backtest
$PY research/backtest/readme_tables.py      # README numbers
