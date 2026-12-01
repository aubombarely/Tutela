"""Regression tests for the final-review findings (false compliance first)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from tutela.catalogue import CatalogueError, load_catalogue  # noqa: E402
from tutela.checks import Ctx, read_data_class, run_check  # noqa: E402
from tutela.report import attention_rows, evaluate  # noqa: E402
from tutela.settings import load_effective_settings, load_managed_settings  # noqa: E402
from tutela.state import answer_key, load_state, manual_status, record_answer  # noqa: E402

TODAY = date(2026, 12, 1)
SCRIPT = ROOT / "scripts" / "tutela_check.py"
SHIPPED = ROOT / "catalogue" / "requirements.json"


class Tmp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data))

    def ctx(self, settings=None, env=None, profile=None, **kw):
        return Ctx(home=self.home, project=kw.pop("project", self.home), platform="darwin",
                   env=env or {}, settings=settings or {},
                   profile=profile if profile is not None else {"work_dirs": []},
                   today=TODAY, **kw)


# ---------------------------------------------------------------- C1
class TestConfigDir(Tmp):
    def test_cli_audits_claude_config_dir(self):
        self.write(self.home / ".claude" / "settings.json", {"sandbox": {"enabled": True}})
        alt = self.home / ".claude-personal"
        self.write(alt / "settings.json", {"sandbox": {"enabled": False}})
        env = {k: v for k, v in os.environ.items() if not k.startswith(("DISABLE_", "CLAUDE_"))}
        env["CLAUDE_CONFIG_DIR"] = str(alt)
        proj = self.root / "proj"
        proj.mkdir()
        r = subprocess.run([sys.executable, str(SCRIPT), "--home", str(self.home),
                            "--cwd", str(proj), "--managed-dir", str(self.root / "none"),
                            "--catalogue", str(SHIPPED), "--format", "json"],
                           capture_output=True, text=True, env=env)
        rows = {x["id"]: x["status"] for x in json.loads(r.stdout)["rows"]}
        self.assertEqual(rows["ANT-sandbox-enabled"], "fail")


# ---------------------------------------------------------------- C2
class TestProjectScopes(Tmp):
    def test_shared_settings_from_cwd_not_git_root(self):
        repo = self.root / "repo"
        (repo / ".git").mkdir(parents=True)
        sub = repo / "sub"
        self.write(self.home / ".claude" / "settings.json", {"sandbox": {"enabled": True}})
        self.write(sub / ".claude" / "settings.json", {"sandbox": {"enabled": False}})
        s, _ = load_effective_settings(self.home / ".claude", sub, repo, self.home, self.root / "none")
        self.assertFalse(s["sandbox"]["enabled"])

    def test_legacy_local_in_cwd_read(self):
        repo = self.root / "repo"
        (repo / ".git").mkdir(parents=True)
        sub = repo / "sub"
        self.write(self.home / ".claude" / "settings.json", {"sandbox": {"enabled": True}})
        self.write(sub / ".claude" / "settings.local.json", {"sandbox": {"enabled": False}})
        s, _ = load_effective_settings(self.home / ".claude", sub, repo, self.home, self.root / "none")
        self.assertFalse(s["sandbox"]["enabled"])

    def test_local_at_repo_root_read(self):
        repo = self.root / "repo"
        sub = repo / "sub"
        sub.mkdir(parents=True)
        self.write(repo / ".claude" / "settings.local.json", {"cleanupPeriodDays": 3})
        s, _ = load_effective_settings(self.home / ".claude", sub, repo, self.home, self.root / "none")
        self.assertEqual(s["cleanupPeriodDays"], 3)

    def test_data_class_found_from_cwd_upward(self):
        repo = self.root / "repo"
        sub = repo / "sub"
        self.write(sub / "CLAUDE.md", "## AI use and confidentiality\nData class: RESTRICTED\n")
        self.write(repo / "CLAUDE.md", "## AI use and confidentiality\nData class: Open\n")
        self.assertEqual(read_data_class(sub, repo), "RESTRICTED")
        self.assertEqual(read_data_class(repo / "other", repo), "Open")


# ---------------------------------------------------------------- C3
class TestDenyReopened(Tmp):
    CHECK = {"type": "list_contains", "path": "sandbox.filesystem.denyRead", "match": "all",
             "paths": True, "items": ["~/Documents"],
             "reopened_by": "sandbox.filesystem.allowRead"}

    def fs(self, deny, allow):
        return {"sandbox": {"filesystem": {"denyRead": deny, "allowRead": allow}}}

    def test_allow_same_as_item_fails(self):
        self.assertFalse(run_check(self.CHECK, self.ctx(self.fs(["~/"], ["~/Documents"])))[0])

    def test_allow_home_reopens_everything(self):
        self.assertFalse(run_check(self.CHECK, self.ctx(self.fs(["~"], ["~"])))[0])

    def test_allow_inside_item_is_fine(self):
        self.assertTrue(run_check(self.CHECK, self.ctx(self.fs(["~/Documents"], ["~/Documents/work"])))[0])

    def test_narrower_deny_beats_broad_allow(self):
        self.assertTrue(run_check(self.CHECK, self.ctx(self.fs(["~/Documents"], ["~/"])))[0])

    def test_shipped_denyread_uses_reopened_by(self):
        e = next(x for x in load_catalogue(SHIPPED)["entries"] if x["id"] == "ANT-sandbox-denyread")
        self.assertEqual(e["check"].get("reopened_by"), "sandbox.filesystem.allowRead")


# ---------------------------------------------------------------- I1
class TestTruthyEnv(Tmp):
    CHECK = {"type": "env_set", "var": "DISABLE_FEEDBACK_COMMAND", "truthy": True,
             "aliases": ["DISABLE_BUG_COMMAND"]}

    def test_zero_or_false_is_off(self):
        for v in ("0", "false", "no", "off", "FALSE"):
            self.assertFalse(run_check(self.CHECK, self.ctx({"env": {"DISABLE_FEEDBACK_COMMAND": v}}))[0], v)

    def test_alias_accepted(self):
        self.assertTrue(run_check(self.CHECK, self.ctx(env={"DISABLE_BUG_COMMAND": "1"}))[0])

    def test_shipped_feedback_and_survey_truthy(self):
        ents = {x["id"]: x for x in load_catalogue(SHIPPED)["entries"]}
        self.assertTrue(ents["ANT-env-feedback"]["check"].get("truthy"))
        self.assertIn("DISABLE_BUG_COMMAND", ents["ANT-env-feedback"]["check"]["aliases"])
        self.assertTrue(ents["ANT-env-survey"]["check"].get("truthy"))


# ---------------------------------------------------------------- I2
class TestNoVacuousPass(Tmp):
    def test_empty_work_dirs_is_na(self):
        c = {"type": "list_contains", "path": "sandbox.filesystem.allowRead", "match": "all",
             "paths": True, "items_from_profile": "work_dirs"}
        self.assertIsNone(run_check(c, self.ctx(profile={"work_dirs": []}))[0])
        e = {"id": "W", "version": 1, "severity": "recommended", "kind": "auto", "scope": "machine",
             "title": {"en": "W", "es": "W"}, "sources": ["X"], "check": c}
        rows = evaluate({"entries": [e]}, self.ctx(profile={"work_dirs": []}), {"answers": {}}, [])
        self.assertEqual(rows[0]["status"], "na")


# ---------------------------------------------------------------- I3
class TestPerProjectAnswers(unittest.TestCase):
    ENTRY = {"id": "PRJ-data-class", "version": 1, "kind": "manual", "scope": "project",
             "recheck_days": None}

    def test_answer_does_not_leak_to_other_project(self):
        st = {"answers": {}}
        record_answer(st, answer_key(self.ENTRY, "/p/A"), "yes", 1, TODAY)
        self.assertEqual(manual_status(self.ENTRY, st, TODAY, "/p/A"), "pass")
        self.assertEqual(manual_status(self.ENTRY, st, TODAY, "/p/B"), "due")

    def test_practice_key_is_plain_id(self):
        e = dict(self.ENTRY, scope="practice")
        self.assertEqual(answer_key(e, "/p/A"), "PRJ-data-class")


# ---------------------------------------------------------------- I4
class TestManagedOnly(Tmp):
    CHECK = {"type": "setting_equals", "path": "permissions.disableBypassPermissionsMode",
             "value": "disable", "source": "managed"}

    def test_user_scope_value_does_not_count(self):
        user = {"permissions": {"disableBypassPermissionsMode": "disable"}}
        self.assertFalse(run_check(self.CHECK, self.ctx(user, managed_settings={}))[0])
        self.assertTrue(run_check(self.CHECK, self.ctx({}, managed_settings=user))[0])

    def test_load_managed_settings(self):
        m = self.root / "managed"
        self.write(m / "managed-settings.json", {"a": 1})
        self.write(m / "managed-settings.d" / "10.json", {"a": 2})
        self.assertEqual(load_managed_settings(m)[0], {"a": 2})

    def test_shipped_entry_is_managed_only(self):
        e = next(x for x in load_catalogue(SHIPPED)["entries"] if x["id"] == "ANT-managed-bypass")
        self.assertEqual(e["check"].get("source"), "managed")


# ---------------------------------------------------------------- I5
class TestErrorStatus(Tmp):
    def test_crashing_required_check_needs_attention(self):
        e = {"id": "E", "version": 1, "severity": "required", "kind": "auto", "scope": "machine",
             "title": {"en": "E", "es": "E"}, "sources": ["X"],
             "check": {"type": "env_set", "var": "V"}}
        rows = evaluate({"entries": [e]}, self.ctx({"env": ["x"]}), {"answers": {}}, [])
        self.assertEqual(rows[0]["status"], "error")
        self.assertEqual(len(attention_rows(rows)), 1)

    def test_validator_checks_params(self):
        data = json.loads(SHIPPED.read_text())
        bad = next(x for x in data["entries"] if x["id"] == "ANT-sandbox-enabled")
        del bad["check"]["value"]
        p = self.root / "c.json"
        p.write_text(json.dumps(data))
        with self.assertRaises(CatalogueError) as cm:
            load_catalogue(p)
        self.assertIn("ANT-sandbox-enabled", str(cm.exception))

    def test_validator_rejects_top_level_list(self):
        p = self.root / "c.json"
        p.write_text("[]")
        with self.assertRaises(CatalogueError):
            load_catalogue(p)


# ---------------------------------------------------------------- I6
class TestStructurallyBadState(Tmp):
    def test_bad_shapes_reset_with_backup(self):
        for bad in ({"profile": ["x"]}, {"answers": {"PRA-training": "yes"}},
                    {"last_run": 5}, {"profile": {"interval_days": "7"}}):
            p = self.root / "s" / "state.json"
            self.write(p, bad)
            st = load_state(p)
            self.assertEqual(st["answers"], {}, bad)
            self.assertIsNone(st["profile"], bad)
            self.assertTrue(p.with_name("state.json.bak").exists(), bad)
            p.with_name("state.json.bak").unlink()


# ---------------------------------------------------------------- I7
class TestSchemaInvalidSettings(Tmp):
    def test_wrongly_typed_file_dropped(self):
        self.write(self.home / ".claude" / "settings.json",
                   {"cleanupPeriodDays": "7", "sandbox": {"enabled": True}})
        s, problems = load_effective_settings(self.home / ".claude", self.home, self.home,
                                              self.home, self.root / "none")
        self.assertNotIn("sandbox", s)
        self.assertTrue(any("cleanupPeriodDays" in p for p in problems))

    def test_setting_equals_is_type_strict(self):
        c = {"type": "setting_equals", "path": "sandbox.enabled", "value": True}
        self.assertFalse(run_check(c, self.ctx({"sandbox": {"enabled": 1}}))[0])


# ---------------------------------------------------------------- I8
class TestInfoContent(Tmp):
    def test_allow_rules_counted_and_destructive_flagged(self):
        c = {"type": "allow_rules"}
        s = {"permissions": {"allow": ["Bash(ls *)", "Bash(rm -rf *)", "Bash(sqlite3 db \"DROP TABLE t\")"]}}
        ok, detail = run_check(c, self.ctx(s))
        self.assertIn("3", detail)
        self.assertIn("rm -rf", detail)
        self.assertIn("DROP", detail)

    def test_allow_union_across_scopes(self):
        self.write(self.home / ".claude" / "settings.json", {"permissions": {"allow": ["A"]}})
        self.write(self.home / "p" / ".claude" / "settings.local.json", {"permissions": {"allow": ["B"]}})
        s, _ = load_effective_settings(self.home / ".claude", self.home / "p", self.home / "p",
                                       self.home, self.root / "none")
        self.assertEqual(s["permissions"]["allow"], ["A", "B"])

    def test_mcp_servers_listed_by_name(self):
        self.write(self.home / ".claude.json", {"mcpServers": {"notion": {"command": "x", "env": {"TOKEN": "s3cret"}}}})
        self.write(self.home / "p" / ".mcp.json", {"mcpServers": {"local-db": {}}})
        ok, detail = run_check({"type": "mcp_servers"}, self.ctx(project=self.home / "p"))
        self.assertIn("notion", detail)
        self.assertIn("local-db", detail)
        self.assertNotIn("s3cret", detail)


# ---------------------------------------------------------------- minors regraded
class TestRcComments(Tmp):
    def test_commented_line_does_not_count(self):
        self.write(self.home / ".zshrc", "# export CLAUDE_CONFIG_DIR=~/.c\n")
        self.assertFalse(run_check({"type": "rc_sets_var", "var": "CLAUDE_CONFIG_DIR"}, self.ctx())[0])


class TestNoOffMachineClaim(unittest.TestCase):
    def test_docs_do_not_claim_nothing_leaves(self):
        for f in ("skills/tutela/SKILL.md", "README.md", "scripts/tutela_check.py"):
            text = (ROOT / f).read_text()
            self.assertNotIn("leaves the machine", text, f)
            self.assertNotIn("CLAUDE_PLUGIN_DATA/state.json", text, f)


if __name__ == "__main__":
    unittest.main()
