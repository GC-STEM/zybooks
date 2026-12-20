"""Offline regression tests for the public catalog collector."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import collect_zybooks as c  # noqa: E402

DATE = "2026-12-20"
CARD = """<a class="zybook-catalog-link" href="/catalog/example/">
<h3 class="slide-entry-title">Example &amp; Test</h3>
<div class="slide-entry-excerpt">Short public description.</div></a>"""
PAGE = """<h1>Example &amp; Test</h1>
<p class="zybook-eyebrow">Updated March 2025</p>
<div class="toc"><h2>Table of Contents</h2>
<section><p class="toggler" aria-controls="toggle-id-1">1. First chapter</p>
<div class="toggle_wrap" id="toggle-id-1"><div class="toggle_content"><p>1.1 Alpha<br>
1.2 LAB: Beta<br>1.3 PRACTICE: Gamma<br>1.4 API &amp; <em>data</em></p></div></div></section>
<section><p class="toggler" aria-controls="toggle-id-2">2. Next chapter</p>
<div class="toggle_wrap" id="toggle-id-2"><div class="toggle_content"><p>2.1 Delta</p></div></div></section>
</div>
<div class="avia_textblock"><h2>Author</h2><p>Example Author</p></div>
<div><h2>Related books</h2><p>3.1 unrelated</p>
<p class="toggler" aria-controls="related">99. Unrelated</p></div>"""


def template() -> str:
    lines = ["---"] + [f'{key}: "<value>"' for key in c.TOP]
    lines.extend(["sources:", *(f'  {key}: "<url>"' for key in c.SOURCE_FIELDS),
                  "applicable_courses: []", "custom_course_zybooks: []",
                  "toc_mapping_guide:", *(f'  {key}: "<value>"' for key in c.GUIDE_FIELDS),
                  "---"])
    lines.extend(f"\n## {name}\n\n<placeholder>" for name in c.BODY_HEADINGS)
    return "\n".join(lines) + "\n"


def snapshot(page: str = PAGE) -> c.Snapshot:
    card = c.discover(CARD)[0]["example"]
    return c.extract(card, page, DATE, "sha-test")


class CollectionTests(unittest.TestCase):
    def test_discovery_scoped_and_deduplicated(self) -> None:
        cards, _ = c.discover(CARD + CARD + '<a href="/catalog/unrelated/">x</a>'
                             + '<a class="zybook-catalog-link" href="https://other.org/catalog/bad/">x</a>')
        self.assertEqual(list(cards), ["example"])
        self.assertEqual(cards["example"].title, "Example & Test")
        with self.assertRaises(ValueError):
            c.discover("<a href='/catalog/example/'>not a card</a>")
        self.assertIsNone(c.catalog_slug("https://www.zybooks.com:bad/catalog/example/"))
        self.assertIsNone(c.catalog_slug("/catalog/con/"))

    def test_scoped_expanded_toc_and_metadata(self) -> None:
        snap = snapshot()
        self.assertEqual([i.locator for i in snap.entries], ["1", "1.1", "1.2", "1.3", "1.4", "2", "2.1"])
        self.assertEqual(snap.entries[4].title, "API & data")
        self.assertEqual([i.kind for i in snap.entries], [
            "chapter", "section", "lab", "practice_problem", "section", "chapter", "section"])
        self.assertFalse(snap.toc_issues)
        self.assertEqual(snap.updated, "Updated March 2025")
        self.assertEqual(snap.author_text, "Example Author")
        meta, body = c.front_matter(c.inventory(snap, c.template_fields(template())))
        self.assertEqual(meta["release"], "")
        self.assertEqual(meta["retrieved"], DATE)
        self.assertEqual(meta["configuration"], "public-catalog")
        self.assertEqual(meta["book_id"], "example")
        self.assertEqual(meta["sources"]["toc"], snap.url)
        self.assertEqual(meta["sources"]["about"], "")
        self.assertEqual(meta["applicable_courses"], [])
        self.assertIn("Updated March 2025", "\n".join(body))
        self.assertNotIn("Unrelated", "\n".join(body))

    def test_missing_panel_and_duplicate_number(self) -> None:
        broken = snapshot(PAGE.replace('id="toggle-id-2"', 'id="wrong"'))
        self.assertTrue(any("panel" in i for i in broken.toc_issues))
        dup = snapshot(PAGE.replace("1.3 PRACTICE", "1.2 PRACTICE"))
        self.assertTrue(any("Duplicate locator" in i for i in dup.toc_issues))
        old = c.Baseline("old.md", "active", entries=snapshot().entries)
        self.assertFalse(c.compare(old, dup)["comparable"])
        missing = snapshot(PAGE.replace("Table of Contents", "Other heading"))
        self.assertFalse(missing.entries)
        self.assertTrue(missing.toc_issues)

    def test_title_renumbering_addition_removal(self) -> None:
        chapter = c.Occurrence("1", "Example", "chapter")
        old = c.Baseline("old.md", "active", entries=[
            chapter, c.Occurrence("1.1", "Moved", "section"),
            c.Occurrence("1.2", "Previous wording", "section"),
            c.Occurrence("1.3", "Gone", "section")])
        new = c.Snapshot("example", "Example", c.CATALOG + "example/", DATE, entries=[
            chapter, c.Occurrence("1.4", "Moved", "section"),
            c.Occurrence("1.2", "New wording", "section"),
            c.Occurrence("1.5", "New", "section")])
        result = c.compare(old, new)
        self.assertEqual(result["counts"], {
            "possible_addition": 1, "possible_removal": 1,
            "possible_renumbering": 1, "possible_title_change_or_replacement": 1,
            "same_locator_title_type": 1})
        new.toc_issues.append("Missing panel.")
        old.issues.append("Partial baseline.")
        result = c.compare(old, new)
        self.assertIn("not_seen_in_catalog", result["counts"])
        self.assertIn("not_seen_in_baseline", result["counts"])

    def test_duplicate_title_no_false_renumber(self) -> None:
        old = c.Baseline("old.md", "active", entries=[
            c.Occurrence("1.1", "Repeated", "section"), c.Occurrence("2.3", "Repeated", "section")])
        new = c.Snapshot("example", "Example", c.CATALOG + "example/", DATE, entries=[
            c.Occurrence("1.4", "Repeated", "section"), c.Occurrence("2.5", "Repeated", "section")])
        result = c.compare(old, new)
        self.assertNotIn("possible_renumbering", result["counts"])
        self.assertTrue(any("Repeated titles" in i for i in result["issues"]))

    def test_existing_pending_duplicate_headings(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            f = root / "zybooks/todo/example/example.md"
            f.parent.mkdir(parents=True)
            f.write_text('---\nbook_id: "example"\n---\n## Table of Contents\n<placeholder>\n'
                         '## About this material\n1. Fake revision\n'
                         '## Table of Contents\n1. Chapter\n1.1 Actual\n', encoding="utf-8")
            records, _ = c.records(root)
            old = records["example"][0]
            self.assertEqual([i.title for i in old.entries], ["Chapter", "Actual"])
            self.assertTrue(old.issues)
            history = root / "zybooks/example/previous-releases/2025-06/example.md"
            history.parent.mkdir(parents=True)
            history.write_text(f.read_text(), encoding="utf-8")
            self.assertEqual(len(c.records(root)[0]["example"]), 1)

    def test_cli_offline_and_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            root = base / "repo"
            (root / "templates").mkdir(parents=True)
            (root / "templates/zybook-title.md").write_text(template(), encoding="utf-8")
            existing = root / "zybooks/todo/example/example.md"
            existing.parent.mkdir(parents=True)
            existing.write_text(template(), encoding="utf-8")
            source = base / "html"
            source.mkdir()
            (source / "catalog.html").write_text(CARD, encoding="utf-8")
            (source / "example.html").write_text(PAGE, encoding="utf-8")
            output = base / "run"
            args = ["collector", "--root", str(root), "--html-dir", str(source),
                    "--retrieved", DATE, "--output", str(output)]
            before = existing.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with patch.object(sys, "argv", args):
                    self.assertEqual(c.main(), 0)
                    self.assertEqual(c.main(), 1)
                with patch.object(sys, "argv", args[:-2]):
                    self.assertEqual(c.main(), 0)
                with patch.object(sys, "argv", args[:-1] + [str(root / "bad")]):
                    self.assertEqual(c.main(), 1)
            self.assertEqual(existing.read_bytes(), before)
            self.assertTrue((output / "zybooks/todo/example/previous-releases").is_dir())
            self.assertTrue((output / "zybooks/todo/example/example.md").is_file())
            self.assertTrue((output / "report.json").is_file())
            self.assertTrue((output / "report.md").is_file())
            self.assertFalse((root / "bad").exists())

    def test_template_drift_and_strict_yaml(self) -> None:
        with self.assertRaises(ValueError):
            c.template_fields(template().replace("## Collection Notes", "## Other"))
        with self.assertRaises(ValueError):
            c.front_matter("---\nkey: 1\nkey: 2\n---\n")

    def test_fetcher_policy(self) -> None:
        from urllib.request import Request
        from urllib.robotparser import RobotFileParser
        with self.assertRaises(c.StopCollection):
            c.RedirectPolicy().redirect_request(Request(c.CATALOG), None, 302, "", {},
                                                "https://example.org/catalog/")
        fetcher = object.__new__(c.Fetcher)
        fetcher.robots = RobotFileParser()
        fetcher.robots.parse(["User-agent: *", "Disallow: /catalog/"])
        with self.assertRaises(c.StopCollection):
            fetcher.get(c.CATALOG)


if __name__ == "__main__":
    unittest.main()
