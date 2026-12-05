#!/usr/bin/env python3
"""Bypass tests for the factory-hosted room gate."""
from __future__ import annotations

import json
import os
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

print('%d fail(s)' % len(fails))
sys.exit(1 if fails else 0)
