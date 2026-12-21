"""Offline regression tests for the public catalog collector."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import collect_zybooks as c
from common import mapping

DATE = "2026-12-20"
CARD = """<a class="zybook-catalog-link" href="/catalog/example/">
<h3 class="slide-entry-title">Example &amp; Test</h3>
<div class="slide-entry-excerpt">Short public description.</div></a>"""
PAGE = """<h1>Example &amp; Test</h1>
<p class="zybook-eyebrow">Updated March 2025</p>
<main><div class="entry-content-wrapper"><div class="flex_column av_one_third">
<div class="toc"><h2>Table of Contents</h2>
<section><p class="toggler" aria-controls="toggle-id-1">1. First chapter</p>
<div class="toggle_wrap" id="toggle-id-1"><div class="toggle_content"><p>1.1 Alpha<br>
1.2 LAB: Beta<br>1.3 PRACTICE: Gamma<br>1.4 API &amp; <em>data</em></p></div></div></section>
<section><p class="toggler" aria-controls="toggle-id-2">2. Next chapter</p>
<div class="toggle_wrap" id="toggle-id-2"><div class="toggle_content"><p>2.1 Delta</p></div></div></section>
</div>
<p>Sidebar text that must not be collected.</p></div>
<div class="flex_column av_three_fifth">
<section><div class="avia_textblock">
<h2>Detailed <span>description</span></h2>
<h3>Intended audience</h3>
<ul><li>First benefit</li><li>Second &amp; <span>third</span> benefit</li></ul>
<p>A substantive paragraph with <a href="/catalog/another/">a related title</a>.</p>
<h5>Read <a href="https://example.org/more">more</a></h5>
</div></section>
<section><div class="avia_textblock"><h2>The book's approach</h2>
<p>Another book-specific paragraph.</p></div></section>
<div class="avia_textblock"><h3>Standalone promotional heading</h3></div>
<div class="avia_textblock"><h2>What is a zyBook?</h2><p>Generic content.</p></div>
<div class="avia_textblock"><h2>Author</h2><p>Example Author</p></div>
</div></div></main>
<div><h2>Related books</h2><p>3.1 unrelated</p>
<p class="toggler" aria-controls="related">99. Unrelated</p></div>"""


def template() -> str:
    lines = ["---"] + [f'{key}: "<value>"' for key in c.TOP]
    lines.extend(["sources:", *(f'  {key}: "<url>"' for key in c.SOURCE_FIELDS),
                  "applicable_courses: []", "custom_course_zybooks: []",
                  "toc_mapping_guide:", *(f'  {key}: "<value>"' for key in c.GUIDE_FIELDS),
                  "---"])
    lines.extend(f"\n## {name}\n\n<placeholder>" for name in c.BODY_HEADINGS)
    return ("\n".join(lines) + "\n").replace(
        "## Catalog Description\n\n<placeholder>",
        "## Catalog Description\n\n### Catalog-card excerpt\n\n<placeholder>"
        "\n\n### Book-page description\n\n<placeholder>",
    )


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

    def test_nested_card_does_not_supply_outer_card_metadata(self) -> None:
        # HTMLParser can nest links when publisher markup has a missing end tag.
        html = ('<a class="zybook-catalog-link" href="/catalog/outer/">'
                + CARD + '</a>')
        cards, _ = c.discover(html)
        self.assertEqual(cards["outer"].title, "")
        self.assertEqual(cards["outer"].description, "")
        self.assertEqual(cards["example"].description, "Short public description.")
        self.assertTrue(any("nested" in i.lower() for i in cards["outer"].issues))

    def test_excerpt_containing_nested_card_is_not_concatenated(self) -> None:
        html = ('<a class="zybook-catalog-link" href="/catalog/outer/">'
                '<div class="slide-entry-excerpt">Outer excerpt.'
                + CARD + '</div></a>')
        cards, _ = c.discover(html)
        self.assertEqual(cards["outer"].description, "")
        self.assertTrue(any("candidate omitted" in i for i in cards["outer"].issues))
        self.assertEqual(cards["example"].description, "Short public description.")

    def test_excerpt_in_explicit_single_book_card_wrapper(self) -> None:
        html = ('<article class="slide-entry">'
                '<a class="zybook-catalog-link" href="/catalog/first/">View</a>'
                '<h3 class="slide-entry-title">First</h3>'
                '<div class="slide-entry-excerpt">First excerpt.</div></article>'
                '<article class="slide-entry">'
                '<a class="zybook-catalog-link" href="/catalog/second/">View</a>'
                '<h3 class="slide-entry-title">Second</h3>'
                '<div class="slide-entry-excerpt">Second excerpt.</div></article>')
        cards, _ = c.discover(html)
        self.assertEqual(cards["first"].title, "First")
        self.assertEqual(cards["first"].description, "First excerpt.")
        self.assertEqual(cards["second"].description, "Second excerpt.")

    def test_ambiguous_wrapper_does_not_supply_sibling_excerpt(self) -> None:
        html = ('<article class="slide-entry">'
                '<a class="zybook-catalog-link" href="/catalog/outer/">View</a>'
                '<div class="slide-entry-excerpt">Ambiguous excerpt.</div>'
                + CARD + '</article>')
        cards, _ = c.discover(html)
        self.assertEqual(cards["outer"].description, "")
        self.assertEqual(cards["example"].description, "Short public description.")

    def test_no_arbitrary_parent_fallback_or_template_card(self) -> None:
        html = ('<div><a class="zybook-catalog-link" href="/catalog/outer/">View</a>'
                '<div class="slide-entry-excerpt">Not explicitly associated.</div></div>'
                '<template>' + CARD + '</template>')
        cards, _ = c.discover(html)
        self.assertEqual(set(cards), {"outer"})
        self.assertEqual(cards["outer"].description, "")

    def test_conflicting_excerpts_are_not_resolved_by_card_order(self) -> None:
        conflicting = CARD.replace("Short public description.", "Different excerpt.")
        for html in (CARD + conflicting, conflicting + CARD):
            cards, warnings = c.discover(html)
            self.assertEqual(cards["example"].description, "")
            self.assertTrue(any("conflicting" in w.lower() for w in warnings))
            snap = c.extract(cards["example"], PAGE, DATE, "sha-test")
            self.assertTrue(any("conflicting" in i.lower() for i in snap.issues))
            self.assertEqual(snap.description_source, "")
            self.assertTrue(snap.page_description)

    def test_conflicting_excerpts_within_one_anchor(self) -> None:
        html = CARD.replace('</a>', '<div class="slide-entry-excerpt">Other.</div></a>')
        cards, _ = c.discover(html)
        self.assertEqual(cards["example"].description, "")

    def test_conflicting_card_titles_withhold_excerpt(self) -> None:
        cards, _ = c.discover(CARD + CARD.replace("Example &amp; Test", "Other title"))
        self.assertEqual(cards["example"].title, "")
        self.assertEqual(cards["example"].description, "")
        self.assertTrue(any("card titles conflict" in i for i in cards["example"].issues))

    def test_card_page_title_disagreement_withholds_excerpt(self) -> None:
        card = c.discover(CARD.replace("Example &amp; Test", "Other title"))[0]["example"]
        snap = c.extract(card, PAGE, DATE, "sha-test")
        self.assertEqual(snap.title, "Example & Test")
        self.assertEqual(snap.description, "")
        self.assertEqual(snap.description_source, "")
        self.assertTrue(snap.page_description)
        self.assertTrue(any("excerpt withheld" in i for i in snap.issues))

    def test_typographic_title_variants_preserve_excerpt_and_exact_page_title(self) -> None:
        card_html = CARD.replace("Example &amp; Test", "Example - Test")
        variant = card_html.replace("Example - Test", "Example – Test")
        cards, _ = c.discover(card_html + variant)
        page = PAGE.replace("Example &amp; Test", "Example – Test")
        snap = c.extract(cards["example"], page, DATE, "sha-test")
        self.assertEqual(snap.title, "Example – Test")
        self.assertEqual(snap.description, "Short public description.")
        self.assertTrue(any("typograph" in i for i in snap.issues))
        old = c.Baseline("old.md", "active", title="Example - Test", entries=snap.entries)
        self.assertTrue(any("only typographically" in i for i in c.compare(old, snap)["issues"]))
        self.assertNotEqual(c.title_key("Example C++"), c.title_key("Example C#"))
        self.assertEqual(c.title_key("O’Reilly – Example"), c.title_key("O'Reilly - Example"))

    def test_shared_excerpt_is_preserved_and_flagged_for_each_book(self) -> None:
        other = CARD.replace('/catalog/example/', '/catalog/other/').replace(
            'Example &amp; Test', 'Other')
        cards, warnings = c.discover(CARD + other)
        for slug in ("example", "other"):
            self.assertEqual(cards[slug].description, "Short public description.")
            self.assertTrue(any("identical" in i.lower() for i in cards[slug].issues))
        self.assertTrue(any("identical" in w.lower() for w in warnings))
        snap = c.extract(cards["example"], PAGE, DATE, "sha-test")
        self.assertTrue(any("identical" in i.lower() for i in snap.issues))
        self.assertIn("Identical catalog-card excerpt", c.inventory(snap, c.template_fields(template())))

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
        sources = mapping(meta["sources"])
        if sources is None:
            self.fail("Expected sources metadata to be a mapping.")
        self.assertEqual(sources["toc"], snap.url)
        self.assertEqual(sources["about"], "")
        self.assertEqual(meta["applicable_courses"], [])
        self.assertIn("Updated March 2025", "\n".join(body))
        self.assertNotIn("Unrelated", "\n".join(body))

    def test_both_descriptions_in_inventory(self) -> None:
        snap = snapshot()
        self.assertEqual(snap.description, "Short public description.")
        self.assertEqual(snap.description_source, c.CATALOG)
        self.assertEqual(snap.page_description_source, snap.url)
        expected = (
            "#### Detailed description\n\n##### Intended audience\n\n"
            "- First benefit\n- Second & third benefit\n\n"
            "A substantive paragraph with "
            "[a related title](https://www.zybooks.com/catalog/another/).\n\n"
            "###### Read [more](https://example.org/more)\n\n"
            "#### The book's approach\n\nAnother book-specific paragraph."
        )
        self.assertEqual(snap.page_description, expected)
        meta, body = c.front_matter(c.inventory(snap, c.template_fields(template())))
        self.assertEqual(meta["title"], "Example & Test")
        self.assertFalse(any(line.startswith("# ") for line in body))
        self.assertIn("### Catalog-card excerpt", body)
        self.assertIn("### Book-page description", body)
        self.assertIn("Short public description.", body)
        self.assertIn(expected, "\n".join(body))
        for excluded in ("Generic content", "Sidebar text", "Example Author",
                         "Standalone promotional heading"):
            self.assertNotIn(excluded, snap.page_description)

    def test_description_independent_of_toc_and_missing_sources(self) -> None:
        page = PAGE.replace("av_three_fifth", "av_two_third").replace(
            "Table of Contents", "Topics Covered")
        self.assertTrue(snapshot(page).page_description)
        self.assertTrue(snapshot(page).toc_issues)
        page = PAGE.replace("av_three_fifth", "unknown-layout")
        snap = snapshot(page)
        self.assertFalse(snap.page_description)
        self.assertEqual(snap.description, "Short public description.")
        self.assertTrue(any("description column" in x for x in snap.issues))
        self.assertFalse(snap.toc_issues)
        card = c.Card("example", c.CATALOG + "example/")
        snap = c.extract(card, PAGE + '<meta name="description" content="SEO only">',
                         DATE, "sha-test")
        self.assertFalse(snap.description)
        self.assertTrue(snap.page_description)
        self.assertTrue(any("catalog-card excerpt" in x for x in snap.issues))

    def test_ambiguous_description_layout(self) -> None:
        wrapper = PAGE.split("<main>", 1)[1].split("</main>", 1)[0]
        page = PAGE.replace("</main>", wrapper + "</main>")
        snap = snapshot(page)
        self.assertFalse(snap.page_description)
        self.assertTrue(any("ambiguous book-page description" in x for x in snap.issues))

    def test_links_and_nested_lists(self) -> None:
        page = PAGE.replace(
            "<li>First benefit</li>",
            '<li>First benefit<ol start="3"><li>Nested item</li></ol></li>',
        ).replace(
            'href="/catalog/another/"',
            'href="javascript:alert(1)"',
        )
        desc = snapshot(page).page_description
        self.assertIn("- First benefit\n    3. Nested item", desc)
        self.assertIn("with a related title.", desc)
        self.assertNotIn("javascript:", desc)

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

    def test_redundant_leading_chapter_heading_is_normalized_and_documented(self) -> None:
        page = PAGE.replace("1.1 Alpha", "1. First chapter<br>1.1 Alpha")
        snap = snapshot(page)
        original = snapshot()
        self.assertEqual(snap.lines, original.lines)
        self.assertEqual(snap.entries, original.entries)
        self.assertFalse(snap.toc_issues)
        note = ("ToC normalization: omitted redundant chapter heading "
                "'1. First chapter' repeated at the start of its own accordion panel.")
        self.assertIn(note, snap.issues)
        draft = c.inventory(snap, c.template_fields(template()))
        self.assertIn(note, draft.split("## Collection Notes\n", 1)[1])

    def test_distinct_or_nonleading_chapter_headings_are_not_suppressed(self) -> None:
        for panel in (
            "1. Other chapter<br>1.1 Alpha",
            "1. first chapter<br>1.1 Alpha",
            "Chapter 1. First chapter<br>1.1 Alpha",
            "1.1 Alpha<br>1. First chapter",
        ):
            with self.subTest(panel=panel):
                snap = snapshot(PAGE.replace("1.1 Alpha", panel))
                self.assertIn("Duplicate locator 1.", snap.toc_issues)
                self.assertFalse(any("ToC normalization:" in i for i in snap.issues))

    def test_equal_headings_in_separate_accordions_remain_duplicates(self) -> None:
        page = PAGE.replace("2. Next chapter", "1. First chapter").replace(
            "2.1 Delta", "1.1 Delta")
        snap = snapshot(page)
        self.assertIn("Duplicate locator 1.", snap.toc_issues)
        self.assertIn("Duplicate locator 1.1.", snap.toc_issues)
        self.assertFalse(any("ToC normalization:" in i for i in snap.issues))

    def test_alternate_toc_formats_preserve_original_lines(self) -> None:
        page = (PAGE.replace("1. First chapter", "Chapter 1. First chapter")
                .replace("1.1 Alpha", "1.1Alpha")
                .replace("1.2 LAB: Beta", "“1.2 LAB: Beta")
                .replace("2. Next chapter", "2 Appendix: Next chapter"))
        snap = snapshot(page)
        self.assertEqual([e.locator for e in snap.entries],
                         ["1", "1.1", "1.2", "1.3", "1.4", "2", "2.1"])
        self.assertEqual(snap.entries[0].title, "First chapter")
        self.assertEqual(snap.entries[1].title, "Alpha")
        self.assertEqual(snap.entries[2].kind, "lab")
        self.assertEqual(snap.entries[5].title, "Appendix: Next chapter")
        self.assertIn("Chapter 1. First chapter", snap.lines)
        self.assertIn("   1.1Alpha", snap.lines)
        self.assertIn("   “1.2 LAB: Beta", snap.lines)
        self.assertIn("2 Appendix: Next chapter", snap.lines)
        self.assertTrue(any("Compact ToC locator" in i for i in snap.toc_issues))
        self.assertTrue(any("leading opening quote" in i for i in snap.toc_issues))
        self.assertFalse(any("Orphan entry" in i for i in snap.toc_issues))

    def test_missing_number_not_inferred_and_duplicate_retained(self) -> None:
        entries, issues = c.inspect_lines(["Chapter 1. Example", ".1 Alpha", "1.2 Beta", "1.2 Gamma"])
        self.assertEqual([e.locator for e in entries], ["1", "1.2", "1.2"])
        self.assertIn("Unrecognized ToC line: .1 Alpha", issues)
        self.assertIn("Duplicate locator 1.2.", issues)

    def test_starred_lab_marker_is_preserved(self) -> None:
        snap = snapshot(PAGE.replace("1.2 LAB: Beta", "1.2 LAB*: Beta"))
        self.assertFalse(snap.toc_issues)
        self.assertEqual(snap.entries[2], c.Occurrence("1.2", "LAB*: Beta", "lab"))
        self.assertIn("   1.2 LAB*: Beta", snap.lines)

    def test_shared_toc_panel_is_not_counted_twice(self) -> None:
        page = PAGE.replace('aria-controls="toggle-id-2"', 'aria-controls="toggle-id-1"')
        snap = snapshot(page)
        self.assertEqual([e.locator for e in snap.entries], ["1", "2"])
        self.assertTrue(any("referenced by multiple toggles" in i for i in snap.toc_issues))

    def test_placeholder_text_retained_and_flagged(self) -> None:
        snap = snapshot(PAGE.replace("2. Next chapter", "Chapter 2. Next chapter Toggle Title"))
        self.assertIn("Chapter 2. Next chapter Toggle Title", snap.lines)
        self.assertTrue(any("possible placeholder text" in i for i in snap.toc_issues))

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
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["books"][0]["catalog_card_excerpt"],
                             "Short public description.")
            self.assertIn("#### Detailed description", report["books"][0]["page_description"])
            self.assertEqual(report["books"][0]["page_description_source"],
                             c.CATALOG + "example/")
            self.assertFalse((root / "bad").exists())

    def test_capture_exact_bytes_and_replay_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            root = base / "repo"
            (root / "templates").mkdir(parents=True)
            (root / "templates/zybook-title.md").write_text(template(), encoding="utf-8")
            (root / "zybooks").mkdir()
            card = CARD.replace("Example &amp; Test", "Example – Test").encode("cp1252")
            page = PAGE.replace("Example &amp; Test", "Example – Test").encode("cp1252")
            live_output = base / "live"
            args = ["collector", "--root", str(root), "--live", "--save-html",
                    "--output", str(live_output)]
            with (contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()),
                  patch.object(c, "Fetcher") as fetcher, patch.object(sys, "argv", args)):
                fetcher.return_value.get.side_effect = [c.Capture(card, "cp1252", DATE),
                                                       c.Capture(page, "cp1252", "2026-12-21")]
                self.assertEqual(c.main(), 0)
                self.assertEqual(fetcher.return_value.get.call_count, 2)
            html = live_output / "html"
            self.assertEqual((html / "catalog.html").read_bytes(), card)
            self.assertEqual((html / "example.html").read_bytes(), page)
            manifest = json.loads((html / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["files"]["example.html"], {
                "url": c.CATALOG + "example/", "sha256": c.digest(page),
                "encoding": "cp1252", "retrieved": "2026-12-21"})
            report = json.loads((live_output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["catalog_html_path"], "html/catalog.html")
            self.assertEqual(report["books"][0]["html_path"], "html/example.html")
            replay = base / "replay"
            offline = ["collector", "--root", str(root), "--html-dir", str(html),
                       "--retrieved", DATE, "--output", str(replay)]
            with (contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()),
                  patch.object(c, "Fetcher") as fetcher, patch.object(sys, "argv", offline)):
                self.assertEqual(c.main(), 0)
                fetcher.assert_not_called()
            replay_report = json.loads((replay / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(replay_report["catalog_sha256"], report["catalog_sha256"])
            self.assertEqual(replay_report["books"][0]["html_sha256"], c.digest(page))
            self.assertEqual(replay_report["books"][0]["title"], "Example – Test")
            self.assertEqual(replay_report["books"][0]["retrieved"], "2026-12-21")
            (html / "example.html").write_bytes(page + b"changed")
            with (contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()),
                  patch.object(sys, "argv", offline[:-1] + [str(base / "tampered")])):
                self.assertEqual(c.main(), 1)
            bad = json.loads((base / "tampered/report.json").read_text(encoding="utf-8"))
            self.assertEqual(bad["books"][0]["status"], "error")
            self.assertIn("hash differs", bad["books"][0]["issues"][0])

    def test_capture_preserved_on_parse_failure_and_preview_guard(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            root = base / "repo"
            (root / "templates").mkdir(parents=True)
            (root / "templates/zybook-title.md").write_text(template(), encoding="utf-8")
            (root / "zybooks").mkdir()
            html = base / "fixtures"
            html.mkdir()
            (html / "catalog.html").write_bytes(CARD.encode("utf-8"))
            broken = b"<p>No page title</p>"
            (html / "example.html").write_bytes(broken)
            output = base / "out"
            args = ["collector", "--root", str(root), "--html-dir", str(html),
                    "--retrieved", DATE, "--save-html"]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with patch.object(sys, "argv", args), self.assertRaises(SystemExit):
                    c.main()
                with patch.object(sys, "argv", args + ["--output", str(output)]):
                    self.assertEqual(c.main(), 1)
            self.assertEqual((output / "html/example.html").read_bytes(), broken)
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["books"][0]["status"], "error")
            self.assertEqual(report["books"][0]["html_sha256"], c.digest(broken))
            self.assertEqual(report["books"][0]["html_path"], "html/example.html")
            # Even initial catalog discovery failures retain the raw source.
            (html / "catalog.html").write_bytes(b"<p>Unrecognized catalog layout</p>")
            catalog_failure = base / "catalog-failure"
            with (contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()),
                  patch.object(sys, "argv", args + ["--output", str(catalog_failure)])):
                self.assertEqual(c.main(), 1)
            self.assertEqual((catalog_failure / "html/catalog.html").read_bytes(),
                             b"<p>Unrecognized catalog layout</p>")

    def test_template_drift_and_strict_yaml(self) -> None:
        with self.assertRaises(ValueError):
            c.template_fields(template().replace("## Collection Notes", "## Other"))
        with self.assertRaises(ValueError):
            c.template_fields(template().replace("## Catalog Description",
                                                 "# Duplicate title\n\n## Catalog Description"))
        with self.assertRaises(ValueError):
            c.front_matter("---\nkey: 1\nkey: 2\n---\n")

    def test_fetcher_policy(self) -> None:
        from http.client import HTTPMessage
        from urllib.request import Request
        from urllib.robotparser import RobotFileParser
        with self.assertRaises(c.StopCollection):
            c.RedirectPolicy().redirect_request(Request(c.CATALOG), io.BytesIO(), 302, "", HTTPMessage(),
                                                "https://example.org/catalog/")
        fetcher = object.__new__(c.Fetcher)
        fetcher.robots = RobotFileParser()
        fetcher.robots.parse(["User-agent: *", "Disallow: /catalog/"])
        with self.assertRaises(c.StopCollection):
            fetcher.get(c.CATALOG)


if __name__ == "__main__":
    unittest.main()

