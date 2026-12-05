#!/usr/bin/env python3
"""Shared shell code does not name a room or a domain.

Scans factory/*.js, factory/*.css, and shell/**/*.js, shell/**/*.css.
Names come from rooms.json (room, siteId, domain), four characters or longer.
Markdown under shell/ is the human history of rooms and is not scanned.

The generated opt-in banner in factory-gp.js still says "gpchat only".
build/split.mjs writes that line, and older shell/v* copies are immutable
snapshots. Those lines are the only grandfathered hits. Any other hit fails.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def names():
    rooms = json.load(open(os.path.join(ROOT, 'rooms.json'), encoding='utf-8'))['rooms']
    out = set()
    for entry in rooms:
        for key in ('room', 'siteId', 'domain'):
            value = str(entry.get(key) or '')
            if len(value) >= 4:
                out.add(value)
    return sorted(out, key=len, reverse=True)


PATS = [(n, re.compile(r'(?<![A-Za-z0-9])' + re.escape(n) + r'(?![A-Za-z0-9])', re.I)) for n in names()]
# TODO: build/split.mjs still titles factory-gp.js "gpchat only". Rewriting it
# rebuilds a generated file and every immutable shell/v*/factory-gp.js snapshot.
GRANDFATHER = re.compile(r'^\s*\*\s*gpchat only: Watchlist\b')


def scan_roots():
    hits = []
    for base in ('factory', 'shell'):
        for dirpath, dirnames, files in os.walk(os.path.join(ROOT, base)):
            dirnames[:] = [d for d in dirnames if d != 'node_modules']
            for fn in files:
                if not fn.endswith(('.js', '.css')):
                    continue
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, ROOT)
                text = open(path, encoding='utf-8', errors='replace').read()
                for lineno, line in enumerate(text.splitlines(), 1):
                    if fn == 'factory-gp.js' and GRANDFATHER.search(line):
                        continue
                    for name, pat in PATS:
                        if pat.search(line):
                            hits.append('%s:%d %s: %s' % (rel, lineno, name, line.strip()[:120]))
    return hits


hits = scan_roots()
ok(not hits, 'no room or domain names in shared shell code (%d)\n%s' % (len(hits), '\n'.join(hits[:20])))
ok(GRANDFATHER.pattern.startswith(r'^\s*\*\s*gpchat only'), 'grandfather is only the generated factory-gp.js banner')
print('\n%d failed' % len(fails) if fails else '\nshell name scan ok')
sys.exit(1 if fails else 0)
