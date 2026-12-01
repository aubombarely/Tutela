import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from tutela.checks import Ctx  # noqa: E402
from tutela.report import evaluate, format_table, hook_summary  # noqa: E402

TODAY = date(2026, 12, 1)


def entry(eid, kind="auto", severity="required", scope="machine", check=None, **kw):
    e = {"id": eid, "version": 1, "severity": severity, "kind": kind, "scope": scope,
         "title": {"en": f"T-{eid}", "es": f"ES-{eid}"}, "sources": ["EU-R3"],
         "explain": {"en": "x", "es": "x"}, "risk": {"en": "x", "es": "x"},
         "recheck_days": 180}
    if kind == "auto":
        e["check"] = check or {"type": "env_set", "var": "V"}
    e.update(kw)
    return e


class ReportFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def ctx(self, env=None, profile=None):
        return Ctx(home=self.home, project=self.home, platform="darwin",
                   env=env or {}, settings={},
                   profile=profile or {"account_types": ["team"], "role": "member",
                                       "machine": "laptop", "language": "en"},
                   today=TODAY)


class TestEvaluate(ReportFixture):
    def test_statuses(self):
        cat = {"entries": [entry("A-pass"), entry("B-fail", check={"type": "env_set", "var": "W"}),
                           entry("C-man", kind="manual", scope="practice"),
                           entry("D-info", kind="info", severity="info"),
                           entry("E-na", applies_if={"role": ["org_admin"]})]}
        rows = evaluate(cat, self.ctx(env={"V": "1"}), {"answers": {}}, [])
        st = {r["id"]: r["status"] for r in rows}
        self.assertEqual(st, {"A-pass": "pass", "B-fail": "fail", "C-man": "due",
                              "D-info": "info", "E-na": "na"})

    def test_problems_become_info_rows(self):
        rows = evaluate({"entries": []}, self.ctx(), {"answers": {}}, ["could not read X"])
        self.assertEqual(rows[0]["status"], "info")
        self.assertIn("could not read X", rows[0]["detail"])

    def test_sorted_by_scope_then_id(self):
        cat = {"entries": [entry("Z", scope="practice", kind="manual"), entry("B"), entry("A")]}
        rows = evaluate(cat, self.ctx(), {"answers": {}}, [])
        self.assertEqual([r["id"] for r in rows], ["A", "B", "Z"])

    def test_check_exception_becomes_error(self):
        cat = {"entries": [entry("X", check={"type": "setting_equals"})]}  # missing keys
        rows = evaluate(cat, self.ctx(), {"answers": {}}, [])
        self.assertEqual(rows[0]["status"], "error")


class TestHookSummary(unittest.TestCase):
    def row(self, status, severity="required", eid="A"):
        return {"id": eid, "severity": severity, "kind": "auto", "scope": "machine",
                "status": status, "title": f"Title {eid}", "sources": [], "detail": ""}

    def test_silent_when_ok(self):
        self.assertIsNone(hook_summary([self.row("pass"), self.row("fail", "recommended")], "en"))

    def test_required_fail_reported(self):
        msg = hook_summary([self.row("fail", eid="A"), self.row("due", eid="B")], "en")
        self.assertIn("Title A", msg)
        self.assertIn("Title B", msg)
        self.assertIn("/tutela audit", msg)
        self.assertLessEqual(len(msg.splitlines()), 6)

    def test_many_items_capped_at_six_lines(self):
        rows = [self.row("fail", eid=str(i)) for i in range(20)]
        self.assertLessEqual(len(hook_summary(rows, "en").splitlines()), 6)

    def test_spanish(self):
        self.assertIn("/tutela audit", hook_summary([self.row("fail")], "es"))
        self.assertNotEqual(hook_summary([self.row("fail")], "es"),
                            hook_summary([self.row("fail")], "en"))


class TestTable(unittest.TestCase):
    def test_table_has_titles_and_status(self):
        rows = [{"id": "A", "severity": "required", "kind": "auto", "scope": "machine",
                 "status": "fail", "title": "Título", "sources": ["EU-R3"], "detail": ""}]
        out = format_table(rows, "es")
        self.assertIn("Título", out)
        self.assertIn("EU-R3", out)


if __name__ == "__main__":
    unittest.main()
