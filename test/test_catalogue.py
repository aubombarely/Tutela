import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from tutela.catalogue import CatalogueError, applies, load_catalogue  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "catalogue_min.json"


def _write(data: dict) -> Path:
    fh = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(data, fh)
    fh.close()
    return Path(fh.name)


def _mutated(fn) -> Path:
    data = json.loads(FIXTURE.read_text())
    fn(data["entries"][0])
    return _write(data)


class TestLoad(unittest.TestCase):
    def test_loads_minimal(self):
        cat = load_catalogue(FIXTURE)
        self.assertEqual(cat["catalogue_version"], 1)
        self.assertEqual(len(cat["entries"]), 2)

    def test_rejects_unknown_check_type(self):
        p = _mutated(lambda e: e["check"].update(type="bogus"))
        with self.assertRaises(CatalogueError) as cm:
            load_catalogue(p)
        self.assertIn("ANT-env-feedback", str(cm.exception))

    def test_rejects_missing_es_text(self):
        p = _mutated(lambda e: e["title"].pop("es"))
        with self.assertRaises(CatalogueError):
            load_catalogue(p)

    def test_rejects_bad_severity(self):
        p = _mutated(lambda e: e.update(severity="critical"))
        with self.assertRaises(CatalogueError):
            load_catalogue(p)

    def test_rejects_auto_without_check(self):
        p = _mutated(lambda e: e.pop("check"))
        with self.assertRaises(CatalogueError):
            load_catalogue(p)


class TestApplies(unittest.TestCase):
    base = {"id": "X", "applies_if": {}}

    def _e(self, **applies_if):
        e = copy.deepcopy(self.base)
        e["applies_if"] = applies_if
        return e

    def test_account_types_overlap(self):
        e = self._e(account_types=["personal"])
        self.assertFalse(applies(e, {"account_types": ["team"]}, "darwin", None))
        self.assertTrue(applies(e, {"account_types": ["team", "personal"]}, "darwin", None))

    def test_role_and_machine(self):
        e = self._e(role=["org_admin"])
        self.assertFalse(applies(e, {"role": "member"}, "darwin", None))
        self.assertTrue(applies(e, {"role": "org_admin"}, "darwin", None))
        e = self._e(machine=["shared_server"])
        self.assertFalse(applies(e, {"machine": "laptop"}, "linux", None))
        self.assertTrue(applies(e, {"machine": "shared_server"}, "linux", None))

    def test_platforms(self):
        e = {"id": "X", "platforms": ["darwin", "linux"]}
        self.assertFalse(applies(e, {}, "win32", None))
        self.assertTrue(applies(e, {}, "linux", None))

    def test_data_class(self):
        e = self._e(data_class=["RESTRICTED"])
        self.assertTrue(applies(e, {}, "darwin", "RESTRICTED"))
        self.assertFalse(applies(e, {}, "darwin", "Open"))
        self.assertFalse(applies(e, {}, "darwin", None))


if __name__ == "__main__":
    unittest.main()
