#!/usr/bin/env python3
"""Wave 2 (2026-12-01) subx.it layout: hub 3-column geometry matches the room Shared Shell
(80/240, 320/720, 1040/320 at 1440px; full width 1101-1439px), and every /t/* topic page
has a static .legal-footer (never a fixed bar over the page) with no sideways overflow at 390px.
Offline: reads hub/src/templates and the rendered hub/site."""
import glob, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def rd(*p):
    return re.sub(r'/\*.*?\*/', '', open(os.path.join(ROOT, *p), encoding='utf-8').read(), flags=re.S)


for where in (('hub', 'src', 'templates'), ('hub', 'site')):
    st = rd(*(where + ('styles.css',)))
    hub = rd(*(where + ('hub.css',)))
    w = '/'.join(where)
    i = st.find('@media (min-width: 1101px) {\n  body:not(.legal-page) {')
    blk = st[i:i + 1500] if i >= 0 else ''
    ok('--nav-w: 240px;' in blk and '--right-w: 320px;' in blk and '--hub-gutter: 0px;' in blk and 'max-width: none;' in blk,
       '%s/styles.css: rails 240/320 and full width at 1101-1439px' % w)
    ok('left: var(--hub-gutter);' in blk and 'right: var(--hub-gutter);' in blk and 'margin-left: var(--nav-w);' in blk and 'margin-right: var(--right-w);' in blk,
       '%s/styles.css: .main margins are the rail widths only (no double gutter)' % w)
    j = st.find('@media (min-width: 1440px) {\n  body:not(.legal-page) {')
    xl = st[j:j + 300] if j >= 0 else ''
    ok('--hub-gutter: calc((100% - 1280px) / 2);' in xl and 'max-width: 1280px;' in xl, '%s/styles.css: 1280px shell centered at >= 1440px' % w)
    ok(re.search(r'body\.hub-topic \.legal-footer \{[^}]*position: static;[^}]*z-index: auto;', hub) is not None,
       '%s/hub.css: topic .legal-footer is static' % w)
    ok(re.search(r'body\.hub-topic \{[^}]*padding-bottom: 0;[^}]*overflow-x: hidden;', hub) is not None,
       '%s/hub.css: topic body reserves no fixed-footer gap and never scrolls sideways' % w)
    ok(re.search(r'body\.hub-topic \.legal-doc code \{[^}]*overflow-wrap: anywhere;', hub) is not None,
       '%s/hub.css: long topic URLs wrap at 390px' % w)

# Geometry arithmetic for the hub at 1440 and 1200.
for vw, want in ((1440, (80, 320, 1040, 1360)), (1200, (0, 240, 880, 1200))):
    g = (vw - 1280) / 2.0 if vw >= 1440 else 0
    shell = 1280 if vw >= 1440 else vw
    got = (g, g + 240, g + shell - 320, g + shell)
    ok(got == want, 'hub at %dpx: sidebar %g-%g, main %g-%g, right %g-%g' % (vw, got[0], got[1], got[1], got[2], got[2], got[3]))

topics = sorted(glob.glob(os.path.join(ROOT, 'hub', 'site', 't', '*', 'index.html')))
ok(len(topics) > 0, 'hub/site/t has rendered topic pages (%d)' % len(topics))
bad = [p for p in topics if 'class="legal-page hub-topic"' not in open(p, encoding='utf-8').read()
       or 'class="legal-footer"' not in open(p, encoding='utf-8').read()]
ok(not bad, 'every topic page is body.hub-topic and carries the .legal-footer (%s)' % bad[:3])

print('\n%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
