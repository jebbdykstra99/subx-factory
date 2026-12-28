#!/usr/bin/env python3
"""stamp.py keeps factory-signin.js and the tools/signin_check.sh PINNED_SHA256 in lockstep with the release.

Regression for the Dec 28, 2026 parity drift: stamp.py copied factory.js but never factory-signin.js, dropped
factory-signin.js from FACTORY.lock, and left the old PINNED_SHA256 in tools/signin_check.sh, so signin-check
failed CI on 21 of 23 parity PRs.
"""
import os, sys, json, shutil, hashlib, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import stamp as S

fails = 0
def ok(cond, msg):
    global fails
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond: fails += 1

def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

MASTER_SIGNIN = os.path.join(ROOT, 'factory', 'factory-signin.js')
SIGNIN_SHA = sha(MASTER_SIGNIN)
OLD_SIGNIN = b'// old sign-in module\n'
OLD_SHA = hashlib.sha256(OLD_SIGNIN).hexdigest()

SCRIPT = '''#!/usr/bin/env bash
set -euo pipefail
PINNED_SHA256="%s"
echo "$PINNED_SHA256"
'''

ok(S.load_release(ROOT, 'v1.2.12').get('signin') == open(MASTER_SIGNIN, 'rb').read(), 'load_release carries factory/factory-signin.js')
ok(S.signin_pin_update(SCRIPT % OLD_SHA, SIGNIN_SHA) == SCRIPT % SIGNIN_SHA, 'signin_pin_update rewrites the one pin and nothing else')
ok(S.signin_pin_update('no pin here\n', SIGNIN_SHA) is None, 'signin_pin_update refuses a script with no pin line')
ok(S.signin_pin_update((SCRIPT % OLD_SHA) + 'PINNED_SHA256="%s"\n' % OLD_SHA, SIGNIN_SHA) is None, 'signin_pin_update refuses a script with two pin lines')

cfg = json.load(open(os.path.join(ROOT, 'rooms.json')))
release = S.load_release(ROOT, cfg['version'])

def make_room(tmp, room, with_script=True, script=None):
    """Minimal room checkout: master factory.js/index is not needed; use the release files plus an old sign-in module."""
    repo = os.path.join(tmp, room)
    os.makedirs(os.path.join(repo, 'tools'))
    shutil.copyfile(os.path.join(ROOT, 'factory', 'factory.js'), os.path.join(repo, 'factory.js'))
    open(os.path.join(repo, 'factory-signin.js'), 'wb').write(OLD_SIGNIN)
    entry = next(e for e in cfg['rooms'] if e['room'] == room)
    json.dump({'siteId': entry['siteId']}, open(os.path.join(repo, 'site.json'), 'w'))
    open(os.path.join(repo, 'index.html'), 'w').write(
        '  <link rel="stylesheet" href="styles.css?v=1">\n'
        '  <script src="firebase-app-check-compat.js"></script>\n  <script src="firebase-storage-compat.js"></script>\n'
        '  <script src="factory.js?v=4" data-site="site.json?v=1"></script>\n')
    open(os.path.join(repo, 'styles.css'), 'w').write('/* room */\n')
    if with_script:
        open(os.path.join(repo, 'tools', 'signin_check.sh'), 'w').write(script if script is not None else SCRIPT % OLD_SHA)
    return repo, entry

with tempfile.TemporaryDirectory() as tmp:
    repo, entry = make_room(tmp, '27chat')
    rep, _ = S.stamp(entry, release, repo, dry=True)
    ok(rep['ok'], 'dry-run ok on the fixture room')
    ok(open(os.path.join(repo, 'factory-signin.js'), 'rb').read() == OLD_SIGNIN, 'dry-run does not write factory-signin.js')
    ok(OLD_SHA in open(os.path.join(repo, 'tools', 'signin_check.sh')).read(), 'dry-run does not write tools/signin_check.sh')
    ok(any(c.startswith('factory-signin.js synced') for c in rep['changes']), 'dry-run reports the factory-signin.js sync')
    ok(any(c.startswith('tools/signin_check.sh PINNED_SHA256') for c in rep['changes']), 'dry-run reports the pin sync')

    rep, _ = S.stamp(entry, release, repo, dry=False)
    ok(rep['ok'], 'stamp ok on the fixture room')
    ok(sha(os.path.join(repo, 'factory-signin.js')) == SIGNIN_SHA, 'stamp copies factory-signin.js byte-exact from the release')
    pin = open(os.path.join(repo, 'tools', 'signin_check.sh')).read()
    ok(pin == SCRIPT % SIGNIN_SHA, 'stamp sets tools/signin_check.sh PINNED_SHA256 to the release factory-signin.js sha256')
    lock = json.load(open(os.path.join(repo, 'FACTORY.lock')))
    ok(lock['files'].get('factory-signin.js') == SIGNIN_SHA, 'FACTORY.lock records the release factory-signin.js sha256')
    rep2, _ = S.stamp(entry, release, repo, dry=True)
    ok(not any('signin' in c for c in rep2['changes']), 'second stamp reports no sign-in changes (idempotent)')

with tempfile.TemporaryDirectory() as tmp:
    repo, entry = make_room(tmp, 'praychat', with_script=False)
    rep, _ = S.stamp(entry, release, repo, dry=False)
    ok(rep['ok'] and sha(os.path.join(repo, 'factory-signin.js')) == SIGNIN_SHA, 'room without tools/signin_check.sh still gets factory-signin.js')
    ok(not os.path.exists(os.path.join(repo, 'tools', 'signin_check.sh')), 'no signin_check.sh is created for a room that has none')

with tempfile.TemporaryDirectory() as tmp:
    repo, entry = make_room(tmp, '27chat', script='#!/usr/bin/env bash\n# pin moved\n')
    rep, _ = S.stamp(entry, release, repo, dry=False)
    ok(not rep['ok'] and any('PINNED_SHA256' in b for b in rep['blockers']), 'script without a single pin line is a blocker, not a silent skip')
    ok(open(os.path.join(repo, 'factory-signin.js'), 'rb').read() == OLD_SIGNIN, 'blocked stamp writes nothing')

print('stamp_signin_pin: %s' % ('PASSED' if not fails else '%d FAILED' % fails))
sys.exit(1 if fails else 0)
