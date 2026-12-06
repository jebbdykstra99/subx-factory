#!/usr/bin/env python3
"""Room CI gate. Runs from the factory checkout, never from a room script.

Uses the checker's Finding objects and exit code. It does not parse the text
report: a room href that contains a newline and '---' must not hide a later
pii finding.

core_budget_bytes is not a gate flag. The checker uses its own byte cap.
STALE findings fail this process when --fail-on-stale is true.

On a pull request, when the base baseline is missing or empty, the head
baseline must be missing or empty too.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import room_static_check as RSC  # noqa: E402


def load_rows(path: Path | None) -> list[dict] | None:
    """None when the baseline file is absent. [] when it exists and lists nothing."""
    if path is None or not path.is_file():
        return None
    if path.stat().st_size == 0:
        return []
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


def baseline_is_empty(rows: list[dict] | None) -> bool:
    return not rows


def head_baseline_forbidden(head_rows: list[dict] | None, base_rows: list[dict] | None) -> bool:
    """True when a PR base has no findings and the head baseline adds any."""
    return baseline_is_empty(base_rows) and not baseline_is_empty(head_rows)


def gate_findings(findings: list, head_rows: list[dict], *, fail_on_stale: bool) -> tuple[list, int]:
    """Split checker findings into new failures and baselined warnings.

    STALE and unbaselineable codes always fail. core_budget_bytes is ignored;
    the checker already applied its own cap.
    """
    allowed = counter_of(head_rows)
    seen: Counter = Counter()
    new = []
    warnings = 0
    for finding in findings:
        level = finding.level
        code = finding.code
        msg = finding.msg
        if level == 'note':
            continue
        if level == 'stale':
            if fail_on_stale:
                new.append(finding)
            continue
        if code in RSC.UNBASELINEABLE:
            new.append(finding)
            continue
        key = (code, msg)
        seen[key] += 1
        if seen[key] <= allowed[key]:
            warnings += 1
        else:
            new.append(finding)
    return new, warnings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--room', required=True)
    ap.add_argument('--factory', required=True)
    ap.add_argument('--expect-indexable', default='true')
    ap.add_argument('--fail-on-stale', default='true')
    ap.add_argument('--base', default=None, help='PR base baseline. Missing or empty forbids a head baseline.')
    ap.add_argument('--pull-request', action='store_true', help='enforce the empty-base baseline rule')
    args = ap.parse_args()
    room = Path(args.room)
    factory = Path(args.factory)
    if not (factory / 'tools' / 'room_static_check.py').is_file():
        print('ERROR gate: factory checker is missing')
        return 1
    expect = str(args.expect_indexable).lower() in ('1', 'true', 'yes')
    fail_on_stale = str(args.fail_on_stale).lower() in ('1', 'true', 'yes')
    rc, findings = RSC.run_check(
        room, factory,
        expect_indexable=expect,
        fail_on_stale=fail_on_stale,
        print_report=False,
    )
    head_path = room / '.room_static_baseline.json'
    try:
        head_rows = load_rows(head_path) or []
        on_pr = args.pull_request or args.base is not None
        base_rows = load_rows(Path(args.base)) if args.base else None
        if on_pr and head_baseline_forbidden(head_rows, base_rows):
            print('ERROR baseline: head baseline must be absent or empty when the base has none')
            return 1
        if base_rows:
            base_c = counter_of(base_rows)
            head_c = counter_of(head_rows)
            grown = [k for k in head_c if head_c[k] > base_c[k]]
        else:
            grown = []
    except SystemExit as e:
        print('ERROR gate: %s' % e)
        return 1
    if grown:
        for code, msg in grown:
            print('ERROR baseline: grew %s: %s' % (code, msg))
        return 1
    new, warnings = gate_findings(findings, head_rows, fail_on_stale=fail_on_stale)
    for finding in findings:
        if finding.level == 'note':
            print('NOTE %s: %s' % (finding.code, finding.msg))
    for finding in new:
        # Print the object. A newline inside msg must not stop the loop.
        print('%s %s: %s' % (finding.level.upper(), finding.code, finding.msg))
    print('---')
    print('%d baselined warning(s), %d new finding(s)' % (warnings, len(new)))
    if new or rc:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
