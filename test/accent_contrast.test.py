#!/usr/bin/env python3
"""Wave 2 (2026-12-01) accent split: WCAG AA (>= 4.5:1) for every room, offline.

Replays the Shared Shell CSS math in factory/styles.css (OKLCH relative colors):
  --subx-accent-ink-light  = oklch(from accent min(l, LIGHT_CAP) c h)   text on #FFFFFF
  --subx-accent-ink-dark   = oklch(from accent max(l, DARK_FLOOR) c h)  text on #000000 (Lights Out)
  --subx-accent-fill / -on = fill moved out of the mid band (<= LIGHT_CAP with white label,
                             >= FILL_FLOOR with black label), split at L = SPLIT
The caps are read from the CSS itself, so a CSS edit that breaks contrast fails here.
Room accents: test/fixtures/room_accents.json (each room's site.json theme.accent).
Also checks the explicit rooms.json sitePatch.theme accentLight / accentDark tokens
(read by factory-md.js) and the boozechat porch prompt (no raw Markdown links)."""
import json, math, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []
HELD = {'gpchat', 'atmchat', 'behindtheblackwall', 'airlineschat', 'amachat', 'boyfriendchat'}


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def s2l(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def l2s(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def rgb(h):
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def hexs(c):
    return '#%02x%02x%02x' % tuple(c)


def lum(c):
    r, g, b = [s2l(x) for x in c]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def to_oklch(c):
    r, g, b = [s2l(x) for x in c]
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = [math.copysign(abs(v) ** (1 / 3.0), v) for v in (l, m, s)]
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    A = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    B = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, math.hypot(A, B), math.atan2(B, A)


def from_oklch(L, C, H):
    A, B = C * math.cos(H), C * math.sin(H)
    l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3
    m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3
    s = (L - 0.0894841775 * A - 1.2914855480 * B) ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return [round(l2s(v) * 255) for v in (r, g, b)]


WHITE, BLACK = [255, 255, 255], [0, 0, 0]
css = open(os.path.join(ROOT, 'factory', 'styles.css'), encoding='utf-8').read()
shell_css = open(os.path.join(ROOT, 'shell', 'v1.2.12', 'styles.css'), encoding='utf-8').read()
ok(css == shell_css, 'shell/v1.2.12/styles.css is byte-identical to factory/styles.css')


def grab(pat, what):
    m = re.search(pat, css)
    ok(m is not None, 'factory/styles.css declares %s' % what)
    return float(m.group(1)) if m else float('nan')


LIGHT_CAP = grab(r'--subx-accent-ink-light:\s*oklch\(from var\(--accent\) min\(l, ([0-9.]+)\) c h\)', '--subx-accent-ink-light')
DARK_FLOOR = grab(r'--subx-accent-ink-dark:\s*oklch\(from var\(--accent\) max\(l, ([0-9.]+)\) c h\)', '--subx-accent-ink-dark')
m = re.search(r'--subx-accent-fill:\s*oklch\(from var\(--accent\) calc\(clamp\(0, \(l - ([0-9.]+)\) \* 100000, 1\) \* max\(l, ([0-9.]+)\) \+ '
              r'\(1 - clamp\(0, \(l - ([0-9.]+)\) \* 100000, 1\)\) \* min\(l, ([0-9.]+)\)\) c h\)', css)
ok(m is not None and m.group(1) == m.group(3), 'factory/styles.css declares --subx-accent-fill with one split point')
SPLIT, FILL_FLOOR, FILL_CAP = (float(m.group(1)), float(m.group(2)), float(m.group(4))) if m else (0.62, 0.72, 0.5)
m2 = re.search(r'--subx-accent-on:\s*oklch\(from var\(--accent\) calc\(1 - clamp\(0, \(l - ([0-9.]+)\) \* 100000, 1\)\) 0 0\)', css)
ok(m2 is not None and float(m2.group(1)) == SPLIT, '--subx-accent-on flips black/white at the same split as the fill')
ok(re.search(r'--accent-ink: var\(--subx-accent-ink-light\) !important;', css) is not None, 'light --accent-ink uses the split token')
ok(re.search(r'\[data-theme="dark"\] \{\s*--accent-ink: var\(--subx-accent-ink-dark\) !important;', css) is not None, 'Lights Out --accent-ink uses the dark split token')


def tokens(hexa):
    L, C, H = to_oklch(rgb(hexa))
    light = from_oklch(min(L, LIGHT_CAP), C, H)
    dark = from_oklch(max(L, DARK_FLOOR), C, H)
    up = L >= SPLIT
    fill = from_oklch(max(L, FILL_FLOOR) if up else min(L, FILL_CAP), C, H)
    on = BLACK if up else WHITE
    return light, dark, fill, on


fx = json.load(open(os.path.join(ROOT, 'test', 'fixtures', 'room_accents.json')))['rooms']
rooms = json.load(open(os.path.join(ROOT, 'rooms.json')))['rooms']
names = [r['room'] for r in rooms]
ok(sorted(fx) == sorted(names), 'test/fixtures/room_accents.json covers every rooms.json room (%d)' % len(names))
lows = {'light': (99, ''), 'dark': (99, ''), 'fill': (99, '')}
for r in names:
    a = fx.get(r)
    if not a:
        continue
    light, dark, fill, on = tokens(a)
    cl, cd, cf = ratio(light, WHITE), ratio(dark, BLACK), ratio(fill, on)
    ok(cl >= 4.5, '%s: light ink %s on #FFFFFF = %.2f:1' % (r, hexs(light), cl))
    ok(cd >= 4.5, '%s: Lights Out ink %s on #000000 = %.2f:1' % (r, hexs(dark), cd))
    ok(cf >= 4.5, '%s: button label %s on fill %s = %.2f:1' % (r, hexs(on), hexs(fill), cf))
    for k, v in (('light', cl), ('dark', cd), ('fill', cf)):
        if v < lows[k][0]:
            lows[k] = (v, r)

# A sweep over the sRGB gamut: the CSS math holds for any accent a room might pick next.
worst = 99.0
for hdeg in range(0, 360, 6):
    for c in (0.03, 0.08, 0.13, 0.18, 0.24):
        for L in [x / 100.0 for x in range(20, 97, 4)]:
            light, dark, fill, on = tokens(hexs(from_oklch(L, c, math.radians(hdeg))))
            worst = min(worst, ratio(light, WHITE), ratio(dark, BLACK), ratio(fill, on))
ok(worst >= 4.5, 'gamut sweep: every accent clears 4.5:1 for light ink, Lights Out ink and button label (worst %.2f:1)' % worst)

for e in rooms:
    th = e.get('sitePatch', {}).get('theme', {})
    if e['room'] in HELD:
        ok(not th, '%s: held room, rooms.json left untouched (no theme tokens)' % e['room'])
        continue
    al, ad = th.get('accentLight'), th.get('accentDark')
    ok(bool(al) and ratio(rgb(al), WHITE) >= 4.5, '%s: rooms.json accentLight %s on #FFFFFF = %.2f:1' % (e['room'], al, ratio(rgb(al), WHITE) if al else 0))
    ok(bool(ad) and ratio(rgb(ad), BLACK) >= 4.5, '%s: rooms.json accentDark %s on #000000 = %.2f:1' % (e['room'], ad, ratio(rgb(ad), BLACK) if ad else 0))

booze = next(e for e in rooms if e['room'] == 'boozechat')
prompt = booze.get('sitePatch', {}).get('rail', {}).get('porch', {}).get('prompt', '')
ok(bool(prompt) and not re.search(r'\[[^\]]+\]\([^)]+\)', prompt) and 'http' not in prompt,
   'boozechat: rooms.json sitePatch rail.porch.prompt has no raw [label](url) Markdown')
ok(not re.search(u'[\u2013\u2014]', prompt), 'boozechat: porch prompt has no em or en dash')

print('\nlowest: light ink %.2f:1 (%s), Lights Out ink %.2f:1 (%s), button label %.2f:1 (%s)' % (
    lows['light'][0], lows['light'][1], lows['dark'][0], lows['dark'][1], lows['fill'][0], lows['fill'][1]))
print('%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
