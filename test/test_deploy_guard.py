#!/usr/bin/env python3
"""tools/deploy.sh guard tests (agent-environment guardrail, Dec 19 2026).

Proves the safe deploy wrapper fails closed, using --dry-run only so Firebase is
never called:
  * hub --dry-run passes and names the hosting:hub command.
  * skins-live --dry-run passes when the public folder has firebase-web-config.json.
  * skins-live --dry-run is REFUSED when firebase-web-config.json is missing
    (the Nov 11, 2026 footgun that broke sign-in on every room), empty, or invalid,
    when robots.txt is missing, and when the CORS header for that file is gone.
  * unknown or missing modes are usage errors.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPLOY = os.path.join(ROOT, "tools", "deploy.sh")
LIVE_SKINS = "/workspace/subx/console/hosting-live"


def run(*args, env=None):
    e = dict(os.environ)
    e.pop("SUBX_SKINS_HOSTING_DIR", None)
    if env:
        e.update(env)
    return subprocess.run(["bash", DEPLOY, *args], cwd=ROOT, env=e,
                          capture_output=True, text=True, timeout=60)


class DeployGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="deploy-guard-")
        self.skins = os.path.join(self.tmp, "hosting-live")
        os.makedirs(os.path.join(self.skins, "public"))
        with open(os.path.join(self.skins, "firebase.json"), "w") as f:
            json.dump({"hosting": {"site": "subx-skins", "public": "public", "headers": [
                {"source": "/firebase-web-config.json",
                 "headers": [{"key": "Access-Control-Allow-Origin", "value": "*"}]}]}}, f)
        self.write("index.html", "<!doctype html><title>console</title>")
        self.write("robots.txt", "User-agent: *\nDisallow: /\n")
        self.write("firebase-web-config.json", json.dumps(
            {"apiKey": "public-web-key", "authDomain": "example.firebaseapp.com", "projectId": "example"}))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text):
        with open(os.path.join(self.skins, "public", name), "w") as f:
            f.write(text)

    def skins_run(self, *extra):
        return run("skins-live", "--dry-run", "--dir", self.skins, *extra)

    def test_script_is_executable(self):
        self.assertTrue(os.access(DEPLOY, os.X_OK), "tools/deploy.sh must be chmod +x")

    def test_hub_dry_run_passes(self):
        p = run("hub", "--dry-run")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("firebase deploy --only hosting:hub --project subx-skins", p.stdout)
        self.assertIn("DRY RUN", p.stdout)

    def test_skins_live_dry_run_passes_when_config_present(self):
        p = self.skins_run()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("firebase deploy --only hosting --project subx-skins", p.stdout)

    def test_skins_live_env_dir(self):
        p = run("skins-live", "--dry-run", env={"SUBX_SKINS_HOSTING_DIR": self.skins})
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_skins_live_refuses_when_config_missing(self):
        os.remove(os.path.join(self.skins, "public", "firebase-web-config.json"))
        p = self.skins_run()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("REFUSED", p.stderr)
        self.assertIn("firebase-web-config.json", p.stderr)
        self.assertIn("Nov 11, 2026", p.stderr)
        self.assertNotIn("would run", p.stdout)

    def test_skins_live_refuses_when_config_empty_or_invalid(self):
        self.write("firebase-web-config.json", "")
        self.assertEqual(self.skins_run().returncode, 1)
        self.write("firebase-web-config.json", "{not json")
        self.assertEqual(self.skins_run().returncode, 1)
        self.write("firebase-web-config.json", json.dumps({"projectId": "example"}))
        self.assertEqual(self.skins_run().returncode, 1)

    def test_skins_live_refuses_index_only_folder(self):
        os.remove(os.path.join(self.skins, "public", "firebase-web-config.json"))
        os.remove(os.path.join(self.skins, "public", "robots.txt"))
        p = self.skins_run()
        self.assertEqual(p.returncode, 1)
        self.assertIn("robots.txt", p.stderr)

    def test_skins_live_refuses_without_cors_header(self):
        with open(os.path.join(self.skins, "firebase.json"), "w") as f:
            json.dump({"hosting": {"site": "subx-skins", "public": "public"}}, f)
        p = self.skins_run()
        self.assertEqual(p.returncode, 1)
        self.assertIn("Access-Control-Allow-Origin", p.stderr)

    def test_skins_live_refuses_missing_dir_or_firebase_json(self):
        p = run("skins-live", "--dry-run", "--dir", os.path.join(self.tmp, "nope"))
        self.assertEqual(p.returncode, 1)
        os.remove(os.path.join(self.skins, "firebase.json"))
        self.assertEqual(self.skins_run().returncode, 1)

    def test_usage_errors(self):
        self.assertEqual(run("--dry-run").returncode, 2)
        self.assertEqual(run("everything", "--dry-run").returncode, 2)
        self.assertEqual(run("hub", "skins-live", "--dry-run").returncode, 2)

    @unittest.skipUnless(os.path.isdir(LIVE_SKINS), "box hosting-live folder not present")
    def test_real_hosting_live_folder_passes_dry_run(self):
        p = run("skins-live", "--dry-run", "--dir", LIVE_SKINS)
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
