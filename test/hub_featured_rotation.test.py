#!/usr/bin/env python3
"""Featured room rotation on the hub home (2026-11-15), static and simulated checks.

Covers: config.json home.featured_rotation (explicit alphabetical allowlist of live public rooms, epoch, pin null by
default, the "Featured today" label), every date in full cycles simulated in Python and in node against the shipped
hub.js pick (hourly instants across both 2026-11-01 and 2027-03-14 US Mountain Time DST changes, switching at local
midnight), every allowlisted room appearing once per cycle, no paused, held, 21+, or Agent Room ever appearing, Also
featured being the next two rooms, the pin overriding the date, the built cards (one per room, one shown, type cards
for rooms without photos, white text at AA or better on both gradient stops, no #1D9BF0, no dashes, no inline script),
and the photo carousel only under the exact featured room. Python stdlib plus node."""
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'hub', 'src'))
import build_highlights as B  # noqa: E402

fails = []
DASH = re.compile('[\u2013\u2014]')
NEVER = {'airlineschat', 'amachat', 'atmchat', 'behindtheblackwall', 'boyfriendchat', 'boozechat', 'agentroom', 'grokchat'}


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def read(*p):
    with open(os.path.join(ROOT, *p), encoding='utf-8') as f:
        return f.read()


cfg_home = json.loads(read('hub', 'src', 'config.json'))['home']
fr = cfg_home.get('featured_rotation') or {}
allow = fr.get('rooms') or []
src = {r['room']: r for r in json.loads(read('hub', 'src', 'rooms.json'))['rooms']}

# ---- config ----
ok(len(allow) >= 3 and allow == sorted(allow) and len(set(allow)) == len(allow), 'allowlist is explicit, unique, alphabetical (%d rooms)' % len(allow))
ok(not (set(allow) & NEVER) and not any('grok' in r or 'agent' in r for r in allow), 'allowlist has no paused, held, 21+, or Agent Room entry')
ok(all(src.get(r, {}).get('status') == 'live' and src[r].get('highlights') is True and not src[r].get('hold') for r in allow),
   'every allowlisted room is live, public, and unheld in hub/src/rooms.json')
PIN = fr.get('pin', 'missing')
ok(PIN is None, 'pin is present and null (the Sunday rule replaces a one-time pin)')
WD = fr.get('weekday_featured')
ok(WD == {}, 'weekday_featured is empty: the Sunday pin for popechat is removed (2026-12-28) so all 14 rooms share one even round robin')
ok('weekday_featured' in cfg_home.get('_doc', '') and 'Sunday pin for popechat is removed' in cfg_home.get('_doc', ''), 'config _doc explains that the Sunday pin is removed')
ok(fr.get('timezone') == 'US/Mountain' and re.match(r'^[0-9]{4}-[0-9]{2}-[0-9]{2}$', fr.get('epoch', '')) is not None, 'epoch is a date, timezone is US/Mountain')
ok(fr.get('label') == 'A {{brand.name}} room · Featured today', 'label is "A {brand} room · Featured today"')
ok(not DASH.search(json.dumps(fr, ensure_ascii=False)) and not DASH.search(cfg_home.get('_doc', '')), 'no em or en dash in the rotation config or its doc')
ok('kill switch' in cfg_home.get('_doc', '') and 'featured_rotation' in cfg_home.get('_doc', ''), 'config _doc explains the rotation and the kill-switch limit')

# The pick never needs a tz database (build_highlights.mountain_date is the US rule; hub.js uses Intl, then the same
# rule). When a zone database is available (system, or the tzdata package that ci.yml installs), cross-check the rule.
try:
    from zoneinfo import ZoneInfo
    _mt = ZoneInfo('US/Mountain')
except Exception:
    _mt = None
if _mt is not None:
    _t, _bad = datetime(2026, 1, 1, tzinfo=timezone.utc), 0
    while _t < datetime(2029, 1, 1, tzinfo=timezone.utc):
        _bad += B.mountain_date(_t) != _t.astimezone(_mt).date()
        _t += timedelta(minutes=30)
    ok(_bad == 0, 'US Mountain rule = zoneinfo US/Mountain at every half hour, 2026 to 2028 (%d mismatches)' % _bad)
else:
    print('skip zoneinfo US/Mountain cross-check (no zone database; the pick does not need one)')

rot = B.feat_rooms()
order = [c['room'] for c in rot['rooms']]
ok(order == allow and not rot['skipped'], 'every allowlisted room is in hub/src/data/rooms.json, so the rotation is the whole allowlist')
N = len(order)
epoch = date.fromisoformat(fr['epoch'])

# ---- Python pick over full cycles ----
def py_pick(d, pin=None, weekday=WD):
    return B.feat_pick(order, fr['epoch'], d.isoformat(), pin, weekday)


for start in (epoch, date(2026, 10, 20), date(2027, 3, 1)):
    days = [start + timedelta(days=k) for k in range(N * 7 // 6 + 7)]
    rr = [py_pick(start + timedelta(days=k))[0] for k in range(N)]
    ok(sorted(rr) == order, 'one full round-robin cycle of %d consecutive days from %s shows every allowlisted room exactly once' % (N, start))
    ok(sorted(py_pick(start + timedelta(days=k), weekday={})[0] for k in range(N)) == order, 'with no weekday rule, %d consecutive days from %s show every room once' % (N, start))
sundays = [epoch + timedelta(days=k) for k in range(-7, 7 * N + 7) if (epoch + timedelta(days=k)).weekday() == 6]
ok(len(sundays) >= N and len({py_pick(d)[0] for d in sundays}) > 1, 'Sundays are not pinned to popechat (%d Sundays, %d different rooms)' % (len(sundays), len({py_pick(d)[0] for d in sundays})))
ok(all(py_pick(d)[0] != py_pick(d + timedelta(days=1))[0] for d in sundays), 'no Sunday is followed by the same room on Monday (no back-to-back repeats)')
ok(py_pick(date(2026, 11, 16))[0] == '27chat' == order[0], 'Monday 2026-11-16 (the epoch) is still 27chat')
ok(py_pick(date(2026, 11, 15))[0] == order[-1], 'Sunday 2026-11-15, the day before the epoch, wraps to the last room')
ok(py_pick(date(2026, 11, 14))[0] == order[-2], 'the Saturday before the epoch is the second-to-last room')
seq = [py_pick(epoch + timedelta(days=k))[0] for k in range(364)]
ok(all(seq.count(r) == 26 for r in order), 'over 364 days every room is featured exactly 26 times')
ok(all(seq[k] != seq[k + 1] for k in range(len(seq) - 1)), 'no room is featured on two consecutive days')
ok(all(py_pick(d, 'gaichat')[0] == 'gaichat' for d in sundays), 'pin still overrides the date (gaichat on every Sunday when pinned)')
good_also = True
for k in range(-N, 3 * N):
    room, also = py_pick(epoch + timedelta(days=k))
    i = order.index(room)
    good_also &= also == [order[(i + 1) % N], order[(i + 2) % N]] and room not in also and not (set(also) | {room}) & NEVER
ok(good_also, 'Also featured is always the next two rooms in order, never the featured room, never an excluded room')
ok(all(py_pick(epoch + timedelta(days=k), 'gaichat')[0] == 'gaichat' for k in range(2 * N)), 'pin overrides the date (gaichat every day)')
gi = order.index('gaichat') if 'gaichat' in order else 0
ok(py_pick(epoch, 'gaichat')[1] == [order[(gi + 1) % N], order[(gi + 2) % N]], 'pinned: Also featured is the next two after the pin')
ok(py_pick(epoch, 'boyfriendchat')[0] == order[0], 'a pin that is not on the allowlist is ignored')

# ---- the shipped hub.js pick, run in node, hourly across both DST changes ----
js = read('hub', 'site', 'hub.js')
blk = B.FEAT_START and js[js.find('/* featured-rotation:start'):js.find('/* featured-rotation:end */')]
ok(len(blk) > 400 and 'Math.random' not in blk and 'setInterval' not in blk and 'setTimeout' not in blk, 'hub.js carries the pick block, with no randomness and no timer')
instants = []
for a, b in ((datetime(2026, 10, 25, tzinfo=timezone.utc), datetime(2026, 11, 12, tzinfo=timezone.utc)),
             (datetime(2027, 3, 8, tzinfo=timezone.utc), datetime(2027, 3, 24, tzinfo=timezone.utc))):
    t = a
    while t < b:
        instants.append(t)
        t += timedelta(minutes=30)
# both sides of local midnight on DST days and plain days (MDT midnight = 06:00Z, MST midnight = 07:00Z)
for s in ('2026-10-31T05:59:59Z', '2026-10-31T06:00:00Z', '2026-11-01T05:59:59Z', '2026-11-01T06:00:00Z', '2026-11-02T06:59:59Z',
          '2026-11-02T07:00:00Z', '2027-03-14T06:59:59Z', '2027-03-14T07:00:00Z', '2027-03-15T05:59:59Z', '2027-03-15T06:00:00Z'):
    instants.append(datetime.fromisoformat(s.replace('Z', '+00:00')))
harness = blk + '\n' + (
    'var order = %s, epoch = %s, ts = %s, wd = %s, pins = [null, "gaichat"], out = [];\n'
    'for (var p = 0; p < pins.length; p++) for (var k = 0; k < ts.length; k++) { var r = featPick(order, epoch, new Date(ts[k]), "US/Mountain", pins[p], wd); out.push(r.room + "|" + r.also.join(",")); }\n'
    'process.stdout.write(JSON.stringify(out));\n') % (json.dumps(order), json.dumps(fr['epoch']), json.dumps([int(t.timestamp() * 1000) for t in instants]), json.dumps(WD))
try:
    res = subprocess.run(['node', '-e', harness], capture_output=True, text=True, timeout=60)
    got = json.loads(res.stdout) if res.returncode == 0 else None
except FileNotFoundError:
    got = None
ok(got is not None, 'node runs the shipped pick block (%s)' % ('' if got is not None else res.stderr[:200]))
if got is not None:
    want = []
    for pin in (None, 'gaichat'):
        for t in instants:
            room, also = py_pick(B.mountain_date(t), pin)
            want.append(room + '|' + ','.join(also))
    bad = [(instants[k % len(instants)].isoformat(), got[k], want[k]) for k in range(len(want)) if got[k] != want[k]]
    ok(not bad, 'hub.js pick = Python pick by Mountain Time calendar date at %d instants, both DST changes, pin on and off %s' % (len(want), bad[:3]))
    fb = subprocess.run(['node', '-e', blk + '\nvar ts=%s,r=[];for(var k=0;k<ts.length;k++){r.push(featYmd(new Date(ts[k]),"No/SuchZone").join("-"));}process.stdout.write(JSON.stringify(r));'
                        % json.dumps([int(t.timestamp() * 1000) for t in instants])], capture_output=True, text=True)
    fbw = ['%d-%d-%d' % (d.year, d.month, d.day) for d in (B.mountain_date(t) for t in instants)]
    ok(fb.returncode == 0 and json.loads(fb.stdout) == fbw, 'hub.js fallback without an Intl time zone uses the US Mountain rule and matches at every instant')
    ok(all(g.split('|')[0] in order and not set(g.replace('|', ',').split(',')) & NEVER for g in got), 'node never picks an excluded room')
    mid = [got[len(instants) - 10 + k].split('|')[0] for k in range(10)]
    ok(mid[0] != mid[1] and mid[2] != mid[3] and mid[4] != mid[5] and mid[6] != mid[7] and mid[8] != mid[9],
       'the card changes exactly at midnight US Mountain Time, in MDT and MST and on both DST days')

# ---- built page ----
home = read('hub', 'site', 'index.html')
sec = home[home.find('<!-- featured-rotation:start'):home.find('<!-- featured-rotation:end -->')]
ok(bool(sec) and 'data-feat-order="%s"' % ' '.join(order) in sec and 'data-feat-epoch="%s"' % fr['epoch'] in sec
   and 'data-feat-tz="US/Mountain"' in sec and 'data-feat-pin=""' in sec and 'data-feat-weekday=""' in sec,
   'built hero carries the order, epoch, timezone, empty pin, and no weekday rule')
cards = re.findall(r'<div class="hub-feat( is-type)?( is-photos)?" data-feat="([a-z0-9-]+)"( style="--feat-a:(#[0-9a-f]{6});--feat-b:(#[0-9a-f]{6})")?( hidden)?>', sec)
sets = re.findall(r'<div class="hub-also-set" data-feat="([a-z0-9-]+)"( hidden)?>(.*?)</div></div>(?=\s*<div class="hub-also-set|\s*</div>)', sec, re.S)
# groups: is-type, is-photos, room, style, a, b, hidden
ok([c[2] for c in cards] == order, 'one hero card per allowlisted room, in order')
shown = [c[2] for c in cards if not c[6]]
dflt = re.search(r'data-feat-default="([a-z0-9-]+)"', sec)
ok(len(shown) == 1 and dflt is not None and shown[0] == dflt.group(1), 'exactly one card is shown without JavaScript: the build date default (%s)' % shown)
if got is not None:
    sun_ms = [int(datetime(d.year, d.month, d.day, 19, tzinfo=timezone.utc).timestamp() * 1000) for d in sundays]
    hp = subprocess.run(['node', '-e', blk + '\nvar o=%s,ts=%s,r=[];for(var k=0;k<ts.length;k++){r.push(featPick(o,%s,new Date(ts[k]),"US/Mountain",null,%s).room+"/"+featPick(o,%s,new Date(ts[k]),"US/Mountain","gaichat",%s).room);}process.stdout.write(JSON.stringify(r));'
                        % (json.dumps(order), json.dumps(sun_ms), json.dumps(fr['epoch']), json.dumps(WD), json.dumps(fr['epoch']), json.dumps(WD))], capture_output=True, text=True)
    pairs = json.loads(hp.stdout) if hp.returncode == 0 else []
    ok(hp.returncode == 0 and all(a != b for a, b in (x.split('/') for x in pairs)) and all(b == 'gaichat' for a, b in (x.split('/') for x in pairs))
       and len({a for a, b in (x.split('/') for x in pairs)}) > 1,
       'hub.js: Sundays are not pinned to popechat, and a pin still overrides the date')
    mon = subprocess.run(['node', '-e', blk + '\nprocess.stdout.write(featPick(%s,%s,new Date(Date.UTC(2026,10,16,19)),"US/Mountain",null,%s).room+" "+featPick(%s,%s,new Date(Date.UTC(2026,10,15,19)),"US/Mountain",null,%s).room);'
                         % (json.dumps(order), json.dumps(fr['epoch']), json.dumps(WD), json.dumps(order), json.dumps(fr['epoch']), json.dumps(WD))], capture_output=True, text=True)
    ok(mon.stdout == '27chat ' + order[-1], 'hub.js: Monday 2026-11-16 is 27chat and Sunday 2026-11-15 is the last room (%r)' % mon.stdout)
ok([s[0] for s in sets] == order and [s[0] for s in sets if not s[1]] == shown, 'one Also featured set per room; the default set matches the default card')
for s in sets:
    names = re.findall(r'class="hub-also-name">([^<]+)<', s[2])
    i = order.index(s[0])
    ok(names == [order[(i + 1) % N], order[(i + 2) % N]], 'Also featured under %s is the next two rooms %s' % (s[0], names))
if dflt:
    bd = next(epoch + timedelta(days=k) for k in range(-7, 7 * N) if py_pick(epoch + timedelta(days=k))[0] == dflt.group(1))
    ok(B.feat_block(rot, bd.isoformat()) in read('hub', 'src', 'templates', 'index.html'),
       'templates/index.html block is exactly what build_highlights.py --featured writes')
for c in cards:
    ok(bool(c[0]) and bool(c[1]) and bool(src[c[2]].get('featCard')),
       '%s: full-bleed photo card (is-type is-photos) with a featCard' % c[2])
    if c[0]:
        a, b = c[4], c[5]
        ok(B.contrast(a, '#ffffff') >= 4.5 and B.contrast(b, '#ffffff') >= 4.5 and B.contrast(a, '#ffffff') >= 7.0,
           '%s: white text passes AA on both stops (%.1f:1, %.1f:1), same in light and dark' % (c[2], B.contrast(a, '#ffffff'), B.contrast(b, '#ffffff')))
ok(B.contrast('#0f1419', '#ffffff') >= 7.0, 'type card Open button: #0f1419 on #fff')
ok(len(re.findall(r'<p class="hub-feat-brief">', sec)) == sum(1 for c in cards if c[0]), 'every type card has one Room Brief line')
ok(sec.count('A SubX room · Featured today') == N and 'room · featured<' not in sec, 'every card is labeled "A SubX room · Featured today"')
ok('1d9bf0' not in sec.lower() and not DASH.search(sec), 'no #1D9BF0 and no em or en dash in the hero cards')
ok(not re.search(r'<script\b', sec), 'no inline script (strict CSP)')
FEAT_ROOMS = sorted(r for r in order if src[r].get('featCard'))
ok([c[2] for c in cards if c[1]] == sorted(FEAT_ROOMS, key=order.index), 'every type card with a featCard includes its still in the markup (the 12 type-card rooms)')
ok(len(FEAT_ROOMS) == 14 and FEAT_ROOMS == sorted(order) and not [r for r in order if not src[r].get('featCard')],
   'no flat color card is left: all %d rotation rooms, including gpchat and popechat, have a featCard' % len(order))
ok(not any(('data-feat="%s"' % r) in sec or ('>%s<' % r) in sec for r in NEVER), 'no excluded room is anywhere in the hero')
ok('id="hub-hero" hidden' not in home and 'class="hero-primary"' in sec and 'id="hub-also-list"' in sec, 'hero is in the page at load (no wait for a fetch)')

# ---- carousel only under the exact featured room ----
for p in (('hub', 'src', 'templates', 'hub.js'), ('hub', 'site', 'hub.js')):
    j = read(*p)
    ok("if (hero && hero.room !== heroId) hero = null;" in j and "if (featPicked && featPicked.room) return featPicked.room;" in j,
       '/'.join(p) + ': photos and highlights follow the shown card only (no fallback room)')
ok(sorted(r for r in order if src[r].get('heroImages')) == ['gpchat', 'popechat'], 'gpchat and popechat still carry heroImages data, but their featured cards are featCard stills')
for p in (('hub', 'src', 'templates', 'hub.js'), ('hub', 'site', 'hub.js')):
    j = read(*p)
    ok("shownCard.classList.contains('is-photos')" in j, '/'.join(p) + ': the heroImages carousel stays off when the shown card is a full-bleed featCard')

# ---- featCard stills: every type-card room has a verified CC0 or US Gov PD photo (2026-12-02); not heroImages ----
import hashlib
import struct

PACK_MD5 = {  # Minerva CDO pack 2026-12-02 (MD5SUMS.txt), plus the 808chat NPS photo from alternates/
    # 2026-12-29: 415chat, samochat and ciachat are re-crops of the same Commons originals (Minerva CDO), so their MD5s are the new crops.
    '27chat': '4e74de7407583fe606ec308f33d85dbb', '311chat': 'fc8975927c57bc680ef37d3094491078',
    '415chat': '87ea7a3a310beceaa5cff7910267a88a', '808chat': 'e6dc9e1418776dbe4812c3bcadd9f0a9',
    'bartchat': '6073db8e91e9d1149e2bcc93da5e5eed', 'buffetchat': '9484ae1d2f924831a8020c2dfc0d419f',
    'buffettchat': 'a5dc10fc9b65195ca65b815d3053678a', 'ciachat': 'c9d717f99b2de27e36b7799f20eb89d6',
    'cobrachat': '1bf3b9a3321619417c37598042526406', 'gaichat': 'c7738e3aa13cf56c4590f06ee56d5e70',
    'recruitchat': '1c59ad60dfc6621e382eac94ae8d847f', 'samochat': '6ab0b3131ac38f69fecad2a02a12fda9',
}


def jpeg_size(path):
    """(width, height, progressive) from the first SOF marker; stdlib only."""
    with open(path, 'rb') as f:
        b = f.read()
    if b[:2] != b'\xff\xd8':
        return None
    i = 2
    while i + 4 <= len(b):
        if b[i] != 0xFF:
            i += 1
            continue
        mk = b[i + 1]
        if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7 or mk == 0xFF:
            i += 1 if mk == 0xFF else 2
            continue
        ln = struct.unpack('>H', b[i + 2:i + 4])[0]
        if mk in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack('>HH', b[i + 5:i + 9])
            return w, h, mk == 0xC2
        i += 2 + ln
    return None


credits_src = read('hub', 'src', 'templates', 'credits.html')
credits_out = read('hub', 'site', 'credits.html')
vendor = {e['to'] for e in json.loads(read('hub', 'src', 'config.json'))['vendor']}
ok(sorted(PACK_MD5) == sorted(r for r in FEAT_ROOMS if r not in ('gpchat', 'popechat')), 'the original featCard rooms are exactly the 12 rooms in the verified pack')
ok(set(FEAT_ROOMS) - set(PACK_MD5) == {'gpchat', 'popechat'}, 'gpchat and popechat are the two featCard rooms added on 2026-12-28')
for r in FEAT_ROOMS:
    f = src[r]['featCard']
    path = os.path.join(ROOT, 'hub', 'site', f['src'].lstrip('/'))
    if r in PACK_MD5:
        ok(os.path.isfile(path) and hashlib.md5(open(path, 'rb').read()).hexdigest() == PACK_MD5[r],
           '%s: %s exists under hub/site/ and its MD5 matches the verified pack' % (r, f['src']))
    else:
        want = 'CC BY-SA 2.0' if r == 'gpchat' else 'CC0 1.0'  # gpchat: gp01 Mark McArdle, Minerva CDO 2026-12-29
        ok(os.path.isfile(path) and f['license'] == want and f['src'].startswith('/assets/feat/%s/' % r),
           '%s: added featCard is a self-hosted %s still under assets/feat/%s/' % (r, want, r))
    sz = jpeg_size(path) if os.path.isfile(path) else None
    ok(sz == (1200, 675, True) and (f['w'], f['h']) == (1200, 675), '%s: 1200x675 progressive JPEG, featCard w and h agree (%s)' % (r, sz))
    ok(f['src'].lstrip('/') in vendor, '%s: featCard src is in config.json vendor (copy list)' % r)
    if r == 'gpchat':
        ok(f['id'] == 'gp01-canada-2010-race-start' and f['license'] == 'CC BY-SA 2.0'
           and f['licenseUrl'] == 'https://creativecommons.org/licenses/by-sa/2.0/' and f.get('creditShort') == 'Mark McArdle'
           and f['sourceUrl'] == 'https://commons.wikimedia.org/wiki/File:2010_Canadian_GP_race_start.jpg',
           'gpchat: featCard is gp01, Mark McArdle, CC BY-SA 2.0, the one licensed exception (Minerva CDO 2026-12-29)')
    else:
        ok(f['license'] in ('CC0 1.0', 'Public Domain (US Gov)') and re.search(r'by-sa|by/|BY', f['licenseUrl'] + f['license']) is None,
           '%s: featCard license is CC0 1.0 or Public Domain (US Gov), never a BY or BY-SA license (%s)' % (r, f['license']))
    ok(f['creditsHref'] == '/credits.html#' + f['id'] and f['src'].split('/')[-1].startswith(f['id']),
       '%s: creditsHref and file name follow the featCard id %s' % (r, f['id']))
    ok(('<article id="%s">' % f['id']) in credits_src and ('<article id="%s">' % f['id']) in credits_out
       and f['sourceUrl'].replace('&', '&amp;') in credits_out and f['licenseUrl'] in credits_out,
       '%s: credits.html has its article with the Commons file link and the license link' % r)
    ok(not DASH.search(json.dumps(f, ensure_ascii=False)), '%s: no em or en dash in the featCard' % r)
    m = re.search(r'<div class="hub-feat is-type is-photos" data-feat="%s".*?</div>\s*</div>' % r, sec, re.S)
    ok(m is not None and ('src="%s"' % f['src']) in m.group(0) and f['sourceUrl'] in m.group(0) and f['licenseUrl'] in m.group(0)
       and ('/credits.html#' + f['id']) in m.group(0) and '<div class="feat-scrim">' in m.group(0) and '<div class="feat-foot">' in m.group(0)
       and 'Open %s' % r in m.group(0) and 'A SubX room \u00b7 Featured today' in m.group(0),
       '%s: card has still, scrim, foot, credit capsule (Commons file, license, credits page) and the Open button' % r)
    ok(m is not None and not re.search(r'conquer|bucket list|official|sponsored|\$', m.group(0), re.I), '%s: card has no paid, official, or bucket-list copy' % r)
ok(not (set(os.listdir(os.path.join(ROOT, 'hub', 'site', 'assets', 'feat', '808chat'))) - {'808-01-haleakala-crater-nps-1200.jpg'}),
   '808chat: the CC BY-SA 4.0 hi02 Haleakala dawn photo is gone from hub/site; only the NPS public domain photo remains')
f808 = src['808chat']['featCard']
ok(f808['src'] == '/assets/feat/808chat/808-01-haleakala-crater-nps-1200.jpg' and f808['credit'].startswith('National Park Service')
   and 'Haleakal\u0101' in f808['alt'] and 'Haleakala' not in f808['alt'].replace('Haleakal\u0101', ''),
   '808chat featCard is the NPS public domain crater photo and its alt spells Haleakal\u0101 with the kahak\u014d')
gp_article = re.search(r'<article id="gp01-canada-2010-race-start">.*?</article>', credits_out, re.S)
credits_wo_gp = credits_out.replace(gp_article.group(0), '') if gp_article else credits_out
ok('ImagePerson' not in credits_out and 'Adaptation licensed' not in credits_out and 'by-sa' not in credits_wo_gp
   and gp_article is not None and 'Mark McArdle' in gp_article.group(0) and 'by-sa/2.0' in gp_article.group(0),
   'credits.html credits no CC BY-SA adaptation except the gpchat gp01 article (Mark McArdle, CC BY-SA 2.0)')
ok([r for r in json.loads(read('hub', 'src', 'data', 'rooms.json'))['rooms'] if r['room'] == '808chat'][0]['accent'] == '#d45d6c',
   '808chat room accent is unchanged at #d45d6c')
idx_t = read('hub', 'src', 'templates', 'index.html')
ok('.hub-feat.is-type.is-photos {' in idx_t and 'data-feat="808chat"' not in idx_t.split('/* Rotating hero photo')[0].split('Featured photo card for every')[-1],
   'index template: the is-photos rules are generic (.hub-feat.is-type.is-photos), no room is named in them')
SCRIM = ('linear-gradient(180deg,\n      rgba(15,20,25,.04) 0%,\n      rgba(15,20,25,.02) 40%,\n      rgba(15,20,25,.18) 70%,\n      rgba(15,20,25,.28) 100%)')
FOOT = ('linear-gradient(180deg,\n      rgba(15,20,25,0) 0%,\n      rgba(15,20,25,.72) 20%,\n      rgba(15,20,25,.88) 50%,\n      rgba(15,20,25,.95) 100%)')
ok(SCRIM in idx_t and FOOT in idx_t and 'top: -64px;' in idx_t and 'background: #0f1419;' in idx_t.split('.hub-feat.is-type.is-photos {')[1].split('}')[0],
   'index template: one neutral dark scrim (#0f1419 family), 64px foot, solid #0f1419 fallback')
ok(not re.search(r'rgba\((26,107,120|11,61,74|8,46,56|5,32,40)', idx_t) and '#0b3d4a' not in idx_t, 'index template: the old teal 808chat scrim colors are gone')
ok('.hub-feat.is-photos .feat-credit a:focus-visible { outline: 2px solid #fff;' in idx_t and '.hub-feat-open:focus-visible { outline: 2px solid #fff;' in idx_t
   and 'background: #fff; color: #0f1419; border-color: #fff;' in idx_t, 'index template: white Open pill and visible focus rings are kept')

# ---- hard gate: no rotation room can lack a verified hero photo (build_highlights.feat_photo_gate / feat_rooms) ----
import copy
import tempfile

cfg_full = json.loads(read('hub', 'src', 'config.json'))
try:
    B.feat_rooms(cfg_full['home'])
    ok(True, 'gate: the shipped rotation passes feat_rooms()')
except ValueError as e:
    ok(False, 'gate: the shipped rotation passes feat_rooms() (%s)' % e)
copies = {e['to'] for e in cfg_full['vendor']}
okcard = copy.deepcopy(src['27chat'])
ok(B.feat_photo_gate('27chat', okcard, copies) == [], 'gate: a room with a good featCard file, copy entry, and license passes')
ok(B.feat_photo_gate('x', {'room': 'x'}, copies) != [] and 'no heroImages and no featCard' in B.feat_photo_gate('x', {'room': 'x'}, copies)[0],
   'gate: a room with neither heroImages nor featCard fails (flat color card)')
ok(B.feat_photo_gate('x', {'heroImages': {'items': [{}]}}, copies) == [], 'gate: a room with heroImages (gpchat, popechat path) passes')
bad = copy.deepcopy(okcard)
bad['featCard']['src'] = '/assets/feat/27chat/missing-1200.jpg'
g = B.feat_photo_gate('27chat', bad, copies)
ok(any('not a file under hub/site/' in m for m in g) and any('not listed in config.json vendor' in m for m in g),
   'gate: a featCard whose file does not exist, and is not in vendor, fails twice')
unl = copy.deepcopy(okcard)
ok(any('not listed in config.json vendor' in m for m in B.feat_photo_gate('27chat', unl, copies - {unl['featCard']['src'].lstrip('/')})),
   'gate: a real file that is not in config.json vendor fails')
sa = copy.deepcopy(okcard)
sa['featCard']['license'] = 'CC BY-SA 4.0'
ok(any('license' in m for m in B.feat_photo_gate('27chat', sa, copies)), 'gate: a CC BY-SA featCard fails')
# feat_rooms end to end: drop one room's photo, then add a ghost file, in a temp rooms.json (the real files stay untouched)
real_load = json.load
def feat_rooms_with(mutate):
    rooms = json.loads(read('hub', 'src', 'rooms.json'))
    mutate(rooms)
    orig_open, orig_json_load = B.open if hasattr(B, 'open') else open, B.json.load
    def fake_load(fh):
        name = getattr(fh, 'name', '')
        if name.endswith(os.path.join('hub', 'src', 'rooms.json')):
            return rooms
        return real_load(fh)
    B.json.load = fake_load
    try:
        B.feat_rooms(copy.deepcopy(cfg_full['home']))
        return None
    except ValueError as e:
        return str(e)
    finally:
        B.json.load = orig_json_load
def drop_photo(rooms):
    for r in rooms['rooms']:
        if r['room'] == 'ciachat':
            r.pop('featCard', None)
def ghost_file(rooms):
    for r in rooms['rooms']:
        if r['room'] == 'samochat':
            r['featCard']['src'] = '/assets/feat/samochat/ghost-1200.jpg'
err1, err2 = feat_rooms_with(drop_photo), feat_rooms_with(ghost_file)
ok(err1 is not None and 'ciachat: no heroImages and no featCard' in err1, 'feat_rooms(): the build fails when ciachat loses its photo (%s)' % (err1 or '')[:90])
ok(err2 is not None and 'samochat: featCard src /assets/feat/samochat/ghost-1200.jpg is not a file under hub/site/' in err2
   and 'is not listed in config.json vendor' in err2, 'feat_rooms(): the build fails when samochat points at a file that does not exist')
ok(feat_rooms_with(lambda rooms: None) is None, 'feat_rooms(): an unchanged rooms.json still builds (the patch hook does not leak)')
with tempfile.TemporaryDirectory() as td:
    tmp_idx = os.path.join(td, 'index.html')
    with open(tmp_idx, 'w', encoding='utf-8') as fh:
        fh.write(idx_t)
    rc = B.write_featured('2026-12-02', path=tmp_idx)
    ok(rc == 0 and read('hub', 'src', 'templates', 'index.html') == idx_t, 'gate: write_featured() succeeds on a temp copy of the template and the real template is untouched')
core = js[js.find('/* hx-core:start'):js.find('/* hx-core:end */')]
pub = {r['room']: r for r in json.loads(read('hub', 'site', 'rooms.json'))['rooms']}
hv = subprocess.run(['node', '-e', core + '\nvar v=hxValidate(%s);process.stdout.write(JSON.stringify([v.items.map(function(i){return "Photo: "+i.credit+" \\u00b7 "+i.license;}), v.refused.length]));'
                     % json.dumps(pub['popechat']['heroImages'])], capture_output=True, text=True)
hvo = json.loads(hv.stdout) if hv.returncode == 0 else None
ok(hvo == [['Photo: Jebulon \u00b7 CC0', 'Photo: Alvesgaspar \u00b7 CC BY-SA 4.0', 'Photo: David Iliff \u00b7 CC BY-SA 3.0'], 0],
   'hub.js accepts all 3 popechat photos and their credit lines read "Photo: {credit} \u00b7 {license}" (%s %s)' % (hvo, hv.stderr[:200]))

# ---- adapted-photo note on the credit line (2026-11-15): the two BY-SA photos are crops ----
pc_items = pub['popechat']['heroImages']['items']
lines = ['Photo: %s \u00b7 %s%s' % (it['credit'], it['license'], (' \u00b7 ' + it['modified']) if it.get('modified') else '') for it in pc_items]
ok(lines == ['Photo: Jebulon \u00b7 CC0', 'Photo: Alvesgaspar \u00b7 CC BY-SA 4.0 \u00b7 cropped', 'Photo: David Iliff \u00b7 CC BY-SA 3.0 \u00b7 cropped'],
   'credit lines: both CC BY-SA photos end in "cropped", Jebulon CC0 has no suffix (%s)' % lines)
ok([it['licenseUrl'] for it in pc_items] == ['https://creativecommons.org/publicdomain/zero/1.0/', 'https://creativecommons.org/licenses/by-sa/4.0/', 'https://creativecommons.org/licenses/by-sa/3.0/']
   and all(it['sourceUrl'].startswith('https://commons.wikimedia.org/wiki/File:') for it in pc_items), 'popechat license links go to each deed; credits link to the Commons file page')
for p in (('hub', 'src', 'templates', 'hub.js'), ('hub', 'site', 'hub.js')):
    j = read(*p)
    fnm = j[j.find('function hxModified('):j.find('function hxModified(') + 1200]
    ok("hxModified(fig, room.heroImages.items);" in j and "' \\u00b7 ' + m" in fnm and "'hx-mod'" in fnm and 'insertBefore(note, lic.nextSibling)' in fnm,
       '/'.join(p) + ': the "modified" note is drawn right after the license link, following the active slide')
ok(not re.search('\u00a9|all rights reserved', json.dumps(pub['popechat']['heroImages'], ensure_ascii=False), re.I), 'no copyright claim or all rights reserved on the popechat photos')
ok(not re.search(r'endors|official|approved by|holy see|on behalf of', ' '.join(it['alt'] for it in pc_items), re.I), 'popechat alt text names places only, no endorsement wording')

# ---- CI ----
ok('python3 test/hub_featured_rotation.test.py' in read('.github', 'workflows', 'ci.yml'), 'ci.yml runs this test')

print('\n%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
