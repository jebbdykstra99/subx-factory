#!/usr/bin/env python3
"""Daily Highlights refresh for subx.it (deep audit 2026-12-29, item F).

Rebuilds hub/src/data/highlights.json from posts already published in public rooms, then re-renders hub/site.
Read-only against Firestore (it calls hub/src/build_highlights.py, which only does signed-out public reads).
Never deploys. The scheduled workflow opens a draft pull request; a person reviews and merges it.

Rules (team vote conditions, 2026-12-29):
- Only rooms that are live, not paused, not held (rooms.json highlights:true, not in FEAT_HELD) and that pass the
  licensed-photo gate (feat_photo_gate: featCard license CC0 1.0 or Public Domain (US Gov), or the one approved
  exception gpchat CC BY-SA 2.0).
- Only operator/steward posts (tier "ai"). Member posts are left out as unverified sources.
- Post text is copied as published, never rewritten. No new or AI-written copy.
- Fail safe: if the build fails, any eligible room errors or is unreachable, or no item passes, the files on disk
  are put back exactly as they were (the last good snapshot) and the script exits 0 with changed=false.
- Idempotent: if the kept items are the same as the current snapshot (ignoring the "generated" time), nothing is
  written, so a second run on the same day makes no diff and opens no pull request.
- Only hub/src/data/highlights.json, its rendered copy hub/site/highlights.json and the ?v= cache stamps in hub/site
  may change. Every other file the build touches (rooms.json, rail.json, stories.json, templates/index.html) is restored.

Usage: python3 tools/hub_highlights_refresh.py [--dry-run] [--builder PATH]
"""
import argparse, importlib.util, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(ROOT, 'hub')
SRC = os.path.join(HUB, 'src')
DATA = os.path.join(SRC, 'data')
HIGHLIGHTS = os.path.join(DATA, 'highlights.json')
SITE_HIGHLIGHTS = os.path.join(HUB, 'site', 'highlights.json')

def hub_files():
    out = []
    for base in (os.path.join(HUB, 'src'), os.path.join(HUB, 'site')):
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d != '__pycache__']
            for f in files:
                out.append(os.path.join(root, f))
    return out


def normalized(data):
    if data is None:
        return None
    data = re.sub(rb'([?&])v=[0-9a-f]{10}', rb'\1v=STAMP', data)
    return re.sub(rb'"sha256": "[0-9a-f]{64}"', b'"sha256": "STAMP"', data)


def unexpected_changes(snap):
    bad = []
    for p in sorted(set(snap) | set(hub_files())):
        now = open(p, 'rb').read() if os.path.exists(p) else None
        before = snap.get(p)
        if now == before or p in (HIGHLIGHTS, SITE_HIGHLIGHTS):
            continue
        if p.startswith(os.path.join(HUB, 'site') + os.sep) and now is not None and before is not None and normalized(now) == normalized(before):
            continue
        bad.append(os.path.relpath(p, ROOT))
    return bad


def load_builder():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('build_highlights', os.path.join(SRC, 'build_highlights.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def eligible_rooms(bh):
    """Room ids that may appear in Highlights: live, unheld, not paused, with licensed imagery."""
    rooms = json.load(open(os.path.join(SRC, 'rooms.json'), encoding='utf-8'))['rooms']
    copies = bh._copy_targets()
    ok, why = set(), {}
    for s in rooms:
        rid = s.get('room')
        if s.get('status') != 'live':
            why[rid] = 'not live'; continue
        if rid in bh.PAUSED:
            why[rid] = 'paused'; continue
        if rid in bh.FEAT_HELD or not s.get('highlights'):
            why[rid] = 'held'; continue
        if s.get('partner') or bh.feat_excluded(rid, s.get('name')):
            why[rid] = 'excluded'; continue
        problems = bh.feat_photo_gate(rid, s, copies)
        # Highlights need a verified featCard; a heroImages list alone does not prove a license.
        if not isinstance(s.get('featCard'), dict):
            problems = problems or ['%s: no verified featCard' % rid]
        if problems:
            why[rid] = 'no licensed imagery: ' + '; '.join(problems); continue
        ok.add(rid)
    return ok, why


def item_ok(it, ok_rooms):
    if not isinstance(it, dict):
        return 'not an object'
    if it.get('room') not in ok_rooms:
        return 'room not eligible'
    if it.get('tier') != 'ai':
        return 'not an operator/steward post (unverified source)'
    if not isinstance(it.get('text'), str) or not it['text'].strip():
        return 'empty text'
    if not isinstance(it.get('postId'), str) or not it['postId']:
        return 'no postId'
    return None


def same_items(a, b):
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


def snapshot(paths):
    return {p: (open(p, 'rb').read() if os.path.exists(p) else None) for p in paths}


def restore(snap, keep=()):
    for p in set(hub_files()) - set(snap):
        os.remove(p)
    for p, data in snap.items():
        if p in keep:
            continue
        if data is None:
            if os.path.exists(p):
                os.remove(p)
        elif not os.path.exists(p) or open(p, 'rb').read() != data:
            with open(p, 'wb') as fh:
                fh.write(data)


def out(changed, reason):
    print('highlights refresh: changed=%s: %s' % ('true' if changed else 'false', reason))
    gh = os.environ.get('GITHUB_OUTPUT')
    if gh:
        with open(gh, 'a') as fh:
            fh.write('changed=%s\n' % ('true' if changed else 'false'))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true', help='decide, print, and leave every file as it was')
    ap.add_argument('--builder', default=os.path.join(SRC, 'build_highlights.py'))
    a = ap.parse_args()

    snap = snapshot(hub_files())
    old = json.loads(snap[HIGHLIGHTS].decode('utf-8'))
    bh = load_builder()
    ok_rooms, why = eligible_rooms(bh)
    for rid in sorted(why):
        print('  skip %-16s %s' % (rid, why[rid]))

    try:
        proc = subprocess.run([sys.executable, a.builder], cwd=ROOT, capture_output=True, text=True, timeout=900)
    except Exception as e:
        restore(snap)
        return out(False, 'build did not run (%s); kept the last good snapshot' % e)
    report = proc.stdout + proc.stderr
    if proc.returncode != 0:
        restore(snap)
        return out(False, 'build failed (exit %d); kept the last good snapshot' % proc.returncode)

    # Any eligible room that errored or was unreachable means a partial read: keep the last good snapshot.
    # Only the final highlights report counts; the earlier stories report is discarded by this refresh anyway.
    bad = []
    lines = report.splitlines()
    starts = [i for i, l in enumerate(lines) if l.startswith('highlights: ')]
    start = starts[-1] if starts else 0
    for i, line in enumerate(lines):
        if line.startswith('highlights-error: '):
            rid = line.split(': ', 1)[1].strip()
            if rid in ok_rooms:
                bad.append(rid)
            continue
        if i < start:
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[0] in ok_rooms and ('error' in line or 'not live' in line or 'kill check failed' in line):
            bad.append(parts[0])
    try:
        new = json.load(open(HIGHLIGHTS, encoding='utf-8'))
        items = new['items']
        assert isinstance(items, list)
        assert re.match(r'^\d{4}-', str(new.get('generated', ''))), 'missing generated time'
    except Exception as e:
        restore(snap)
        return out(False, 'build wrote unreadable highlights (%s); kept the last good snapshot' % e)
    if bad:
        restore(snap)
        return out(False, 'rooms with errors: %s; kept the last good snapshot' % ', '.join(sorted(set(bad))))

    kept, dropped = [], {}
    seen = set()
    for it in items:
        reason = item_ok(it, ok_rooms)
        if not reason and it['postId'] in seen:
            reason = 'duplicate'
        if reason:
            dropped[reason] = dropped.get(reason, 0) + 1
            continue
        seen.add(it['postId'])
        kept.append(it)
    for k in sorted(dropped):
        print('  dropped %d: %s' % (dropped[k], k))

    if not kept:
        restore(snap)
        return out(False, 'no item passed the refresh rules; kept the last good snapshot')
    if same_items(kept, old.get('items')):
        restore(snap)
        return out(False, 'items unchanged (%d); snapshot kept byte for byte' % len(kept))

    counts = {}
    for it in kept:
        counts[it['room']] = counts.get(it['room'], 0) + 1
    new['items'] = kept
    new['counts'] = counts
    with open(HIGHLIGHTS, 'w', encoding='utf-8') as fh:
        json.dump(new, fh, indent=1, ensure_ascii=False)
    # Put back everything except the new highlights, then render hub/site from it.
    restore(snap, keep=(HIGHLIGHTS,))
    try:
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'brand_render.py')], cwd=ROOT, capture_output=True, text=True)
        rendered = r.returncode == 0
    except Exception:
        rendered = False
    if not rendered:
        restore(snap)
        return out(False, 'render failed; kept the last good snapshot')
    extra = unexpected_changes(snap)
    if extra:
        restore(snap)
        return out(False, 'unexpected changes (%s); kept the last good snapshot' % ', '.join(extra[:10]))
    if a.dry_run:
        restore(snap)
        return out(False, 'dry run: %d items would replace %d; files left as they were' % (len(kept), len(old.get('items', []))))
    return out(True, '%d items from %d rooms replace %d items' % (len(kept), len(counts), len(old.get('items', []))))


if __name__ == '__main__':
    sys.exit(main())
