#!/usr/bin/env python3
"""stamp.py needed_optins and script wiring for featured + hero, without a second Show more."""
import os, sys, tempfile, json
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import stamp as S

fails = 0
def ok(cond, msg):
    global fails
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond: fails += 1

ok(S.needed_optins({}) == [], 'no features: no opt-ins')
ok('factory-featured.js' in S.needed_optins({'featured': {'handles': ['x']}}), 'featured block pulls factory-featured.js')
ok('factory-hero.js' in S.needed_optins({'heroImages': {'items': []}}), 'heroImages pulls factory-hero.js')
ok('factory-featured.js' not in S.needed_optins({'heroImages': {'items': []}}), 'hero only does not pull featured')
need = S.needed_optins({'featured': {}, 'heroImages': {'items': []}, 'features': {'reportLoop': True}})
ok(need == ['factory-reports.js', 'factory-featured.js', 'factory-hero.js'], 'opt-in order is stable: reports, featured, hero')

idx = '  <script src="factory-hero.js?v=1"></script>\n  <script src="factory.js?v=4" data-site="site.json?v=1"></script>\n'
wired = S.wire_optins(idx, ['factory-featured.js', 'factory-hero.js'], 5)
ok('factory-featured.js?v=5' in wired and 'factory-hero.js?v=5' in wired, 'wire_optins inserts featured and hero before factory.js')
ok(wired.count('factory-hero.js') == 1, 'old factory-hero.js tag is replaced, not duplicated')
ok(wired.index('factory-featured.js') < wired.index('factory.js?v=4'), 'featured script is before factory.js')

idx2 = '  <script src="factory.js?v=50" data-site="site.json?v=25"></script>\n  <script src="factory-more.js?v=1" defer></script>\n'
alw = S.wire_always(idx2, 51)
ok('factory-md.js?v=51' in alw and 'factory-more.js?v=51' in alw, 'wire_always adds md then more')
ok('factory-more.js?v=1' not in alw and 'defer' not in alw, 'leftover factory-more.js defer tag is stripped')
ok(alw.count('factory-more.js') == 1, 'Show more script is present once')

ok('factory-featured.js' in S.OPTIN and 'factory-hero.js' in S.OPTIN, 'featured and hero are official opt-ins')
ok('factory-featured.js' in S.KNOWN_JS and 'factory-hero.js' in S.KNOWN_JS, 'featured and hero are not unlisted extras')
ok('function addon' not in open(os.path.join(ROOT, 'factory', 'factory.js')).read(), 'factory.js has no addon()')
ok('post-more' not in open(os.path.join(ROOT, 'factory', 'factory-featured.js')).read(), 'featured.js has no Show more control')

rooms = json.load(open(os.path.join(ROOT, 'rooms.json')))
addon_rooms = {'311chat','27chat','415chat','808chat','bartchat','boozechat','boyfriendchat',
               'buffetchat','buffettchat','ciachat','gaichat','popechat','recruitchat','samochat'}
missing = [e['room'] for e in rooms['rooms'] if e['room'] in addon_rooms and 'addon' not in (e.get('allowLoss') or [])]
ok(not missing, 'v1.2.11 addon rooms list addon in allowLoss' + ((' missing: ' + ', '.join(missing)) if missing else ''))

# ---- Wave 4 PR B: factory-dwell.js (first-party page measurement, off by default), hub privacy paragraph ----
import hashlib, re, subprocess, shutil, html as _html
def rd(*p): return open(os.path.join(ROOT, *p), 'rb').read()
alw4 = S.wire_always('  <script src="factory.js?v=60" data-site="site.json?v=2"></script>\n  <script src="factory-dwell.js?v=1"></script>\n', 61)
ok(alw4.index('factory-md.js') < alw4.index('factory-more.js') < alw4.index('factory-dwell.js'), 'wire_always order: md, more, dwell')
ok(alw4.count('factory-dwell.js') == 1 and 'factory-dwell.js?v=1' not in alw4 and 'factory-dwell.js?v=61' in alw4, 'a leftover factory-dwell.js tag is replaced, not duplicated')
ok('factory-dwell.js' in S.ALWAYS_JS and 'factory-dwell.js' in S.KNOWN_JS, 'factory-dwell.js is an always-on file and not an unlisted extra')
sd = open(os.path.join(ROOT, 'tools', 'shell_drift.py')).read()
ok("'factory-dwell.js'" in re.search(r'^SHELL_FILES = .*$', sd, re.M).group(0), 'shell_drift SHELL_FILES lists factory-dwell.js')

core = rd('factory', 'factory.js')
ok(len(core) == 254995 and hashlib.sha256(core).hexdigest() == '92f1f39d16a17beb25e189e277fd66c118cbb9959db6de430db98d974e0e9915', 'factory.js is untouched (254995 B, sha256 92f1f39d)')
ok(core == rd('shell', 'v1.2.12', 'factory.js'), 'shell/v1.2.12/factory.js is byte-identical to factory/factory.js')
dwell = rd('factory', 'factory-dwell.js')
ok(dwell == rd('shell', 'v1.2.12', 'factory-dwell.js'), 'shell/v1.2.12/factory-dwell.js is byte-identical to factory/factory-dwell.js')
ok(len(dwell) < 8192, 'factory-dwell.js stays small (%d B)' % len(dwell))
code = re.sub(r'/\*.*?\*/', '', dwell.decode('utf-8'), flags=re.S)
BANNED = ('document.cookie', 'localStorage', 'sessionStorage', 'indexedDB', 'IndexedDB', 'userAgent', 'navigator.language', 'navigator.languages', 'navigator.platform',
          'screen.', 'window.screen', 'Intl', 'devicePixelRatio', 'innerHTML', 'insertAdjacent', 'eval(', 'new Function', 'XMLHttpRequest', 'document.write', 'AIza',
          'location.search', 'location.hash', 'location.href', 'document.referrer', 'doNotTrack')
ok(not [w for w in BANNED if w in code], 'factory-dwell.js code touches no cookie, storage, IndexedDB, user agent, screen, Intl, locale, query, hash or referrer (%s)' % [w for w in BANNED if w in code])
ok(code.count('sendBeacon(') == 1, 'factory-dwell.js has exactly one sendBeacon call site')
ok(re.findall(r'https?://[A-Za-z0-9./_-]+', code) == ['https://us-central1-subx-skins.cloudfunctions.net/dwell'], 'factory-dwell.js names one URL: the first-party dwell endpoint')
ok("globalPrivacyControl === true" in code and 'site.dwell !== true' in code, 'factory-dwell.js is a no-op under GPC and unless site.dwell is true (default off)')
for name in ('factory/factory-dwell.js', 'test/dwell.test.js'):
    t = open(os.path.join(ROOT, name), encoding='utf-8').read()
    ok('\u2014' not in t and '\u2013' not in t, name + ': no em or en dash')

MEASUREMENT_TEXT = ("First-Party Page Measurement. SubX, LLC uses a lightweight, first-party page-measurement script to understand which pages and posts visitors read. "
  "It records only coarse time-on-page buckets, scroll depth, basic interaction counts (such as opening a post or clicking navigation), and the most-viewed post ID on a page. "
  "It sets no cookies, does not read or write browser storage (such as localStorage, sessionStorage, or IndexedDB), and does not collect or store IP addresses, user-agent strings, device fingerprints, or account identifiers. "
  "Our servers discard network headers on receipt and keep only aggregated daily counts for up to 30 days. "
  "This data is never linked to your account, shared with third parties, or used for advertising. "
  "Where European or UK data protection law applies, we rely on our legitimate interest in understanding aggregated site readership while minimizing data processing. "
  "The script automatically disables itself when your browser sends a Global Privacy Control (GPC) signal or when disabled for a room.")
def para_text(path):
    t = open(os.path.join(ROOT, path), encoding='utf-8').read()
    m = re.search(r'<p id="first-party-measurement">(.*?)</p>', t, re.S)
    return _html.unescape(re.sub(r'<[^>]+>', '', m.group(1))) if m else None
ok(para_text('hub/site/privacy.html') == MEASUREMENT_TEXT, 'hub/site/privacy.html carries the reviewed measurement paragraph word for word')
tpl = open(os.path.join(ROOT, 'hub', 'src', 'templates', 'privacy.html'), encoding='utf-8').read()
ok(re.sub(r'<[^>]+>', '', re.search(r'<p id="first-party-measurement">(.*?)</p>', tpl, re.S).group(1)).replace('{{brand.legalEntity}}', 'SubX, LLC') == MEASUREMENT_TEXT, 'the hub template renders the same paragraph through brand.legalEntity')
ok(open(os.path.join(ROOT, 'hub', 'site', 'privacy.html'), encoding='utf-8').read().count('id="first-party-measurement"') == 1 and '\u2014' not in MEASUREMENT_TEXT and '\u2013' not in MEASUREMENT_TEXT, 'the paragraph appears once and has no em or en dash')

shell_meta = json.load(open(os.path.join(ROOT, 'shell', 'v1.2.12', 'SHELL.json')))['files']
ok(shell_meta['factory-dwell.js']['sha256'] == hashlib.sha256(dwell).hexdigest() and shell_meta['factory-dwell.js']['bytes'] == len(dwell), 'SHELL.json hash matches factory-dwell.js')
rel_meta = json.load(open(os.path.join(ROOT, 'FACTORY_RELEASE.json')))['optIn']
ok(rel_meta['factory-dwell.js']['sha256'] == hashlib.sha256(dwell).hexdigest() and 'default off' in rel_meta['factory-dwell.js']['loadWhen'], 'FACTORY_RELEASE.json lists factory-dwell.js as default off')

node = shutil.which('node')
if node:
    r = subprocess.run([node, os.path.join(ROOT, 'test', 'dwell.test.js')], capture_output=True, text=True)
    bad = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    ok(r.returncode == 0 and not bad and r.stdout.count('\nok ') + (1 if r.stdout.startswith('ok ') else 0) >= 40, 'test/dwell.test.js: %d checks pass (GPC, site.dwell off, no storage or UA or screen reads, one beacon)' % r.stdout.count('ok   '))
    if bad: print('\n'.join(bad))
else:
    print('skip test/dwell.test.js (no node)')

sys.exit(0 if fails == 0 else 1)
