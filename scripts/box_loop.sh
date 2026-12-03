#!/usr/bin/env bash
# Keeps the Track Record running while no GitHub Actions workflow is active (the token cannot push workflow files).
# Every 20 minutes: make and grade calls (rules A, B, C), commit, push, publish. Every 3rd round (hourly): a full sweep first.
# Run:  setsid nohup bash scripts/box_loop.sh >> /tmp/box_loop.log 2>&1 &     Log: /tmp/box_loop.log
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}; n=${N0:-0}
FILES="data/calls.json data/grades.json data/call_status.json data/liquidity.json data/live_feed.json site/data/calls.json site/data/grades.json site/data/call_status.json site/data/liquidity.json site/data/live_feed.json"
FASTBT="data/cand_wf.json site/data/cand_wf.json data/cand_forward/herd_series.jsonl data/feat_forward.json site/data/feat_forward.json data/feat_forward/snap.jsonl data/feat_forward/flow.jsonl data/ofx_forward.json site/data/ofx_forward.json data/ofx_forward/flow.jsonl data/wf_hf2.json site/data/wf_hf2.json data/signal_log.json site/data/signal_log.json data/wf_results.json site/data/wf_results.json data/fastbt.json site/data/fastbt.json data/fastbt_ideas.json site/data/fastbt_ideas.json data/signals_now.json site/data/signals_now.json data/all_verified_holders.json site/data/all_verified_holders.json"
SWEEP="data/herd_versions.json site/data/herd_versions.json data/herd.json data/history.json data/cohort.json data/held.json data/portfolio.json data/quality.json site/data/herd.json site/data/history.json"
while true; do
  echo "== $(date -Is) round $n"
  pgrep -f scripts/signals_loop.sh >/dev/null || (setsid nohup bash scripts/signals_loop.sh >> /tmp/signals_loop.log 2>&1 &)
  git pull --rebase --autostash -q 2>&1 | tail -2
  if [ $((n % 3)) -eq 0 ]; then timeout 2400 $PY -m app.sweep 2>&1 | tail -3; fi
  timeout 600 $PY -m app.calls 2>&1 | tail -3
  # once a UTC day: new candles and funding, fills after the public files, herd positions, then the fast replay of the live call (research/fastbt.py)
  if [ "$(cat data/fastbt_cache/last_day 2>/dev/null)" != "$(date -u +%F)" ]; then
    timeout 2400 $PY -m research.fastbt --refresh 2>&1 | tail -3; timeout 1500 $PY -m research.fastbt_ideas --fetch 2>&1 | tail -1; timeout 600 $PY -m research.fastbt_ideas 2>&1 | head -1 && mkdir -p data/fastbt_cache && date -u +%F > data/fastbt_cache/last_day
  fi
  git add $FILES $SWEEP $FASTBT 2>/dev/null
  if ! git diff --staged --quiet; then
    git -c user.name="Prafull Joshi" -c user.email="prafulljoshi92@gmail.com" commit -q -m "Update herd snapshot and calls"
    git pull --rebase --autostash -q 2>&1 | tail -2; git push -q 2>&1 | tail -2
  fi
  bash scripts/publish_pages.sh 2>&1 | tail -1
  n=$((n+1)); sleep 1200
done
