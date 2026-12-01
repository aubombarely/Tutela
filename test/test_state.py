import json
import stat
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from tutela.state import (DEFAULT_PROFILE, forget, load_state,  # noqa: E402
                          manual_status, prune, record_answer, save_state,
                          set_profile, state_path)

TODAY = date(2026, 12, 1)
ENTRY = {"id": "PRA-disclosure", "version": 1, "kind": "manual", "recheck_days": 180}


class StateFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name)
        self.path = self.home / ".tutela" / "state.json"

    def tearDown(self):
        self._tmp.cleanup()


class TestPaths(StateFixture):
    def test_state_path_default(self):
        self.assertEqual(state_path({}, self.home), self.path)

    def test_state_path_same_for_hook_and_bash(self):
        # CLAUDE_PLUGIN_DATA is set for hooks but not for Bash-tool commands,
        # so the hook and the skill must agree on one location: ~/.tutela/.
        self.assertEqual(state_path({"CLAUDE_PLUGIN_DATA": "/x/y"}, self.home),
                         state_path({}, self.home))


class TestPersistence(StateFixture):
    def test_fresh_state(self):
        st = load_state(self.path)
        self.assertEqual(st, {"profile": None, "answers": {},
                              "last_run": None, "last_nag": None})

    def test_file_mode_600(self):
        save_state(self.path, load_state(self.path))
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)

    def test_roundtrip(self):
        st = load_state(self.path)
        record_answer(st, "PRA-disclosure", "yes", 1, TODAY)
        save_state(self.path, st)
        self.assertEqual(load_state(self.path)["answers"]["PRA-disclosure"],
                         {"value": "yes", "date": "2026-12-01", "version": 1})

    def test_corrupt_state_backed_up(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{broken")
        st = load_state(self.path)
        self.assertIsNone(st["profile"])
        self.assertTrue(self.path.with_name("state.json.bak").exists())

    def test_forget(self):
        save_state(self.path, load_state(self.path))
        self.assertTrue(forget(self.path))
        self.assertFalse(self.path.exists())
        self.assertFalse(forget(self.path))


class TestManualStatus(unittest.TestCase):
    def _st(self, value, days_ago, version=1):
        st = {"answers": {}}
        record_answer(st, ENTRY["id"], value, version, TODAY - timedelta(days=days_ago))
        return st

    def test_no_answer_due(self):
        self.assertEqual(manual_status(ENTRY, {"answers": {}}, TODAY), "due")

    def test_yes_recent_pass(self):
        self.assertEqual(manual_status(ENTRY, self._st("yes", 10), TODAY), "pass")

    def test_yes_expired_due(self):
        self.assertEqual(manual_status(ENTRY, self._st("yes", 200), TODAY), "due")

    def test_no_fail(self):
        self.assertEqual(manual_status(ENTRY, self._st("no", 1), TODAY), "fail")

    def test_na(self):
        self.assertEqual(manual_status(ENTRY, self._st("na", 1), TODAY), "na")

    def test_version_bump_due(self):
        entry = dict(ENTRY, version=2)
        self.assertEqual(manual_status(entry, self._st("yes", 1, version=1), TODAY), "due")

    def test_no_recheck_never_expires(self):
        entry = dict(ENTRY, recheck_days=None)
        self.assertEqual(manual_status(entry, self._st("yes", 900), TODAY), "pass")

    def test_bad_value_rejected(self):
        with self.assertRaises(ValueError):
            record_answer({"answers": {}}, "X", "maybe", 1, TODAY)


class TestPrune(unittest.TestCase):
    def test_prune_drops_old_and_unknown(self):
        st = {"answers": {}}
        record_answer(st, "PRA-disclosure", "yes", 1, TODAY - timedelta(days=400))
        record_answer(st, "GONE", "yes", 1, TODAY)
        record_answer(st, "PRA-keep", "yes", 1, TODAY - timedelta(days=10))
        cat = {"entries": [ENTRY, dict(ENTRY, id="PRA-keep")]}
        prune(st, cat, TODAY)
        self.assertEqual(list(st["answers"]), ["PRA-keep"])


class TestProfile(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(DEFAULT_PROFILE["interval_days"], 7)
        self.assertEqual(DEFAULT_PROFILE["cleanup_days"], 7)
        self.assertEqual(DEFAULT_PROFILE["language"], "en")

    def test_set_profile_starts_from_defaults(self):
        st = {"profile": None}
        set_profile(st, {"language": "es", "account_types": ["team", "personal"]})
        self.assertEqual(st["profile"]["language"], "es")
        self.assertEqual(st["profile"]["role"], "member")

    def test_rejects_unknown_profile_key(self):
        with self.assertRaises(ValueError):
            set_profile({"profile": None}, {"email": "x@y"})

    def test_rejects_bad_values(self):
        for bad in ({"language": "fr"}, {"role": "boss"},
                    {"account_types": ["team", "other"]},
                    {"interval_days": 0}, {"work_dirs": "notalist"}):
            with self.assertRaises(ValueError, msg=bad):
                set_profile({"profile": None}, bad)

    def test_saved_file_has_no_extra_keys(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "s.json"
            st = load_state(p)
            set_profile(st, {"language": "es"})
            save_state(p, st)
            data = json.loads(p.read_text())
            self.assertEqual(set(data), {"profile", "answers", "last_run", "last_nag"})


if __name__ == "__main__":
    unittest.main()
