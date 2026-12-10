#!/usr/bin/env python3
"""Wave 2 (2026-12-01) subx.it layout: hub 3-column geometry matches the room Shared Shell
(80/240, 320/720, 1040/320 at 1440px; full width 1101-1439px), and every /t/* topic page
has a static .legal-footer (never a fixed bar over the page) with no sideways overflow at 390px.
Offline: reads hub/src/templates and the rendered hub/site."""
import json, glob, os, re, sys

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
WAVE1 = ['books', 'pets', 'jokes', 'cute-animals', 'photography', 'gardening', 'dogs', 'camping', 'startups', 'board-games']
cfg = json.load(open(os.path.join(ROOT, 'hub', 'src', 'config.json')))
OPEN_SLUGS = cfg['topics'].get('openSlugs') or []
ok(OPEN_SLUGS[:10] == WAVE1 and cfg['topics'].get('open') is False, 'wave 1: the ten wave-1 slugs lead openSlugs (data-only rooms may follow), global topics.open still false')
is_open = lambda p: os.path.basename(os.path.dirname(p)) in OPEN_SLUGS
stubs = [p for p in topics if not is_open(p)]
rooms = [p for p in topics if is_open(p)]
ok(len(rooms) == len(OPEN_SLUGS) and len(stubs) == len(topics) - len(OPEN_SLUGS), 'one room per open slug, every other topic is still a stub (%d stubs)' % len(stubs))
# not-live stubs: static legal pages with the static footer
bad = [p for p in stubs if 'class="legal-page hub-topic"' not in open(p, encoding='utf-8').read()
       or 'class="legal-footer"' not in open(p, encoding='utf-8').read()]
ok(not bad, 'every stub topic page is body.hub-topic and carries the .legal-footer (%s)' % bad[:3])
# open rooms: the three-column Shared Shell page (same chrome as the hub), plus the static legal footer, never a fixed bar
bad = [p for p in rooms if 'class="hub-home topic-room"' not in open(p, encoding='utf-8').read()
       or 'class="legal-page hub-topic"' in open(p, encoding='utf-8').read()
       or 'class="legal-footer"' not in open(p, encoding='utf-8').read()
       or 'class="thoughts-feed"' not in open(p, encoding='utf-8').read() and 'id="thoughts-feed"' not in open(p, encoding='utf-8').read()]
ok(not bad, 'every open room is body.hub-home.topic-room (three-column shell, feed, static legal footer) (%s)' % bad[:3])
for p in rooms:
    h = open(p, encoding='utf-8').read()
    for need in ('id="nav-topic-rooms"', 'id="thoughts-compose-wrap"', 'class="topic-room-top"', 'class="right-panel"'):
        ok(need in h, '%s: open room has %s (same three-panel layout as the hub)' % (os.path.basename(os.path.dirname(p)), need))
    ok('class="hub-hero' not in h and 'id="hub-rooms-balance"' not in h and 'class="rb-chips"' not in h, '%s: open room drops the hub-only hero, Popular rooms and chips' % os.path.basename(os.path.dirname(p)))
# the Popular rooms home section: two equal tracks, one column under 700px, chips phone only, 44px chips, accent-ink focus
hubcss = open(os.path.join(ROOT, 'hub', 'site', 'hub.css'), encoding='utf-8').read()
ok(re.search(r'\.rb-grid \{[^}]*grid-template-columns: 1fr 1fr', hubcss) is not None, 'hub.css: Popular rooms tracks are two equal columns')
ok(re.search(r'\n\.rb-chips \{ display: none; \}\n@media \(max-width: 700px\) \{\n  \.rb-chips \{ display: block', hubcss) is not None, 'hub.css: topic chips are hidden by default and shown only at 700px and below (phone only)')
ok(re.search(r'\.rb-chip \{[^}]*min-height: 44px', hubcss) is not None, 'hub.css: chips are 44px tall')
ok(re.search(r'\.rb-link:focus-visible[^{]*\{[^}]*var\(--accent-ink\)', hubcss) is not None, 'hub.css: Popular rooms focus ring uses --accent-ink (4.6:1), not --focus (3.0:1)')
# 1200px hero fix: the featured name never breaks mid word and shrinks with the viewport; 1000-1239px stacks Also featured
ok(re.search(r'h1\.hub-hero-name\.hub-hero-name \{[^}]*overflow-wrap: normal', hubcss) is not None and 'clamp(32px, 3.2vw, 52px)' not in hubcss and '[data-long] { font-size: min(72px, 16.5cqi); }' in hubcss,
   'hub.css: hero name keeps whole words; only long names scale to the card (Minerva B1: no blanket clamp)')
ok(re.search(r'@media \(min-width: 1000px\) and \(max-width: 1239px\)[^}]*\{[^}]*grid-template-columns: minmax\(0, 1fr\)', hubcss, re.S) is not None and 'max-width: 1149px' not in hubcss,
   'hub.css: 1000-1239px stacks Also featured under the hero card (Minerva rr2: short names clipped 1150-1235)')

print('\n%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
