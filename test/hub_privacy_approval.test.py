#!/usr/bin/env python3
"""Fail if the hub privacy page, committed or freshly built, differs from its latest legal approval.

After Legal approves a change, append an entry for the file to docs/LEGAL_APPROVALS.json in the
same commit. The last entry for each file is the current approval. Approval of wording does not
itself authorize publishing.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = "hub/site/privacy.html"
RECORD = "docs/LEGAL_APPROVALS.json"
FIELDS = ("file", "sha256", "approvedBy", "date")


def fail(message):
    print("FAIL privacy approval: " + message, file=sys.stderr)
    sys.exit(1)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key %r" % key)
        result[key] = value
    return result


def current_approval():
    try:
        with open(os.path.join(ROOT, RECORD), encoding="utf-8") as f:
            entries = json.load(f, object_pairs_hook=unique_object)
    except (OSError, ValueError) as e:
        fail("cannot read %s: %s" % (RECORD, e))
    if not isinstance(entries, list):
        fail("%s must be a JSON list of approval entries." % RECORD)
    current = None
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            fail("%s entry %d must be an object." % (RECORD, i))
        if entry.get("file") != FILE:
            continue
        for field in FIELDS:
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                fail("%s entry %d for %s needs a non-empty %r." % (RECORD, i, FILE, field))
        if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            fail("%s entry %d for %s has an invalid sha256." % (RECORD, i, FILE))
        try:
            date = entry["date"]
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
                raise ValueError(date)
            datetime.date.fromisoformat(date)
        except ValueError:
            fail("%s entry %d for %s needs a valid date (YYYY-MM-DD)." % (RECORD, i, FILE))
        current = entry
    if current is None:
        fail("%s has no legal approval for %s." % (RECORD, FILE))
    return current


def check(path, label, approval):
    try:
        with open(path, "rb") as f:
            actual = hashlib.sha256(f.read()).hexdigest()
    except OSError as e:
        fail("cannot read %s: %s" % (label, e))
    if actual != approval["sha256"]:
        fail(
            "%s changed without a matching legal approval.\n"
            "  approved sha256: %s (%s, %s)\n"
            "  actual sha256:   %s\n"
            "Restore the approved privacy page, or get Legal's approval for the new text and append "
            "an entry {file, sha256, approvedBy, date} for %s to %s in the same commit."
            % (label, approval["sha256"], approval["approvedBy"], approval["date"], actual, FILE, RECORD)
        )


def main():
    approval = current_approval()
    check(os.path.join(ROOT, FILE), FILE, approval)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import brand_render
    with tempfile.TemporaryDirectory() as tmp:
        try:
            brand_render.render(out=tmp)
        except Exception as e:
            fail("could not build the hub to verify the privacy page: %s" % e)
        check(os.path.join(tmp, "privacy.html"), "freshly built privacy.html (from hub/src)", approval)
    print("ok   privacy approval: %s and its fresh build match sha256 %s (approved by %s)"
          % (FILE, approval["sha256"], approval["approvedBy"]))


if __name__ == "__main__":
    main()
