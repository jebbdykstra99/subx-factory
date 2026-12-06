#!/usr/bin/env python3
"""Bypass tests for the factory-hosted room gate."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


wf = open(os.path.join(ROOT, '.github', 'workflows', 'room-static-check.yml'), encoding='utf-8').read()
ok('factory/tools/room_ci_gate.py' in wf, 'room CI runs the factory gate')
ok('room/.github/scripts' not in wf, 'room CI does not run a PR-editable gate script')
ok('MIN_FACTORY_SHA' in wf, 'room CI rejects a factory checkout older than the minimum SHA')
ok('legal-bar-render.test.js' in wf, 'room CI runs the legal bar render check')
ok('args+=(--pull-request --base "$BASE_PATH")' in wf,
   'room workflow passes --pull-request and --base on pull_request events')
ok('if [ "${IS_PR:-}" = "true" ]; then' in wf,
   'those flags are added only when the job is a pull_request')

ci = open(os.path.join(ROOT, '.github', 'workflows', 'ci.yml'), encoding='utf-8').read()
ok('fetch-depth: 0' in ci, 'factory CI check job fetches full history for the minimum SHA test')
ok('\n      - run: npm ci --no-audit --no-fund\n' in ci, 'factory CI root install uses npm ci')
uses = re.findall(r'uses:\s*(\S+)', ci)
ok(uses and all(re.search(r'@[0-9a-f]{40}$', u.split('#')[0].strip()) for u in uses),
   'every factory CI action is pinned to a 40-char SHA (%s)' % uses)

rules = open(os.path.join(ROOT, 'RULES.md'), encoding='utf-8').read()
ok('fixed legal bar has 0 tab stops' in rules, 'RULES.md bars tab stops on the legal bar while a dialog is open')

td = tempfile.mkdtemp(prefix='room-ci-gate-')
room = os.path.join(td, 'room')
os.makedirs(room)
# A script a PR could edit. The gate must not execute it.
marker = os.path.join(td, 'ran-room-script')
os.makedirs(os.path.join(room, '.github', 'scripts'))
with open(os.path.join(room, '.github', 'scripts', 'room_ci_check.py'), 'w', encoding='utf-8') as f:
    f.write('import pathlib; pathlib.Path(%r).write_text("ran")\n' % marker)
with open(os.path.join(room, 'site.json'), 'w', encoding='utf-8') as f:
    f.write('{}\n')
base = [{'code': 'sitemap', 'msg': 'one'}]
head = [{'code': 'sitemap', 'msg': 'one'}, {'code': 'sitemap', 'msg': 'two'}]
base_path = os.path.join(td, 'base.json')
with open(base_path, 'w', encoding='utf-8') as f:
    json.dump({'findings': base}, f)
with open(os.path.join(room, '.room_static_baseline.json'), 'w', encoding='utf-8') as f:
    json.dump({'findings': head}, f)
proc = subprocess.run(
    [sys.executable, os.path.join(ROOT, 'tools', 'room_ci_gate.py'),
     '--room', room, '--factory', ROOT, '--expect-indexable', 'false',
     '--fail-on-stale', 'true', '--base', base_path],
    capture_output=True, text=True,
)
ok(proc.returncode == 1 and 'grew sitemap' in proc.stdout, 'a grown baseline fails (%s)' % proc.stdout[-300:])
ok(not os.path.exists(marker), 'an edited room gate script is not executed')

# An old pin is below the minimum. The checker records it as stale when the
# lock names that SHA and this checkout is newer.
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import room_static_check as RSC  # noqa: E402
old = subprocess.run(
    ['git', '-C', ROOT, 'merge-base', '--is-ancestor', RSC.MIN_FACTORY_SHA, '1868eed8fa5a01dac3480f53e583dd8f70b838e3'],
    capture_output=True,
)
ok(old.returncode != 0, '1868eed8 is an old pin below the minimum factory SHA')

# M1: a newline and --- inside an href must not hide a later pii finding.
pii_room = os.path.join(td, 'pii-room')
os.makedirs(pii_room)
with open(os.path.join(pii_room, 'index.html'), 'w', encoding='utf-8') as f:
    f.write('<!DOCTYPE html><html><body><a href="next.html\n---\n">x</a>\n'
            '<p>secret@example.com</p></body></html>\n')
pii = subprocess.run(
    [sys.executable, os.path.join(ROOT, 'tools', 'room_ci_gate.py'),
     '--room', pii_room, '--factory', ROOT, '--expect-indexable', 'false',
     '--fail-on-stale', 'false'],
    capture_output=True, text=True,
)
ok(pii.returncode == 1 and 'email in public copy' in pii.stdout,
   'pii plus a forged --- link still exits 1 (%s)' % pii.stdout[-400:])

# M2: a PR whose base baseline is missing, or empty, cannot grow a head baseline.
base_room = os.path.join(td, 'base-room')
os.makedirs(base_room)
with open(os.path.join(base_room, 'index.html'), 'w', encoding='utf-8') as f:
    f.write('<!DOCTYPE html><html><body><p>Hello.</p></body></html>\n')
with open(os.path.join(base_room, '.room_static_baseline.json'), 'w', encoding='utf-8') as f:
    json.dump({'findings': [{'code': 'copy', 'msg': 'kept'}]}, f)
missing = subprocess.run(
    [sys.executable, os.path.join(ROOT, 'tools', 'room_ci_gate.py'),
     '--room', base_room, '--factory', ROOT, '--expect-indexable', 'false',
     '--fail-on-stale', 'false', '--base', os.path.join(td, 'no-such-baseline.json')],
    capture_output=True, text=True,
)
ok(missing.returncode == 1 and 'head baseline must be absent or empty' in missing.stdout,
   'a missing base baseline rejects a head baseline')
empty_path = os.path.join(td, 'empty-baseline.json')
with open(empty_path, 'w', encoding='utf-8') as f:
    json.dump({'findings': []}, f)
empty = subprocess.run(
    [sys.executable, os.path.join(ROOT, 'tools', 'room_ci_gate.py'),
     '--room', base_room, '--factory', ROOT, '--expect-indexable', 'false',
     '--fail-on-stale', 'false', '--base', empty_path],
    capture_output=True, text=True,
)
ok(empty.returncode == 1 and 'head baseline must be absent or empty' in empty.stdout,
   'an empty base baseline rejects a head baseline')

import room_ci_gate as GATE  # noqa: E402
class _Stale:
    level = 'stale'
    code = 'stale'
    msg = 'old pin'
new, _warnings = GATE.gate_findings([_Stale()], [], fail_on_stale=True)
ok(new and new[0].level == 'stale', 'STALE fails when --fail-on-stale is true')
ok('core_budget_bytes is not a gate flag' in open(os.path.join(ROOT, 'tools', 'room_ci_gate.py'), encoding='utf-8').read(),
   'the gate documents that core_budget_bytes is ignored')
ok('STALE findings fail' in open(os.path.join(ROOT, 'tools', 'room_ci_gate.py'), encoding='utf-8').read(),
   'the gate documents that STALE fails')

print('%d fail(s)' % len(fails))
sys.exit(1 if fails else 0)
