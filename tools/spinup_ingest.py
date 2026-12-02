#!/usr/bin/env python3
"""Spin-up ingest: read the owner's incoming domain list (CSV or JSON), validate it, print a normalized plan. READ-ONLY.

  python3 tools/spinup_ingest.py --from FILE [--exclusions FILE] [--batch-size N] [--json OUT] [--summary]
  python3 tools/spinup_ingest.py --from FILE --write-rooms --owner-go REF   (append validated rooms to rooms.json; local only)

FILE is JSON (spinup/incoming.schema.json) or CSV with the same column names (header row; empty cell = key absent;
booleans spelled true or false; the four theme colors are the columns accentLight accentDark accentFill accentOn).
A "room" row needs: domain, mode, name, tagline, theme, and an explicit accountsOpen (true or false, never defaulted).
room and siteId default to the domain's first label; a label with a hyphen needs them spelled out (no hyphens in siteIds).
doorway and parked rows are checked by tools/spinup_render.py resolve() itself (one rule set, no second doorway path).

Refused (exit 2, no plan written): a domain that is not plain lowercase ASCII, duplicate domain / room / siteId inside the
list, a collision with rooms.json, hub/src/rooms.json or the seeded allowlist aliases, the siteId "subx", reserved or
platform words, a name or tagline with private strings or dashes, a 64-hex string anywhere in the file, accent colors that
miss WCAG AA (4.5:1), and any name on the off-repo --exclusions list. A domain already in topics/domains.json as a doorway
or parked name is allowed for mode room but is listed as a warning (it is a promotion; rebuild topics/domains.json in the data PR).

Defaults for a room row (the later data PR may change them, this tool never does): status blocked (stamp.py refuses a
blocked room until a human flips it after the owner gates), preview true (noindex), minAge 18, stories off,
redditCrosspost false, pixel false, Light default (no dark-default key is ever written). Nothing here is added to
Featured Today; featCard is only recorded as featuredReady.

Writes nothing unless --json OUT (outside the repo, or a real non-symlink spinup/out/) or --write-rooms is given.
--write-rooms needs --owner-go REF (the card or message id of the owner's go), refuses when CI is set, only APPENDS new
entries to rooms.json (no existing entry is edited) and re-validates the file after writing. It never touches hub/, DNS,
GitHub, Firebase or any room repo. The first merge of this tool does not run it anywhere.
"""
import argparse, csv, hashlib, io, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import spinup_render as SR  # noqa: E402
import topic_slug  # noqa: E402

SCHEMA = os.path.join(ROOT, 'spinup', 'incoming.schema.json')
ROOMS = os.path.join(ROOT, 'rooms.json')
HUB_ROOMS = os.path.join(ROOT, 'hub', 'src', 'rooms.json')
TOPIC_DOMAINS = os.path.join(ROOT, 'topics', 'domains.json')
PLAN_SCHEMA = 'subx-spinup-plan/1'
MAX_BYTES = 1_000_000
# siteIds that may never be a new room: the hub itself. LEGACY_ALIASES mirrors the four rooms whose Firestore siteId
# differs from the room slug (tools/seed_allowed_sites.py ALIASES once the allowlist PR lands); keep them in sync.
NEVER_SITE_IDS = {'subx'}
LEGACY_ALIASES = {'airlines', 'ama', 'atm', 'btbw'}
ROOM_RE = re.compile(r'[a-z0-9]{3,40}')
DASHES = ('\u2014', '\u2013')
CSV_COLUMNS = ('domain', 'mode', 'room', 'siteId', 'accountsOpen', 'name', 'tagline', 'preview', 'minAge', 'topic',
               'cluster', 'order', 'accentLight', 'accentDark', 'accentFill', 'accentOn')
THEME_KEYS = ('accentLight', 'accentDark', 'accentFill', 'accentOn')
CSV_BOOL = ('accountsOpen', 'preview')
CSV_INT = ('minAge', 'order')


# ---------------------------------------------------------------- tiny JSON-schema subset validator (stdlib only)
SUPPORTED = {'$schema', '$id', '$ref', '$defs', 'title', 'description', 'type', 'enum', 'pattern', 'minLength', 'maxLength',
             'minimum', 'maximum', 'required', 'properties', 'additionalProperties', 'items', 'minItems', 'maxItems'}


def schema_keywords(node, path='#'):
    """Every keyword used by the schema that the validator does not implement (a guard so the file cannot drift)."""
    bad = []
    if isinstance(node, dict):
        props_like = path.endswith('/properties') or path.endswith('/$defs')
        for k, v in node.items():
            if not props_like and k not in SUPPORTED and k != 'const':
                bad.append('%s/%s' % (path, k))
            if isinstance(v, (dict, list)):
                bad += schema_keywords(v, '%s/%s' % (path, k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            bad += schema_keywords(v, '%s/%d' % (path, i))
    return bad


def _is(t, v):
    if t == 'string':
        return isinstance(v, str)
    if t == 'boolean':
        return isinstance(v, bool)
    if t == 'integer':
        return isinstance(v, int) and not isinstance(v, bool)
    if t == 'object':
        return isinstance(v, dict)
    if t == 'array':
        return isinstance(v, list)
    return False


def validate(value, schema, root, path='$'):
    if '$ref' in schema:
        ref = schema['$ref']
        if not ref.startswith('#/'):
            return ['%s: unsupported $ref %s' % (path, ref)]
        node = root
        for part in ref[2:].split('/'):
            node = node[part]
        return validate(value, node, root, path)
    e = []
    t = schema.get('type')
    if t and not _is(t, value):
        return ['%s: must be %s' % (path, t)]
    if 'enum' in schema and value not in schema['enum']:
        e.append('%s: must be one of %s' % (path, schema['enum']))
    if isinstance(value, str):
        if 'minLength' in schema and len(value) < schema['minLength']:
            e.append('%s: shorter than %d' % (path, schema['minLength']))
        if 'maxLength' in schema and len(value) > schema['maxLength']:
            e.append('%s: longer than %d' % (path, schema['maxLength']))
        if 'pattern' in schema and not re.fullmatch(schema['pattern'], value):
            e.append('%s: does not match %s' % (path, schema['pattern']))
    if isinstance(value, int) and not isinstance(value, bool):
        if 'minimum' in schema and value < schema['minimum']:
            e.append('%s: below %d' % (path, schema['minimum']))
        if 'maximum' in schema and value > schema['maximum']:
            e.append('%s: above %d' % (path, schema['maximum']))
    if isinstance(value, dict):
        props = schema.get('properties', {})
        for k in schema.get('required', []):
            if k not in value:
                e.append('%s: missing %s' % (path, k))
        for k, v in value.items():
            if k in props:
                e += validate(v, props[k], root, '%s.%s' % (path, k))
            elif schema.get('additionalProperties') is False:
                e.append('%s: unknown key %s' % (path, k))
    if isinstance(value, list):
        if 'minItems' in schema and len(value) < schema['minItems']:
            e.append('%s: fewer than %d items' % (path, schema['minItems']))
        if 'maxItems' in schema and len(value) > schema['maxItems']:
            e.append('%s: more than %d items' % (path, schema['maxItems']))
        if 'items' in schema:
            for i, v in enumerate(value):
                e += validate(v, schema['items'], root, '%s[%d]' % (path, i))
    return e


# ---------------------------------------------------------------- input
def read_input(path):
    """Return (doc, raw_text, errors). CSV compiles to the JSON shape."""
    if os.path.islink(path) or not os.path.isfile(path):
        return None, '', ['%s: not a regular file' % path]
    if os.path.getsize(path) > MAX_BYTES:
        return None, '', ['%s: larger than %d bytes' % (path, MAX_BYTES)]
    raw = open(path, encoding='utf-8-sig').read()
    if path.lower().endswith('.csv'):
        doc, errs = compile_csv(raw)
        return doc, raw, errs
    try:
        return json.loads(raw), raw, []
    except ValueError as ex:
        return None, raw, ['%s: not valid JSON (%s)' % (path, ex)]


def compile_csv(raw):
    e, entries = [], []
    rd = csv.DictReader(io.StringIO(raw, newline=''))
    cols = rd.fieldnames or []
    unknown = [c for c in cols if c not in CSV_COLUMNS]
    if unknown:
        return None, ['csv: unknown column(s) %s (allowed: %s)' % (', '.join(unknown), ', '.join(CSV_COLUMNS))]
    for n, row in enumerate(rd, start=2):
        if None in row:
            e.append('csv line %d: more cells than header columns' % n)
            continue
        ent, theme = {}, {}
        for k, v in row.items():
            v = (v or '').strip()
            if v == '':
                continue
            if k in THEME_KEYS:
                theme[k] = v
            elif k in CSV_BOOL:
                if v not in ('true', 'false'):
                    e.append('csv line %d: %s must be true or false, not %r' % (n, k, v))
                else:
                    ent[k] = v == 'true'
            elif k in CSV_INT:
                if not re.fullmatch(r'[0-9]{1,6}', v):
                    e.append('csv line %d: %s must be a whole number, not %r' % (n, k, v))
                else:
                    ent[k] = int(v)
            else:
                ent[k] = v
        if theme:
            ent['theme'] = theme
        if ent:
            entries.append(ent)
    return {'version': 1, 'entries': entries}, e


# ---------------------------------------------------------------- color checks (WCAG 2.x relative luminance)
def _lin(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def lum(hexcolor):
    h = hexcolor.lstrip('#')
    r, g, b = (_lin(int(h[i:i + 2], 16)) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def theme_errors(theme, w):
    e = []
    for key, fg, bg, label in (('accentLight', 'accentLight', '#ffffff', 'text on white (Light mode)'),
                               ('accentDark', 'accentDark', '#000000', 'text on black (Lights Out)'),
                               ('accentOn', 'accentOn', theme['accentFill'], 'label on accentFill')):
        r = contrast(theme[fg], bg)
        if r < 4.5:
            e.append('%s: theme.%s %s is %.2f:1, WCAG AA needs 4.5:1' % (w, key, label, r))
    return e


# ---------------------------------------------------------------- state
def load_state():
    rooms = SR.load(ROOMS)
    hub = SR.load(HUB_ROOMS)
    td = SR.load(TOPIC_DOMAINS)
    return {
        'rooms_doc': rooms,
        'rooms': rooms['rooms'],
        'hub_rooms': hub['rooms'],
        'topic_domains': {x['domain']: x for x in td['domains']},
    }


def private_string(s):
    return bool(SR.FORBIDDEN.search(s)) or any(d in s for d in DASHES) or bool(SR.HEX64.search(s)) \
        or any(ord(c) < 32 for c in s)


# ---------------------------------------------------------------- derive
def derive_entry(row, order):
    """The rooms.json entry for a validated room row. status blocked until a human flips it after the owner gates."""
    sp = {}
    if row['preview']:
        sp['preview'] = True
        sp['robots'] = 'noindex, nofollow'
    sp.update({'pixel': False, 'redditCrosspost': False, 'stories': {'enabled': False}, '_dropKeys': ['redditSr'],
               'minAge': row['minAge'], 'theme': dict(row['theme'])})
    return {
        'room': row['room'], 'repo': 'jebbdykstra99/' + row['room'], 'domain': row['domain'], 'siteId': row['siteId'],
        'cluster': row['cluster'], 'order': order, 'status': 'blocked', 'accountsOpen': row['accountsOpen'],
        'waitFor': ['repo, Pages and DNS (owner)', 'allowlist seed for this siteId (owner)', 'Key 1 and Key 2 clear'],
        'keepFiles': ['takedown.js'], 'features': {},
        'skin': {'avatarInitials': row['name'][:2].upper(), 'bioDefault': row['tagline']},
        'sitePatch': sp, 'allowLoss': [], 'notes': '',
    }


# ---------------------------------------------------------------- plan
def build_plan(doc, raw='', state=None, exclusions=None, batch_size=10):
    state = state or load_state()
    exclusions = exclusions or set()
    errors, warnings = [], []
    schema = SR.load(SCHEMA)
    errors += validate(doc, schema, schema) if isinstance(doc, dict) else ['input must be a JSON object with entries']
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 50:
        errors.append('--batch-size must be 1 to 50')
        batch_size = 10
    if SR.HEX64.search(raw or ''):
        errors.append('the input carries a 64-hex string; held names may not appear in any form (no hashes)')
    plan = {'schema': PLAN_SCHEMA, 'valid': False, 'inputSha256': hashlib.sha256((raw or '').encode('utf-8')).hexdigest(),
            'batchSize': batch_size, 'rooms': [], 'doorwayParked': [], 'batches': [], 'warnings': warnings,
            'errors': errors, 'counts': {}}
    if errors:
        return plan
    live_rooms = {r['room'] for r in state['rooms']} | {r['room'] for r in state['hub_rooms']}
    live_sids = {r['siteId'] for r in state['rooms']} | {r['siteId'] for r in state['hub_rooms']} | LEGACY_ALIASES | NEVER_SITE_IDS
    live_domains = {r['domain'] for r in state['rooms']} | {r['domain'] for r in state['hub_rooms']}
    platform = set(SR.load(os.path.join(ROOT, 'topics', 'reserved.json')).get('platform', []))
    words = topic_slug.reserved()
    seen_d, seen_r, seen_s, seen_o = set(), set(), set(), set()
    order = max([r['order'] for r in state['rooms']] + [0])
    used_orders = {r['order'] for r in state['rooms']}
    dp_rows = []
    for n, ent in enumerate(doc['entries'], start=1):
        d = ent['domain']
        w = 'entry %d (%s)' % (n, d)
        if not d.isascii() or d != d.lower() or not SR.DOMAIN_RE.fullmatch(d):
            errors.append('%s: domain must be a plain lowercase ASCII domain' % w)
            continue
        if d in seen_d:
            errors.append('%s: domain listed twice' % w)
            continue
        seen_d.add(d)
        if d in exclusions:
            errors.append('%s: on the off-repo exclusion list; remove it from the list' % w)
            continue
        label = d.split('.')[0]
        if label in platform or (label.endswith('chat') and label[:-4] in platform):
            errors.append('%s: label names a platform word; it may not be spun up' % w)
            continue
        if d in live_domains:
            errors.append('%s: a live room already serves this domain (rooms.json or hub/src/rooms.json)' % w)
            continue
        mode = ent['mode']
        if mode != 'room':
            extra = [k for k in ent if k not in ('domain', 'mode', 'topic')]
            if extra:
                errors.append('%s: %s rows may not carry %s' % (w, mode, ', '.join(extra)))
                continue
            dp_rows.append(ent)
            continue
        # ---- mode room
        if 'topic' in ent:
            errors.append('%s: a room row may not carry topic (rooms are not topic doorways)' % w)
            continue
        missing = [k for k in ('name', 'tagline', 'theme', 'accountsOpen') if k not in ent]
        if missing:
            errors.append('%s: a room row needs %s (accountsOpen must be an explicit true or false)' % (w, ', '.join(missing)))
            continue
        base = label if ROOM_RE.fullmatch(label) else None
        room = ent.get('room', base)
        sid = ent.get('siteId', room)
        if room is None:
            errors.append('%s: the domain label %r is not a valid room slug; spell out room and siteId (a-z, 0-9 only)' % (w, label))
            continue
        if sid is None:
            errors.append('%s: siteId missing' % w)
            continue
        ok = True
        if not ROOM_RE.fullmatch(room):
            errors.append('%s: room %r must be 3-40 chars of a-z and 0-9' % (w, room))
            ok = False
        if not ROOM_RE.fullmatch(sid):
            errors.append('%s: siteId %r must be 3-40 chars of a-z and 0-9' % (w, sid))
            ok = False
        if not ok:
            continue
        for what, val, taken in (('room', room, live_rooms | seen_r), ('siteId', sid, live_sids | seen_s)):
            if val in taken:
                errors.append('%s: %s %r is already taken (live room, legacy alias, the hub, or earlier in this list)' % (w, what, val))
                ok = False
        if topic_slug.errors(room, words=words) or topic_slug.errors(sid, words=words):
            errors.append('%s: room/siteId is a reserved or platform word: %s' % (w, '; '.join(topic_slug.errors(room, words=words) + topic_slug.errors(sid, words=words))))
            ok = False
        for k in ('name', 'tagline'):
            if private_string(ent[k]):
                errors.append('%s: %s has a private string, a dash or a control character' % (w, k))
                ok = False
        errs = theme_errors(ent['theme'], w)
        if errs:
            errors += errs
            ok = False
        cluster = ent.get('cluster', 'F-spin')
        if 'order' in ent:
            o = ent['order']
            if o in used_orders or o in seen_o:
                errors.append('%s: order %d is already used' % (w, o))
                ok = False
            else:
                seen_o.add(o)
        if not ok:
            continue
        seen_r.add(room)
        seen_s.add(sid)
        if d in state['topic_domains']:
            old = state['topic_domains'][d]
            warnings.append('%s: topics/domains.json lists it as %s%s; promoting it to a room means rebuilding that file in the data PR'
                            % (w, old['mode'], '/' + old['topic'] if old.get('topic') else ''))
        row = {'domain': d, 'mode': 'room', 'room': room, 'siteId': sid, 'accountsOpen': ent['accountsOpen'], 'name': ent['name'],
               'tagline': ent['tagline'], 'preview': ent.get('preview', True), 'minAge': ent.get('minAge', 18),
               'theme': {k: ent['theme'][k] for k in THEME_KEYS}, 'cluster': cluster}
        if row['preview'] is False:
            warnings.append('%s: preview is false, so the room is indexable the moment it is served' % w)
        if 'order' in ent:
            row['order'] = ent['order']
        if 'featCard' in ent:
            row['featCard'] = ent['featCard']
        plan['rooms'].append(row)
    # doorway / parked rows go through the existing spin-up rules
    if dp_rows and not errors:
        cfg = {'defaults': {'mode': 'parked', 'brand': 'default'}, 'excludedByReason': {}, 'source': {'inventory': len(dp_rows)},
               'candidates': [{k: v for k, v in r.items() if k in ('domain', 'mode', 'topic')} for r in dp_rows]}
        out, errs = SR.resolve(cfg=cfg, rooms=live_domains, existing={}, exclusions=exclusions, raw=json.dumps(cfg))
        errors += ['doorway/parked: ' + x for x in errs]
        for ent in out:
            if ent['domain'] in state['topic_domains']:
                old = state['topic_domains'][ent['domain']]
                if old['mode'] != ent['mode'] or old.get('topic') != ent.get('topic'):
                    errors.append('doorway/parked: %s: topics/domains.json has %s/%s, the list says %s/%s'
                                  % (ent['domain'], old['mode'], old.get('topic'), ent['mode'], ent.get('topic')))
        plan['doorwayParked'] = out
    if errors:
        plan['rooms'], plan['doorwayParked'] = [], []
        return plan
    for row in plan['rooms']:
        if 'order' not in row:
            order += 1
            while order in used_orders or order in seen_o:
                order += 1
            row['order'] = order
        row['roomsEntry'] = derive_entry(row, row['order'])
        row['featuredReady'] = 'featCard' in row
        row['featuredToday'] = False
        row['hubListing'] = 'not added (separate hub decision)'
    plan['rooms'].sort(key=lambda r: r['order'])
    rooms = [r['room'] for r in plan['rooms']]
    plan['batches'] = [rooms[i:i + batch_size] for i in range(0, len(rooms), batch_size)]
    plan['counts'] = {'rooms': len(plan['rooms']), 'doorway': sum(1 for x in plan['doorwayParked'] if x['mode'] == 'doorway'),
                      'parked': sum(1 for x in plan['doorwayParked'] if x['mode'] == 'parked'),
                      'batches': len(plan['batches']), 'withoutFeatCard': sum(1 for r in plan['rooms'] if not r['featuredReady'])}
    plan['valid'] = True
    return plan


# ---------------------------------------------------------------- optional local write
def write_rooms(plan, rooms_path, owner_go):
    """Append the plan's roomsEntry values to a rooms.json file. Returns the number appended."""
    if not plan.get('valid'):
        raise SystemExit('refusing: the plan is not valid')
    if not (isinstance(owner_go, str) and owner_go.strip()):
        raise SystemExit('refusing: --owner-go REF (the owner go card or message id) is required')
    if os.environ.get('CI'):
        raise SystemExit('refusing: --write-rooms never runs in CI')
    if os.path.islink(rooms_path):
        raise SystemExit('refusing: %s is a symlink' % rooms_path)
    doc = SR.load(rooms_path)
    have = {r['room'] for r in doc['rooms']} | {r['siteId'] for r in doc['rooms']}
    new = [r['roomsEntry'] for r in plan['rooms']]
    for e in new:
        if e['room'] in have or e['siteId'] in have:
            raise SystemExit('refusing: %s is already in rooms.json' % e['room'])
    doc['rooms'] = doc['rooms'] + new
    text = json.dumps(doc, indent=2, ensure_ascii=False) + '\n'
    json.loads(text)
    tmp = rooms_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(tmp, rooms_path)
    return len(new)


def summary(plan):
    lines = ['spinup plan: %s' % ('VALID' if plan['valid'] else 'REFUSED')]
    if plan['valid']:
        c = plan['counts']
        lines.append('  rooms %d, doorway %d, parked %d, batches %d (size %d), rooms without featCard %d'
                     % (c['rooms'], c['doorway'], c['parked'], c['batches'], plan['batchSize'], c['withoutFeatCard']))
        for i, b in enumerate(plan['batches'], start=1):
            lines.append('  batch %d: %s' % (i, ', '.join(b)))
    for w in plan['warnings']:
        lines.append('  warn: ' + w)
    for x in plan['errors']:
        lines.append('  ERROR: ' + x)
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Validate an incoming domain list and print a spin-up plan (read-only).')
    ap.add_argument('--from', dest='src', required=True, help='CSV or JSON list (spinup/incoming.schema.json)')
    ap.add_argument('--exclusions', help='off-repo file, one "domain | reason" per line')
    ap.add_argument('--batch-size', type=int, default=10)
    ap.add_argument('--json', dest='out', help='write the plan here (outside the repo, or a real spinup/out/)')
    ap.add_argument('--summary', action='store_true', help='print a short summary instead of the full plan')
    ap.add_argument('--write-rooms', action='store_true', help='append validated rooms to rooms.json (local; owner go needed)')
    ap.add_argument('--owner-go', help='REF of the owner go for --write-rooms')
    a = ap.parse_args(argv)
    doc, raw, errs = read_input(a.src)
    if errs:
        print('\n'.join('ERROR: ' + x for x in errs), file=sys.stderr)
        return 2
    plan = build_plan(doc, raw, exclusions=SR.load_exclusions(a.exclusions), batch_size=a.batch_size)
    if not plan['valid']:
        print(summary(plan), file=sys.stderr)
        return 2
    print(summary(plan) if a.summary else json.dumps(plan, indent=2, ensure_ascii=False))
    if not plan['valid']:
        return 2
    if a.out:
        if not SR.out_dir_ok(os.path.dirname(os.path.abspath(a.out)) or '.') or os.path.islink(a.out):
            print('ERROR: --json must be outside the repo or under a real spinup/out/', file=sys.stderr)
            return 2
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(plan, f, indent=2, ensure_ascii=False)
            f.write('\n')
    if a.write_rooms:
        n = write_rooms(plan, ROOMS, a.owner_go)
        print('appended %d entries to rooms.json (status blocked); run the stamp dry run and open a data PR' % n, file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
