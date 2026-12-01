import os
import sys
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from tutela.checks import Ctx, read_data_class, run_check  # noqa: E402

TODAY = date(2026, 12, 1)


class CheckFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name).resolve()
        self.home = root / "home"
        self.project = root / "proj"
        self.home.mkdir()
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def ctx(self, settings=None, env=None, profile=None):
        return Ctx(home=self.home, project=self.project, platform="darwin",
                   env=env or {}, settings=settings or {},
                   profile=profile or {"cleanup_days": 7, "work_dirs": []},
                   today=TODAY)

    def ok(self, check, **kw):
        return run_check(check, self.ctx(**kw))[0]


class TestEnvAndSettings(CheckFixture):
    def test_env_set_from_settings(self):
        c = {"type": "env_set", "var": "DISABLE_TELEMETRY"}
        self.assertTrue(self.ok(c, settings={"env": {"DISABLE_TELEMETRY": "1"}}))
        self.assertFalse(self.ok(c, settings={"env": {"DISABLE_TELEMETRY": ""}}))

    def test_env_set_from_process_env(self):
        c = {"type": "env_set", "var": "DISABLE_TELEMETRY"}
        self.assertTrue(self.ok(c, env={"DISABLE_TELEMETRY": "1"}))
        self.assertFalse(self.ok(c))

    def test_setting_equals(self):
        c = {"type": "setting_equals", "path": "sandbox.enabled", "value": True}
        self.assertTrue(self.ok(c, settings={"sandbox": {"enabled": True}}))
        self.assertFalse(self.ok(c, settings={}))

    def test_not_setting(self):
        c = {"type": "not_setting", "path": "permissions.defaultMode",
             "value": "bypassPermissions"}
        self.assertTrue(self.ok(c, settings={}))
        self.assertFalse(self.ok(c, settings={"permissions": {"defaultMode": "bypassPermissions"}}))

    def test_setting_max_from_profile(self):
        c = {"type": "setting_max", "path": "cleanupPeriodDays",
             "max_from_profile": "cleanup_days", "default": 30}
        self.assertTrue(self.ok(c, settings={"cleanupPeriodDays": 7}))
        self.assertFalse(self.ok(c, settings={"cleanupPeriodDays": 14}))

    def test_setting_max_default(self):
        c = {"type": "setting_max", "path": "cleanupPeriodDays", "max": 7,
             "default": 30}
        passed, detail = run_check(c, self.ctx())
        self.assertFalse(passed)
        self.assertIn("30 (default)", detail)

    def test_setting_max_non_numeric_fails(self):
        c = {"type": "setting_max", "path": "cleanupPeriodDays", "max": 7}
        self.assertFalse(self.ok(c, settings={"cleanupPeriodDays": "seven"}))


class TestLists(CheckFixture):
    def test_list_contains_all_strings(self):
        c = {"type": "list_contains", "path": "permissions.deny", "match": "all",
             "items": ["Read(~/.ssh/**)", "Read(**/.env)"]}
        self.assertTrue(self.ok(c, settings={"permissions": {"deny": ["Read(**/.env)", "Read(~/.ssh/**)"]}}))
        self.assertFalse(self.ok(c, settings={"permissions": {"deny": ["Read(**/.env)"]}}))

    def test_list_contains_any(self):
        c = {"type": "list_contains", "path": "permissions.deny", "match": "any",
             "items": ["a", "b"]}
        self.assertTrue(self.ok(c, settings={"permissions": {"deny": ["b"]}}))
        self.assertFalse(self.ok(c, settings={}))

    def test_paths_normalised(self):
        c = {"type": "list_contains", "path": "sandbox.filesystem.denyRead",
             "match": "all", "paths": True, "items": [str(self.home / "Documents")]}
        self.assertTrue(self.ok(c, settings={"sandbox": {"filesystem": {"denyRead": ["~/Documents/"]}}}))

    def test_paths_ancestor_covers(self):
        c = {"type": "list_contains", "path": "sandbox.filesystem.denyRead",
             "match": "all", "paths": True, "items": ["~/Documents", "~/Desktop"]}
        self.assertTrue(self.ok(c, settings={"sandbox": {"filesystem": {"denyRead": ["~/"]}}}))
        self.assertFalse(self.ok(c, settings={"sandbox": {"filesystem": {"denyRead": ["~/Documents"]}}}))

    def test_paths_symlink_resolved(self):
        real = self.home / "real"
        real.mkdir()
        os.symlink(real, self.home / "link")
        c = {"type": "list_contains", "path": "sandbox.filesystem.allowRead",
             "match": "all", "paths": True, "items": [str(self.home / "link")]}
        self.assertTrue(self.ok(c, settings={"sandbox": {"filesystem": {"allowRead": [str(real)]}}}))

    def test_items_from_profile_empty_is_pass(self):
        c = {"type": "list_contains", "path": "sandbox.filesystem.allowRead",
             "match": "all", "paths": True, "items_from_profile": "work_dirs"}
        self.assertTrue(self.ok(c, profile={"work_dirs": []}))
        wd = str(self.home / "work")
        self.assertFalse(self.ok(c, profile={"work_dirs": [wd]}))
        self.assertTrue(self.ok(c, profile={"work_dirs": [wd]},
                                settings={"sandbox": {"filesystem": {"allowRead": [wd]}}}))


class TestFiles(CheckFixture):
    def test_file_exists(self):
        c = {"type": "file_exists", "path": "{home}/.x"}
        self.assertFalse(self.ok(c))
        (self.home / ".x").write_text("")
        self.assertTrue(self.ok(c))

    def test_file_age_max(self):
        c = {"type": "file_age_max", "path": "~/.claude/history.jsonl",
             "days_from_profile": "cleanup_days"}
        self.assertTrue(self.ok(c))  # missing file passes
        f = self.home / ".claude" / "history.jsonl"
        f.parent.mkdir()
        f.write_text("{}\n")
        old = time.mktime(date(2026, 11, 1).timetuple())
        os.utime(f, (old, old))
        self.assertFalse(self.ok(c))
        new = time.mktime(date(2026, 11, 30).timetuple())
        os.utime(f, (new, new))
        self.assertTrue(self.ok(c))

    def test_file_contains(self):
        c = {"type": "file_contains", "path": "{project}/CLAUDE.md", "text": "## X"}
        self.assertFalse(self.ok(c))
        (self.project / "CLAUDE.md").write_text("intro\n## X\n")
        self.assertTrue(self.ok(c))

    def test_claude_md_data_class(self):
        c = {"type": "claude_md_data_class"}
        self.assertFalse(self.ok(c))
        md = self.project / "CLAUDE.md"
        md.write_text("## AI use and confidentiality\nData class: Maybe\n")
        self.assertFalse(self.ok(c))
        md.write_text("# P\n\n## AI use and confidentiality\n\nData class: RESTRICTED   <!-- x -->\n")
        self.assertTrue(self.ok(c))
        self.assertEqual(read_data_class(self.project), "RESTRICTED")

    def test_read_data_class_needs_heading(self):
        (self.project / "CLAUDE.md").write_text("Data class: Open\n")
        self.assertIsNone(read_data_class(self.project))

    def test_read_data_class_deployed(self):
        (self.project / "CLAUDE.md").write_text(
            "## AI use and confidentiality\nData class: Deployed service\n")
        self.assertEqual(read_data_class(self.project), "Deployed service")

    def test_rc_sets_var(self):
        c = {"type": "rc_sets_var", "var": "CLAUDE_CONFIG_DIR"}
        self.assertFalse(self.ok(c))
        (self.home / ".zshrc").write_text('export CLAUDE_CONFIG_DIR="$HOME/.claude-personal"\n')
        self.assertTrue(self.ok(c))

    def test_rc_alias_counts(self):
        (self.home / ".bashrc").write_text("alias cp2='CLAUDE_CONFIG_DIR=~/.c claude'\n")
        self.assertTrue(self.ok({"type": "rc_sets_var", "var": "CLAUDE_CONFIG_DIR"}))


if __name__ == "__main__":
    unittest.main()


class TestDispatchMatchesCatalogue(unittest.TestCase):
    def test_every_check_type_has_handler(self):
        from tutela.catalogue import CHECK_TYPES
        from tutela.checks import DISPATCH
        self.assertEqual(set(DISPATCH), set(CHECK_TYPES))
