import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from tutela.checks import DATA_CLASS_HEADING, read_data_class  # noqa: E402


class TestPluginFiles(unittest.TestCase):
    def test_hook_runs_checker_in_hook_mode(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())
        entries = hooks["hooks"]["SessionStart"]
        cmds = [h["command"] for e in entries for h in e["hooks"]]
        self.assertTrue(any("tutela_check.py" in c and "--hook" in c
                            and "${CLAUDE_PLUGIN_ROOT}" in c for c in cmds))
        for e in entries:
            for h in e["hooks"]:
                self.assertLessEqual(h.get("timeout", 600), 10)

    def test_marketplace_matches_manifest(self):
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
        self.assertEqual(market["plugins"][0]["name"], plugin["name"])
        self.assertEqual(market["plugins"][0]["source"], "./")

    def test_skill_frontmatter(self):
        text = (ROOT / "skills" / "tutela" / "SKILL.md").read_text()
        self.assertTrue(text.startswith("---\nname: tutela\n"))
        for word in ("explain", "setup", "audit", "--forget", "--show-state"):
            self.assertIn(word, text)

    def test_templates_parse_as_data_class(self):
        for lang in ("en", "es"):
            tpl = ROOT / "skills" / "tutela" / "templates" / f"claude_md_section.{lang}.md"
            body = tpl.read_text()
            self.assertIn(DATA_CLASS_HEADING, body)
            with tempfile.TemporaryDirectory() as t:
                (Path(t) / "CLAUDE.md").write_text(body)
                self.assertEqual(read_data_class(Path(t)), "RESTRICTED")


class TestSmoke(unittest.TestCase):
    def test_fresh_home_hook_and_report(self):
        with tempfile.TemporaryDirectory() as t:
            env = {k: v for k, v in os.environ.items() if not k.startswith(("DISABLE_", "CLAUDE_"))}
            base = [sys.executable, str(ROOT / "scripts" / "tutela_check.py"),
                    "--home", t, "--cwd", t, "--managed-dir", str(Path(t) / "none")]
            r = subprocess.run(base + ["--hook"], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0)
            self.assertIn("/tutela setup", json.loads(r.stdout)["systemMessage"])
            r = subprocess.run(base + ["--report"], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0)
            self.assertIn("Sandbox enabled", r.stdout)


if __name__ == "__main__":
    unittest.main()
