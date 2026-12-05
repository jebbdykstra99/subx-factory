#!/usr/bin/env python3
"""Warn when a test name claims a behavior and the nearby code only counts bytes or lines.

Warn-level: a hit is printed and the process still exits 0.
The self-check below must catch a fake mismatch and ignore a real byte budget.
That self-check exits 1 when the heuristic breaks.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEHAVIOR = re.compile(
    r'(under|within|in)\s+\d+\s*ms|inject|xss|viewport|first paint|no script|no img|does not execute|render as text',
    re.I)
SIZE = re.compile(
    r'byteLength|byte_length|getsize|splitlines|source lines|wc -c|os\.path\.getsize|split\(\s*[\'\"]\\n[\'\"]\s*\)\.length',
    re.I)
REAL = re.compile(
    r'renderInto|querySelector|textContent|performance\.now|Date\.now|getBoundingClientRect|contrastRatio|innerHTML|safeUrl',
    re.I)


def audit(text):
    lines = text.splitlines()
    warnings = []
    for i, line in enumerate(lines):
        if not BEHAVIOR.search(line):
            continue
        window = '\n'.join(lines[max(0, i - 12):i + 1])
        if SIZE.search(window) and not REAL.search(window):
            warnings.append((i + 1, line.strip()[:160]))
    return warnings


BAD = """
assert.ok(src.split('\\n').length < 2000, 'lines over 2000 chars render as text in under 100 ms with no script injection');
"""
GOOD = """
assert.ok(Buffer.byteLength(core) <= 255000, 'core budget');
const t0 = performance.now();
md.renderInto(host, line);
assert.ok(performance.now() - t0 < 100, 'a line over 2000 chars renders as text in under 100 ms');
"""
self_bad = audit(BAD)
self_good = audit(GOOD)
if len(self_bad) != 1 or self_good:
    print('FAIL claim lint self-check bad=%s good=%s' % (self_bad, self_good))
    sys.exit(1)
print('ok   claim lint flags a size-only stand-in and ignores a real render timing')

warned = 0
for dirpath, dirnames, files in os.walk(os.path.join(ROOT, 'test')):
    dirnames[:] = [d for d in dirnames if d != 'fixtures']
    for fn in files:
        if not fn.endswith(('.py', '.js', '.mjs', '.sh')) or fn == 'test_claim_lint.py':
            continue
        path = os.path.join(dirpath, fn)
        rel = os.path.relpath(path, ROOT)
        for lineno, text in audit(open(path, encoding='utf-8', errors='replace').read()):
            warned += 1
            print('WARN %s:%d %s' % (rel, lineno, text))
print('claim lint warnings: %d (warn-level, not a failure)' % warned)
sys.exit(0)
