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

sys.exit(0 if fails == 0 else 1)
