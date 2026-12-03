#!/usr/bin/env bash
# Publish site/ to the gh-pages branch (used until the Actions workflow can deploy it).
# Three loops call this (box_loop, signals_loop, census_publish), so one publish runs at a time (flock),
# and a worktree left behind by a killed run is removed before the next one starts.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$(pwd)
exec 9>/tmp/herd_publish_pages.lock
flock -w 600 9 || { echo "publish skipped: another publish still running"; exit 0; }
# Drop stale worktrees: anything registered on gh-pages, plus entries whose folder is gone.
git worktree prune
git worktree list --porcelain | awk '/^worktree /{w=substr($0,10)} /^branch refs\/heads\/gh-pages$/{print w}' | while read -r w; do
  [ "$w" = "$REPO" ] && continue
  git worktree remove --force "$w" 2>/dev/null || rm -rf "$w"
done
git worktree prune
PY=${PY:-.venv/bin/python}
# Refresh the live universe/funnel counts from the fastscan table before copying site/.
$PY -m research.universe_snapshot >/dev/null 2>&1 || true
# Keep the stage A queue ordered by source yield (new trade-feed wallets arrive all the time; order only).
timeout 60 $PY -m research.source_prio --quiet >/dev/null 2>&1 || true
python3 scripts/apply_flags.py
# Named public wallets: positions and equity re-read at most every 10 minutes (the meter reads them live).
timeout 60 $PY -m research.public_positions >/dev/null 2>&1 || true
# Forward test (docs/copy-forward-prereg.md): log position changes of the frozen copy set from the live snapshots. Logging only, no simulation.
timeout 60 $PY -m research.copy_forward --log >/dev/null 2>&1 || true
# The meter (research/meter.py) reads data/signals_now.json, so it runs here, once per signals cycle, before the README numbers.
timeout 150 $PY -m research.meter >/dev/null 2>&1 || true
# Verified traders meter: counts only, no API; separate from live meter v1-30.
timeout 30 $PY -m research.verified_meter >/dev/null 2>&1 || true
# Live numbers in the README come from the same data files (committed with the next data commit).
timeout 60 python3 scripts/signal_record.py >/dev/null 2>&1 || true
python3 scripts/readme_stats.py >/dev/null 2>&1 || true
python3 scripts/site_extras.py >/dev/null 2>&1 || true
tmp=$(mktemp -d)
cleanup() { cd "$REPO"; git worktree remove --force "$tmp-wt" 2>/dev/null || rm -rf "$tmp-wt"; git worktree prune; rm -rf "$tmp"; }
trap cleanup EXIT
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
cd "$REPO"
echo published
