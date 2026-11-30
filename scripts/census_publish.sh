#!/usr/bin/env bash
# While research/census.py runs: every 30 minutes commit its result (data/census.json, site/data/census.json) and the README census line, push, publish.
# Run:  setsid nohup bash scripts/census_publish.sh >> /tmp/census_publish.log 2>&1 &
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
while true; do
  if [ -f data/census.json ]; then
    # Totals for the site funnel come from the live table. A full `fastscan stats`
    # pass (by_source over every row) can take minutes and is optional.
    $PY -m research.universe_snapshot >/dev/null 2>&1
    timeout 90 $PY -m research.fastscan stats >/dev/null 2>&1 || true
    $PY -m research.audit.audit >/dev/null 2>&1
    $PY -m research.census_merge >/dev/null 2>&1
    $PY research/backtest/readme_tables.py >/dev/null 2>&1
    $PY -m research.universe_snapshot >/dev/null 2>&1
    git add site/data/viz.json data/census.json site/data/census.json data/census_all.json site/data/census_all.json site/data/universe.json data/census_extra.json data/census_src data/kols.json data/public_traders.json site/data/public_traders.json data/audit/audit.json site/data/audit.json data/universe/fastscan_stats.json data/universe/bulkscan.json data/universe/explorer.json data/universe/collector.json data/universe/social_report.json data/universe/social.json README.md 2>/dev/null
    if ! git diff --staged --quiet; then
      git -c user.name="Prafull Joshi" -c user.email="prafulljoshi92@gmail.com" commit -q -m "Census update"
      git pull --rebase --autostash -q 2>&1 | tail -1; git push -q 2>&1 | tail -1
      bash scripts/publish_pages.sh 2>&1 | tail -1
    fi
  fi
  pgrep -f "research.fastscan run" >/dev/null || { echo "fastscan finished"; exit 0; }
  sleep 1800
done
