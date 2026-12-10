#!/usr/bin/env python3
"""Seed the Firestore room allowlist config/allowedSites/sites/{siteId}. DRY RUN BY DEFAULT.

  python3 tools/seed_allowed_sites.py                      dry run: print the exact docs, touch nothing
  python3 tools/seed_allowed_sites.py --json FILE          dry run, and also write the plan to FILE (outside the repo)
  python3 tools/seed_allowed_sites.py --print-docs         print only the docs as JSON (used by rules/tests/seed_allowed.mjs)
  python3 tools/seed_allowed_sites.py --apply --project subx-skins
                                                           OWNER ONLY: write the docs with the Admin SDK

The rules (rules/firestore.rules.proposed, the hub-signin pair and rules/storage.rules.proposed) read
config/allowedSites/sites/{siteId} and fail closed, so every live and staged siteId must exist BEFORE the
rules are published. See rules/ALLOWED_SITES.md for the order.

Docs (one per accepted siteId string):
  canonical: {siteId, allowed: true, canonical: <siteId>, room: <rooms.json room>, source: 'rooms.json', updatedAt}
  alias:     {siteId, allowed: true, canonical: <target>, aliasOf: <target>, source: 'alias', updatedAt}
  parent config/allowedSites: {kind: 'allowedSites', version: 1, siteIdCount, sourceSha, updatedAt}

Every rooms.json siteId is seeded (ready, blocked, paused and preview rooms alike) plus the short aliases that
live posts carry. The hub id 'subx' is never seeded: the hub holds accounts, never posts.

TOPIC ROOMS (--topics, 2026-12-10): the Topic-Driven Rooms on the hub post as siteId t-<slug>. Their docs are derived
from hub/src/config.json topics.openSlugs (validated by tools/brand_render.py: rendered seed topic, open status, 18+ only,
distinct, at most topics.openCap), so adding a topic room is one slug in openSlugs:
  python3 tools/seed_allowed_sites.py --topics                     dry run: print the exact t-<slug> docs
  python3 tools/seed_allowed_sites.py --topics --print-docs        docs only (rules/tests/seed_allowed.mjs topic mode)
  python3 tools/seed_allowed_sites.py --topics --apply --project subx-skins
                                                                   OWNER ONLY: add-only sync, prints the diff
  topic doc: {siteId: 't-<slug>', allowed: true, canonical: 't-<slug>', topic: <slug>, source: 'topics.openSlugs', updatedAt}
Topic sync is ADD-ONLY: it writes missing or changed t- docs, never deletes anything (closing a room in openSlugs
leaves its doc; the owner removes it by hand if wanted) and never touches room or alias docs or their count.

--apply rules: needs --project subx-skins spelled out and GOOGLE_APPLICATION_CREDENTIALS pointing at an existing
file. It first scans the distinct siteId values on live posts and stops if any is not in the plan (pass
--skip-post-scan only with an owner go). It is idempotent: a doc that already matches is left alone, nothing
is ever deleted, and a second run writes nothing.
"""
import argparse, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOMS = os.path.join(ROOT, 'rooms.json')
PROJECT = 'subx-skins'
COLLECTION = 'config/allowedSites/sites'
PARENT = 'config/allowedSites'
# Short siteId forms that live posts carry (they were in the hardcoded factorySite() list). alias -> canonical siteId.
ALIASES = {'airlines': 'airlineschat', 'ama': 'amachat', 'atm': 'atmchat', 'btbw': 'behindtheblackwall'}
NEVER = {'subx'}
TOPIC_PREFIX = 't-'
TOPIC_SID_RE = re.compile(r't-[a-z0-9]+(?:-[a-z0-9]+)*')  # the rules check the same shape (size <= 50)
TOPIC_SOURCE = 'topics.openSlugs'
HUB_SRC = os.path.join(ROOT, 'hub', 'src')
SID_RE = re.compile(r'[a-z0-9]{1,64}')
CHANGE_KEYS = ('siteId', 'allowed', 'canonical', 'aliasOf', 'room', 'source', 'topic')


class SeedError(Exception):
    pass


def build_docs(rooms_cfg=None, aliases=None):
    """Return the ordered list of docs. Raises SeedError on any bad input; never returns a partial list."""
    if rooms_cfg is None:
        if not os.path.isfile(ROOMS):
            raise SeedError('rooms.json not found at %s' % ROOMS)
        rooms_cfg = json.load(open(ROOMS, encoding='utf-8'))
    aliases = ALIASES if aliases is None else aliases
    rooms = rooms_cfg.get('rooms') if isinstance(rooms_cfg, dict) else None
    if not isinstance(rooms, list) or not rooms:
        raise SeedError('rooms.json has no rooms list')
    docs, seen = [], {}
    for r in rooms:
        sid, room = (r or {}).get('siteId'), (r or {}).get('room')
        if not isinstance(sid, str) or not SID_RE.fullmatch(sid):
            raise SeedError('rooms.json room %r has a bad siteId %r' % (room, sid))
        if sid in NEVER:
            raise SeedError('siteId %r may never be seeded (hub id, not a posting room)' % sid)
        if sid in seen:
            raise SeedError('siteId %r is listed twice (rooms %r and %r)' % (sid, seen[sid], room))
        seen[sid] = room
        docs.append({'siteId': sid, 'allowed': True, 'canonical': sid, 'room': room, 'source': 'rooms.json'})
    for a in sorted(aliases):
        tgt = aliases[a]
        if not isinstance(a, str) or not SID_RE.fullmatch(a):
            raise SeedError('alias %r is not a valid siteId' % (a,))
        if a in NEVER:
            raise SeedError('alias %r may never be seeded' % a)
        if a in seen:
            raise SeedError('alias %r collides with a rooms.json siteId' % a)
        if tgt not in seen:
            raise SeedError('alias %r points at %r, which is not a rooms.json siteId' % (a, tgt))
        docs.append({'siteId': a, 'allowed': True, 'canonical': tgt, 'aliasOf': tgt, 'source': 'alias'})
    return docs


def build_topic_docs(src=None, brand=None, open_slugs=None):
    """t-<slug> docs for every slug in topics.openSlugs, in list order. The slugs are validated by the hub renderer
    (the same gate the build uses), so a slug the site would refuse can never be allowlisted."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import brand_render as BR
    try:
        r = BR.Renderer(src or HUB_SRC, brand or os.path.join(ROOT, 'brand', 'brand.json'), os.path.join(ROOT, 'work', 'seed-topics-unused'))
        if open_slugs is not None:
            r.cfg['topics']['openSlugs'] = open_slugs
        slugs = [t['slug'] for t in r.open_topics()]
    except BR.RenderError as e:
        raise SeedError('topics.openSlugs is invalid: %s' % e)
    docs = []
    for slug in slugs:
        sid = TOPIC_PREFIX + slug
        if not TOPIC_SID_RE.fullmatch(sid) or len(sid) > 50:
            raise SeedError('topic siteId %r is not a valid t-<slug> id' % sid)
        if sid in NEVER:
            raise SeedError('siteId %r may never be seeded' % sid)
        docs.append({'siteId': sid, 'allowed': True, 'canonical': sid, 'topic': slug, 'source': TOPIC_SOURCE})
    return docs


def topic_plan(docs):
    p = {'project': PROJECT, 'collection': COLLECTION, 'mode': 'topics (add-only)', 'siteIdCount': len(docs), 'docs': docs}
    sha = source_sha()
    if sha:
        p['sourceSha'] = sha
    return p


def apply_topics(docs):  # pragma: no cover (live Admin SDK path; owner only)
    """Add-only: write missing or changed t- docs, print the diff, never delete, never touch other docs."""
    from google.cloud import firestore
    db = firestore.Client(project=PROJECT)
    col = db.collection(COLLECTION)
    existing = {}
    for d in docs:
        snap = col.document(d['siteId']).get()
        existing[d['siteId']] = snap.to_dict() if snap.exists else None
    todo = diff_docs(docs, existing)
    for d in todo:
        print('%s %s' % ('ADD   ' if existing[d['siteId']] is None else 'UPDATE', d['siteId']))
    batch = db.batch()
    for d in todo:
        body = dict(d)
        body['updatedAt'] = firestore.SERVER_TIMESTAMP
        batch.set(col.document(d['siteId']), body)
    if todo:
        batch.set(db.document(PARENT), {'topicCount': len(docs), 'topicsUpdatedAt': firestore.SERVER_TIMESTAMP}, merge=True)
        batch.commit()
    print('apply --topics: %d written, %d already current, 0 deleted' % (len(todo), len(docs) - len(todo)))


def source_sha():
    try:
        return subprocess.run(['git', '-C', ROOT, 'rev-parse', 'HEAD'], capture_output=True, text=True,
                              check=True).stdout.strip() or None
    except Exception:
        return None


def plan(docs):
    p = {'project': PROJECT, 'collection': COLLECTION, 'parent': PARENT, 'siteIdCount': len(docs),
         'canonical': sum(1 for d in docs if d['source'] == 'rooms.json'),
         'aliases': sum(1 for d in docs if d['source'] == 'alias'), 'docs': docs}
    sha = source_sha()
    if sha:
        p['sourceSha'] = sha
    return p


def _inside_repo(path):
    real = os.path.realpath(path)
    return real == ROOT or real.startswith(ROOT + os.sep)


def check_apply_env(args, environ=None):
    """Refuse --apply unless the project and credentials are explicit. Returns the credentials path."""
    environ = os.environ if environ is None else environ
    if args.project != PROJECT:
        raise SeedError('--apply needs --project %s spelled out (got %r)' % (PROJECT, args.project))
    cred = environ.get('GOOGLE_APPLICATION_CREDENTIALS', '')
    if not cred:
        raise SeedError('--apply needs GOOGLE_APPLICATION_CREDENTIALS (Admin SDK service account file); it is not set')
    if not os.path.isfile(cred):
        raise SeedError('GOOGLE_APPLICATION_CREDENTIALS does not point at a file')
    if environ.get('FIRESTORE_EMULATOR_HOST'):
        raise SeedError('FIRESTORE_EMULATOR_HOST is set; unset it for a live --apply (emulators seed via rules/tests)')
    return cred


def diff_docs(docs, existing):
    """existing: {siteId: dict or None}. Returns the docs that need a write (missing or any CHANGE_KEYS differ)."""
    out = []
    for d in docs:
        cur = existing.get(d['siteId'])
        if cur is None or any(cur.get(k) != d.get(k) for k in CHANGE_KEYS):
            out.append(d)
    return out


def apply(docs, p, skip_post_scan=False):  # pragma: no cover (live Admin SDK path; owner only)
    from google.cloud import firestore  # imported here so dry runs need no Google libraries
    db = firestore.Client(project=PROJECT)
    planned = {d['siteId'] for d in docs}
    if not skip_post_scan:
        seen = set()
        for snap in db.collection('posts').select(['siteId']).stream():
            sid = (snap.to_dict() or {}).get('siteId')
            if isinstance(sid, str):
                seen.add(sid)
        extra = sorted(seen - planned)
        print('post scan: %d distinct siteIds on live posts; not in plan: %s' % (len(seen), ', '.join(extra) or 'none'))
        if extra:
            raise SeedError('live posts carry siteIds that are not in the plan: %s. Extend the plan first; '
                            'do not publish the rules.' % ', '.join(extra))
    col = db.collection(COLLECTION)
    existing = {}
    for d in docs:
        s = col.document(d['siteId']).get()
        existing[d['siteId']] = s.to_dict() if s.exists else None
    todo = diff_docs(docs, existing)
    batch, n = db.batch(), 0
    for d in todo:
        body = dict(d)
        body['updatedAt'] = firestore.SERVER_TIMESTAMP
        batch.set(col.document(d['siteId']), body)
        n += 1
    meta = {'kind': 'allowedSites', 'version': 1, 'siteIdCount': len(docs)}
    if p.get('sourceSha'):
        meta['sourceSha'] = p['sourceSha']
    cur = db.document(PARENT).get()
    curd = cur.to_dict() if cur.exists else {}
    if any(curd.get(k) != v for k, v in meta.items()):
        meta['updatedAt'] = firestore.SERVER_TIMESTAMP
        batch.set(db.document(PARENT), meta, merge=True)
        n += 1
    if n:
        batch.commit()
    print('apply: %d site docs written, %d already current, parent %s' % (
        len(todo), len(docs) - len(todo), 'written' if n > len(todo) else 'current'))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--apply', action='store_true', help='OWNER ONLY: write to Firestore with the Admin SDK')
    ap.add_argument('--dry-run', action='store_true', help='the default; accepted for clarity')
    ap.add_argument('--project', help='must be %s for --apply' % PROJECT)
    ap.add_argument('--json', help='also write the plan to this file (dry run; must be outside the repo)')
    ap.add_argument('--print-docs', action='store_true', help='print only the docs list as JSON')
    ap.add_argument('--skip-post-scan', action='store_true', help='--apply without the live posts siteId scan')
    ap.add_argument('--topics', action='store_true', help='topic rooms mode: t-<slug> docs from hub/src/config.json topics.openSlugs (add-only)')
    a = ap.parse_args(argv)
    try:
        if a.apply and a.dry_run:
            raise SeedError('--apply and --dry-run together make no sense; pick one')
        if a.apply and (a.print_docs or a.json):
            raise SeedError('--apply cannot be combined with --print-docs or --json')
        if a.topics:
            docs = build_topic_docs()
            p = topic_plan(docs)
            if a.print_docs:
                print(json.dumps(docs, indent=2, sort_keys=True))
                return 0
            if not a.apply:
                print(json.dumps(p, indent=2, sort_keys=True))
                if a.json:
                    if _inside_repo(a.json):
                        raise SeedError('--json must point outside the repo')
                    with open(a.json, 'w', encoding='utf-8') as f:
                        f.write(json.dumps(p, indent=2, sort_keys=True) + '\n')
                print('DRY RUN (--topics, add-only): %d t-<slug> docs for %s/{siteId}. Nothing was written.' % (
                    len(docs), COLLECTION), file=sys.stderr)
                return 0
            check_apply_env(a)
            apply_topics(docs)
            return 0
        docs = build_docs()
        p = plan(docs)
        if a.print_docs:
            print(json.dumps(docs, indent=2, sort_keys=True))
            return 0
        if not a.apply:
            print(json.dumps(p, indent=2, sort_keys=True))
            if a.json:
                if _inside_repo(a.json):
                    raise SeedError('--json must point outside the repo')
                with open(a.json, 'w', encoding='utf-8') as f:
                    f.write(json.dumps(p, indent=2, sort_keys=True) + '\n')
            print('DRY RUN: %d docs (%d canonical, %d aliases) for %s/{siteId}. Nothing was written.' % (
                p['siteIdCount'], p['canonical'], p['aliases'], COLLECTION), file=sys.stderr)
            return 0
        check_apply_env(a)
        apply(docs, p, skip_post_scan=a.skip_post_scan)
        return 0
    except SeedError as e:
        print('ERROR: %s' % e, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
