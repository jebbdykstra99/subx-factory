#!/usr/bin/env bash
# rules_unverified_write_denied: run the email-verify-gate emulator suite (3 rules files) from npm run check.
# Needs Java 11+ and rules/tests deps (cd rules/tests && npm install). CI (rules-hub job) always runs it.
# Locally, with no Java, it prints SKIP and exits 0 unless CI=true or RULES_EMULATOR=required.
set -euo pipefail
cd "$(dirname "$0")/../rules/tests"
if ! command -v java >/dev/null 2>&1 || [ ! -d node_modules ]; then
  if [ "${CI:-}" = "true" ] || [ "${RULES_EMULATOR:-}" = "required" ]; then
    echo "rules_unverified_write_denied: Java or rules/tests/node_modules missing" >&2; exit 1
  fi
  echo "rules_unverified_write_denied: SKIP (no java or rules/tests/node_modules; CI runs it)"; exit 0
fi
for s in test:verify test:verify:dm-on test:verify:rooms; do
  out=$(npm run -s "$s" 2>&1) || { echo "$out" | grep -E '^FAIL|FAILED' >&2; echo "rules_unverified_write_denied: $s FAILED" >&2; exit 1; }
  echo "$out" | grep -E '^rules_unverified_write_denied' | sed "s/^/$s: /"
done
