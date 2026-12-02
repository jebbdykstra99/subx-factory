#!/usr/bin/env python3
"""Tests for tools/spinup_ingest.py and spinup/incoming.schema.json. Synthetic .example names only; temp files only."""
import copy, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import spinup_ingest as SI  # noqa: E402
import spinup_render as SR  # noqa: E402

fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


THEME = {'accentLight': '#885800', 'accentDark': '#d4a04a', 'accentFill': '#d4a04a', 'accentOn': '#0f1419'}


def room(domain='spinone.example', **over):
    r = {'domain': domain, 'mode': 'room', 'accountsOpen': True, 'name': 'spinone', 'tagline': 'A fixture room.', 'theme': dict(THEME)}
    r.update(over)
    return r


def plan(entries, **kw):
    doc = {'version': 1, 'entries': entries}
    return SI.build_plan(doc, json.dumps(doc), **kw)


def errs(p):
    return ' | '.join(p['errors'])


STATE = SI.load_state()

# ---- schema file
schema = json.load(open(SI.SCHEMA, encoding='utf-8'))
ok(not SI.schema_keywords(schema), 'schema only uses keywords the validator implements: %s' % SI.schema_keywords(schema))
ok(schema['$defs']['entry']['additionalProperties'] is False, 'schema refuses unknown keys on an entry')
ok(not SR.HEX64.search(json.dumps(schema)), 'schema has no 64-hex string')
ok(not SR.FORBIDDEN.search(json.dumps(schema)), 'schema has no private string')
ok('darkDefault' not in json.dumps(schema), 'schema has no dark-default key')

# ---- happy path
p = plan([room()])
ok(p['valid'] and not p['errors'], 'one room row is valid: %s' % errs(p))
r = p['rooms'][0]
e = r['roomsEntry']
ok(r['room'] == 'spinone' and r['siteId'] == 'spinone', 'room and siteId default to the domain label')
ok(e['status'] == 'blocked' and e['accountsOpen'] is True, 'derived entry is blocked with an explicit accountsOpen')
ok(e['sitePatch']['redditCrosspost'] is False and e['sitePatch']['stories'] == {'enabled': False} and e['sitePatch']['pixel'] is False,
   'derived entry: redditCrosspost false, stories off, pixel false')
ok(e['sitePatch']['preview'] is True and e['sitePatch']['robots'] == 'noindex, nofollow' and e['sitePatch']['minAge'] == 18,
   'derived entry: preview noindex and minAge 18 by default')
ok(not any('dark' in k.lower() and 'default' in k.lower() for k in e['sitePatch']), 'derived entry has no dark default')
ok(e['order'] == max(x['order'] for x in STATE['rooms']) + 1, 'order continues after the last rooms.json order')
ok(r['featuredToday'] is False and r['featuredReady'] is False, 'never added to Featured Today; no featCard recorded')
ok(set(e) >= set(STATE['rooms'][0]) - {'driftIgnore'},
   'derived entry has every key a rooms.json entry has')
ok(json.dumps(p, sort_keys=True) == json.dumps(plan([room()]), sort_keys=True), 'the plan is deterministic')
n_before = len(STATE['rooms'])
ok(len(SR.load(SI.ROOMS)['rooms']) == n_before, 'planning does not change rooms.json')

# ---- required fields and strictness
ok('accountsOpen' in errs(plan([{k: v for k, v in room().items() if k != 'accountsOpen'}])), 'the refusal names accountsOpen')
ok(not plan([room(accountsOpen='yes')])['valid'], 'accountsOpen must be a boolean')
ok(not plan([room(), room()])['valid'] and 'twice' in errs(plan([room(), room()])), 'a duplicate domain is refused')
ok(not plan([{k: v for k, v in room().items() if k != 'accountsOpen'}])['valid'], 'a room row with no accountsOpen is refused')
ok(not plan([room(domain='Spinone.example')])['valid'], 'an uppercase domain is refused')
ok(not plan([room(domain='spin one.example')])['valid'], 'a domain with a space is refused')
ok(not plan([room(), room('spintwo.example', name='spintwo', room='spinone')])['valid'], 'a duplicate room slug is refused')
ok(not plan([room(), room('spintwo.example', name='spintwo', siteId='spinone')])['valid'], 'a duplicate siteId is refused')
ok(not plan([room(extra='x')])['valid'], 'an unknown key is refused')
ok(not plan([room(minAge=16)])['valid'] and plan([room(minAge=21)])['valid'], 'minAge is 18 or 21')
ok(not plan([room(topic='sometopic')])['valid'], 'a room row may not carry a topic')
ok(not plan([room(domain='my-room.example')])['valid'], 'a hyphenated label needs an explicit room and siteId')
ok(plan([room(domain='my-room.example', room='myroomx', siteId='myroomx')])['valid'], 'explicit room and siteId allow a hyphenated domain')
ok(not plan([room(room='my-room')])['valid'], 'a hyphen in the room slug is refused')

# ---- collisions
live = STATE['rooms'][0]
ok(not plan([room(live['domain'], name='x', room='freshslug', siteId='freshslug')])['valid'], 'a live room domain is refused')
ok(not plan([room(room=live['room'])])['valid'], 'a live room slug is refused')
ok(not plan([room(siteId=live['siteId'])])['valid'], 'a live siteId is refused')
ok(not plan([room(siteId='subx')])['valid'], 'siteId subx is refused')
for alias in sorted(SI.LEGACY_ALIASES):
    ok(not plan([room(siteId=alias)])['valid'], 'legacy allowlist alias %s is refused as a siteId' % alias)
ok(all(SR.DOMAIN_RE.fullmatch(h['domain']) for h in STATE['hub_rooms']), 'every hub room has a domain')
ok(not plan([room('redditchat.example', name='x')])['valid'], 'a platform-word label is refused')
ok(not plan([room(room='admin', siteId='adminroom1')])['valid'], 'a reserved room slug is refused')

# ---- text hygiene
ok(not plan([room(name='Bad \u2014 name')])['valid'], 'an em dash in the name is refused')
ok(not plan([room(tagline='Bad \u2013 tagline')])['valid'], 'an en dash in the tagline is refused')
ok(not plan([room(tagline='Mail jebb at home')])['valid'], 'a private string in the tagline is refused')
ok(not plan([room(tagline='x' * 141)])['valid'], 'a long tagline is refused')
hexed = plan([room(tagline='h ' + '0123456789abcdef' * 4)])
ok(not hexed['valid'] and 'hex' in errs(hexed), 'a 64-hex string anywhere in the input is refused')

# ---- WCAG
ok(plan([room(theme=dict(THEME, accentLight='#aaaaaa'))])['valid'] is False, 'low-contrast accentLight on white is refused')
ok(plan([room(theme=dict(THEME, accentDark='#222222'))])['valid'] is False, 'low-contrast accentDark on black is refused')
ok(plan([room(theme=dict(THEME, accentOn='#d4a04b'))])['valid'] is False, 'low-contrast accentOn on accentFill is refused')
ok(plan([room(theme={'accentLight': '#885800'})])['valid'] is False, 'a partial theme is refused')
bad = []
for rr in STATE['rooms']:
    t = (rr.get('sitePatch') or {}).get('theme')
    if t and not SI.theme_errors(t, rr['room']):
        continue
    if t:
        bad.append(rr['room'])
ok(not bad, 'the contrast rule agrees with every live rooms.json theme (offenders: %s)' % bad)

# ---- exclusions (off-repo list)
with tempfile.TemporaryDirectory() as td:
    ex = os.path.join(td, 'ex.txt')
    open(ex, 'w').write('spinone.example | held for review\n')
    px = plan([room()], exclusions=SR.load_exclusions(ex))
    ok(not px['valid'] and 'exclusion' in errs(px), 'a name on the exclusion list is refused')
    ok(not os.path.exists(os.path.join(ROOT, 'ex.txt')), 'exclusions stay off-repo')

# ---- doorway / parked go through spinup_render rules
ok(plan([{'domain': 'parkone.example', 'mode': 'parked'}])['valid'], 'a parked row is valid')
ok(plan([{'domain': 'doorone.example', 'mode': 'doorway', 'topic': 'seattle'}])['valid'], 'a doorway with a seeded topic slug is valid')
ok(not plan([{'domain': 'doorone.example', 'mode': 'doorway'}])['valid'], 'a doorway without a topic is refused')
ok(not plan([{'domain': 'doorone.example', 'mode': 'doorway', 'topic': 'admin'}])['valid'], 'a doorway with a reserved topic is refused')
ok(not plan([{'domain': 'parkone.example', 'mode': 'parked', 'name': 'x'}])['valid'], 'a parked row may not carry room fields')
dp = plan([{'domain': 'parkone.example', 'mode': 'parked'}, room()])
ok(dp['valid'] and dp['counts']['parked'] == 1 and dp['counts']['rooms'] == 1, 'mixed rows are counted')
td_domain = next(iter(STATE['topic_domains']))
ok(not plan([{'domain': td_domain, 'mode': 'parked' if STATE['topic_domains'][td_domain]['mode'] != 'parked' else 'doorway', 'topic': 'seattle'}])['valid'],
   'a doorway/parked row that contradicts topics/domains.json is refused')
promo = [d for d, x in STATE['topic_domains'].items() if x['mode'] in ('doorway', 'parked')][0]
pp = plan([room(promo, name='promoted', room='promotedroomx', siteId='promotedroomx')])
ok(pp['valid'] and any('topics/domains.json' in w for w in pp['warnings']), 'promoting an existing doorway/parked name to a room is allowed with a warning')

# ---- batches
many = [room('batch%02d.example' % i, name='batch%02d' % i) for i in range(23)]
pb = plan(many, batch_size=10)
ok(pb['valid'] and [len(b) for b in pb['batches']] == [10, 10, 3], 'batches of 10: %s' % [len(b) for b in pb['batches']])
ok([r['order'] for r in pb['rooms']] == sorted(r['order'] for r in pb['rooms']) and len({r['order'] for r in pb['rooms']}) == 23, 'orders are unique and ascending')
ok(not plan(many, batch_size=0)['valid'] and not plan(many, batch_size=51)['valid'], 'batch size is 1 to 50')
ok(not plan([room(order=1)])['valid'], 'an order already used by rooms.json is refused')
ok(plan([room(), room('spintwo.example', name='spintwo')])['rooms'][1]['order'] == plan([room()])['rooms'][0]['order'] + 1, 'sequential orders in list order')

# ---- featCard is recorded, never promoted
fc = {'id': 'spin-01-photo', 'src': '/assets/feat/spinone/spin-01-photo-1200.jpg', 'w': 1200, 'h': 675, 'alt': 'A fixture photo for a fixture room.'}
pf = plan([room(featCard=fc)])
ok(pf['valid'] and pf['rooms'][0]['featuredReady'] is True and pf['rooms'][0]['featuredToday'] is False, 'featCard marks featuredReady only')
ok(not plan([room(featCard=dict(fc, src='/elsewhere/x.jpg'))])['valid'], 'featCard src must be under /assets/feat/<room>/')

# ---- CSV compiles to the same shape
csv_text = ('domain,mode,accountsOpen,name,tagline,accentLight,accentDark,accentFill,accentOn\n'
            'spinone.example,room,true,spinone,A fixture room.,#885800,#d4a04a,#d4a04a,#0f1419\n'
            'parkone.example,parked,,,,,,,\n')
doc, cerr = SI.compile_csv(csv_text)
ok(not cerr and doc['entries'][0]['theme'] == THEME and doc['entries'][0]['accountsOpen'] is True, 'csv compiles to the json shape')
ok(SI.build_plan(doc, csv_text)['valid'], 'a compiled csv plans cleanly')
ok(SI.compile_csv('domain,mode,bogus\nx.example,room,1\n')[0] is None, 'an unknown csv column is refused')
ok(SI.compile_csv('domain,mode,accountsOpen\nx.example,room,maybe\n')[1], 'a non-boolean csv accountsOpen is refused')
ok(SI.compile_csv('domain,mode,minAge\nx.example,room,old\n')[1], 'a non-numeric csv minAge is refused')

# ---- CLI
with tempfile.TemporaryDirectory() as td:
    src = os.path.join(td, 'in.json')
    json.dump({'version': 1, 'entries': [room()]}, open(src, 'w'))
    out = os.path.join(td, 'plan.json')
    git_before = subprocess.run(['git', 'status', '--porcelain', '--ignored'], cwd=ROOT, capture_output=True, text=True).stdout
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'spinup_ingest.py'), '--from', src, '--json', out, '--summary'],
                       capture_output=True, text=True)
    ok(r.returncode == 0 and 'VALID' in r.stdout and os.path.isfile(out), 'cli: valid list exits 0 and writes the plan outside the repo')
    ok(json.load(open(out))['valid'] is True, 'cli: the written plan is valid')
    inside = os.path.join(ROOT, 'plan-should-not-exist.json')
    r2 = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'spinup_ingest.py'), '--from', src, '--json', inside, '--summary'],
                        capture_output=True, text=True)
    ok(r2.returncode == 2 and not os.path.exists(inside), 'cli: a plan path inside the repo is refused and nothing is written')
    badsrc = os.path.join(td, 'bad.json')
    json.dump({'version': 1, 'entries': [room(), room()]}, open(badsrc, 'w'))
    r3 = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'spinup_ingest.py'), '--from', badsrc], capture_output=True, text=True)
    ok(r3.returncode == 2 and not r3.stdout.strip() and 'ERROR' in r3.stderr, 'cli: an invalid list exits 2 with no plan on stdout')
    git_after = subprocess.run(['git', 'status', '--porcelain', '--ignored'], cwd=ROOT, capture_output=True, text=True).stdout
    ok(git_before == git_after, 'cli: the repo is untouched by planning')
    # --write-rooms: only against a temp rooms.json through write_rooms(); the CLI path itself needs the owner go
    r4 = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'spinup_ingest.py'), '--from', src, '--write-rooms'],
                        capture_output=True, text=True, env=dict(os.environ, CI='1'))
    ok(r4.returncode != 0 and len(SR.load(SI.ROOMS)['rooms']) == n_before, 'cli: --write-rooms without an owner go (and in CI) writes nothing')

with tempfile.TemporaryDirectory() as td:
    tmp_rooms = os.path.join(td, 'rooms.json')
    open(tmp_rooms, 'w', encoding='utf-8').write(open(SI.ROOMS, encoding='utf-8').read())
    good = plan([room()])
    env_ci = os.environ.pop('CI', None)
    try:
        for bad_ref in (None, '', '  '):
            try:
                SI.write_rooms(good, tmp_rooms, bad_ref)
                ok(False, 'write_rooms refuses an empty owner go (%r)' % (bad_ref,))
            except SystemExit:
                ok(True, 'write_rooms refuses an empty owner go (%r)' % (bad_ref,))
        ok(len(SR.load(tmp_rooms)['rooms']) == n_before, 'nothing was written without an owner go')
        n = SI.write_rooms(good, tmp_rooms, 'card-test-ref')
        after = SR.load(tmp_rooms)
        ok(n == 1 and len(after['rooms']) == n_before + 1 and after['rooms'][-1]['room'] == 'spinone', 'write_rooms appends exactly the new entry')
        ok(after['rooms'][:n_before] == SR.load(SI.ROOMS)['rooms'], 'existing entries are untouched')
        try:
            SI.write_rooms(good, tmp_rooms, 'card-test-ref')
            ok(False, 'write_rooms refuses a room that is already in rooms.json')
        except SystemExit:
            ok(True, 'write_rooms refuses a room that is already in rooms.json')
        os.environ['CI'] = 'true'
        try:
            SI.write_rooms(plan([room('spintwo.example', name='spintwo')]), tmp_rooms, 'ref')
            ok(False, 'write_rooms refuses in CI')
        except SystemExit:
            ok(True, 'write_rooms refuses in CI')
    finally:
        os.environ.pop('CI', None)
        if env_ci is not None:
            os.environ['CI'] = env_ci
    ok(open(SI.ROOMS, encoding='utf-8').read() == json.dumps(SR.load(SI.ROOMS), indent=2, ensure_ascii=False) + '\n',
       'rooms.json round-trips byte for byte (so an append never reformats it)')

print('\n%d failed' % len(fails) if fails else '\nall spinup_ingest tests ok')
sys.exit(1 if fails else 0)
