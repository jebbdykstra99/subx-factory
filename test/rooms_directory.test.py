#!/usr/bin/env python3
"""Held, paused, and preview-locked rooms stay out of factory/rooms-directory.json."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'hub', 'src'))
import build_highlights as BH  # noqa: E402

fails = 0


def ok(cond, msg):
    global fails
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails += 1


def load(*parts):
    return json.load(open(os.path.join(ROOT, *parts), encoding='utf-8'))


def excluded_ids():
    """Room ids that PRODUCT.md keeps out of the public More rooms card."""
    out = {'boyfriendchat'}  # held: preview hold (build_highlights.FEAT_HELD)
    out |= set(BH.PAUSED)
    out |= set(BH.FEAT_HELD)
    for room in load('hub', 'src', 'rooms.json').get('rooms') or []:
        rid = room.get('room')
        if not rid:
            continue
        if room.get('status') == 'paused' or room.get('hold'):
            out.add(rid)
    for room in load('rooms.json').get('rooms') or []:
        rid = room.get('room')
        if not rid:
            continue
        patch = room.get('sitePatch') or {}
        notes = (room.get('notes') or '').lower()
        if patch.get('preview') is True or 'preview lock' in notes:
            out.add(rid)
        if room.get('status') in ('paused', 'hold', 'held'):
            out.add(rid)
    return out


factory = open(os.path.join(ROOT, 'factory', 'rooms-directory.json'), 'rb').read()
hub_src = open(os.path.join(ROOT, 'hub', 'src', 'data', 'rooms-directory.json'), 'rb').read()
hub_site = open(os.path.join(ROOT, 'hub', 'site', 'rooms-directory.json'), 'rb').read()
ok(factory == hub_src == hub_site, 'rooms-directory.json is byte-identical in factory/, hub/src/data and hub/site')

doc = json.loads(factory)
ids = [r.get('id') for r in doc.get('rooms') or []]
ok(ids and len(ids) == len(set(ids)), 'rooms-directory.json has unique room ids')
ok('boyfriendchat' not in ids, 'paused/held boyfriendchat is not listed in rooms-directory.json')

blocked = excluded_ids()
present = sorted(set(ids) & blocked)
ok(not present, 'rooms-directory.json lists no paused, hold, or preview-locked rooms'
   + (('; found: ' + ', '.join(present)) if present else ''))

for rid in ('upsetchat', 'faachat', 'praychat', 'boozechat',
            'airlineschat', 'amachat', 'atmchat', 'behindtheblackwall'):
    ok(rid not in ids, '%s stays out of rooms-directory.json' % rid)

print('\n%d failure(s)' % fails)
sys.exit(1 if fails else 0)
