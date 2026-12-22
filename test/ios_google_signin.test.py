#!/usr/bin/env python3
"""Samwise CI guard for iPhone Safari Google Sign-In loop prevention (2026-12-21).

Enforces:
1. factory-signin.js (and synced shell/ + hub/site/ copies) has no POPUP_BLOCK_MS
   and no setTimeout calling signInWithRedirect / redirectGoogle / watchForBlockedPopup.
2. factory-signin.js never calls signInWithRedirect without a same-origin
   authDomain === location.hostname guard (canUseSameOriginRedirect) and a
   fail-closed sessionStorage guard.
3. factory/factory.js (and shell/v1.2.12/factory.js) never invokes onGoogleClick
   inside an async withSignin('onGoogleClick') Promise tick, and supports static
   per-site sameOriginAuth === true (left off on hub/site/site.json).
4. Both hub/firebase.json (HTTP CSP) AND hub/site/index.html (<meta> CSP) include
   'self' in frame-src while preserving object-src 'none', base-uri 'none', and
   frame-ancestors 'none' (header).
5. hub/firebase.json sets Cross-Origin-Opener-Policy: same-origin-allow-popups
   and never sets Cross-Origin-Opener-Policy: same-origin alone or unsafe-none.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
errs = []


def ok(cond, msg):
    if not cond:
        errs.append(msg)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
        return f.read()


# 1 & 2. factory-signin.js copies: no timer auto-redirect, same-origin guard required
SIGNIN_FILES = [
    'factory/factory-signin.js',
    'shell/v1.2.10/factory-signin.js',
    'shell/v1.2.12/factory-signin.js',
    'hub/site/shell/v1.2.10/factory-signin.js',
]
for rel in SIGNIN_FILES:
    src = read(rel)
    ok('POPUP_BLOCK_MS' not in src, '%s: must not contain POPUP_BLOCK_MS' % rel)
    ok('watchForBlockedPopup' not in src, '%s: must not contain watchForBlockedPopup' % rel)
    ok(not re.search(r'setTimeout\s*\([\s\S]{0,400}(signInWithRedirect|redirectGoogle)', src),
       '%s: must not call signInWithRedirect/redirectGoogle inside setTimeout' % rel)
    ok('canUseSameOriginRedirect' in src and 'domain === hostName' in src and 'location.hostname' in src,
       '%s: must gate signInWithRedirect with same-origin authDomain === location.hostname check' % rel)
    # Every signInWithRedirect call must appear inside redirectGoogle after canUseSameOriginRedirect()
    for m in re.finditer(r'signInWithRedirect\s*\(', src):
        before = src[max(0, m.start() - 900):m.start()]
        ok('canUseSameOriginRedirect()' in before,
           '%s: signInWithRedirect() at offset %d must be preceded by canUseSameOriginRedirect() guard' % (rel, m.start()))
        ok('rememberGoogleRedirect()' in before,
           '%s: signInWithRedirect() at offset %d must be preceded by fail-closed sessionStorage guard' % (rel, m.start()))
    ok('\u2014' not in src and '\u2013' not in src, '%s: no em or en dashes' % rel)

# 3. factory.js: never async withSignin('onGoogleClick'), supports static sameOriginAuth === true
for rel in ('factory/factory.js', 'shell/v1.2.12/factory.js'):
    fsrc = read(rel)
    ok("withSignin('onGoogleClick')" not in fsrc and 'withSignin("onGoogleClick")' not in fsrc,
       '%s: must not invoke onGoogleClick asynchronously via withSignin()' % rel)
    ok("sc.sameOriginAuth === true" in fsrc and "location.hostname" in fsrc,
       '%s: must support opt-in static site.json sameOriginAuth === true' % rel)

hub_site_json = json.loads(read('hub/site/site.json'))
ok(hub_site_json.get('sameOriginAuth') is not True,
   'hub/site/site.json: sameOriginAuth must stay off/omitted until GCP OAuth redirect URI is verified')

# 4 & 5. hub/firebase.json HTTP CSP + COOP
fb = json.loads(read('hub/firebase.json'))
rules = fb.get('hosting', {}).get('headers', [])
all_headers = {}
for rule in rules:
    if rule.get('source') == '**':
        for h in rule.get('headers', []):
            all_headers[h['key']] = h['value']

csp = all_headers.get('Content-Security-Policy', '')
m_frame = re.search(r"frame-src\s+([^;]+)", csp)
ok(m_frame is not None and "'self'" in m_frame.group(1).split(),
   "hub/firebase.json CSP: frame-src must include 'self'")
ok("object-src 'none'" in csp and "base-uri 'none'" in csp and "frame-ancestors 'none'" in csp,
   "hub/firebase.json CSP: must keep object-src 'none', base-uri 'none', frame-ancestors 'none'")
ok("'unsafe-inline'" not in csp and "'unsafe-eval'" not in csp,
   "hub/firebase.json CSP: must not allow unsafe-inline or unsafe-eval")

coop = all_headers.get('Cross-Origin-Opener-Policy', '')
ok(coop == 'same-origin-allow-popups',
   "hub/firebase.json: Cross-Origin-Opener-Policy must be 'same-origin-allow-popups' (got %r)" % coop)
for rule in rules:
    for h in rule.get('headers', []):
        if h.get('key', '').lower() == 'cross-origin-opener-policy':
            ok(h.get('value') != 'same-origin' and h.get('value') != 'unsafe-none',
               "hub/firebase.json: COOP must not be 'same-origin' or 'unsafe-none'")

# 4b. HTML <meta http-equiv="Content-Security-Policy"> on hub/site/index.html
idx_html = read('hub/site/index.html')
m_meta = re.search(r'<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]+)"', idx_html)
ok(m_meta is not None, 'hub/site/index.html: missing CSP meta tag')
if m_meta:
    meta_csp = m_meta.group(1)
    m_mframe = re.search(r"frame-src\s+([^;]+)", meta_csp)
    ok(m_mframe is not None and "'self'" in m_mframe.group(1).split(),
       "hub/site/index.html meta CSP: frame-src must include 'self'")
    ok("object-src 'none'" in meta_csp and "base-uri 'none'" in meta_csp,
       "hub/site/index.html meta CSP: must keep object-src 'none' and base-uri 'none'")

if errs:
    for e in errs:
        print('FAIL:', e, file=sys.stderr)
    sys.exit(1)

print('ios_google_signin: ok (no popup timer, same-origin redirect guard, sync click, header+meta CSP self frame-src, COOP same-origin-allow-popups)')
