#!/usr/bin/env bash
# Safe Firebase Hosting deploy wrapper for subx-factory.
#
# Why this exists (agent-environment guardrail, Dec 19 2026, @poteto practice:
# remove the footgun instead of relying on a "remember to" rule):
#   On Nov 11, 2026 a deploy of the subx-skins Master console from a hosting-live
#   folder that held only index.html replaced the whole site and deleted
#   https://subx-skins.web.app/firebase-web-config.json. Every SubX room fetches
#   that file cross-origin, so sign-in broke on every room.
#   This wrapper refuses to deploy the subx-skins site unless the public folder
#   still contains firebase-web-config.json (and robots.txt), and it only ever
#   runs hosting-only deploys with an explicit mode.
#
# Usage:
#   tools/deploy.sh hub                    # cd hub && firebase deploy --only hosting:hub --project subx-skins
#   tools/deploy.sh skins-live [--dir DIR] # deploy the subx-skins Master console (hosting only)
#   tools/deploy.sh <mode> --dry-run       # run every check and print the command; never calls Firebase
#
# skins-live directory: --dir DIR, else $SUBX_SKINS_HOSTING_DIR, else /workspace/subx/console/hosting-live.
# Exit codes: 0 ok, 1 refused by a guard, 2 usage error.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEFAULT_SKINS_DIR="/workspace/subx/console/hosting-live"

usage() {
  sed -n '/^# Usage:/,/^# Exit codes:/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' >&2
}

refuse() {
  echo "deploy.sh: REFUSED: $*" >&2
  exit 1
}

mode=""
dry=0
dir=""
while [ $# -gt 0 ]; do
  case "$1" in
    hub|skins-live)
      [ -z "$mode" ] || { echo "deploy.sh: only one mode allowed" >&2; usage; exit 2; }
      mode="$1" ;;
    --dry-run) dry=1 ;;
    --dir)
      [ $# -ge 2 ] || { echo "deploy.sh: --dir needs a directory" >&2; exit 2; }
      dir="$2"; shift ;;
    --dir=*) dir="${1#--dir=}" ;;
    -h|--help) usage; exit 0 ;;
    *) echo "deploy.sh: unknown argument: $1" >&2; usage; exit 2 ;;
  esac
  shift
done
[ -n "$mode" ] || { echo "deploy.sh: a mode is required (hub or skins-live)" >&2; usage; exit 2; }

run_or_print() {
  # $1 = directory to run in; rest = command
  local cwd="$1"; shift
  if [ "$dry" = 1 ]; then
    echo "deploy.sh: DRY RUN ok: would run (cd $cwd && $*)"
    return 0
  fi
  echo "deploy.sh: running (cd $cwd && $*)"
  (cd "$cwd" && "$@")
}

if [ "$mode" = hub ]; then
  [ -z "$dir" ] || { echo "deploy.sh: --dir is only for skins-live" >&2; exit 2; }
  [ -f "$ROOT/hub/firebase.json" ] || refuse "$ROOT/hub/firebase.json is missing."
  grep -q '"target"[[:space:]]*:[[:space:]]*"hub"' "$ROOT/hub/firebase.json" \
    || refuse "hub/firebase.json no longer targets hosting target \"hub\"; refusing so the hub is never deployed onto the subx-skins site."
  [ -f "$ROOT/hub/site/index.html" ] || refuse "hub/site/index.html is missing; the hub build is incomplete."
  run_or_print "$ROOT/hub" firebase deploy --only hosting:hub --project subx-skins
  exit 0
fi

# skins-live
[ -n "$dir" ] || dir="${SUBX_SKINS_HOSTING_DIR:-$DEFAULT_SKINS_DIR}"
[ -d "$dir" ] || refuse "skins-live directory not found: $dir (pass --dir or set SUBX_SKINS_HOSTING_DIR)."
dir="$(cd "$dir" && pwd)"
[ -f "$dir/firebase.json" ] || refuse "$dir/firebase.json is missing; deploy only from the complete hosting-live folder that holds its own firebase.json."

pub="$(python3 - "$dir/firebase.json" <<'PY'
import json, sys
try:
    cfg = json.load(open(sys.argv[1]))
except Exception as e:
    sys.stderr.write("deploy.sh: cannot parse firebase.json: %s\n" % e); sys.exit(3)
h = cfg.get("hosting")
if isinstance(h, list):
    if len(h) != 1:
        sys.stderr.write("deploy.sh: firebase.json has %d hosting entries; expected exactly one (site subx-skins)\n" % len(h)); sys.exit(3)
    h = h[0]
if not isinstance(h, dict):
    sys.stderr.write("deploy.sh: firebase.json has no hosting block\n"); sys.exit(3)
site = h.get("site")
if site not in (None, "subx-skins"):
    sys.stderr.write("deploy.sh: firebase.json hosting site is %r, not subx-skins\n" % site); sys.exit(3)
print(h.get("public", "public"))
PY
)" || refuse "see the firebase.json error above."

pubdir="$dir/$pub"
[ -d "$pubdir" ] || refuse "hosting public folder $pubdir does not exist."

missing=()
for f in firebase-web-config.json index.html robots.txt; do
  [ -s "$pubdir/$f" ] || missing+=("$f")
done
if [ "${#missing[@]}" -gt 0 ]; then
  refuse "$pubdir is missing: ${missing[*]}.
  A Firebase Hosting deploy replaces the WHOLE site with the public folder. On Nov 11, 2026 a
  hosting-live deploy without firebase-web-config.json deleted
  https://subx-skins.web.app/firebase-web-config.json and broke sign-in on every SubX room.
  Restore the complete hosting tree (index.html, firebase-web-config.json, robots.txt) before deploying."
fi

# firebase-web-config.json must still be valid JSON with the web config keys rooms need.
python3 - "$pubdir/firebase-web-config.json" <<'PY' || refuse "$pubdir/firebase-web-config.json is not a valid Firebase web config."
import json, sys
try:
    c = json.load(open(sys.argv[1]))
except Exception as e:
    sys.stderr.write("deploy.sh: %s\n" % e); sys.exit(1)
need = ["apiKey", "authDomain", "projectId"]
bad = [k for k in need if not isinstance(c, dict) or not c.get(k)]
if bad:
    sys.stderr.write("deploy.sh: firebase-web-config.json lacks %s\n" % ", ".join(bad)); sys.exit(1)
PY

# The CORS header every room depends on must still be configured for that file.
python3 - "$dir/firebase.json" <<'PY' || refuse "$dir/firebase.json no longer sets Access-Control-Allow-Origin for /firebase-web-config.json; rooms could not fetch it cross-origin."
import json, sys
h = json.load(open(sys.argv[1])).get("hosting")
if isinstance(h, list): h = h[0]
ok = False
for rule in h.get("headers", []):
    if rule.get("source") == "/firebase-web-config.json":
        for kv in rule.get("headers", []):
            if kv.get("key", "").lower() == "access-control-allow-origin" and kv.get("value") == "*":
                ok = True
sys.exit(0 if ok else 1)
PY

run_or_print "$dir" firebase deploy --only hosting --project subx-skins
