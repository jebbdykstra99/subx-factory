#!/usr/bin/env python3
"""Stamp one room repo with the current factory release.

  python3 tools/stamp.py --room 27chat --repo-dir /path/to/27chat [--dry-run] [--json out.json] [--force-blocked]

Writes (inside --repo-dir, never pushes, never touches git history):
  factory.js            = factory/factory.js (identical bytes in every room; core, byte budget tools/check_budget.sh)
  factory-gp.js         = factory/factory-gp.js, only when site.json asks for gp features or the F1 rail (see needed_optins)
  factory-rail.js       = factory/factory-rail.js, only for NWS / CWF / BART live rails
  factory-reports.js    = factory/factory-reports.js, only when site.json features.reportLoop is true (A9 report loop)
  factory-featured.js   = factory/factory-featured.js, only when site.json has a featured block (pins + Our articles;
                          no Show more; that lives in factory-more.js). Load before factory.js via __subxPlugins.
  factory-hero.js       = factory/factory-hero.js, only when site.json has heroImages. Load before factory.js.
                          (opt-in files load before factory.js; index.html gets/loses their <script> tags to match)
  factory-md.js         = factory/factory-md.js, always, immediately after factory.js
  factory-more.js       = factory/factory-more.js, always, after factory-md.js (Show more on every feed)
  factory-discover.js   = factory/factory-discover.js, always, after factory-more.js (right rail: More SubX rooms, Active in
                          this room, legal footer; bottom-anchored sticky rail)
  rooms-directory.json  = factory/rooms-directory.json, always, same folder as factory-discover.js (first-party data it reads)
  factory-shell.css     = factory/styles.css, always, linked after styles.css
  index.html            = factory.js?v=N+1, and site.json?v=M+1 (preload + every data-site) when site.json changes
  site.json             = deep-merge of rooms.json features / skin / sitePatch (room copy moves out of JS),
                          plus the room's explicit rooms.json accountsOpen (true = sign-ups open, false = closed)
  FACTORY.lock          = release version + sha256 of factory.js and the room-pinned styles.css
  assets/whomark/       = assets/whomark/ (sprite.svg, whomark.js, badge PNGs), only when site.json "whoMark": true;
                          index.html gets <script src="/assets/whomark/whomark.js?v=<sprite hash>"> before factory.js.
                          Off (default) = tag and folder removed. A mark-family swap reaches rooms through this, no per-room edits.

Refuses (exit 2) when:
  - the rooms.json entry has no explicit boolean accountsOpen (every room, including a brand-new one, must say
    true or false; a missing value is a hard error, never a default), or sitePatch / site.json contradict it,
  - the room is status "blocked" in rooms.json (unless --force-blocked, for dry-runs only),
  - site.json siteId differs from rooms.json,
  - the room's current factory.js has functions the release lacks and they are not listed in rooms.json allowLoss
    (that is the "unlisted difference" lock; record it in EXCEPTIONS.md + rooms.json first). v1.2.11 rooms that
    carried function addon() list it in allowLoss: sign-in already loads from factory.js, and featured/hero load
    from stamped script tags,
  - the room has an extra .js file that is not in keepFiles (e.g. a new gate.js).
Exit 0 = stamped (or would stamp, with --dry-run). The report lists risky diffs for the PR body.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile, datetime
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from fnsplit import split

def sha(b): return hashlib.sha256(b).hexdigest()
def rd(p): return open(p, 'rb').read()
def fns(src): return [k for k, _ in split(src) if not k.startswith('#')]
OPTIN = ('factory-gp.js', 'factory-rail.js', 'factory-reports.js', 'factory-featured.js', 'factory-hero.js')
ALWAYS_JS = ('factory-md.js', 'factory-more.js', 'factory-discover.js')  # after factory.js; every Shared Shell room
DATA_FILES = ('rooms-directory.json',)  # first-party data an always-on file reads; copied next to it, never a script tag
KNOWN_JS = ('factory.js', 'app.js', 'factory-signin.js') + OPTIN + ALWAYS_JS
GP_FEATURES = ('watchlist', 'topicFollow', 'sessionSeeds')

def needed_optins(site):
    """Opt-in files a room needs, from its (stamped) site.json. Mirrors the core: features + rail.kind / railUsesNws."""
    feats = site.get('features') or {}; rail = site.get('rail') or {}; kind = rail.get('kind') or ''
    need = []
    if any(feats.get(k) is True for k in GP_FEATURES) or kind == 'f1-calendar': need.append('factory-gp.js')
    if kind in ('nws-forecast', 'nws-cwf', 'bart-bsa') or rail.get('forecastUrl') or (rail.get('lat') is not None and rail.get('lon') is not None):
        need.append('factory-rail.js')
    if feats.get('reportLoop') is True: need.append('factory-reports.js')
    if isinstance(site.get('featured'), dict): need.append('factory-featured.js')
    if isinstance(site.get('heroImages'), dict): need.append('factory-hero.js')
    return need

def load_release(root, version):
    rel = {'factory': rd(os.path.join(root, 'factory', 'factory.js')), 'version': version, 'optin': {}}
    for f in OPTIN + ALWAYS_JS: rel['optin'][f] = rd(os.path.join(root, 'factory', f))
    rel['signin'] = rd(os.path.join(root, 'factory', 'factory-signin.js'))
    rel['data'] = {f: rd(os.path.join(root, 'factory', f)) for f in DATA_FILES}
    rel['shell_css'] = rd(os.path.join(root, 'factory', 'styles.css'))
    return rel

def wire_optins(idx, need, fv):
    """Drop old opt-in <script> lines (including a leftover defer tag), then put the needed ones right before factory.js (same indent, same ?v=)."""
    idx = re.sub(r'[ \t]*<script src="factory-(?:gp|rail|reports|featured|hero)\.js[^"]*"[^>]*></script>\n', '', idx)
    m = re.search(r'^([ \t]*)<script src="factory\.js\?v=', idx, re.M)
    if not m or not need: return idx
    tags = ''.join('%s<script src="%s?v=%s"></script>\n' % (m.group(1), f, fv) for f in need)
    return idx[:m.start()] + tags + idx[m.start():]

def wire_always(idx, fv):
    """factory-md.js, factory-more.js, then factory-discover.js immediately after the factory.js <script> (same indent, same ?v=)."""
    idx = re.sub(r'[ \t]*<script src="factory-(?:md|more|discover)\.js[^"]*"[^>]*></script>\n', '', idx)
    m = re.search(r'^([ \t]*<script src="factory\.js\?v=[^"]*"[^>]*></script>\n)', idx, re.M)
    if not m or fv is None: return idx
    indent = re.match(r'[ \t]*', m.group(1)).group(0)
    tags = ''.join('%s<script src="%s?v=%s"></script>\n' % (indent, f, fv) for f in ALWAYS_JS)
    return idx[:m.end()] + tags + idx[m.end():]

LEGAL_FOOTER = (
    '<footer class="legal-footer" role="contentinfo" aria-label="Legal">\n'
    '  <a href="/terms.html">Terms</a> · <a href="/privacy.html">Privacy</a> ·\n'
    '  <a href="/report.html">Report</a> · <a href="/guidelines.html">Guidelines</a>\n'
    '</footer>\n'
)

def stamp_shell_attr(raw):
    """data-subx-shell="1" on <html> so a static page matches the shell CSS without factory-md.js."""
    if re.search(r'<html\b[^>]*\bdata-subx-shell\b', raw, re.I):
        return raw
    return re.sub(r'<html\b', '<html data-subx-shell="1"', raw, count=1, flags=re.I)

def ensure_legal_footer(raw):
    """A .legal-doc page with no bar gets the stamped footer, including gpchat's static pages."""
    if 'legal-footer' in raw or 'legal-doc' not in raw:
        return raw
    if not re.search(r'</body>', raw, re.I):
        return raw
    return re.sub(r'</body>', LEGAL_FOOTER + '</body>', raw, count=1, flags=re.I)

def strip_dead_bar_style(raw):
    """Drop the old inline bar pad. The shell clears the last line itself."""
    def repl(m):
        body = re.sub(r'\s+', '', m.group(1))
        if 'legal-footer{' in body or 'bottom:34px' in body:
            return ''
        return m.group(0)
    return re.sub(r'[ \t]*<style\b[^>]*>(.*?)</style>\n?', repl, raw, flags=re.I | re.S)

def wire_legal_pages(repo, fv):
    """Every legal page, including 404.html, loads factory-shell.css and carries data-subx-shell="1"."""
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d not in ('.git', 'node_modules')]
        for name in filenames:
            if not name.endswith('.html'): continue
            path = os.path.join(dirpath, name)
            raw = open(path, encoding='utf-8').read()
            if 'legal-footer' not in raw and 'legal-doc' not in raw: continue
            href = os.path.relpath(os.path.join(repo, 'factory-shell.css'), dirpath).replace(os.sep, '/')
            wired = stamp_shell_attr(wire_shell_css(ensure_legal_footer(strip_dead_bar_style(raw)), fv, href))
            if wired != raw: open(path, 'w', encoding='utf-8').write(wired)

def wire_shell_css(idx, fv, href='factory-shell.css'):
    """factory-shell.css after the room styles.css link. href may be ../factory-shell.css for a nested page.
    A page with a legal footer and no styles.css link (the 404 redirect stub) gets the link in head.
    The link stays on an existing line so a restamp does not shift finding line numbers."""
    if fv is None: return idx
    if re.search(r'href="(?:\.\./)*factory-shell\.css(?:\?v=\d+)?"', idx):
        return re.sub(r'href="(?:\.\./)*factory-shell\.css(?:\?v=\d+)?"', 'href="%s?v=%s"' % (href, fv), idx, count=1)
    m = re.search(r'^([ \t]*<link rel="stylesheet" href="(?:\.\./)*styles\.css[^"]*"[^>]*>)', idx, re.M)
    if m:
        tag = ' <link rel="stylesheet" href="%s?v=%s">' % (href, fv)
        return idx[:m.end()] + tag + idx[m.end():]
    if 'legal-footer' not in idx: return idx
    hm = re.search(r'</head>', idx, re.I)
    if not hm: return idx
    tag = '<link rel="stylesheet" href="%s?v=%s">' % (href, fv)
    return idx[:hm.start()] + tag + idx[hm.start():]

WHOMARK = os.path.join(ROOT, 'assets', 'whomark')
WHOMARK_FILES = lambda: sorted(f for f in os.listdir(WHOMARK) if f == 'sprite.svg' or f == 'whomark.js' or f.endswith('.png'))

def wire_whomark(idx, on):
    """whoMark: one <script> before the opt-ins/factory.js when site.json whoMark is true; ?v= = sprite+js hash (cache bust on swap)."""
    idx = re.sub(r'[ \t]*<script src="/assets/whomark/whomark\.js[^"]*"></script>\n', '', idx)
    m = re.search(r'^([ \t]*)<script src="factory(?:-gp|-rail)?\.js\?v=', idx, re.M)
    if not on or not m: return idx
    v = sha(rd(os.path.join(WHOMARK, 'whomark.js')) + rd(os.path.join(WHOMARK, 'sprite.svg')))[:10]
    return idx[:m.start()] + '%s<script src="/assets/whomark/whomark.js?v=%s"></script>\n' % (m.group(1), v) + idx[m.start():]


LLMS_TPL = os.path.join(ROOT, 'factory', 'llms.txt')

def render_llms_txt(entry, site):
    tpl = rd(LLMS_TPL).decode('utf-8')
    room = entry['room']
    dom = site.get('domain') or (room + '.com')
    tag = (site.get('tagline') or site.get('subtitle') or site.get('title') or room).strip().rstrip('.')
    age = str(site.get('minAge') or 18)
    url = 'https://%s/' % dom
    return (tpl.replace('{{ROOM}}', room)
               .replace('{{TAGLINE}}', tag)
               .replace('{{MIN_AGE}}', age)
               .replace('{{ROOM_URL}}', url)).encode('utf-8')

DEAD = ['app.js', 'firestore.rules', 'storage.rules', 'firebase.indexes.json', 'RULES.md', 'nest_stubs.py']

def deep_merge(dst, src):
    for k, v in src.items():
        if k == '_dropKeys': continue
        if isinstance(v, dict) and isinstance(dst.get(k), dict): deep_merge(dst[k], v)
        else: dst[k] = v
    for k in src.get('_dropKeys', []): dst.pop(k, None)

class AccountsOpenMissing(Exception): pass

def require_accounts_open(entry):
    """Every rooms.json entry must carry an explicit boolean accountsOpen (Juno, 2026-10-22: no room opens by omission)."""
    v = entry.get('accountsOpen')
    if not isinstance(v, bool):
        raise AccountsOpenMissing('stamp refused: rooms.json room %r has %s accountsOpen. Set "accountsOpen": true (sign-ups open) or '
                                  'false (closed) on the room entry before stamping.' % (entry.get('room'), 'no' if v is None else 'a non-boolean (%r)' % (v,)))
    return v

def stamp(entry, release, repo, dry):
    acc = require_accounts_open(entry)
    rep = {'room': entry['room'], 'cluster': entry['cluster'], 'status': entry['status'], 'blockers': [], 'risks': [], 'cleanup': [], 'changes': []}
    old_js = rd(os.path.join(repo, 'factory.js')).decode()
    rel_js = release['factory'].decode()
    site_p = os.path.join(repo, 'site.json'); site_raw = rd(site_p).decode(); site = json.loads(site_raw)
    if site.get('siteId') != entry['siteId']:
        rep['blockers'].append('siteId mismatch: site.json %r vs rooms.json %r' % (site.get('siteId'), entry['siteId']))
    rel_fns = set(fns(rel_js))
    for f in OPTIN: rel_fns |= set(fns(release['optin'][f].decode()))
    lost = [f for f in fns(old_js) if f not in rel_fns]
    unl = [f for f in lost if f not in entry.get('allowLoss', [])]
    if unl: rep['blockers'].append('%d room-only functions would be deleted (not in allowLoss): %s' % (len(unl), ', '.join(unl[:12]) + (' …' if len(unl) > 12 else '')))
    if entry['status'] == 'blocked': rep['blockers'].insert(0, 'rooms.json status blocked: ' + '; '.join(entry.get('waitFor', [])))
    extra_js = sorted(f for f in os.listdir(repo) if f.endswith('.js') and f not in KNOWN_JS)
    for f in extra_js:
        if f not in entry.get('keepFiles', []): rep['blockers'].append('unlisted extra file %s (add to keepFiles + EXCEPTIONS.md)' % f)
    rep['cleanup'] = [f for f in DEAD if os.path.exists(os.path.join(repo, f))]
    # risky diffs (user-visible)
    if 'AIza' in old_js: rep['risks'].append('hosted config replaces inline AIza key (runtime fetch of subx-skins.web.app/firebase-web-config.json)')
    if 'function sendPixel' not in old_js and entry['sitePatch'].get('pixel') is not False: rep['risks'].append('visit pixel NEW for this room')
    if 'function overlayCfg' not in old_js:
        rep['risks'].append('rail overlay code new' + (' and ENABLED by site.json' if (site.get('rail') or {}).get('overlay', {}).get('enabled') else ' (dormant: rail.overlay not enabled)'))
    if 'rateLimits' not in old_js: rep['risks'].append('write guards: posts/DMs now batch rateLimits; requires Firestore rules step 1 published BEFORE merge')
    if '.user\'' in old_js or 'LS_USER' in old_js: rep['changes'].append('localStorage keys -> subx.user/subx.likes (one-time migration from legacy keys)')
    if any(entry['features'].values()): rep['risks'].append('features ON: ' + ', '.join(k for k, v in entry['features'].items() if v))
    if lost and not unl: rep['changes'].append('allowLoss: ' + ', '.join(lost))
    # site.json patch
    new_site = json.loads(site_raw)
    patch = dict(entry.get('sitePatch', {}))
    if entry.get('features'): patch['features'] = entry['features']
    if entry.get('skin'): patch['skin'] = entry['skin']
    if 'accountsOpen' in patch and patch['accountsOpen'] is not acc:
        rep['blockers'].append('sitePatch.accountsOpen %r contradicts rooms.json accountsOpen %r' % (patch['accountsOpen'], acc))
    patch['accountsOpen'] = acc
    if acc and site.get('accounts') == 'closed':
        rep['blockers'].append("site.json accounts:'closed' contradicts rooms.json accountsOpen true (drop the key or set accountsOpen false)")
    deep_merge(new_site, patch)
    if (site.get('stories') or {}).get('enabled') != (new_site.get('stories') or {}).get('enabled'):
        rep['changes'].append('stories.enabled %r -> %r (rooms.json sitePatch.stories; EXCEPTIONS.md E26 for the cobrachat experiment)' % ((site.get('stories') or {}).get('enabled'), (new_site.get('stories') or {}).get('enabled')))
    if site.get('accountsOpen') is not acc: rep['changes'].append('accountsOpen %r -> %r (sign-ups %s)' % (site.get('accountsOpen'), acc, 'open' if acc else 'CLOSED'))
    if new_site.get('minAge') != site.get('minAge'): rep['risks'].append('minAge %s -> %s' % (site.get('minAge'), new_site.get('minAge')))
    if ('redditSr' in site) != ('redditSr' in new_site) or site.get('redditCrosspost') != new_site.get('redditCrosspost'): rep['changes'].append('Reddit flags: redditCrosspost:false, redditSr dropped (README lock R8)')
    site_changed = new_site != site
    indent = 2
    new_site_raw = json.dumps(new_site, indent=indent, ensure_ascii=False) + ('\n' if site_raw.endswith('\n') else '')
    # index.html cache-busts
    idx_p = os.path.join(repo, 'index.html'); idx = rd(idx_p).decode()
    m = re.search(r'factory\.js\?v=(\d+)', idx)
    if not m: rep['blockers'].append('index.html has no factory.js?v=N'); fv = None
    else:
        fv = int(m.group(1)) + 1; idx = re.sub(r'factory\.js\?v=\d+', 'factory.js?v=%d' % fv, idx)
    if site_changed:
        sm = re.search(r'site\.json\?v=(\d+)', idx)
        if sm: idx = re.sub(r'site\.json\?v=\d+', 'site.json?v=%d' % (int(sm.group(1)) + 1), idx)
    need = needed_optins(new_site)
    if fv is not None:
        idx = wire_optins(idx, need, fv)
        idx = wire_always(idx, fv)
        idx = wire_shell_css(idx, fv)
    rep['optin'] = need
    wm = new_site.get('whoMark') is True
    idx = wire_whomark(idx, wm)
    if wm: rep['changes'].append('whoMark on: assets/whomark/ + whomark.js script tag')
    llms_p = os.path.join(repo, 'llms.txt')
    stamp_llms = (new_site.get('stampLlmsTxt') is True) or (not os.path.exists(llms_p))
    llms_bytes = render_llms_txt(entry, new_site) if stamp_llms else rd(llms_p)
    if stamp_llms and (not os.path.exists(llms_p) or rd(llms_p) != llms_bytes):
        rep['changes'].append('llms.txt stamped from factory/llms.txt')
    if need: rep['changes'].append('opt-in files: ' + ', '.join(need))
    for needed in ('firebase-app-check-compat', 'firebase-storage-compat'):
        if needed not in idx: rep['blockers'].append('index.html lacks %s script' % needed)
    styles = rd(os.path.join(repo, 'styles.css')) if os.path.exists(os.path.join(repo, 'styles.css')) else b''
    lock = {'factory': 'jebbdykstra99/subx-factory', 'version': release['version'], 'room': entry['room'], 'siteId': entry['siteId'],
            'files': dict([('factory.js', sha(release['factory'])), ('factory-signin.js', sha(release['signin']))] + [(f, sha(release['optin'][f])) for f in list(need) + list(ALWAYS_JS)] + [(f, sha(release['data'][f])) for f in DATA_FILES] + [('styles.css', sha(styles)), ('factory-shell.css', sha(release['shell_css']))]
                          + ([('assets/whomark/' + f, sha(rd(os.path.join(WHOMARK, f)))) for f in WHOMARK_FILES()] if wm else [])),
            'keepFiles': entry.get('keepFiles', []), 'exceptions': 'see subx-factory EXCEPTIONS.md',
            'stampedAt': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
    rep['ok'] = not rep['blockers']
    if not dry and rep['ok']:
        open(os.path.join(repo, 'factory.js'), 'wb').write(release['factory'])
        for f in OPTIN:
            fp = os.path.join(repo, f)
            if f in need: open(fp, 'wb').write(release['optin'][f])
            elif os.path.exists(fp): os.remove(fp)
        for f in ALWAYS_JS:
            open(os.path.join(repo, f), 'wb').write(release['optin'][f])
        for f in DATA_FILES:
            open(os.path.join(repo, f), 'wb').write(release['data'][f])
        open(os.path.join(repo, 'factory-shell.css'), 'wb').write(release['shell_css'])
        open(os.path.join(repo, 'factory-signin.js'), 'wb').write(release['signin'])
        wd = os.path.join(repo, 'assets', 'whomark')
        if wm:
            if os.path.isdir(wd): shutil.rmtree(wd)
            os.makedirs(wd)
            for f in WHOMARK_FILES(): shutil.copyfile(os.path.join(WHOMARK, f), os.path.join(wd, f))
        elif os.path.isdir(wd):
            shutil.rmtree(wd)
            if not os.listdir(os.path.dirname(wd)): os.rmdir(os.path.dirname(wd))
        open(idx_p, 'w').write(idx)
        if fv is not None: wire_legal_pages(repo, fv)
        if site_changed: open(site_p, 'w').write(new_site_raw)
        if stamp_llms: open(llms_p, 'wb').write(llms_bytes)
        open(os.path.join(repo, 'FACTORY.lock'), 'w').write(json.dumps(lock, indent=2) + '\n')
    rep['factory_v'] = fv
    return rep, (release['factory'], idx, new_site_raw if site_changed else None, lock, {f: release['optin'][f] for f in need})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--room', required=True); ap.add_argument('--repo-dir', required=True)
    ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--force-blocked', action='store_true')
    ap.add_argument('--json')
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(ROOT, 'rooms.json')))
    entry = next((e for e in cfg['rooms'] if e['room'] == a.room), None)
    if not entry: sys.exit('room not in rooms.json: ' + a.room)
    try: require_accounts_open(entry)
    except AccountsOpenMissing as e: print('ERROR: %s' % e, file=sys.stderr); sys.exit(2)
    release = load_release(ROOT, cfg['version'])
    if a.force_blocked and not a.dry_run: sys.exit('--force-blocked is for --dry-run only')
    rep, _ = stamp(entry, release, a.repo_dir, a.dry_run)
    if a.force_blocked and entry['status'] == 'blocked': pass
    if a.json: json.dump(rep, open(a.json, 'w'), indent=2)
    print(json.dumps(rep, indent=2))
    sys.exit(0 if rep['ok'] else 2)

if __name__ == '__main__':
    main()
