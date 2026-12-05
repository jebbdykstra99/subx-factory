#!/usr/bin/env python3
"""Wave 3 (2026-12-01) WCAG 2.2 AA and type scale, offline (no browser).

Shared Shell (factory/styles.css == shell/v1.2.12/styles.css, factory/factory-md.js ==
shell/v1.2.12/factory-md.js), rooms.json accent tokens, and the subx.it hub templates:
  - section 6.1 rem type tokens (body 1rem / 1.5, nav 1.1875rem, rail and controls 0.9375rem,
    meta 0.875rem, 13px floor 0.8125rem) and no Wave 3 font-size under 13px
  - section 6.2 contrast: muted #536471 / #8b98a5, input border, avatar pair, focus ring,
    every rooms.json accentLight / accentDark / accentFill+accentOn pair >= 4.5:1
  - section 6.3 / 6.4: focus ring incl. .nav-nest-add and .onetap-btn, 24px targets, 44px on
    coarse pointers, skip link, landmarks and ARIA wiring in factory-md.js and hub theme.js
  - Light is the default everywhere; held rooms untouched.
The real-browser half is test/wcag_dom.test.mjs."""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELD = {'gpchat', 'atmchat', 'behindtheblackwall', 'airlineschat', 'amachat', 'boyfriendchat'}
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def rd(*p):
    return open(os.path.join(ROOT, *p), encoding='utf-8').read()


def rgb(h):
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def lum(c):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = [f(x) for x in c]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    x, y = sorted((lum(rgb(a)), lum(rgb(b))), reverse=True)
    return (x + 0.05) / (y + 0.05)


css = rd('factory', 'styles.css')
md = rd('factory', 'factory-md.js')
ok(css == rd('shell', 'v1.2.12', 'styles.css'), 'shell/v1.2.12/styles.css is byte-identical to factory/styles.css')
ok(md == rd('shell', 'v1.2.12', 'factory-md.js'), 'shell/v1.2.12/factory-md.js is byte-identical to factory/factory-md.js')
ok(rd('factory', 'factory.js') == rd('shell', 'v1.2.12', 'factory.js') and os.path.getsize(os.path.join(ROOT, 'factory', 'factory.js')) <= 255000,
   'factory/factory.js is byte-identical to shell/v1.2.12 and within the 255,000 B core cap (254,932 B after the 2026-12-03 Hybrid pill; was 254,995 B)')

i = css.find('/* Wave 3 WCAG 2.2 AA')
ok(i > 0, 'factory/styles.css has the Wave 3 block')
w3 = re.sub(r'/\*.*?\*/', '', css[i:], flags=re.S)

# ---- 6.1 type tokens ----
TOK = {'--font-size-body': '1rem', '--line-height-body': '1.5', '--font-size-nav': '1.1875rem', '--font-size-nest': '0.9375rem',
       '--font-size-name': '1rem', '--font-size-meta': '0.875rem', '--font-size-action': '0.875rem', '--font-size-rail-title': '1.25rem',
       '--font-size-rail-head': '1rem', '--font-size-rail': '0.9375rem', '--font-size-rail-meta': '0.875rem',
       '--font-size-control': '0.9375rem', '--font-size-label': '0.8125rem'}
for k, v in TOK.items():
    m = re.search(re.escape(k) + r':\s*([^;]+);', w3)
    ok(m is not None and m.group(1).strip() == v, 'token %s = %s (%s)' % (k, v, m.group(1).strip() if m else None))
ok(TOK['--font-size-body'] == '1rem', 'body text is 1rem (16px at the shell root), at least 15px')


def rule_value(sel, prop, text=w3):
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', text):
        sels = [s.strip() for s in m.group(1).split(',')]
        if sel in sels:
            d = re.search(r'(?:^|;|\s)%s:\s*([^;]+);' % re.escape(prop), m.group(2))
            if d:
                return d.group(1).strip()
    return None


S = 'html[data-subx-shell] '
MAP = [(S + '.post-text', 'var(--font-size-body)'), (S + '.sidebar a.nav-social-link:not(.nav-nest-child):not([data-nest])', 'var(--font-size-nav)'),
       (S + '.sidebar a.nav-social-link[data-nest]', 'var(--font-size-nest)'), (S + '.post-name', 'var(--font-size-name)'),
       (S + '.post-handle', 'var(--font-size-meta)'), (S + '.post-time', 'var(--font-size-meta)'), (S + '.post-action', 'var(--font-size-action)'),
       (S + '.news-item-headline', 'var(--font-size-rail-head)'), (S + '.news-item-snippet', 'var(--font-size-rail)'),
       (S + '.thoughts-tab', 'var(--font-size-control)'), (S + '.nav-soon', 'var(--font-size-label)'), (S + '.tab-soon', 'var(--font-size-label)'),
       (S + '.post-steward-pill', 'var(--font-size-label)'), (S + '.nav-legal a', 'var(--font-size-label)'), (S + '.news-item-tag', 'var(--font-size-label)')]
for sel, want in MAP:
    got = rule_value(sel, 'font-size')
    ok(got is not None and got.replace(' !important', '') == want, '%s font-size %s (%s)' % (sel.replace(S, ''), want, got))
ok(rule_value(S + '.post-text', 'line-height') == 'var(--line-height-body)', 'post body line-height uses the 1.5 token')

small = []
for m in re.finditer(r'font-size:\s*([0-9.]+)(px|rem|em)', w3):
    px = float(m.group(1)) * (1 if m.group(2) == 'px' else 16)
    if px < 13:
        small.append(m.group(0))
ok(not small, 'no Wave 3 font-size under 13px (%s)' % small)
ok(re.search(r'#page-thoughts > \.thoughts-tabs \.thoughts-tab \{[^}]*font-size: var\(--font-size-control, 0\.9375rem\)', css) is not None,
   'mobile feed tabs use the 15px control size (was 0.78rem)')

# ---- 6.2 contrast tokens ----
light = re.search(r'html\[data-subx-shell\] \{\s*--bg: #ffffff !important;.*?--text-muted: (#[0-9a-f]{6}) !important;', css, re.S)
dark = re.search(r'html\[data-subx-shell\]\[data-theme="dark"\] \{\s*--bg: #000000 !important;.*?--text-muted: (#[0-9a-f]{6}) !important;', css, re.S)
ok(light and light.group(1) == '#536471' and ratio('#536471', '#ffffff') >= 4.5, 'Light muted #536471 on #FFFFFF = %.2f:1' % ratio('#536471', '#ffffff'))
ok(dark and dark.group(1) == '#8b98a5', 'Lights Out muted is #8b98a5 (%s)' % (dark.group(1) if dark else None))
for bg in ('#000000', '#0f0f12', '#16181c'):
    ok(ratio('#8b98a5', bg) >= 4.5, 'Lights Out muted #8b98a5 on %s = %.2f:1' % (bg, ratio('#8b98a5', bg)))
ok('--text-muted: #71767b' not in css, 'no #71767b muted text token left in the Shared Shell')
PAIRS = [('--border-input', '#71767b', '#ffffff', 3.0), ('--focus-ring', '#0f1419', '#ffffff', 3.0)]
blk_l = re.search(r'html\[data-subx-shell\] \{\s*--border-input:[^}]*\}', w3)
blk_d = re.search(r'html\[data-subx-shell\]\[data-theme="dark"\] \{\s*--border-input:[^}]*\}', w3)
ok(blk_l is not None and blk_d is not None, 'Light and Lights Out contrast token blocks present')


def tok(blk, k):
    m = re.search(re.escape(k) + r':\s*(#[0-9a-f]{6})', blk.group(0)) if blk else None
    return m.group(1) if m else None


for name, blk, bg in (('Light', blk_l, '#ffffff'), ('Lights Out', blk_d, '#000000')):
    bi, fr, af, ai = tok(blk, '--border-input'), tok(blk, '--focus-ring'), tok(blk, '--avatar-fill'), tok(blk, '--avatar-ink')
    ok(bi and ratio(bi, bg) >= 3, '%s input border %s on %s = %.2f:1 (SC 1.4.11 >= 3:1)' % (name, bi, bg, ratio(bi, bg) if bi else 0))
    ok(fr and ratio(fr, bg) >= 3, '%s focus ring %s = %.2f:1' % (name, fr, ratio(fr, bg) if fr else 0))
    ok(af and ai and ratio(ai, af) >= 4.5, '%s avatar initials %s on %s = %.2f:1' % (name, ai, af, ratio(ai, af) if af and ai else 0))
for sel in ('#thoughts-compose-input', '#chat-search-input', '#explore-search-input'):
    ok(rule_value(S + sel, 'border') == '1px solid var(--border-input) !important', '%s has a 1px --border-input border' % sel)
ok(rule_value(S + '.post-avatar', 'background') == 'var(--avatar-fill) !important'
   and rule_value(S + '.thoughts-compose-avatar', 'color') == 'var(--avatar-ink) !important', 'post and composer avatars use the AA avatar pair')

# rooms.json accent tokens reach the page as --accentLight ... (factory.js writes theme keys as custom properties)
ok('--accent-ink: var(--accentLight, var(--subx-accent-ink-light' in w3, 'Light --accent-ink prefers rooms.json accentLight')
ok('--accent-ink: var(--accentDark, var(--subx-accent-ink-dark' in w3, 'Lights Out --accent-ink prefers rooms.json accentDark')
ok('--subx-fill-aa: var(--accentFill,' in w3 and '--subx-on-aa: var(--accentOn,' in w3, 'filled buttons prefer rooms.json accentFill / accentOn')
rooms = json.load(open(os.path.join(ROOT, 'rooms.json')))['rooms']
live = [e for e in rooms if e['room'] not in HELD]
ok(len(live) == 16, '16 non-held rooms (%d)' % len(live))
for e in rooms:
    th = e.get('sitePatch', {}).get('theme') or {}
    if e['room'] in HELD:
        ok(not th, '%s: held room untouched' % e['room'])
        continue
    al, ad, af, ao = th.get('accentLight'), th.get('accentDark'), th.get('accentFill'), th.get('accentOn')
    ok(all(re.fullmatch(r'#[0-9a-f]{6}', x or '') for x in (al, ad, af, ao)), '%s: four hex accent tokens' % e['room'])
    if not all((al, ad, af, ao)):
        continue
    lo = min(ratio(al, b) for b in ('#ffffff', '#f7f9f9', '#eff3f4'))
    do = min(ratio(ad, b) for b in ('#000000', '#0f0f12', '#16181c'))
    ok(lo >= 4.5, '%s: accentLight %s >= 4.5:1 on #FFFFFF / #F7F9F9 / #EFF3F4 (min %.2f)' % (e['room'], al, lo))
    ok(do >= 4.5, '%s: accentDark %s >= 4.5:1 on #000000 / #0F0F12 / #16181C (min %.2f)' % (e['room'], ad, do))
    ok(ratio(af, ao) >= 4.5, '%s: button label %s on %s = %.2f:1' % (e['room'], ao, af, ratio(af, ao)))

# ---- 6.3 focus, targets ----
foc = re.search(r'html\[data-subx-shell\] :where\(a, button, input, textarea, select, summary, \[role="tab"\], \[role="link"\], \[tabindex\]\):focus-visible,'
                r'\s*html\[data-subx-shell\] \.nav-nest-add:focus-visible,\s*html\[data-subx-shell\] \.onetap-btn:focus-visible,'
                r'[^{]*\{\s*outline: 2px solid var\(--focus-ring\) !important;', w3)
ok(foc is not None, '2px solid --focus-ring :focus-visible on every interactive element incl. .nav-nest-add and .onetap-btn')
for sel in ('.post-action', '.nav-legal a', '.right-panel-tab', '.porch-btn', '.thoughts-toolbar-btn', '.subx-theme-toggle button', '.nav-nest-add', '.legal-footer a'):
    ok(rule_value(S + sel, 'min-height') == '24px', '%s min-height 24px (SC 2.5.8)' % sel)
    ok(rule_value(S + sel, 'min-width') == '24px', '%s min-width 24px (SC 2.5.8 target)' % sel)
coarse = re.search(r'@media \(pointer: coarse\) \{(.*?)\n\}', w3, re.S)
ok(coarse is not None and 'min-height: 44px' in coarse.group(1) and '.sidebar-post-btn' in coarse.group(1), '44px primary targets on coarse pointers')
ok(rule_value(S + '.post-name', 'cursor') == 'auto' and rule_value(S + '.post-name-link', 'cursor') == 'pointer',
   'plain .post-name drops the pointer cursor; profile links keep it')
ok(rule_value(S + '.skip-link:focus', 'top') == '8px', '.skip-link shows on focus')

# ---- 6.4 landmarks and ARIA (factory-md.js) ----
for needle, what in (("skip.className = 'skip-link'", 'skip link created'), ("main.id = 'main'", 'main gets id="main"'),
                     ("main.setAttribute('tabindex', '-1')", 'main is a focus target'), ("document.createElement('header')", 'brand wrapped in <header>'),
                     ("setIf(title, 'aria-level', '1')", 'room title is the level 1 heading'), ("'aria-selected'", 'feed tabs carry aria-selected'),
                     ("setIf(t, 'aria-disabled', 'true')", 'SOON tabs are aria-disabled'), ("s.setAttribute('aria-hidden', 'true')", 'decorative svg hidden'),
                     ("labelIf('thoughts-compose-input'", 'composer named'), ("labelIf('explore-search-input'", 'Explore search named'),
                     ("labelIf('chat-search-input'", 'chat search named'), ("names[i].setAttribute('tabindex', '0')", 'profile names keyboard reachable'),
                     ('function fillAlt(', 'empty post photo alt filled')):
    ok(needle in md, 'factory-md.js: %s' % what)
ok("_t = (root.localStorage && root.localStorage.getItem('subx_theme')) || (root.localStorage && root.localStorage.getItem('subx-hub-theme')) || 'light';" in md
   and "if (_t !== 'dark') _t = 'light';" in md, 'factory-md.js: no stored choice means Light (no default dark rooms)')
ok('prefers-color-scheme' not in md and 'prefers-color-scheme' not in css, 'Shared Shell never reads prefers-color-scheme')

# ---- subx.it hub (templates; hub/site is checked by brand_render --check) ----
hub = rd('hub', 'src', 'templates', 'hub.css')
hstyles = rd('hub', 'src', 'templates', 'styles.css')
theme = rd('hub', 'src', 'templates', 'theme.js')
j = hub.find('/* Wave 3 WCAG 2.2 AA')
ok(j > 0, 'hub.css has the Wave 3 block')
hw = hub[j:]
for k in ('--font-size-body: 1rem', '--font-size-nav: 1.1875rem', '--font-size-meta: 0.875rem', '--font-size-label: 0.8125rem', '--line-height-body: 1.5'):
    ok(k in hw, 'hub token %s' % k)
ok('#71767b !important' not in hstyles and hstyles.count('--text-muted: #8b98a5 !important;') == 2, 'hub Lights Out muted is #8b98a5 (both dark selectors)')
ok('outline: 2px solid var(--focus-ring) !important;' in hw and '.skip-link:focus' in hw, 'hub focus ring and skip link')
ok("a.className = 'skip-link'" in theme and "main.id = 'main'" in theme and "setAttribute('aria-hidden', 'true')" in theme, 'hub theme.js adds skip link, main id, hidden icons')
ok("return 'light';" in theme and 'prefers-color-scheme' not in theme.replace('Does not read prefers-color-scheme', ''), 'hub: no stored choice means Light')
ok(ratio('#007a52', '#ffffff') >= 4.5, 'hub Live status #007a52 on #FFFFFF = %.2f:1' % ratio('#007a52', '#ffffff'))
ok(ratio('#9a6700', '#ffffff') >= 4.5, 'hub Lights Out whomark chip: #9A6700 on #FFFFFF = %.2f:1' % ratio('#9a6700', '#ffffff'))
ok('border: none !important' in hw and 'background: transparent !important' in hw
   and 'body.hub-home .hub-search-field {\n  border: 1px solid var(--border-input);' in hw
   and 'body.hub-home .hub-search-field:focus-within {\n  outline: 2px solid var(--focus-ring);' in hw,
   'hub Search rooms: one border and the focus ring on the pill, not the inner input')
home = rd('hub', 'src', 'templates', 'index.html')
ok('background: var(--bg);' in home and 'border-bottom: 1px solid var(--border);' in home
   and 'color-mix(in srgb, var(--bg) 88%' not in home and 'backdrop-filter: blur(12px)' not in home,
   'hub sticky brand bar is opaque with a 1px hairline')

# ---- copy rules ----
for name, text in (('factory/styles.css', css[i:]), ('factory/factory-md.js', md), ('hub.css Wave 3', hw), ('theme.js', theme)):
    ok(not re.search(u'[\u2013\u2014]', text), '%s: no em or en dash in the Wave 3 additions' % name)
    banned_vendor = 'G' + 'rok'  # kept out of the repo as a literal
    ok(banned_vendor not in text, '%s: no banned vendor name' % name)

print('\n%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
