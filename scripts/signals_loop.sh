#!/usr/bin/env bash
# What the herd is doing now: refresh data/signals_now.json every 12 minutes and publish the site (research/signals_now.py). Started by scripts/box_loop.sh.
# The data file is committed with the box_loop commits, not here, to keep the history small.
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
while true; do
  timeout 300 $PY -m research.signals_now 2>&1 | tail -1
  bash scripts/publish_pages.sh 2>&1 | tail -1
  sleep 720
done
