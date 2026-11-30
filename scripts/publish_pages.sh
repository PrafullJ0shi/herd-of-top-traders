#!/usr/bin/env bash
# Publish site/ to the gh-pages branch (used until the Actions workflow can deploy it).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
# Refresh the live universe/funnel counts from the fastscan table before copying site/.
$PY -m research.universe_snapshot >/dev/null 2>&1 || true
python3 scripts/apply_flags.py
# The meter (research/meter.py) reads data/signals_now.json, so it runs here, once per signals cycle, before the README numbers.
timeout 150 $PY -m research.meter >/dev/null 2>&1 || true
# Live numbers in the README come from the same data files (committed with the next data commit).
timeout 60 python3 scripts/signal_record.py >/dev/null 2>&1 || true
python3 scripts/readme_stats.py >/dev/null 2>&1 || true
python3 scripts/site_extras.py >/dev/null 2>&1 || true
tmp=$(mktemp -d)
cp -r site/. "$tmp/"
touch "$tmp/.nojekyll"
git fetch -q origin gh-pages 2>/dev/null || true
if git rev-parse -q --verify refs/remotes/origin/gh-pages >/dev/null; then
  git worktree add -q -f "$tmp-wt" -B gh-pages origin/gh-pages
else
  git worktree add -q -f --detach "$tmp-wt" HEAD && (cd "$tmp-wt" && git checkout -q --orphan gh-pages && git rm -rq --cached . && find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +)
fi
cd "$tmp-wt"
find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp -r "$tmp/." .
git add -A
if git diff --staged --quiet; then echo "gh-pages already current"; else
  git -c user.name="Prafull Joshi" -c user.email="prafulljoshi92@gmail.com" commit -q -m "Publish site"
  git push -q origin gh-pages
fi
cd - >/dev/null
git worktree remove --force "$tmp-wt"
echo published
