import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "tutela_check.py"
FIXTURE = ROOT / "test" / "fixtures" / "catalogue_min.json"
SHIPPED = ROOT / "catalogue" / "requirements.json"


class CliFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name) / "home"
        self.proj = Path(self._tmp.name) / "proj"
        self.home.mkdir()
        self.proj.mkdir()
        self.state = self.home / ".tutela" / "state.json"

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *args, catalogue=FIXTURE, env_extra=None):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("DISABLE_", "CLAUDE_"))}
        env.update(env_extra or {})
        cmd = [sys.executable, str(SCRIPT), "--home", str(self.home),
               "--cwd", str(self.proj), "--managed-dir", str(self.home / "nomanaged"),
               "--catalogue", str(catalogue), *args]
        return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=30)

    def configure(self, *kv):
        r = self.run_cli(*sum((["--configure", x] for x in kv), []))
        self.assertEqual(r.returncode, 0, r.stderr)

    def set_last_run(self, days_ago):
        st = json.loads(self.state.read_text())
        st["last_run"] = (datetime.now() - timedelta(days=days_ago)).isoformat(timespec="seconds")
        self.state.write_text(json.dumps(st))

    def user_settings(self, data):
        p = self.home / ".claude" / "settings.json"
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps(data))


class TestHook(CliFixture):
    def test_hook_no_profile_nag_once_per_day(self):
        r1 = self.run_cli("--hook")
        self.assertEqual(r1.returncode, 0)
        self.assertIn("/tutela setup", json.loads(r1.stdout)["systemMessage"])
        r2 = self.run_cli("--hook")
        self.assertEqual(r2.stdout.strip(), "")

    def test_hook_silent_when_ok(self):
        self.configure("language=en")
        self.user_settings({"env": {"DISABLE_FEEDBACK_COMMAND": "1"}})
        self.run_cli("--record", "PRA-disclosure=yes")
        r = self.run_cli("--hook")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, ""))

    def test_hook_reports_required_failure(self):
        self.configure("language=en")
        r = self.run_cli("--hook")
        self.assertEqual(r.returncode, 0)
        msg = json.loads(r.stdout)["systemMessage"]
        self.assertIn("Feedback commands disabled", msg)
        self.assertIn("/tutela audit", msg)
        self.assertLessEqual(len(msg.splitlines()), 6)

    def test_hook_throttled(self):
        self.configure("language=en")
        self.run_cli("--hook")
        self.set_last_run(2)
        r = self.run_cli("--hook")
        self.assertEqual(r.stdout.strip(), "")
        self.set_last_run(8)
        self.assertIn("systemMessage", self.run_cli("--hook").stdout)

    def test_hook_exit_zero_on_crash(self):
        self.configure("language=en")
        r = self.run_cli("--hook", catalogue=self.home / "missing.json")
        self.assertEqual(r.returncode, 0)
        r = self.run_cli("--report", catalogue=self.home / "missing.json")
        self.assertEqual(r.returncode, 1)

    def test_hook_malformed_settings_still_zero(self):
        self.configure("language=en")
        p = self.home / ".claude" / "settings.json"
        p.parent.mkdir(exist_ok=True)
        p.write_text("{oops")
        self.assertEqual(self.run_cli("--hook").returncode, 0)

    @unittest.skipUnless(SHIPPED.exists(), "shipped catalogue not written yet")
    def test_hook_runtime(self):
        self.configure("language=en")
        t0 = time.monotonic()
        self.run_cli("--hook", catalogue=SHIPPED)
        self.assertLess(time.monotonic() - t0, 0.3 + 0.2)  # + interpreter start slack


class TestReport(CliFixture):
    def test_record_and_report_json(self):
        r = self.run_cli("--record", "PRA-disclosure=no")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(self.run_cli("--format", "json").stdout)
        st = {row["id"]: row["status"] for row in data["rows"]}
        self.assertEqual(st["PRA-disclosure"], "fail")
        self.assertEqual(data["catalogue_version"], 1)
        self.assertFalse(data["profile_exists"])

    def test_record_unknown_id_rejected(self):
        r = self.run_cli("--record", "NOPE=yes")
        self.assertNotEqual(r.returncode, 0)

    def test_language_es(self):
        self.configure("language=es")
        out = self.run_cli("--report").stdout
        self.assertIn("Comandos de feedback desactivados", out)

    def test_report_banner_text_only(self):
        self.assertIn("Quis custodiet", self.run_cli("--report").stderr)
        self.assertNotIn("Quis custodiet", self.run_cli("--format", "json").stderr)

    def test_configure_lists_and_ints(self):
        self.configure("account_types=team,personal", "interval_days=14",
                       f"work_dirs={self.proj}")
        prof = json.loads(self.state.read_text())["profile"]
        self.assertEqual(prof["account_types"], ["team", "personal"])
        self.assertEqual(prof["interval_days"], 14)
        self.assertEqual(prof["work_dirs"], [str(self.proj.resolve())])

    def test_configure_bad_key_rejected(self):
        r = self.run_cli("--configure", "email=x@y.z")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.state.exists())

    def test_show_state_and_forget(self):
        self.configure("language=en")
        self.assertIn('"language"', self.run_cli("--show-state").stdout)
        self.assertEqual(self.run_cli("--forget").returncode, 0)
        self.assertFalse(self.state.exists())

    def test_dry_run_prints_paths_no_write(self):
        r = self.run_cli("--dry_run")
        self.assertEqual(r.returncode, 0)
        self.assertIn(str(self.state), r.stderr)
        self.assertFalse(self.state.exists())

    def test_version(self):
        init = (ROOT / "scripts" / "tutela" / "__init__.py").read_text()
        version = re.search(r'^VERSION = "(v\d+\.\d+\.\d+)"', init, re.M).group(1)
        self.assertIn(version, self.run_cli("--version").stdout)


if __name__ == "__main__":
    unittest.main()
