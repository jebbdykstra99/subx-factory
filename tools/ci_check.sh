#!/usr/bin/env bash
# Single CI entry point for the factory and shell suites.
# npm run check and .github/workflows/ci.yml both call this.
# The rules emulator job stays separate (it needs Java).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== syntax =="
for f in factory/*.js; do
  node --check "$f"
done

echo "== eslint =="
npx eslint --no-eslintrc -c .eslintrc.json factory/*.js

echo "== core byte budget =="
tools/check_budget.sh

echo "== no inline Firebase web key =="
if grep -n 'AIza' factory/*.js; then
  echo "FAIL inline Firebase web key" >&2
  exit 1
fi

echo "== rooms.json =="
python3 -c "import json; json.load(open('rooms.json'))"

echo "== whomark assets =="
python3 build/whomark.py --check --no-png

echo "== hub brand render =="
python3 tools/brand_render.py --check

echo "== topics =="
python3 tools/topics_seed.py --check
python3 tools/topic_domains.py --check

echo "== spin-up render =="
python3 tools/spinup_render.py --check

echo "== allowed-sites dry run =="
python3 tools/seed_allowed_sites.py --dry-run > /dev/null

echo "== rebuild =="
build/rebuild.sh --check

echo "== python and js suites =="
python3 tools/run_suites.py
