"""Synthetic inventory fixtures, independent of live publisher content."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from build_inventory import build
from check_inventory import audit_repository, valid_date
from check_mappings import validate

BASE = '''---
publisher: "zyBooks"
domain: "Test"
title: "Example Book"
book_id: "example"
configuration: "test"
release: "2026-09"
intended_adoption: ""
retrieved: "2026-12-19"
sources:
  catalog: "https://www.zybooks.com/catalog/example/"
  toc: ""
  about: ""
applicable_courses: []
custom_course_zybooks: []
toc_mapping_guide:
  url: ""
  file: ""
  previous_release: ""
  current_release: ""
  previous_version_id: ""
  current_version_id: ""
---

# Example Book

## Table of Contents

1. Chapter One
   1.1 Section
   1.2 LAB: Example
   1.3 PRACTICE: Example

## About this material

Synthetic fixture.

## Collection Notes
'''


class InventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def put(self, path: str, content: str) -> Path:
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", "--", path], cwd=self.root, check=True)
        return dest

    def test_collected_inventory(self) -> None:
        self.put("zybooks/example/example.md", BASE)
        a = audit_repository(self.root)
        self.assertFalse(a.failed())
        self.assertTrue(a.inventories[0].core_metadata_complete)
        self.assertEqual([e.kind for e in a.inventories[0].entries], ["chapter", "section", "lab", "practice_problem"])
        self.assertEqual(a.inventories[0].toc_status, "collected")
        self.assertEqual(a.inventories[0].entries[0].line, BASE.splitlines().index("1. Chapter One") + 1)

    def test_alternate_locators_match_collector_and_preserve_titles(self) -> None:
        s = (BASE.replace("1. Chapter One", "Chapter 1. Chapter One")
             .replace("1.1 Section", "1.1Section")
             .replace("1.2 LAB: Example", "“1.2 LAB: Example")
             .replace("## About this material", "2 Appendix: Reference\n   2.1 Table\n\n## About this material"))
        self.put("zybooks/todo/example/example.md", s)
        a = audit_repository(self.root)
        self.assertFalse(a.failed())
        self.assertEqual([e.locator for e in a.inventories[0].entries],
                         ["1", "1.1", "1.2", "1.3", "2", "2.1"])
        self.assertEqual(a.inventories[0].entries[0].title, "Chapter One")
        self.assertEqual(a.inventories[0].entries[1].title, "Section")
        self.assertEqual(a.inventories[0].entries[4].title, "Appendix: Reference")
        self.assertEqual(sum(f.code == "locator-format" for f in a.findings), 2)

    def test_starred_lab_marker_is_preserved(self) -> None:
        source = BASE.replace("1.2 LAB: Example", "1.2 LAB*: Example")
        self.put("zybooks/example/example.md", source)
        audit = audit_repository(self.root)
        self.assertFalse(audit.failed())
        entry = audit.inventories[0].entries[2]
        self.assertEqual((entry.locator, entry.title, entry.kind),
                         ("1.2", "LAB*: Example", "lab"))

    def test_pending_placeholder_and_duplicate_headings(self) -> None:
        s = BASE.replace('release: "2026-09"', 'release: "<YYYY-MM>"').replace('1. Chapter One\n   1.1 Section\n   1.2 LAB: Example\n   1.3 PRACTICE: Example', '<Paste unmodified Table of Contents here>')
        self.put("zybooks/todo/example/example.md", s + "\n## Table of Contents\n\n<Paste unmodified Table of Contents here>\n")
        a = audit_repository(self.root)
        self.assertFalse(a.failed())
        self.assertEqual(a.inventories[0].toc_status, "uncollected")
        self.assertEqual(len(a.inventories[0].entries), 0)
        self.assertIn("duplicate-heading", {f.code for f in a.findings})

    def test_pending_collected_and_flat_legacy(self) -> None:
        self.put("zybooks/todo/example.md", BASE)
        a = audit_repository(self.root)
        self.assertFalse(a.failed())
        self.assertTrue(a.failed(strict=True))
        self.assertEqual(a.inventories[0].toc_status, "collected")
        self.assertIn("flat-pending", {f.code for f in a.findings})

    def test_duplicate_yaml_key(self) -> None:
        self.put("zybooks/example/example.md", BASE.replace('domain: "Test"', 'domain: "Test"\ndomain: "Duplicate"'))
        a = audit_repository(self.root)
        self.assertTrue(a.failed())
        self.assertIn("yaml", {f.code for f in a.findings})

    def test_invalid_date_and_type(self) -> None:
        self.put("zybooks/example/example.md", BASE.replace('release: "2026-09"', 'release: "2026-13"').replace('retrieved: "2026-12-19"', 'retrieved: 2026-12-19'))
        a = audit_repository(self.root)
        self.assertTrue(a.failed())
        self.assertTrue({"date", "field-type"} <= {f.code for f in a.findings})
        self.assertFalse(valid_date("2026-02-30", False))
        self.assertTrue(valid_date("2024-02-29", False))

    def test_duplicate_locator_and_orphan(self) -> None:
        self.put("zybooks/example/example.md", BASE.replace("1.2 LAB:", "1.1 LAB:").replace("1.3 PRACTICE:", "2.3 PRACTICE:"))
        a = audit_repository(self.root)
        self.assertTrue(a.failed())
        self.assertTrue({"duplicate-locator", "orphan-entry"} <= {f.code for f in a.findings})

    def test_guide_and_identity_conflicts(self) -> None:
        self.put("zybooks/example/example.md", BASE.replace('file: ""', 'file: "missing.csv"'))
        self.put("zybooks/example/duplicate.md", BASE)
        a = audit_repository(self.root)
        self.assertTrue(a.failed())
        self.assertTrue({"guide-file", "duplicate-identity"} <= {f.code for f in a.findings})

    def test_guide_success_and_archive(self) -> None:
        self.put("zybooks/example/guide.csv", 'Old,New\n"1.1 Old","1.1 New"\n')
        self.put("zybooks/example/example.md", BASE.replace('file: ""', 'file: "guide.csv"'))
        self.put("zybooks/example/previous-releases/2025-09/example.md", BASE.replace('release: "2026-09"', 'release: "2025-09"'))
        a = audit_repository(self.root)
        self.assertFalse(a.failed())
        self.assertEqual(a.totals()["referenced supporting guides"], 1)
        self.assertIn("historical", {i.placement for i in a.inventories})

    def test_archive_mismatch_and_path_escape(self) -> None:
        self.put("zybooks/example/previous-releases/2025-09/example.md", BASE.replace('file: ""', 'file: "../guide.csv"'))
        a = audit_repository(self.root)
        self.assertTrue({"archive-release", "guide-path"} <= {f.code for f in a.findings})

    def test_build_and_mapping_fingerprints(self) -> None:
        self.put("zybooks/example/example.md", BASE)
        a = audit_repository(self.root)
        export = build(self.root)
        self.assertEqual(json.dumps(export, sort_keys=True), json.dumps(build(self.root), sort_keys=True))
        record = {"target_id": "T1", "curriculum_revision": "draft", "source_path": a.inventories[0].path, "source_sha256": a.inventories[0].sha256, "resource_type": "lab", "locator": "1.2", "title": "LAB: Example", "review_status": "candidate"}
        data = {"format": "zybooks-candidate-mappings-v1", "mappings": [record]}
        self.assertEqual(validate(data, a), [])
        record["source_sha256"] = "changed"
        self.assertTrue(validate(data, a))


if __name__ == "__main__":
    unittest.main()
