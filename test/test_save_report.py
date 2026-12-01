"""v0.2.0: local Markdown report (--save-report) and the sources.md loader."""
import json
import stat
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "test"))

from tutela.catalogue import load_catalogue, load_sources  # noqa: E402
from tutela.report import format_markdown  # noqa: E402
from test_cli import FIXTURE, CliFixture  # noqa: E402

TODAY = date(2026, 12, 1)
PROFILE = {"language": "en", "account_types": ["team"], "role": "org_admin",
           "machine": "laptop", "work_dirs": ["/secret/work/dir"],
           "interval_days": 7, "cleanup_days": 7}


def rows():
    return [
        {"id": "ANT-env-feedback", "severity": "required", "kind": "auto", "scope": "machine",
         "status": "fail", "title": "Feedback commands disabled", "sources": ["ANT-data-usage"],
         "detail": "DISABLE_FEEDBACK_COMMAND not set"},
        {"id": "PRA-disclosure", "severity": "required", "kind": "manual", "scope": "practice",
         "status": "pass", "title": "AI use declared", "sources": ["EU-R2"], "detail": "manual"},
    ]


class TestLoadSources(unittest.TestCase):
    def test_parses_shipped_sources(self):
        src = load_sources(ROOT / "catalogue" / "sources.md")
        self.assertIn("EU-R3", src)
        self.assertIn("ANT-data-usage", src)
        self.assertIn("https://", src["ANT-data-usage"])

    def test_missing_file_gives_empty_dict(self):
        self.assertEqual(load_sources(ROOT / "nope.md"), {})


class TestFormatMarkdown(unittest.TestCase):
    def setUp(self):
        self.entries = {e["id"]: e for e in load_catalogue(FIXTURE)["entries"]}
        self.sources = {"ANT-data-usage": "Claude Code data usage — https://example.org"}

    def md(self, lang="en"):
        return format_markdown(rows(), self.entries, self.sources, dict(PROFILE, language=lang),
                               TODAY, "v9.9.9")

    def test_header_counts_and_version(self):
        md = self.md()
        self.assertIn("2026-12-01", md)
        self.assertIn("v9.9.9", md)
        self.assertIn("1 pass", md)
        self.assertIn("1 fail", md)

    def test_open_item_has_why_risk_and_source_name(self):
        md = self.md()
        self.assertIn("Feedback commands disabled", md)
        self.assertIn("Explain.", md)
        self.assertIn("Risk.", md)
        self.assertIn("Claude Code data usage — https://example.org", md)
        self.assertIn("DISABLE_FEEDBACK_COMMAND not set", md)

    def test_no_paths_from_profile(self):
        self.assertNotIn("/secret/work/dir", self.md())

    def test_local_only_warning(self):
        self.assertIn("Do not upload or share", self.md())

    def test_spanish(self):
        md = self.md("es")
        self.assertIn("Explicación.", md)
        self.assertIn("No lo subas ni lo compartas", md)


class TestSaveReportCli(CliFixture):
    def test_writes_owner_only_file_and_prints_path(self):
        self.configure("language=en", "role=org_admin")
        r = self.run_cli("--save-report")
        self.assertEqual(r.returncode, 0, r.stderr)
        path = Path(r.stdout.strip().splitlines()[-1])
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent.resolve(), (self.home / ".tutela" / "reports").resolve())
        self.assertTrue(path.name.startswith("tutela_report_") and path.suffix == ".md")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        self.assertIn("Feedback commands disabled", path.read_text())

    def test_does_not_touch_claude_settings(self):
        self.user_settings({"env": {}})
        before = (self.home / ".claude" / "settings.json").read_text()
        self.run_cli("--save-report")
        self.assertEqual((self.home / ".claude" / "settings.json").read_text(), before)

    def test_forget_also_deletes_reports(self):
        self.configure("language=en")
        path = Path(self.run_cli("--save-report").stdout.strip().splitlines()[-1])
        self.assertEqual(self.run_cli("--forget").returncode, 0)
        self.assertFalse(path.exists())
        self.assertFalse(path.parent.exists())

    def test_without_profile_still_works(self):
        r = self.run_cli("--save-report")
        self.assertEqual(r.returncode, 0, r.stderr)


class TestTeamPlanCatalogueTexts(unittest.TestCase):
    """The ORG texts must match the real claude.ai Team-plan screens (found 2026-12-01)."""

    @classmethod
    def setUpClass(cls):
        cat = load_catalogue(ROOT / "catalogue" / "requirements.json")
        cls.by_id = {e["id"]: e for e in cat["entries"]}

    def test_no_nonexistent_capabilities_page(self):
        for lang in ("en", "es"):
            text = self.by_id["ORG-capabilities"]["how_to_verify"][lang]
            self.assertNotIn("Roles → Capabilities", text)
            self.assertIn("Members", text)

    def test_connectors_mention_autoconnect(self):
        for lang in ("en", "es"):
            self.assertIn("Autoconnect", self.by_id["ORG-connectors"]["how_to_verify"][lang])

    def test_dpp_points_to_console_and_covers_api(self):
        e = self.by_id["ORG-no-dpp"]
        for lang in ("en", "es"):
            self.assertIn("platform.claude.com", e["how_to_verify"][lang])
        self.assertIn("api", e["applies_if"]["account_types"])
        self.assertIn("ANT-dpp", e["sources"])

    def test_rate_chats_practical_check(self):
        for lang in ("en", "es"):
            self.assertIn("👍", self.by_id["ORG-rate-chats"]["how_to_verify"][lang])


if __name__ == "__main__":
    unittest.main()
