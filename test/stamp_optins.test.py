#!/usr/bin/env python3
"""stamp.py needed_optins and script wiring for featured + hero, without a second Show more."""
import os, shutil, sys, tempfile, json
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

# ---- Wave 4 PR A: factory-discover.js (right rail), rooms-directory.json, sticky rail, Stories flags ----
import hashlib, re, subprocess, shutil
def rd(*p): return open(os.path.join(ROOT, *p), 'rb').read()
alw3 = S.wire_always('  <script src="factory.js?v=60" data-site="site.json?v=2"></script>\n  <script src="factory-discover.js?v=1"></script>\n', 61)
ok(alw3.index('factory-md.js') < alw3.index('factory-more.js') < alw3.index('factory-discover.js'), 'wire_always order: md, more, discover')
ok(alw3.count('factory-discover.js') == 1 and 'factory-discover.js?v=1' not in alw3 and 'factory-discover.js?v=61' in alw3, 'a leftover factory-discover.js tag is replaced, not duplicated')
ok('factory-discover.js' in S.ALWAYS_JS and 'factory-discover.js' in S.KNOWN_JS, 'factory-discover.js is an always-on file and not an unlisted extra')
ok(S.DATA_FILES == ('rooms-directory.json',), 'rooms-directory.json is the one stamped data file')
ok(S.load_release(ROOT, 'v1.2.12')['data']['rooms-directory.json'] == rd('factory', 'rooms-directory.json'), 'load_release carries rooms-directory.json')
sd = open(os.path.join(ROOT, 'tools', 'shell_drift.py')).read()
ok("'factory-discover.js'" in re.search(r'^SHELL_FILES = .*$', sd, re.M).group(0), 'shell_drift SHELL_FILES lists factory-discover.js')

core = rd('factory', 'factory.js')
ok(len(core) == 254932 and hashlib.sha256(core).hexdigest() == '158234498149f86390e9210d50f0225b054ad86fae88b8ebae941b0c511db1d5', 'factory.js is the Hybrid pill build (254932 B, sha256 15823449; was 254995 B, 92f1f39d)')
ok(core == rd('shell', 'v1.2.12', 'factory.js'), 'shell/v1.2.12/factory.js is byte-identical to factory/factory.js')
ok(rd('factory', 'factory-rail.js') == rd('shell', 'v1.2.12', 'factory-rail.js') and hashlib.sha256(rd('factory', 'factory-rail.js')).hexdigest() == '6bc26e77f6f616db1aed6ce8b64d5b59f54f90ab48531ac0464e804f5cbd64f0', 'factory-rail.js is untouched')
ok(rd('factory', 'styles.css') == rd('shell', 'v1.2.12', 'styles.css'), 'shell/v1.2.12/styles.css is byte-identical to factory/styles.css')
disc = rd('factory', 'factory-discover.js').decode('utf-8')
ok(disc.encode('utf-8') == rd('shell', 'v1.2.12', 'factory-discover.js'), 'shell/v1.2.12/factory-discover.js is byte-identical to factory/factory-discover.js')
ok("el('footer', 'subx-disc-legal')" not in disc, 'buildLegal is not a second footer')
ok("el('div', 'subx-disc-legal')" in disc and "setAttribute('role', 'group')" in disc and "More legal links" in disc, 'buildLegal is a div group labelled More legal links')
ok(all(w not in disc for w in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'eval(', 'localStorage', 'sessionStorage', 'indexedDB', 'document.cookie', 'sendBeacon', 'AIza')), 'factory-discover.js: no markup parsing, no storage, no beacon, no key')
ok('http://' not in disc and re.findall(r'https://[a-z0-9.]+', disc) == ['https://subx.it'] * 1 + [], 'factory-discover.js: https://subx.it/rooms.html is the only absolute URL (first party)')
for name in ('factory/factory-discover.js', 'factory/styles.css', 'factory/rooms-directory.json', 'hub/src/data/rooms-directory.json', 'EXCEPTIONS.md'):
    t = open(os.path.join(ROOT, name), encoding='utf-8').read()
    ok('\u2014' not in t and '\u2013' not in t, name + ': no em or en dash')
ok(rd('factory', 'rooms-directory.json') == rd('hub', 'src', 'data', 'rooms-directory.json') == rd('hub', 'site', 'rooms-directory.json'), 'rooms-directory.json is the same bytes in factory/, hub/src/data and hub/site')

dirdoc = json.loads(rd('factory', 'rooms-directory.json'))
ids = [r['id'] for r in dirdoc['rooms']]
HOST = re.compile(r'^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$')
ok(len(ids) == len(set(ids)) and all(HOST.match(r['domain']) and r['tagline'] and r['topics'] for r in dirdoc['rooms']), 'rooms-directory.json: unique ids, valid hosts, taglines and topics on every row')
hubrooms = {r['room'] for r in json.load(open(os.path.join(ROOT, 'hub', 'src', 'data', 'rooms.json')))['rooms']}
ok(set(ids) == hubrooms, 'rooms-directory.json lists exactly the rooms the hub publishes')
ok(len(rd('factory', 'rooms-directory.json')) < 300 * 160, 'rooms-directory.json stays under 300 B per row at 160 rows')

css = rd('factory', 'styles.css').decode('utf-8')
ok(re.search(r'html\[data-subx-shell\] \.right-panel \{\s*position: sticky;\s*top: min\(var\(--subx-rail-base, 0px\), var\(--subx-rail-fit, 100vh\)\);\s*bottom: auto !important;\s*align-self: flex-start;\s*height: auto;', css), 'right rail: bottom-anchored sticky (top = min(base, fit), natural height)')
ok(not re.search(r'\.right-panel\s*\{[^}]*height: 100vh', css), 'no right rail rule pins height: 100vh any more')
m = re.search(r'@media \(min-width: 1101px\) and \(max-width: 1439\.98px\) \{(.*?)\n\}\n', css, re.S)
ok(m and 'box-sizing: border-box' in m.group(1) and re.search(r'\.sidebar \{[^}]*padding-left: max\(0\.5rem', m.group(1)) and re.search(r'\.sidebar-brand \{[^}]*padding-left: 1\.125rem', m.group(1)), '1101-1439.98px: left rail is border-box with an explicit left inset')
ok('.subx-disc-link:focus-visible' in css and 'min-height: 44px' in css and 'var(--hover-surface)' in css, 'rail cards: focus ring, 44px rows, whisper hover')

# Room Brief intro card (rail.overlay) must stay in flow above the discover cards at the sticky widths
m = re.search(r'/\* A2\. Room Brief intro card.*?\*/\n@media \(min-width: 1101px\) \{(.*?)\n\}\n', css, re.S)
blk = m.group(1) if m else ''
ro = re.search(r'\.right-panel > \.rail-overlay \{([^}]*)\}', blk)
ok(ro and 'position: static' in ro.group(1) and 'order: -1' in ro.group(1) and 'background: transparent !important' in ro.group(1), 'Room Brief intro: in-flow, first in the rail, no scrim at 1101px and up')
ok('position: absolute' not in blk and 'inset: 0' not in blk and 'rgba(' not in blk, 'Room Brief intro rules add no absolute box, inset: 0 or rgba scrim')
ok(re.search(r'\.rail-overlay-card \{[^}]*background: var\(--card\);[^}]*color: var\(--text\)', blk), 'Room Brief intro card uses the --card and --text tokens (Light white, Lights Out black)')

rooms_cfg = json.load(open(os.path.join(ROOT, 'rooms.json')))['rooms']
flags = {e['room']: (e['sitePatch'].get('stories') or {}).get('enabled') for e in rooms_cfg}
ok(all(isinstance(v, bool) for v in flags.values()), 'every room sets stories.enabled explicitly (a missing flag means on)')
ok([k for k, v in flags.items() if v] == ['cobrachat'], 'only cobrachat has Stories on (declared experiment E26)')
ok('| E26 | cobrachat |' in open(os.path.join(ROOT, 'EXCEPTIONS.md'), encoding='utf-8').read(), 'EXCEPTIONS.md E26 declares the cobrachat Stories experiment')

shell_meta = json.load(open(os.path.join(ROOT, 'shell', 'v1.2.12', 'SHELL.json')))['files']
ok(shell_meta['factory-discover.js']['sha256'] == hashlib.sha256(disc.encode('utf-8')).hexdigest() and shell_meta['styles.css']['sha256'] == hashlib.sha256(css.encode('utf-8')).hexdigest(), 'SHELL.json hashes match factory-discover.js and styles.css')
rel_meta = json.load(open(os.path.join(ROOT, 'FACTORY_RELEASE.json')))['optIn']
ok(rel_meta['factory-discover.js']['sha256'] == shell_meta['factory-discover.js']['sha256'] and rel_meta['rooms-directory.json']['bytes'] == len(rd('factory', 'rooms-directory.json')), 'FACTORY_RELEASE.json lists factory-discover.js and rooms-directory.json')

# factory-discover.js behavior without a browser: ranking over a 150-row directory, and the row validator
node = shutil.which('node')
if node:
    probe = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
const sb = { window: {location: {hostname: 'buffetchat.com', pathname: '/', search: ''}}, document: {readyState: 'loading', addEventListener() {}} };
sb.window.window = sb.window; vm.createContext(sb); vm.runInContext(src, sb);
const D = sb.window.SubxDiscover;
const rows = [];
for (let i = 0; i < 150; i++) rows.push({id: 'r' + i, name: 'Room ' + i, domain: 'r' + i + '.example.com', path: '/', tagline: 'Tagline ' + i, topics: i % 7 === 0 ? ['food', 'travel'] : ['other' + (i % 5)], featured: i % 11 === 0});
rows.push({id: 'buffetchat', name: 'buffetchat', domain: 'buffetchat.com', path: '/', tagline: 'x', topics: ['food', 'travel', 'las-vegas'], featured: false});
const clean = rows.map(D.validRoom).filter(Boolean);
const a = D.pickRooms(clean, 'buffetchat.com', 5), b = D.pickRooms(clean, 'buffetchat.com', 5);
const out = {n: a.length, same: JSON.stringify(a) === JSON.stringify(b), noSelf: a.every(r => r.id !== 'buffetchat'),
  topicFirst: a.every(r => r.topics.includes('food')), total: clean.length,
  bad: [D.validRoom({id: 'x', name: 'x', domain: 'evil.com/x', path: '/'}), D.validRoom({id: 'x', name: 'x', domain: 'a.com', path: '//evil.com'}),
        D.validRoom({id: 'x', name: 'x', domain: 'javascript:alert(1)', path: '/'}), D.validRoom({id: '', name: 'x', domain: 'a.com'}), D.validRoom(null)].every(v => v === null),
  topicRoom: D.validRoom({id: 't', name: 'T', domain: 'subx.it', path: '/t/soccer/', topics: ['soccer', 'BAD TOPIC']}).topics.join(',')};
console.log(JSON.stringify(out));
"""
    r = subprocess.run([node, '-e', probe, os.path.join(ROOT, 'factory', 'factory-discover.js')], capture_output=True, text=True)
    res = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
    ok(res.get('n') == 5 and res.get('same') and res.get('noSelf') and res.get('topicFirst') and res.get('total') == 151, 'pickRooms: 5 rows from 151, stable, skips the current room, topic matches first (%s)' % (res or r.stderr[-200:]))
    ok(res.get('bad') is True and res.get('topicRoom') == 'soccer', 'validRoom rejects bad hosts, paths and ids; keeps /t/ rooms under subx.it; drops bad topic slugs')
    legal_probe = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
function node(tag) {
  return { nodeType: 1, nodeName: String(tag).toUpperCase(), attrs: {}, children: [], className: '',
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    appendChild(c) { this.children.push(c); return c; } };
}
const document = {
  readyState: 'loading', currentScript: null,
  addEventListener() {}, getElementById() { return null; }, querySelector() { return null; },
  createElement: node,
  createTextNode(t) { return { nodeType: 3, textContent: String(t) }; }
};
const sb = { window: { location: { hostname: 'example.com', pathname: '/', search: '' }, document }, document };
sb.window.window = sb.window;
vm.createContext(sb); vm.runInContext(src, sb);
const f = sb.window.SubxDiscover.buildLegal();
const labels = f.children.filter(c => c.nodeType === 1 && c.nodeName === 'A').map(a => a.children.filter(c => c.nodeType === 3).map(c => c.textContent).join(''));
const out = { tag: f.nodeName, role: f.getAttribute('role'), label: f.getAttribute('aria-label'),
  discover: f.getAttribute('data-subx-discover'), cls: f.className, links: labels };
console.log(JSON.stringify(out));
"""
    lr = subprocess.run([node, '-e', legal_probe, os.path.join(ROOT, 'factory', 'factory-discover.js')], capture_output=True, text=True)
    legal = json.loads(lr.stdout) if lr.returncode == 0 and lr.stdout.strip() else {}
    ok(legal.get('tag') == 'DIV' and legal.get('role') == 'group' and legal.get('label') == 'More legal links'
       and legal.get('discover') == 'legal' and legal.get('cls') == 'subx-disc-legal'
       and legal.get('links') == ['Terms', 'Privacy', 'Report'],
       'buildLegal: div role=group, aria-label More legal links, Terms Privacy Report (%s)' % (legal or lr.stderr[-200:]))
else:
    print('skip factory-discover.js behavior check (no node)')

page = '<html lang="en">\n<head>\n<link rel="stylesheet" href="styles.css">\n</head>\n<body>\n<footer class="legal-footer">x</footer>\n</body>\n</html>\n'
stamped = S.stamp_shell_attr(page)
ok(stamped.startswith('<html data-subx-shell="1" lang="en">'), 'stamp_shell_attr puts data-subx-shell on the html tag')
ok(S.stamp_shell_attr(stamped) == stamped and stamped.count('data-subx-shell') == 1, 'stamp_shell_attr does not duplicate the attribute')
td = tempfile.mkdtemp()
try:
    open(os.path.join(td, 'index.html'), 'w').write(page)
    open(os.path.join(td, 'terms.html'), 'w').write(page)
    open(os.path.join(td, 'plain.html'), 'w').write('<html lang="en"><body><p>no bar</p></body></html>\n')
    S.wire_legal_pages(td, 4)
    idx = open(os.path.join(td, 'index.html')).read()
    terms = open(os.path.join(td, 'terms.html')).read()
    plain = open(os.path.join(td, 'plain.html')).read()
    ok('<html data-subx-shell="1"' in idx and 'factory-shell.css?v=4' in idx, 'wire_legal_pages stamps index.html')
    ok('<html data-subx-shell="1"' in terms and 'factory-shell.css?v=4' in terms, 'wire_legal_pages stamps terms.html')
    ok('data-subx-shell' not in plain and 'factory-shell' not in plain, 'a page without a legal footer is left alone')
    doc = (
        '<html lang="en">\n<head>\n<link rel="stylesheet" href="styles.css">\n</head>\n'
        '<body class="legal-page">\n<article class="legal-doc"><p>Terms</p></article>\n'
        '<style>\n  body{padding-bottom:34px}\n'
        '  .sidebar,.right-panel{bottom:34px!important}\n</style>\n</body>\n</html>\n'
    )
    open(os.path.join(td, 'guidelines.html'), 'w').write(doc)
    open(os.path.join(td, '404.html'), 'w').write(page)
    S.wire_legal_pages(td, 4)
    guide = open(os.path.join(td, 'guidelines.html')).read()
    four = open(os.path.join(td, '404.html')).read()
    ok('<html data-subx-shell="1"' in guide and 'legal-footer' in guide and 'factory-shell.css?v=4' in guide,
       'a legal-doc page gets the footer, the stylesheet, and the attribute')
    ok('bottom:34px' not in guide and 'padding-bottom:34px' not in guide, 'the dead 34px style is removed')
    ok('<html data-subx-shell="1"' in four and 'factory-shell.css?v=4' in four, '404.html is stamped too')
finally:
    shutil.rmtree(td)

sys.exit(0 if fails == 0 else 1)
