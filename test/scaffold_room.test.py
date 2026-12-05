#!/usr/bin/env python3
"""Tests for tools/scaffold_room.py and tools/spinup_checklist.py. Synthetic template and .example names, temp dirs only."""
import json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import scaffold_room as SC  # noqa: E402
import spinup_checklist as CL  # noqa: E402
import spinup_ingest as SI  # noqa: E402
import spinup_render as SR  # noqa: E402
import stamp as ST  # noqa: E402

fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


THEME = {'accentLight': '#885800', 'accentDark': '#d4a04a', 'accentFill': '#d4a04a', 'accentOn': '#0f1419'}
FB = ''.join('  <script src="https://www.gstatic.com/firebasejs/10.12.2/firebase-%s-compat.js"></script>\n' % n
             for n in ('app', 'app-check', 'auth', 'firestore', 'storage'))


def page(title, body, head=''):
    return ('<!DOCTYPE html>\n<html lang="en"><head>\n  <meta charset="utf-8">\n  <title>%s</title>\n%s  <link rel="icon" href="favicon.svg">\n'
            '</head><body>\n%s\n  <a href="terms.html">Terms</a>\n  <a href="privacy.html">Privacy</a>\n  <a href="report.html">Report</a>\n'
            '  <a href="about.html">About</a>\n  <a href="guidelines.html">Guidelines</a>\n</body></html>\n') % (title, head, body)


def make_template(root, name='tplroom', domain='tplroom.example', tagline='A template tagline.', scripts=True, extra_index=''):
    os.makedirs(root, exist_ok=True)
    idx = page('%s: %s' % (name, tagline),
               '<div class="preview-banner" role="status">Beta: early and a bit unfinished. Not a brochure.</div>\n'
               '<h1>%s</h1><p>Welcome to %s at %s. %s</p>%s' % (name, name.upper(), domain, tagline, extra_index),
               '  <link rel="stylesheet" href="styles.css?v=1">\n')
    if scripts:
        idx = idx.replace('</body>', FB + '  <script src="factory.js?v=1" data-site="site.json?v=1"></script>\n</body>')
    files = {'index.html': idx, 'styles.css': 'body{font:16px/1.5 system-ui}\n', 'favicon.svg': '<svg xmlns="http://www.w3.org/2000/svg"></svg>\n',
             'takedown.js': '/* takedown %s */\n' % name, 'robots.txt': 'User-agent: *\nDisallow: /\n', 'CNAME': domain + '\n'}
    for n, t in (('about.html', 'About'), ('terms.html', 'Terms'), ('privacy.html', 'Privacy'), ('guidelines.html', 'Guidelines')):
        files[n] = page(t, '<p>%s for %s.</p>' % (t, name))
    for n, t in (('404.html', 'Not found'), ('report.html', 'Report')):
        files[n] = page(t, '<p>%s</p>' % t, '  <meta name="robots" content="noindex, nofollow">\n')
    for n, b in files.items():
        open(os.path.join(root, n), 'w', encoding='utf-8').write(b)
    json.dump({'siteId': name, 'name': name, 'tagline': tagline, 'minAge': 18, 'accountsOpen': True, 'stories': {'enabled': True}, 'features': {'x': True},
               'pixel': True, 'redditCrosspost': False, 'redditSr': 'somesub', 'darkDefault': True, 'rail': {'kind': 'x'},
               'theme': {'accent': '#123456', 'bg': '#000000'}}, open(os.path.join(root, 'site.json'), 'w'), indent=2)
    return root


def room(domain='spinfixture.example', **over):
    r = {'domain': domain, 'mode': 'room', 'accountsOpen': True, 'name': domain.split('.')[0], 'tagline': 'A fixture room for the plan.', 'theme': dict(THEME)}
    r.update(over)
    return r


def make_plan(entries, **kw):
    doc = {'version': 1, 'entries': entries}
    return SI.build_plan(doc, json.dumps(doc), **kw)


RELEASE = ST.load_release(ROOT, SR.load(SI.ROOMS)['version'])
STATE = SI.load_state()

with tempfile.TemporaryDirectory() as td:
    tpl = make_template(os.path.join(td, 'tpl'))
    meta, tfiles, terr = SC.read_template(tpl)
    ok(meta and not terr and meta['name'] == 'tplroom' and meta['domain'] == 'tplroom.example', 'template meta is read from site.json and CNAME')
    plan = make_plan([room()])
    rows, errs = SC.trusted_rows(plan)
    ok(not errs and len(rows) == 1, 'a valid plan re-validates: %s' % errs)

    # ---- one good room
    res = SC.build_room(rows[0], meta, tfiles, RELEASE, None)
    ok(res['ok'], 'the fixture room passes stamp and the static check: %s' % res['problems'])
    ok(res['files'].get('CNAME') == SC.sha(b'spinfixture.example\n'), 'CNAME is the apex domain')
    keep = os.path.join(td, 'kept')
    os.makedirs(keep)
    res = SC.build_room(rows[0], meta, tfiles, RELEASE, keep)
    rd = os.path.join(keep, 'spinfixture')
    site = json.load(open(os.path.join(rd, 'site.json')))
    ok(site['siteId'] == 'spinfixture' and site['domain'] == 'spinfixture.example' and site['accountsOpen'] is True, 'site.json takes the new identity and explicit accountsOpen')
    ok(site['redditCrosspost'] is False and site['stories'] == {'enabled': False} and site['pixel'] is False, 'site.json: reddit off, stories off, pixel off (template values reset)')
    ok(site['features'] == {} and 'redditSr' not in site and 'rail' not in site, 'site.json: template features, redditSr and rail are gone')
    ok(not any(k in site for k in ('darkDefault', 'defaultTheme', 'colorScheme')), 'site.json has no dark default (template dark default dropped)')
    mdjs = open(os.path.join(rd, 'factory-md.js'), encoding='utf-8').read()
    ok("mk('light', 'Light')" in mdjs and "mk('dark', 'Dark')" in mdjs, 'scaffold room ships a Light/Dark toggle from the shell')
    ok("if (_t !== 'dark') _t = 'light';" in mdjs and "return 'light';" in mdjs, 'scaffold room defaults to Light Mode')
    ok(site['preview'] is True and site['robots'] == 'noindex, nofollow' and site['minAge'] == 18, 'site.json: preview noindex, minAge 18')
    ok(site['theme']['accentLight'] == '#885800' and site['theme']['accent'] == '#d4a04a', 'site.json carries the WCAG theme tokens')
    idx = open(os.path.join(rd, 'index.html'), encoding='utf-8').read()
    ok('tplroom' not in idx.lower() and 'spinfixture.example' in idx and 'spinfixture' in idx, 'index.html: template name and domain swapped')
    ok('A fixture room for the plan.' in idx and 'A template tagline.' not in idx, 'index.html: tagline swapped')
    ok('SPINFIXTURE' in idx, 'index.html: upper-case name keeps its case')
    ok('factory-shell.css' in idx and 'factory-md.js' in idx and 'firebase-app-check-compat' in idx, 'index.html is wired by stamp (shell css, md js, app check)')
    ok(open(os.path.join(rd, 'factory.js'), 'rb').read() == RELEASE['factory'], 'factory.js is the pinned release, byte for byte')
    lock = json.load(open(os.path.join(rd, 'FACTORY.lock')))
    ok(lock['room'] == 'spinfixture' and lock['siteId'] == 'spinfixture' and lock['version'] == RELEASE['version'], 'FACTORY.lock names the room and the pinned release')
    ok(os.path.isfile(os.path.join(rd, 'llms.txt')) and 'spinfixture' in open(os.path.join(rd, 'llms.txt')).read(), 'llms.txt is stamped for the new room')
    ok(open(os.path.join(rd, 'CNAME')).read() == 'spinfixture.example\n', 'CNAME file is exactly the apex domain')
    ok(not os.path.exists(os.path.join(rd, 'CNAME.tmp')) and not os.path.exists(os.path.join(rd, '.git')), 'no git metadata is created')
    ok(open(os.path.join(rd, 'takedown.js')).read() == '/* takedown spinfixture */\n', 'takedown.js is carried with the name swapped')
    ok(rows[0]['roomsEntry']['status'] == 'blocked', 'the rooms.json entry itself stays blocked after the local check')

    # ---- failures
    t2 = make_template(os.path.join(td, 'tpl_noscripts'), scripts=False)
    m2, f2, _ = SC.read_template(t2)
    r2 = SC.build_room(rows[0], m2, f2, RELEASE, None)
    ok(not r2['ok'] and any(p.startswith('stamp:') for p in r2['problems']), 'a template without the factory.js tag fails through stamp')
    t3 = make_template(os.path.join(td, 'tpl_resid'), extra_index='<p>Cached copy of tplroomsid text.</p>')
    s3 = json.load(open(os.path.join(t3, 'site.json')))
    s3['siteId'] = 'tplroomsid'
    json.dump(s3, open(os.path.join(t3, 'site.json'), 'w'))
    m3, f3, _ = SC.read_template(t3)
    r3 = SC.build_room(rows[0], m3, f3, RELEASE, None)
    ok(not r3['ok'] and any('template residue' in p for p in r3['problems']), 'a leftover template siteId fails as template residue')
    ok(SC.read_template(os.path.join(td, 'nope'))[2], 'a missing template dir is refused')
    t4 = make_template(os.path.join(td, 'tpl_link'))
    os.remove(os.path.join(t4, 'styles.css'))
    os.symlink(os.path.join(t4, 'index.html'), os.path.join(t4, 'styles.css'))
    ok(SC.read_template(t4)[2], 'a symlinked template file is refused')
    t5 = make_template(os.path.join(td, 'tpl_nostyle'))
    os.remove(os.path.join(t5, 'styles.css'))
    ok(any('styles.css' in x for x in SC.read_template(t5)[2]), 'a template without styles.css is refused')

    # ---- plan trust
    edited = json.loads(json.dumps(plan))
    edited['rooms'][0]['roomsEntry']['status'] = 'ready'
    ok(SC.trusted_rows(edited)[1] and 'edited' in SC.trusted_rows(edited)[1][0], 'a plan whose rooms.json entry was edited is refused')
    edited = json.loads(json.dumps(plan))
    edited['rooms'][0]['domain'] = STATE['rooms'][0]['domain']
    ok(SC.trusted_rows(edited)[1], 'a plan edited onto a live domain is refused')
    ok(SC.trusted_rows({'schema': 'x'})[1] and SC.trusted_rows({})[1], 'a non-plan is refused')
    ok(SC.trusted_rows(dict(plan, valid=False))[1], 'a plan marked invalid is refused')
    bad_theme = json.loads(json.dumps(plan))
    bad_theme['rooms'][0]['theme']['accentLight'] = '#bbbbbb'
    ok(SC.trusted_rows(bad_theme)[1], 'a plan with a low-contrast theme is refused')

    # ---- selection
    many = make_plan([room('spinfix%02d.example' % i) for i in range(12)], batch_size=5)
    rws, _ = SC.trusted_rows(many)
    ok([len(SC.select(rws, many, [], b)[0]) for b in (1, 2, 3)] == [5, 5, 2], 'batches select 5, 5 and 2 rooms')
    ok(SC.select(rws, many, [], 4)[1] and SC.select(rws, many, [], 0)[1], 'a batch out of range is refused')
    ok(SC.select(rws, many, ['spinfix03'], None)[0][0]['room'] == 'spinfix03', '--room selects one room')
    ok(SC.select(rws, many, ['nope'], None)[1] and SC.select(rws, many, [], None)[1] and SC.select(rws, many, ['spinfix03'], 1)[1],
       'unknown room, no selector and both selectors are refused')

    # ---- CLI
    plan_path = os.path.join(td, 'plan.json')
    json.dump(plan, open(plan_path, 'w'))
    exe = [sys.executable, os.path.join(ROOT, 'tools', 'scaffold_room.py'), '--plan', plan_path, '--template', tpl]
    git_before = subprocess.run(['git', 'status', '--porcelain', '--ignored'], cwd=ROOT, capture_output=True, text=True).stdout
    c = subprocess.run(exe + ['--batch', '1'], capture_output=True, text=True)
    ok(c.returncode == 0 and 'PASS spinfixture' in c.stdout and 'nothing written' in c.stdout, 'cli: dry run passes and writes nothing: %s' % (c.stdout + c.stderr)[-300:])
    ok(not os.path.exists(os.path.join(td, 'cli_out')), 'cli: no output dir appears on a dry run')
    out = os.path.join(td, 'cli_out')
    c = subprocess.run(exe + ['--batch', '1', '--write', '--out', out], capture_output=True, text=True)
    ok(c.returncode == 0 and os.path.isfile(os.path.join(out, 'spinfixture', 'CNAME')), 'cli: --write keeps the room under --out')
    c = subprocess.run(exe + ['--batch', '1', '--write', '--out', out], capture_output=True, text=True)
    ok(c.returncode == 2 and 'already exists' in c.stderr, 'cli: an existing room dir is never overwritten')
    c = subprocess.run(exe + ['--batch', '1', '--write'], capture_output=True, text=True)
    ok(c.returncode == 2 and 'needs --out' in c.stderr, 'cli: --write without --out is refused')
    c = subprocess.run(exe + ['--batch', '1', '--write', '--out', os.path.join(ROOT, 'scaffold-should-not-exist')], capture_output=True, text=True)
    ok(c.returncode == 2 and not os.path.exists(os.path.join(ROOT, 'scaffold-should-not-exist')), 'cli: --out inside the repo (not spinup/out) is refused')
    c = subprocess.run(exe, capture_output=True, text=True)
    ok(c.returncode == 2, 'cli: no --room or --batch is refused')
    git_after = subprocess.run(['git', 'status', '--porcelain', '--ignored'], cwd=ROOT, capture_output=True, text=True).stdout
    ok(git_before == git_after, 'cli: the repo is untouched')
    ok(SR.load(SI.ROOMS) == json.load(open(SI.ROOMS)) and len(SR.load(SI.ROOMS)['rooms']) == len(STATE['rooms']), 'cli: rooms.json is untouched')

    # ---- real markup smoke: the committed gpchat fixture as the template
    gp = os.path.join(td, 'gp')
    os.makedirs(gp)
    for n in ('index.html', 'styles.css', 'site.json'):
        shutil.copyfile(os.path.join(ROOT, 'test', 'fixtures', 'gpchat', n), os.path.join(gp, n))
    open(os.path.join(gp, 'CNAME'), 'w').write('gpchat.com\n')
    mg, fg, eg = SC.read_template(gp)
    ok(not eg, 'the gpchat fixture reads as a template')
    rg = SC.build_room(rows[0], mg, fg, RELEASE, None)
    ok(not [p for p in rg['problems'] if p.startswith('stamp:') or 'residue' in p], 'real room markup: stamp has no blockers and no template residue: %s' % rg['problems'][:3])

    # ---- checklist
    crow = plan['rooms'][0]
    steps = CL.room_steps(crow, seed_tool_present=True)
    ok(len(steps) >= 10 and {w for w, _ in steps} == {'AGENT', 'OWNER'}, 'checklist has agent and owner steps')
    text = '\n'.join(t for _, t in steps)
    for needle in ('jebbdykstra99/spinfixture', 'CNAME', '185.199.108.153', 'Authorized domains', 'config/allowedSites/sites/spinfixture',
                   'seed_allowed_sites.py', 'Featured Today', 'Key 1', 'blocked'):
        ok(needle in text, 'checklist mentions %s' % needle)
    ok('not in this checkout' in '\n'.join(t for _, t in CL.room_steps(crow, seed_tool_present=False)), 'checklist says so when the seed tool is absent')
    ok(all(w == 'OWNER' for w, t in steps if any(k in t for k in ('Create the GitHub repo', 'DNS at the registrar', 'Authorized domains', 'Merge the data PR'))),
       'every live write is an OWNER step')
    md = CL.render_md(plan['rooms'], True)
    ok(md.startswith('# Spin-up checklist (1 room)') and '[ ]' in md, 'markdown renders')
    r, e = CL.load_rows(plan, [], 1)
    ok(len(r) == 1 and not e, 'checklist loads batch 1')
    ok(CL.load_rows(plan, [], 9)[1] and CL.load_rows(plan, [], None)[1] and CL.load_rows(plan, ['zzz'], None)[1], 'checklist refuses a bad selection')
    evil = json.loads(json.dumps(plan))
    evil['rooms'][0]['domain'] = 'a.example; rm -rf x'
    ok(CL.load_rows(evil, [], 1)[1], 'checklist refuses a domain with shell characters')
    ok(CL.load_rows(dict(plan, valid=False), [], 1)[1], 'checklist refuses an invalid plan')
    before = sorted(os.listdir(td))
    c = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'spinup_checklist.py'), '--plan', plan_path, '--batch', '1'], capture_output=True, text=True)
    ok(c.returncode == 0 and '## spinfixture' in c.stdout and sorted(os.listdir(td)) == before, 'cli: checklist prints and writes nothing')
    c = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'spinup_checklist.py'), '--plan', plan_path, '--room', 'spinfixture', '--format', 'json'],
                       capture_output=True, text=True)
    ok(c.returncode == 0 and json.loads(c.stdout)[0]['room'] == 'spinfixture', 'cli: json format parses')

print('\n%d failed' % len(fails) if fails else '\nall scaffold_room tests ok')
sys.exit(1 if fails else 0)
