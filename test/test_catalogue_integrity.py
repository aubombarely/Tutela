import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from tutela.catalogue import load_catalogue  # noqa: E402

CATALOGUE = ROOT / "catalogue" / "requirements.json"
SOURCES = ROOT / "catalogue" / "sources.md"

EXPECTED_IDS = {
    "ANT-sandbox-enabled", "ANT-sandbox-failclosed", "ANT-sandbox-strict",
    "ANT-sandbox-strict-restricted", "ANT-sandbox-denyread", "ANT-deny-credentials",
    "ANT-env-feedback", "ANT-env-survey", "ANT-env-telemetry", "ANT-env-errors",
    "ANT-cleanup-days", "ANT-history-age", "ANT-no-bypass", "ANT-managed-bypass",
    "LAB-personal-configdir", "LAB-claude-md-section", "LAB-info-mcp",
    "LAB-info-allow-rules", "ORG-rate-chats", "ORG-connectors", "ORG-capabilities",
    "ORG-no-dpp", "ORG-ask-admin", "PER-training-optout", "PER-no-restricted",
    "PRJ-data-class", "PRA-personal-data-lawful", "PRA-dpo-consulted",
    "PRA-no-review-delegation", "PRA-disclosure", "PRA-ai-use-log",
    "PRA-agent-checkpoints", "PRA-verify-references", "PRA-training",
    "PRA-footprint", "PRA-students-signed",
}


class TestShippedCatalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = load_catalogue(CATALOGUE)
        cls.ids = {e["id"] for e in cls.cat["entries"]}

    def test_expected_ids_present(self):
        self.assertEqual(EXPECTED_IDS - self.ids, set())

    def test_every_source_defined(self):
        defined = set(re.findall(r"^\| `([A-Z]+-[A-Za-z0-9-]+)` \|", SOURCES.read_text(), re.M))
        used = {s for e in self.cat["entries"] for s in e["sources"]}
        self.assertEqual(used - defined, set())

    def test_manual_items_have_where_to_check(self):
        for e in self.cat["entries"]:
            if e["kind"] == "manual":
                for lang in ("en", "es"):
                    self.assertTrue(e.get("how_to_verify", {}).get(lang), (e["id"], lang))

    def test_auto_items_have_fix(self):
        for e in self.cat["entries"]:
            if e["kind"] == "auto":
                self.assertIn("fix", e, e["id"])

    def test_strict_restricted_conditional(self):
        e = next(x for x in self.cat["entries"] if x["id"] == "ANT-sandbox-strict-restricted")
        self.assertEqual(e["severity"], "required")
        self.assertEqual(e["applies_if"], {"data_class": ["RESTRICTED"]})

    def test_org_items_admin_only(self):
        for e in self.cat["entries"]:
            if e["id"].startswith("ORG-") and e["id"] != "ORG-ask-admin":
                self.assertEqual(e["applies_if"].get("role"), ["org_admin"], e["id"])

    def test_shared_server_fixes_are_sysadmin_notes(self):
        for e in self.cat["entries"]:
            if "shared_server" in (e.get("applies_if") or {}).get("machine", []):
                self.assertEqual(e["fix"]["type"], "note_for_sysadmin", e["id"])


if __name__ == "__main__":
    unittest.main()
