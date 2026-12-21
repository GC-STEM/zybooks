"""Regression checks for configuration, links, and non-executing syntax parsers."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from check_links import command
from check_readme_commands import examples, syntax_check
from check_repository import unique_json, workflow_errors
from common import load_yaml, report_path


class CITests(unittest.TestCase):
    def test_workflow_policy(self) -> None:
        step: dict[str, object] = {"uses": "actions/checkout@" + "a" * 40, "with": {"persist-credentials": False}}
        good: dict[str, object] = {"on": ["push"], "permissions": {"contents": "read"}, "jobs": {"test": {"timeout-minutes": 10, "steps": [step]}}}
        self.assertEqual(workflow_errors(good), [])
        step["uses"] = "actions/checkout@main"
        good["on"] = ["pull_request_target"]
        self.assertGreaterEqual(len(workflow_errors(good)), 2)

    def test_duplicate_keys(self) -> None:
        with self.assertRaises(yaml.constructor.ConstructorError):
            load_yaml("key: 1\nkey: 2\n")
        with self.assertRaises(ValueError):
            unique_json([("key", 1), ("key", 2)])

    def test_fences(self) -> None:
        source = "```text\nnot executable\n```\n\n```bash\necho example\n```\n\n```powershell\nWrite-Host example\n```\n"
        self.assertEqual([x[1] for x in examples(source)], ["bash", "powershell"])

    @unittest.skipUnless(shutil.which("bash"), "Bash unavailable")
    def test_bash_syntax_never_executes(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "must-not-exist"
            self.assertIsNone(syntax_check("bash", f'touch "{path.as_posix()}"\n'))
            self.assertFalse(path.exists())
            self.assertIsNotNone(syntax_check("bash", "if true; then\n"))

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell unavailable")
    def test_powershell_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "must-not-exist"
            self.assertIsNone(syntax_check("powershell", f'New-Item "{path.as_posix()}"\n'))
            self.assertFalse(path.exists())
            self.assertIsNotNone(syntax_check("powershell", "if ($true) {\n"))

    def test_report_never_overwrites_sources(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            tracked = root / "README.md"
            tracked.write_text("# Keep\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
            with self.assertRaises(ValueError):
                report_path(root, tracked)
            with self.assertRaises(ValueError):
                report_path(root, root / "zybooks/example/report.json")
            self.assertEqual(report_path(root, root / "out.json"), root / "out.json")

    def test_link_scope(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            for name in ("README.md", ".github/ci/README.md", "zybooks/book/book.md", "templates/zybook-title.md"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# Example\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            args = command(root, "internal", root / "report.md")
            self.assertIn("--offline", args)
            self.assertIn(str(root / "README.md"), args)
            self.assertNotIn(str(root / "zybooks/book/book.md"), args)
            self.assertNotIn(str(root / "templates/zybook-title.md"), args)
            self.assertNotIn("--offline", command(root, "external", root / "report.md"))


if __name__ == "__main__":
    unittest.main()
