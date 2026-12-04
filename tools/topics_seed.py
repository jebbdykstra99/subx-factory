#!/usr/bin/env python3
"""Wave-1 topic seed: topics/seed_wave1.json (one row per topic for Firestore collection `topics`, schema topics/schema.json).

  python3 tools/topics_seed.py                      DRY RUN (default): validate the seed and print the writes it WOULD make
  python3 tools/topics_seed.py --check              validate only (CI): schema, slug rules, reserved words, seed invariants
  python3 tools/topics_seed.py --from-csv CSV       rebuild the seed from the wave-1 CSV and compare (add --write to save)
  python3 tools/topics_seed.py --from-agency-md MD   rebuild topics/seed_wave2_agency.json from the agency-topics draft
                                                    (its slug,title,description,doorway_domains block) and compare
                                                    (add --write to save); add --from-topic-md MD (repeatable)
                                                    for non-agency wave-2 topic drafts, appended without the gov flag
  python3 tools/topics_seed.py --apply              REFUSED unless SUBX_TOPICS_APPLY_GO is set; this PR never writes
                                                    Firestore, so even with the variable set it stops before any write

Seed invariants: every topic starts with zero stats and no activatedAt; HOLD topics (topics/wave1_profiles.json "hold")
get status "hold" and stewardOnly true (never rendered); every other topic starts "hidden". Python stdlib only.

Wave-2 agency seed (topics/seed_wave2_agency.json): topics reached by a doorway named after a government agency. Same
row format and invariants (hidden, zero stats, no approval record), plus govNonAffiliation true on every agency row (rows from --from-topic-md drafts, listed in "extraSources",
carry no flag; owner go 2026-11-03 for fight-the-power): the topic
page then shows {{brand.nonAffiliationGov}} under the title and in the footer (hub/src/topic-template.html if:gov).
Its slugs and doorway domains may not repeat wave 1. It is not in hub/src/config.json "topics.seed", so nothing in
hub/site renders from it yet.

Wave-2 released seed (topics/seed_wave2_released.json): doorways Juno released from her PR #37 hold (2026-11-03).
Same row invariants, no gov flag, profiles from topics/wave2_profiles.json. carnival-celebrations and crunk-music
carry approvalPrereq "trademark-check": tools/topic_status.approved() returns false while it is present, so the
topic can never go active until a one-line Trademark Agent check clears and the field is removed in a reviewed commit.

Wave-3 seed (topics/seed_wave3_wed.json): five hidden topics (international-writers, watches, pets, camping,
volleyball), standard-18, empty doorwayDomains, zero stats, no approval record. Rendered because hub/src/config.json
topics.extraSeeds names the file, in addition to topics.seed. Not folded into all_topics_seed() (no doorways, so the
spin-up domain plan is unchanged). Pets does not alias /t/dogs/ or /t/cute-animals/. The international-writers
project-swap fork is declared only in topics/forks-manifest.json: opt-in, files none, owner Vesta, Jebb go 2026-11-17,
no swap UI.

Wave-4 Tier 1 seed (topics/seed_wave4_tier1.json, owner go 2026-12-04 6:53 AM MT): the 37 TIER 1 domains of the
2026-12-03 tally become doorways into subx.it topics. 20 of them needed a new hidden topic (one doorway each,
standard-18 from topics/wave4_profiles.json, zero stats, no approval record). Its "existingTopicDoorways" adds four
doorways to topics seeded earlier: 310chat.com (los-angeles) and 408chat.com (silicon-valley) are appended to those
wave-1 rows by all_topics_seed() and doorway_seed() (seed_wave1.json itself is not edited, so it still matches its
CSV); carnavalchat.com and praychat.com are already listed on their wave-2 released rows. The other 13 Tier 1 doorways
were seeded in wave 1. doorway_seed() (wave 1 plus wave 4 plus the released rows those four point at) is what
tools/topic_domains.py builds topics/domains.json from.
"""
import argparse, csv, hashlib, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import topic_schema, topic_slug  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = os.path.join(ROOT, 'topics', 'seed_wave1.json')
AGENCY_SEED = os.path.join(ROOT, 'topics', 'seed_wave2_agency.json')
RELEASED_SEED = os.path.join(ROOT, 'topics', 'seed_wave2_released.json')
TM_GATED = ('carnival-celebrations', 'crunk-music')  # Juno release 2026-11-03: Trademark Agent check before wave approval
SCHEMA = os.path.join(ROOT, 'topics', 'schema.json')
APPROVED = os.path.join(ROOT, 'topics', 'approved_waves.json')
APPROVED_SCHEMA = os.path.join(ROOT, 'topics', 'approved_waves.schema.json')
PROFILES = os.path.join(ROOT, 'topics', 'wave1_profiles.json')
PROFILES2 = os.path.join(ROOT, 'topics', 'wave2_profiles.json')
WAVE3_SEED = os.path.join(ROOT, 'topics', 'seed_wave3_wed.json')
PROFILES3 = os.path.join(ROOT, 'topics', 'wave3_profiles.json')
FORKS = os.path.join(ROOT, 'topics', 'forks-manifest.json')
WAVE3_SLUGS = ('international-writers', 'watches', 'pets', 'camping', 'volleyball')
WAVE3_CREATED = '2026-11-18T07:00:00Z'  # 2026-11-18 00:00 MT: fixed so the wave-3 seed is reproducible
WAVE4_SEED = os.path.join(ROOT, 'topics', 'seed_wave4_tier1.json')
PROFILES4 = os.path.join(ROOT, 'topics', 'wave4_profiles.json')
WAVE4_CREATED = '2026-12-04T07:00:00Z'  # 2026-12-04 00:00 MT: fixed so the wave-4 seed is reproducible
CREATED_AT = '2026-11-03T07:00:00Z'  # 2026-11-03 00:00 MT: fixed so the seed is reproducible
APPLY_ENV = 'SUBX_TOPICS_APPLY_GO'


def load(p):
    return json.load(open(p, encoding='utf-8'))


def build(csv_path, created_at=CREATED_AT):
    raw = open(csv_path, 'rb').read()
    prof = load(PROFILES)
    rows = list(csv.DictReader(raw.decode('utf-8').splitlines()))
    topics = []
    for r in rows:
        slug = r['slug'].strip()
        doors = [d.strip().lower() for d in re.split(r'[;| ]+', r.get('doorway_domains') or '') if d.strip()]
        hold = slug in prof['hold']
        t = {'slug': slug, 'title': r['title'].strip(), 'description': r['description'].strip(),
             'status': 'hold' if hold else 'hidden', 'createdAt': created_at, 'activatedAt': None,
             'posts14d': 0, 'distinctPosters14d': 0, 'posts30d': 0, 'lastCountedPostAt': None,
             'doorwayDomains': doors, 'stewardOnly': hold}
        if slug in prof['legalProfile']:
            t['legalProfile'] = prof['legalProfile'][slug]
        topics.append(t)
    return {'collection': 'topics', 'wave': 1,
            'source': {'file': os.path.basename(csv_path), 'md5': hashlib.md5(raw).hexdigest(), 'rows': len(rows)},
            'generatedBy': 'tools/topics_seed.py --from-csv', 'topics': topics}


def wave2_profile(slug):
    """Legal profile for a wave-2 topic: topics/wave2_profiles.json, else standard-18."""
    prof = load(PROFILES2)['legalProfile'] if os.path.exists(PROFILES2) else {}
    return prof.get(slug, 'standard-18')


def _md_rows(md_path, gov, created_at):
    """Rows from a draft's CSV block (the one that starts with its slug,title,... header), plus the file's md5."""
    raw = open(md_path, 'rb').read()
    lines = raw.decode('utf-8').splitlines()
    i = next(n for n, ln in enumerate(lines) if ln.strip() == 'slug,title,description,doorway_domains')
    block = []
    for ln in lines[i:]:
        if not ln.strip():
            break
        block.append(ln)
    topics = []
    for r in csv.DictReader(block):
        doors = [d.strip().lower() for d in re.split(r'[;|, ]+', r.get('doorway_domains') or '') if d.strip()]
        topics.append({'slug': r['slug'].strip(), 'title': r['title'].strip(), 'description': r['description'].strip(),
                       'status': 'hidden', 'createdAt': created_at, 'activatedAt': None,
                       'posts14d': 0, 'distinctPosters14d': 0, 'posts30d': 0, 'lastCountedPostAt': None,
                       'doorwayDomains': doors, 'stewardOnly': False, 'legalProfile': wave2_profile(r['slug'].strip())})
        if gov:
            topics[-1]['govNonAffiliation'] = True
    return topics, {'file': os.path.basename(md_path), 'md5': hashlib.md5(raw).hexdigest(), 'rows': len(topics)}


def build_agency(md_path, topic_mds=(), created_at=CREATED_AT):
    """Wave-2 seed: the agency draft's rows (govNonAffiliation true), then each non-agency topic draft's rows (no flag)."""
    topics, src = _md_rows(md_path, True, created_at)
    s2 = {'collection': 'topics', 'wave': 2, 'source': src}
    extra = []
    for m in topic_mds:
        rows, xs = _md_rows(m, False, created_at)
        topics += rows
        extra.append(xs)
    if extra:
        s2['extraSources'] = extra
    s2['generatedBy'] = 'tools/topics_seed.py --from-agency-md' + (' --from-topic-md' if extra else '')
    s2['topics'] = topics
    return s2


def check_agency(seed2, seed1=None, brand=None):
    """Wave-2 seed: schema, slug rules, hidden, zero stats, no approval, gov rows match the agency source, no wave-1 overlap."""
    seed1 = seed1 if seed1 is not None else load(SEED)
    sch = load(SCHEMA)
    words = topic_slug.reserved(brand)
    e = []
    if seed2.get('collection') != 'topics' or seed2.get('wave') != 2:
        e.append('agency seed must be collection "topics", wave 2')
    s1 = {t['slug'] for t in seed1['topics']}
    d1 = {d for t in seed1['topics'] for d in t['doorwayDomains']}
    seen, doors = set(), {}
    for t in seed2.get('topics', []):
        w = 'agency topic %s' % t.get('slug')
        e += ['%s: %s' % (w, x) for x in topic_schema.validate(t, sch)]
        e += ['%s: %s' % (w, x) for x in topic_slug.errors(t.get('slug'), words=words)]
        if t.get('slug') in seen or t.get('slug') in s1:
            e.append('%s: duplicate slug (or already in wave 1)' % w)
        seen.add(t.get('slug'))
        for d in t.get('doorwayDomains', []):
            if d in doors or d in d1:
                e.append('%s: doorway %s already belongs to another topic' % (w, d))
            doors[d] = t.get('slug')
        if not t.get('doorwayDomains'):
            e.append('%s: an agency topic is reached by at least one doorway' % w)
        if t.get('status') != 'hidden' or t.get('stewardOnly') is not False:
            e.append('%s: an agency seed row starts hidden with stewardOnly false' % w)
        if any(t.get(k) for k in ('posts14d', 'distinctPosters14d', 'posts30d')) or t.get('activatedAt') or t.get('lastCountedPostAt'):
            e.append('%s: a seed row must start with zero stats' % w)
        if any(t.get(k) is not None for k in ('approvedWave', 'approvedBy', 'approvedAt')):
            e.append('%s: a seed row must not carry an approval record' % w)
        if 'govNonAffiliation' in t and t['govNonAffiliation'] is not True:
            e.append('%s: govNonAffiliation is true or absent (true: page shows brand.nonAffiliationGov)' % w)
        if re.search('[\u2013\u2014]', t.get('title', '') + t.get('description', '')):
            e.append('%s: no dashes in title or description' % w)
        if t.get('legalProfile') != wave2_profile(t.get('slug')):
            e.append('%s: legalProfile must be %s (topics/wave2_profiles.json)' % (w, wave2_profile(t.get('slug'))))
    tops = seed2.get('topics', [])
    ngov = sum(1 for t in tops if t.get('govNonAffiliation') is True)
    if seed2.get('source', {}).get('rows') != ngov:
        e.append('agency seed: govNonAffiliation rows do not match the agency source rows')
    if sum(x.get('rows', 0) for x in seed2.get('extraSources', [])) != len(tops) - ngov:
        e.append('agency seed: unflagged rows do not match the extra topic source rows')
    return e


def check_released(seed3, seed1=None, seed2=None, brand=None):
    """Wave-2 released-doorway seed: same row rules as the agency seed, no gov flag, profiles from wave2_profiles.json,
    approvalPrereq "trademark-check" on exactly the TM_GATED topics, and no slug or doorway shared with wave 1 or the agency seed."""
    seed1 = seed1 if seed1 is not None else load(SEED)
    seed2 = seed2 if seed2 is not None else (load(AGENCY_SEED) if os.path.exists(AGENCY_SEED) else {'topics': []})
    sch = load(SCHEMA)
    words = topic_slug.reserved(brand)
    e = []
    if seed3.get('collection') != 'topics' or seed3.get('wave') != 2:
        e.append('released seed must be collection "topics", wave 2')
    prev = seed1['topics'] + seed2['topics']
    s0 = {t['slug'] for t in prev}
    d0 = {d for t in prev for d in t['doorwayDomains']}
    seen, doors = set(), set()
    for t in seed3.get('topics', []):
        w = 'released topic %s' % t.get('slug')
        e += ['%s: %s' % (w, x) for x in topic_schema.validate(t, sch)]
        e += ['%s: %s' % (w, x) for x in topic_slug.errors(t.get('slug'), words=words)]
        if t.get('slug') in seen or t.get('slug') in s0:
            e.append('%s: duplicate slug (or already seeded)' % w)
        seen.add(t.get('slug'))
        for d in t.get('doorwayDomains', []):
            if d in doors or d in d0:
                e.append('%s: doorway %s already belongs to another topic' % (w, d))
            doors.add(d)
        if len(t.get('doorwayDomains', [])) != 1:
            e.append('%s: a released topic is reached by exactly one doorway' % w)
        if t.get('status') != 'hidden' or t.get('stewardOnly') is not False:
            e.append('%s: a released seed row starts hidden with stewardOnly false' % w)
        if any(t.get(k) for k in ('posts14d', 'distinctPosters14d', 'posts30d')) or t.get('activatedAt') or t.get('lastCountedPostAt'):
            e.append('%s: a seed row must start with zero stats' % w)
        if any(t.get(k) is not None for k in ('approvedWave', 'approvedBy', 'approvedAt')):
            e.append('%s: a seed row must not carry an approval record' % w)
        if 'govNonAffiliation' in t:
            e.append('%s: a released topic is not an agency topic (no govNonAffiliation)' % w)
        if t.get('legalProfile') != wave2_profile(t.get('slug')):
            e.append('%s: legalProfile must be %s (topics/wave2_profiles.json)' % (w, wave2_profile(t.get('slug'))))
        want = 'trademark-check' if t.get('slug') in TM_GATED else None
        if t.get('approvalPrereq') != want:
            e.append('%s: approvalPrereq must be %r' % (w, want))
        if re.search('[\u2013\u2014]', t.get('title', '') + t.get('description', '')):
            e.append('%s: no dashes in title or description' % w)
    if seed3.get('source', {}).get('rows') != len(seed3.get('topics', [])):
        e.append('released seed row count does not match source rows')
    return e


def wave3_profile(slug):
    """Legal profile for a wave-3 topic: topics/wave3_profiles.json, else standard-18."""
    prof = load(PROFILES3)['legalProfile'] if os.path.exists(PROFILES3) else {}
    return prof.get(slug, 'standard-18')


def check_wave3(seed, seed1=None, seed_agency=None, seed_released=None, brand=None):
    """Wave-3 seed: same row rules as wave 2 (schema, hidden, zero stats, no approval), profiles from
    wave3_profiles.json, empty doorwayDomains, and no slug shared with wave 1 or wave 2."""
    if not os.path.exists(PROFILES3):
        return ['topics/wave3_profiles.json is missing']
    seed1 = seed1 if seed1 is not None else load(SEED)
    seed_agency = seed_agency if seed_agency is not None else (load(AGENCY_SEED) if os.path.exists(AGENCY_SEED) else {'topics': []})
    seed_released = seed_released if seed_released is not None else (load(RELEASED_SEED) if os.path.exists(RELEASED_SEED) else {'topics': []})
    sch = load(SCHEMA)
    words = topic_slug.reserved(brand)
    e = []
    if seed.get('collection') != 'topics' or seed.get('wave') != 3:
        e.append('wave-3 seed must be collection "topics", wave 3')
    prev = list(seed1.get('topics', [])) + list(seed_agency.get('topics', [])) + list(seed_released.get('topics', []))
    s0 = {t['slug'] for t in prev}
    seen = set()
    for t in seed.get('topics', []):
        w = 'wave-3 topic %s' % t.get('slug')
        e += ['%s: %s' % (w, x) for x in topic_schema.validate(t, sch)]
        e += ['%s: %s' % (w, x) for x in topic_slug.errors(t.get('slug'), words=words)]
        if t.get('slug') in seen or t.get('slug') in s0:
            e.append('%s: duplicate slug (or already seeded in wave 1 or 2)' % w)
        seen.add(t.get('slug'))
        if t.get('slug') in ('dogs', 'cute-animals'):
            e.append('%s: wave 3 does not alias /t/dogs/ or /t/cute-animals/' % w)
        if t.get('doorwayDomains') != []:
            e.append('%s: a wave-3 topic has empty doorwayDomains' % w)
        if t.get('status') != 'hidden' or t.get('stewardOnly') is not False:
            e.append('%s: a wave-3 seed row starts hidden with stewardOnly false' % w)
        if any(t.get(k) for k in ('posts14d', 'distinctPosters14d', 'posts30d')) or t.get('activatedAt') or t.get('lastCountedPostAt'):
            e.append('%s: a seed row must start with zero stats' % w)
        if any(t.get(k) is not None for k in ('approvedWave', 'approvedBy', 'approvedAt')):
            e.append('%s: a seed row must not carry an approval record' % w)
        if 'govNonAffiliation' in t:
            e.append('%s: a wave-3 topic is not an agency topic (no govNonAffiliation)' % w)
        if 'approvalPrereq' in t:
            e.append('%s: a wave-3 topic carries no approvalPrereq' % w)
        if t.get('legalProfile') != wave3_profile(t.get('slug')):
            e.append('%s: legalProfile must be %s (topics/wave3_profiles.json)' % (w, wave3_profile(t.get('slug'))))
        if t.get('createdAt') != WAVE3_CREATED:
            e.append('%s: createdAt must be %s' % (w, WAVE3_CREATED))
        if re.search('[\u2013\u2014]', (t.get('title') or '') + (t.get('description') or '')):
            e.append('%s: no dashes in title or description' % w)
    if [t.get('slug') for t in seed.get('topics', [])] != list(WAVE3_SLUGS):
        e.append('wave-3 topics must be %s, in that order' % ', '.join(WAVE3_SLUGS))
    if seed.get('source', {}).get('rows') != len(seed.get('topics', [])):
        e.append('wave-3 seed row count does not match source rows')
    listed = load(PROFILES3).get('legalProfile')
    want_prof = {s: 'standard-18' for s in WAVE3_SLUGS}
    if listed != want_prof:
        e.append('wave3_profiles.json must map %s to standard-18 and nothing else' % ', '.join(WAVE3_SLUGS))
    if load(PROFILES3).get('hold'):
        e.append('wave 3 has no HOLD list (grief stays the only HOLD, in wave 1)')
    return e


def wave4_profile(slug):
    """Legal profile for a wave-4 topic: topics/wave4_profiles.json, else standard-18."""
    prof = load(PROFILES4)['legalProfile'] if os.path.exists(PROFILES4) else {}
    return prof.get(slug, 'standard-18')


def check_wave4(seed, seed1=None, seed_agency=None, seed_released=None, seed_w3=None, brand=None):
    """Wave-4 Tier 1 seed: same row rules as wave 3 (schema, hidden, zero stats, no approval, no gov flag or prereq),
    profiles from wave4_profiles.json, exactly one doorway per row, no slug or doorway shared with waves 1-3, and
    existingTopicDoorways that point at a wave-1 topic (domain not yet listed anywhere) or at a wave-2 released topic
    that already lists that domain."""
    if not os.path.exists(PROFILES4):
        return ['topics/wave4_profiles.json is missing']
    seed1 = seed1 if seed1 is not None else load(SEED)
    seed_agency = seed_agency if seed_agency is not None else (load(AGENCY_SEED) if os.path.exists(AGENCY_SEED) else {'topics': []})
    seed_released = seed_released if seed_released is not None else (load(RELEASED_SEED) if os.path.exists(RELEASED_SEED) else {'topics': []})
    seed_w3 = seed_w3 if seed_w3 is not None else (load(WAVE3_SEED) if os.path.exists(WAVE3_SEED) else {'topics': []})
    sch = load(SCHEMA)
    words = topic_slug.reserved(brand)
    e = []
    if seed.get('collection') != 'topics' or seed.get('wave') != 4:
        e.append('wave-4 seed must be collection "topics", wave 4')
    prev = (list(seed1.get('topics', [])) + list(seed_agency.get('topics', [])) + list(seed_released.get('topics', []))
            + list(seed_w3.get('topics', [])))
    s0 = {t['slug'] for t in prev}
    d0 = {d for t in prev for d in t['doorwayDomains']}
    seen, doors = set(), set()
    for t in seed.get('topics', []):
        w = 'wave-4 topic %s' % t.get('slug')
        e += ['%s: %s' % (w, x) for x in topic_schema.validate(t, sch)]
        e += ['%s: %s' % (w, x) for x in topic_slug.errors(t.get('slug'), words=words)]
        if t.get('slug') in seen or t.get('slug') in s0:
            e.append('%s: duplicate slug (or already seeded in waves 1 to 3)' % w)
        seen.add(t.get('slug'))
        if len(t.get('doorwayDomains') or []) != 1:
            e.append('%s: a wave-4 topic is reached by exactly one doorway' % w)
        for d in t.get('doorwayDomains') or []:
            if d in doors or d in d0:
                e.append('%s: doorway %s already belongs to another topic' % (w, d))
            doors.add(d)
        if t.get('status') != 'hidden' or t.get('stewardOnly') is not False:
            e.append('%s: a wave-4 seed row starts hidden with stewardOnly false' % w)
        if any(t.get(k) for k in ('posts14d', 'distinctPosters14d', 'posts30d')) or t.get('activatedAt') or t.get('lastCountedPostAt'):
            e.append('%s: a seed row must start with zero stats' % w)
        if any(t.get(k) is not None for k in ('approvedWave', 'approvedBy', 'approvedAt')):
            e.append('%s: a seed row must not carry an approval record' % w)
        if 'govNonAffiliation' in t:
            e.append('%s: a wave-4 topic is not an agency topic (no govNonAffiliation)' % w)
        if 'approvalPrereq' in t:
            e.append('%s: a wave-4 topic carries no approvalPrereq' % w)
        if t.get('legalProfile') != wave4_profile(t.get('slug')):
            e.append('%s: legalProfile must be %s (topics/wave4_profiles.json)' % (w, wave4_profile(t.get('slug'))))
        if t.get('createdAt') != WAVE4_CREATED:
            e.append('%s: createdAt must be %s' % (w, WAVE4_CREATED))
        if re.search('[\u2013\u2014]', (t.get('title') or '') + (t.get('description') or '')):
            e.append('%s: no dashes in title or description' % w)
    if seed.get('source', {}).get('rows') != len(seed.get('topics', [])):
        e.append('wave-4 seed row count does not match source rows')
    listed = load(PROFILES4).get('legalProfile')
    if set(listed or {}) != seen:
        e.append('wave4_profiles.json must list exactly the wave-4 slugs')
    if load(PROFILES4).get('hold'):
        e.append('wave 4 has no HOLD list (grief stays the only HOLD, in wave 1)')
    w1 = {t['slug']: t for t in seed1.get('topics', [])}
    rel = {t['slug']: t for t in seed_released.get('topics', [])}
    for x in seed.get('existingTopicDoorways', []):
        d, slug = x.get('domain'), x.get('topic')
        w = 'wave-4 existingTopicDoorways %s' % d
        if set(x) != {'domain', 'topic'}:
            e.append('%s: fields are domain and topic only' % w)
        if not isinstance(d, str) or not re.fullmatch(r'[a-z0-9-]+(\.[a-z0-9-]+)+', d):
            e.append('%s: not a lowercase domain' % w)
        if d in doors:
            e.append('%s: listed twice' % w)
        doors.add(d)
        if slug in w1:
            if w1[slug].get('status') == 'hold':
                e.append('%s: topic %s is on HOLD' % (w, slug))
            if d in d0:
                e.append('%s: already a doorway of a seeded topic' % w)
        elif slug in rel:
            if rel[slug].get('doorwayDomains') != [d]:
                e.append('%s: released topic %s must already list exactly this doorway' % (w, slug))
        else:
            e.append('%s: topic %s is not a wave-1 or wave-2 released topic' % (w, slug))
    return e


def check_forks(manifest=None):
    """topics/forks-manifest.json: the international-writers project-swap fork only.
    Opt-in, files none, owner Vesta, Jebb go 2026-11-17, no swap UI."""
    if manifest is None:
        if not os.path.exists(FORKS):
            return ['topics/forks-manifest.json is missing']
        manifest = load(FORKS)
    e = []
    forks = manifest.get('forks') if isinstance(manifest, dict) else None
    if not isinstance(forks, list) or len(forks) != 1 or not isinstance(forks[0], dict):
        e.append('forks-manifest.json must declare exactly one fork')
        return e
    f = forks[0]
    want = {
        'topic': 'international-writers',
        'kind': 'project-swap',
        'optIn': True,
        'files': 'none',
        'owner': 'Vesta',
        'goBy': 'Jebb',
        'go': '2026-11-17',
        'ui': False,
    }
    if set(f) != set(want):
        e.append('forks-manifest.json fork fields must be %s' % ', '.join(want))
    for k, v in want.items():
        if f.get(k) != v:
            e.append('forks-manifest.json %s must be %r' % (k, v))
    if f.get('topic') in ('dogs', 'cute-animals'):
        e.append('forks-manifest.json does not alias /t/dogs/ or /t/cute-animals/')
    if f.get('files') != 'none':
        e.append('forks-manifest.json files must be none (no swap files)')
    if f.get('ui') is not False:
        e.append('forks-manifest.json ui must be false (no swap UI)')
    return e


def _wave1_with_tier1_doorways(seed1=None, seed4=None):
    """Wave-1 rows with the wave-4 existingTopicDoorways appended to their doorwayDomains (copies; files untouched)."""
    seed1 = seed1 if seed1 is not None else load(SEED)
    seed4 = seed4 if seed4 is not None else (load(WAVE4_SEED) if os.path.exists(WAVE4_SEED) else {})
    add = {}
    for x in seed4.get('existingTopicDoorways', []):
        add.setdefault(x['topic'], []).append(x['domain'])
    rows = []
    for t in seed1['topics']:
        if t['slug'] in add:
            t = dict(t, doorwayDomains=list(t['doorwayDomains']) + [d for d in add[t['slug']] if d not in t['doorwayDomains']])
        rows.append(t)
    return dict(seed1, topics=rows)


def all_topics_seed():
    """Wave 1 (with the wave-4 doorways added to its rows) plus the wave-2 agency and released rows and the wave-4 rows
    (if the files exist), as one seed dict for lookups. Wave 3 is not included: it has no doorways and is not part of
    the spin-up domain plan."""
    s = _wave1_with_tier1_doorways()
    for p in (AGENCY_SEED, RELEASED_SEED, WAVE4_SEED):
        if os.path.exists(p):
            s = dict(s, topics=s['topics'] + load(p)['topics'])
    return s


def doorway_seed():
    """The rows tools/topic_domains.py builds topics/domains.json from: wave 1 (with the wave-4 doorways added), the
    wave-4 rows, and the wave-2 released rows that wave 4 names in existingTopicDoorways (only those)."""
    s = _wave1_with_tier1_doorways()
    if not os.path.exists(WAVE4_SEED):
        return s
    s4 = load(WAVE4_SEED)
    w1 = {t['slug'] for t in s['topics']}
    want = {x['topic'] for x in s4.get('existingTopicDoorways', []) if x['topic'] not in w1}
    rel = [t for t in (load(RELEASED_SEED)['topics'] if os.path.exists(RELEASED_SEED) else []) if t['slug'] in want]
    return dict(s, topics=s['topics'] + s4['topics'] + rel)


def dump(seed):
    return json.dumps(seed, indent=2, ensure_ascii=False) + '\n'


def check(seed, brand=None):
    e = []
    sch = load(SCHEMA)
    words = topic_slug.reserved(brand)
    prof = load(PROFILES)
    if seed.get('collection') != 'topics':
        e.append('seed collection must be "topics"')
    seen, doors = set(), {}
    for t in seed.get('topics', []):
        w = 'topic %s' % t.get('slug')
        e += ['%s: %s' % (w, x) for x in topic_schema.validate(t, sch)]
        e += ['%s: %s' % (w, x) for x in topic_slug.errors(t.get('slug'), words=words)]
        if t.get('slug') in seen:
            e.append('%s: duplicate slug' % w)
        seen.add(t.get('slug'))
        for d in t.get('doorwayDomains', []):
            if d in doors:
                e.append('%s: doorway %s already belongs to %s' % (w, d, doors[d]))
            doors[d] = t.get('slug')
        want = 'hold' if t.get('slug') in prof['hold'] else 'hidden'
        if t.get('status') != want:
            e.append('%s: a wave-1 seed row must start %s (got %s)' % (w, want, t.get('status')))
        if any(t.get(k) for k in ('posts14d', 'distinctPosters14d', 'posts30d')) or t.get('activatedAt') or t.get('lastCountedPostAt'):
            e.append('%s: a seed row must start with zero stats' % w)
        if any(t.get(k) is not None for k in ('approvedWave', 'approvedBy', 'approvedAt')):
            e.append('%s: a seed row must not carry an approval record' % w)
        if t.get('stewardOnly') is not (want == 'hold'):
            e.append('%s: stewardOnly must be %s' % (w, want == 'hold'))
    for h in prof['hold']:
        if h not in seen:
            e.append('HOLD topic %s is not in the seed' % h)
    aw = load(APPROVED)
    e += ['approved_waves.json: %s' % x for x in topic_schema.validate(aw, load(APPROVED_SCHEMA))]
    if seed.get('source', {}).get('rows') != len(seed.get('topics', [])):
        e.append('seed row count does not match source rows')
    return e


def summary(seed):
    st = {}
    for t in seed['topics']:
        st[t['status']] = st.get(t['status'], 0) + 1
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--from-csv')
    ap.add_argument('--from-agency-md')
    ap.add_argument('--from-topic-md', action='append', default=[])
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args(argv)
    if a.apply:
        if not os.environ.get(APPLY_ENV):
            print('REFUSED: --apply needs %s set (and an explicit owner go). Nothing written.' % APPLY_ENV, file=sys.stderr)
            return 3
        print('REFUSED: this tool has no Firestore writer in this PR; the seed is applied by a separately reviewed '
              'migration. Nothing written.', file=sys.stderr)
        return 4
    if a.from_csv:
        seed = build(a.from_csv)
        cur = open(SEED, encoding='utf-8').read() if os.path.exists(SEED) else ''
        if a.write:
            open(SEED, 'w', encoding='utf-8').write(dump(seed))
            print('wrote %s (%d topics: %s)' % (os.path.relpath(SEED, ROOT), len(seed['topics']), summary(seed)))
        elif cur != dump(seed):
            print('DIFF: %s is not what %s builds' % (os.path.relpath(SEED, ROOT), a.from_csv), file=sys.stderr)
            return 1
        else:
            print('seed matches %s (md5 %s)' % (a.from_csv, seed['source']['md5']))
    if a.from_agency_md:
        s2 = build_agency(a.from_agency_md, a.from_topic_md)
        cur = open(AGENCY_SEED, encoding='utf-8').read() if os.path.exists(AGENCY_SEED) else ''
        if a.write:
            open(AGENCY_SEED, 'w', encoding='utf-8').write(dump(s2))
            print('wrote %s (%d topics)' % (os.path.relpath(AGENCY_SEED, ROOT), len(s2['topics'])))
        elif cur != dump(s2):
            print('DIFF: %s is not what %s builds' % (os.path.relpath(AGENCY_SEED, ROOT), a.from_agency_md), file=sys.stderr)
            return 1
        else:
            print('agency seed matches %s (md5 %s)' % (a.from_agency_md, s2['source']['md5']))
    seed = load(SEED)
    errs = check(seed)
    if os.path.exists(AGENCY_SEED):
        s2 = load(AGENCY_SEED)
        errs += check_agency(s2, seed)
        if not errs:
            print('agency seed OK: %d topics %s, source md5 %s' % (len(s2['topics']), summary(s2), s2['source']['md5']))
    if os.path.exists(RELEASED_SEED):
        s3 = load(RELEASED_SEED)
        r3 = check_released(s3, seed, load(AGENCY_SEED) if os.path.exists(AGENCY_SEED) else None)
        errs += r3
        if not r3:
            print('released seed OK: %d topics %s, trademark-check gate on %s' % (len(s3['topics']), summary(s3), ', '.join(TM_GATED)))
    if os.path.exists(WAVE3_SEED):
        s4 = load(WAVE3_SEED)
        r4 = check_wave3(s4, seed, load(AGENCY_SEED) if os.path.exists(AGENCY_SEED) else None,
                         load(RELEASED_SEED) if os.path.exists(RELEASED_SEED) else None)
        errs += r4
        if not r4:
            print('wave-3 seed OK: %d topics %s' % (len(s4['topics']), summary(s4)))
    else:
        errs.append('wave-3 seed is missing: topics/seed_wave3_wed.json')
    if os.path.exists(WAVE4_SEED):
        s5 = load(WAVE4_SEED)
        r6 = check_wave4(s5)
        errs += r6
        if not r6:
            print('wave-4 Tier 1 seed OK: %d topics %s, %d doorways onto earlier topics'
                  % (len(s5['topics']), summary(s5), len(s5.get('existingTopicDoorways', []))))
    r5 = check_forks()
    errs += r5
    if not r5:
        print('forks manifest OK: international-writers project-swap, files none, no swap UI')
    if errs:
        print('\n'.join('FAIL ' + x for x in errs), file=sys.stderr)
        return 1
    print('seed OK: %d topics %s, source md5 %s' % (len(seed['topics']), summary(seed), seed['source']['md5']))
    if not a.check and not a.from_csv:
        print('DRY RUN (no Firestore access, nothing written). Would create-if-absent in collection "%s":' % seed['collection'])
        for t in seed['topics']:
            print('  topics/%s  status=%s  doorways=%s' % (t['slug'], t['status'], ','.join(t['doorwayDomains']) or '-'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
