import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from tutela.settings import (find_project_root, get_path,  # noqa: E402
                             load_effective_settings)


class SettingsFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.home = root / "home"
        self.project = root / "proj"
        self.managed = root / "managed"
        for d in (self.home / ".claude", self.project / ".claude"):
            d.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, path: Path, data) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data))

    def user(self, data):
        self.write(self.home / ".claude" / "settings.json", data)

    def proj(self, data):
        self.write(self.project / ".claude" / "settings.json", data)

    def local(self, data):
        self.write(self.project / ".claude" / "settings.local.json", data)

    def load(self):
        return load_effective_settings(self.home / ".claude", self.project, self.project,
                                       self.home, self.managed)


class TestMerge(SettingsFixture):
    def test_precedence_managed_wins(self):
        self.user({"cleanupPeriodDays": 30})
        self.write(self.managed / "managed-settings.json", {"cleanupPeriodDays": 7})
        s, problems = self.load()
        self.assertEqual(s["cleanupPeriodDays"], 7)
        self.assertEqual(problems, [])

    def test_local_beats_project_and_user(self):
        self.user({"permissions": {"defaultMode": "default"}})
        self.proj({"permissions": {"defaultMode": "plan"}})
        self.local({"permissions": {"defaultMode": "acceptEdits"}})
        s, _ = self.load()
        self.assertEqual(get_path(s, "permissions.defaultMode"), "acceptEdits")

    def test_deny_union(self):
        self.user({"permissions": {"deny": ["Read(~/.ssh/**)"]}})
        self.local({"permissions": {"deny": ["Read(**/.env)", "Read(~/.ssh/**)"]}})
        s, _ = self.load()
        self.assertEqual(get_path(s, "permissions.deny"),
                         ["Read(~/.ssh/**)", "Read(**/.env)"])

    def test_denyread_union(self):
        self.user({"sandbox": {"filesystem": {"denyRead": ["~/Documents"]}}})
        self.local({"sandbox": {"enabled": True,
                                "filesystem": {"denyRead": ["~/Desktop"]}}})
        s, _ = self.load()
        self.assertEqual(get_path(s, "sandbox.filesystem.denyRead"),
                         ["~/Documents", "~/Desktop"])
        self.assertTrue(get_path(s, "sandbox.enabled"))

    def test_env_merge_per_var(self):
        self.user({"env": {"A": "1", "B": "1"}})
        self.proj({"env": {"B": "2"}})
        s, _ = self.load()
        self.assertEqual(s["env"], {"A": "1", "B": "2"})

    def test_managed_dropins_alphabetical(self):
        self.write(self.managed / "managed-settings.json", {"cleanupPeriodDays": 9})
        self.write(self.managed / "managed-settings.d" / "20-b.json", {"cleanupPeriodDays": 3})
        self.write(self.managed / "managed-settings.d" / "10-a.json", {"cleanupPeriodDays": 5})
        s, _ = self.load()
        self.assertEqual(s["cleanupPeriodDays"], 3)

    def test_malformed_json_reported(self):
        self.user({"cleanupPeriodDays": 30})
        self.local("{not json")
        s, problems = self.load()
        self.assertEqual(len(problems), 1)
        self.assertIn("settings.local.json", problems[0])
        self.assertEqual(s["cleanupPeriodDays"], 30)

    def test_missing_files_ok(self):
        s, problems = self.load()
        self.assertEqual(s, {})
        self.assertEqual(problems, [])

    def test_get_path_default(self):
        self.assertEqual(get_path({}, "a.b.c", []), [])
        self.assertIsNone(get_path({"a": 1}, "a.b"))


class TestProjectRoot(unittest.TestCase):
    def test_project_root_git(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "repo"
            sub = root / "a" / "b"
            sub.mkdir(parents=True)
            (root / ".git").mkdir()
            self.assertEqual(find_project_root(sub), root.resolve())

    def test_project_root_fallback_cwd(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "x"
            d.mkdir()
            self.assertEqual(find_project_root(d), d.resolve())


if __name__ == "__main__":
    unittest.main()
