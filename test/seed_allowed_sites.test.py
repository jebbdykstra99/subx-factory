#!/usr/bin/env python3
"""Room allowlist seed (tools/seed_allowed_sites.py): dry run by default, the exact 27 siteIds, aliases, the hub id
'subx' refused, bad input refused, --apply guards, idempotency, and the proposed rules no longer hardcode the list.
Python stdlib only. Never touches Firestore."""
import argparse, copy, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import seed_allowed_sites as S  # noqa: E402

fails = []
def ok(c, m):
    print(('ok   ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)

def raises(fn):
    try:
        fn()
    except S.SeedError:
        return True
    return False

def run(*args, env=None):
    return subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'seed_allowed_sites.py')] + list(args),
                          capture_output=True, text=True, cwd=ROOT, env=env)

EXPECTED = {'samochat', 'bartchat', '415chat', 'gpchat', '27chat', '808chat', 'buffettchat', 'gaichat', 'popechat',
            'recruitchat', '311chat', 'booze', 'buffet', 'boyfriend', 'cia', 'cobra', 'airlines', 'airlineschat', 'ama',
            'amachat', 'atm', 'atmchat', 'behindtheblackwall', 'btbw', 'faachat', 'upsetchat', 'praychat'}
rooms_cfg = json.load(open(S.ROOMS, encoding='utf-8'))
docs = S.build_docs()
ids = [d['siteId'] for d in docs]
ok(len(ids) == 27 and set(ids) == EXPECTED, 'plan is exactly the 27 siteIds (23 rooms.json + 4 aliases): %s' % sorted(set(ids) ^ EXPECTED))
ok(len(ids) == len(set(ids)), 'no siteId twice')
ok({r['siteId'] for r in rooms_cfg['rooms']} <= set(ids), 'every rooms.json siteId is seeded (blocked and preview rooms included)')
ok('subx' not in ids, "hub id 'subx' is not seeded")
ok(all(d['allowed'] is True for d in docs), 'every doc has allowed: true')
by = {d['siteId']: d for d in docs}
ok(all(by[a].get('aliasOf') == t and by[a]['canonical'] == t and by[a]['source'] == 'alias' for a, t in S.ALIASES.items()),
   'aliases point at their canonical siteId')
ok(S.ALIASES == {'airlines': 'airlineschat', 'ama': 'amachat', 'atm': 'atmchat', 'btbw': 'behindtheblackwall'}, 'alias map is the four live short forms')
ok(all(d['canonical'] == d['siteId'] and 'aliasOf' not in d for d in docs if d['source'] == 'rooms.json'),
   'canonical docs carry canonical == siteId and no aliasOf (Storage relies on this)')
ok(by['cobra']['room'] == 'cobrachat' and by['booze']['room'] == 'boozechat', 'short room siteIds keep their room slug')

# refusals
bad = copy.deepcopy(rooms_cfg); bad['rooms'].append({'room': 'subxhub', 'siteId': 'subx'})
ok(raises(lambda: S.build_docs(bad)), "a rooms.json siteId 'subx' is refused")
ok(raises(lambda: S.build_docs(rooms_cfg, {'subx': 'gpchat'})), "an alias 'subx' is refused")
bad = copy.deepcopy(rooms_cfg); bad['rooms'][0]['siteId'] = 'Bad Id'
ok(raises(lambda: S.build_docs(bad)), 'a bad siteId slug is refused')
bad = copy.deepcopy(rooms_cfg); bad['rooms'].append(dict(bad['rooms'][0]))
ok(raises(lambda: S.build_docs(bad)), 'a duplicate siteId is refused')
ok(raises(lambda: S.build_docs(rooms_cfg, {'gpchat': 'gpchat'})), 'an alias that collides with a room siteId is refused')
ok(raises(lambda: S.build_docs(rooms_cfg, {'zz': 'notaroom'})), 'an alias to a missing room is refused')
ok(raises(lambda: S.build_docs({'rooms': []})), 'an empty rooms list is refused')
real_rooms = S.ROOMS
try:
    S.ROOMS = os.path.join(tempfile.mkdtemp(), 'missing.json')
    ok(raises(lambda: S.build_docs()), 'a missing rooms.json is refused')
finally:
    S.ROOMS = real_rooms

# dry run is the default and writes nothing
before = subprocess.run(['git', '-C', ROOT, 'status', '--porcelain'], capture_output=True, text=True).stdout
r = run()
ok(r.returncode == 0 and 'DRY RUN' in r.stderr and 'Nothing was written' in r.stderr, 'no flags = dry run')
p = json.loads(r.stdout)
ok(p['siteIdCount'] == 27 and p['canonical'] == 23 and p['aliases'] == 4 and p['collection'] == 'config/allowedSites/sites',
   'dry-run plan counts and collection path')
r2 = run('--print-docs')
ok(r2.returncode == 0 and json.loads(r2.stdout) == json.loads(run('--print-docs').stdout), '--print-docs is stable across runs (idempotent plan)')
ok(r2.returncode == 0 and sorted(d['siteId'] for d in json.loads(r2.stdout)) == sorted(EXPECTED), '--print-docs lists the 27 docs')
out = os.path.join(tempfile.mkdtemp(), 'plan.json')
r3 = run('--json', out)
ok(r3.returncode == 0 and json.load(open(out))['siteIdCount'] == 27, '--json writes the plan outside the repo')
r4 = run('--json', os.path.join(ROOT, 'plan.json'))
ok(r4.returncode == 2 and not os.path.exists(os.path.join(ROOT, 'plan.json')), '--json inside the repo is refused')
after = subprocess.run(['git', '-C', ROOT, 'status', '--porcelain'], capture_output=True, text=True).stdout
ok(before == after, 'dry runs leave the repo unchanged')

# --apply guards (never reaches Firestore here)
env = {k: v for k, v in os.environ.items() if k not in ('GOOGLE_APPLICATION_CREDENTIALS', 'FIRESTORE_EMULATOR_HOST')}
r = run('--apply', env=env)
ok(r.returncode == 2 and '--project subx-skins' in r.stderr, '--apply without --project is refused')
r = run('--apply', '--project', 'other-project', env=env)
ok(r.returncode == 2 and '--project subx-skins' in r.stderr, '--apply with another project is refused')
r = run('--apply', '--project', 'subx-skins', env=env)
ok(r.returncode == 2 and 'GOOGLE_APPLICATION_CREDENTIALS' in r.stderr, '--apply without GOOGLE_APPLICATION_CREDENTIALS is refused')
r = run('--apply', '--project', 'subx-skins', env=dict(env, GOOGLE_APPLICATION_CREDENTIALS='/nonexistent/sa.json'))
ok(r.returncode == 2 and 'does not point at a file' in r.stderr, '--apply with a missing credentials file is refused')
cred = os.path.join(tempfile.mkdtemp(), 'sa.json'); open(cred, 'w').write('{}')
r = run('--apply', '--project', 'subx-skins', env=dict(env, GOOGLE_APPLICATION_CREDENTIALS=cred, FIRESTORE_EMULATOR_HOST='127.0.0.1:8080'))
ok(r.returncode == 2 and 'FIRESTORE_EMULATOR_HOST' in r.stderr, '--apply with FIRESTORE_EMULATOR_HOST set is refused')
r = run('--apply', '--dry-run', '--project', 'subx-skins', env=env)
ok(r.returncode == 2, '--apply with --dry-run is refused')
r = run('--apply', '--print-docs', '--project', 'subx-skins', env=env)
ok(r.returncode == 2, '--apply with --print-docs is refused')
ok(S.check_apply_env(argparse.Namespace(project='subx-skins'), {'GOOGLE_APPLICATION_CREDENTIALS': cred}) == cred,
   'check_apply_env passes with the project and a real credentials file')

# idempotency of the write diff
ok(S.diff_docs(docs, {}) == docs, 'empty Firestore: every doc needs a write')
current = {d['siteId']: dict(d, updatedAt='t0') for d in docs}
ok(S.diff_docs(docs, current) == [], 'second run: nothing to write (updatedAt ignored)')
changed = copy.deepcopy(current); changed['gpchat']['allowed'] = False
ok([d['siteId'] for d in S.diff_docs(docs, changed)] == ['gpchat'], 'a drifted doc is rewritten, nothing else')

# the proposed rules read the collection and no longer hardcode the room list
for f in ('firestore.rules.proposed', 'firestore.rules.hub-signin.proposed', 'firestore.rules.hub-signin.proposed.dm-on',
          'storage.rules.proposed'):
    t = open(os.path.join(ROOT, 'rules', f), encoding='utf-8').read()
    ok('config/allowedSites/sites/$(' in t, '%s reads config/allowedSites/sites/{siteId}' % f)
    ok(not re.search(r"'samochat',\s*'bartchat'", t), '%s has no hardcoded room list' % f)
    ok(not re.search(r'REPLACE_WITH|TODO|FIXME|PLACEHOLDER|YOUR_', t), '%s has no placeholders' % f)
    if f.startswith('firestore'):
        ok(re.search(r"match /config/allowedSites \{\n\s*allow read, write: if false;\n\s*match /sites/\{siteId\} \{\n\s*allow read, write: if false;", t) is not None,
           '%s denies every client read and write of the allowlist' % f)

print('\n%d failed' % len(fails) if fails else '\nall seed_allowed_sites tests ok')
sys.exit(1 if fails else 0)
