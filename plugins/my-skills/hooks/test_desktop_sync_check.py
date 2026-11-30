#!/usr/bin/env python3
"""Tests for desktop_sync_check.py. Run: python3 test_desktop_sync_check.py

Each test builds a throwaway git repo with a plugin.json history and a fake desktop rpm folder.
"""
import json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "desktop_sync_check.py")
DAY = 86400
T0 = 1_796_000_000  # a fixed epoch so commit times and "now" are under the test's control


def dump(obj, path):
    with open(path, "w") as f:
        json.dump(obj, f)


class DesktopSync(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="desktop-sync-test-")
        self.clones = os.path.join(self.root, "clones")
        self.repo = os.path.join(self.clones, "claude-skills")
        self.rpm_root = os.path.join(self.root, "sessions")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")

    def tearDown(self):
        shutil.rmtree(self.root)

    def git(self, *args, when=T0):
        env = dict(os.environ, GIT_AUTHOR_DATE=f"@{when}", GIT_COMMITTER_DATE=f"@{when}",
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "-C", self.repo, *args], env=env, check=True, capture_output=True)

    def commit_version(self, plugin, version, when):
        d = os.path.join(self.repo, "plugins", plugin, ".claude-plugin")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "plugin.json"), "w") as f:
            json.dump({"name": plugin, "version": version}, f, indent=2)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"{plugin} {version}", when=when)

    def desktop(self, plugins, marketplace="claude-skills", kind="account_marketplace"):
        rpm = os.path.join(self.rpm_root, "acct", "org", "rpm")
        entries = []
        for i, (name, version) in enumerate(plugins.items()):
            pid = f"plugin_{i}"
            entries.append({"id": pid, "name": name, "marketplaceName": marketplace,
                            "marketplaceKind": kind})
            if version is not None:
                d = os.path.join(rpm, pid, ".claude-plugin")
                os.makedirs(d)
                dump({"name": name, "version": version}, os.path.join(d, "plugin.json"))
        os.makedirs(rpm, exist_ok=True)
        dump({"plugins": entries}, os.path.join(rpm, "manifest.json"))

    def run_hook(self, now, **extra):
        env = dict(os.environ, DESKTOP_RPM_ROOT=self.rpm_root, SKILLS_CLONES=self.clones, SKILLS_REF="main",
                   DESKTOP_SYNC_NOW=str(now), **extra)
        r = subprocess.run([sys.executable, HOOK], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_silent_when_current(self):
        self.commit_version("my-skills", "1.0.2", T0)
        self.desktop({"my-skills": "1.0.2"})
        self.assertEqual(self.run_hook(T0 + 10 * DAY), "")

    def test_silent_inside_the_grace_window(self):
        self.commit_version("my-skills", "1.0.1", T0)
        self.commit_version("my-skills", "1.0.2", T0 + 3 * DAY)
        self.desktop({"my-skills": "1.0.1"})
        self.assertEqual(self.run_hook(T0 + 3 * DAY + 3600 * 5), "")

    def test_reports_a_lag_past_a_day_measured_from_the_first_bump(self):
        self.commit_version("my-skills", "1.0.1", T0)
        self.commit_version("my-skills", "1.0.2", T0 + DAY)      # main leaves 1.0.1 here
        self.commit_version("my-skills", "1.0.3", T0 + 2 * DAY)
        self.desktop({"my-skills": "1.0.1"})
        out = self.run_hook(T0 + DAY + 30 * 3600)
        self.assertIn("my-skills is 1.0.1 in the desktop app but 1.0.3 on main", out)
        self.assertIn("30 hours ago", out)

    def test_threshold_comes_from_env(self):
        self.commit_version("my-skills", "1.0.1", T0)
        self.commit_version("my-skills", "1.0.2", T0 + DAY)
        self.desktop({"my-skills": "1.0.1"})
        self.assertIn("1.0.2 on main", self.run_hook(T0 + DAY + 7200, DESKTOP_SYNC_LAG_HOURS="1"))

    def test_checks_every_plugin_from_the_marketplace(self):
        self.commit_version("my-skills", "1.0.1", T0)
        self.commit_version("extras", "1.0.1", T0)
        self.commit_version("extras", "1.0.2", T0 + DAY)
        self.desktop({"my-skills": "1.0.1", "extras": "1.0.1"})
        out = self.run_hook(T0 + 5 * DAY)
        self.assertIn("extras is 1.0.1", out)
        self.assertNotIn("my-skills is", out)

    def test_ignores_other_marketplaces_and_unknown_plugins(self):
        self.commit_version("my-skills", "1.0.2", T0 + DAY)
        self.desktop({"design": "0.1.0"}, marketplace="knowledge-work-plugins")  # no clone of it here
        self.assertEqual(self.run_hook(T0 + 9 * DAY), "")
        shutil.rmtree(self.rpm_root)
        self.desktop({"my-skills": "0.9.0"}, kind="anthropic_catalog")  # not a repo you added
        self.assertEqual(self.run_hook(T0 + 9 * DAY), "")
        shutil.rmtree(self.rpm_root)
        self.desktop({"not-in-repo": "0.1.0"})
        self.assertEqual(self.run_hook(T0 + 9 * DAY), "")

    def test_reports_a_version_main_never_had(self):
        self.commit_version("my-skills", "1.0.5", T0)
        self.desktop({"my-skills": "0.9.0"})
        self.assertIn("not in main's history", self.run_hook(T0 + DAY))

    def test_reports_an_unreadable_synced_copy(self):
        self.commit_version("my-skills", "1.0.5", T0)
        self.desktop({"my-skills": None})
        self.assertIn("my-skills is unreadable", self.run_hook(T0 + DAY))

    def test_silent_without_the_desktop_app_or_the_repo(self):
        self.commit_version("my-skills", "1.0.5", T0)
        self.assertEqual(self.run_hook(T0 + 9 * DAY), "")  # no rpm folder, as on CI
        self.desktop({"my-skills": "0.9.0"})
        shutil.rmtree(os.path.join(self.repo, ".git"))
        self.assertEqual(self.run_hook(T0 + 9 * DAY), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
