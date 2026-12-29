#!/usr/bin/env python3
"""Lock the legal approval schema and require the approval record to remain append-only."""
import argparse
import copy
import io
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pin = load("privacy_approval", ROOT / "test" / "hub_privacy_approval.test.py")


def fail(message):
    raise RuntimeError(message)


def git(root, *args):
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if p.returncode:
        fail("git %s failed: %s" % (" ".join(args), p.stderr.strip()))
    return p.stdout.strip()


def approvals_at(root, commit):
    if not git(root, "ls-tree", "--name-only", commit, "--", pin.RECORD):
        return []
    text = subprocess.run(
        ["git", "-C", str(root), "show", commit + ":" + pin.RECORD],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(text, object_pairs_hook=pin.unique_object)
    if not isinstance(data, list):
        fail("%s at %s is not a JSON list." % (pin.RECORD, commit))
    return data


def assert_prefix(previous, current, label):
    if len(current) < len(previous) or current[:len(previous)] != previous:
        fail("%s must be append-only: an approval entry from %s was edited, reordered, or removed. "
             "Restore the previous entries and append a new entry for any change." % (pin.RECORD, label))


def verify_history(root, base=None, env=None):
    env = os.environ if env is None else env
    root = Path(root)
    if env.get("GITHUB_ACTIONS") == "true" and git(root, "rev-parse", "--is-shallow-repository") != "false":
        fail("full Git history is required to verify append-only approvals.")
    current = pin.parse_approvals((root / pin.RECORD).read_text(encoding="utf-8"))

    if base is None:
        branch = env.get("GITHUB_BASE_REF") or "main"
        candidates = ["refs/remotes/origin/" + branch]
        if env.get("GITHUB_ACTIONS") != "true":
            candidates.append("refs/heads/" + branch)
        for candidate in candidates:
            p = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet",
                                candidate + "^{commit}"], capture_output=True, text=True)
            if p.returncode == 0:
                base = candidate
                break
        if base is None:
            fail("cannot find the base branch %s. Fetch origin %s and retry." % (branch, branch))

    base_commit = git(root, "rev-parse", "--verify", base + "^{commit}")
    merge_base = git(root, "merge-base", "HEAD", base_commit)
    commits = [merge_base, base_commit, git(root, "rev-parse", "HEAD")]

    before = env.get("PRIVACY_APPROVAL_BEFORE", "")
    if before and set(before) != {"0"}:
        commits.append(git(root, "rev-parse", "--verify", before + "^{commit}"))

    # Protect entries already committed on this branch, including before the record first reaches main.
    commits.extend(git(root, "log", "--full-history", "-m", "--format=%H", "HEAD", "--", pin.RECORD).splitlines())

    for commit in dict.fromkeys(commits):
        assert_prefix(approvals_at(root, commit), current, commit[:12])
    return current


class ApprovalRules(unittest.TestCase):
    def setUp(self):
        self.first = {
            "file": pin.FILE,
            "sha256": "a" * 64,
            "approvedBy": "Legal reviewer",
            "date": "2026-12-29",
        }
        self.second = dict(self.first, sha256="b" * 64, note="Only a shared asset cache value changed.")

    def rejected(self, entries):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            pin.parse_approvals(json.dumps(entries))

    def test_repository_schema(self):
        entries = pin.load_approvals()
        self.assertTrue(entries)
        for entry in entries:
            self.assertIn(set(entry), [set(pin.FIELDS), set(pin.FIELDS + pin.OPTIONAL_FIELDS)])

    def test_valid_schema(self):
        self.assertEqual(pin.parse_approvals(json.dumps([self.first, self.second])),
                         [self.first, self.second])

    def test_extra_missing_and_invalid_fields(self):
        for extra in ("buildOutput", "html", "content", "rendered", "site"):
            self.rejected([dict(self.first, **{extra: "<html></html>"})])
        for field in pin.FIELDS:
            entry = dict(self.first)
            del entry[field]
            self.rejected([entry])
        for field in pin.FIELDS + pin.OPTIONAL_FIELDS:
            for value in ("", " ", None, 1, [], {}):
                self.rejected([dict(self.first, **{field: value})])
        self.rejected([dict(self.first, file="hub/src/templates/privacy.html")])
        self.rejected([dict(self.first, sha256="invalid")])
        self.rejected([dict(self.first, date="2026-02-30")])
        self.rejected([self.first, dict(self.second, unexpected=True)])
        self.rejected({"entries": [self.first]})
        self.rejected(["entry"])
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            pin.parse_approvals('[{"file":"a","file":"b"}]')

    def test_append_only_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            record = root / pin.RECORD

            def run(*args):
                return git(root, "-c", "user.name=SubX, LLC",
                           "-c", "user.email=2501365+jebbdykstra99@users.noreply.github.com",
                           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args)

            def save(entries, commit=False):
                record.write_text(json.dumps(entries), encoding="utf-8")
                if commit:
                    run("add", pin.RECORD)
                    run("commit", "-qm", "Record approvals")

            run("init", "-q", "-b", "main")
            (root / "README").write_text("initial\n")
            run("add", "README")
            run("commit", "-qm", "Initial")
            run("checkout", "-qb", "feature")
            save([self.first])
            verify_history(root, base="main", env={})  # initial introduction
            save([self.first], commit=True)
            save([self.second])
            with self.assertRaises(RuntimeError):
                verify_history(root, base="main", env={})  # committed branch history also counts
            save([self.first, self.second], commit=True)
            self.assertEqual(verify_history(root, base="main", env={}), [self.first, self.second])
            run("branch", "-f", "main", "HEAD")

            mutations = [
                [],
                [self.second],
                [self.first],
                [self.second, self.first],
                [self.first, self.first],
            ]
            for index in range(2):
                for field in pin.FIELDS + ("note",):
                    changed = copy.deepcopy([self.first, self.second])
                    changed[index][field] = "changed"
                    mutations.append(changed)
            removed_note = copy.deepcopy([self.first, self.second])
            del removed_note[1]["note"]
            mutations.append(removed_note)
            for mutation in mutations:
                assert_prefix_failed = False
                try:
                    assert_prefix([self.first, self.second], mutation, "test")
                except RuntimeError:
                    assert_prefix_failed = True
                self.assertTrue(assert_prefix_failed, mutation)

            save([dict(self.first, approvedBy="Someone else"), self.second])
            with self.assertRaises(RuntimeError):
                verify_history(root, base="main", env={})
            save([self.first, self.second], commit=False)
            record.unlink()
            run("add", pin.RECORD)
            run("commit", "-qm", "Delete approvals")
            save([self.first])
            with self.assertRaises(RuntimeError):
                verify_history(root, base="main", env={})

            third = dict(self.second, sha256="c" * 64)
            save([self.first, self.second, third])
            self.assertEqual(verify_history(root, base="main", env={}),
                             [self.first, self.second, third])
            with self.assertRaises(RuntimeError):
                verify_history(root, base=None, env={"GITHUB_ACTIONS": "true"})

    def test_direct_push_compares_previous_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            git(root, "init", "-q", "-b", "main")
            record = root / pin.RECORD

            def commit(entries):
                record.write_text(json.dumps(entries), encoding="utf-8")
                git(root, "add", pin.RECORD)
                git(root, "-c", "user.name=SubX, LLC",
                    "-c", "user.email=2501365+jebbdykstra99@users.noreply.github.com",
                    "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                    "commit", "-qm", "Record approvals")
                return git(root, "rev-parse", "HEAD")

            before = commit([self.first])
            after = commit([self.second])
            git(root, "update-ref", "refs/remotes/origin/main", after)
            with self.assertRaises(RuntimeError):
                verify_history(root, env={"GITHUB_ACTIONS": "true", "PRIVACY_APPROVAL_BEFORE": before})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", help="base Git revision; defaults to the pull request base or origin/main")
    args = parser.parse_args()
    try:
        current = verify_history(ROOT, base=args.base)
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as e:
        print("FAIL legal approvals: %s" % e, file=sys.stderr)
        return 1
    print("ok   legal approvals: schema is valid and all %d entries preserve previous approvals" % len(current))
    result = unittest.TextTestRunner(verbosity=1).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(ApprovalRules))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
