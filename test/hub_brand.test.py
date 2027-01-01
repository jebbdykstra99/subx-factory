import re
#!/usr/bin/env python3
"""Hub (hub/src -> hub/site) and brand/brand.json: render is reproducible, a dummy rename reaches every page with no
brand literal left, every page carries the go-live robots rules (public hub pages indexed, topics hide-until-active) + strict CSP + footer, and tools/shell_drift.py scores the
hub OK with the CSP rule enforced. Offline; temp dirs only (the hub data files are not refetched)."""
import base64, hashlib, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import brand_render as BR  # noqa: E402
import byline_allow as BYLINE  # noqa: E402

SITE = os.path.join(ROOT, 'hub', 'site')
SRC = os.path.join(ROOT, 'hub', 'src')
BRAND = os.path.join(ROOT, 'brand', 'brand.json')
fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def read(p):
    return open(p, encoding='utf-8').read()


def files(d):
    return sorted(BR.files_under(d))


TEXT = BR.TEXT_EXT
cfg = json.load(open(os.path.join(SRC, 'config.json')))
brand = json.load(open(BRAND))
# B2 (Key 2, 2026-11-04): the shell is self-hosted at /shell/<base>/factory.js as a hub-only fork (header line only, new SRI);
# static (noShell) pages: script-src and connect-src are 'self' only (Round 5: no external request).
# HUB SIGN-IN (2026-11-04): the shell page (index.html) carries CSP_AUTH, pinned here source by source. Every origin
# was found by headless Chrome CSP-violation capture of the real sign-in (Firebase Auth popup, App Check reCAPTCHA v3,
# Firestore). Exact files or exact folders only; no wildcard, no bare Google host.
SHELL_REL = 'shell/%s/factory.js' % cfg['shell']['base']
PIN = '/' + SHELL_REL
CDN_PIN = 'https://cdn.jsdelivr.net/gh/%s@%s/shell/%s/factory.js' % (cfg['shell']['repo'], cfg['shell']['sha'], cfg['shell']['base'])
CSP = "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; font-src 'self'"
CSP_AUTH_SCRIPT = ["'self'", 'https://www.gstatic.com/firebasejs/10.12.2/', 'https://www.google.com/recaptcha/api.js',
                   'https://www.gstatic.com/recaptcha/releases/', 'https://apis.google.com/js/api.js',
                   'https://apis.google.com/_/scs/abc-static/']
CSP_AUTH_CONNECT = ["'self'", 'https://subx-skins.web.app', 'https://identitytoolkit.googleapis.com',
                    'https://securetoken.googleapis.com', 'https://firestore.googleapis.com',
                    'https://content-firebaseappcheck.googleapis.com', 'https://www.google.com/recaptcha/']
CSP_AUTH_FRAME = ["'self'", 'https://subx-skins.firebaseapp.com', 'https://www.google.com/recaptcha/']
CSP_AUTH = ("script-src " + ' '.join(CSP_AUTH_SCRIPT) + "; connect-src " + ' '.join(CSP_AUTH_CONNECT) +
            "; frame-src " + ' '.join(CSP_AUTH_FRAME) + "; object-src 'none'; base-uri 'none'; font-src 'self'")
FB_SDK = ['app', 'app-check', 'auth', 'firestore', 'storage']

# ---- brand.json ----
want_keys = ['name', 'legalEntity', 'primaryDomain', 'shortName', 'tagline', 'takedownEmail', 'topicPathPrefix',
             'reviewerLine', 'taglineOptions', 'contactPhone', 'mailingAddress', 'roomNoun', 'topicNoun',
             'disclosureMark', 'nonAffiliation', 'nonAffiliationGov', 'notAdvice', 'footer', 'logo']
ok(list(brand) == want_keys, 'brand.json has the 19 keys (the previous 18 plus logo), in order, and no _draft (%s)' % list(brand))
ok(brand['nonAffiliationGov'] == 'Not affiliated with, endorsed by, or speaking for any government agency.', 'brand.nonAffiliationGov has the exact text')
ok(brand['tagline'] == 'Small rooms for big interests.' and brand['tagline'] in brand['taglineOptions'], 'brand.json tagline is the chosen option')
ok(brand['legalEntity'] == 'SubX, LLC' and brand['takedownEmail'] == 'takedown@subx.it', 'brand.json legal entity + takedown email')
ok(re.fullmatch(r'[0-9a-f]{40}', cfg['shell']['sha']) is not None, 'hub pin is a full 40-char SHA')
ok(os.path.isfile(os.path.join(ROOT, 'shell', cfg['shell']['base'], 'factory.js')), 'hub pin base folder exists in shell/')

# ---- render is reproducible and hub/site is current ----
r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'brand_render.py'), '--check'], capture_output=True, text=True)
ok(r.returncode == 0, 'brand_render --check: hub/site is current (%s%s)' % (r.stdout.strip(), r.stderr.strip()))
with tempfile.TemporaryDirectory() as t:
    BR.render(out=os.path.join(t, 'a')); BR.render(out=os.path.join(t, 'b'))
    same = all(open(os.path.join(t, 'a', f), 'rb').read() == open(os.path.join(t, 'b', f), 'rb').read() for f in files(os.path.join(t, 'a')))
    ok(same and files(os.path.join(t, 'a')) == files(os.path.join(t, 'b')), 'two renders are byte-identical (no clock, no randomness)')
    # stale detection: --check names a hand-edited file
    shutil.copytree(os.path.join(t, 'a'), os.path.join(t, 'c'))
    open(os.path.join(t, 'c', 'about.html'), 'a').write('<!-- edit -->')
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'brand_render.py'), '--check', '--out', os.path.join(t, 'c')], capture_output=True, text=True)
    ok(r.returncode == 1 and 'about.html' in r.stdout, '--check fails and names a hand-edited output file (%s)' % r.stdout.strip())

# vendored shared files are byte copies with today's brand
for v in cfg['vendor']:
    ok(open(os.path.join(ROOT, v['from']), 'rb').read() == open(os.path.join(SITE, v['to']), 'rb').read(), 'vendored %s == %s (byte copy)' % (v['to'], v['from']))

# ---- pages ----
pages = [f for f in files(SITE) if f.endswith('.html')]
topic_index = brand['topicPathPrefix'].strip('/') + '/index.html'
SEED = json.load(open(os.path.join(ROOT, 'topics', 'seed_wave1.json')))
_extra_rows = []
for _rel in cfg['topics'].get('extraSeeds') or []:
    if isinstance(_rel, dict):  # {"seed": path, "only": [slugs]}: just those rows of an earlier seed
        _extra_rows.extend(t for t in json.load(open(os.path.join(ROOT, _rel['seed']), encoding='utf-8'))['topics'] if t['slug'] in _rel['only'])
        continue
    _extra_rows.extend(json.load(open(os.path.join(ROOT, _rel), encoding='utf-8'))['topics'])
LIVE_TOPICS = [t for t in SEED['topics'] + _extra_rows if t['status'] != 'hold']
WAVE3_SLUGS = ['international-writers', 'watches', 'pets', 'camping', 'volleyball']
TOPIC_PAGES = [brand['topicPathPrefix'].strip('/') + '/' + t['slug'] + '/index.html' for t in LIVE_TOPICS]
# go-live 2026-11-04: the public hub pages are indexed; 404, the topic index and every non-active topic stay noindex
PUBLIC_PAGES = ['index.html', 'rooms.html', 'about.html', 'credits.html', 'terms.html', 'privacy.html', 'guidelines.html', 'report.html']
NOINDEX_PAGES = ['404.html', topic_index] + TOPIC_PAGES
# Wave 1 (Jebb go 2026-12-09 3:33 PM MT): ten topics are open as real Shared Shell topic rooms through the per-slug gate
# topics.openSlugs (never the global topics.open). Every other topic stays a static not-live-yet stub.
WAVE1 = ['books', 'pets', 'jokes', 'cute-animals', 'photography', 'gardening', 'dogs', 'camping', 'startups', 'board-games']
OPEN_SLUGS = list(cfg['topics'].get('openSlugs') or [])
ok(OPEN_SLUGS[:10] == WAVE1 and cfg['topics'].get('open') is False,
   'config: topics.openSlugs starts with the ten wave-1 topics in order (data-only rooms may follow) and the global topics.open stays false')
OPEN_TOPICS = [t for t in LIVE_TOPICS if t['slug'] in OPEN_SLUGS]
STUB_TOPICS = [t for t in LIVE_TOPICS if t['slug'] not in OPEN_SLUGS]
ok(sorted(t['slug'] for t in OPEN_TOPICS) == sorted(OPEN_SLUGS), 'all ten open slugs are rendered seed topics')
OPEN_PAGES = [brand['topicPathPrefix'].strip('/') + '/' + t['slug'] + '/index.html' for t in OPEN_TOPICS]
STUB_PAGES = [brand['topicPathPrefix'].strip('/') + '/' + t['slug'] + '/index.html' for t in STUB_TOPICS]
SHELL_PAGES = ['index.html'] + OPEN_PAGES  # pages that run the Shared Shell (CSP_AUTH, factory.js)
_arts = json.load(open(os.path.join(ROOT, 'rooms', 'dogacademy-partner', 'articles.json'), encoding='utf-8'))['articles']
_art_pages = ['partners/dogacademy/articles/%s.html' % a['slug'] for a in _arts]
_partner_pages = ['partners.html', 'partners/dogacademy/index.html', 'partners/usserviceanimals/index.html'] + _art_pages
ok(sorted(pages) == sorted(['index.html', 'rooms.html', 'about.html', 'credits.html', topic_index, 'terms.html', 'privacy.html', 'guidelines.html', 'report.html', '404.html'] + _partner_pages + TOPIC_PAGES),
   'hub pages: home, rooms, about, credits, topic index, partners, both partner rooms, articles, 4 legal, 404 + %d topic pages (%d pages)' % (len(TOPIC_PAGES), len(pages)))
site = json.load(open(os.path.join(SITE, 'site.json')))
sh = site['shell']
no_shell = set(x.lstrip('/') for x in sh.get('noShell', []))
ok(site['siteId'] == 'subx' and site['accountsOpen'] is True and sh['cspRequired'] is True and sh['base'] == cfg['shell']['base'],
   'site.json: siteId subx, accounts open (HUB SIGN-IN), cspRequired true, base = pin base')
ok(site.get('minAge') == 18 and site.get('dms') is False and not (site.get('features') or {}).get('following') and not (site.get('features') or {}).get('notifs')
   and site.get('imageUploads') is False and (site.get('stories') or {}).get('enabled') is False,
   'site.json: hub sign-in only: minAge 18, DMs, following, notifications, uploads and stories stay off')
_man = json.load(open(os.path.join(ROOT, 'shell', cfg['shell']['base'], 'SHELL.json')))['files']['factory.js']
_sb = open(os.path.join(SITE, SHELL_REL), 'rb').read()
_pb = open(os.path.join(ROOT, SHELL_REL), 'rb').read()
_fsha = hashlib.sha256(_sb).hexdigest()
_fsri = 'sha384-' + base64.b64encode(hashlib.sha384(_sb).digest()).decode()
ok(sh.get('fork') is True and sh.get('file') == SHELL_REL and sh.get('sha256') == _fsha and sh.get('exception') == 'E21' and 'header' in sh.get('reason', ''),
   'site.json: the self-hosted shell is a declared hub-only fork (file, fork sha256, EXCEPTIONS.md E21, header-only reason)')
_e21 = [l for l in open(os.path.join(ROOT, 'EXCEPTIONS.md'), encoding='utf-8').read().splitlines() if l.startswith('| E21 | hub (subx.it) |')]
ok(len(_e21) == 1 and 'hub-only fork' in _e21[0] and 'header' in _e21[0] and _fsri in _e21[0] and 'jebbdykstra99' not in _e21[0],
   'EXCEPTIONS.md E21 describes the hub-only header fork with its new SRI')
# the pinned source is verified first (SRI, sha256, size = config.json + SHELL.json), and is the bytes at the pinned commit
_psri = 'sha384-' + base64.b64encode(hashlib.sha384(_pb).digest()).decode()
ok(_psri == cfg['shell']['integrity'] == _man['integrity'] and hashlib.sha256(_pb).hexdigest() == _man['sha256'] and len(_pb) == _man['bytes'],
   'pinned shell/%s: sha384 = config.json integrity = SHELL.json, sha256 and size = SHELL.json' % SHELL_REL)
_pinned = subprocess.run(['git', '-C', ROOT, 'show', '%s:%s' % (cfg['shell']['sha'], SHELL_REL)], capture_output=True)
ok(_pinned.returncode != 0 or _pinned.stdout == _pb, 'pinned shell = the bytes at the pinned commit %s (when that commit is in the clone)' % cfg['shell']['sha'][:7])
# the fork differs from the pin by exactly one line: the header source line
_pl, _fl = _pb.split(b'\n'), _sb.split(b'\n')
_dl = [i for i in range(max(len(_pl), len(_fl))) if i >= len(_pl) or i >= len(_fl) or _pl[i] != _fl[i]]
_hdr = (' * Source: SubX shared shell %s (hub fork, header only)' % cfg['shell']['base']).encode()
ok(len(_pl) == len(_fl) and len(_dl) == 1 and b'github.com/jebbdykstra99/subx-factory' in _pl[_dl[0]] and _pl[_dl[0]].lstrip().startswith(b'*') and _fl[_dl[0]] == _hdr,
   'hub fork = pinned shell with exactly one line changed (header source line -> %r) (diff lines %s)' % (_hdr.decode(), [i + 1 for i in _dl][:5]))
ok(_sb.replace(_hdr, _pl[_dl[0]] if _dl else b'', 1) == _pb, 'hub fork: undoing the one header substitution gives the pinned bytes exactly')
ok(_fsri != cfg['shell']['integrity'] and len(_sb) == len(_pb) - len(_pl[_dl[0]] if _dl else b'') + len(_hdr), 'hub fork has its own SRI (not the pin SRI) and the expected size')

# v1.2.9 lazy factory-signin.js: same header-only hub fork, sitting next to factory.js so the lazy loader resolves.
_si_rel = 'shell/%s/factory-signin.js' % cfg['shell']['base']
ok(cfg['shell']['base'] == 'v1.2.10', 'hub is pinned to shell v1.2.10')
# SubX cat on the hub and in the room shell: href, aria-label, 44px tap target.
_idx = open(os.path.join(SITE, 'index.html'), encoding='utf-8').read()
_st = open(os.path.join(SITE, 'styles.css'), encoding='utf-8').read()
_fx = open(os.path.join(ROOT, 'factory', 'factory.js'), encoding='utf-8').read()
ok('href="https://subx.it/"' in _idx and 'aria-label="SubX home"' in _idx,
   'hub index.html: .brand-mark links to https://subx.it/ with aria-label SubX home')
ok('min-width: 44px' in _st and 'min-height: 44px' in _st,
   'hub styles.css: .brand-mark is at least 44x44px')
ok("a.href='https://subx.it/'" in _fx and "setAttribute('aria-label','SubX home')" in _fx,
   'factory.js: SubX cat link href is https://subx.it/ with aria-label SubX home')
ok('width:44px;height:44px' in _fx, 'factory.js: SubX cat tap target is 44x44px')
ok(os.path.isfile(os.path.join(ROOT, 'shell', cfg['shell']['base'], 'factory-signin.js')), 'pinned shell ships factory-signin.js')
ok(os.path.isfile(os.path.join(SITE, _si_rel)), 'hub hosts factory-signin.js next to the self-hosted factory.js')
_siman = json.load(open(os.path.join(ROOT, 'shell', cfg['shell']['base'], 'SHELL.json')))['files']['factory-signin.js']
_sisb = open(os.path.join(SITE, _si_rel), 'rb').read()
_sipb = open(os.path.join(ROOT, _si_rel), 'rb').read()
ok(hashlib.sha256(_sipb).hexdigest() == _siman['sha256'] and len(_sipb) == _siman['bytes']
   and ('sha384-' + base64.b64encode(hashlib.sha384(_sipb).digest()).decode()) == _siman['integrity'],
   'pinned factory-signin.js sha256, size and sha384 = SHELL.json')
_sipl, _sifl = _sipb.split(b'\n'), _sisb.split(b'\n')
_sidl = [i for i in range(max(len(_sipl), len(_sifl))) if i >= len(_sipl) or i >= len(_sifl) or _sipl[i] != _sifl[i]]
ok(len(_sipl) == len(_sifl) and len(_sidl) == 1 and _sifl[_sidl[0]] == _hdr,
   'hub factory-signin.js = pinned file with exactly the same one header-line fork (diff lines %s)' % ([i + 1 for i in _sidl][:5],))
ok(_sisb.replace(_hdr, _sipl[_sidl[0]] if _sidl else b'', 1) == _sipb, 'hub factory-signin.js: undoing the header substitution gives the pinned bytes exactly')
ok(BR.Renderer(SRC, os.path.join(ROOT, 'brand', 'brand.json'), SITE).shell_bytes() == (_sb, _fsha, _fsri), 'renderer shell_bytes() = (fork bytes, fork sha256, fork SRI)')
_jb = [f for f in files(SITE) if 'jebbdykstra99' in open(os.path.join(SITE, f), encoding='utf-8', errors='replace').read()]
ok(not _jb and 'jebbdykstra99' not in open(os.path.join(ROOT, 'hub', 'firebase.json')).read(), 'no jebbdykstra99 anywhere in rendered hub output or hub/firebase.json (%s)' % _jb[:3])
ok(not any('jsdelivr' in open(os.path.join(SITE, f), encoding='utf-8', errors='replace').read() for f in files(SITE) if f.endswith('.html')), 'no page references jsDelivr')
leg = json.load(open(os.path.join(ROOT, 'tools', 'csp_legacy_rooms.json')))['rooms']
ok('subx' not in leg and 'hub' not in leg, 'the hub is not on the CSP legacy list')
ok(sh.get('recaptcha') is True and sh.get('googleSignIn') is True, 'site.json shell: recaptcha and googleSignIn opt-ins set (App Check reCAPTCHA v3, Google popup gapi)')
ok(not [p for p in pages if p not in SHELL_PAGES and re.search(r'(google|gstatic)\.com/recaptcha', read(os.path.join(SITE, p)))], 'no static page loads reCAPTCHA (only the shell pages CSP lists it: the hub and the ten open topic rooms)')
ok(not [p for p in pages if p not in SHELL_PAGES + ['privacy.html'] and 'recaptcha' in read(os.path.join(SITE, p)).lower()], 'no static page but privacy mentions reCAPTCHA (privacy names it under abuse prevention)')
ok(not (no_shell & set(SHELL_PAGES)) and no_shell == set(pages) - set(SHELL_PAGES), 'index.html and the ten open topic rooms run the shell; every other page is a declared noShell static page')

HEAD_RE = re.compile(r'^<!DOCTYPE html>\s*<html lang="en">\s*<head>\s*<meta charset="UTF-8">\s*<meta http-equiv="Content-Security-Policy" content="([^"]*)">', re.I)
for p in pages:
    h = read(os.path.join(SITE, p))
    m = HEAD_RE.match(h)
    want_csp = CSP_AUTH if p in SHELL_PAGES else CSP
    ok(m is not None and m.group(1) == want_csp, '%s: meta CSP is the first element after charset, http-equiv exact, %s policy' % (p, 'exact auth' if p in SHELL_PAGES else 'strict'))
    if m:
        c = m.group(1)
        ok(all(32 <= ord(ch) < 127 for ch in c) and ',' not in c and (p in SHELL_PAGES or c.split(';')[0].split() == ['script-src', "'self'"]), '%s: CSP is ASCII, no commas, script-src is self only on static pages' % p)
        ok('*' not in c and ' https: ' not in c + ' ' and 'unsafe' not in c and "'nonce" not in c, '%s: CSP has no wildcard, scheme source, unsafe-* or nonce' % p)
    ok(h.count('Content-Security-Policy') == 1, '%s: exactly one CSP meta' % p)
    want_robots = 'index,follow' if p in PUBLIC_PAGES else 'noindex,nofollow'
    ok(re.findall(r'<meta name="robots" content="([^"]*)">', h) == [want_robots], '%s: exactly one robots meta, %s' % (p, want_robots))
    canon = 'https://%s/%s' % (brand['primaryDomain'], p[:-len('index.html')] if p.endswith('index.html') else p)
    ok(re.findall(r'<link rel="canonical" href="([^"]*)">', h) == [canon], '%s: canonical %s' % (p, canon))
    ok('preview-banner' not in h and 'Not public and not indexed' not in h, '%s: no preview banner' % p)
    fm = re.search(r'<footer class="legal-footer"[^>]*>(.*?)</footer>', h, re.S)
    ok(fm is not None and brand['legalEntity'] in fm.group(1) and brand['takedownEmail'] in fm.group(1) and brand['nonAffiliation'] in fm.group(1),
       '%s: legal footer with %s, the takedown email and the non-affiliation line' % (p, brand['legalEntity']))
    pins = re.findall(r'<script\b[^>]*\bsrc="([^"]*factory[^"]*)"[^>]*>', h)
    if p in SHELL_PAGES:
        _sj = '/site.json' if p == 'index.html' else '/' + p[:-len('index.html')] + 'site.json'
        tag = re.search(r'<script src="%s\?v=[0-9a-f]{10}" integrity="%s" crossorigin="anonymous" data-site="%s\?v=[0-9a-f]{10}"></script>' % (re.escape(PIN), re.escape(_fsri), re.escape(_sj)), h)
        _shell_pins = [x for x in pins if not re.fullmatch(r'/factory-brand-daily\.js\?v=[0-9a-f]{10}', x)]
        ok(tag is not None and len(_shell_pins) == 1 and re.fullmatch(re.escape(PIN) + r'\?v=[0-9a-f]{10}', _shell_pins[0]) is not None, '%s: the self-hosted shell (SRI, crossorigin, data-site %s) and no other factory script' % (p, _sj))
    else:
        ok(pins == [], '%s: static page loads no factory script (declared noShell)' % p)
    scripts = re.findall(r'<script\b([^>]*)>(.*?)</script>', h, re.S)
    ok(all(re.search(r'\bsrc="', a) and not body.strip() for a, body in scripts), '%s: no inline <script>' % p)
    ok(re.search(r'\son[a-z]+\s*=', h, re.I) is None and 'javascript:' not in h.lower(), '%s: no on*= handlers or javascript: URLs' % p)
    ok(re.search(r'<(iframe|frame|object|embed)\b|srcdoc|http-equiv="refresh"', h, re.I) is None, '%s: no frames, embeds or meta refresh' % p)
    ok('[gate' not in h.lower() and 'ship-when-live' not in h.lower() and 'ship when live' not in h.lower(), '%s: no gated copy markers' % p)
    ok(re.search(r'\{\{|\}\}', h) is None, '%s: no leftover tokens' % p)
    for href in re.findall(r'href="(/[^"]*)"', h):
        path = href.split('?')[0].split('#')[0]
        tgt = path.lstrip('/') or 'index.html'
        if tgt.endswith('/'):
            tgt += 'index.html'
        if not os.path.exists(os.path.join(SITE, tgt)):
            ok(False, '%s: internal link %s resolves' % (p, href))
    ok(True, '%s: internal links resolve' % p)

idx = read(os.path.join(SITE, 'index.html'))
ok('Small rooms for big interests.' in idx and 'class="hub-tagline"' in idx and 'Read by topic; join a room to talk.' not in idx and 'hub-page-cat' in idx and 'class="hub-wordmark"' in idx,
   'home: tagline on its own line, cat and wordmark on the page')
ok('id="hub-feed"' in idx and 'id="hub-rooms"' in idx, 'home: highlights feed + rooms tab containers')
ok('href="%s"' % brand['topicPathPrefix'] in read(os.path.join(SITE, 'about.html')), 'about: links the topic index stub')
credits = read(os.path.join(SITE, 'credits.html'))
# Portia (legal) approved on Dec 29, 2026 one CC BY-SA 2.0 exception: only (gpchat, gp01-canada-2010-race-start).
# Every other featured photo stays CC0 1.0 or Public Domain (US Gov).
gp_credit_re = r'<article id="gp01-canada-2010-race-start">\s*<h2>gpchat · 2010 Canadian Grand Prix race start</h2>.*?</article>'
gp_credit_cards = json.load(open(os.path.join(SRC, 'rooms.json')))['rooms']
ok(('Cropped and resized by %s' % brand['legalEntity']) in credits
   and credits.split('<section class="credits-topic-rooms"')[0].count('<article id=') == 14
   and len(re.findall(gp_credit_re, credits, flags=re.S)) == 1
   and [(r['room'], r['featCard'].get('id'), r['featCard'].get('license')) for r in gp_credit_cards
        if r.get('featCard') and r['featCard'].get('license') not in ('CC0 1.0', 'Public Domain (US Gov)')]
       == [('gpchat', 'gp01-canada-2010-race-start', 'CC BY-SA 2.0')]
   and 'Adaptation licensed' not in credits and 'by-sa' not in re.sub(gp_credit_re, '', credits, flags=re.S),
   'credits.html: 14 featured photo articles, each Cropped and resized by the legal entity; no CC BY-SA adaptation except gpchat gp01')
ok('Haleakalā' in credits and 'id="808-01-haleakala-crater-nps"' in credits
   and 'https://commons.wikimedia.org/wiki/File:Haleakala_crater_(NPS).jpg' in credits
   and 'https://www.usa.gov/government-works' in credits and 'ImagePerson' not in credits,
   'credits.html names Haleakalā and links the NPS public domain Commons file and the US Government works notice')
ok('href="/credits.html"' in read(os.path.join(SITE, 'about.html')), 'about.html links the photo credits page')

ok('id="hub-rooms"' in read(os.path.join(SITE, 'rooms.html')) and '/hub.js?v=' in read(os.path.join(SITE, 'rooms.html')), 'rooms.html: directory container + hub.js')
hl = json.load(open(os.path.join(SITE, 'highlights.json')))
rooms = json.load(open(os.path.join(SITE, 'rooms.json')))
ok(len(hl['items']) > 0 and all(re.fullmatch(r'https://[a-z0-9.-]+\.[a-z]{2,}/\?p=[A-Za-z0-9_-]+', it['url']) for it in hl['items']), 'highlights.json: items, each linking to its room post')
# Key 1 edit E1: highlights skip dash and "Seed" posts (build_highlights.text_rule / check); quoted text never edited
sys.path.insert(0, os.path.join(ROOT, 'hub', 'src'))
import build_highlights as BH  # noqa: E402
for t, want in (('Race day \u2014 who is in?', 'dash'), ('Laps 10\u201312 were wild', 'dash'), ('Seed: first post', 'seed_prefix'),
                ('  seed post here', 'seed_prefix'), ('SEEDED thread', 'seed_prefix'), ('A seed of an idea', None),
                ('Plain text - with a hyphen', None)):
    ok(BH.text_rule(t) == want, 'build_highlights.text_rule(%r) == %r' % (t, want))
doc = {'name': 'projects/x/databases/(default)/documents/posts/P1', 'createTime': '2026-11-01T00:00:00Z'}
base = {'siteId': 'x', 'authorUid': 'u1', 'createdAt': '2026-11-01T00:00:00Z'}
ok(BH.check(dict(base, text='Seed \u2014 hello'), doc, set()) in ('dash', 'seed_prefix')
   and BH.check(dict(base, text='Seedlings up'), doc, set()) == 'seed_prefix'
   and BH.check(dict(base, text='Hello there, all good'), doc, set()) is None, 'build_highlights.check drops dash/Seed posts, keeps plain ones')
src_hl = json.load(open(os.path.join(ROOT, 'hub', 'src', 'data', 'highlights.json'), encoding='utf-8'))
ok(not [it['postId'] for it in src_hl['items'] if BH.text_rule(it['text'])], 'highlights.json: no item with an em/en dash or a "Seed" start')
ok('AT1RMUrXqDWrXqKmGn36' not in json.dumps(hl) and 'AT1RMUrXqDWrXqKmGn36' not in idx, 'highlights: 808chat post AT1RMUrXqDWrXqKmGn36 is gone')
ok(src_hl['counts'] == {r: sum(1 for it in src_hl['items'] if it['room'] == r) for r in src_hl['counts']}
   and sum(src_hl['counts'].values()) == len(src_hl['items']), 'highlights.json: counts match items')
# Room taglines + rail snippets: same filter (dash / "Seed") plus "pending", "TODO", "Content DB"; failing ones ship as ""
src_rooms = json.load(open(os.path.join(ROOT, 'hub', 'src', 'rooms.json'), encoding='utf-8'))
tag_of = {r['room']: r.get('tagline') for r in src_rooms['rooms']}
for room in ('airlineschat', 'amachat', 'behindtheblackwall'):
    ok(BH.tagline_rule(tag_of[room]) is not None, 'tagline_rule drops the %s tagline' % room)
for t, want in (('Personal archive. TODO', 'placeholder'), ('Copy pending review', 'placeholder'), ('Seeded room', 'seed_prefix'),
                ('Nothing but BART.', None), ('Todo el mundo.', None)):
    ok(BH.tagline_rule(t) == want, 'tagline_rule(%r) == %r' % (t, want))
ok(BH.safe_tagline('A \u2014 B') == '' and BH.safe_tagline('Hoods up.') == 'Hoods up.', 'safe_tagline blanks a failing tagline, keeps a clean one verbatim')
bad_tags = BH.bad_taglines(src_rooms)
shipped = [x.get('tagline', '') for x in rooms['rooms']] + [x.get('snippet', '') for x in site['rail']['outbound']]
ok(all(t == '' or BH.tagline_rule(t) is None for t in shipped), 'hub/site rooms.json taglines + site.json rail snippets all pass tagline_rule')
ok(all(t == '' or t in tag_of.values() for t in shipped), 'shipped taglines are verbatim room copy (never rewritten)')
leak = [(f, b) for f in files(SITE) if f.endswith(TEXT) for b in bad_tags if b in read(os.path.join(SITE, f))]
ok(bad_tags and not leak, 'no failing room tagline appears anywhere in hub/site (%d checked, leaks %s)' % (len(bad_tags), leak[:3]))
ok(all(x['name'] and x['domain'] for x in rooms['rooms']), 'rooms keep name + link')
ok(not [it['postId'] for it in src_hl['items'] if BH.quotes_bad_tagline(it['text'], bad_tags)], 'highlights.json: no item quotes a failing tagline')
ok("(r.tagline ? '<p>' + esc(r.tagline) + '</p>' : '')" in read(os.path.join(SITE, 'hub.js')), 'hub.js: a room with no tagline renders no empty tagline line')
# Key 1 edit E2: sign-up consent wording
ok('(preview stubs, not final counsel)' not in idx and '(preview drafts)' not in idx and idx.count('Privacy Policy</a>.</span>') == 2,
   'index.html: both sign-up consent lines link Terms + Privacy with no preview/draft qualifier')
# Key 1 edit E1 (2026-11-04): DM placeholder is exactly the launch line, no internal dev note. PR #43 (Key 1 E1) removes
# the shell Chat overlay from the hub (Chat hands off to each room), so the placeholder may also be absent.
ok(re.findall(r'<div class="chat-placeholder-sub">([^<]*)</div>', idx) in (['Direct messages are not live yet.'], []), 'index.html: DM placeholder, if present, reads exactly "Direct messages are not live yet."')
for p in pages:
    vis = re.sub(r'<!--.*?-->', '', re.sub(r'<(script|style)\b.*?</\1>', '', read(os.path.join(SITE, p)), flags=re.S), flags=re.S)
    vis = re.sub(r'<[^>]+>', ' ', vis)
    ok(not re.search(r'site\.json|DMs graph|\bstubs?\b|\bTODO\b|FIXME|not a real inbox|[Ss]ample thread', vis), '%s: no internal dev note in visible text' % p)
# B3 (Key 2): no Report-button promise the hub cannot keep
rp = read(os.path.join(SITE, 'report.html'))
RL = 'Use the Report link on the post in its room, or email <a data-takedown href="mailto:%s">%s</a>.' % (brand['takedownEmail'], brand['takedownEmail'])
ok(rp.count(RL) == 2 and 'Report button' not in rp, 'report.html: both Report-button lines read "Use the Report link on the post in its room, or email takedown@subx.it."')
# W3 (Key 2): the profile Sign in button is still hidden if accounts are ever closed again (html.acc-closed)
_hcss = read(os.path.join(SITE, 'hub.css'))
ok(re.search(r'\.acc-closed #profile-signin-prompt-btn \{ display: none !important; \}', _hcss) is not None,
   'hub.css: #profile-signin-prompt-btn hidden under html.acc-closed (kill switch kept)')
ok('Members sign in here. Guest is browse-only.' in idx and 'Sign-in opens soon' not in idx and 'Sign-in is closed while the hub is in preview' not in idx and '<span>Read-only</span>' not in idx,
   'index.html: sign-in wording reuses the rooms ("Members sign in here. Guest is browse-only."), no "opens soon" or Read-only claim')
# HUB SIGN-IN: a visible Sign in / Join entry on the home page (outside the drawer, so it shows at 390px), plus the shell's own
# #sidebar-auth in the left nav / mobile drawer. The header button only clicks the shell's #auth-signin (one auth flow).
ok(idx.count('id="hub-join-btn"') == 1 and re.search(r'<button type="button" class="hub-signin-link" id="hub-join-btn" aria-haspopup="dialog">Sign in</button>', idx) is not None,
   'index.html: one header Sign in button (#hub-join-btn), a quiet text link visible without the drawer')
ok(idx.index('id="hub-join-btn"') > idx.index('<main class="main">') and idx.count('id="sidebar-auth"') == 1 and idx.index('id="sidebar-auth"') < idx.index('</aside>'),
   'index.html: Sign in / Join sits in the page header (visible without the drawer); #sidebar-auth stays in the left nav / mobile drawer')
ok(not re.search(r'#sidebar-auth|#cv-auth-overlay', re.sub(r'/\*.*?\*/', '', _hcss, flags=re.S)), 'hub.css: #sidebar-auth and the sign-in modal (#cv-auth-overlay) are no longer hidden')
ok('.acc-closed .hub-join' in _hcss and '.hub-join[hidden]' in _hcss, 'hub.css: the header Sign in / Join hides when accounts close or once signed in')
_hjs = read(os.path.join(SITE, 'hub.js'))
ok("getElementById('auth-signin')" in _hjs and 'b.click()' in _hjs and 'MutationObserver' in _hjs and 'signInWith' not in _hjs and 'firebase' not in _hjs.lower().replace('no writes of', ''),
   'hub.js: Sign in / Join clicks the shell #auth-signin, no auth code of its own')
_sc = read(os.path.join(SITE, 'index.html'))
_fb_tags = re.findall(r'<script src="https://www\.gstatic\.com/firebasejs/10\.12\.2/firebase-([a-z-]+)-compat\.js" integrity="(sha384-[A-Za-z0-9+/=]+)" crossorigin="anonymous"></script>', _sc)
ok([t[0] for t in _fb_tags] == FB_SDK and _sc.index('firebase-storage-compat.js') < _sc.index('/shell/'),
   'index.html: Firebase compat 10.12.2 app, app-check, auth, firestore, storage load before the shell, each with SRI')
# launch copy: no preview / draft wording left in any rendered page (CSS class names like compose-image-preview excepted)
for p in pages:
    vis = re.sub(r'<(script|style)\b.*?</\1>', '', read(os.path.join(SITE, p)), flags=re.S)
    vis = re.sub(r'(class|id)="[^"]*"', '', vis)
    if p == 'index.html':
        # The Arena Phase 1 (Jebb approved Dec 17, 2026: grokchat.com/arena as a preview): the hub home eyebrow
        # labels the Arena as a preview on purpose. Only the exact phrase Daily game preview is allowed.
        vis = vis.replace('Daily game preview', '')
    ok(not re.search(r'\bpreview\b|\bdraft', vis, re.I), '%s: no preview/draft wording' % p)
KICK1 = ('The hub takes sign-in but no posts: you can sign in with the same account the rooms use, and posts, replies, '
         'stories, and messages stay in each room. The hub does not send the visit beacon. Highlights link to the original '
         'post in its room, where that room\u2019s own terms apply.')
for p in ('terms.html', 'privacy.html', 'guidelines.html', 'report.html'):
    lp = read(os.path.join(SITE, p))
    ok('<p class="legal-kicker">Effective November 4, 2026. ' + KICK1 + '</p>' in lp and 'Draft for review' not in lp and 'The hub is read-only' not in lp, '%s: effective November 4, 2026, hub sign-in kicker' % p)
pv = read(os.path.join(SITE, 'privacy.html'))
ok('The pages are hosted on Firebase Hosting (Google), and sign-in,' in pv and 'hosted on GitHub Pages' not in pv, 'privacy.html: hosting line names Firebase Hosting (Google)')
# CLO edits 2026-11-04 (3)-(5): second kickers and the Processors bullet, exact
KICK2 = {'guidelines.html': 'Community guidelines', 'report.html': 'Report / takedown request',
         'terms.html': 'Governing law: State of California, United States of America', 'privacy.html': 'Governing law: State of California, United States of America'}
for p, k in KICK2.items():
    kk = re.findall(r'<p class="legal-kicker">([^<]*)</p>', read(os.path.join(SITE, p)))
    ok(len(kk) == 2 and kk[0].startswith('Effective November 4, 2026. ') and kk[1] == k, '%s: kickers = effective Nov 4, 2026 + exactly %r (%s)' % (p, k, kk[1:]))
    ok('Effective October 22' not in read(os.path.join(SITE, p)) and 'Effective on launch' not in read(os.path.join(SITE, p)), '%s: no stale effective date' % p)
PROC = ("<li><strong>Processors</strong>: service providers that host, deliver, or secure the Service (Google Firebase / Google Cloud, "
        "including Firebase Hosting; GoDaddy, for domain DNS) under contracts or terms that limit use of the data.</li>")
ok(pv.count(PROC) == 1 and pv.count('<strong>Processors</strong>') == 1 and 'Cloudflare' not in pv and 'GitHub Pages' not in pv, 'privacy.html: Processors bullet is exactly the CLO text, jsDelivr clause removed (no GitHub Pages, no Cloudflare)')
ok('jsDelivr' not in pv, 'privacy.html: jsDelivr is no longer named (B2 self-hosts the shell)')
# HUB SIGN-IN: privacy discloses hub accounts (uid, display name, provider profile basics, follows and messages), same
# retention as rooms, the rooms' age line (minAge 18) and handle sentence, reused word for word
_bn = brand['name']
for _need in ('<li><strong>Hub accounts</strong>: signing in on the hub uses the same %s account as the rooms.' % _bn,
              'we store your account ID (<code>uid</code>), your display name,',
              'the basic profile fields your sign-in provider shares with us (for Google: your name, email address, and profile photo link).',
              'Follows and direct messages you make with that account in a room are stored with your account. Follows you make on the hub stay in your browser only (see Hub follows below).',
              'password (our sign-in provider stores it only as a hash)',
              'For abuse prevention, App Check uses Google reCAPTCHA, which runs on the pages where you can sign in',
              '<p id="hub-account-delete"><strong>Deleting your hub account:</strong> there is no in-app delete button. Email <a data-takedown href="mailto:%s">' % brand['takedownEmail'],
              'Hub account data, including follows and messages made with a hub account in a room, is kept the same way as room account data. Follows made on the hub stay in your browser (see Hub follows).',
              'the 25-month visitor-ID limit above applies.',
              'Your public handle is something you choose. We do not make it from your email address, and we do not show your email address to other users.',
              '<p>You must be at least 18 to have an account on %s. The Service is not directed to children, and we do not knowingly collect personal information from anyone under 18, including children under 13. If we learn that we have, we close the account and delete the information, except what the law requires us to keep. If you believe we have information about someone under 18, contact us at <a data-takedown href="mailto:%s">%s</a>.</p>' % (_bn, brand['takedownEmail'], brand['takedownEmail'])):
    ok(pv.count(_need) == 1, 'privacy.html (hub sign-in): %r' % _need[:70])
ok('not directed to anyone under 18' not in pv and 'read-only index' not in pv, 'privacy.html: old age line and read-only claim gone')
ok('the same way as in the rooms.' not in pv and 'auth provider' not in pv, 'privacy.html: old hub DM line and "auth provider" wording gone')
ok('made with a hub account, is kept' not in pv, 'privacy.html: old retention line (no room/hub split) gone')
_ix = read(os.path.join(SITE, 'index.html'))
ok(('<meta name="description" content="%s is a home for small, single-topic %s. Highlights from live %s, each linking back to its %s. One %s account works on the hub and in every %s.">'
    % (_bn, brand['roomNoun']['many'], brand['roomNoun']['many'], brand['roomNoun']['one'], _bn, brand['roomNoun']['one'])) in _ix and 'Read-only.' not in _ix,
   'index.html: meta description names the one account, no "Read-only."')
ok('id="hub-post-btn"' in _ix and ('>Post in a %s</button>' % brand['roomNoun']['one']) in _ix, 'index.html: Post in a room opens a room picker')
ok('id="hub-compose-text"' not in _ix and 'Continue in room' not in _ix and 'copies your words' not in _ix, 'index.html: paste composer is gone from #home')
ok(not re.search('[\u2013\u2014]', re.sub(r'<[^>]+>', '', pv.split('Hub accounts', 1)[1].split('</li>', 1)[0])), 'privacy.html: no em or en dash in the hub accounts bullet')
# HUB SIGN-IN (replaces CLO note (a)): only the shell page loads the Firebase SDK; static pages cannot
ok(not [p for p in pages if p not in SHELL_PAGES and re.search(r'<script[^>]+(gstatic|firebase|googleapis|apis\.google)', read(os.path.join(SITE, p)), re.I)], 'no static page loads the Firebase / Google auth SDK')
ok(not re.search(r'gstatic|googleapis|apis\.google|firebase', CSP.split('script-src', 1)[1].split(';')[0]), 'static CSP script-src cannot load the Firebase / Google auth SDK')
_dirs = dict((d.split()[0], d.split()[1:]) for d in CSP_AUTH.split('; '))
ok(list(_dirs) == ['script-src', 'connect-src', 'frame-src', 'object-src', 'base-uri', 'font-src'] and _dirs['object-src'] == ["'none'"] and _dirs['base-uri'] == ["'none'"]
   and 'default-src' not in _dirs and 'worker-src' not in _dirs, 'CSP_AUTH: exact directive list, object-src and base-uri none')
ok(all(x == "'self'" or (x.startswith('https://') and '*' not in x and re.fullmatch(r'https://[a-z0-9.-]+\.[a-z]+(/[A-Za-z0-9._/-]*)?', x)) for d in ('script-src', 'connect-src', 'frame-src') for x in _dirs[d]),
   'CSP_AUTH: every source is self or an exact https origin / path (no wildcard, no scheme source)')
ok(all(x == "'self'" or x.endswith('.js') or x.endswith('/') and x.count('/') >= 4 for x in _dirs['script-src']),
   'CSP_AUTH script-src: exact files or exact path folders only (no bare Google host)')
ok(BR.CSP_AUTH == CSP_AUTH and BR.CSP_STATIC == CSP, 'tools/brand_render.py CSP_AUTH / CSP_STATIC = the allowlist pinned in this test')
for p in ('about.html', 'rooms.html', '404.html'):
    ok('<p class="legal-kicker">%s</p>' % brand['name'] in read(os.path.join(SITE, p)), '%s: kicker without Preview' % p)
ok('<p class="legal-kicker">%s</p>' % brand['name'] in read(os.path.join(SITE, topic_index)) and 'Coming soon' not in read(os.path.join(SITE, topic_index)), 'topic index: kicker without Preview or Coming soon')
ok(len(rooms['rooms']) > 0 and [x['url'] for x in site['rail']['outbound']] == ['https://%s/' % x['domain'] for x in rooms['rooms']], 'site.json rail.outbound mirrors rooms.json')

# WHOMARK legend: the three final-v4.1 tiers (AI steward posts are AI-made) on about + topic index
for p in ('about.html', topic_index):
    h = read(os.path.join(SITE, p))
    rows = re.findall(r'<tr>\s*<th scope="row">(.*?)</th>', h, re.S)
    labels = [re.sub(r'<[^>]+>', '', x).strip() for x in rows]
    ok(labels == ['Human-made', 'AI-made', 'Human + AI'], '%s: WHOMARK legend rows (%s)' % (p, labels))
tiers = set(json.load(open(os.path.join(SITE, 'assets', 'whomark', 'config.json')))['tiers'])
used = set(re.findall(r'whomark--(human|ai|hybrid)\b', read(os.path.join(SITE, 'about.html'))))
ok(used == tiers, 'legend uses only real whomark tiers (%s of %s)' % (sorted(used), sorted(tiers)))

# topics held for the topic-layer PR
tdir_ = os.path.join(SITE, brand['topicPathPrefix'].strip('/'))
_hero_cfg = cfg['topics'].get('heroImages') or {}
_gen_og = [t['slug'] + '/og.png' for t in OPEN_TOPICS if not ((_hero_cfg.get(t['slug']) or {}).get('items') or [{}])[0].get('og')]
ok(files(tdir_) == sorted(['index.html'] + [t['slug'] + '/index.html' for t in LIVE_TOPICS] + [t['slug'] + '/site.json' for t in OPEN_TOPICS] + _gen_og),
   'topic folder = index + one page per non-HOLD seed topic + a site.json for each of the %d open rooms + a generated og.png for each open room without a photo og' % len(OPEN_TOPICS))
TIER1_RELEASED = ['carnival-celebrations', 'prayer']  # Tier 1 doorways (owner go 2026-12-04) onto wave-2 released topics
ok(cfg['topics'].get('extraSeeds') == ['topics/seed_wave3_wed.json', 'topics/seed_wave4_tier1.json',
                                       {'seed': 'topics/seed_wave2_released.json', 'only': TIER1_RELEASED}]
   and cfg['topics'].get('open') is False,
   'config: topics.extraSeeds is the wave-3 seed, the wave-4 Tier 1 seed and the two Tier 1 released topics; topics.open stays false')
_w4 = json.load(open(os.path.join(ROOT, 'topics', 'seed_wave4_tier1.json'), encoding='utf-8'))['topics']
ok(len(SEED['topics']) == 52 and len(_extra_rows) == 5 + 20 + 2 and len(LIVE_TOPICS) == 78
   and [t['slug'] for t in SEED['topics'] + _extra_rows if t['status'] == 'hold'] == ['grief'],
   'wave 1 plus extraSeeds (wave 3, wave-4 Tier 1, two released): 78 rendered, grief is the only HOLD')
ok([t['slug'] for t in _extra_rows[:5]] == WAVE3_SLUGS, 'wave-3 extraSeeds are international-writers, watches, pets, camping, volleyball')
ok([t['slug'] for t in _extra_rows[5:25]] == [t['slug'] for t in _w4] and sorted(t['slug'] for t in _extra_rows[25:]) == TIER1_RELEASED,
   'then the 20 wave-4 Tier 1 topics, then only carnival-celebrations and prayer from the released seed')
for _bad in ([{'seed': 'topics/seed_wave2_released.json'}], [{'seed': 'topics/seed_wave2_released.json', 'only': []}],
             [{'seed': 'topics/seed_wave2_released.json', 'only': ['no-such-topic']}], [{'seed': 'topics/seed_wave2_released.json', 'only': ['prayer'], 'x': 1}]):
    _R = BR.Renderer.__new__(BR.Renderer)
    _R.cfg = {'topics': dict(cfg['topics'], extraSeeds=_bad)}; _R.ctx = {'brand': brand}
    try:
        _R.topics(); ok(False, 'extraSeeds entry refused: %r' % _bad)
    except BR.RenderError:
        ok(True, 'extraSeeds entry refused: %r' % _bad)
ok(not os.path.exists(os.path.join(tdir_, 'grief')), 'HOLD topic grief is not rendered')
ok(all(t['status'] == 'hidden' for t in LIVE_TOPICS), 'every rendered topic is hidden at go-live')
ok(cfg['topics']['hubNoindex'] is False, 'config.json topics.hubNoindex is false (hub-wide noindex lifted)')
for t in STUB_TOPICS:
    pg = brand['topicPathPrefix'].strip('/') + '/' + t['slug'] + '/index.html'
    h = read(os.path.join(SITE, pg))
    ok('<meta name="robots" content="noindex,nofollow">' in h, '%s: noindex,nofollow' % pg)
    ok('<!--' not in h and '{{' not in h, '%s: no HTML comments or tokens left' % pg)
    ok('data-topic-state="not-live"' in h and 'Not live yet.' in h and 'Start the first thread' not in h and 'open to read and post' not in h,
       '%s: shows the not-live-yet state only' % pg)
    ok('Also reachable at' not in h and not any(d in h for d in t['doorwayDomains']), '%s: no doorway line or legacy domain tonight' % pg)
    ok(('21+ only.' in h) == (t.get('legalProfile') == 'alcohol-21') and (brand['notAdvice'] in h) == (t.get('legalProfile') in ('sensitive-18', 'alcohol-21')),
       '%s: legal-profile lines match %s' % (pg, t.get('legalProfile')))
    ok('<title>%s · %s</title>' % (BR.html_attr(t['title']), brand['name']) in h and BR.html_attr(t['description']) in h, '%s: title and description from the seed' % pg)
    ok(pg in site['shell']['noShell'], '%s is listed in shell.noShell' % pg)
    wh = re.search(r'<p class="topic-where">([^<]*)', h)
    ok(wh is not None and wh.group(1).startswith('A %s %s ' % (brand['name'], brand['topicNoun']['one'])) and brand['roomNoun']['one'] not in wh.group(1).lower(),
       '%s: header calls it a %s, not a %s' % (pg, brand['topicNoun']['one'], brand['roomNoun']['one']))
    ok(('About this %s' % brand['roomNoun']['one']) not in h, '%s: no "About this %s"' % (pg, brand['roomNoun']['one']))
    ok(('Browse %s' % brand['roomNoun']['many']) in h, '%s: live-rooms link keeps %s' % (pg, brand['roomNoun']['many']))

# ---- the ten open wave-1 topic rooms: real Shared Shell rooms (feed, composer, own site.json), still noindex ----
_room_rules = {'pets': 'No medical advice, no ESA letters, and no lost-pet personal info.', 'jokes': "Clean jokes only. No jokes about real private people, and no copying other comedians' published material."}
for t in OPEN_TOPICS:
    pg = brand['topicPathPrefix'].strip('/') + '/' + t['slug'] + '/index.html'
    h = read(os.path.join(SITE, pg))
    sjp = os.path.join(SITE, brand['topicPathPrefix'].strip('/'), t['slug'], 'site.json')
    rs = json.load(open(sjp, encoding='utf-8'))
    ok('<meta name="robots" content="noindex,nofollow">' in h and h.count('name="robots"') == 1, '%s: open room stays noindex,nofollow' % pg)
    ok('<!--if:' not in h and '<!--/if:' not in h and '{{' not in h, '%s: open room has no template directives or tokens left' % pg)
    ok('data-topic-state="not-live"' not in h and 'Not live yet.' not in h, '%s: open room is not the not-live stub' % pg)
    ok('data-topic="%s"' % t['slug'] in h and 'data-site-id="t-%s"' % t['slug'] in h and 'class="hub-home topic-room"' in h, '%s: room body carries data-topic and siteId t-%s' % (pg, t['slug']))
    ok(rs.get('siteId') == 't-' + t['slug'] and rs['siteId'] != site['siteId'], '%s/site.json: own siteId t-%s, never the hub id' % (pg, t['slug']))
    ok(rs.get('name') == t['title'] and (rs.get('stories') or {}).get('enabled') is False, '%s/site.json: room name and no stories rail' % pg)
    ok(rs.get('composePlaceholder') == 'Post in ' + t['title'], '%s/site.json: composer placeholder is Post in %s' % (pg, t['title']))
    ok('id="thoughts-compose-wrap"' in h and 'id="thoughts-feed"' in h, '%s: feed and composer containers are in the page' % pg)
    ok(not re.search(r'upvote|downvote|vote-btn|data-vote', h, re.I), '%s: no voting controls' % pg)
    ok(pg not in site['shell']['noShell'], '%s: open room is not a noShell static page' % pg)
    ok('Also reachable at' not in h and not any(d in h for d in t['doorwayDomains']), '%s: no doorway line or legacy domain' % pg)
    ok(('https://%s/%s/%s/' % (brand['primaryDomain'], brand['topicPathPrefix'].strip('/'), t['slug'])) in h, '%s: canonical room url' % pg)
    ok('<title>%s · %s</title>' % (BR.html_attr(t['title']), brand['name']) in h, '%s: title from the seed' % pg)
    want_rule = _room_rules.get(t['slug'])
    got_rule = re.findall(r'<p class="topic-room-rule">([^<]*)</p>', h)
    ok(got_rule == ([BR.html_attr(want_rule)] if want_rule else []) , '%s: room rule line is %s' % (pg, 'exactly the cleared rule' if want_rule else 'absent'))
    ok(('21+ only.' in h) is False and t.get('legalProfile') not in ('alcohol-21',), '%s: no 21+ topic is opened without a gate' % pg)
    ok((brand['notAdvice'] in h) == (t.get('legalProfile') == 'sensitive-18'), '%s: not-advice line only for sensitive-18 (%s)' % (pg, t.get('legalProfile')))
    ok(not [m for m in re.findall(r'font-size:\s*(\d+(?:\.\d+)?)px', h) if float(m) < 11], '%s: no sub-11px inline font sizes' % pg)
# open rooms are the only topics in Explore's Topic rooms tab and in the Popular topic rooms track, in score order
_exp = json.load(open(os.path.join(SITE, 'site.json'), encoding='utf-8'))
_scd = [k for k in OPEN_SLUGS if k in cfg['topics']['popularScores']]
_exp_order = sorted(_scd, key=lambda k: (-cfg['topics']['popularScores'][k], k)) + [k for k in OPEN_SLUGS if k not in _scd]
ok([x['url'] for x in _exp['topics']] == ['https://%s/t/%s/' % (brand['primaryDomain'], x) for x in _exp_order],
   'Explore Topic rooms tab lists every open room: scored in score order, then unscored (new) rooms in openSlugs order')
_hh = read(os.path.join(SITE, 'index.html'))
_dom = re.findall(r'data-room="([^"]+)" data-score="[^"]+" data-type="domain"', _hh); _top = re.findall(r'data-room="([^"]+)" data-score="[^"]+" data-type="topic"', _hh)
ok(len(_dom) == 8 and len(_top) == 8 and set(_top) <= set(OPEN_SLUGS), 'home: 8 domain and 8 topic cards, topic cards only from open rooms')
ok(all(cfg['topics']['popularScores'][a] >= cfg['topics']['popularScores'][b] for a, b in zip(_top, _top[1:])), 'home: topic track sorted by score descending')
ok('nav-topic-rooms' in _hh and 'class="rb-chips"' in _hh and 'Popular domain rooms' in _hh and 'Popular topic rooms' in _hh, 'home: Topic rooms nav item, phone chips and both track titles')
_nf = read(os.path.join(SITE, '404.html'))
ok('Opening soon' not in _hh and 'Coming soon' not in read(os.path.join(SITE, 'rooms.html')) and 'not open yet' not in _nf.lower() and 'href="/t/"' in _nf,
   '404 no longer says topics are not open and links the topic rooms; no Opening soon badge on the home, no Coming soon on rooms')
# per-slug gate: bad openSlugs lists are refused at build time, and the global switch is never what opens a room
_alc = next((t['slug'] for t in LIVE_TOPICS if t.get('legalProfile') == 'alcohol-21'), None)
_gate_bad = [(['books', 'books'], 'duplicate slug'), (['no-such-topic'], 'unknown slug'), ('books', 'not a list'), ([1], 'non-string slug'),
             ([t['slug'] for t in LIVE_TOPICS[:13]], 'more than 12 open rooms')]
if _alc:
    _gate_bad.append(([_alc], '21+ topic (no 21+ gate in the shell)'))
for _bad, _why in _gate_bad:
    _R = BR.Renderer(SRC, os.path.join(ROOT, 'brand', 'brand.json'), tempfile.mkdtemp())
    _R.cfg['topics']['openSlugs'] = _bad
    try:
        _R.open_topics(); ok(False, 'openSlugs refused: %s' % _why)
    except BR.RenderError:
        ok(True, 'openSlugs refused: %s' % _why)
_R = BR.Renderer(SRC, os.path.join(ROOT, 'brand', 'brand.json'), tempfile.mkdtemp())
_R.cfg['topics']['openSlugs'] = []
ok(_R.open_topics() == [] and _R.ranked('topic') == [], 'empty openSlugs opens nothing and the topic track is empty (global topics.open is not consulted)')
_R.cfg['topics']['popularScores'] = dict(cfg['topics']['popularScores'], **{'no-such-room': 1.0})
try:
    _R.ranked('domain'); ok(False, 'popularScores naming an unknown room is refused')
except BR.RenderError:
    ok(True, 'popularScores naming an unknown room is refused')
_R = BR.Renderer(SRC, os.path.join(ROOT, 'brand', 'brand.json'), tempfile.mkdtemp())
_R.cfg['topics']['popularScores'] = {k: v for k, v in cfg['topics']['popularScores'].items() if k not in ('gpchat', 'gaichat', 'cobrachat', 'buffettchat', '415chat')}
try:
    _R.track_html('domain'); ok(False, 'a Popular track with fewer than 6 scored rooms fails the build')
except BR.RenderError:
    ok(True, 'a Popular track with fewer than 6 scored rooms fails the build')
_sc = cfg['topics']['popularScores']
ok(all(_sc.get(k) is not None for k in WAVE1) and sorted(set(_sc) - set(OPEN_SLUGS)) != [], 'every open room has a stored popularity score; scores live in config (rooms-directory.json stays byte-identical to the stamped copy)')
ok(open(os.path.join(ROOT, 'factory', 'rooms-directory.json'), 'rb').read() == open(os.path.join(SITE, 'rooms-directory.json'), 'rb').read(), 'rooms-directory.json: hub/site copy is the stamped factory copy')
# Suggested rooms rail (final/SPEC.md 2): hub.js interleaves domain and topic rooms, 12 items, tagged, never empty
_hjs = read(os.path.join(SITE, 'hub.js'))
_m = re.search(r'var RAIL_MIX = (\{.*?\});\n', _hjs, re.S)
ok(_m is not None and '{{' not in _hjs, 'hub.js: RAIL_MIX is rendered at build time')
_mix = json.loads(_m.group(1)) if _m else {'domain': [], 'topic': []}
ok(len(_mix['domain']) >= 6 and [x['name'] for x in _mix['topic']] == [t['title'] for t in sorted(OPEN_TOPICS, key=lambda t: (-cfg['topics']['popularScores'].get(t['slug'], 0), t['slug']))],
   'hub.js: RAIL_MIX has the scored domain rooms and exactly the %d open topic rooms in score order (no score = 0)' % len(OPEN_SLUGS))
ok(all(x['url'].startswith('/t/') for x in _mix['topic']) and all(x['url'].startswith('https://') for x in _mix['domain']), 'hub.js: RAIL_MIX topic links are /t/ paths, domain links https')
_js = r"""
var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); };
var safeUrl = function (u) { return /^https:\/\/[a-z0-9.-]+\.[a-z]{2,}\/(\?p=[A-Za-z0-9_-]+)?$/i.test(String(u || '')) ? u : ''; };
var hideName = function (r) { var o = {}; if (r.room) o[String(r.room).toLowerCase()] = 1; if (r.name) o[String(r.name).toLowerCase()] = 1; if (r.domain) o[String(r.domain).toLowerCase()] = 1; return o; };
%s
var hero = {room: 'gpchat', name: 'gpchat', domain: 'gpchat.com'}, also = [{room: 'popechat', name: 'popechat', domain: 'popechat.com'}, {room: 'gaichat', name: 'gaichat', domain: 'gaichat.com'}];
var items = railMixItems([hero].concat(also));
console.log(JSON.stringify({kinds: items.map(function (i) { return i.kind; }), names: items.map(function (i) { return i.r.name; }), html: railMixHtml(items)}));
"""
_a = _hjs.index('var RAIL_MIX'); _b = _hjs.index('function paintRailMix')
_run = subprocess.run(['node', '-e', _js % _hjs[_a:_b]], capture_output=True, text=True)
_o = json.loads(_run.stdout) if _run.returncode == 0 and _run.stdout.strip() else {'kinds': [], 'names': [], 'html': ''}
ok(len(_o['kinds']) == 12 and _o['kinds'][:4] == ['domain', 'topic', 'domain', 'topic'] and all(_o['kinds'][i] != _o['kinds'][i + 1] for i in range(11)),
   'rail mix: 12 items alternating domain, topic, domain, topic (%s)' % _o['kinds'])
ok(not {'gpchat', 'popechat', 'gaichat'} & set(_o['names']), 'rail mix: the hero and Also featured rooms are not repeated in the rail')
ok(_o['html'].count('Domain room</div>') == 6 and _o['html'].count('Topic room</div>') == 6 and 'is-topic' in _o['html'] and 'is-domain' in _o['html'], 'rail mix: every item is tagged Domain room or Topic room')
ok(_o['html'].count('target="_blank"') == 6 and re.search(r'<a class="news-item" data-rail-mix="topic" href="/t/[a-z-]+/">', _o['html']) is not None, 'rail mix: topic rooms open in the same tab, domain rooms keep target=_blank')
# Juno K2 catch on #119 (2026-12-10): the documented rollback (topics.openSlugs = []) must render with exit 0 and keep the
# shell's own Suggested rooms rail, and drop the Popular rooms section and the phone chips.
with tempfile.TemporaryDirectory() as t:
    src = os.path.join(t, 'src'); shutil.copytree(SRC, src)
    out = os.path.join(t, 'site')
    cfgp = os.path.join(src, 'config.json'); c0 = json.load(open(cfgp, encoding='utf-8'))
    c0['topics']['openSlugs'] = []; json.dump(c0, open(cfgp, 'w', encoding='utf-8'))
    rr = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'brand_render.py'), '--src', src, '--out', out], capture_output=True, text=True)
    ok(rr.returncode == 0, 'rollback (openSlugs []): brand_render exits 0 (%s)' % (rr.stderr or rr.stdout).strip()[-160:])
    if rr.returncode == 0:
        hj = read(os.path.join(out, 'hub.js')); ix = read(os.path.join(out, 'index.html'))
        ok(re.search(r'var RAIL_MIX = \{\};', hj) is not None, 'rollback: hub.js RAIL_MIX is {} so paintRailMix falls back to filterSuggestedRail (old rail)')
        ok('id="hub-rooms-balance"' not in ix and 'class="rb-chips"' not in ix and '<!--if:' not in ix, 'rollback: Popular rooms section and phone chips are gone from the home')
        ok(not [f for f in files(out) if f.startswith('t/') and f.endswith('/site.json')], 'rollback: no topic room site.json is written')
        ok(all('data-topic-state="not-live"' in read(os.path.join(out, 't', x, 'index.html')) for x in OPEN_SLUGS), 'rollback: the ten wave-1 topics are static not-live stubs again')
        ok(all('<meta name="robots" content="noindex,nofollow">' in read(os.path.join(out, 't', x, 'index.html')) for x in OPEN_SLUGS), 'rollback: the ten wave-1 topics stay noindex,nofollow')
    # a half-open wave (1 to 5 open topic rooms) also falls back to the old rail instead of failing the build
    for n_open in (1, 5):
        c1 = json.loads(json.dumps(c0)); c1['topics']['openSlugs'] = OPEN_SLUGS[:n_open]; json.dump(c1, open(cfgp, 'w', encoding='utf-8'))
        rr = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'brand_render.py'), '--src', src, '--out', os.path.join(t, 'site%d' % n_open)], capture_output=True, text=True)
        ok(rr.returncode == 0 and re.search(r'var RAIL_MIX = \{\};', read(os.path.join(t, 'site%d' % n_open, 'hub.js'))) is not None,
           'openSlugs with %d topics: build exits 0 and the rail falls back to the old rail' % n_open)
sm = read(os.path.join(SITE, 'sitemap.xml'))
locs = re.findall(r'<loc>([^<]*)</loc>', sm)
want_locs = sorted('https://%s/%s' % (brand['primaryDomain'], '' if p == 'index.html' else p) for p in PUBLIC_PAGES)
ok('<urlset' in sm and sorted(locs) == want_locs, 'sitemap.xml lists exactly the 8 public hub pages (%s)' % locs)
ok(not [u for u in locs if '/partners' in u], 'sitemap.xml omits the noindex partner preview pages')
ok(not [u for u in locs if brand['topicPathPrefix'] in u] and not [u for u in locs if '404' in u], 'sitemap.xml lists 0 topics, no topic index and no 404 while no topic is active')
ok(all((brand['topicPathPrefix'] + s + '/') not in sm for s in WAVE3_SLUGS), 'sitemap lists 0 wave-3 topics')
_pets = read(os.path.join(SITE, 't', 'pets', 'index.html'))
ok(('https://%s/t/pets/' % brand['primaryDomain']) in _pets and ('https://%s/t/dogs/' % brand['primaryDomain']) not in _pets and 'cute-animals' not in _pets,
   'pets page does not alias /t/dogs/ or /t/cute-animals/')
for _s in WAVE3_SLUGS:
    _pg = brand['topicPathPrefix'].strip('/') + '/' + _s + '/index.html'
    ok((_pg in site['shell']['noShell']) == (_s not in OPEN_SLUGS) and '<meta name="robots" content="noindex,nofollow">' in read(os.path.join(SITE, _pg)),
       '%s: new wave-3 page is noindex; in shell.noShell unless it is an open room' % _pg)
ok(all('<meta name="robots" content="noindex,nofollow">' in read(os.path.join(SITE, f)) for f in NOINDEX_PAGES), 'hide-until-active: 404, topic index and every hidden topic stay noindex,nofollow')
ok(all('<meta name="robots" content="index,follow">' in read(os.path.join(SITE, f)) for f in PUBLIC_PAGES), 'public hub pages are index,follow')
ok(not any('preview-banner' in read(os.path.join(SITE, f)) for f in files(SITE) if f.endswith(TEXT) and f != SHELL_REL) and not os.path.exists(os.path.join(SRC, 'partials', 'banner.html')),
   'no preview banner markup or style anywhere in hub/site; banner partial removed')
rt = read(os.path.join(SITE, 'robots.txt'))
groups = [g for g in re.split(r'\n\s*\n', rt) if 'User-agent' in g]
star = [g for g in groups if re.search(r'^User-agent: \*$', g, re.M)]
ok(len(star) == 1 and 'Allow: /' in star[0] and 'Disallow' not in star[0], 'robots.txt: User-agent * may crawl (no Disallow), so noindex metas on topic pages are readable')
ok(not re.search(r'^Disallow: %s' % re.escape(brand['topicPathPrefix']), rt, re.M), 'robots.txt does not disallow the topic path (crawlers must see the topic noindex)')
TRAIN = ('GPTBot', 'ClaudeBot', 'anthropic-ai', 'Google-Extended', 'Applebot-Extended', 'CCBot', 'Bytespider', 'Meta-ExternalAgent')
ANSWER = ('OAI-SearchBot', 'ChatGPT-User', 'PerplexityBot', 'Claude-SearchBot')
ua = lambda g: re.findall(r'^User-agent: (\S+)$', g, re.M)
ai = [g for g in groups if 'GPTBot' in ua(g)]
ok(len(ai) == 1 and sorted(ua(ai[0])) == sorted(TRAIN) and re.search(r'^Disallow: /$', ai[0], re.M) and 'Allow' not in ai[0].replace('Disallow', ''),
   'robots.txt: AI training crawlers stay fully disallowed (%s)' % ', '.join(TRAIN))
ans = [g for g in groups if 'OAI-SearchBot' in ua(g)]
ok(len(ans) == 1 and sorted(ua(ans[0])) == sorted(ANSWER) and re.search(r'^Allow: /$', ans[0], re.M) and 'Disallow' not in ans[0],
   'robots.txt: search/answer agents allowed (%s)' % ', '.join(ANSWER))
ok(all(len([g for g in groups if b in ua(g)]) == 1 for b in TRAIN + ANSWER), 'robots.txt: every named agent is in exactly one group')
ok(re.search(r'^Sitemap: https://%s/sitemap\.xml$' % re.escape(brand['primaryDomain']), rt, re.M) is not None, 'robots.txt names the sitemap on the primary domain')
ll = read(os.path.join(SITE, 'llms.txt'))
ok('robots.txt disallows all crawling' not in ll and 'pages are marked noindex' not in ll and 'noindex until they are active' in ll, 'llms.txt describes the go-live crawl policy')
_planned = ['international-writers', 'watches', 'pets', 'camping', 'volleyball', 'gardening', 'home-cooking', 'photography', 'board-games', 'books']
ok(all((brand['topicPathPrefix'] + s + '/') in ll for s in _planned) and 'not open yet' in ll,
   'llms.txt Direction names the ten planned topic paths as not open yet')
pol = [l for l in ll.splitlines() if l.startswith('- robots.txt allows')]
ok(len(pol) == 1 and all(b in pol[0].split('disallows')[0] for b in ANSWER) and all(b in pol[0].split('disallows')[1] for b in TRAIN),
   'llms.txt crawler policy matches robots.txt (answer agents allowed, training crawlers disallowed)')
# hide-until-active holds through the renderer with today's config (hub-wide noindex off)
rr_live = BR.Renderer(SRC, BRAND, tempfile.mkdtemp())
rr_live.run()
_row = dict(LIVE_TOPICS[0])
ok('content="noindex,nofollow"' in rr_live.render_topic(dict(_row, status='hidden')) and 'content="noindex,nofollow"' in rr_live.render_topic(dict(_row, status='eligible'))
   and 'content="noindex,nofollow"' in rr_live.render_topic(dict(_row, status='quiet')) and 'content="noindex,nofollow"' in rr_live.render_topic(dict(_row, status='archived'))
   and 'content="index,follow"' in rr_live.render_topic(dict(_row, status='active')), 'live config: only an active topic renders index,follow')
ok('/t/' + _row['slug'] + '/' in rr_live.sitemap([dict(_row, status='active')]) and '/t/' + _row['slug'] + '/' not in rr_live.sitemap([dict(_row, status='hidden')]),
   'live config: an active topic joins the sitemap, a hidden one never does')
shutil.rmtree(rr_live.out, ignore_errors=True)
# rollback switch: hubNoindex true puts every page back under noindex with an empty sitemap
with tempfile.TemporaryDirectory() as t:
    src2 = os.path.join(t, 'src'); shutil.copytree(SRC, src2)
    c2 = json.load(open(os.path.join(src2, 'config.json'))); c2['topics']['hubNoindex'] = True
    json.dump(c2, open(os.path.join(src2, 'config.json'), 'w'))
    BR.render(src=src2, out=os.path.join(t, 'out'))
    outp = [f for f in BR.files_under(os.path.join(t, 'out')) if f.endswith('.html')]
    ok(all('content="noindex,nofollow"' in read(os.path.join(t, 'out', f)) for f in outp) and '<url>' not in read(os.path.join(t, 'out', 'sitemap.xml')),
       'rollback: hubNoindex true = every page noindex,nofollow and an empty sitemap')
ok(not any('topics_wave1' in f for f in BR.files_under(ROOT) if not f.startswith(('.git/', 'node_modules/'))), 'topics_wave1.csv is not in this PR')

# ---- hard rules: private strings never appear; phone + mailing address only on About ----
def scan_files():
    for base in (SITE, SRC, os.path.dirname(BRAND)):
        for f in BR.files_under(base):
            if f.endswith(TEXT) or f.endswith(('.py', '.md', '.csv')):
                yield os.path.join(base, f)
    for f in ('tools/brand_render.py', 'test/hub_brand.test.py', 'hub/firebase.json', 'hub/README.md'):
        if os.path.isfile(os.path.join(ROOT, f)):
            yield os.path.join(ROOT, f)
FORBID = [re.compile(x, re.I) for x in (r'\bjebb(?!dykstra99/subx-factory\b)', r'\bj@sub' + r'x\.it', r'\(?\b310\)?[\s.-]?\d{3}[\s.-]?\d{4}\b',
                                         r'\bden' + r'ver\b', r'peek' + r'ai', r'voka' + r'dots', r'dmca-' + r'1084331')]
hits = []
SELF_SHELL = os.path.abspath(os.path.join(SITE, SHELL_REL))
for p in scan_files():
    if os.path.abspath(p) in (os.path.abspath(__file__), SELF_SHELL):
        continue
    t = read(p) if not p.endswith('.png') else ''
    # Decision 2026-11-05: author bylines ("By Jebb Dykstra") are allowed; mask them
    # before the private-name FORBID so operator/meta/JSON-LD hits still fail.
    t = BYLINE.mask_allowed_bylines(t)
    if p.endswith('assets/brand/daily/manifest.ship.json'):
        t = t.replace('"timezone":"America/Denver"', '"timezone":"US/Mountain"')
    for rx in FORBID:
        for m in rx.finditer(t):
            hits.append('%s: %s' % (os.path.relpath(p, ROOT), m.group(0)))
ok(not hits, 'no private names, emails, 310 numbers, registered-agent city or internal codes in the hub, brand or renderer (%s)' % hits[:5])
# Decision 2026-11-05: byline allowlist: byline passes, operator/meta still fail
ok(BYLINE.is_name_clean('<p class="byline"><em>By Jebb Dykstra, Juno, Vesta and Iris</em></p>'),
   'byline allowlist: class=byline "By Jebb Dykstra, Juno, Vesta and Iris" passes')
ok(not BYLINE.is_name_clean('<meta name="author" content="Jebb Dykstra">'),
   'byline allowlist: meta author with Jebb still fails')
ok(not BYLINE.is_name_clean('{"publisher":{"name":"Jebb Dykstra"}}'),
   'byline allowlist: JSON-LD publisher with Jebb still fails')
ok(not BYLINE.is_name_clean('<p>operated by Jebb Dykstra</p>'),
   'byline allowlist: operator line with Jebb still fails')
ok(not BYLINE.is_name_clean('<footer class="byline">Operated By Jebb Dykstra</footer>')
   and not BYLINE.is_name_clean('<div><p>By Jebb Dykstra</p> Reviewer: By Jebb Dykstra</div>')
   and not BYLINE.is_name_clean('<p class="not-byline">By Jebb Dykstra</p>'),
   'byline allowlist: footer/div/not-byline leaks still fail (Key 1 E1-E2)')
# the self-hosted hub fork keeps upstream code: its only owner-handle string is the functional reserved-handle regex "jebb"
_sh = [m.group(0) for rx in FORBID[:1] + [re.compile('jebbdykstra99')] for m in rx.finditer(read(SELF_SHELL))]
ok(_sh == ['jebb'] and '(admin|moderator|official|subx|jebb)' in read(SELF_SHELL) and not [m for rx in FORBID[1:] for m in rx.finditer(read(SELF_SHELL))],
   'self-hosted hub fork: only the reserved-handle regex "jebb" (functional); no repo path, no other private string (%s)' % _sh)
# Key 2 B1: never claim affiliation with X ("Affiliated with X" only ever as "Not affiliated with X")
AFFIL = re.compile(r'(?<!not )affiliated with x\b', re.I)
bad = []
for f in files(SITE):
    if f.endswith(TEXT):
        t = re.sub(r'<[^>]+>', ' ', read(os.path.join(SITE, f)))
        if 'Affiliated with X Corp.' in t or AFFIL.search(re.sub(r'\s+', ' ', t)):
            bad.append(f)
ok(not bad, 'no rendered page says "Affiliated with X" without "Not " before it (%s)' % bad)
ok('Affiliated with X Corp.' not in read(os.path.join(SITE, 'about.html')) and '<li>%s</li>' % brand['nonAffiliation'] in read(os.path.join(SITE, 'about.html')),
   'about.html: the "is not" list uses brand.nonAffiliation only')
# Key 2 C5: the disclosure mark comes from brand.json, never typed into hub sources
lit = [n for d in ('templates', 'partials') for n in os.listdir(os.path.join(SRC, d))
       if n.endswith(TEXT) and 'WHOMARK' in read(os.path.join(SRC, d, n))]
ok(not lit, 'hub/src templates + partials: no literal WHOMARK (use {{brand.disclosureMark}}) (%s)' % lit)
ok('## Provenance labels (%s)' % brand['disclosureMark'] in read(os.path.join(SITE, 'llms.txt')), 'llms.txt: provenance heading renders brand.disclosureMark')
# Key 2 C6: fonts self-hosted (OFL), no Google Fonts requests, font-src 'self'
gf = [f for f in files(SITE) if f.endswith(TEXT) and re.search(r'fonts\.(googleapis|gstatic)\.com', read(os.path.join(SITE, f)))]
ok(not gf, 'hub/site: no Google Fonts links (%s)' % gf)
hcss = read(os.path.join(SITE, 'hub.css'))
ok('@font-face' not in hcss and 'Newsreader' not in hcss, 'hub.css: system sans, no Newsreader font-face')
_styles = read(os.path.join(SITE, 'styles.css'))
_stack = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif'
ok(_styles.count(_stack) >= 2 and 'Newsreader' not in _styles, 'styles.css: --ui and --display are the system sans stack')
ok(site['theme']['bg'] == '#ffffff' and site['theme']['nav-bg'] == '#ffffff' and site['theme']['surface'] == '#f7f9f9'
   and site['theme']['border'] == '#eff3f4' and site['theme']['text'] == '#0f1419' and site['theme']['text-muted'] == '#536471'
   and site['theme']['accent'] == '#1d9bf0' and site['theme']['primary-bg'] == '#0f1419' and site['theme']['primary-fg'] == '#ffffff',
   'site.json theme is X light by default, black primary pill')
ok("font-src 'self'" in json.dumps(json.load(open(os.path.join(ROOT, 'hub', 'firebase.json')))), "firebase.json header CSP: font-src 'self'")
for f in files(SITE):
    if not f.endswith(TEXT):
        continue
    t = read(os.path.join(SITE, f))
    if f == 'about.html':
        ok(brand['contactPhone'] in t and brand['mailingAddress'] in t, 'about.html shows the phone and the mailing address')
    elif f == 'partners/dogacademy/index.html':
        ok(brand['contactPhone'] in t and 'Ocean Park' not in t and 'CA 90405' not in t, 'partner room home shows the public phone and no street address')
    else:
        ok(brand['contactPhone'] not in t and '539-5005' not in t and 'Ocean Park' not in t and 'CA 90405' not in t, '%s: no phone or mailing address (About only)' % f)
    emails = set(re.findall(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', t)) - {brand['takedownEmail'], 'you@email.com'}
    ok(not emails, '%s: the only email is %s (plus the sign-in field placeholder) (%s)' % (f, brand['takedownEmail'], sorted(emails)))

# ---- shell_drift: OK with the CSP rule enforced (empty legacy list), with and without the hosting config ----
def drift(d, legacy=()):
    out = d.rstrip('/') + '.json'; lf = d.rstrip('/') + '.legacy.json'
    json.dump({'rooms': list(legacy)}, open(lf, 'w'))
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'shell_drift.py'), d, '--json', out, '--csp-legacy', lf], capture_output=True, text=True)
    j = json.load(open(out))
    return j[0] if isinstance(j, list) else (j.get('rooms') or [j])[0]

with tempfile.TemporaryDirectory() as t:
    d = os.path.join(t, 'site'); shutil.copytree(SITE, d)
    r = drift(d)
    ok(r['status'] == 'FORK' and r['layers'].get('forkDiffLines') == 2 and not r['findings'] and not r['warnings'], 'shell_drift hub/site = FORK (hub-only header fork: 2 diff lines), no findings or warnings, CSP enforced (%s %s)' % (r['findings'][:3], r['warnings'][:3]))
    fb = json.load(open(os.path.join(ROOT, 'hub', 'firebase.json')))
    shutil.copy(os.path.join(ROOT, 'hub', 'firebase.json'), os.path.join(d, 'firebase.json'))
    r = drift(d)
    ok(r['status'] == 'FORK' and r['layers'].get('forkDiffLines') == 2 and not r['findings'] and not r['warnings'], 'shell_drift hub/site + hub/firebase.json headers = FORK (%s %s)' % (r['findings'][:3], r['warnings'][:3]))
    hs = fb['hosting']
    hdr = {h['key']: h['value'] for e in hs['headers'] for h in e['headers']}
    ok(hs['public'] == 'site' and not hs.get('redirects') and not hs.get('rewrites'), 'hub/firebase.json: public site, no redirects or rewrites')
    allh = {h['key']: h['value'] for e in hs['headers'] if e['source'] == '**' for h in e['headers']}
    jsonh = {h['key']: h['value'] for e in hs['headers'] if e['source'] == '**/*.json' for h in e['headers']}
    ok('X-Robots-Tag' not in allh and allh.get('Content-Security-Policy') == CSP_AUTH + "; frame-ancestors 'none'", 'hub/firebase.json: no site-wide X-Robots-Tag; header CSP = CSP_AUTH + frame-ancestors (static pages stay strict through their own meta CSP: browsers enforce both)')
    ok(jsonh == {'X-Robots-Tag': 'noindex'}, 'hub/firebase.json: JSON data files stay noindex')
    rc = json.load(open(os.path.join(ROOT, 'hub', '.firebaserc')))
    ok(hs.get('target') == 'hub' and 'site' not in hs and rc['targets']['subx-skins']['hosting']['hub'] == ['subx-hub'],
       'hub/firebase.json deploys to target hub = site subx-hub (never the subx-skins site, whose live channel is SubX Master)')
    # any other local shell copy is drift: only the declared self-hosted copy may exist
    shutil.copy(os.path.join(ROOT, 'factory', 'factory.js'), os.path.join(d, 'factory.js'))
    r = drift(d)
    ok(r['status'] == 'DRIFT', 'a second local factory.js copy in the hub = DRIFT')
    os.remove(os.path.join(d, 'factory.js'))
    # an edited self-hosted shell is drift (sha256 no longer the declared one)
    sp = os.path.join(d, SHELL_REL); orig = open(sp, 'rb').read(); open(sp, 'ab').write(b'//x\n')
    r = drift(d)
    ok(r['status'] == 'DRIFT' and any('undeclared edit' in x for x in r['findings']), 'an edited self-hosted shell = DRIFT (undeclared edit)')
    open(sp, 'wb').write(orig)
    os.remove(os.path.join(d, 'firebase.json'))  # (a strict header CSP would still cover a weak meta; test the meta alone)
    h = read(os.path.join(d, 'about.html')).replace("script-src 'self';", "script-src 'self' https:;", 1)
    open(os.path.join(d, 'about.html'), 'w').write(h)
    r = drift(d)
    ok(r['status'] == 'DRIFT' and any('about.html' in x for x in r['findings']), 'a weakened meta CSP on one hub page = DRIFT')
ok([f for f in files(SITE) if f.endswith('factory.js')] == [SHELL_REL], 'hub/site has exactly one local factory.js: the self-hosted %s' % SHELL_REL)

# ---- dummy rename flows through every hub page ----
dummy = json.loads(json.dumps(brand))
dummy.update({'name': 'Quillnest', 'legalEntity': 'Quillnest Labs, Inc.', 'primaryDomain': 'quillnest.example', 'shortName': 'Quill',
              'tagline': 'Tiny tables for loud ideas.', 'takedownEmail': 'notices@quillnest.example', 'topicPathPrefix': '/z/',
              'reviewerLine': 'a human reviewer at Quillnest Labs, Inc.', 'taglineOptions': ['Tiny tables for loud ideas.'],
              'contactPhone': '+1-555-010-0199', 'mailingAddress': '1 Example Way, Testville, ZZ 00000',
              'roomNoun': {'one': 'table', 'many': 'tables', 'article': 'a', 'One': 'Table', 'Many': 'Tables'},
              'topicNoun': {'one': 'theme', 'many': 'themes', 'One': 'Theme', 'Many': 'Themes'},
              'disclosureMark': 'MAKERMARK', 'nonAffiliation': 'Not affiliated with anyone else.', 'notAdvice': 'Opinions only.',
              'footer': '(c) {{year}} {{brand.legalEntity}} · Terms · Privacy · Report: {{brand.takedownEmail}}'})
# internal ids that are not brand copy: the pin's repo path, the siteId / project ids, a storage key
ALLOW = ['jebbdykstra99/subx-factory', 'subx-factory', '"siteId": "subx"', 'subx-skins', 'subx.vid',
         'subx-hub-theme', 'subx_theme', 'subxSetHubTheme', '--subx-cat-color',
         # The Arena placements (2026-12-17): fixed analytics tags and placement ids, not brand copy
         'utm_source=subx&amp;utm_medium=', 'data-arena-placement="subx-topbar"', 'data-arena-placement="subx-spotlight"',
         # Privacy 10b heading (CLO redline, 2026-12-19): The Arena's own domain, not hub brand copy
         'The Arena (arena.subx.it)']
with tempfile.TemporaryDirectory() as t:
    bp = os.path.join(t, 'brand.json'); json.dump(dummy, open(bp, 'w'))
    out = os.path.join(t, 'site')
    BR.Renderer(SRC, bp, out).run()
    names = files(out)
    ok('z/index.html' in names and 't/index.html' not in names, 'rename: topic index follows topicPathPrefix (/z/)')
    def rename_left(f, t_):
        """Brand literals left in rendered file f with text t_ (the rename check)."""
        for a in ALLOW:
            t_ = t_.replace(a, '')
        if f == 'terms.html':
            # The Agent Room API keys / Abuse Costs clause names the legal entity literally (Jebb, 12 Dec 2026):
            # only the exact string "SubX, LLC", and only in terms.html, is allowed. A bare "SubX" still fails.
            t_ = t_.replace('SubX, LLC', '')
        if f == 'assets/brand/daily/manifest.ship.json':
            t_ = t_.replace('"schema":"subx-cat-rotation-ship/1"', '"schema":"cat-rotation-ship/1"')
        found = []
        for m in re.finditer(r'sub\s?x|whomark™|small rooms for big|\broom\b|\brooms\b|\btopics?\b', t_, re.I):
            if m.group(0).lower().startswith('sub') or 'small rooms' in m.group(0).lower() or m.group(0) == 'WHOMARK™':
                found.append('%s: %r' % (f, t_[max(0, m.start() - 30):m.end() + 20]))
        return found
    left = []
    for f in names:
        if not f.endswith(TEXT) or f == SHELL_REL or f == _si_rel:
            # the self-hosted shell and its lazy factory-signin.js are upstream forks, not brand copy
            continue
        left += rename_left(f, read(os.path.join(out, f)))
    ok(not left, 'rename: zero "SubX" / "subx.it" / old tagline literals left in any rendered file outside brand.json (%d: %s)' % (len(left), left[:4]))
    ok(not rename_left('terms.html', 'you agree to pay SubX, LLC’s reasonable costs') and not rename_left('terms.html', 'SubX, LLC will not take'),
       'rename self-test: the exact string "SubX, LLC" is allowed in terms.html')
    ok(rename_left('terms.html', 'welcome to SubX') and rename_left('terms.html', 'pay SubX, LLC then visit SubX') and rename_left('terms.html', 'see subx.it'),
       'rename self-test: a bare "SubX" (or "subx.it") in terms.html still fails')
    ok(rename_left('about.html', 'operated by SubX, LLC') and rename_left('privacy.html', 'SubX, LLC') and rename_left('index.html', 'SubX, LLC'),
       'rename self-test: "SubX, LLC" on any other hub page still fails')
    for f in [x for x in names if x.endswith('.html')]:
        h = read(os.path.join(out, f))
        fm = re.search(r'<footer class="legal-footer"[^>]*>(.*?)</footer>', h, re.S)
        ok(fm is not None and 'Quillnest Labs, Inc.' in fm.group(1) and 'notices@quillnest.example' in fm.group(1), 'rename: %s footer carries the new legal entity + email' % f)
        ok('Quillnest' in re.search(r'<title>(.*?)</title>', h).group(1), 'rename: %s title carries the new name' % f)
    about = read(os.path.join(out, 'about.html'))
    ok('+1-555-010-0199' in about and '1 Example Way' in about and 'MAKERMARK' in about and 'Tables' in about, 'rename: About shows the new phone, address, mark and room noun')
    idx_ = read(os.path.join(out, 'index.html'))
    ok('Tiny tables for loud ideas.' in idx_ and 'class="hub-tagline"' in idx_ and '>Post in a table</button>' in idx_ and 'Read by theme; join a table to talk.' not in idx_,
       'rename: home tagline and Post in a room noun follow brand.json')
    ok('href="/z/"' in read(os.path.join(out, 'about.html')), 'rename: about links the topic index under the renamed prefix')
    s_ = json.load(open(os.path.join(out, 'site.json')))
    ok(s_['name'] == 'Quillnest' and s_['domain'] == 'quillnest.example' and 'z/index.html' in s_['shell']['noShell'][2], 'rename: site.json name, domain and noShell path follow brand.json')
    cfgj = read(os.path.join(out, 'assets', 'whomark', 'config.json'))
    ok('AI-made · AI steward' in cfgj and 'Quill' not in cfgj and 'Sub' + 'X' not in cfgj, 'rename: vendored whomark config carries no brand (steward label is "AI-made · AI steward")')
    ok('data-whomark-steward="true">AI-made · AI steward' in read(os.path.join(out, 'hub.js')) and
       '.post-steward-pill[title^="Operated by Quill"]' in read(os.path.join(out, 'assets', 'whomark', 'whomark.js')),
       'rename: hub.js steward label and the whomark.js shell-pill selector follow the brand')
    d2 = os.path.join(t, 'drift', 'site'); shutil.copytree(out, d2)
    r = drift(d2)
    ok(r['status'] == 'FORK' and r['layers'].get('forkDiffLines') == 2 and not r['findings'] and not r['warnings'], 'rename: shell_drift still FORK (%s)' % r['findings'][:3])
    # topic template (HUB_COPY 4a-4e) renders every state with a dummy topic; topic text is escaped and never token-expanded
    rr = BR.Renderer(SRC, bp, os.path.join(t, 'tt')).run()
    full = {'slug': 'tide-pools', 'name': 'Tide <Pools>', 'description': 'Rock pools {{brand.name}}', 'longDescription': 'All about pools.',
            'goodPosts': 'Photos.', 'offTopic': 'Surfing.', 'rulesShort': 'Be kind.', 'status': 'hidden', 'legalProfile': 'alcohol-21'}
    th = rr.render_topic(full)
    ok('<h1>Tide &lt;Pools&gt;</h1>' in th and '&#123;&#123;brand.name&#125;&#125;' in th and '{{' not in th and '<!--' not in th, 'topic template: escaped, no token expansion, no leftovers or comments')
    ok(HEAD_RE.match(th) is not None and 'quillnest.example/z/tide-pools/' in th and 'Quillnest Labs, Inc.' in th and 'href="/z/"' in th, 'topic template: strict CSP first, topic URL under the renamed prefix, footer')
    ok('Not live yet.' in th and 'All about pools.' in th and 'Be kind.' in th and 'community guidelines' not in th and '21+ only.' in th, 'topic template: hidden + closed = not-live state; optional copy shows when present')
    ok('A Quillnest theme ·' in th and '<h2>About this theme</h2>' in th and 'A Quillnest table' not in th and 'About this table' not in th and 'Browse tables' in th,
       'topic template: header and About heading use topicNoun (theme); the live-rooms link keeps roomNoun (tables)')
    rr.cfg['topics'] = dict(rr.cfg.get('topics', {}), open=True, showDoorways=True)
    th = rr.render_topic(dict(full, legacyDomain='tidepoolchat.example'))
    ok('just getting started' in th and 'Not live yet.' not in th and 'Also reachable at tidepoolchat.example.' in th, 'topic template: open hidden state and gated doorway line')
    th = rr.render_topic(dict(full, status='quiet'))
    ok('Quiet lately. New posts welcome.' in th and 'just getting started' not in th, 'topic template: quiet badge')
    th = rr.render_topic(dict(full, status='archived'))
    ok('is resting.' in th and 'Quiet lately' not in th and 'content="noindex,nofollow"' in th, 'topic template: archived = resting, noindex')
    rr.cfg['topics']['hubNoindex'] = False
    ok('content="index,follow"' in rr.render_topic(dict(full, status='active')) and 'content="noindex,nofollow"' in rr.render_topic(dict(full, status='hidden')),
       'topic template: robots follow the status once the hub-wide noindex is lifted')
    ok('content="noindex,nofollow"' in rr.render_topic(dict(full, status='quiet')) and 'Quiet lately. New posts welcome.' in rr.render_topic(dict(full, status='quiet'))
       and 'content="noindex,nofollow"' in rr.render_topic(dict(full, status='eligible')), 'topic template: quiet and eligible stay noindex after the hub-wide noindex is lifted; quiet badge kept')
    th = rr.render_topic(dict(full, status='eligible'))
    ok('just getting started' in th and 'It can show up in search once 20 or more posts' in th and 'Quiet lately' not in th, 'topic template: eligible renders like hidden (open state)')
    rr.cfg['topics']['open'] = False
    ok('Not live yet.' in rr.render_topic(dict(full, status='eligible')), 'topic template: eligible + closed = not-live state')
    rr.cfg['topics']['open'] = True
    th = rr.render_topic({'slug': 'tide-pools', 'title': 'Tide Pools', 'description': 'd', 'status': 'hidden'})
    ok('community guidelines' in th and 'About this' not in th and '21+ only.' not in th and 'not medical' not in th, 'topic template: seed row without long copy = default rules line, no about block, no profile lines')
    for bad_t, why in (({'slug': 'Bad Slug', 'name': 'x', 'description': 'x'}, 'a bad slug'), ({'slug': 'about', 'name': 'x', 'description': 'x'}, 'a reserved slug'),
                       ({'slug': 'quillnest', 'name': 'x', 'description': 'x'}, 'the brand name as a slug'),
                       ({'slug': 'tide-pools', 'name': 'x', 'description': 'x', 'status': 'hold'}, 'a HOLD topic')):
        try:
            rr.render_topic(bad_t); ok(False, 'topic template: %s is refused' % why)
        except BR.RenderError:
            ok(True, 'topic template: %s is refused' % why)
    zt = [f for f in names if f.startswith('z/') and f != 'z/index.html' and f.endswith('.html')]
    ok(len(zt) == len(LIVE_TOPICS) and not any(f.startswith('t/') for f in names), 'rename: all %d topic pages move to /z/<slug>/' % len(zt))
    ok(sorted(f for f in names if f.startswith('z/') and f.endswith('/site.json')) == sorted('z/%s/site.json' % x for x in OPEN_SLUGS), 'rename: the ten open rooms keep their own site.json under /z/')
    def _no_old_brand(f):
        # static stubs may only name the pinned repo path; shell rooms also carry the hub's declared internal ids (ALLOW)
        x = read(os.path.join(out, f))
        for a_ in (ALLOW if f.split('/')[1] in OPEN_SLUGS else ALLOW[:1]):
            x = x.replace(a_, '')
        return 'quillnest.example/z/' in read(os.path.join(out, f)) and 'subx' not in x.lower()
    ok(all(_no_old_brand(f) for f in zt), 'rename: topic pages carry the new domain and prefix, no old brand')
    ok(all((f in s_['shell']['noShell']) == (f.split('/')[1] not in OPEN_SLUGS) for f in zt), 'rename: stub topic pages listed in noShell under /z/, open rooms not')

# ---- Hero Room desktop right rail (2026-11-12) ----
_home = read(os.path.join(SITE, 'index.html'))
ok('data-home-design="hero-room"' in _home, 'home is Hero Room by default')
ok('body.hub-home[data-home-design="hero-room"] .right-panel { display: none; }' not in _home,
   'Hero Room no longer hides the right rail on desktop')
ok('@media (min-width: 1000px)' in _home
   and 'hero-room"] .right-panel' in _home
   and 'display: flex' in _home
   and 'margin-right: var(--right-w)' in _home,
   'Hero Room shows the right rail at 1000px and up, and gives the center column that rail width')
ok('What %s is' % brand['name'] in _home
   and '%s is a home for small public %s' % (brand['name'], brand['roomNoun']['many']) in _home
   and 'this hub at %s brings the live' % brand['primaryDomain'] in _home.lower(),
   'right rail What-brand-is copy is the About sentence, via brand tokens')
ok('What %s is' % brand['name'] in _home
   and 'right-panel-brief-title' in _home
   and 'id="news-feed"' in _home,
   'right rail What-brand-is title uses classes the shell will not overwrite, and keeps the live news-feed (no invented counts)')
_legal = re.search(r'class="right-panel-legal"[^>]*>(.*?)</nav>', _home, re.S)
ok(_legal is not None and all(h in _legal.group(1) for h in (
    '/terms.html', '/privacy.html', '/report.html', '/about.html', '/guidelines.html')),
   'right rail legal nav has Terms, Privacy, Report, About, and Guidelines')
ok('@media (max-width: 900px)' in _home and 'hub-brand-bar { padding-left: 3.8rem; }' in _home,
   'phone brand-bar padding is unchanged')

# ---- Also featured hero stack (2026-11-13) ----
_cfg_home = json.load(open(os.path.join(SRC, 'config.json'), encoding='utf-8'))['home']
ok(_cfg_home.get('hero_layout') == 'also-featured' and _cfg_home.get('hero_also') == [],
   'config.json defaults hero_layout to also-featured and leaves hero_also empty so the stack rotates')
ok('hero_layout' in _cfg_home.get('_doc', '') and 'hero_also' in _cfg_home.get('_doc', '')
   and 'also-featured' in _cfg_home.get('_doc', '') and 'two-rooms' in _cfg_home.get('_doc', '')
   and 'latest' in _cfg_home.get('_doc', '') and 'carousel' in _cfg_home.get('_doc', ''),
   'config.json _doc documents hero_layout values and hero_also pin-or-rotate')
ok('data-hero-layout="also-featured"' in _home and 'data-hero-also=""' in _home,
   'home body defaults data-hero-layout to also-featured and data-hero-also to empty')
ok('id="hub-also"' in _home and 'aria-label="Also featured"' in _home
   and 'id="hub-also-list"' in _home and 'Also featured' in _home,
   'hero includes the Also featured stack markup')
ok('id="hub-hero-split"' in _home and 'class="hero-primary"' in _home,
   'hero wraps the featured room and the stack in a split')
ok('@media (min-width: 1000px)' in _home
   and 'data-hero-layout="also-featured"] .hero-split' in _home
   and 'grid-template-columns: 1fr 230px' in _home
   and 'height: 75%' in _home
   and 'background: var(--border-strong)' in _home
   and '.hub-also::before' in _home,
   'desktop Also featured stack sits to the right of the hero with a 75% --border-strong hairline')
ok('@media (max-width: 999px)' in _home
   and 'data-hero-layout="also-featured"] .hub-also' in _home
   and 'border-top: 1px solid var(--border-strong)' in _home
   and 'margin-top: 16px' in _home,
   'phone Also featured stack sits under the CTA with a horizontal --border-strong hairline')
_hub_js = read(os.path.join(SITE, 'hub.js'))
ok('function resolveAlsoRooms' in _hub_js and 'function watchSuggestedRail' in _hub_js
   and 'function featPick' in _hub_js and 'featPicked.also' in _hub_js,
   'hub.js shows the rotation\'s Also featured pair (next two rooms, test/hub_featured_rotation.test.py) and drops those rooms from the Suggested rooms rail')
ok('–' not in _home[ _home.find('hub-also'): _home.find('hub-also')+800 ]
   and '—' not in _home.split('Also featured')[1][:200] if 'Also featured' in _home else True,
   'Also featured copy has no em or en dash')

# renderer refuses gaps

with tempfile.TemporaryDirectory() as t:
    bad = dict(brand); del bad['tagline']
    bp = os.path.join(t, 'b.json'); json.dump(bad, open(bp, 'w'))
    try:
        BR.Renderer(SRC, bp, os.path.join(t, 'o')).run(); ok(False, 'renderer refuses a brand.json missing a used key')
    except BR.RenderError as e:
        ok('tagline' in str(e), 'renderer refuses a brand.json missing a used key (%s)' % e)
    bad = dict(brand, topicPathPrefix='/../')
    json.dump(bad, open(bp, 'w'))
    try:
        BR.Renderer(SRC, bp, os.path.join(t, 'o2')); ok(False, 'renderer refuses a topicPathPrefix outside /x/')
    except BR.RenderError:
        ok(True, 'renderer refuses a topicPathPrefix outside /x/')

# ---- 2026-12-10 batch: posting gate seed, data-only rooms, room photos, search, Minerva review blockers ----
import importlib.util as _ilu
_sp = _ilu.spec_from_file_location('seed_allowed_sites', os.path.join(ROOT, 'tools', 'seed_allowed_sites.py'))
SEED = _ilu.module_from_spec(_sp); _sp.loader.exec_module(SEED)
_td = SEED.build_topic_docs()
ok([d['siteId'] for d in _td] == ['t-' + x for x in OPEN_SLUGS] and all(d['allowed'] is True and d['source'] == 'topics.openSlugs' and d['canonical'] == d['siteId'] for d in _td),
   'seed --topics: one t-<slug> allowlist doc per openSlugs entry, derived, allowed true')
_rooms_ids = [r.get('siteId') for r in json.load(open(os.path.join(ROOT, 'rooms.json'), encoding='utf-8'))['rooms']]
_default = SEED.build_docs()
ok(len(_rooms_ids) == len(set(_rooms_ids)) and len(_default) == len(_rooms_ids) + len(SEED.ALIASES)
   and set(_rooms_ids) <= {d['siteId'] for d in _default} and not any(d['siteId'].startswith('t-') for d in _default),
   'seed default plan is derived from the data: every rooms.json siteId (%d) plus the %d aliases, no t- docs' % (len(_rooms_ids), len(SEED.ALIASES)))
_seed_src = read(os.path.join(ROOT, 'tools', 'seed_allowed_sites.py'))
ok('.delete(' not in _seed_src and 'def apply_topics' in _seed_src, 'seed --topics is add-only (no delete call anywhere in the tool)')
ok(SEED.diff_docs(_td, {d['siteId']: dict(d) for d in _td}) == [], 'seed --topics is idempotent: a second run writes nothing')
try:
    SEED.build_topic_docs(open_slugs=['books', 'not-a-seed-topic'])
    ok(False, 'seed --topics refuses an unknown slug')
except SEED.SeedError:
    ok(True, 'seed --topics refuses an unknown slug (same gate as the build)')
_r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'seed_allowed_sites.py'), '--topics'], capture_output=True, text=True)
ok(_r.returncode == 0 and 'DRY RUN (--topics, add-only)' in _r.stderr and '"t-books"' in _r.stdout, 'seed --topics dry run by default prints the exact docs and writes nothing')
_r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'seed_allowed_sites.py'), '--topics', '--apply'], capture_output=True, text=True, env=dict(os.environ, GOOGLE_APPLICATION_CREDENTIALS=''))
ok(_r.returncode == 2 and '--project subx-skins' in _r.stderr, 'seed --topics --apply refuses without --project subx-skins and credentials')
for _rf in ('firestore.rules.BASELINE_box_subx-og', 'firestore.rules.proposed'):
    _rt = read(os.path.join(ROOT, 'rules', _rf))
    ok("^t-[a-z0-9]+(-[a-z0-9]+)*$" in _rt, '%s: t- ids must be well-formed topic ids' % _rf)
_rb = read(os.path.join(ROOT, 'rules', 'firestore.rules.BASELINE_box_subx-og'))
ok("] || topicSite(data.siteId);" in _rb and "data.get('allowed', false) == true" in _rb, 'baseline rules: hardcoded list unchanged, t- ids only through config/allowedSites with allowed == true')
_ci = read(os.path.join(ROOT, '.github', 'workflows', 'ci.yml'))
ok('npm run test:topics' in _ci and 'npm run test:topics:baseline' in _ci, 'CI runs the topic room emulator suites (proposed and baseline)')

# data-only rooms: openCap from config, an unscored 11th slug renders everything
import shutil as _sh
def _render_with(mut):
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'src'); _sh.copytree(os.path.join(ROOT, 'hub', 'src'), src)
        c = json.load(open(os.path.join(src, 'config.json'), encoding='utf-8')); mut(c)
        json.dump(c, open(os.path.join(src, 'config.json'), 'w', encoding='utf-8'))
        out = os.path.join(tmp, 'out')
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'brand_render.py'), '--src', src, '--out', out], capture_output=True, text=True)
        got = {}
        if r.returncode == 0:
            for rel in ('index.html', 'rooms.html', 't/index.html', 'site.json', 'hub.js', 'sitemap.xml', 't/birding/index.html', 't/birding/site.json', 't/birding/og.png', 't/books/index.html'):
                fp = os.path.join(out, rel)
                got[rel] = open(fp, 'rb').read() if os.path.isfile(fp) else None
        return r, got
_extra = next(t['slug'] for t in STUB_TOPICS if t['slug'] == 'birding') if any(t['slug'] == 'birding' for t in STUB_TOPICS) else None
if _extra:
    _r, _g = _render_with(lambda c: c['topics']['openSlugs'].append('birding'))
    ok(_r.returncode == 0, 'data-only: one extra slug in openSlugs builds (%s)' % _r.stderr[-200:])
    if _r.returncode == 0:
        _bs = json.loads(_g['t/birding/site.json'])
        _bh = _g['t/birding/index.html'].decode()
        ok(_bs['siteId'] == 't-birding' and 'id="thoughts-compose-input"' in _bh and '<meta name="robots" content="noindex,nofollow">' in _bh,
           'data-only: the 11th room gets siteId t-birding, a real composer and noindex from its slug alone')
        ok(_g['t/birding/og.png'] is not None and _g['t/birding/og.png'][:4] == b'\x89PNG' and 'content="https://%s/t/birding/og.png"' % brand['primaryDomain'] in _bh,
           'data-only: the 11th room gets its own og_card share card')
        ok(b'/t/birding/' not in _g['sitemap.xml'], 'data-only: the new hidden room stays out of the sitemap')
        ok(b'href="/t/birding/"' in _g['t/index.html'] and b'data-room="birding" data-score="0.0"' in _g['t/index.html'] and b'/t/birding/' in _g['site.json'],
           'data-only: a room with no popularScores entry scores 0 and is listed last in /t/ and in Explore (K2)')
        ok(b'"room":"birding"' in _g['hub.js'], 'data-only: the new room is in hub search')
        ok(b'<figure class="topic-room-photo">' not in _g['t/birding/index.html'], 'data-only: no heroImages entry = no photo, nothing breaks')
_r, _g = _render_with(lambda c: c['topics'].update(openCap=9))
ok(_r.returncode != 0 and 'topics.openCap' in _r.stderr, 'openCap from config: 10 open slugs over a cap of 9 fail the build')
for _bad in (0, True, 'x', 5000):
    _r, _g = _render_with(lambda c, b=_bad: c['topics'].update(openCap=b))
    ok(_r.returncode != 0 and 'openCap' in _r.stderr, 'openCap %r is refused' % (_bad,))
_r, _g = _render_with(lambda c: c['topics']['openSlugs'].append('Bad Slug'))
ok(_r.returncode != 0, 'a bad slug is still refused')

# room photos (topics.heroImages, Minerva 2026-12-10): static figure, visible credit, photo share card
_hi = cfg['topics']['heroImages']
ok(sorted(_hi) == sorted(WAVE1) and all(len(_hi[k]['items']) == 1 for k in WAVE1), 'heroImages: one reviewed photo per wave-1 room')
for _s in WAVE1:
    _it = _hi[_s]['items'][0]
    _ph = read(os.path.join(SITE, 't', _s, 'index.html'))
    ok('<figure class="topic-room-photo">' in _ph and 'alt="%s"' % _it['alt'].replace('"', '&quot;') in _ph, '%s: header photo with its alt text' % _s)
    ok('class="topic-room-credit">Photo: <a href="%s"' % _it['sourceUrl'] in _ph and '>%s</a> · <a href="%s"' % (_it['credit'], _it['licenseUrl']) in _ph and '>%s</a> · cropped</figcaption>' % _it['license'] in _ph,
       '%s: visible credit, license and source links' % _s)
    ok('content="https://%s%s"' % (brand['primaryDomain'], _it['og']) in _ph and os.path.isfile(os.path.join(SITE, _it['og'].lstrip('/'))), '%s: og:image is the room photo share card' % _s)
    ok('<meta property="og:image:alt" content="%s on %s">' % (next(t['title'] for t in LIVE_TOPICS if t['slug']==_s), brand['name']) in _ph
       and '<meta name="twitter:image" content="https://%s%s">' % (brand['primaryDomain'], _it['og']) in _ph,
       '%s: share alt is "<Topic> on SubX" and twitter:image matches og:image' % _s)
    ok('<script src="/shell/' not in _ph or 'factory-hero.js' not in _ph, '%s: no hero JS needed for the photo' % _s)
    _sj = json.load(open(os.path.join(SITE, 't', _s, 'site.json'), encoding='utf-8'))
    ok(_sj.get('heroImages', {}).get('items', [{}])[0].get('src') == _it['src'], '%s: site.json carries the heroImages block' % _s)
ok('>Public domain</a>' in read(os.path.join(SITE, 't', 'camping', 'index.html')) and 'CanyonlandsNPS' in read(os.path.join(SITE, 't', 'camping', 'index.html')), 'camping shows its CanyonlandsNPS public domain credit')
ok('ShenandoahNPS' in read(os.path.join(SITE, 't', 'photography', 'index.html')) and 'N. Lewis, NPS' not in read(os.path.join(SITE, 't', 'photography', 'index.html')), 'photography shows its ShenandoahNPS credit')
ok('Videographer%27s_Sunset_Silhouette' in read(os.path.join(SITE, 't', 'photography', 'index.html')), 'photography source URL keeps its %27 encoding')
_css = read(os.path.join(SITE, 'hub.css'))
ok('html[data-theme="dark"] .topic-room-photo img { border: 1px solid' in _css, 'dark mode: 1px hairline on the room photo frame')
for _mut, _why in ((lambda c: c['topics']['heroImages']['books']['items'][0].update(reviewed=False), 'not reviewed'),
                   (lambda c: c['topics']['heroImages']['books']['items'][0].update(license='All rights reserved'), 'bad license'),
                   (lambda c: c['topics']['heroImages']['books']['items'][0].update(src='/assets/hero/t-books/missing.webp'), 'missing file'),
                   (lambda c: c['topics']['heroImages']['books']['items'][0].update(src='/assets/hero/gpchat/x.webp'), 'outside the room folder'),
                   (lambda c: c['topics']['heroImages']['books']['items'][0].update(sourceUrl="https://x.org/a'b"), 'quote in URL'),
                   (lambda c: c['topics']['heroImages']['books']['items'][0].pop('credit'), 'no credit')):
    _r, _g = _render_with(_mut)
    ok(_r.returncode != 0 and 'heroImages' in _r.stderr, 'heroImages refused: %s' % _why)
_r, _g = _render_with(lambda c: c['topics']['heroImages']['books'].update(items=[]))
ok(_r.returncode == 0 and b'<figure class="topic-room-photo">' not in _g['t/books/index.html'], 'heroImages: empty items is a placeholder slot (no photo, build passes)')

# Quinn D1: hub search finds topic rooms by name, slug, tagline or keywords
_js = read(os.path.join(SITE, 'hub.js'))
_m = re.search(r'var TOPIC_SEARCH = \((\[.*?\])\)\.filter', _js)
_ts = json.loads(_m.group(1)) if _m else []
ok([x['room'] for x in _ts][:10] and set(WAVE1) <= {x['room'] for x in _ts} and all(x['url'] == '/t/%s/' % x['room'] for x in _ts), 'search: every open topic room is in hub search with its /t/<slug>/ link')
_node_search = r"""
const T = %s;
function blob(r){return ((r.name||'')+'\n'+(r.room||'')+'\n'+(r.domain||'')+'\n'+(r.tagline||'')+'\n'+(r.keywords||[]).join('\n')).toLowerCase();}
const q = s => T.filter(r => blob(r).indexOf(s.toLowerCase()) !== -1).map(r => r.room);
const out = {name: q('Board Games'), slug: q('cute-animals'), tag: q('groans'), kw: q('tabletop'), none: q('zzzz')};
console.log(JSON.stringify(out));
""" % json.dumps(_ts)
_r = subprocess.run(['node', '-e', _node_search], capture_output=True, text=True)
_o = json.loads(_r.stdout or '{}')
ok(_o.get('name') == ['board-games'] and _o.get('slug') == ['cute-animals'] and _o.get('tag') == ['jokes'] and 'board-games' in _o.get('kw', []) and _o.get('none') == [],
   'search: topic rooms match by name, slug, tagline and keywords (%s)' % _r.stdout.strip())
ok("(r.keywords || []).join('\\n')" in _js and "var url = topic ? r.url : safeUrl(" in _js, 'search: hub.js matches keywords and links topic hits to /t/<slug>/')
# Quinn P2: "topic" / "topics" return every topic room (and no domain room unless its own text says topic)
_rb = re.search(r'function roomBlob\(r\) \{(.*?)\n    \}', _js, re.S).group(0)
_doms = json.load(open(os.path.join(ROOT, 'hub', 'src', 'rooms.json'), encoding='utf-8'))['rooms']
_ns = "const searchRooms = %s;\n%s\nconst q = s => { s = s.toLowerCase(); return searchRooms.filter(r => roomBlob(r).indexOf(s) !== -1).map(r => r.room); };\n" \
      "console.log(JSON.stringify({topic: q('topic'), topics: q('Topics'), books: q('books')}));" % (json.dumps(_doms + _ts), _rb)
_r = subprocess.run(['node', '-e', _ns], capture_output=True, text=True)
_o = json.loads(_r.stdout or '{}')
_topic_ids = {x['room'] for x in _ts}
_dom_ids = {d.get('room') for d in _doms}
ok(set(_o.get('topic', [])) & _topic_ids == _topic_ids and set(_o.get('topics', [])) & _topic_ids == _topic_ids
   and not ((set(_o.get('topic', [])) | set(_o.get('topics', []))) & _dom_ids - {d.get('room') for d in _doms if 'topic' in json.dumps(d).lower()}),
   'search: "topic" and "topics" return all %d open topic rooms (Quinn P2) %s' % (len(_topic_ids), (_r.stdout.strip() or _r.stderr.strip())[:200]))

# Minerva PR119 visual review blockers (each a regression test)
_src_css = read(os.path.join(ROOT, 'hub', 'src', 'templates', 'hub.css'))
ok('clamp(32px, 3.2vw, 52px)' not in _src_css, 'B1: no blanket clamp shrinking every featured hero name')
ok('h1.hub-hero-name.hub-hero-name[data-long] { font-size: min(72px, 16.5cqi); }' in _src_css and "length >= 10) el.setAttribute('data-long'" in _js,
   'B1: only long names (10+ characters, e.g. buffettchat) scale to the card; others keep 72px')
_ix = read(os.path.join(ROOT, 'hub', 'src', 'templates', 'index.html'))
_lap = _ix[_ix.index('@media (min-width: 1000px) {'):][:700]
ok('body.hub-home.topic-room .right-panel' in _lap and 'body.hub-home.topic-room .main' in _lap and 'margin-right: var(--right-w)' in _lap,
   'B2: topic rooms keep the right rail and its .main margin from 1000px (laptop widths)')
ok("if (topicSlug && !feed) watchSuggestedRail(" in _js, 'B2/nit: topic rooms paint the interleaved domain + topic rail (never the shell list with held rooms)')
_bk = read(os.path.join(SITE, 't', 'books', 'index.html'))
ok('<a class="topic-room-brand" href="/" aria-label="%s home"><span class="brand-icon hub-page-cat" aria-hidden="true"></span><span class="hub-wordmark">%s</span></a>' % (brand['name'], brand['name']) in _bk,
   'B3: topic room header carries the cat + wordmark row')
ok('.topic-room-brand { display: none; }' in _css and re.search(r'@media \(max-width: 900px\) \{\s*\.topic-room-brand \{ display: inline-flex;', _css), 'B3: the brand row shows on phone only (under 901px)')
ok('.rb-track-title, .rb-all { white-space: nowrap; }' in _css and '.rb { scroll-margin-top: 64px; }' in _css, 'nits: one-line track heads, sticky bar clears the section')
ok('data-uploads="off"' in _bk and 'body.topic-room[data-uploads="off"] #compose-btn-image { display: none !important; }' in _css, 'nit: Add photo hidden where imageUploads is false')
ok('Topic rooms</a></p>' in _bk and '>Topics</a></p>' not in _bk, 'nit: breadcrumb says Topic rooms, like the nav')
ok(':root .rb-link:focus-visible, :root .rb-all:focus-visible, :root .rb-chip:focus-visible' in _css and 'outline: 3px solid var(--accent-ink) !important' in _css, 'nit: 3px focus ring on cards and chips beats the global 2px rule')

# ---- Minerva re-review 0d4e0edd (rr2): startups desktop focal, jokes credit ----
_st = read(os.path.join(SITE, 't', 'startups', 'index.html'))
ok('style="--room-focal: 50% 45%; --room-focal-desktop: 50% 0%"' in _st, 'startups: phone focal 50% 45% kept, desktop strip focal 50% 0% from config (focalDesktop)')
_css3 = read(os.path.join(SITE, 'hub.css'))
ok('object-position: var(--room-focal, var(--room-focal-desktop, 50% 50%)); }' in _css3
   and '@media (min-width: 701px) { .topic-room-photo img { object-position: var(--room-focal-desktop, var(--room-focal, 50% 50%)); } }' in _css3,
   'room photo: desktop (701px up) uses focalDesktop, phone uses focal; each falls back to the other')
_r, _g = _render_with(lambda c: c['topics']['heroImages']['startups']['items'][0].update(focalDesktop='top'))
ok(_r.returncode != 0 and 'focalDesktop' in _r.stderr, 'heroImages: a malformed focalDesktop is refused')
_jk = read(os.path.join(SITE, 't', 'jokes', 'index.html'))
ok('>Meissen Manufactory, via The Met</a> · <a' in _jk, 'jokes: credit names Meissen Manufactory (credits.json credit line)')

# ---- credits.html: topic-room photo credits generated from topics.heroImages (Jebb OK 2026-12-10 9:30) ----
_cr = read(os.path.join(SITE, 'credits.html'))
_sec = _cr[_cr.find('<section class="credits-topic-rooms"'):]
_sec = _sec[:_sec.find('</section>')]
_with_photo = []
for _s in OPEN_SLUGS:
    _items = ((cfg['topics'].get('heroImages') or {}).get(_s) or {}).get('items') or []
    if not _items:
        continue
    _with_photo.append(_s)
    _it = _items[0]
    _m = re.search(r'<article id="[^"]+" data-topic-credit="%s">(.*?)</article>' % re.escape(_s), _sec, re.S)
    _row = _m.group(1) if _m else ''
    _room = read(os.path.join(SITE, 't', _s, 'index.html'))
    _fig = re.search(r'<figcaption class="topic-room-credit">(.*?)</figcaption>', _room, re.S)
    _figt = _fig.group(1) if _fig else ''
    ok(bool(_row) and 'href="%s"' % _it['sourceUrl'] in _row and '>%s</a>' % _it['credit'] in _row
       and 'href="%s"' % _it['licenseUrl'] in _row and '>%s</a>' % _it['license'] in _row
       and 'href="%s"' % _it['sourceUrl'] in _figt and 'href="%s"' % _it['licenseUrl'] in _figt and '>%s</a>' % _it['license'] in _figt,
       'credits.html: %s has a topic-room photo credit row with the same credit, license text and URLs as its room page' % _s)
ok(len(re.findall(r'data-topic-credit="', _sec)) == len(_with_photo) and len(_with_photo) == len([s_ for s_ in WAVE1]),
   'credits.html: one topic-room photo credit row per open topic room with a hero (%d)' % len(_with_photo))
ok('publicdomain/mark/1.0/' in re.search(r'data-topic-credit="pets">(.*?)</article>', _sec, re.S).group(1)
   and 'publicdomain/mark/1.0/' in re.search(r'data-topic-credit="camping">(.*?)</article>', _sec, re.S).group(1)
   and 'CanyonlandsNPS' in re.search(r'data-topic-credit="camping">(.*?)</article>', _sec, re.S).group(1),
   'credits.html: pets and camping use the Public Domain Mark deed')

# ---- Quinn P2 #119 (32de16ad): credits.html scrolled sideways at 375px (427px wide); long Commons file-name links ----
_csrc = read(os.path.join(ROOT, 'hub', 'src', 'templates', 'credits.html'))
_csite = read(os.path.join(SITE, 'credits.html'))
_wrap = re.compile(r'\.credits-topic-rooms\s*,\s*\.credits-topic-rooms a\s*\{\s*overflow-wrap:\s*anywhere;\s*\}')
ok(bool(_wrap.search(_csrc)) and bool(_wrap.search(_csite))
   and _csite.find('.credits-topic-rooms a') < _csite.find('</head>'),
   'credits.html: the topic-room photo credit rows wrap long file-name links (overflow-wrap: anywhere) in source and rendered page')
_node = shutil.which('node')
_chrome = os.environ.get('CHROME') or '/usr/bin/google-chrome'
if not _node or not os.path.exists(_chrome) or not os.path.isdir(os.path.join(ROOT, 'node_modules', 'puppeteer-core')):
    print('skip credits.html 375px layout check (no node, Chrome or puppeteer-core)')
else:
    _js = r"""
const req = require('module').createRequire(process.argv[2] + '/package.json');
const puppeteer = req('puppeteer-core');
const { pathToFileURL } = require('url');
const path = require('path');
(async () => {
  const b = await puppeteer.launch({ executablePath: process.argv[3], headless: 'new', args: ['--no-sandbox'] });
  const p = await b.newPage();
  const out = [];
  for (const w of [320, 375]) {
    await p.setViewport({ width: w, height: 812, isMobile: true, deviceScaleFactor: 1 });
    await p.goto(pathToFileURL(path.join(process.argv[2], 'hub', 'site', 'credits.html')).href, { waitUntil: 'load' });
    out.push(await p.evaluate((w) => ({ w, client: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth,
      rows: document.querySelectorAll('[data-topic-credit]').length }), w));
  }
  await b.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(String(e)); process.exit(2); });
"""
    with tempfile.TemporaryDirectory() as _td:
        _f = os.path.join(_td, 'credits_375.cjs')
        open(_f, 'w', encoding='utf-8').write(_js)
        _r = subprocess.run([_node, _f, ROOT, _chrome], capture_output=True, text=True, timeout=120)
    try:
        _res = json.loads(_r.stdout.strip().splitlines()[-1]) if _r.returncode == 0 else []
    except (ValueError, IndexError):
        _res = []
    ok(len(_res) == 2 and all(x['scroll'] <= x['w'] and x['client'] == x['w'] and x['rows'] == len(_with_photo) for x in _res),
       'credits.html (Chrome): no sideways scroll at 375px or 320px, scrollWidth <= viewport (%s)'
       % (', '.join('%dpx: scroll %d' % (x['w'], x['scroll']) for x in _res) or (_r.stdout + _r.stderr).strip()[-300:]))

print('\n%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
