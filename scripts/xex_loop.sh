#!/usr/bin/env bash
# Cross-exchange collector supervisor (research/xex_collector.py) and the edge v6 forward paper tracker (research/edge_v6/forward.py).
# Keeps the collector running (it resumes and fills gaps on restart), runs the tracker hourly, commits the two small JSON logs every 6 hours.
# Run:  setsid nohup bash scripts/xex_loop.sh >> /tmp/xex_loop.log 2>&1 &     Also restarted by scripts/signals_loop.sh if it is not running.
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}; n=0
while true; do
  pgrep -f "research.xex_collector" >/dev/null || (setsid nohup $PY -m research.xex_collector >> /tmp/xex_collector.log 2>&1 &)
  timeout 900 nice -n 10 $PY -m research.edge_v6.forward 2>&1 | tail -1 | cut -c1-400
  if [ $((n % 6)) -eq 0 ]; then
    if ! git diff --quiet -- data/edge_v6_forward.json data/xex_status.json; then   # both files are tracked; commit only these paths
      git -c user.name="Prafull Joshi" -c user.email="prafulljoshi92@gmail.com" commit -q -m "Edge v6 forward log" -- data/edge_v6_forward.json data/xex_status.json
      git pull --rebase --autostash -q 2>&1 | tail -1; git push -q 2>&1 | tail -1
    fi
  fi
  n=$((n+1)); sleep 3600
done
