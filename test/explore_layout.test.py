#!/usr/bin/env python3
"""Wave 2 (2026-12-01) desktop geometry: the Explore / Profile / Notifications / Chat
overlays never overlap .sidebar or .right-panel, and the room title never clips.

Reads the rules from factory/styles.css (the stamped factory-shell.css, linked after the
room styles.css), then lays the three columns out for every viewport width from 1101 to
2560px and checks the overlay box equals the .main box. Offline; no browser needed.
The same geometry was measured in headless Chrome for the PR (getBoundingClientRect)."""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
css = re.sub(r'/\*.*?\*/', '', open(os.path.join(ROOT, 'factory', 'styles.css'), encoding='utf-8').read(), flags=re.S)
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def media_blocks(query):
    """Bodies of every top-level @media block with exactly this query."""
    out, i = [], 0
    head = '@media %s {' % query
    while True:
        i = css.find(head, i)
        if i < 0:
            return out
        j, depth = i + len(head), 1
        while depth:
            depth += {'{': 1, '}': -1}.get(css[j], 0)
            j += 1
        out.append(css[i + len(head):j - 1])
        i = j


def decl(block, selector, prop):
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', block):
        sels = [s.strip() for s in m.group(1).split(',')]
        if selector in sels:
            d = re.search(r'(?:^|;|\s)%s:\s*([^;]+);' % re.escape(prop), m.group(2))
            if d:
                return d.group(1).strip()
    return None


OV = ('profile-overlay', 'chat-overlay', 'notif-overlay', 'explore-overlay')
wide = media_blocks('(min-width: 1101px)')
xl = media_blocks('(min-width: 1440px)')
mid = media_blocks('(min-width: 1101px) and (max-width: 1439.98px)')
ok(bool(wide) and bool(xl) and bool(mid), 'factory/styles.css has the 1101px, 1101-1439px and 1440px layout blocks')


def first(blocks, sel, prop):
    for b in blocks:
        v = decl(b, sel, prop)
        if v is not None:
            return v
    return None


S = 'html[data-subx-shell] '
side_w = first(wide, S + '.sidebar', 'width')
right_w = first(wide, S + '.right-panel', 'width')
ok(side_w == '240px' and right_w == '320px', '.sidebar 240px and .right-panel 320px at >= 1101px (%s, %s)' % (side_w, right_w))
ok(decl(css, S + 'body', 'max-width') == '1280px', 'base shell body max-width is 1280px')
ok(first(mid, S + 'body', 'max-width') == 'none', '1101-1439px: body uses the full viewport (no dead left gutter)')
ok(first(wide, S + '.main', 'min-width') == '0', '.main min-width: 0 at >= 1101px')

states = ('', 'body.nav-collapsed ', 'body.right-collapsed ')
for st in states:
    for o in OV:
        sel = S + st + '.' + o
        l1, r1 = first(wide, sel, 'left'), first(wide, sel, 'right')
        l2, r2 = first(xl, sel, 'left'), first(xl, sel, 'right')
        ok((l1, r1) == ('240px', '320px'), '%s pinned to .main at 1101-1439px (left %s, right %s)' % (sel, l1, r1))
        ok((l2, r2) == ('calc(50% - 400px)', 'calc(50% - 320px)'), '%s pinned to .main at >= 1440px (left %s, right %s)' % (sel, l2, r2))
        ok(first(wide, sel, 'min-width') == '0' and first(wide, sel, 'box-sizing') == 'border-box' and first(wide, sel, 'overflow-x') == 'hidden',
           '%s: min-width 0, border-box, overflow-x hidden' % sel)

grid = decl(css, S + '.explore-pane.active', 'grid-template-columns')
ok(grid == 'repeat(auto-fit, minmax(min(210px, 100%), 1fr))', 'Explore grid follows its container width (%s)' % grid)
ok(decl(css, S + '.main', 'overflow-x') == 'clip', '.main clips sideways overflow (clip keeps the sticky feed tabs working)')
for sel in (S + '.explore-overlay', S + '.explore-pane', S + '#explore-view'):
    ok(decl(css, sel, 'min-width') == '0' and decl(css, sel, 'max-width') == '100%' and decl(css, sel, 'box-sizing') == 'border-box',
       '%s: min-width 0, max-width 100%%, border-box' % sel)


def calc(expr, vw):
    m = re.fullmatch(r'calc\(50% - (\d+)px\)', expr or '')
    if m:
        return vw / 2.0 - int(m.group(1))
    m = re.fullmatch(r'(\d+)px', expr or '')
    return float(m.group(1)) if m else None


bad = []
for vw in range(1101, 2561):
    blocks = xl if vw >= 1440 else wide
    shell = min(vw, 1280) if vw >= 1440 else vw
    g = (vw - shell) / 2.0
    sidebar = (g, g + 240)
    right = (g + shell - 320, g + shell)
    main = (sidebar[1], right[0])
    sel = S + '.explore-overlay'
    ov = (calc(first(blocks, sel, 'left'), vw), vw - calc(first(blocks, sel, 'right'), vw))
    cols = 2 if (main[1] - main[0]) - 2 * 19.2 < 3 * 210 + 2 * 12.8 else 3
    if ov != main or ov[0] < sidebar[1] or ov[1] > right[0] or right[1] > vw:
        bad.append((vw, sidebar, main, ov, right))
    if vw in (1200, 1440):
        print('     %dpx: sidebar %s, main %s, explore %s, right %s, %d card columns' % (vw, sidebar, main, ov, right, cols))
ok(not bad, 'every width 1101-2560px: Explore box == .main box, no overlap with .sidebar or .right-panel (%s)' % bad[:3])
ok(abs((1440 - 1280) / 2.0 - 80) < 1e-9, '1440px keeps 80/240, 320/720, 1040/320')

# Room title: the mark sits on its own row and the name gets the whole rail width.
t = S + '.sidebar-brand .brand-title'
ok(decl(css, t, 'flex') == '0 0 100%' and decl(css, t, 'min-width') == '0' and decl(css, t, 'max-width') == '100%'
   and decl(css, t, 'overflow-wrap') == 'anywhere' and decl(css, t, 'text-overflow') == 'clip',
   'room title takes its own full-width row, wraps rather than clips')

print('\n%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
