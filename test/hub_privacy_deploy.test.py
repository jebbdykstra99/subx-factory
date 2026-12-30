#!/usr/bin/env python3
"""Offline tests for the hub privacy deployment checks. Never deploys."""
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


post = load("postdeploy_privacy", ROOT / "scripts" / "postdeploy-privacy-check")
pin = load("privacy_approval", ROOT / "test" / "hub_privacy_approval.test.py")


class DeploymentChecks(unittest.TestCase):
    def setUp(self):
        self.data = b"<html>approved privacy page</html>"
        self.expected = hashlib.sha256(self.data).hexdigest()

    def verify(self, fetcher, attempts=1):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return post.verify(self.expected, attempts=attempts, delay=0,
                               fetcher=fetcher, sleep=lambda _: None)

    def test_firebase_hook(self):
        hosting = json.loads((ROOT / "hub" / "firebase.json").read_text())["hosting"]
        self.assertEqual(hosting["target"], "hub")
        self.assertEqual(hosting["public"], "site")
        self.assertEqual(hosting["predeploy"], ["python3 predeploy-privacy.py"])

    def test_live_match_and_mismatch(self):
        self.assertEqual(post.URL, "https://subx.it/privacy.html")
        self.assertEqual(self.verify(lambda: (self.data, post.URL)), 0)
        self.assertEqual(self.verify(lambda: (self.data + b" ", post.URL)), 1)

    def test_network_failure_and_retry(self):
        def unavailable():
            raise OSError("network unavailable")
        self.assertEqual(self.verify(unavailable), 1)
        responses = [(b"old page", post.URL), (self.data, post.URL)]
        self.assertEqual(self.verify(lambda: responses.pop(0), attempts=2), 0)

    def test_redirects_stay_on_site(self):
        post.check_url("https://subx.it/privacy.html")
        for url in ("http://subx.it/privacy.html", "https://example.com/privacy.html"):
            with self.assertRaises(ValueError):
                post.check_url(url)

    def test_predeploy_checks_actual_staged_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            staged = Path(tmp) / "hub"
            (staged / "site").mkdir(parents=True)
            shutil.copyfile(ROOT / "hub" / "predeploy-privacy.py", staged / "predeploy-privacy.py")
            page = staged / "site" / "privacy.html"
            shutil.copyfile(ROOT / pin.FILE, page)
            env = dict(os.environ, RESOURCE_DIR=str(staged / "site"), SUBX_PRIVACY_SOURCE=str(ROOT))

            def run(environment):
                return subprocess.run([sys.executable, "predeploy-privacy.py"], cwd=str(staged),
                                      env=environment, capture_output=True, text=True)

            good = run(env)
            self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
            page.write_bytes(page.read_bytes() + b"\n")
            bad = run(env)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn(str(page), bad.stderr)
            env.pop("SUBX_PRIVACY_SOURCE")
            missing = run(env)
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("SUBX_PRIVACY_SOURCE", missing.stderr)


if __name__ == "__main__":
    unittest.main()
