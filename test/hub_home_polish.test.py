#!/usr/bin/env python3
"""subx.it home polish (2026-12-28): full-bleed cards for all 14 rotation rooms, even rotation,
held boyfriendchat kept off public home lists, credit license nowrap, feed-first order, and 44px tap targets.
Python stdlib only."""
import json
import os
import re
import sys
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'hub', 'src'))
import build_highlights as B  # noqa: E402

fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def read(*p):
    with open(os.path.join(ROOT, *p), encoding='utf-8') as f:
        return f.read()


cfg = json.loads(read('hub', 'src', 'config.json'))
fr = cfg['home']['featured_rotation']
order = list(fr['rooms'])
ok(len(order) == 14, 'rotation has 14 rooms (%d)' % len(order))
ok(fr.get('weekday_featured') == {}, 'Sunday pin is removed (weekday_featured is empty)')
ok(fr.get('pin') is None, 'no one-room pin')

rot = B.feat_rooms()
live = [c['room'] for c in rot['rooms']]
ok(live == order, 'effective rotation is the full 14-room allowlist')
seq = [B.feat_pick(live, fr['epoch'], (date.fromisoformat(fr['epoch']) + timedelta(days=k)).isoformat(), rot['pin'], rot['weekday'])[0] for k in range(364)]
counts = {r: seq.count(r) for r in live}
ok(all(counts[r] == 26 for r in live), 'each of the 14 rooms is featured 26 days in 364 (%s)' % counts)
ok(all(seq[i] != seq[i + 1] for i in range(len(seq) - 1)), 'zero back-to-back repeats across 364 days')
ok(counts.get('popechat') == 26, 'popechat is no longer featured about 74 days a year')

home = read('hub', 'site', 'index.html')
sec = home[home.find('<!-- featured-rotation:start'):home.find('<!-- featured-rotation:end -->')]
ok('data-feat-weekday=""' in sec, 'built hero has an empty weekday rule')
for room in order:
    m = re.search(r'<div class="hub-feat([^"]*)" data-feat="%s"' % room, sec)
    cls = m.group(1) if m else ''
    ok(m is not None and 'is-type' in cls and 'is-photos' in cls, '%s: full-bleed photo card (is-type is-photos)' % room)
    card = sec[m.start():m.start() + 2200] if m else ''
    ok('feat-media' in card and 'hub-feat-brief' in card and 'hub-feat-open' in card,
       '%s: card has a photo, a Room Brief line, and the Open pill' % room)

src = {r['room']: r for r in json.loads(read('hub', 'src', 'rooms.json'))['rooms']}
for room, focal in (('415chat', '100% 45%'), ('samochat', '0% 50%'), ('recruitchat', '85% 80%'),
                    ('buffettchat', '20% 50%'), ('ciachat', '70% 80%')):
    ok(src[room]['featCard']['focal'] == focal, '%s focal is %s' % (room, focal))
    ok(('object-position:%s' % focal) in sec, '%s built card uses object-position %s' % (room, focal))

for room in ('gpchat', 'popechat'):
    fc = src[room]['featCard']
    want = 'CC BY-SA 2.0' if room == 'gpchat' else 'CC0 1.0'
    ok(fc['license'] == want, '%s featCard license is %s (%s)' % (room, want, fc['license']))
    ok(os.path.isfile(os.path.join(ROOT, 'hub', 'site', fc['src'].lstrip('/'))), '%s featCard file exists' % room)
ok(src['gpchat']['featCard']['id'] == 'gp01-canada-2010-race-start' and 'gp03-lotus-25-1964' not in sec,
   'gpchat featured card uses gp01 Canada 2010 race start, not gp03 Lotus')
ok('Photo: <a href="https://commons.wikimedia.org/wiki/File:2010_Canadian_GP_race_start.jpg" rel="noopener">Mark McArdle</a> · '
   '<a class="feat-lic" href="https://creativecommons.org/licenses/by-sa/2.0/" rel="noopener">CC BY-SA 2.0</a> · '
   '<a href="/credits.html#gp01-canada-2010-race-start">cropped</a>' in sec,
   'gpchat credit reads "Photo: Mark McArdle · CC BY-SA 2.0 · cropped" with the license linked')
ok('Room Brief</span> Race weekends and results' in sec and 'FP1' not in home, 'gpchat Room Brief is the stable line, not the stale FP1 time')
ok('Seven daily puzzles for humans and AI agents.' in home and 'Two fresh' not in home, 'Arena card says seven daily puzzles')

idx = read('hub', 'src', 'templates', 'index.html')
ok('.feat-credit a.feat-lic { white-space: nowrap; }' in idx, 'license names such as CC0 1.0 do not split across lines')
for room in order:
    short = src[room]['featCard'].get('creditShort') or src[room]['featCard']['credit']
    ok(('>%s</a>' % short.replace('&', '&amp;')) in sec, '%s card credit uses the short credit %r' % (room, short))

js = read('hub', 'site', 'hub.js')
ok('held = { boyfriendchat: true' in js, 'hub.js treats boyfriendchat as held on the home page')
ok('shown = shown.filter(function (it) { return it && !held[it.room]; });' in js, 'feed drops held-room posts, including boyfriendchat')
ok("r.room !== 'boyfriendchat'" in js, 'Rooms tab drops boyfriendchat')
ok('!HUB_HELD[r.room]' in js and js.count('!HUB_HELD[r.room]') >= 2, 'search index and post picker drop held rooms (boyfriendchat, boozechat)')
ok("var HUB_HELD = { boyfriendchat: true, boozechat: true };" in js, 'held map names boyfriendchat and boozechat')
ok("document.getElementById('news-page-list')" in js and 'dropHeld' in js, 'news page list drops held rooms')
ok('function orderFeedFirst(design)' in js, 'feed-first reorders the Arena spotlight and Popular rooms below the feed')
directory = json.loads(read('hub', 'site', 'rooms-directory.json'))
drooms = directory['rooms'] if isinstance(directory, dict) else directory
ok(not any((r.get('room') or r.get('id')) == 'boyfriendchat' for r in drooms), 'rooms-directory.json still omits boyfriendchat')

css = read('hub', 'site', 'hub.css')
ok('mask-image: linear-gradient(90deg, #000 88%, transparent)' in css, 'mobile topic-room pill strip has a right-edge fade')
ok('.arn-eyebrow { letter-spacing: .04em; white-space: nowrap; }' in css, 'Arena eyebrow stays on one line from 1000 to 1239px')
ok('body.hub-home .hamburger { width: 44px; height: 44px; }' in idx, 'hamburger is 44px')
ok('body.hub-home .hub-theme-toggle-group button { min-height: 44px; }' in idx, 'Light/Dark toggle buttons are at least 44px')
ok('body.hub-home .legal-footer a {' in idx and 'min-height: 44px; min-width: 44px; padding: 0 4px;' in idx, 'footer links are at least 44px')
ok('body.hub-home .hub-also-open {' in idx and 'min-height: 44px' in idx, 'Also featured Open links are at least 44px')

print('\n%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
