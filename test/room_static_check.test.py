#!/usr/bin/env python3
"""Unit tests for tools/room_static_check.py. Fixtures live in a temp dir only."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import room_static_check as RSC  # noqa: E402

fails = []


def ok(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def site_json(**over):
    data = {
        'siteId': 'testroom',
        'name': 'testroom',
        'tagline': 'A test room. Local, not brochure.',
        'minAge': 18,
        'accountsOpen': True,
        'stories': {'enabled': False},
        'features': {},
        'pixel': False,
        'redditCrosspost': False,
    }
    data.update(over)
    return data


def page(title, body, *, noindex=False, banner=None):
    robots = '  <meta name="robots" content="noindex, nofollow">\n' if noindex else ''
    ban = ''
    if banner is not None:
        ban = '  <div class="preview-banner" role="status">%s</div>\n' % banner
    return (
        '<!DOCTYPE html>\n<html lang="en"><head>\n'
        '  <meta charset="utf-8">\n'
        '  <title>%s</title>\n'
        '%s'
        '  <link rel="icon" href="favicon.svg">\n'
        '</head><body>\n'
        '%s'
        '  %s\n'
        '  <a href="terms.html">Terms</a>\n'
        '  <a href="privacy.html">Privacy</a>\n'
        '  <a href="report.html">Report</a>\n'
        '  <a href="about.html">About</a>\n'
        '  <a href="guidelines.html">Guidelines</a>\n'
        '</body></html>\n'
    ) % (title, robots, ban, body)


def write_good_room(root: str, *, factory_js: bytes | None = None, extra_html: dict | None = None,
                    sitemap_pages=None, robots=None, site_over=None, lock_files=None,
                    include_404=True, include_report=True) -> str:
    room = os.path.join(root, 'room')
    os.makedirs(room, exist_ok=True)
    pages = {
        'index.html': page('testroom', '<p>Home.</p>', banner='Beta: early and a bit unfinished. Not a brochure.'),
        'about.html': page('About', '<p>About this room. Hawaiʻi is spelled with an ʻokina.</p>',
                           banner='Beta: early and a bit unfinished. Not a brochure.'),
        'terms.html': page('Terms', '<p>Terms of Service.</p>'),
        'privacy.html': page('Privacy', '<p>Privacy Policy.</p>'),
        'guidelines.html': page('Guidelines', '<p>Guidelines.</p>'),
    }
    if include_404:
        pages['404.html'] = page('Not found', '<p>Not found.</p>', noindex=True)
    if include_report:
        pages['report.html'] = page('Report', '<p>Report a problem.</p>', noindex=True)
    if extra_html:
        pages.update(extra_html)
    for name, html in pages.items():
        with open(os.path.join(room, name), 'w', encoding='utf-8') as f:
            f.write(html)
    indexable = [n for n in pages if n not in ('404.html', 'report.html')]
    if sitemap_pages is None:
        sitemap_pages = indexable
    locs = []
    for n in sitemap_pages:
        if n == 'index.html':
            locs.append('https://testroom.example/')
        else:
            locs.append('https://testroom.example/%s' % n)
    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for loc in locs:
        sm += '  <url><loc>%s</loc></url>\n' % loc
    sm += '</urlset>\n'
    with open(os.path.join(room, 'sitemap.xml'), 'w', encoding='utf-8') as f:
        f.write(sm)
    robots_txt = robots or (
        'User-agent: *\nAllow: /\nDisallow: /preview-lift/\n\n'
        'User-agent: GPTBot\nDisallow: /\n'
    )
    with open(os.path.join(room, 'robots.txt'), 'w', encoding='utf-8') as f:
        f.write(robots_txt)
    with open(os.path.join(room, 'site.json'), 'w', encoding='utf-8') as f:
        json.dump(site_json(**(site_over or {})), f, indent=2)
        f.write('\n')
    with open(os.path.join(room, 'CNAME'), 'w', encoding='utf-8') as f:
        f.write('testroom.example\n')
    with open(os.path.join(room, 'favicon.svg'), 'w', encoding='utf-8') as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg"></svg>\n')
    with open(os.path.join(room, 'llms.txt'), 'w', encoding='utf-8') as f:
        f.write('# testroom\n\n> A test room. Public beta, open to search indexing.\n')
    blob = factory_js if factory_js is not None else b'/* test factory.js */\n'
    with open(os.path.join(room, 'factory.js'), 'wb') as f:
        f.write(blob)
    files = {'factory.js': sha256_bytes(blob)}
    if lock_files:
        files.update(lock_files)
    lock = {
        'factory': 'jebbdykstra99/subx-factory',
        'version': 'v1.2.10',
        'room': 'testroom',
        'siteId': 'testroom',
        'files': files,
    }
    with open(os.path.join(room, 'FACTORY.lock'), 'w', encoding='utf-8') as f:
        json.dump(lock, f, indent=2)
        f.write('\n')
    return room


def run(room, **kw):
    kwargs = dict(expect_indexable=True, fail_on_stale=False, core_budget_bytes=255000, print_report=False)
    kwargs.update(kw)
    return RSC.run_check(room, ROOT, **kwargs)


def codes(findings, level=None):
    return [(f.level, f.code, f.msg) for f in findings if level is None or f.level == level]


def has_error(findings, code, substr=None):
    for f in findings:
        if f.level == 'error' and f.code == code and (substr is None or substr in f.msg):
            return True
    return False


def has_stale(findings, substr=None):
    for f in findings:
        if f.level == 'stale' and (substr is None or substr in f.msg):
            return True
    return False



# ---- phone allowlist structure (no room fixture) ----
ok(isinstance(RSC.PHONE_ALLOWLIST, dict) and len(RSC.PHONE_ALLOWLIST) > 0,
   'PHONE_ALLOWLIST is a non-empty dict')
ok(not hasattr(RSC, 'PUBLIC_RESOURCE_PHONE_HASHES'),
   'PUBLIC_RESOURCE_PHONE_HASHES was replaced by the plaintext allowlist')
ok('6505395005' in RSC.PHONE_ALLOWLIST
   and (RSC.PHONE_ALLOWLIST['6505395005'] or {}).get('label') == 'SubX public contact (Google Voice)',
   'SubX public contact is on the allowlist with the required label')
for digits, rec in RSC.PHONE_ALLOWLIST.items():
    ok(isinstance(digits, str) and digits.isdigit() and len(digits) == 10,
       'every allowlist key is a 10-digit national number')
    ok(isinstance(rec, dict), 'every allowlist entry is a record')
    label = rec.get('label') if isinstance(rec, dict) else ''
    source = rec.get('source') if isinstance(rec, dict) else ''
    ok(isinstance(label, str) and bool(label.strip()),
       'every allowlisted entry has a non-empty label')
    ok(isinstance(source, str) and source.startswith('https://'),
       'every allowlisted entry has an https source URL')

# A 10-digit phone hash is brute-forceable, so these two files must not store
# 64-hex-character constants except inside the two existing email-hash sets
# in tools/room_static_check.py. The email check itself is unchanged.
HEX64_RE = re.compile(r'\b[0-9a-fA-F]{64}\b')
EMAIL_HASH_SET_NAMES = ('PRIVATE_EMAIL_HASHES', 'START_ONLY_EMAIL_HASHES')


def literal_set_spans(source, names):
    """Character spans of top-level set literals assigned to the given names."""
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)

    def pos(lineno, col):
        return sum(len(line) for line in lines[:lineno - 1]) + col

    spans = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Set):
            continue
        if node.value.end_lineno is None or node.value.end_col_offset is None:
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in names:
                start = pos(node.value.lineno, node.value.col_offset)
                end = pos(node.value.end_lineno, node.value.end_col_offset)
                spans[target.id] = (start, end)
    return spans


def hex64_outside_allowed_sets(source, names):
    """Yield 64-hex matches that do not lie inside the named set literals."""
    spans = list(literal_set_spans(source, names).values())
    for m in HEX64_RE.finditer(source):
        if not any(start <= m.start() and m.end() <= end for start, end in spans):
            yield m.start()


checker_src = open(os.path.join(ROOT, 'tools/room_static_check.py'), encoding='utf-8').read()
test_src = open(os.path.join(ROOT, 'test/room_static_check.test.py'), encoding='utf-8').read()
email_spans = literal_set_spans(checker_src, EMAIL_HASH_SET_NAMES)
ok(set(email_spans) == set(EMAIL_HASH_SET_NAMES),
   'both existing email-hash set literals were found by name')
ok(len(list(hex64_outside_allowed_sets(checker_src, EMAIL_HASH_SET_NAMES))) == 0,
   'tools/room_static_check.py has no 64-hex constants outside the email-hash sets')
ok(len(list(hex64_outside_allowed_sets(test_src, ()))) == 0,
   'test/room_static_check.test.py contains no 64-hex-character constants')

# Negative self-test: a 64-hex string built at runtime, so this file holds no literal,
# placed outside the allowed sets, must be flagged.
probe = '0' * 64
injected = checker_src + '\nOTHER_HASHES = {\n    %r,\n}\n' % probe
ok(len(list(hex64_outside_allowed_sets(injected, EMAIL_HASH_SET_NAMES))) == 1,
   'a 64-hex string outside the allowed sets is flagged')

# ---- phone detector: parity with the earlier regex, formats, invisible characters, encodings ----
# The checker used to match this regex (PHONE_RE before the allowlist rewrite). The new detector must
# flag everything it flagged for NANP-shaped numbers. Bare ID-like digit runs that are not NANP-shaped
# (SEC CIKs, accession numbers, byte sizes) are deliberately not flagged any more.
OLD_PHONE_RE = re.compile(r'(?<!\d)(?:\+?1[\s.\-]*)?(?:\(?\d{3}\)?[\s.\-]*)\d{3}[\s.\-]*\d{4}(?!\d)')
FICT = '3035550242'  # test number 555-0242, outside the reserved fictional 555-0100..0199 range, not allowlisted


def flagged(text, suffix='.html'):
    return [d for d in RSC.phone_numbers(text, suffix) if d not in RSC.PHONE_ALLOWLIST]


_pre = ['', 'tel', '_', 'phone:', 'x=', '+1 ', '1-', '1 ', '+1', 'call ', '>', '"']
_seps = ['-', '.', ' ', '  ', '--', '', ' - ', '. ', '\t']
_post = ['', 'x12', ' ext. 12', '.', ')', ' ', '_']
parity_total = 0
parity_missed = []
for _p in _pre:
    for _paren in (False, True):
        for _s1 in _seps:
            for _s2 in _seps:
                for _q in _post:
                    area = '(303)' if _paren else '303'
                    text = _p + area + _s1 + '555' + _s2 + '0242' + _q
                    om = OLD_PHONE_RE.search(text)
                    if not om or re.sub(r'\D', '', om.group(0))[-10:] in RSC.PHONE_ALLOWLIST:
                        continue
                    parity_total += 1
                    for _sfx in ('.html', '.txt', '.json', '.svg'):
                        if not flagged(text, _sfx):
                            parity_missed.append((text, _sfx))
ok(parity_total > 500, 'parity corpus is large (%d strings the old regex flagged)' % parity_total)
ok(not parity_missed, 'new detector flags everything the old regex flagged (missed %d: %r)' % (
    len(parity_missed), parity_missed[:3]))

FORMAT_TABLE = [
    ('double space', '303  555  0242'), ('double dash', '303--555--0242'),
    ('no last separator', '303-5550242'), ('paren no last separator', '(303) 5550242'),
    ('paren plain', '(303) 555-0242'), ('paren tight', '(303)555-0242'),
    ('letters stuck to front', 'tel303-555-0242'), ('underscore stuck to front', '_303-555-0242'),
    ('bare after colon', 'phone:3035550242'), ('bare after equals', 'phone=3035550242'),
    ('extension x12', '303-555-0242x12'), ('extension ext.', '303-555-0242 ext. 12'),
    ('fullwidth digits', '\uff13\uff10\uff13-\uff15\uff15\uff15-\uff10\uff12\uff14\uff12'),
    ('fullwidth bare', '\uff13\uff10\uff13\uff15\uff15\uff15\uff10\uff12\uff14\uff12'),
    ('dots', '303.555.0242'), ('slashes', '303/555/0242'), ('plus one', '+1 303 555 0242'),
    ('plus one dashes', '+1-303-555-0242'), ('one dash', '1-303-555-0242'),
    ('bullets', '303\u2022555\u20220242'), ('middle dots', '303\u00b7555\u00b70242'),
    ('en dashes', '303\u2013555\u20130242'), ('non-breaking hyphen', '303\u2011555\u20110242'),
    ('minus sign', '303\u2212555\u22120242'), ('nbsp', '303\u00a0555\u00a00242'),
    ('tel link', 'tel:+13035550242'), ('tel link dashes', 'tel:303-555-0242'),
    ('bare ten digits', '3035550242'), ('bare eleven digits', '13035550242'),
]
for _name, _text in FORMAT_TABLE:
    for _sfx, _wrap in (('.html', '<p>Call %s today</p>'), ('.txt', 'Call %s today'),
                        ('.js', 'var phone = "%s";')):
        ok(flagged(_wrap % _text, _sfx) == [FICT], 'format table %s %s is flagged' % (_sfx, _name))

# Zero-width and invisible characters hide nothing (U+200B, 200C, 200D, 2060, FEFF, 00AD).
for _zc in ('\u200b', '\u200c', '\u200d', '\u2060', '\ufeff', '\u00ad'):
    _cp = 'U+%04X' % ord(_zc)
    ok(flagged('303%s-555-0242' % _zc) == [FICT], 'zero-width %s before a separator is flagged' % _cp)
    ok(flagged('30%s3-555-0242' % _zc) == [FICT], 'zero-width %s inside a group is flagged' % _cp)
    ok(flagged('303-%s555-0242' % _zc) == [FICT], 'zero-width %s after a separator is flagged' % _cp)
    ok(flagged('3%s0%s3%s5%s5%s5%s0%s2%s4%s2' % ((_zc,) * 9) , '.txt') == [FICT],
       'zero-width %s between every digit is flagged' % _cp)

# Normalization before scanning.
NORM_CASES = [
    ('html entity nbsp', '303&nbsp;555&nbsp;0242'),
    ('html entity numeric hyphen', '303&#8209;555&#8209;0242'),
    ('html entity hex hyphen', '303&#x2011;555&#x2011;0242'),
    ('html entity digits', '&#51;&#48;&#51;-555-0242'),
    ('html entity double encoded', '303&amp;#8209;555&amp;#8209;0242'),
    ('html entity shy', '303&shy;-555-0242'),
    ('js unicode escapes', '\\u0033\\u0030\\u0033-555-0242'),
    ('js braces escapes', '\\u{33}\\u{30}\\u{33}-555-0242'),
    ('js hex escapes', '\\x33\\x30\\x33-555-0242'),
    ('json double-backslash escapes', '\\\\u0033\\\\u0030\\\\u0033-555-0242'),
    ('percent encoding', '%33%30%33-555-0242'),
    ('percent encoded separators', '303%2D555%2D0242'),
    ('tags between groups', '303-<span>555</span>-0242'),
    ('tags between digit groups no separator', '<b>303</b><b>555</b><b>0242</b>'),
    ('arabic-indic digits', '\u0663\u0660\u0663-\u0665\u0665\u0665-\u0660\u0662\u0664\u0662'),
    ('nfkc circled/superscript style digits', '303-555-024\u00b2'),
]
for _name, _text in NORM_CASES:
    for _sfx in ('.html', '.txt'):
        got = flagged(_text, _sfx)
        ok(len(got) == 1 and got[0][:9] == FICT[:9], 'normalization %s %s is flagged' % (_sfx, _name))

# The approved number still passes in every disguise, so normalization adds no false positive for it.
GV = '6505395005'
for _name, _text in [
        ('plain', '+1-650-539-5005'), ('fullwidth', '\uff0b\uff11\uff0d\uff16\uff15\uff10\uff0d\uff15\uff13\uff19\uff0d\uff15\uff10\uff10\uff15'),
        ('zero-width', '650\u200b-539\u200d-5005'), ('entities', '650&nbsp;539&#8209;5005'),
        ('tags', '650-<i>539</i>-5005'), ('escapes', '\\u0036\\u0035\\u0030-539-5005'),
        ('percent', '%36%35%30-539-5005'), ('tel', '<a href="tel:+16505395005">x</a>'),
        ('double space', '650  539  5005'), ('bare', 'phone:6505395005')]:
    ok(not flagged(_text) and GV in list(RSC.phone_numbers(_text, '.html')),
       'approved number still passes after normalization: %s' % _name)

# False-positive guards for constants that are not phone numbers.
for _name, _text, _sfx in [
        ('z-index in html', '<div style="z-index:2147483000;display:block">', '.html'),
        ('z-index in css', '.a{z-index: 2147483000}', '.css'),
        ('hash seed in js', 'var h = 2166136261;', '.js'),
        ('quoted constant in js', "t.indexOf('2147483000')", '.js'),
        ('bare in css', '.a{width:3035550242px}', '.css'),
        ('sha256 hex with digit runs', 'sha256: ' + ''.join(['23456', '78901', 'abcdef0223', 'abcdef0223', 'abcdef0223', 'abcdef0223', 'abcdef0223', 'abcd']), '.json'),
        ('cik style id', 'CIK <code>0001067983</code> accession 0001067983-26-000012', '.html'),
        ('decimal coordinates', 'd="M12345,678.9012 345.6789"', '.svg'),
        ('url path', 'https://example.org/files/303/555/0242/doc.pdf', '.html'),
        ('date and version', 'Filed 2026-12-09 v1.2.12', '.txt'),
        ('etag', '"etag": "W/\\"3035550242\\""', '.json'),
        ('bytes', '"roomStopBytes": 3035550242', '.json')]:
    ok(not flagged(_text, _sfx), 'no false positive: %s' % _name)

# Stale comment is gone and no phone hash names remain.
_checker_src = open(os.path.join(ROOT, 'tools/room_static_check.py'), encoding='utf-8').read()
ok('phone digit forms' not in _checker_src and 'PRIVATE_PHONE_HASHES' not in _checker_src,
   'checker has no stale phone-hash comment or constant')

# Pin the allowlist: any change to the 14 entries fails CI and needs a reviewed edit of this list.
ALLOWLIST_PIN = [
    ('2066842489', 'Seattle Customer Service Bureau',
     'https://www.seattle.gov/customer-service-bureau'),
    ('4085353500', 'San Jose 311',
     'https://311.sanjoseca.gov/'),
    ('4086153080', 'MySantaClara',
     'https://www.santaclaraca.gov/services/make-a-service-request'),
    ('4087307500', 'MySunnyvale',
     'https://www.sunnyvale.ca.gov/city-services/online-services/mysunnyvale'),
    ('4087773200', 'Cupertino 311',
     'https://www.cupertino.gov/Residents/Cupertino-311'),
    ('4157012311', 'SF 311 (from outside the city)',
     'https://sf311.org/'),
    ('6022627844', 'Phoenix 311',
     'https://www.phoenix.gov/cityclerk/public-records/311'),
    ('6503292100', 'Palo Alto 311',
     'https://www.paloalto.gov/Residents/Services/Report-an-Issue/Palo-Alto-311'),
    ('6503306600', 'ACT Menlo Park',
     'https://www.menlopark.gov/Services/ACT-Menlo-Park'),
    ('6505395005', 'SubX public contact (Google Voice)',
     'https://subx.it/about'),
    ('6507807000', 'Redwood City myRWC',
     'https://www.redwoodcity.org/myrwc'),
    ('6509036300', 'Ask Mountain View',
     'https://www.mountainview.gov/our-city/departments/information-technology/ask-mountain-view'),
    ('7209131311', 'Denver 311 (from outside the city)',
     'https://www.denvergov.org/311'),
    ('8008435678', 'NCMEC CyberTipline (1-800-THE-LOST)',
     'https://www.missingkids.org/gethelpnow/cybertipline'),
]
ok(sorted((k, v['label'], v['source']) for k, v in RSC.PHONE_ALLOWLIST.items()) == ALLOWLIST_PIN,
   'PHONE_ALLOWLIST matches the pinned %d approved entries exactly' % len(ALLOWLIST_PIN))
ok(len(ALLOWLIST_PIN) == 14, 'allowlist pin has 14 entries')


# ---- Aegis re-key (head 2b8d8903): M1 JS/CSS bare runs, M2 file types, M3 split lines, lows ----
M1_MATRIX = [
    ('var x="..."', 'var x="2125550243";', '.js'),
    ('phoneNumber=', 'phoneNumber=2125550243;', '.js'),
    ('owner:', 'const o = {owner: 2125550243};', '.js'),
    ('wa.me/', 'const u = "https://wa.me/2125550243";', '.js'),
    ('callto:', 'const u = "callto:2125550243";', '.js'),
    ('+1 run', 'const p = "+12125550243";', '.js'),
    ('line comment', '// my cell is 2125550243', '.js'),
    ('block comment', '/* 2125550243 */', '.js'),
    ('second array element', 'const t = ["tel:6505395005", "2125550243"];', '.js'),
    ('css content', 'a::after{content:"2125550243"}', '.css'),
    ('css custom property', ':root{--x:2125550243}', '.css'),
    ('mjs', 'export const n = 2125550243;', '.mjs'),
]
for _name, _text, _sfx in M1_MATRIX:
    ok('2125550243' in flagged(_text, _sfx), 'M1 JS/CSS matrix: %s %s is flagged' % (_sfx, _name))
for _name, _text, _sfx in [
        ('z-index', '.a{z-index:2147483000}', '.css'),
        ('hash seed', 'var h = 2166136261;', '.js'),
        ('int32 max', 'const MAX = 2147483647;', '.js')]:
    ok(not flagged(_text, _sfx), 'M1 guard keeps constant unflagged: %s' % _name)

# L2: skip words only hide a bare run in code/data files, never in prose.
for _text in ('phone length: 2125550243', 'call timeout=2125550243', 'Call bytes 2125550243'):
    ok('2125550243' in flagged(_text, '.txt'), 'L2 prose is not hidden by a skip word: %s' % _text.split()[1])

# L3: a hex string touching a number does not swallow it, but an exact-length digest stays masked.
_hex = 'abcdef' * 6
ok('2125550243' in flagged('2125550243' + _hex + 'ab', '.html'), 'L3 number followed by hex text is flagged')
ok('2125550243' in flagged(_hex + 'ab' + '2125550243', '.html'), 'L3 hex text followed by number is flagged')

# L5: CSS hex escapes are decoded in CSS files.
ok('2125550243' in flagged('a::after{content:"\\32 \\31 \\32 -555-0243"}', '.css'), 'L5 CSS hex escapes decoded')
ok('2125550243' in flagged('a::after{content:"\\32\\31\\32-555-0243"}', '.css'), 'L5 CSS hex escapes without spaces decoded')

# L4: a > inside a quoted attribute does not break tag stripping.
ok('2125550243' in flagged('212-<b class="a>b">555</b>-0243', '.html'), 'L4 tag with > in attribute does not hide number')

# L1: header comment no longer says bare runs are skipped in CSS and JS.
_hdr = open(os.path.join(ROOT, 'tools/room_static_check.py'), encoding='utf-8').read()
ok('bare 10 or 11 digit runs are caught in HTML, text, XML, JSON and' not in _hdr,
   'L1 stale header comment about bare runs is gone')

# ---- Condition 1: a digit plus a dot before a number must not hide it (e.g. 9.2125550242) ----
for _sfx in ('.txt', '.html', '.js'):
    for _lead in ('9.', '0.', '3.', '12.'):
        _t = _lead + '2125550242'
        ok('2125550242' in flagged(_t, _sfx), 'leading digit-dot %s does not hide the number in %s' % (_lead, _sfx))
    ok('2125550242' in flagged('value = 9.212-555-0242', _sfx), 'leading digit-dot with dashes is flagged in %s' % _sfx)
ok(not flagged('1,2345678902', '.txt'), 'comma-grouped digits are still not a phone')

# ---- Condition 2: reserved fictional range NXX-555-0100..0199 is not private; 0099 and 0200 are ----
for _n in range(100, 200):
    _num = '212555%04d' % _n
    ok(flagged('call ' + _num, '.txt') == [] and flagged('call 212-555-%04d' % _n, '.html') == [],
       'reserved fictional 555-%04d is ignored' % _n)
for _n in (99, 200, 201, 999):
    _num = '212555%04d' % _n
    ok('212555%04d' % _n in flagged('call ' + _num, '.txt'),
       '555-%04d is outside the reserved fictional range and is flagged' % _n)
ok(flagged('call 415-555-0150', '.txt') == [] and '4155550250' in flagged('call 415-555-0250', '.txt'),
   'reserved fictional range applies with any area code')

td = tempfile.mkdtemp(prefix='room-static-check-')
try:
    # ---- good room ----
    room = write_good_room(td)
    rc, findings = run(room)
    errors = [f for f in findings if f.level == 'error']
    ok(rc == 0, 'good room exits 0 (got %s)' % rc)
    ok(not errors, 'good room has no errors: %s' % errors)
    ok(has_stale(findings, 'factory.js lock does not match'),
       'good room (tiny factory.js) is STALE vs this factory release')

    # Hawaiian okina in about.html must not trip the dash check
    ok(not has_error(findings, 'copy'), 'Hawaiian okina is not flagged as a dash')

    # STALE becomes a failure only when requested
    rc_s, findings_s = run(room, fail_on_stale=True)
    ok(rc_s == 1, 'fail_on_stale true exits 1 on STALE (got %s)' % rc_s)

    # ---- dash ----
    ddir = os.path.join(td, 'dash')
    shutil.copytree(room, ddir)
    about = os.path.join(ddir, 'about.html')
    with open(about, encoding='utf-8') as f:
        txt = f.read()
    with open(about, 'w', encoding='utf-8') as f:
        f.write(txt.replace('About this room.', 'About this room\u2014more.'))
    rc, findings = run(ddir)
    ok(rc == 1 and has_error(findings, 'copy', 'en or em dash'),
       'em dash in about.html fails the copy check')

    # entity dash
    edir = os.path.join(td, 'entity-dash')
    shutil.copytree(room, edir)
    about = os.path.join(edir, 'about.html')
    with open(about, encoding='utf-8') as f:
        txt = f.read()
    with open(about, 'w', encoding='utf-8') as f:
        f.write(txt.replace('About this room.', 'About this room&mdash;more.'))
    rc, findings = run(edir)
    ok(rc == 1 and has_error(findings, 'copy', 'en or em dash'),
       'mdash entity in about.html fails the copy check')

    # ---- Grok ----
    gdir = os.path.join(td, 'grok')
    shutil.copytree(room, gdir)
    about = os.path.join(gdir, 'about.html')
    with open(about, encoding='utf-8') as f:
        txt = f.read()
    with open(about, 'w', encoding='utf-8') as f:
        f.write(txt.replace('About this room.', 'About this room. Grok is not allowed.'))
    rc, findings = run(gdir)
    ok(rc == 1 and has_error(findings, 'copy', 'Grok'),
       'word Grok in about.html fails the copy check')

    # ---- PII via canary hashes (no real contacts in this file) ----
    saved_email = set(RSC.PRIVATE_EMAIL_HASHES)
    canary_email = 'canary@example.invalid'
    RSC.PRIVATE_EMAIL_HASHES = set(saved_email) | {RSC.sha256_text(canary_email)}
    try:
        pdir = os.path.join(td, 'pii-email')
        shutil.copytree(room, pdir)
        with open(os.path.join(pdir, 'about.html'), encoding='utf-8') as f:
            txt = f.read()
        with open(os.path.join(pdir, 'about.html'), 'w', encoding='utf-8') as f:
            f.write(txt.replace('About this room.', 'Contact %s please.' % canary_email))
        rc, findings = run(pdir)
        ok(rc == 1 and has_error(findings, 'pii', 'private email'),
           'canary email is reported as private email (value not required in the message)')
        ok(all(canary_email not in f.msg for f in findings),
           'PII finding does not include the email value')

        # Phone numbers are checked structurally: only the allowlisted number passes.
        def phone_case(name, text, suffix_file='llms.txt'):
            d = os.path.join(td, name)
            shutil.copytree(room, d)
            with open(os.path.join(d, suffix_file), 'a', encoding='utf-8') as f:
                f.write(text + '\n')
            return run(d)

        rc, findings = phone_case('pii-phone', 'call 212-555-0242')
        ok(rc == 1 and has_error(findings, 'pii', 'phone number is not on the allowlist'),
           'a non-allowlisted phone (fictional 555-01xx) fails the check')
        ok(all('555' not in f.msg for f in findings), 'phone finding does not include the number')
        rc, findings = phone_case('pii-phone-paren', 'call (212) 555-0243 today')
        ok(rc == 1 and has_error(findings, 'pii', 'phone number is not on the allowlist'),
           'parenthesized non-allowlisted phone fails')
        rc, findings = phone_case('pii-phone-tel', '<a href="tel:+12125550244">call</a>', 'about.html')
        ok(rc == 1 and has_error(findings, 'pii', 'phone number is not on the allowlist'),
           'tel: link to a non-allowlisted phone fails')
        rc, findings = phone_case('pii-phone-bare', 'call 2125550245 now')
        ok(rc == 1 and has_error(findings, 'pii', 'phone number is not on the allowlist'),
           'bare 10-digit non-allowlisted phone fails in text files')
        for i, good in enumerate(['+1-650-539-5005', '(650) 539-5005', '650.539.5005', '16505395005', '6505395005',
                                  '+1 650 539 5005']):
            rc, findings = phone_case('phone-ok-%d' % i, 'Phone: ' + good)
            ok(not has_error(findings, 'pii', 'phone number'), 'allowlisted phone passes as written: ' + good)
        rc, findings = phone_case('phone-ok-tel', '<a href="tel:+16505395005">call</a>', 'about.html')
        ok(not has_error(findings, 'pii', 'phone number'), 'allowlisted tel: link passes')
        rc, findings = phone_case('phone-ok-zindex', '<p style="z-index:2147483000">x</p>', 'about.html')
        ok(not has_error(findings, 'pii', 'phone number'), 'z-index constants are not mistaken for phones')

        pdir3 = os.path.join(td, 'pii-denver')
        shutil.copytree(room, pdir3)
        with open(os.path.join(pdir3, 'about.html'), encoding='utf-8') as f:
            txt = f.read()
        with open(os.path.join(pdir3, 'about.html'), 'w', encoding='utf-8') as f:
            f.write(txt.replace('About this room.', 'Mailed from Denver, CO 80202.'))
        rc, findings = run(pdir3)
        ok(rc == 1 and has_error(findings, 'pii', 'Denver address pattern'),
           'Denver, CO ZIP pattern fails the PII check')
    finally:
        RSC.PRIVATE_EMAIL_HASHES = saved_email

    # ---- phone detector end to end: more file types, UTF-16, extensionless ----
    def write_pii_file(name, data, binary=False):
        write_pii_file.n += 1
        d = os.path.join(td, 'pii-e2e-%d' % write_pii_file.n)
        shutil.copytree(room, d)
        with open(os.path.join(d, name), 'wb' if binary else 'w', **({} if binary else {'encoding': 'utf-8'})) as f:
            f.write(data)
        return run(d)

    write_pii_file.n = 0
    PHONE_ERR = 'phone number is not on the allowlist'
    rc, findings = write_pii_file('logo.svg', '<svg xmlns="http://www.w3.org/2000/svg"><text>Call 212-555-0243</text></svg>\n')
    ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'fictional number in a .svg fails')
    rc, findings = write_pii_file('logo.svg', '<svg xmlns="http://www.w3.org/2000/svg"><text>Call 650-539-5005</text></svg>\n')
    ok(not has_error(findings, 'pii', PHONE_ERR), 'approved number in a .svg passes')
    rc, findings = write_pii_file('site.webmanifest', '{"name": "x", "description": "call 212-555-0244"}\n')
    ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'fictional number in a .webmanifest fails')
    rc, findings = write_pii_file('contact', 'Reach us at (212) 5550245\n')
    ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'fictional number in an extensionless text file fails')
    rc, findings = write_pii_file('blob', b'\x00\x01\x02 212-555-0246 \x00\xff', binary=True)
    ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR),
       'extensionless file with NUL bytes is still scanned (M2: NULs do not hide a number)')
    rc, findings = write_pii_file('page.htm', '<p>Call 212.555.0247</p>\n')
    ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'fictional number in a .htm file fails')
    for _label, _enc, _bom in [('utf16le-bom', 'utf-16-le', b'\xff\xfe'), ('utf16be-bom', 'utf-16-be', b'\xfe\xff'),
                               ('utf16le-nobom', 'utf-16-le', b''), ('utf16be-nobom', 'utf-16-be', b''),
                               ('utf8-bom', 'utf-8', b'\xef\xbb\xbf')]:
        data = _bom + ('<p>Call 212-555-0248 now, this line is padded so the file is clearly text.</p>\n' * 3).encode(_enc)
        rc, findings = write_pii_file('about-' + _label + '.txt', data, binary=True)
        ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'fictional number in a %s file fails' % _label)
    rc, findings = write_pii_file('about-utf16.html', b'\xff\xfe' + '<p>Call 650-539-5005</p>\n'.encode('utf-16-le'), binary=True)
    ok(not has_error(findings, 'pii', PHONE_ERR), 'approved number in a UTF-16 file passes')
    rc, findings = write_pii_file('notes.js', 'var phone = "\\u0032\\u0031\\u0032-555-0249";\n')
    ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'escaped number in a .js file fails end to end')
    rc, findings = write_pii_file('notes2.html', '<p>2&#x31;2&nbsp;555&#8209;0250</p>\n')
    ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'entity-encoded number in a .html file fails end to end')
    ok(all('212' not in f.msg and '555' not in f.msg for f in findings), 'findings never print the number')

    # ---- M2: every non-binary file type is scanned; unreadable files fail loudly ----
    for _name in ('a.mjs', 'a.jsonld', 'a.map', 'a.ts', 'a.php', 'a.xhtml', 'a.toml', 'a.py', 'a.rss'):
        rc, findings = write_pii_file(_name, 'contact 212-555-0244\n')
        ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'M2 fictional number in %s fails' % _name)
    rc, findings = write_pii_file('pic.png', b'\x89PNG\r\n\x1a\n 212-555-0244 ', binary=True)
    ok(not has_error(findings, 'pii', PHONE_ERR), 'M2 binary-extension file (.png) is not scanned')
    rc, findings = write_pii_file('nul.txt', b'\x00contact 212-555-0245\x00\n', binary=True)
    ok(rc == 1 and has_error(findings, 'pii', PHONE_ERR), 'M2 file with NUL bytes and no binary extension is scanned')
    if os.geteuid() != 0:
        write_pii_file.n += 1
        _ud = os.path.join(td, 'pii-unreadable')
        shutil.copytree(room, _ud)
        _uf = os.path.join(_ud, 'secret.txt')
        with open(_uf, 'w', encoding='utf-8') as f:
            f.write('x\n')
        os.chmod(_uf, 0)
        try:
            rc, findings = run(_ud)
        finally:
            os.chmod(_uf, 0o644)
        ok(has_error(findings, 'pii', 'could not be read'), 'M2 unreadable file is reported as an error')

    # ---- M3: numbers split across lines ----
    for _name, _body in [
            ('dash split', 'Call 212-555-\n0246 today\n'),
            ('paren split', 'Call (212)\n555-0247\n'),
            ('three lines', '212\n555\n0248\n'),
            ('br split', '<p>212-<br>\n555-<br>\n0249</p>\n'),
            ('u2028', 'Call 212-555-\u20280250 today\n')]:
        rc, findings = write_pii_file('split-' + _name.replace(' ', '-') + '.html', _body)
        _n = sum(1 for f in findings if f.level == 'error' and f.code == 'pii' and PHONE_ERR in f.msg)
        ok(rc == 1 and _n >= 1, 'M3 split number is flagged: %s' % _name)
    rc, findings = write_pii_file('split-dedupe.html', '<p>Call 212-555-0251 today</p>\n<p>next</p>\n<p>third</p>\n')
    _n = sum(1 for f in findings if f.level == 'error' and f.code == 'pii' and PHONE_ERR in f.msg)
    ok(_n == 1, 'M3 a number found on one line is reported once, not again by the window (got %d)' % _n)

    # ---- missing sitemap entry ----
    sdir = os.path.join(td, 'sitemap')
    room2 = write_good_room(sdir, extra_html={'maui.html': page('Maui', '<p>Maui page.</p>')},
                            sitemap_pages=['index.html', 'about.html', 'terms.html', 'privacy.html', 'guidelines.html'])
    rc, findings = run(room2)
    ok(rc == 1 and has_error(findings, 'sitemap', 'maui.html'),
       'indexable maui.html missing from sitemap.xml fails')

    # ---- noindex mismatch ----
    ndir = os.path.join(td, 'noindex')
    shutil.copytree(room, ndir)
    about = os.path.join(ndir, 'about.html')
    with open(about, encoding='utf-8') as f:
        txt = f.read()
    with open(about, 'w', encoding='utf-8') as f:
        f.write(txt.replace('<title>About</title>', '<meta name="robots" content="noindex, nofollow">\n  <title>About</title>'))
    rc, findings = run(ndir)
    ok(rc == 1 and has_error(findings, 'noindex', 'about.html'),
       'noindex on about.html fails for a lifted room')

    # 404 without noindex
    n4 = os.path.join(td, 'noindex-404')
    shutil.copytree(room, n4)
    p404 = os.path.join(n4, '404.html')
    with open(p404, encoding='utf-8') as f:
        txt = f.read()
    with open(p404, 'w', encoding='utf-8') as f:
        f.write(txt.replace('  <meta name="robots" content="noindex, nofollow">\n', ''))
    rc, findings = run(n4)
    ok(rc == 1 and has_error(findings, 'noindex', '404.html must keep noindex'),
       '404.html without noindex fails for a lifted room')

    # ---- leftover Preview copy / Preview only banner ----
    bdir = os.path.join(td, 'banner')
    shutil.copytree(room, bdir)
    index = os.path.join(bdir, 'index.html')
    with open(index, encoding='utf-8') as f:
        txt = f.read()
    with open(index, 'w', encoding='utf-8') as f:
        f.write(txt.replace('Beta: early and a bit unfinished. Not a brochure.', 'Preview only.'))
    rc, findings = run(bdir)
    ok(rc == 1 and has_error(findings, 'banner', 'Preview only'),
       'Preview only banner fails')

    # ---- over-budget factory.js ----
    bud = os.path.join(td, 'budget')
    blob = b'x' * 120
    room_b = write_good_room(bud, factory_js=blob)
    rc, findings = run(room_b, core_budget_bytes=100)
    ok(rc == 1 and has_error(findings, 'budget'),
       'factory.js over a 100 B budget fails')

    # under budget passes the budget check (STALE still a warning)
    rc, findings = run(room_b, core_budget_bytes=1000)
    ok(rc == 0 and not has_error(findings, 'budget'),
       'factory.js under a 1000 B budget does not fail the budget check')

    # ---- schema: redditCrosspost true ----
    rdir = os.path.join(td, 'reddit')
    room_r = write_good_room(rdir, site_over={'redditCrosspost': True})
    rc, findings = run(room_r)
    ok(rc == 1 and has_error(findings, 'site.json', 'redditCrosspost'),
       'redditCrosspost true fails the schema')

    # minAge 17
    adir = os.path.join(td, 'age')
    room_a = write_good_room(adir, site_over={'minAge': 17})
    rc, findings = run(room_a)
    ok(rc == 1 and has_error(findings, 'site.json', 'minAge'),
       'minAge 17 fails the schema')

    # ---- lock drift ----
    ldir = os.path.join(td, 'lock')
    shutil.copytree(room, ldir)
    with open(os.path.join(ldir, 'factory.js'), 'ab') as f:
        f.write(b'\n/* edited */\n')
    rc, findings = run(ldir)
    ok(rc == 1 and has_error(findings, 'lock', 'local DRIFT'),
       'edited factory.js that no longer matches FACTORY.lock fails as local DRIFT')

    # ---- broken internal link ----
    kdir = os.path.join(td, 'broken')
    shutil.copytree(room, kdir)
    with open(os.path.join(kdir, 'about.html'), encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(kdir, 'about.html'), 'w', encoding='utf-8') as f:
        f.write(txt.replace('<a href="terms.html">Terms</a>', '<a href="missing-page.html">Terms</a>'))
    rc, findings = run(kdir)
    ok(rc == 1 and has_error(findings, 'links', 'missing-page.html'),
       'broken internal link fails')

    # pretty URL /about resolves to about.html (via same-host canonical)
    pdir = os.path.join(td, 'pretty')
    shutil.copytree(room, pdir)
    with open(os.path.join(pdir, 'index.html'), encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(pdir, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(txt.replace('<a href="about.html">About</a>', '<a href="https://testroom.example/about">About</a>'))
    rc, findings = run(pdir)
    ok(rc == 0 and not has_error(findings, 'links'),
       'same-host pretty URL /about resolves to about.html')

    # ---- robots blanket disallow ----
    rob = os.path.join(td, 'robots')
    room_rob = write_good_room(rob, robots='User-agent: *\nDisallow: /\n')
    rc, findings = run(room_rob)
    ok(rc == 1 and has_error(findings, 'robots', 'blanket-Disallow'),
       'robots.txt blanket Disallow: / fails for a lifted room')

    # preview rooms skip sitemap/robots/noindex lifted rules
    rc, findings = run(room_rob, expect_indexable=False)
    ok(rc == 0 or not has_error(findings, 'robots'),
       'expect_indexable false does not fail a preview robots Disallow: /')

    # ---- N1: wrong-host sitemap loc does not join the host set or count as coverage ----
    n1 = os.path.join(td, 'sitemap-wrong-host')
    room_n1 = write_good_room(
        n1,
        extra_html={'oahu.html': page('Oahu', '<p>Oahu page.</p>')},
        sitemap_pages=['index.html', 'about.html', 'terms.html', 'privacy.html', 'guidelines.html'],
    )
    with open(os.path.join(room_n1, 'sitemap.xml'), 'w', encoding='utf-8') as f:
        f.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            '  <url><loc>https://testroom.example/</loc></url>\n'
            '  <url><loc>https://testroom.example/about.html</loc></url>\n'
            '  <url><loc>https://testroom.example/terms.html</loc></url>\n'
            '  <url><loc>https://testroom.example/privacy.html</loc></url>\n'
            '  <url><loc>https://testroom.example/guidelines.html</loc></url>\n'
            '  <url><loc>https://evil.example/oahu</loc></url>\n'
            '</urlset>\n'
        )
    rc, findings = run(room_n1)
    ok(has_error(findings, 'sitemap', 'not this room') and has_error(findings, 'sitemap', 'oahu.html'),
       'wrong-host sitemap loc fails and does not count as coverage for oahu.html')

    # ---- N6: pretty sitemap /oahu covers oahu.html ----
    n6 = os.path.join(td, 'sitemap-pretty')
    room_n6 = write_good_room(
        n6,
        extra_html={'oahu.html': page('Oahu', '<p>Oahu page.</p>')},
        sitemap_pages=['index.html', 'about.html', 'terms.html', 'privacy.html', 'guidelines.html'],
    )
    with open(os.path.join(room_n6, 'sitemap.xml'), 'w', encoding='utf-8') as f:
        f.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            '  <url><loc>https://testroom.example/</loc></url>\n'
            '  <url><loc>https://testroom.example/about.html</loc></url>\n'
            '  <url><loc>https://testroom.example/terms.html</loc></url>\n'
            '  <url><loc>https://testroom.example/privacy.html</loc></url>\n'
            '  <url><loc>https://testroom.example/guidelines.html</loc></url>\n'
            '  <url><loc>https://testroom.example/oahu</loc></url>\n'
            '</urlset>\n'
        )
    rc, findings = run(room_n6)
    ok(rc == 0 and not has_error(findings, 'sitemap'),
       'pretty sitemap path /oahu is normalized to oahu.html for coverage')

    # ---- Aegis N1 / Juno N2: start-only operator mailbox ----
    op_email = 'j' + '@' + 'subx.it'
    st_ok = os.path.join(td, 'start-ok')
    shutil.copytree(room, st_ok)
    start_html = page('Start', '<p>Contact the operator at %s.</p>' % op_email)
    with open(os.path.join(st_ok, 'start.html'), 'w', encoding='utf-8') as f:
        f.write(start_html)
    with open(os.path.join(st_ok, 'sitemap.xml'), encoding='utf-8') as f:
        sm = f.read()
    with open(os.path.join(st_ok, 'sitemap.xml'), 'w', encoding='utf-8') as f:
        f.write(sm.replace('</urlset>', '  <url><loc>https://testroom.example/start.html</loc></url>\n</urlset>'))
    rc, findings = run(st_ok)
    ok(rc == 0 and not has_error(findings, 'pii'),
       'operator email on start.html is allowed')
    ok(all(op_email not in f.msg for f in findings),
       'start-page finding messages do not include the operator email value')

    st_bad = os.path.join(td, 'start-elsewhere')
    shutil.copytree(room, st_bad)
    with open(os.path.join(st_bad, 'about.html'), encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(st_bad, 'about.html'), 'w', encoding='utf-8') as f:
        f.write(txt.replace('About this room.', 'Contact %s please.' % op_email))
    rc, findings = run(st_bad)
    ok(rc == 1 and has_error(findings, 'pii', 'only allowed on /start'),
       'operator email outside start.html fails')
    ok(all(op_email not in f.msg for f in findings),
       'off-start PII finding does not include the operator email value')

    # ---- Aegis N3: reject symlinks and paths that escape the room ----
    outside = os.path.join(td, 'outside-secret.html')
    with open(outside, 'w', encoding='utf-8') as f:
        f.write('<!DOCTYPE html><html><body>secret \u2014 dash</body></html>\n')
    syn = os.path.join(td, 'symlink')
    shutil.copytree(room, syn)
    os.symlink(outside, os.path.join(syn, 'leaked.html'))
    rc, findings = run(syn)
    ok(has_error(findings, 'path', 'symlink rejected'),
       'a file symlink in the room is rejected')
    ok(not has_error(findings, 'copy'),
       'symlink target contents are not scanned as public copy')

    esc = os.path.join(td, 'href-escape')
    shutil.copytree(room, esc)
    with open(os.path.join(esc, 'about.html'), encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(esc, 'about.html'), 'w', encoding='utf-8') as f:
        f.write(txt.replace('<a href="terms.html">Terms</a>', '<a href="../outside-secret.html">Terms</a>'))
    rc, findings = run(esc)
    ok(rc == 1 and has_error(findings, 'path', 'escapes the room root'),
       'href that climbs out of the room root fails')

    lck = os.path.join(td, 'lock-escape')
    shutil.copytree(room, lck)
    with open(os.path.join(lck, 'FACTORY.lock'), encoding='utf-8') as f:
        lock = json.load(f)
    lock['files']['../outside-secret.html'] = '0' * 64
    with open(os.path.join(lck, 'FACTORY.lock'), 'w', encoding='utf-8') as f:
        json.dump(lock, f)
        f.write('\n')
    rc, findings = run(lck)
    ok(rc == 1 and has_error(findings, 'path', 'FACTORY.lock path escapes'),
       'FACTORY.lock path with .. is rejected')

    # ---- Juno N4: nested HTML is checked ----
    nest = os.path.join(td, 'nested')
    shutil.copytree(room, nest)
    os.makedirs(os.path.join(nest, 'stories'), exist_ok=True)
    with open(os.path.join(nest, 'stories', 'talk.html'), 'w', encoding='utf-8') as f:
        f.write(page('Talk', '<p>Nested talk.</p>'))
    rc, findings = run(nest)
    ok(rc == 1 and has_error(findings, 'sitemap', 'stories/talk.html'),
       'nested indexable stories/talk.html is required in the sitemap')

    # ---- Juno N7: decimal dash entities, wrapped banner, empty Disallow ----
    ent = os.path.join(td, 'entity-8210')
    shutil.copytree(room, ent)
    with open(os.path.join(ent, 'about.html'), encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(ent, 'about.html'), 'w', encoding='utf-8') as f:
        f.write(txt.replace('About this room.', 'About this room&#8210;more.'))
    rc, findings = run(ent)
    ok(rc == 1 and has_error(findings, 'copy', 'en or em dash'),
       'decimal entity &#8210; (U+2012) fails the copy check')

    ent2 = os.path.join(td, 'entity-8213')
    shutil.copytree(room, ent2)
    with open(os.path.join(ent2, 'about.html'), encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(ent2, 'about.html'), 'w', encoding='utf-8') as f:
        f.write(txt.replace('About this room.', 'About this room&#8213;more.'))
    rc, findings = run(ent2)
    ok(rc == 1 and has_error(findings, 'copy', 'en or em dash'),
       'decimal entity &#8213; (U+2015) fails the copy check')

    wrap = os.path.join(td, 'banner-wrap')
    shutil.copytree(room, wrap)
    with open(os.path.join(wrap, 'index.html'), encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(wrap, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(txt.replace(
            '>Beta: early and a bit unfinished. Not a brochure.</div>',
            '><span>Beta: early and a bit unfinished. Not a brochure.</span></div>',
        ))
    rc, findings = run(wrap)
    ok(rc == 0 and not has_error(findings, 'banner'),
       'Beta banner text wrapped in a child element still passes')

    wrap_bad = os.path.join(td, 'banner-wrap-preview')
    shutil.copytree(room, wrap_bad)
    with open(os.path.join(wrap_bad, 'index.html'), encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(wrap_bad, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(txt.replace(
            '>Beta: early and a bit unfinished. Not a brochure.</div>',
            '><span>Preview only.</span></div>',
        ))
    rc, findings = run(wrap_bad)
    ok(rc == 1 and has_error(findings, 'banner', 'Preview only'),
       'Preview only banner text wrapped in a child element fails')

    empty_d = os.path.join(td, 'robots-empty-disallow')
    room_ed = write_good_room(empty_d, robots='User-agent: *\nAllow: /\nDisallow:\n')
    rc, findings = run(room_ed)
    ok(rc == 0 and not has_error(findings, 'robots'),
       'empty Disallow: is not a blanket disallow')

    # ---- room-root /start only (Aegis / Juno LOW) ----
    room_p = RSC.Path(room)
    ok(RSC.is_start_path(room_p, room_p / 'start.html'),
       'is_start_path accepts room-root start.html')
    ok(RSC.is_start_path(room_p, room_p / 'start'),
       'is_start_path accepts room-root start')
    ok(RSC.is_start_path(room_p, room_p / 'start' / 'index.html'),
       'is_start_path accepts room-root start/index.html')
    ok(not RSC.is_start_path(room_p, room_p / 'stories' / 'start.html'),
       'is_start_path rejects nested stories/start.html')
    ok(not RSC.is_start_path(room_p, room_p / 'legal' / 'start.html'),
       'is_start_path rejects nested legal/start.html')
    ok(not RSC.is_start_path(room_p, room_p / 'start-anything.html'),
       'is_start_path rejects start-anything.html')

    st_nested = os.path.join(td, 'start-nested')
    shutil.copytree(room, st_nested)
    os.makedirs(os.path.join(st_nested, 'stories'), exist_ok=True)
    with open(os.path.join(st_nested, 'stories', 'start.html'), 'w', encoding='utf-8') as f:
        f.write(page('Nested start', '<p>Contact the operator at %s.</p>' % op_email))
    rc, findings = run(st_nested)
    ok(rc == 1 and has_error(findings, 'pii', 'only allowed on /start'),
       'operator email on nested stories/start.html fails')
    ok(all(op_email not in f.msg for f in findings),
       'nested start finding messages do not include the operator email value')

    st_idx = os.path.join(td, 'start-index')
    shutil.copytree(room, st_idx)
    os.makedirs(os.path.join(st_idx, 'start'), exist_ok=True)
    with open(os.path.join(st_idx, 'start', 'index.html'), 'w', encoding='utf-8') as f:
        f.write(page('Start', '<p>Contact the operator at %s.</p>' % op_email))
    with open(os.path.join(st_idx, 'sitemap.xml'), encoding='utf-8') as f:
        sm = f.read()
    with open(os.path.join(st_idx, 'sitemap.xml'), 'w', encoding='utf-8') as f:
        f.write(sm.replace('</urlset>', '  <url><loc>https://testroom.example/start/index.html</loc></url>\n</urlset>'))
    rc, findings = run(st_idx)
    ok(not has_error(findings, 'pii'),
       'operator email on room-root start/index.html is allowed')
    ok(all(op_email not in f.msg for f in findings),
       'start/index.html finding messages do not include the operator email value')

    # ---- well-known named reads reject symlinks and do not print outside paths ----
    marker = 'outside-secret-wellknown'
    outside_dir = os.path.join(td, marker)
    os.makedirs(outside_dir, exist_ok=True)
    outside_site = os.path.join(outside_dir, 'leaked-site.json')
    with open(outside_site, 'w', encoding='utf-8') as f:
        f.write('{"dash": "this file uses an em dash: \u2014"}\n')
    outside_cname = os.path.join(outside_dir, 'leaked-CNAME')
    with open(outside_cname, 'w', encoding='utf-8') as f:
        f.write('evil.example\n')
    outside_js = os.path.join(outside_dir, 'leaked-factory.js')
    with open(outside_js, 'wb') as f:
        f.write(b'/* outside factory.js */\n')
    outside_lock = os.path.join(outside_dir, 'leaked-FACTORY.lock')
    with open(outside_lock, 'w', encoding='utf-8') as f:
        f.write('{"files": {}}\n')

    def no_outside(findings, label):
        msgs = ' | '.join(f.msg for f in findings)
        ok(marker not in msgs and 'leaked-site.json' not in msgs and 'leaked-CNAME' not in msgs
           and 'leaked-factory.js' not in msgs and 'leaked-FACTORY.lock' not in msgs,
           '%s findings do not print the outside path' % label)

    syn_site = os.path.join(td, 'symlink-site')
    shutil.copytree(room, syn_site)
    os.remove(os.path.join(syn_site, 'site.json'))
    os.symlink(outside_site, os.path.join(syn_site, 'site.json'))
    rc, findings = run(syn_site)
    ok(has_error(findings, 'path', 'site.json is a symlink'),
       'direct read of site.json rejects a symlink')
    no_outside(findings, 'site.json symlink')

    syn_cn = os.path.join(td, 'symlink-cname')
    shutil.copytree(room, syn_cn)
    os.remove(os.path.join(syn_cn, 'CNAME'))
    os.symlink(outside_cname, os.path.join(syn_cn, 'CNAME'))
    rc, findings = run(syn_cn)
    ok(has_error(findings, 'path', 'CNAME is a symlink'),
       'direct read of CNAME rejects a symlink')
    no_outside(findings, 'CNAME symlink')

    syn_js = os.path.join(td, 'symlink-factory-js')
    shutil.copytree(room, syn_js)
    os.remove(os.path.join(syn_js, 'factory.js'))
    os.symlink(outside_js, os.path.join(syn_js, 'factory.js'))
    rc, findings = run(syn_js)
    ok(has_error(findings, 'path', 'factory.js is a symlink'),
       'direct read of factory.js rejects a symlink')
    ok(not any(marker in f.msg or 'leaked-factory.js' in f.msg for f in findings),
       'budget step does not print an outside factory.js path')
    no_outside(findings, 'factory.js symlink')

    syn_lock = os.path.join(td, 'symlink-lock')
    shutil.copytree(room, syn_lock)
    os.remove(os.path.join(syn_lock, 'FACTORY.lock'))
    os.symlink(outside_lock, os.path.join(syn_lock, 'FACTORY.lock'))
    rc, findings = run(syn_lock)
    ok(has_error(findings, 'path', 'FACTORY.lock is a symlink'),
       'direct read of FACTORY.lock rejects a symlink')
    no_outside(findings, 'FACTORY.lock symlink')

    outside_tax = os.path.join(outside_dir, 'leaked-taxonomy.json')
    with open(outside_tax, 'w', encoding='utf-8') as f:
        f.write('{not valid json, leaked-taxonomy}\n')
    syn_tax = os.path.join(td, 'symlink-taxonomy')
    shutil.copytree(room, syn_tax)
    os.symlink(outside_tax, os.path.join(syn_tax, 'taxonomy.json'))
    rc, findings = run(syn_tax)
    ok(has_error(findings, 'path', 'taxonomy.json is a symlink'),
       'direct read of taxonomy.json rejects a symlink')
    ok(not has_error(findings, 'taxonomy.json', 'not valid JSON'),
       'taxonomy.json symlink target is not parsed as JSON')
    no_outside(findings, 'taxonomy.json symlink')
    ok(all('leaked-taxonomy' not in f.msg for f in findings),
       'taxonomy.json symlink findings do not include leaked target text')

    # ---- budget check with relative --room / --factory (the CI layout) ----
    rel_root = os.path.join(td, 'ci-layout')
    os.makedirs(rel_root)
    write_good_room(rel_root)
    old_cwd = os.getcwd()
    try:
        os.chdir(rel_root)
        rc, findings = RSC.run_check('room', os.path.relpath(ROOT, rel_root),
                                     expect_indexable=True, fail_on_stale=False,
                                     core_budget_bytes=255000, print_report=False)
    finally:
        os.chdir(old_cwd)
    ok(not has_error(findings, 'budget'),
       'budget check works when --room and --factory are relative paths (got %s)' %
       [f.msg for f in findings if f.code == 'budget'])
    ok(not any('No such file' in f.msg or 'factoryfactory.js' in f.msg for f in findings),
       'budget notes do not mangle a relative check_budget.sh path')

    # ---- reusable workflow checkout contract ----
    wf = os.path.join(ROOT, '.github', 'workflows', 'room-static-check.yml')
    with open(wf, encoding='utf-8') as f:
        wf_text = f.read()
    ok('${{ github.action_repository }}' not in wf_text,
       'workflow does not use github.action_repository')
    ok('${{ github.action_ref }}' not in wf_text,
       'workflow does not use github.action_ref')
    ok('repository: jebbdykstra99/subx-factory' in wf_text,
       'factory checkout hardcodes jebbdykstra99/subx-factory')
    ok('factory_ref:' in wf_text,
       'workflow_call accepts factory_ref')
    ok('${{ job.workflow_sha }}' in wf_text,
       'resolve step uses job.workflow_sha')
    ok('${{ github.job_workflow_sha }}' not in wf_text,
       'resolve step does not use github.job_workflow_sha')
    ok('[0-9a-fA-F]{40}' in wf_text,
       'resolve step requires a 40-char SHA')
    ok('steps.factory_sha.outputs.sha' in wf_text,
       'factory checkout uses the resolved SHA')

finally:
    shutil.rmtree(td, ignore_errors=True)


print('%d fail(s)' % len(fails))
if fails:
    for m in fails:
        print('  -', m)
    sys.exit(1)
print('all tests passed')
sys.exit(0)
