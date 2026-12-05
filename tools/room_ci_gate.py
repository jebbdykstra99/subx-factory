#!/usr/bin/env python3
"""Room CI gate. Runs from the factory checkout, never from a room script.

Fails on a stale shell pin, the legal-bar lint, noindex, pii, path, lock,
budget and minAge. Other findings listed in .room_static_baseline.json are
warnings. The baseline may only shrink against the base branch copy.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import room_static_check as RSC  # noqa: E402

LINE_RE = re.compile(r'^(ERROR|STALE|NOTE) ([A-Za-z0-9_.-]+): (.*)')


def parse_report(text: str) -> list[tuple[str, str, str]]:
    out = []
    for line in text.splitlines():
        if line.startswith('---'):
            break
        m = LINE_RE.match(line)
        if m:
            out.append((m.group(1), m.group(2), m.group(3)))
    return out


def load_rows(path: Path | None) -> list[dict] | None:
    if path is None or not path.is_file() or path.stat().st_size == 0:
        return None
    doc = json.loads(path.read_text(encoding='utf-8'))
    rows = doc.get('findings') if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        raise SystemExit('baseline findings must be a list: %s' % path)
    return rows


def row_key(row: dict) -> tuple[str, str]:
    code = row.get('code')
    msg = row.get('msg')
    if not isinstance(code, str) or not isinstance(msg, str):
        raise SystemExit('baseline finding needs code and msg')
    if code in RSC.UNBASELINEABLE:
        raise SystemExit('baseline cannot waive %s' % code)
    return code, msg


def counter_of(rows: list[dict]) -> Counter:
    c: Counter = Counter()
    for row in rows:
        c[row_key(row)] += 1
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--room', required=True)
    ap.add_argument('--factory', required=True)
    ap.add_argument('--expect-indexable', default='true')
    ap.add_argument('--fail-on-stale', default='true')
    ap.add_argument('--base', default=None, help='baseline file from the base branch, if it exists')
    args = ap.parse_args()
    room = Path(args.room)
    factory = Path(args.factory)
    checker = factory / 'tools' / 'room_static_check.py'
    if not checker.is_file():
        print('ERROR gate: factory checker is missing')
        return 1
    # A room-local gate script is never executed. The checker path is the factory file.
    proc = subprocess.run(
        [sys.executable, str(checker),
         '--room', str(room),
         '--factory', str(factory),
         '--expect-indexable', args.expect_indexable,
         '--fail-on-stale', args.fail_on_stale],
        capture_output=True, text=True, check=False,
    )
    if '---' not in (proc.stdout or ''):
        sys.stdout.write(proc.stdout or '')
        sys.stderr.write(proc.stderr or '')
        print('ERROR gate: room_static_check did not finish')
        return 1
    findings = parse_report(proc.stdout)
    head_path = room / '.room_static_baseline.json'
    try:
        head_rows = load_rows(head_path) or []
        base_rows = load_rows(Path(args.base)) if args.base else None
        if base_rows is not None:
            base_c = counter_of(base_rows)
            head_c = counter_of(head_rows)
            grown = [k for k in head_c if head_c[k] > base_c[k]]
        else:
            base_c = None
            head_c = None
            grown = []
    except SystemExit as e:
        print('ERROR gate: %s' % e)
        return 1
    if grown and base_c is not None and head_c is not None:
        for code, msg in grown:
            print('ERROR baseline: grew %s (%s -> %s): %s' % (code, base_c[(code, msg)], head_c[(code, msg)], msg))
        return 1
    allowed = counter_of(head_rows)
    seen: Counter = Counter()
    new = []
    warnings = 0
    for level, code, msg in findings:
        if level == 'NOTE':
            print('NOTE %s: %s' % (code, msg))
            continue
        guarded = level == 'STALE' or code in RSC.UNBASELINEABLE
        if guarded:
            new.append((level if level == 'STALE' else 'ERROR', code, msg))
            continue
        key = (code, msg)
        seen[key] += 1
        if seen[key] <= allowed[key]:
            warnings += 1
            print('WARN %s: %s' % (code, msg))
        else:
            new.append(('ERROR', code, msg))
    for level, code, msg in new:
        print('%s %s: %s' % (level, code, msg))
    print('---')
    print('%d baselined warning(s), %d new finding(s)' % (warnings, len(new)))
    return 1 if new else 0


if __name__ == '__main__':
    sys.exit(main())
