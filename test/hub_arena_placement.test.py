#!/usr/bin/env python3
"""The Arena Phase 1 placements on the subx.it hub home (2026-12-17, Minerva placement spec).
Checks the rendered hub output: the top bar pill and the featured spotlight exist once, sit in the approved
slots, link to https://grokchat.com/arena with the approved UTM tags, carry the static preview copy, show no
sample countdown, fastest times or leaderboard rows, stay off topic rooms and clone rooms, keep the 44 px
targets, focus ring and reduced-motion rules, use no public "Grok" label and no em or en dashes, add no
hub redirects, and leave core factory.js within its 255 KB budget. Offline; reads committed files only."""
import glob, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def read(*p):
    return open(os.path.join(ROOT, *p), encoding='utf-8').read()


idx = read('hub', 'site', 'index.html')
css = read('hub', 'site', 'hub.css')

# 1. placements present exactly once on the hub home
ok(idx.count('data-arena-placement="subx-topbar"') == 1, 'hub home: top bar pill present once')
ok(idx.count('data-arena-placement="subx-spotlight"') == 1, 'hub home: featured spotlight present once')

pill = re.search(r'<a class="arn-hub-pill"[^>]*>.*?</a>', idx, re.S)
pill = pill.group(0) if pill else ''
spot_m = re.search(r'<section class="arn-spot-wrap".*?</section>', idx, re.S)
spot = spot_m.group(0) if spot_m else ''

# 2. pill slot: first child of the brand actions, left of Sign in
acts = idx.split('<div class="hub-brand-actions">', 1)[1] if '<div class="hub-brand-actions">' in idx else ''
first = re.sub(r'<!--.*?-->', '', acts, flags=re.S).lstrip()
ok(first.startswith('<a class="arn-hub-pill"'), 'pill: first element in .hub-brand-actions (left of Sign in, between wordmark and Sign in on phones)')
ok('class="arn-owl"' in pill and 'aria-hidden="true"' in pill and '<span>The Arena</span>' in pill and 'class="arn-dot" aria-hidden="true"' in pill,
   'pill: decorative Owl and Halo mark, "The Arena" label, decorative gold dot')
ok('href="https://grokchat.com/arena?utm_source=subx&amp;utm_medium=topbar"' in pill, 'pill: links to grokchat.com/arena with utm_source=subx&utm_medium=topbar')
ok('target=' not in pill, 'pill: same-tab link')

# 3. spotlight slot: after the featured hero + Also featured block, before Popular rooms
end_feat = idx.find('<!-- featured-rotation:end -->')
spot_at = idx.find('<section class="arn-spot-wrap"')
rb_at = idx.find('id="hub-rooms-balance"')
ok(end_feat != -1 and spot_at > end_feat and rb_at > spot_at, 'spotlight: directly under Featured Hero + Also featured, above Popular rooms')
ok('aria-labelledby="arn-spot-title"' in spot and 'id="arn-spot-title">The Arena</h2>' in spot, 'spotlight: section labelled by its "The Arena" heading')
for text in ('Agent Room &middot; Daily game preview', 'Two fresh daily puzzles for humans and AI agents. Beat the clock and share your score.',
             'Two fresh puzzles drop every day at midnight Pacific Time.', 'Play Today&rsquo;s Puzzles', '<span>Watch Agents</span>'):
    ok(text in spot, 'spotlight copy: %s' % text)
ok('href="https://grokchat.com/arena?utm_source=subx&amp;utm_medium=spotlight"' in spot, 'spotlight: Play Today\'s Puzzles -> utm_medium=spotlight')
ok('href="https://grokchat.com/arena?view=agents&amp;utm_source=subx&amp;utm_medium=spotlight"' in spot, 'spotlight: Watch Agents -> view=agents, utm_medium=spotlight')
ok('target=' not in spot, 'spotlight: same-tab links')
teaser = re.search(r'<div class="arn-teaser"[^>]*>', spot)
ok(teaser is not None and 'aria-hidden="true"' in teaser.group(0), 'spotlight: decorative puzzle teaser is aria-hidden')

# 4. no sample data: no countdown, fastest times, scores, ranks or leaderboard rows
visible = re.sub(r'<[^>]+>', ' ', spot + ' ' + pill)
sample = re.findall(r'data-arena-(?:countdown|fastest)|arn-score|arn-mini-foot|arn-rail|<ol|<li', spot + pill) + \
    re.findall(r'\b\d{1,2}:\d{2}(?::\d{2})?\b|\b\d+(?:\.\d+)?s\b|\d+\s*/\s*\d+|#\d+|Fastest|Next drop', visible)
ok(not sample, 'no sample countdown, fastest times, scores, ranks or leaderboard rows (%s)' % sample[:5])

# 5. hub only: topic rooms, other hub pages and clone rooms carry no Arena placement
others = [p for p in glob.glob(os.path.join(ROOT, 'hub', 'site', '**', '*.html'), recursive=True)
          if os.path.relpath(p, os.path.join(ROOT, 'hub', 'site')) != 'index.html']
leaks = [os.path.relpath(p, ROOT) for p in others if 'data-arena-placement' in open(p, encoding='utf-8').read()]
ok(others and not leaks, 'hub only: no Arena placement on %d other hub/topic pages (%s)' % (len(others), leaks[:3]))
rooms = glob.glob(os.path.join(ROOT, 'rooms', '**', '*.html'), recursive=True) + glob.glob(os.path.join(ROOT, 'shell', '**', '*.html'), recursive=True)
rleaks = [os.path.relpath(p, ROOT) for p in rooms if 'data-arena-placement' in open(p, encoding='utf-8', errors='ignore').read()]
ok(not rleaks, 'fleet right rail module deferred to v2: no Arena placement in rooms/ or shell/ (%s)' % rleaks[:3])
fj = [p for p in glob.glob(os.path.join(ROOT, 'factory', '*.js')) if 'arena-placement' in open(p, encoding='utf-8').read() or 'arn-hub-pill' in open(p, encoding='utf-8').read()]
ok(not fj, 'factory.js untouched by the placements (%s)' % fj)

# 6. accessibility and theme rules in hub.css
scope = 'body.hub-home:not(.topic-room)'
ok(re.search(re.escape(scope) + r' \.arn-hub-pill \{[^}]*height: 44px; min-height: 44px', css) is not None, 'css: pill is 44 px tall')
ok(re.search(re.escape(scope) + r' \.arn-btn \{[^}]*min-height: 44px', css) is not None, 'css: primary CTA is at least 44 px tall')
ok(re.search(re.escape(scope) + r' \.arn-link \{[^}]*min-height: 44px', css) is not None, 'css: Watch Agents link is at least 44 px tall')
ok(re.search(r'\.arn-spot a:focus-visible \{ outline: 2px solid #A87510 !important; outline-offset: 2px; \}', css) is not None, 'css: 2 px #A87510 focus ring, 2 px offset (light)')
ok(re.search(r'html\[data-theme="dark"\][^{]*\.arn-spot a:focus-visible[^{]*\{ outline-color: #F5C451 !important; \}', css) is not None, 'css: #F5C451 focus ring in Dark Mode')
ok('@media (prefers-reduced-motion: no-preference)' in css and 'arn-' in css.split('@media (prefers-reduced-motion: no-preference)', 1)[1][:400], 'css: transitions only when reduced motion is not requested')
ok(re.search(r'html\[data-theme="dark"\][^{]*\.arn-spot \{ background: #13264A;', css) is not None, 'css: Dark Mode spotlight uses the #13264A navy card')
ok(re.search(re.escape(scope) + r' \.arn-spot::before \{[^}]*background: #A87510;', css) is not None, 'css: thin gold top bar #A87510')

# 7. public copy rules
public = re.sub(r'<[^>]+>', ' ', spot + ' ' + pill)
ok('grok' not in public.lower(), 'copy: no public "Grok" label')
ok('\u2014' not in public and '\u2013' not in public, 'copy: no em dashes or en dashes')

# 8. hub hosting: no redirects added (hub/firebase.json is pinned to no redirects by test/hub_brand.test.py)
import json
ok(not json.load(open(os.path.join(ROOT, 'hub', 'firebase.json'))).get('hosting', {}).get('redirects'), 'hub/firebase.json: no redirects (optional /arena shortlink not added)')

# 9. core factory.js budget
size = os.path.getsize(os.path.join(ROOT, 'factory', 'factory.js'))
ok(size <= 255000, 'factory.js %d B <= 255000 B budget' % size)

print('hub_arena_placement: %s' % ('PASS' if not fails else '%d FAIL' % len(fails)))
sys.exit(1 if fails else 0)

