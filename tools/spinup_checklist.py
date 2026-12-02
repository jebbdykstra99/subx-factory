#!/usr/bin/env python3
"""Per-room go-live checklist for a spin-up batch. PRINTS TEXT ONLY: no network, no files written, no side effects.

  python3 tools/spinup_checklist.py --plan PLAN.json (--batch N | --room SLUG ...) [--format md|json]

PLAN.json is the output of tools/spinup_ingest.py --json. Every step is labelled AGENT (safe to prepare) or OWNER (needs the
owner: a live write, DNS, GitHub or Firebase console, or a decision). The checklist is a reading aid for the owner gates in
spinup/ROOM_SPINUP.md; it does not run any of them. Domain, room and siteId are re-checked against strict patterns before they
are printed, so a hand-edited plan cannot smuggle text into a command line.
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import spinup_ingest as SI  # noqa: E402
import spinup_render as SR  # noqa: E402

PAGES_A = ('185.199.108.153', '185.199.109.153', '185.199.110.153', '185.199.111.153')
SEED_TOOL = os.path.join(ROOT, 'tools', 'seed_allowed_sites.py')
SLUG = re.compile(r'[a-z0-9]{3,40}')


def room_steps(r, seed_tool_present=None):
    """Ordered steps for one room: (who, text). seed_tool_present overrides the file check (tests)."""
    d, room, sid = r['domain'], r['room'], r['siteId']
    have_seed = os.path.isfile(SEED_TOOL) if seed_tool_present is None else seed_tool_present
    seed = ('OWNER', 'Seed config/allowedSites/sites/%s with `python3 tools/seed_allowed_sites.py` (dry run first; --apply needs '
                     'GOOGLE_APPLICATION_CREDENTIALS and the owner). No rules publish is needed for a new siteId.' % sid) if have_seed \
        else ('OWNER', 'Seed config/allowedSites/sites/%s once the allowlist PR is merged (tools/seed_allowed_sites.py is not in this checkout yet).' % sid)
    steps = [
        ('AGENT', 'Plan row is valid (tools/spinup_ingest.py) and nothing in it is on the off-repo exclusion list.'),
        ('AGENT', 'Dry-run scaffold passes: tools/scaffold_room.py --room %s (stamp has no blockers, room_static_check has no errors).' % room),
        ('AGENT', 'Room-specific legal copy (terms, privacy, report, about, guidelines) read by the CLO/privacy reviewer (GDPR standard); '
                  'no private address or personal email anywhere in the room.'),
        ('AGENT', 'Visual pass against the room colors by the CDO: Light default, Light/Dark toggle, WCAG 2.2 AA, Show more, no raw Markdown.'),
        ('OWNER', 'Create the GitHub repo jebbdykstra99/%s (visibility is the owner\'s choice) and push the scaffold output.' % room),
        ('OWNER', 'Settings > Pages: deploy from main, root. Custom domain %s (the CNAME file already says %s). Turn on Enforce HTTPS once the certificate is issued.' % (d, d)),
        ('OWNER', 'DNS at the registrar for %s: four A records on the apex (%s) and a CNAME for www to jebbdykstra99.github.io. '
                  'Match the records of an existing live room.' % (d, ', '.join(PAGES_A))),
        ('OWNER', 'Firebase console (project subx-skins): add %s to Authentication > Authorized domains, and to the App Check reCAPTCHA domain list if the room uses it.' % d),
        seed,
        ('AGENT', 'Data PR (separate, after the owner has the domain list): add the rooms.json entry (status blocked), run `python3 tools/stamp.py --room %s --repo-dir <checkout> --dry-run --force-blocked`, '
                  'then both clearances (Key 1, Key 2) on the exact head.' % room),
        ('OWNER', 'Merge the data PR, flip the entry from blocked to ready in a reviewed commit, run the stamp workflow for %s.' % room),
        ('OWNER', 'Check https://%s/ end to end: certificate covers the apex and www, site.json loads, sign-up and sign-in on %s, one post, one report, takedown path. '
                  'Preview (noindex) stays on until the owner lifts it.' % (d, 'the room' if r['accountsOpen'] else 'the room (accounts are CLOSED by plan, so only the closed note and guest reads)')),
        ('OWNER', 'Hub listing and Featured Today stay untouched until a verified featCard exists%s; the hub deploy (target hub, site subx-hub) is the owner\'s own step.'
                  % (' (this row has one recorded)' if r.get('featuredReady') else ' (this row has none)')),
    ]
    return steps


def load_rows(plan_doc, rooms, batch):
    if not isinstance(plan_doc, dict) or plan_doc.get('schema') != SI.PLAN_SCHEMA or plan_doc.get('valid') is not True:
        return [], ['plan is missing, not valid, or not a %s file' % SI.PLAN_SCHEMA]
    rows = plan_doc.get('rooms', [])
    for r in rows:
        if not (SR.DOMAIN_RE.fullmatch(str(r.get('domain'))) and SLUG.fullmatch(str(r.get('room'))) and SLUG.fullmatch(str(r.get('siteId')))):
            return [], ['plan row has a domain, room or siteId in an unexpected shape']
    if bool(rooms) == bool(batch):
        return [], ['pick exactly one of --room SLUG (repeatable) or --batch N']
    if rooms:
        miss = [x for x in rooms if x not in {r['room'] for r in rows}]
        if miss:
            return [], ['not in the plan: ' + ', '.join(miss)]
        return [r for r in rows if r['room'] in rooms], []
    batches = plan_doc.get('batches', [])
    if not 1 <= batch <= len(batches):
        return [], ['--batch must be 1 to %d' % len(batches)]
    return [r for r in rows if r['room'] in batches[batch - 1]], []


def render_md(rows, seed_tool_present=None):
    out = ['# Spin-up checklist (%d room%s)' % (len(rows), '' if len(rows) == 1 else 's'), '',
           'Text only. AGENT steps can be prepared by the team; OWNER steps are live writes or decisions and wait for the owner.', '']
    for r in rows:
        out.append('## %s (%s, siteId %s, accounts %s, %s)' % (r['room'], r['domain'], r['siteId'], 'open' if r['accountsOpen'] else 'closed',
                                                              'preview' if r.get('preview', True) else 'indexable'))
        for i, (who, text) in enumerate(room_steps(r, seed_tool_present), start=1):
            out.append('%d. [ ] **%s** %s' % (i, who, text))
        out.append('')
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Print the go-live checklist for a spin-up batch (no side effects).')
    ap.add_argument('--plan', required=True)
    ap.add_argument('--batch', type=int)
    ap.add_argument('--room', action='append', default=[])
    ap.add_argument('--format', choices=('md', 'json'), default='md')
    a = ap.parse_args(argv)
    if os.path.islink(a.plan) or not os.path.isfile(a.plan):
        print('ERROR: --plan is not a regular file', file=sys.stderr)
        return 2
    rows, errs = load_rows(json.load(open(a.plan, encoding='utf-8')), a.room, a.batch)
    if errs:
        print('\n'.join('ERROR: ' + x for x in errs), file=sys.stderr)
        return 2
    if a.format == 'json':
        print(json.dumps([{'room': r['room'], 'steps': [{'who': w, 'text': t} for w, t in room_steps(r)]} for r in rows], indent=2))
    else:
        print(render_md(rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())
