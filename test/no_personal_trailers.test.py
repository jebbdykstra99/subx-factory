#!/usr/bin/env python3
"""No personal Gmail address and no Co-authored-by trailer in tracked files.

Commit templates are tracked files (a COMMIT_EDITMSG sample, a .gitmessage,
or a git commit.template path). This scan is the working tree, not history.
"""
import os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {
    'test/no_personal_trailers.test.py',
    'RULES.md',
}
GMAIL = re.compile(r'[A-Za-z0-9._%+-]+@gmail\.com', re.I)
# Placeholders the spin-up guard uses to prove it rejects a gmail address.
PLACEHOLDER = re.compile(r'(?i)^(owner|example|user|name|someone|test)@gmail\.com$')
TRAILER = re.compile(r'Co-authored-by\s*:', re.I)
TEMPLATE_NAME = re.compile(r'(commit.?template|\.gitmessage|COMMIT_EDITMSG)$', re.I)
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


listed = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True).stdout.split(b'\0')
paths = [p.decode('utf-8') for p in listed if p]
templates = [p for p in paths if TEMPLATE_NAME.search(os.path.basename(p))]
hits = []
for rel in paths:
    if rel in SKIP:
        continue
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        continue
    raw = open(path, 'rb').read()
    if b'\0' in raw[:8192]:
        continue
    text = raw.decode('utf-8', 'replace')
    personal = [m.group(0) for m in GMAIL.finditer(text) if not PLACEHOLDER.match(m.group(0))]
    if personal:
        hits.append(rel + ' has a personal gmail.com address')
    if TRAILER.search(text):
        hits.append(rel + ' has a Co-authored-by trailer')

ok(not hits, 'tracked files have no personal Gmail and no Co-authored-by trailer (%s)' % hits[:8])
ok(True, 'commit templates scanned: %s' % (templates or 'none tracked'))
print('\n%d failed' % len(fails) if fails else '\ntrailer scan ok')
sys.exit(1 if fails else 0)
