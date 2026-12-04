#!/usr/bin/env python3
"""Topic layer: slug rules + reserved words, the activity rule (tools/topic_status.py), the wave-1 seed and schema,
the wave-3 seed, profiles and forks manifest, the hybrid domain config, and the --apply refusal. Python stdlib only."""
import json, os, re, subprocess, sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import topic_schema, topic_slug, topic_status as TS, topics_seed, topic_domains  # noqa: E402

fails = []
def ok(c, m):
    print(('ok   ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)

brand = json.load(open(os.path.join(ROOT, 'brand', 'brand.json')))
words = topic_slug.reserved(brand)

# ---- slugs ----
for s in ('grand-prix-racing', 'abc', 'a1-b2', 'x' * 48):
    ok(not topic_slug.errors(s, words=words), 'slug ok: %s' % s[:20])
for s, why in (('ab', 'too short'), ('x' * 49, 'too long'), ('Grand-Prix', 'uppercase'), ('a--b', 'double hyphen'), ('-abc', 'leading hyphen'),
               ('abc-', 'trailing hyphen'), ('a_b_c', 'underscore'), ('r/pics', 'r/ prefix'), ('r-pics', 'r- prefix'), ('reddit-fans', 'Reddit text'),
               ('askreddit', 'Reddit text inside'), ('café', 'non-ascii')):
    ok(topic_slug.errors(s, words=words), 'slug refused (%s): %s' % (why, s[:20]))
SYSTEM = ['t', 'c', 'u', 'p', 'n', 'api', 'admin', 'auth', 'login', 'signup', 'settings', 'search', 'explore', 'home', 'feed', 'new', 'hot', 'top',
          'following', 'notifications', 'chat', 'profile', 'news', 'watchlist', 'stories', 'thoughts', 'static', 'assets', 'shell', 'cdn', 'sitemap',
          'robots', 'llms', 'status', 'console']
LEGAL = ['about', 'terms', 'privacy', 'legal', 'takedown', 'report', 'abuse', 'security', 'support', 'official', 'verified', 'staff', 'mod',
         'moderator', 'steward']
for s, why in (('los-angeles\n', 'trailing newline'), ('los-angeles\r', 'trailing CR'), ('los-angeles\r\n', 'trailing CRLF'),
               ('\nlos-angeles', 'leading newline'), ('los-angeles ', 'trailing space'), ('l\u043es-angeles', 'Cyrillic o lookalike'),
               ('los\u2010angeles', 'Unicode hyphen lookalike'), ('\uff4c\uff4f\uff53-angeles', 'fullwidth letters'), ('los-angele\u0455', 'Cyrillic s lookalike'),
               ('abc\x00', 'NUL'), ('r\n', 'r + newline')):
    ok(topic_slug.errors(s, words=words), 'slug refused (%s): %r' % (why, s))
ok(topic_slug.SLUG_RE.match('los-angeles\n') is not None and topic_slug.SLUG_RE.fullmatch('los-angeles\n') is None and '$' not in topic_slug.SLUG_RE.pattern,
   'slug regex is used with fullmatch and carries no $ anchor')
r_ = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'topic_slug.py'), 'los-angeles\n'], capture_output=True, text=True)
ok(r_.returncode == 1, 'topic_slug.py CLI refuses a slug with a trailing newline')
PLATFORM = ['x', 'x-com', 'xcom', 'xcorp', 'x-corp', 'twitter', 'grok']
ok(set(PLATFORM) <= words and set(PLATFORM) <= topic_slug.reserved(dict(brand, name='Quillnest', shortName='Quill', primaryDomain='quillnest.example')),
   'reserved: platform names (x, x-com, xcom, xcorp, x-corp, twitter, grok), whatever the brand')
for s in [x for x in PLATFORM if len(x) >= 3]:
    ok(any('reserved' in e for e in topic_slug.errors(s, words=words)), 'reserved platform slug refused: %s' % s)
ok(topic_slug.errors('x', words=words), 'slug refused: x')
ok(set(SYSTEM) <= words and set(LEGAL) <= words, 'reserved: every system path and brand/legal word from the brief')
for s in [x for x in SYSTEM + LEGAL if len(x) >= 3]:
    ok(any('reserved' in e for e in topic_slug.errors(s, words=words)), 'reserved slug refused: %s' % s)
ok({'subx', 'subx-it', 'subx-official', 'official-subx'} <= words, 'reserved: brand words generated from brand.json')
alt = dict(brand, name='Quillnest', shortName='Quill', primaryDomain='quillnest.example', legalEntity='Quillnest Labs, Inc.', aliases=['Q Nest'])
w2 = topic_slug.reserved(alt)
ok({'quillnest', 'quill', 'quillnest-labs', 'q-nest', 'quillnest-official'} <= w2 and 'subx' not in w2, 'reserved: brand words follow a rename (and brand.aliases)')

# ---- activity rule ----
NOW = '2026-11-04T04:00:00Z'
now = TS.parse_ts(NOW)
def post(uid, days_ago, **kw):
    p = {'authorUid': uid, 'createdAt': TS.iso(now - timedelta(days=days_ago)), 'authorVerifiedHuman': True,
         'authorCreatedAt': TS.iso(now - timedelta(days=days_ago + 30))}
    p.update(kw)
    return p
def topic(status='hidden', **kw):
    t = {'slug': 'tide-pools', 'title': 'T', 'description': 'd', 'status': status, 'createdAt': NOW, 'activatedAt': None, 'posts14d': 0,
         'distinctPosters14d': 0, 'posts30d': 0, 'lastCountedPostAt': None, 'doorwayDomains': [], 'stewardOnly': False}
    t.update(kw)
    return t
busy = [post('u%d' % (i % 5), i * 0.5) for i in range(20)]  # 20 posts, 5 people, inside 10 days
ok(TS.counts(busy, NOW)['posts14d'] == 20 and TS.counts(busy, NOW)['distinctPosters14d'] == 5, 'counts: 20 posts by 5 people in 14 days')
W = [1]  # approved wave list for these tests (topics/approved_waves.json is empty tonight)
APPR = {'approvedWave': 1, 'approvedBy': 'owner', 'approvedAt': TS.iso(now - timedelta(days=1))}
def atopic(status='hidden', **kw):
    return topic(status, **dict(APPR, **kw))
el = TS.apply(topic(), busy, NOW, W)
ok(el['status'] == 'eligible' and el['activatedAt'] is None, 'hidden -> eligible (not active) at 20 posts / 5 people / 14 days with no approval record')
ok(TS.apply(topic(), busy, NOW)['status'] == 'eligible', 'hidden -> eligible with no approved wave list at all')
ok(TS.apply(atopic(), busy, NOW)['status'] == 'eligible', 'approval record whose wave is not on the approved list -> eligible')
ok(TS.apply(atopic(), busy, NOW, W)['status'] == 'active', 'hidden -> active when the wave was approved ahead of time')
ok(TS.apply(atopic(), busy, NOW, W)['activatedAt'] == NOW, 'activatedAt is set on activation')
ok(TS.apply(atopic('eligible'), busy, NOW, W)['status'] == 'active', 'eligible -> active once the row has a valid approval')
# N2: approval alone never activates; the bar is re-checked at the moment of activation
stale3 = [post('a', 1), post('b', 2), post('c', 3)]
st = TS.apply(atopic('eligible'), stale3, NOW, W)
ok(st['status'] == 'eligible' and st['activatedAt'] is None and TS.robots(st['status'], hub_noindex=False) == 'noindex,nofollow'
   and not TS.sitemap_eligible(st['status'], hub_noindex=False), 'N2: approved eligible topic below the bar (3 posts) stays eligible, noindex, not in the sitemap')
ok(TS.apply(atopic('eligible'), [post('a', 1), post('b', 2)], NOW, W)['status'] == 'hidden', 'N2: approved eligible topic with < 3 posts in 30 days -> hidden, not active')
ok(TS.apply(atopic('eligible'), [], NOW, W)['status'] == 'hidden', 'N2: approved eligible topic with no posts -> hidden')
ok(TS.apply(atopic('eligible'), [post('u%d' % (i % 5), 14 + i * 0.1) for i in range(20)], NOW, W)['status'] == 'eligible', 'N2: approved eligible topic whose 20 posts are older than 14 days stays eligible')
ok(TS.apply(atopic('eligible'), busy[:19], NOW, W)['status'] == 'eligible', 'N2: approved eligible topic with 19 counted posts stays eligible')
ok(TS.apply(atopic('eligible'), [post('u%d' % (i % 4), i * 0.5) for i in range(25)], NOW, W)['status'] == 'eligible', 'N2: approved eligible topic with only 4 people stays eligible')
for kw, why in ((dict(steward=True), 'steward'), (dict(ai=True), 'AI'), (dict(authorVerifiedHuman=False), 'unverified')):
    ok(TS.apply(atopic('eligible'), [dict(p, **kw) for p in busy], NOW, W)['status'] == 'hidden', 'N2: approved eligible topic carried only by %s posts (none count) -> hidden, not active' % why)
ok(TS.apply(atopic('eligible'), [dict(p, authorCreatedAt=TS.iso(TS.parse_ts(p['createdAt']) - timedelta(days=6))) for p in busy], NOW, W)['status'] == 'hidden',
   'N2: approved eligible topic carried only by accounts under 7 days old (none count) -> hidden, not active')
row, seen = atopic('eligible'), []
for day in range(0, 20):  # one cycle per day: posts thin out; never active/indexed in any cycle while below the bar
    t_now = TS.iso(now + timedelta(days=day))
    row = TS.apply(row, [post('u%d' % (i % 5), 15 + i * 0.1 - day) for i in range(20)] if day == 0 else stale3, t_now, W)
    seen.append(row['status'])
ok('active' not in seen and all(TS.robots(s, hub_noindex=False) == 'noindex,nofollow' for s in seen), 'N2: a stale approved topic is not active/indexed for even one cycle (%s)' % sorted(set(seen)))
ok(TS.next_status('eligible', TS.counts(stale3, NOW), NOW, True) == 'eligible' and TS.next_status('eligible', TS.counts(busy, NOW), NOW, True) == 'active',
   'N2: next_status(eligible, approved) is active only when the bar is met')
ok(TS.apply(topic('eligible'), busy, NOW, W)['status'] == 'eligible', 'eligible stays eligible while waiting on approval')
ok(TS.apply(topic('eligible'), [post('a', 1), post('b', 2), post('c', 3)], NOW, W)['status'] == 'eligible', 'unapproved eligible with 3 posts in 30 days stays eligible')
ok(TS.apply(topic('eligible'), [post('a', 1), post('b', 2)], NOW, W)['status'] == 'hidden', 'unapproved eligible with < 3 posts in 30 days -> back to hidden')
for k, v, why in (('approvedBy', '', 'empty approvedBy'), ('approvedBy', None, 'no approvedBy'), ('approvedAt', None, 'no approvedAt'),
                  ('approvedAt', TS.iso(now + timedelta(days=1)), 'future approvedAt'), ('approvedAt', '2026-11-03T07:00:00', 'naive approvedAt'),
                  ('approvedAt', 'soon', 'garbage approvedAt'), ('approvedWave', None, 'no approvedWave'), ('approvedWave', True, 'boolean approvedWave'),
                  ('approvedWave', 2, 'wave not on the list')):
    ok(not TS.approved(atopic(**{k: v}), W, NOW) and TS.apply(atopic(**{k: v}), busy, NOW, W)['status'] == 'eligible', 'incomplete approval (%s) is refused: eligible' % why)
ok(TS.approved(atopic(), W, NOW) and not TS.approved(atopic(), [], NOW) and not TS.approved(topic(), W, NOW), 'approved(): needs the full record and a listed wave')
# N1: approvedWave must be a strict int; anything else is "not approved" with no exception
for v, why in (([1], 'list'), ({'1': 1}, 'dict'), ({1}, 'set'), ((1,), 'tuple'), (1.0, 'float 1.0'), (1.5, 'float 1.5'), ('1', 'string'),
               (True, 'bool True'), (False, 'bool False'), (None, 'None')):
    try:
        res, st_ = TS.approved(atopic(approvedWave=v), W, NOW), TS.apply(atopic(approvedWave=v), busy, NOW, W)['status']
        ok(res is False and st_ == 'eligible', 'N1: non-int wave (%s) -> not approved, eligible' % why)
    except Exception as ex:  # noqa: BLE001
        ok(False, 'N1: non-int wave (%s) raised %r' % (why, ex))
ok(not TS.approved(atopic(), [1.0], NOW) and not TS.approved(atopic(), [True], NOW) and not TS.approved(atopic(), ['1'], NOW)
   and TS.approved(atopic(), [[1], {'a': 1}, 1], NOW), 'N1: only strict-int entries in the approved wave list count (and odd entries do not crash)')
for v in (0, -1, -100):
    try:
        ok(TS.approved(atopic(approvedWave=v), [v, 0, -1, -100, 1], NOW) is False and TS.apply(atopic(approvedWave=v), busy, NOW, [v, 1])['status'] == 'eligible',
           'wave >= 1 backstop: wave %d -> not approved, eligible, even if the list carries it' % v)
    except Exception as ex:  # noqa: BLE001
        ok(False, 'wave >= 1 backstop: wave %d raised %r' % (v, ex))
ok(TS.approved(atopic(approvedWave=1), [1], NOW) and TS.approved(atopic(approvedWave=7), [7], NOW), 'wave >= 1 backstop: waves 1 and 7 still approve when listed')
ok(not TS.approved(atopic(approvedWave=True), [True, 1], NOW) and not TS.approved(atopic(approvedWave=1.0), [1.0, 1], NOW), 'N1: True / 1.0 never match wave 1')
ok(TS.apply(atopic(), busy[:19], NOW, W)['status'] == 'hidden', '19 posts stays hidden')
four = [post('u%d' % (i % 4), i * 0.5) for i in range(25)]
ok(TS.apply(atopic(), four, NOW, W)['status'] == 'hidden', '25 posts by only 4 people stays hidden')
old = [post('u%d' % (i % 5), 14 + i * 0.1) for i in range(20)]
ok(TS.apply(atopic(), old, NOW, W)['status'] == 'hidden', 'posts older than 14 days do not activate')
def mark(**kw):
    return [dict(p, **kw) for p in busy]
ok(TS.apply(atopic(), mark(steward=True), NOW, W)['status'] == 'hidden', 'steward posts never count')
ok(TS.apply(atopic(), mark(ai=True), NOW, W)['status'] == 'hidden', 'AI posts never count')
ok(TS.apply(atopic(), mark(authorVerifiedHuman=False), NOW, W)['status'] == 'hidden', 'unverified accounts never count')
young = [dict(p, authorCreatedAt=TS.iso(TS.parse_ts(p['createdAt']) - timedelta(days=6))) for p in busy]
ok(TS.apply(atopic(), young, NOW, W)['status'] == 'hidden', 'accounts under 7 days old do not count')
aged = [dict(p, authorCreatedAt=TS.iso(TS.parse_ts(p['createdAt']) - timedelta(days=7))) for p in busy]
ok(TS.apply(atopic(), aged, NOW, W)['status'] == 'active', 'accounts exactly 7 days old count')
ok(TS.counts([post('u1', -1)], NOW)['posts14d'] == 0, 'future-dated posts are ignored')
act = atopic('active', activatedAt=TS.iso(now - timedelta(days=40)))
ok(TS.apply(act, [post('a', 1), post('b', 10), post('c', 20)], NOW, W)['status'] == 'active', 'active with 3 posts in 30 days stays active')
ok(TS.apply(act, [post('a', 1), post('b', 10), post('c', 20)], NOW, [])['status'] == 'eligible', 'fails closed: an active topic whose wave is not listed drops to eligible')
ok(TS.apply(act, [post('a', 1), post('b', 10)], NOW, W)['status'] == 'quiet', 'active with < 3 posts in 30 days -> quiet')
q = TS.apply(act, [post('a', 40)], NOW, W)
ok(q['status'] == 'quiet' and TS.robots('quiet', hub_noindex=False) == 'noindex,nofollow' and not TS.sitemap_eligible('quiet', hub_noindex=False),
   'quiet is noindex and out of the sitemap (even once the hub-wide noindex is lifted)')
ok(TS.rendered('quiet') and not TS.read_only('quiet') and q['stewardOnly'] is False, 'quiet stays rendered and open to post')
ok(TS.badge('quiet') == 'Quiet lately. New posts welcome.' and TS.badge('active') is None, 'quiet badge text kept')
qt = atopic('quiet', activatedAt=act['activatedAt'])
ok(TS.apply(qt, [post('a', 1), post('b', 2), post('c', 3)], NOW, W)['status'] == 'quiet', 'quiet does NOT reopen at 3 posts in 30 days (needs the active rule)')
rq = TS.apply(qt, busy, NOW, W)
ok(rq['status'] == 'active' and rq['activatedAt'] == NOW, 'quiet -> active on the active rule, re-gated by the existing approval (new 60-day clock)')
ok(TS.apply(dict(qt, approvedAt=TS.iso(now - timedelta(days=300))), busy, NOW, W)['status'] == 'active', 'reopening needs no new wave approval (old approval still valid)')
ok(TS.apply(topic('quiet', activatedAt=act['activatedAt']), busy, NOW, W)['status'] == 'eligible', 'quiet with no approval record reopens only as eligible')
ar = TS.apply(act, [post('a', 91)], NOW, W)
ok(ar['status'] == 'archived' and ar['stewardOnly'] is True and TS.read_only('archived'), 'active with 0 posts in 90 days -> archived, read-only')
ok(TS.apply(qt, [], NOW, W)['status'] == 'archived', 'quiet with no counted posts ever -> archived')
ok(TS.apply(act, [post('a', 89)], NOW, W)['status'] == 'quiet', 'a post 89 days ago keeps it out of archive')
ok(TS.robots('archived', hub_noindex=False) == 'noindex,nofollow' and not TS.sitemap_eligible('archived', hub_noindex=False), 'archived: noindex, out of the sitemap')
# ---- rested topics need a fresh approval; quiet unchanged (owner decision 2026-11-04) ----
OLD_APPR_AT = TS.iso(now - timedelta(days=200))
ARCH_AT = TS.iso(now - timedelta(days=30))
def rested(**kw):
    return atopic('archived', **dict({'activatedAt': act['activatedAt'], 'stewardOnly': True, 'approvedAt': OLD_APPR_AT, 'archivedAt': ARCH_AT}, **kw))
qo = TS.apply(dict(qt, approvedAt=OLD_APPR_AT), busy, NOW, W)
ok(qo['status'] == 'active' and 'archivedAt' not in qo, 'quiet + bar met + old approval -> active (existing approval, no archivedAt)')
re_ = TS.apply(rested(), busy, NOW, W)
ok(re_['status'] == 'eligible' and re_['archivedAt'] == ARCH_AT and re_['approvedAt'] == OLD_APPR_AT and re_['approvedWave'] == 1,
   'archived + bar met + old approval -> eligible (old approval kept on the row, archivedAt unchanged)')
ok(not TS.approved(rested(), W, NOW), 'approved(): an approval given before archivedAt is stale')
ok(not TS.approved(rested(approvedAt=ARCH_AT), W, NOW), 'approved(): approvedAt equal to archivedAt is not fresh (strictly later only)')
re2 = TS.apply(re_, busy, NOW, W)
ok(re2['status'] == 'eligible' and not TS.approved(re_, W, NOW), 'archived -> eligible, then the next run with the same old approval -> still eligible')
re3 = TS.apply(TS.apply(re2, busy, TS.iso(now + timedelta(days=1)), W), busy, TS.iso(now + timedelta(days=2)), W)
ok(re3['status'] == 'eligible', 'old approval never sneaks through on later runs from eligible')
FRESH_AT = TS.iso(now - timedelta(days=1))
fr = TS.apply(rested(approvedAt=FRESH_AT), busy, NOW, W)
ok(TS.approved(rested(approvedAt=FRESH_AT), W, NOW) and fr['status'] == 'active' and fr['stewardOnly'] is False,
   'archived + approval with approvedAt after archivedAt (wave listed) -> active')
ok(fr['activatedAt'] == NOW and fr['activatedAt'] != act['activatedAt'], 'activatedAt restarts on reopen (new 60-day clock)')
ok(TS.apply(rested(approvedAt=FRESH_AT), busy, NOW, [])['status'] == 'eligible', 'fresh approval whose wave is not listed -> eligible')
ok(TS.apply(dict(re_, approvedAt=FRESH_AT), busy, NOW, W)['status'] == 'active', 'eligible (after rest) -> active once a fresh approval arrives')
ok(TS.apply(dict(fr, status='quiet'), busy, NOW, W)['status'] == 'active', 'after a fresh-approval reopen, later quiet -> active still works on that approval')
for bad_at, why in (('yesterday', 'not a date'), ('2026-10-05T04:00:00', 'no zone'), ('', 'empty'), (5, 'number'), ([ARCH_AT], 'list')):
    ok(not TS.approved(rested(archivedAt=bad_at, approvedAt=FRESH_AT), W, NOW)
       and TS.apply(rested(archivedAt=bad_at, approvedAt=FRESH_AT), busy, NOW, W)['status'] == 'eligible',
       'archivedAt malformed (%s) -> not approved, fails closed' % why)
    ok(not TS.approved(dict(rested(archivedAt=bad_at, approvedAt=FRESH_AT), status='quiet'), W, NOW), 'archivedAt malformed (%s) fails closed in any status' % why)
ok(not TS.approved(rested(archivedAt=TS.iso(now + timedelta(days=1)), approvedAt=FRESH_AT), W, NOW), 'archivedAt in the future -> no approval can be fresh')
# C1: comparisons are between UTC instants, never strings
Z_NOW = '2026-12-02T00:00:00Z'
for arch, appr, want, why in (
        ('2026-12-01T10:00:00-06:00', '2026-12-01T16:00:00Z', False, 'archivedAt -06:00, approvedAt Z, same instant'),
        ('2026-12-01T10:00:00-06:00', '2026-12-01T16:00:01Z', True, 'archivedAt -06:00, approvedAt Z one second later'),
        ('2026-12-01T16:00:00Z', '2026-12-01T10:00:00-06:00', False, 'archivedAt Z, approvedAt -06:00, same instant'),
        ('2026-12-01T16:00:00Z', '2026-12-01T10:00:01-06:00', True, 'archivedAt Z, approvedAt -06:00 one second later'),
        ('2026-12-01T16:00:00Z', '2026-12-01T17:00:00+01:00', False, 'archivedAt Z, approvedAt +01:00, same instant (string sorts later)'),
        ('2026-12-01T16:00:00+00:00', '2026-12-01T16:00:00Z', False, 'archivedAt +00:00, approvedAt Z, same instant'),
        ('2026-12-01T10:00:00-06:00', '2026-12-01T15:59:59Z', False, 'archivedAt -06:00, approvedAt Z one second earlier')):
    r0 = rested(archivedAt=arch, approvedAt=appr)
    st_ = TS.apply(r0, [post('u%d' % (i % 5), i * 0.1 - 27) for i in range(20)], Z_NOW, W)['status']
    ok(TS.approved(r0, W, Z_NOW) is want and st_ == ('active' if want else 'eligible'), 'C1 UTC compare (%s) -> %s' % (why, 'fresh' if want else 'NOT fresh'))
mal = rested(archivedAt='yesterday', approvedAt=FRESH_AT)
for st0 in ('archived', 'quiet', 'active', 'eligible'):
    m_ = TS.apply(dict(mal, status=st0), [], NOW, W)
    ok(m_['archivedAt'] == 'yesterday', 'apply(): a malformed archivedAt is never re-stamped (from %s -> %s)' % (st0, m_['status']))
ok(TS.archived_at_malformed(mal) and not TS.archived_at_malformed(rested()) and not TS.archived_at_malformed(topic()), 'archived_at_malformed(): flags only a present, unparseable archivedAt')
leg = atopic('archived', activatedAt=act['activatedAt'], stewardOnly=True)
lg = TS.apply(leg, busy, NOW, W)
ok(not TS.approved(leg, W, NOW) and lg['status'] == 'eligible' and lg['archivedAt'] == NOW and TS.apply(lg, busy, NOW, W)['status'] == 'eligible',
   'legacy archived row without archivedAt fails closed and gets stamped (old approval stays stale next run)')
# apply() sets archivedAt on entering archived and leaves it unchanged otherwise
for st_from, row in (('active', act), ('quiet', qt)):
    a_ = TS.apply(row, [], NOW, W)
    ok(a_['status'] == 'archived' and a_['archivedAt'] == NOW and a_['approvedAt'] == row['approvedAt'] and a_['approvedWave'] == row['approvedWave'],
       'apply(): %s -> archived sets archivedAt = now and keeps the approval fields' % st_from)
qa = TS.apply(TS.apply(act, [post('a', 40)], NOW, W), [], TS.iso(now + timedelta(days=60)), W)
ok(qa['status'] == 'archived' and qa['archivedAt'] == TS.iso(now + timedelta(days=60)) and TS.apply(qa, [post('u%d' % (i % 5), i * 0.5 - 61) for i in range(20)], TS.iso(now + timedelta(days=61)), W)['status'] == 'eligible'
   and TS.apply(dict(qa, approvedAt=TS.iso(now + timedelta(days=60, hours=1))), [post('u%d' % (i % 5), i * 0.5 - 61) for i in range(20)], TS.iso(now + timedelta(days=61)), W)['status'] == 'active',
   'quiet, then archived, then returns: treated as rested (needs a fresh approval)')
ok(TS.apply(rested(), [post('a', 1)], NOW, W)['archivedAt'] == ARCH_AT, 'apply(): archived -> archived leaves archivedAt unchanged')
ok(TS.apply(re_, [], NOW, W).get('archivedAt') == ARCH_AT, 'apply(): eligible (after rest) -> hidden leaves archivedAt unchanged')
ok(all('archivedAt' not in TS.apply(r0, ps, NOW, W) for r0, ps in ((atopic(), busy), (act, busy), (qt, busy), (act, [post('a', 1), post('b', 10)]), (topic('eligible'), busy))),
   'apply(): no archivedAt on rows that never rest')
fa = TS.apply(fr, [], TS.iso(now + timedelta(days=100)), W)
ok(fa['archivedAt'] == TS.iso(now + timedelta(days=100)) and not TS.approved(fa, W, TS.iso(now + timedelta(days=101))),
   'resting again moves archivedAt forward: the earlier fresh approval is stale again')
src_r = rested(); TS.apply(src_r, [], NOW, W)
ok(src_r == rested(), 'apply() is pure on rested rows too')
ok(not topic_schema.validate(dict(topic(), archivedAt=None), json.load(open(os.path.join(ROOT, 'topics', 'schema.json'))))
   and not topic_schema.validate(dict(topic(), archivedAt=ARCH_AT), json.load(open(os.path.join(ROOT, 'topics', 'schema.json'))))
   and topic_schema.validate(dict(topic(), archivedAt='later'), json.load(open(os.path.join(ROOT, 'topics', 'schema.json')))),
   'schema: archivedAt is an optional nullable date-time')
ok(TS.apply(topic('archived', activatedAt=act['activatedAt'], stewardOnly=True), busy, NOW, W)['status'] == 'eligible', 'archived without approval reopens only as eligible')
ok(TS.apply(atopic('archived', stewardOnly=True), [post('a', 1)], NOW, W)['status'] == 'archived', 'archived stays archived below the active rule')
ok(TS.apply(atopic('hold', stewardOnly=True), busy, NOW, W)['status'] == 'hold', 'hold is manual: the rule never changes it')
ok(TS.apply(topic(), [], NOW, W)['status'] == 'hidden', 'hidden with nothing stays hidden (never archived)')
src = atopic(); TS.apply(src, busy, NOW, W)
ok(src == atopic(), 'apply() is pure: input row untouched')
ok([s for s in TS.STATUSES if TS.robots(s, hub_noindex=False) == 'index,follow'] == ['active'], 'only active is indexable once the hub-wide noindex is lifted')
ok([s for s in TS.STATUSES if TS.sitemap_eligible(s, hub_noindex=False)] == ['active'], 'only active is sitemap-eligible once the hub-wide noindex is lifted')
ok(all(TS.robots(s) == 'noindex,nofollow' for s in TS.STATUSES), 'hub-wide noindex covers every status')
ok(not any(TS.sitemap_eligible(s) for s in TS.STATUSES), 'hub-wide noindex: no topic is sitemap-eligible tonight')
ok(not TS.rendered('hold') and all(TS.rendered(s) for s in ('hidden', 'eligible', 'active', 'quiet', 'archived')), 'only hold is never rendered')
ok(TS.doorway_status(topic(), NOW) == 302 and TS.doorway_status(topic('eligible'), NOW) == 302, 'doorway: 302 while hidden or eligible')
ok(TS.doorway_status(topic('active', activatedAt=TS.iso(now - timedelta(days=59))), NOW) == 302, 'doorway: 302 at 59 days active')
ok(TS.doorway_status(topic('active', activatedAt=TS.iso(now - timedelta(days=60))), NOW) == 301, 'doorway: 301 after 60 days active')
ok(TS.doorway_status(topic('quiet', activatedAt=TS.iso(now - timedelta(days=200))), NOW) == 302, 'doorway: quiet falls back to 302')
ok(TS.doorway_status(topic('archived', activatedAt=TS.iso(now - timedelta(days=200))), NOW) == 302, 'doorway: archived falls back to 302')
try:
    TS.parse_ts('2026-11-04T04:00:00'); ok(False, 'naive timestamps are refused')
except ValueError:
    ok(True, 'naive timestamps are refused')

# ---- seed + schema ----
seed = json.load(open(os.path.join(ROOT, 'topics', 'seed_wave1.json')))
sch = json.load(open(os.path.join(ROOT, 'topics', 'schema.json')))
ok(not topics_seed.check(seed), 'seed passes schema, slug, reserved and seed invariants (%s)' % topics_seed.check(seed)[:2])
ok(seed['source']['md5'] == '0954c611f47ddbd3417b1557e94fd489' and seed['source']['rows'] == 52, 'seed built from topics_wave1.csv md5 0954c611...')
ok(topics_seed.summary(seed) == {'hidden': 51, 'hold': 1}, 'seed: 51 hidden + 1 hold')
by = {t['slug']: t for t in seed['topics']}
ok(by['grief']['status'] == 'hold' and by['grief']['stewardOnly'] is True, 'grief is HOLD')
ok(by['air-travel']['status'] == 'hidden' and by['cash-and-atms']['status'] == 'hidden', 'air-travel and cash-and-atms are hidden')
ok(set(sch['required']) == {'slug', 'title', 'description', 'status', 'createdAt', 'activatedAt', 'posts14d', 'distinctPosters14d', 'posts30d',
                             'lastCountedPostAt', 'doorwayDomains', 'stewardOnly'} and sch['properties']['status']['enum'] == list(TS.STATUSES),
   'schema: the briefed fields and statuses')
ok(list(TS.STATUSES) == ['hidden', 'eligible', 'active', 'quiet', 'archived', 'hold'], 'statuses include eligible')
ok(not topic_schema.validate(dict(by['dogs'], **APPR), sch) and not topic_schema.validate(dict(by['dogs'], approvedWave=None, approvedBy=None, approvedAt=None), sch),
   'schema: optional approval record (approvedWave, approvedBy, approvedAt), null allowed')
ok(topic_schema.validate(dict(by['dogs'], approvedWave=0), sch) and topic_schema.validate(dict(by['dogs'], approvedWave='1'), sch)
   and topic_schema.validate(dict(by['dogs'], approvedBy=''), sch) and topic_schema.validate(dict(by['dogs'], approvedAt='later'), sch),
   'schema rejects a bad approval record')
ok(not any(k in t for t in seed['topics'] for k in TS.APPROVAL_FIELDS), 'seed rows carry no approval record')
bad = json.loads(json.dumps(seed)); bad['topics'][0].update(APPR)
ok(topics_seed.check(bad), 'seed check refuses a seed row with an approval record')
aw = json.load(open(os.path.join(ROOT, 'topics', 'approved_waves.json')))
aws = json.load(open(os.path.join(ROOT, 'topics', 'approved_waves.schema.json')))
ok(aw['approvedWaves'] == [] and not topic_schema.validate(aw, aws), 'approved_waves.json: valid and empty tonight (no wave approved)')
ok(topic_schema.validate({'approvedWaves': ['1']}, aws) and topic_schema.validate({'approvedWaves': [1, 1]}, aws) and topic_schema.validate({}, aws),
   'approved_waves schema rejects non-integer, duplicate or missing waves')
ok(not any(TS.approved(dict(t, **APPR), aw['approvedWaves'], NOW) for t in seed['topics']), 'tonight no seed topic could pass the approval gate')
ok(topic_schema.validate('dogs\n', {'type': 'string', 'pattern': '^[a-z]+$'}) and not topic_schema.validate('dogs', {'type': 'string', 'pattern': '^[a-z]+$'}),
   'schema pattern: $ means end of string (ECMA), so a trailing newline is refused')
ok(topic_schema.validate(dict(by['dogs'], slug='dogs\n'), sch) and topic_schema.validate(dict(by['dogs'], createdAt='2026-11-03T07:00:00Z\n'), sch),
   'schema refuses a slug or date-time with a trailing newline')
ok(topic_schema.validate(dict(by['dogs'], status='live'), sch) and topic_schema.validate(dict(by['dogs'], posts14d=-1), sch)
   and topic_schema.validate(dict(by['dogs'], extra=1), sch) and topic_schema.validate(dict(by['dogs'], createdAt='yesterday'), sch),
   'schema validator rejects bad status, negative counts, unknown fields, bad dates')
bad = json.loads(json.dumps(seed)); bad['topics'][0]['posts14d'] = 3
ok(topics_seed.check(bad), 'seed check refuses non-zero starting stats')
bad = json.loads(json.dumps(seed)); bad['topics'][0]['slug'] = 'login'
ok(topics_seed.check(bad), 'seed check refuses a reserved slug')
bad = json.loads(json.dumps(seed)); by2 = {t['slug']: t for t in bad['topics']}; by2['grief']['status'] = 'hidden'
ok(topics_seed.check(bad), 'seed check refuses grief out of HOLD')
txt = json.dumps(seed).lower()
ok(not re.search(r'jebb|\bdenver,?\s*(?:co|colorado)\s+802\d\d|\d+\s+\w[\w. ]*\b(?:st|street|ave|avenue|blvd)\b[^\n]{0,60}denver|\b310[-. ]|peekai|vokadots|dmca-1084331|[\u2013\u2014]', txt), 'seed: no private names, contacts or dashes')

# ---- wave 3 (Wednesday 2026-11-18): extra seed, profiles, forks manifest; slugs unique vs wave 1 and 2 ----
w3 = json.load(open(topics_seed.WAVE3_SEED))
ok(not topics_seed.check_wave3(w3), 'wave-3 seed passes its check: %s' % topics_seed.check_wave3(w3)[:2])
ok(w3.get('collection') == 'topics' and w3.get('wave') == 3 and w3.get('source', {}).get('rows') == 5, 'wave-3 seed is collection topics, wave 3, 5 rows')
ok([t['slug'] for t in w3['topics']] == list(topics_seed.WAVE3_SLUGS), 'wave-3 slugs: international-writers, watches, pets, camping, volleyball')
DESC3 = {
    'international-writers': 'Writers worldwide: work, craft, translation, and the practice of writing across languages and countries.',
    'watches': 'Wristwatches and pocket watches: movements, history, care, and the pieces people actually wear.',
    'pets': 'Dogs, cats, and other home pets: daily care, training, gear, and stories. No medical advice, no ESA letters, and no lost-pet personal info.',
    'camping': 'Camping trips and camp life: sites, gear, camp cooking, and nights outside, from car camping to the backcountry.',
    'volleyball': "Indoor volleyball, college men's and women's play, and professional play in Europe, Russia and Asia.",
}
ok(all(t['status'] == 'hidden' and t['stewardOnly'] is False and t['legalProfile'] == 'standard-18' and t['doorwayDomains'] == []
       and t['createdAt'] == topics_seed.WAVE3_CREATED and t['activatedAt'] is None and t['lastCountedPostAt'] is None
       and t['posts14d'] == t['distinctPosters14d'] == t['posts30d'] == 0 and t['title']
       and t['description'] == DESC3[t['slug']] and not any(k in t for k in TS.APPROVAL_FIELDS)
       and 'govNonAffiliation' not in t and 'approvalPrereq' not in t for t in w3['topics']),
   'wave-3 rows: hidden, standard-18, empty doorways, zero stats, no approval, agreed descriptions')
ok('swap' not in DESC3['international-writers'].lower(), 'international-writers description has no swap copy (the fork is only in the manifest)')
w1slugs = {t['slug'] for t in seed['topics']}
w2slugs = ({t['slug'] for t in json.load(open(topics_seed.AGENCY_SEED))['topics']}
           | {t['slug'] for t in json.load(open(topics_seed.RELEASED_SEED))['topics']})
w3slugs = [t['slug'] for t in w3['topics']]
ok(len(w3slugs) == len(set(w3slugs)) == 5 and not (set(w3slugs) & w1slugs) and not (set(w3slugs) & w2slugs),
   'wave-3 slugs are unique against wave 1 and wave 2')
ok('dogs' not in w3slugs and 'cute-animals' not in w3slugs and 'dogs' in w1slugs and 'cute-animals' in w1slugs,
   'wave 3 does not alias /t/dogs/ or /t/cute-animals/')
prof3 = json.load(open(topics_seed.PROFILES3))
ok(prof3.get('legalProfile') == {s: 'standard-18' for s in w3slugs} and not prof3.get('hold'),
   'wave3_profiles.json: the five slugs are standard-18, no HOLD')
ok(not re.search(r'jebb|denver|\b310[-. ]|peekai|vokadots|dmca-1|[\u2013\u2014]', json.dumps(w3, ensure_ascii=False).lower()),
   'wave-3 seed: no private names, contacts or dashes')
forks = json.load(open(topics_seed.FORKS))
ok(not topics_seed.check_forks(forks), 'forks manifest passes: %s' % topics_seed.check_forks(forks)[:2])
ok(forks.get('forks') == [{'topic': 'international-writers', 'kind': 'project-swap', 'optIn': True, 'files': 'none',
                           'owner': 'Vesta', 'goBy': 'Jebb', 'go': '2026-11-17', 'ui': False}],
   'international-writers project-swap is opt-in, files none, owner Vesta, Jebb go 2026-11-17, no swap UI')
b = json.loads(json.dumps(w3)); b['topics'][0]['slug'] = 'dogs'
ok(topics_seed.check_wave3(b), 'wave-3 check refuses aliasing /t/dogs/')
b = json.loads(json.dumps(w3)); b['topics'][0]['slug'] = 'books'
ok(topics_seed.check_wave3(b), 'wave-3 check refuses a wave-1 slug')
b = json.loads(json.dumps(w3)); b['topics'][0]['slug'] = 'prayer'
ok(topics_seed.check_wave3(b), 'wave-3 check refuses a wave-2 slug')
b = json.loads(json.dumps(w3)); b['topics'][2]['doorwayDomains'] = ['petschat.com']
ok(topics_seed.check_wave3(b), 'wave-3 check refuses a doorway')
b = json.loads(json.dumps(w3)); b['topics'][0]['legalProfile'] = 'sensitive-18'
ok(any('standard-18' in x for x in topics_seed.check_wave3(b)), 'wave-3 check refuses a non-standard profile')
b = json.loads(json.dumps(w3)); b['topics'][0].update(APPR)
ok(topics_seed.check_wave3(b), 'wave-3 check refuses an approval record')
b = json.loads(json.dumps(w3)); b['topics'][0]['title'] = 'A \u2014 B'
ok(topics_seed.check_wave3(b), 'wave-3 check refuses a dash')
b = json.loads(json.dumps(w3)); b['topics'][0]['posts14d'] = 1
ok(topics_seed.check_wave3(b), 'wave-3 check refuses non-zero stats')
bf = json.loads(json.dumps(forks)); bf['forks'][0]['ui'] = True
ok(topics_seed.check_forks(bf), 'forks check refuses a swap UI')
bf = json.loads(json.dumps(forks)); bf['forks'][0]['files'] = ['swap.js']
ok(topics_seed.check_forks(bf), 'forks check refuses files other than none')
bf = json.loads(json.dumps(forks)); bf['forks'][0]['topic'] = 'dogs'
ok(topics_seed.check_forks(bf), 'forks check refuses an alias of /t/dogs/')

# ---- wave 4 (Tier 1, owner go 2026-12-04 6:53 AM MT): 20 hidden topics + 4 doorways onto earlier topics ----
w4 = json.load(open(topics_seed.WAVE4_SEED))
dseed = topics_seed.doorway_seed()
ok(not topics_seed.check_wave4(w4), 'wave-4 seed passes its check: %s' % topics_seed.check_wave4(w4)[:2])
ok(w4.get('collection') == 'topics' and w4.get('wave') == 4 and w4.get('source', {}).get('rows') == 20 == len(w4['topics']), 'wave-4 seed: collection topics, wave 4, 20 rows')
ok(all(t['status'] == 'hidden' and t['stewardOnly'] is False and t['legalProfile'] == 'standard-18' and len(t['doorwayDomains']) == 1
       and t['createdAt'] == topics_seed.WAVE4_CREATED and t['activatedAt'] is None and t['lastCountedPostAt'] is None
       and t['posts14d'] == t['distinctPosters14d'] == t['posts30d'] == 0 and not any(k in t for k in TS.APPROVAL_FIELDS)
       and 'govNonAffiliation' not in t and 'approvalPrereq' not in t for t in w4['topics']),
   'wave-4 rows: hidden, standard-18, one doorway, zero stats, no approval, no gov flag or prereq')
ok(w4['existingTopicDoorways'] == [{'domain': '310chat.com', 'topic': 'los-angeles'}, {'domain': '408chat.com', 'topic': 'silicon-valley'},
                                   {'domain': 'carnavalchat.com', 'topic': 'carnival-celebrations'}, {'domain': 'praychat.com', 'topic': 'prayer'}],
   'wave 4 adds 310chat and 408chat to wave-1 topics and points at the released carnival and prayer rows')
_by1 = {t['slug']: t for t in seed['topics']}
ok(_by1['los-angeles']['doorwayDomains'] == ['213chat.com'] and _by1['silicon-valley']['doorwayDomains'] == ['650chat.com'],
   'seed_wave1.json itself is unchanged (still matches its CSV)')
_alls = {t['slug']: t for t in topics_seed.all_topics_seed()['topics']}
ok(_alls['los-angeles']['doorwayDomains'] == ['213chat.com', '310chat.com'] and _alls['silicon-valley']['doorwayDomains'] == ['650chat.com', '408chat.com'],
   'all_topics_seed appends the Tier 1 doorways to the wave-1 rows')
ok(_alls['carnival-celebrations'].get('approvalPrereq') == 'trademark-check', 'carnival-celebrations keeps its trademark-check gate')
ok(sorted(t['slug'] for t in dseed['topics'] if t['slug'] not in w1slugs and t['slug'] not in {x['slug'] for x in w4['topics']}) == ['carnival-celebrations', 'prayer'],
   'doorway_seed adds only the two released topics wave 4 points at')
ok(not ({t['slug'] for t in w4['topics']} & (w1slugs | w2slugs | set(w3slugs))), 'wave-4 slugs are unique against waves 1 to 3')
ok('denver' not in {t['slug'] for t in w4['topics']} and 'colorado' in {t['slug'] for t in w4['topics']}, '303chat reaches colorado (the hub never prints the registered-agent city)')
ok(not re.search(r'jebb|den' + r'ver|\b310[-. ]|peekai|vokadots|dmca-1|[\u2013\u2014]', json.dumps(w4, ensure_ascii=False).lower()), 'wave-4 seed: no private names, contacts or dashes')
ok(json.load(open(topics_seed.PROFILES4)).get('legalProfile') == {t['slug']: 'standard-18' for t in w4['topics']}, 'wave4_profiles.json: the 20 slugs, standard-18')
for why, mut in (('a wave-1 slug', lambda b: b['topics'][0].update(slug='books')), ('a released slug', lambda b: b['topics'][0].update(slug='prayer')),
                 ('two doorways', lambda b: b['topics'][0].update(doorwayDomains=['202chat.com', 'x2chat.com'])),
                 ('a doorway already taken', lambda b: b['topics'][0].update(doorwayDomains=['213chat.com'])),
                 ('an approval record', lambda b: b['topics'][0].update(APPR)), ('a dash', lambda b: b['topics'][0].update(title='A \u2014 B')),
                 ('a sensitive profile', lambda b: b['topics'][0].update(legalProfile='sensitive-18')),
                 ('a doorway onto a wave-3 topic', lambda b: b['existingTopicDoorways'].append({'domain': 'watcheschat.com', 'topic': 'watches'})),
                 ('a doorway onto HOLD grief', lambda b: b['existingTopicDoorways'].append({'domain': 'mourn2chat.com', 'topic': 'grief'})),
                 ('a released topic with another doorway', lambda b: b['existingTopicDoorways'].append({'domain': 'pray2chat.com', 'topic': 'prayer'})),
                 ('an existing doorway re-added', lambda b: b['existingTopicDoorways'].append({'domain': '213chat.com', 'topic': 'los-angeles'}))):
    b = json.loads(json.dumps(w4)); mut(b)
    ok(topics_seed.check_wave4(b), 'wave-4 check refuses %s' % why)

def run(args, env=None):
    e = dict(os.environ); e.pop(topics_seed.APPLY_ENV, None); e.update(env or {})
    return subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'topics_seed.py')] + args, capture_output=True, text=True, env=e)
r = run(['--check'])
ok(r.returncode == 0 and 'wave-3 seed OK' in r.stdout and 'wave-4 Tier 1 seed OK' in r.stdout and 'forks manifest OK' in r.stdout,
   'topics_seed.py --check validates the wave-3 and wave-4 seeds and the forks manifest')
r = run([])
ok(r.returncode == 0 and 'DRY RUN' in r.stdout and 'nothing written' in r.stdout, 'topics_seed.py defaults to a dry run')
r = run(['--apply'])
ok(r.returncode == 3 and 'REFUSED' in r.stderr, '--apply refused without SUBX_TOPICS_APPLY_GO')
r = run(['--apply'], {topics_seed.APPLY_ENV: '1'})
ok(r.returncode == 4 and 'Nothing written' in r.stderr, '--apply still writes nothing with the variable set (no writer in this PR)')
code = ''.join(open(os.path.join(ROOT, 'tools', f)).read() for f in ('topics_seed.py', 'topic_status.py', 'topic_domains.py', 'topic_slug.py'))
ok(not re.search(r'firebase_admin|google\.cloud|firestore\.client|requests\.|urllib\.request|http\.client', code), 'topic tools import no Firestore / network client')

# ---- hybrid domain config ----
cfg = json.load(open(os.path.join(ROOT, 'topics', 'domains.json')))
dseed = topics_seed.doorway_seed()
ok(not topic_domains.check(cfg, dseed), 'domains.json valid against doorway_seed, rooms and schema (%s)' % topic_domains.check(cfg, dseed)[:2])
ok(topic_domains.check(cfg, seed), 'domains.json is wider than wave 1 alone (the wave-4 Tier 1 doorways need doorway_seed)')
modes = {x['domain']: x['mode'] for x in cfg['domains']}
rooms = topic_domains.room_domains()
ok(all(modes[d] == 'room' for d in modes if d in rooms), 'every domain a live room serves stays mode room')
ok(modes['mournchat.com'] == 'parked', 'the HOLD topic doorway (mournchat.com) is parked')
ok(sum(1 for m in modes.values() if m == 'doorway') == 51 and sum(1 for m in modes.values() if m == 'room') == 18
   and sum(1 for m in modes.values() if m == 'parked') == 1, '51 doorways (27 wave 1 + 24 Tier 1), 18 rooms, 1 parked')
lines = topic_domains.redirects(NOW, cfg, dseed)
ok('https://310chat.com/*  https://subx.it/t/los-angeles/?via=310chat.com  302' in lines
   and 'https://303chat.com/*  https://subx.it/t/colorado/?via=303chat.com  302' in lines
   and 'https://praychat.com/*  https://subx.it/t/prayer/?via=praychat.com  302' in lines, 'redirect plan covers the Tier 1 doorways (302 while hidden)')
ok('https://213chat.com/*  https://subx.it/t/los-angeles/?via=213chat.com  302' in lines and not any(l.endswith(' 301') for l in lines), 'redirect plan: 302 for every doorway tonight')
bad = json.loads(json.dumps(cfg)); [x.update(mode='doorway') for x in bad['domains'] if x['domain'] == 'gpchat.com']
ok(any('live room' in e for e in topic_domains.check(bad, dseed)), 'turning a live room into a doorway is refused')
ok(topic_domains.validate_fields({'mode': 'doorway'}, 'x') and topic_domains.validate_fields({'mode': 'banana'}, 'x')
   and topic_domains.validate_fields({'mode': 'doorway', 'topic': 'dogs', 'doorway': {'status': 301}}, 'x')
   and not topic_domains.validate_fields({'name': 'Room', 'shell': {}}, 'x'), 'site.json hybrid fields: optional, validated, status never stored')
ok(not os.path.exists(os.path.join(ROOT, 'hub', 'site', '_redirects')) and '"redirects"' not in open(os.path.join(ROOT, 'hub', 'firebase.json')).read(),
   'no live redirect files or hosting redirects')

# ---- activity copy matches the quiet rule (Key 2 follow-up) ----
QUIET = 'A topic with fewer than 3 counted posts in 30 days goes quiet: it stays open, leaves search, and returns once it clears the bar again.'
REST = 'One that goes 90 days without a counted post rests: it stays readable, and it goes back into search only after a fresh approval.'
for f in ('about.html', os.path.join('t', 'index.html')):
    h = open(os.path.join(ROOT, 'hub', 'site', f), encoding='utf-8').read()
    ok(QUIET in h and 'rests: it stays readable, leaves search' not in h and REST in h and 'reopens on its own' not in h,
       'copy (%s): quiet leaves search; rested topics return to search only after a fresh approval' % f)
GATE = 'until real conversation is happening (20 or more posts from at least 5 different people, all within 14 days) and it is approved for listing.'
for f in ('about.html', os.path.join('t', 'index.html')):
    h = open(os.path.join(ROOT, 'hub', 'site', f), encoding='utf-8').read()
    ok(GATE in h and 'until real conversation is happening: 20 or more' not in h, 'copy (%s): search needs the activity bar and approval for listing' % f)
tt = open(os.path.join(ROOT, 'hub', 'src', 'topic-template.html'), encoding='utf-8').read()
ok('It can show up in search once 20 or more posts' in tt and 'It shows up in search once' not in tt, 'copy (topic template): meeting the bar no longer promises search (approval gate)')
ok('It is out of search for now and can come back once it is approved for listing again.' in tt and 'once people are posting again' not in tt and 'reopens on its own' not in tt,
   'copy (topic template): a resting topic comes back only once approved for listing again')
ok(not any('reopens on its own' in open(os.path.join(dp, fn), encoding='utf-8', errors='replace').read()
           for base in ('hub', 'topics') for dp, _, fns in os.walk(os.path.join(ROOT, base)) for fn in fns if fn.endswith(('.html', '.md', '.json'))),
   'copy: no "reopens on its own" left in hub/ or topics/')
ok(not re.search(r'stays (indexed|in search|listed)', open(os.path.join(ROOT, 'hub', 'src', 'templates', 'topics.html'), encoding='utf-8').read() + tt),
   'copy: nothing says a quiet topic stays in search')

print('\n%d failure(s)' % len(fails))
sys.exit(1 if fails else 0)
