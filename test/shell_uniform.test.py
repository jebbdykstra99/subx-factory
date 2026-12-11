#!/usr/bin/env python3
"""Shared Shell uniformity (Dec 11, 2026, Jebb's lists 1 and 2). Offline; reads repo files only.
- core modal Terms/Privacy links use the theme-aware --accent-ink (never raw --teal), in factory/ and the pinned shell
- rooms.json AA accent tokens: accentLight >= 4.5 on the light surfaces, accentDark >= 4.5 on the dark surfaces,
  accentOn on accentFill >= 4.5, raw accent (when set) >= 3 on white
- no room is left "blocked" from the restamp; every allowLoss entry is a function name
- hub topic rooms: the room-mode nav is Home/Following/Explore/Notifications/Chat/Profile/News, tabs For You/Following/
  Hot/New, Light/Dark toggle directly under the nav; every one-column topic page is now the three-column shell
  (sidebar + nav + toggle, tabs, Room Brief rail); light link ink and the GIF label clear AA."""
import glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def rd(*p):
    return open(os.path.join(ROOT, *p), encoding='utf-8').read()


def lum(h):
    h = h.lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def cr(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


LIGHT = ('#ffffff', '#f7f9f9')
DARK = ('#000000', '#0f0f12', '#16181c')

# 1. core modal link rule
MODAL = re.compile(r'html\[data-subx-shell\] \.conv-modal-check a,\s*html\[data-subx-shell\] \.conv-modal-note a \{\s*color: var\(--accent-ink\);\s*\}')
for f in ('factory/styles.css', 'shell/v1.2.12/styles.css'):
    ok(MODAL.search(rd(*f.split('/'))) is not None, '%s: modal Terms/Privacy links use var(--accent-ink)' % f)
ok(rd('factory', 'styles.css') == rd('shell', 'v1.2.12', 'styles.css'), 'factory/styles.css == shell/v1.2.12/styles.css')

# 2. rooms.json tokens
rooms = json.load(open(os.path.join(ROOT, 'rooms.json')))['rooms']
HEX = re.compile(r'#[0-9a-fA-F]{6}$')
for r in rooms:
    t = (r.get('sitePatch') or {}).get('theme') or {}
    if not t:
        continue
    n = r['room']
    for k, v in t.items():
        if k in ('accent', 'accent-dark', 'teal', 'accentLight', 'accentDark', 'accentFill', 'accentOn'):
            ok(bool(HEX.match(v)), '%s: theme.%s is a 6-digit hex (%s)' % (n, k, v))
    if 'accentLight' in t:
        m = min(cr(t['accentLight'], b) for b in LIGHT)
        ok(m >= 4.5, '%s: accentLight %s >= 4.5:1 on light surfaces (%.2f)' % (n, t['accentLight'], m))
    if 'accentDark' in t:
        m = min(cr(t['accentDark'], b) for b in DARK)
        ok(m >= 4.5, '%s: accentDark %s >= 4.5:1 on dark surfaces (%.2f)' % (n, t['accentDark'], m))
    if 'accentFill' in t and 'accentOn' in t:
        m = cr(t['accentFill'], t['accentOn'])
        ok(m >= 4.5, '%s: accentOn on accentFill >= 4.5:1 (%.2f)' % (n, m))
    if 'accent' in t:
        m = cr(t['accent'], '#ffffff')
        ok(m >= 3, '%s: raw accent %s >= 3:1 on white as UI (%.2f)' % (n, t['accent'], m))
for n in ('faachat', 'upsetchat'):
    t = [r for r in rooms if r['room'] == n][0]['sitePatch'].get('theme', {})
    ok(all(k in t for k in ('accent', 'accent-dark', 'teal', 'accentLight', 'accentDark', 'accentFill', 'accentOn')), '%s: full AA token set (ACCENTS.md)' % n)
ok(not [r['room'] for r in rooms if r.get('status') == 'blocked'], 'no room is blocked from the restamp')
for r in rooms:
    ok(all(re.fullmatch(r'[A-Za-z_$][\w$]*', f) for f in r.get('allowLoss', [])), '%s: allowLoss holds function names only' % r['room'])

# 3. hub
NAV = ['Home', 'Following', 'Explore', 'Notifications', 'Chat', 'Profile', 'News']
TABS = ['For You', 'Following', 'Hot', 'New']


def nav_labels(html):
    ul = re.search(r'<nav aria-label="Main navigation">\s*<ul>(.*?)</ul>', html, re.S)
    if not ul:
        return []
    return [re.sub(r'<[^>]+>|\s+', ' ', m).strip() for m in re.findall(r'<a [^>]*class="nav-social-link[^"]*"[^>]*>(.*?)</a>', ul.group(1), re.S)]


def tab_labels(html):
    m = re.search(r'<div class="thoughts-tabs[^"]*" role="tablist"[^>]*>(.*?)</div>', html, re.S)
    if not m:
        return []
    return [re.sub(r'<span class="tab-soon">Soon</span>', '', re.sub(r'\s+', ' ', b)).strip() for b in re.findall(r'<button[^>]*>(.*?)</button>', m.group(1), re.S)]


def toggle_under_nav(html):
    """The toggle follows the nav list (and the hub's More menu) before Post and the sign-in block."""
    i = html.find('<nav aria-label="Main navigation">')
    k = html.find('id="hub-theme-toggle"', i)
    seg = html[i:k]
    return i >= 0 and k > i and '</ul>' in seg and 'sidebar-post-wrap' not in seg and 'sidebar-auth' not in seg


site = os.path.join(ROOT, 'hub', 'site')
cfg = json.load(open(os.path.join(ROOT, 'hub', 'src', 'config.json')))
open_slugs = cfg['topics'].get('openSlugs') or []
pages = sorted(glob.glob(os.path.join(site, 't', '*', 'index.html')))
ok(len(pages) >= 70, 'hub/site/t: rendered topic pages (%d)' % len(pages))
bad_nav, bad_tabs, bad_tg, bad_brief = [], [], [], []
for p in pages:
    h = open(p, encoding='utf-8').read()
    slug = os.path.basename(os.path.dirname(p))
    labels = nav_labels(h)
    if labels[:7] != NAV and not (slug in open_slugs and labels[:1] == ['Home'] and labels[1:8] == NAV[1:]):
        bad_nav.append((slug, labels[:8]))
    if tab_labels(h)[:4] != TABS:
        bad_tabs.append((slug, tab_labels(h)))
    if not toggle_under_nav(h):
        bad_tg.append(slug)
    if not re.search(r'<aside class="right-panel" id="right-panel"', h) or 'Room Brief' not in h:
        bad_brief.append(slug)
ok(not bad_nav, 'every topic page: left nav Home/Following/Explore/Notifications/Chat/Profile/News (%s)' % bad_nav[:2])
ok(not bad_tabs, 'every topic page: tabs For You/Following/Hot/New (%s)' % bad_tabs[:2])
ok(not bad_tg, 'every topic page: Light/Dark toggle directly under the nav list (%s)' % bad_tg[:3])
ok(not bad_brief, 'every topic page: right rail with Room Brief (%s)' % bad_brief[:3])
stubs = [p for p in pages if os.path.basename(os.path.dirname(p)) not in open_slugs]
ok(all('<div class="topic-shell">' in open(p, encoding='utf-8').read() and '<aside class="sidebar" id="sidebar">' in open(p, encoding='utf-8').read()
       and '<main class="main" id="main">' in open(p, encoding='utf-8').read() for p in stubs), 'not-open topic pages use the three-column topic shell (%d)' % len(stubs))
home = open(os.path.join(site, 'index.html'), encoding='utf-8').read()
ok(toggle_under_nav(home), 'hub home: Light/Dark toggle directly under the left nav list')
st = rd('hub', 'src', 'templates', 'styles.css')
ink = re.search(r'--accent-ink:\s*(#[0-9a-fA-F]{6});', st).group(1)
ok(cr(ink, '#f7f9f9') >= 4.5 and cr(ink, '#eff3f4') >= 4.5, 'hub light --accent-ink %s >= 4.5:1 on #f7f9f9 and #eff3f4' % ink)
th = rd('hub', 'src', 'templates', 'theme.js')
ok('var SURFACE = { r: 239, g: 243, b: 244 };' in th and 'darkenFor(c, SURFACE, 4.6)' in th, 'hub theme.js: computed light ink is checked on #eff3f4 (4.6:1), not only on white')
hc = rd('hub', 'src', 'templates', 'hub.css')
ok(re.search(r':root #compose-btn-gif \{ color: #1570b8 !important; \}', hc) and re.search(r'html\[data-theme="dark"\] #compose-btn-gif \{ color: var\(--accent-ink\) !important; \}', hc),
   'hub GIF label: #1570b8 light (%.2f on #f7f9f9), dark link ink (#1d9bf0 in Lights Out) dark' % cr('#1570b8', '#f7f9f9'))
ok(re.search(r':root a\.skip-link, :root a\.skip-link:visited \{ background: #0f1419 !important; color: #ffffff !important; \}', hc) is not None, 'hub skip link: white on #0f1419 (never accent text)')
ok(':root .tab-soon { color: var(--accent-ink); }' in hc, 'hub Following tab "Soon" pill uses AA link ink')

print('\n%d failure(s)' % len(fails) if fails else '\nall shell uniformity checks passed')
sys.exit(1 if fails else 0)
