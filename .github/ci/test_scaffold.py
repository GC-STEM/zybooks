"""Scaffold regression tests use local HTML and mocked network access only."""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from common import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import scaffold_zybooks as scaffold

CATALOG = '<a href="/catalog/example/">Example</a><a href="https://evil.example/catalog/bad/">Bad</a><a href="/catalog/todo/">Reserved</a>'
TEMPLATE = '---\ntitle: "<Exact zyBook title>"\nbook_id: "<Local book identifier>"\nsources:\n  catalog: "<URL>"\n---\n# <Exact zyBook title>\n'


class ScaffoldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        template = self.root / "templates/zybook-title.md"
        template.parent.mkdir()
        template.write_text(TEMPLATE, encoding="utf-8")
        self.html = self.root / "catalog.html"
        self.html.write_text(CATALOG, encoding="utf-8")

    def run_scaffold(self, *extra: str) -> int:
        args = ["scaffold_zybooks.py", "--root", str(self.root), "--catalog-html", str(self.html), *extra]
        with patch.object(sys, "argv", args), patch.object(scaffold, "fetch", return_value="<h1>Example &amp; Test</h1>"), patch.object(scaffold.time, "sleep"), contextlib.redirect_stdout(io.StringIO()):
            return scaffold.main()

    def test_links(self) -> None:
        self.assertEqual(set(scaffold.book_links(CATALOG)), {"example"})

    def test_dry_run_and_apply_without_empty_template_directory(self) -> None:
        self.assertEqual(self.run_scaffold(), 0)
        self.assertFalse((self.root / "zybooks").exists())
        self.assertEqual(self.run_scaffold("--apply"), 0)
        book = self.root / "zybooks/example/example.md"
        self.assertIn('title: "Example & Test"', book.read_text(encoding="utf-8"))
        self.assertTrue((book.parent / "previous-releases").is_dir())
        book.write_text("existing data", encoding="utf-8")
        self.assertEqual(self.run_scaffold("--apply"), 0)
        self.assertEqual(book.read_text(encoding="utf-8"), "existing data")

    def test_skip_pending(self) -> None:
        pending = self.root / "zybooks/todo/Example.md"
        pending.parent.mkdir(parents=True)
        pending.write_text("pending", encoding="utf-8")
        self.assertEqual(self.run_scaffold("--apply"), 0)
        self.assertFalse((self.root / "zybooks/example").exists())
        self.assertEqual(pending.read_text(encoding="utf-8"), "pending")


if __name__ == "__main__":
    unittest.main()
