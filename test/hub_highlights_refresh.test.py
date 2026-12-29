#!/usr/bin/env python3
"""Offline tests for tools/hub_highlights_refresh.py (deep audit 2026-12-29, item F).

Copies hub/, tools/ and brand/ to a temp dir, swaps in a fake builder that writes canned highlights (no network),
and checks the refresh rules: held rooms, rooms without licensed imagery, member posts, fail-safe on builder
failure / room errors / nothing kept, idempotence, and that no other file changes.
"""
import json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def check(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def item(room, pid, tier='ai', text=None):
    return {'room': room, 'siteId': room, 'roomName': room, 'domain': room + '.com', 'postId': pid,
            'url': 'https://%s.com/?p=%s' % (room, pid), 'text': text or ('post ' + pid), 'authorName': 'A',
            'authorHandle': 'a', 'tier': tier, 'createdAt': '2026-12-01T00:00:00Z', 'featured': True}


FAKE = '''#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
mode = os.environ.get('FAKE_MODE', 'ok')
if mode == 'fail':
    print('boom'); sys.exit(3)
if mode == 'garbage':
    open(os.path.join(here, 'data', 'highlights.json'), 'w').write('{not json'); sys.exit(0)
items = json.load(open(os.environ['FAKE_ITEMS']))
json.dump({'version': 1, 'generated': '2026-12-30T00:00:00Z', 'source': 'fake', 'featuredRooms': [], 'featuredPerRoom': 6,
           'otherPerRoom': 1, 'counts': {}, 'items': items}, open(os.path.join(here, 'data', 'highlights.json'), 'w'), indent=1)
# the real builder also rewrites these; the refresh must put them back
for f in ('rooms.json', 'rail.json', 'stories.json'):
    p = os.path.join(here, 'data', f)
    if os.path.exists(p):
        open(p, 'a').write('\\n')
open(os.path.join(here, 'templates', 'index.html'), 'a').write('<!-- fake -->')
if mode == 'roomerror':
    print('  gpchat               kept 0  fetched 0   error: HTTP 503')
print('highlights: fake')
'''


def setup():
    d = tempfile.mkdtemp(prefix='hlrefresh-')
    for sub in ('hub', 'tools', 'brand', 'shell', 'topics', 'rooms', 'factory', 'build'):
        shutil.copytree(os.path.join(ROOT, sub), os.path.join(d, sub))
    for f in ('rooms.json', 'FACTORY_RELEASE.json'):
        if os.path.exists(os.path.join(ROOT, f)): shutil.copy2(os.path.join(ROOT, f), os.path.join(d, f))
    with open(os.path.join(d, 'hub', 'src', 'fake_builder.py'), 'w') as fh:
        fh.write(FAKE)
    return d


def run(d, items, mode='ok'):
    ip = os.path.join(d, 'fake_items.json')
    json.dump(items, open(ip, 'w'))
    env = dict(os.environ, FAKE_MODE=mode, FAKE_ITEMS=ip)
    env.pop('GITHUB_OUTPUT', None)
    p = subprocess.run([sys.executable, 'tools/hub_highlights_refresh.py', '--builder', 'hub/src/fake_builder.py'],
                       cwd=d, capture_output=True, text=True, env=env)
    if os.environ.get('DBG'): print(p.stdout, p.stderr)
    return p.returncode, p.stdout + p.stderr


def snap(d):
    out = {}
    for base in ('hub',):
        for root, _, files in os.walk(os.path.join(d, base)):
            for f in files:
                p = os.path.join(root, f)
                out[os.path.relpath(p, d)] = open(p, 'rb').read()
    return out


def main():
    d = setup()
    try:
        hl = os.path.join(d, 'hub', 'src', 'data', 'highlights.json')
        before = snap(d)
        good = [item('gpchat', 'g1'), item('popechat', 'p1'), item('boyfriendchat', 'b1'),
                item('gpchat', 'g2', tier='human', text='cover letter for position'), item('boozechat', 'z1'),
                item('27chat', 's1'), item('gpchat', 'g1')]

        rc, o = run(d, good, 'fail')
        check(rc == 0 and 'changed=false' in o and snap(d) == before, 'builder failure keeps the last good snapshot')
        rc, o = run(d, good, 'garbage')
        check(rc == 0 and 'changed=false' in o and snap(d) == before, 'unreadable output keeps the last good snapshot')
        rc, o = run(d, good, 'roomerror')
        check(rc == 0 and 'changed=false' in o and snap(d) == before, 'an eligible room error keeps the last good snapshot')
        rc, o = run(d, [item('boyfriendchat', 'b1'), item('gpchat', 'h1', tier='human')])
        check(rc == 0 and 'changed=false' in o and snap(d) == before, 'nothing passing keeps the last good snapshot')

        rc, o = run(d, good)
        new = json.load(open(hl))
        ids = [i['postId'] for i in new['items']]
        check(rc == 0 and 'changed=true' in o, 'good build writes a new snapshot')
        check(ids == ['g1', 'p1', 's1'], 'held rooms, member posts and duplicates are dropped: %s' % ids)
        check(all(i['tier'] == 'ai' for i in new['items']), 'only operator/steward posts kept')
        check(new['counts'] == {'gpchat': 1, 'popechat': 1, '27chat': 1}, 'counts recomputed: %s' % new['counts'])
        after = snap(d)
        diff = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        import re
        norm = lambda b: re.sub(rb'\?v=[0-9a-f]{10}', b'?v=STAMP', re.sub(rb'"sha256": "[0-9a-f]{64}"', b'"sha256": "STAMP"', b or b''))
        extra = [k for k in diff if k not in ('hub/site/highlights.json', 'hub/src/data/highlights.json')]
        nonstamp = [k for k in extra if not k.startswith('hub/site/') or norm(before.get(k)) != norm(after.get(k))]
        check('hub/src/data/highlights.json' in diff and not nonstamp, 'only Highlights and cache stamps change; other changes: %s' % nonstamp)
        check(open(os.path.join(d, 'hub', 'site', 'highlights.json'), 'rb').read() == open(hl, 'rb').read(), 'site copy matches source')
        r = subprocess.run([sys.executable, 'tools/brand_render.py', '--check'], cwd=d, capture_output=True, text=True)
        check(r.returncode == 0, 'brand_render --check passes after refresh')

        mid = snap(d)
        for n in range(3):
            rc, o = run(d, good)
            check(rc == 0 and 'changed=false' in o and 'unchanged' in o and snap(d) == mid, 'repeat run %d is idempotent (byte for byte)' % (n + 1))
        # same items in a different order count as a change (feed order is meaningful), but a repeat is still stable
        rc, o = run(d, list(reversed(good)))
        rev = snap(d)
        rc, o = run(d, list(reversed(good)))
        check(rc == 0 and 'unchanged' in o and snap(d) == rev, 'reordered input is stable on repeat')
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print('hub_highlights_refresh: %s' % ('OK' if not fails else '%d FAILED' % len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
