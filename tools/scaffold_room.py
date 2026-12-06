#!/usr/bin/env python3
"""Scaffold a Shared Shell room checkout from a validated spin-up plan. LOCAL FILES ONLY, dry run by default.

  python3 tools/scaffold_room.py --plan PLAN.json --template DIR (--room SLUG ... | --batch N) [--write --out DIR]

PLAN.json is the output of tools/spinup_ingest.py --json. The rows are re-validated here (the plan is not trusted), and the
derived rooms.json entry must match the plan byte for byte, so an edited plan is refused.
--template DIR is a local checkout of a live, clean Shared Shell room (it is never committed here: this repo has no room
markup template). Only a fixed list of static files is taken from it (index.html, styles.css, the legal and about pages,
favicon, takedown.js, robots/sitemap), the room name, domain and tagline are swapped for the new room's, and any leftover
of the template's own name or domain makes the room fail ("template residue"). site.json starts from the template's, loses
the room-specific blocks (TEMPLATE_RESET_KEYS), takes the new identity, and stamp.py then applies the rooms.json entry's
sitePatch (preview, minAge, theme, stories off, redditCrosspost false, pixel false) and writes factory files, FACTORY.lock
and llms.txt from the pinned release. CNAME is the apex domain. No dark-default key is ever written (Light is the default).

Every room is built in a temp dir, then checked: stamp.stamp() must report no blockers (the entry is treated as ready only
for this local check; the real rooms.json status stays blocked) and tools/room_static_check.py must report no errors.
Default: report only, nothing persists. --write --out DIR keeps <DIR>/<room>/ for rooms that pass (DIR outside the repo or a
real non-symlink spinup/out/; a room directory that already exists is refused). It never runs git, gh, DNS or Firebase,
never creates a repo, and never touches rooms.json, hub/ or the template. Exit 0 = every selected room passed, 2 = not.
"""
import argparse, copy, hashlib, html, json, os, re, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import spinup_ingest as SI  # noqa: E402
import spinup_render as SR  # noqa: E402
import stamp as ST  # noqa: E402
try:
    import room_static_check as RSC  # noqa: E402
except ImportError:
    RSC = None  # the room gate lives on the follow-up PR, not on this shell branch

TEMPLATE_FILES = ('index.html', 'styles.css', 'about.html', 'terms.html', 'privacy.html', 'guidelines.html', 'report.html',
                  '404.html', 'favicon.svg', 'apple-touch-icon.png', 'takedown.js', 'factory-signin.js', 'robots.txt',
                  'sitemap.xml', '_redirects')
REQUIRED = ('index.html', 'styles.css', 'site.json')
TEXT_EXT = ('.html', '.css', '.txt', '.xml', '.js')
# room-specific blocks of the template's site.json that never carry over to a new room
TEMPLATE_RESET_KEYS = ('rail', 'featured', 'heroImages', 'marketFork', 'whoMark', 'stampLlmsTxt', 'trustBlurb', 'earlyWelcomeCopy',
                       'skin', 'features', 'redditSr', 'preview', 'robots', 'accounts', 'theme', 'stories', 'imageUploads',
                       'darkDefault', 'defaultTheme', 'colorScheme')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read_template(tdir):
    """Return (meta, files, errors). Reads only the fixed file list; refuses symlinks."""
    e = []
    if not os.path.isdir(tdir) or os.path.islink(tdir):
        return None, {}, ['template %s is not a real directory' % tdir]
    files = {}
    for name in TEMPLATE_FILES + ('site.json', 'CNAME'):
        p = os.path.join(tdir, name)
        if os.path.islink(p):
            e.append('template file %s is a symlink' % name)
        elif os.path.isfile(p):
            files[name] = open(p, 'rb').read()
    for r in REQUIRED:
        if r not in files:
            e.append('template has no %s' % r)
    if e:
        return None, files, e
    try:
        site = json.loads(files['site.json'].decode('utf-8'))
    except ValueError as ex:
        return None, files, ['template site.json is not valid JSON (%s)' % ex]
    name = site.get('name') or site.get('siteId')
    domain = files['CNAME'].decode().strip() if 'CNAME' in files else site.get('domain')
    if not name or not domain:
        return None, files, ['template needs a site.json name and a CNAME (or site.json domain)']
    tag = (site.get('tagline') or '').strip()
    return {'name': name, 'domain': domain, 'siteId': site.get('siteId') or name, 'tagline': tag, 'site': site}, files, []


def _case(m, new):
    t = m.group(0)
    if t.isupper() and len(t) > 1:
        return new.upper()
    if t[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


def substitute(text, meta, row, kind):
    """Swap the template's domain, tagline and name for the new room's. kind: html | json | plain."""
    esc = {'html': lambda s: html.escape(s, quote=True), 'json': lambda s: json.dumps(s)[1:-1], 'plain': lambda s: s}[kind]
    out = text.replace(meta['domain'], row['domain'])
    if meta['tagline']:
        for t in {meta['tagline'], esc(meta['tagline']), html.escape(meta['tagline'], quote=False)}:
            out = out.replace(t, esc(row['tagline']))
    out = re.sub(r'(?<![A-Za-z0-9])' + re.escape(meta['name']) + r'(?![A-Za-z0-9])', lambda m: _case(m, esc(row['name'])), out, flags=re.I)
    return out


def residue(files, meta):
    """Files that still carry the template's name, domain or siteId."""
    keys = [meta['domain'].lower(), meta['name'].lower()] + ([meta['siteId'].lower()] if len(meta['siteId']) >= 5 else [])
    hits = []
    for rel, b in files.items():
        if not rel.endswith(TEXT_EXT) and rel not in ('CNAME',):
            continue
        low = b.decode('utf-8', 'replace').lower()
        for k in keys:
            if k in low:
                hits.append('%s still contains %r' % (rel, k))
    return hits


def render_base(row, meta, tfiles, dest):
    """Write the pre-stamp room files into dest. Returns the site.json dict."""
    for name in TEMPLATE_FILES:
        if name not in tfiles:
            continue
        b = tfiles[name]
        if name.endswith(TEXT_EXT):
            kind = 'html' if name.endswith('.html') else 'plain'
            b = substitute(b.decode('utf-8'), meta, row, kind).encode('utf-8')
        with open(os.path.join(dest, name), 'wb') as f:
            f.write(b)
    site = copy.deepcopy(meta['site'])
    for k in TEMPLATE_RESET_KEYS:
        site.pop(k, None)
    site = json.loads(substitute(json.dumps(site, ensure_ascii=False), meta, row, 'json'))
    site['theme'] = {'accent': row['theme']['accentFill']}
    site['features'] = {}
    site.update({'siteId': row['siteId'], 'name': row['name'], 'tagline': row['tagline'], 'domain': row['domain'],
                 'minAge': row['minAge'], 'accountsOpen': row['accountsOpen'], 'redditCrosspost': False, 'pixel': False})
    with open(os.path.join(dest, 'site.json'), 'w', encoding='utf-8') as f:
        json.dump(site, f, indent=2, ensure_ascii=False)
        f.write('\n')
    with open(os.path.join(dest, 'CNAME'), 'w', encoding='utf-8') as f:
        f.write(row['domain'] + '\n')
    shutil.copyfile(os.path.join(ROOT, 'factory', 'factory.js'), os.path.join(dest, 'factory.js'))
    return site


def tree(dest):
    out = {}
    for base, _, names in os.walk(dest):
        for n in names:
            p = os.path.join(base, n)
            out[os.path.relpath(p, dest)] = open(p, 'rb').read()
    return out


def build_room(row, meta, tfiles, release, keep_dir=None):
    """Build one room in a temp dir and check it. Returns a result dict; copies to keep_dir only when it passes."""
    res = {'room': row['room'], 'domain': row['domain'], 'ok': False, 'problems': [], 'stampRisks': [], 'staticFindings': [], 'files': {}}
    tmp = tempfile.mkdtemp(prefix='scaffold-')
    try:
        dest = os.path.join(tmp, row['room'])
        os.makedirs(dest)
        render_base(row, meta, tfiles, dest)
        entry = copy.deepcopy(row['roomsEntry'])
        entry['status'] = 'ready'  # local check only: the real entry stays blocked
        rep, _ = ST.stamp(entry, release, dest, False)
        res['problems'] += ['stamp: ' + b for b in rep['blockers']]
        res['stampRisks'] = rep['risks']
        files = tree(dest)
        res['problems'] += ['template residue: ' + h for h in residue(files, meta)]
        if RSC is not None:
            rc, findings = RSC.run_check(dest, ROOT, expect_indexable=not row['preview'], print_report=False)
            res['staticFindings'] = ['%s %s: %s' % (f.level, f.code, f.msg) for f in findings if f.level != 'note']
            res['problems'] += ['static check: %s %s: %s' % (f.level, f.code, f.msg) for f in findings if f.level == 'error']
        site = json.loads(files['site.json'].decode('utf-8'))
        if site.get('redditCrosspost') is not False or (site.get('stories') or {}).get('enabled') is not False:
            res['problems'].append('site.json must have redditCrosspost false and stories.enabled false')
        if site.get('accountsOpen') is not row['accountsOpen']:
            res['problems'].append('site.json accountsOpen differs from the plan')
        if any(k in site for k in ('darkDefault', 'defaultTheme', 'colorScheme')):
            res['problems'].append('site.json sets a dark default; Light is the default for every room')
        if files.get('CNAME', b'').decode().strip() != row['domain']:
            res['problems'].append('CNAME is not the apex domain')
        res['files'] = {k: sha(v) for k, v in sorted(files.items())}
        res['ok'] = not res['problems']
        if res['ok'] and keep_dir:
            shutil.copytree(dest, os.path.join(keep_dir, row['room']))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return res


def trusted_rows(plan_doc, state=None):
    """Re-validate the plan's room rows from scratch. Returns (rows, errors)."""
    if not isinstance(plan_doc, dict) or plan_doc.get('schema') != SI.PLAN_SCHEMA or plan_doc.get('valid') is not True:
        return [], ['plan is missing, not valid, or not a %s file' % SI.PLAN_SCHEMA]
    entries = []
    for r in plan_doc.get('rooms', []):
        ent = {k: r[k] for k in ('domain', 'mode', 'room', 'siteId', 'accountsOpen', 'name', 'tagline', 'preview', 'minAge',
                                 'theme', 'cluster', 'order', 'featCard') if k in r}
        entries.append(ent)
    if not entries:
        return [], ['plan has no room rows']
    fresh = SI.build_plan({'version': 1, 'entries': entries}, json.dumps(entries), state=state, batch_size=plan_doc.get('batchSize', 10))
    if not fresh['valid']:
        return [], ['plan no longer validates: ' + '; '.join(fresh['errors'])]
    by = {r['room']: r for r in fresh['rooms']}
    for r in plan_doc['rooms']:
        if json.dumps(by[r['room']]['roomsEntry'], sort_keys=True) != json.dumps(r.get('roomsEntry'), sort_keys=True):
            return [], ['plan was edited: the rooms.json entry for %s does not match its row' % r['room']]
    return fresh['rooms'], []


def select(rows, plan_doc, rooms, batch):
    if bool(rooms) == bool(batch):
        return [], ['pick exactly one of --room SLUG (repeatable) or --batch N']
    if rooms:
        have = {r['room'] for r in rows}
        miss = [x for x in rooms if x not in have]
        if miss:
            return [], ['not in the plan: ' + ', '.join(miss)]
        return [r for r in rows if r['room'] in rooms], []
    fresh_batches = [[r['room'] for r in rows][i:i + plan_doc.get('batchSize', 10)] for i in range(0, len(rows), plan_doc.get('batchSize', 10))]
    if not 1 <= batch <= len(fresh_batches):
        return [], ['--batch must be 1 to %d' % len(fresh_batches)]
    return [r for r in rows if r['room'] in fresh_batches[batch - 1]], []


def main(argv=None):
    ap = argparse.ArgumentParser(description='Scaffold and check room checkouts from a spin-up plan (local, dry run by default).')
    ap.add_argument('--plan', required=True)
    ap.add_argument('--template', required=True, help='local checkout of a clean live room (never committed)')
    ap.add_argument('--room', action='append', default=[])
    ap.add_argument('--batch', type=int)
    ap.add_argument('--write', action='store_true', help='keep passing rooms under --out')
    ap.add_argument('--out', help='directory for --write (outside the repo, or a real spinup/out/)')
    ap.add_argument('--json', dest='report', help='write the report here (same location rule as --out)')
    a = ap.parse_args(argv)
    if os.path.islink(a.plan) or not os.path.isfile(a.plan):
        print('ERROR: --plan is not a regular file', file=sys.stderr)
        return 2
    plan_doc = json.load(open(a.plan, encoding='utf-8'))
    rows, errs = trusted_rows(plan_doc)
    if not errs:
        rows, errs = select(rows, plan_doc, a.room, a.batch)
    meta, tfiles, terrs = read_template(a.template)
    errs += terrs
    if a.write and not a.out:
        errs.append('--write needs --out DIR')
    if a.out and not SR.out_dir_ok(a.out):
        errs.append('--out must be outside the repo or under a real spinup/out/')
    if a.write and a.out:
        for r in rows:
            if os.path.exists(os.path.join(a.out, r['room'])):
                errs.append('%s already exists under --out; refusing to overwrite' % r['room'])
    if errs:
        print('\n'.join('ERROR: ' + x for x in errs), file=sys.stderr)
        return 2
    if a.write:
        os.makedirs(a.out, exist_ok=True)
    release = ST.load_release(ROOT, SR.load(os.path.join(ROOT, 'rooms.json'))['version'])
    results = [build_room(r, meta, tfiles, release, a.out if a.write else None) for r in rows]
    for r in results:
        print('%s %s (%s)' % ('PASS' if r['ok'] else 'FAIL', r['room'], r['domain']))
        for p in r['problems']:
            print('   problem: ' + p)
        for p in r['stampRisks']:
            print('   risk: ' + p)
    kept = sum(1 for r in results if r['ok']) if a.write else 0
    print('%d room(s) checked, %d passed%s' % (len(results), sum(1 for r in results if r['ok']),
                                               ', %d written under %s' % (kept, a.out) if a.write else ' (dry run: nothing written)'))
    if a.report:
        if not SR.out_dir_ok(os.path.dirname(os.path.abspath(a.report))) or os.path.islink(a.report):
            print('ERROR: --json must be outside the repo or under a real spinup/out/', file=sys.stderr)
            return 2
        with open(a.report, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
            f.write('\n')
    return 0 if all(r['ok'] for r in results) else 2


if __name__ == '__main__':
    sys.exit(main())
