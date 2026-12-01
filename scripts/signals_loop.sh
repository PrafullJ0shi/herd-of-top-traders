#!/usr/bin/env bash
# What the herd is doing now: refresh data/signals_now.json every 12 minutes (up to 8 minutes for the all-verified rotation), score the signal log (4h and 24h outcomes), publish the site (research/signals_now.py).
# Also keeps the OFX forward collector running (research/ofx_collector.py) and refreshes its coverage status. Started by scripts/box_loop.sh.
# The data files are committed with the box_loop commits, not here, to keep the history small.
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
while true; do
  pgrep -f "research.ofx_collector" >/dev/null || (nohup $PY -m research.ofx_collector >> /tmp/ofx_collector.log 2>&1 &)
  pgrep -f "research.feat_collector" >/dev/null || (nohup $PY -m research.feat_collector >> /tmp/feat_collector.log 2>&1 &)
  pgrep -f "scripts/xex_loop.sh" >/dev/null || (setsid nohup bash scripts/xex_loop.sh >> /tmp/xex_loop.log 2>&1 &)
  timeout 480 $PY -m research.signals_now 2>&1 | tail -1
  timeout 120 $PY -m research.ofx_forward --coverage 2>&1 | tail -1
  timeout 120 $PY -m research.feat_forward --coverage 2>&1 | tail -1
  timeout 60 $PY -m research.cand_forward --log 2>&1 | tail -1
  timeout 60 $PY -m research.smart_flow 2>&1 | tail -1
  bash scripts/publish_pages.sh 2>&1 | tail -1
  sleep 720
done
