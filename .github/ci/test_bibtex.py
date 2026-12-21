"""Offline BibTeX generation tests using synthetic book inventories."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from common import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import generate_bibtex as bibtex

METADATA = '''---
book_id: "example"
title: "Example & Python"
publisher: "zyBooks"
release: "2025-09"
configuration: "evaluation-with-zylabs"
retrieved: "2026-12-20"
sources:
  catalog: "https://www.zybooks.com/catalog/example/"
  about: "https://learn.zybooks.com/zybook/EvaluationExample"
---
'''

TABLE = '''## About this material

~~~text
## Example & Python
### Authors and contributors

| Authors | First Person / University<br>Second Person / College |
| ------- | --------------------------------------------------- |
|         | Third Person / University |
| Senior contributors | Not An Author / Organization |

### Current release
~~~

## Collection Notes
'''

PLAIN = '''## About this material

Authors and contributors
Author\tFirst Person / University
Second Person / University
Senior Contributors\tNot An Author / Organization
Another Contributor / Organization
Current release
'''


class BibTeXTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.book = self.root / "zybooks/example"
        self.book.mkdir(parents=True)
        self.source = self.book / "example.md"
        self.source.write_text(METADATA + TABLE, encoding="utf-8")
        self.destination = self.book / "example.bib"

    def run_script(self, *extra: str) -> int:
        args = ["generate_bibtex.py", "--root", str(self.root), *extra]
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return bibtex.main()

    def test_table_author_extraction_and_fields(self) -> None:
        key, entry, warnings = bibtex.make_entry(self.source, "example")
        self.assertEqual(key, "zybooks-example-2025-09-evaluation-with-zylabs")
        self.assertIn("author = {First Person and Second Person and Third Person}", entry)
        self.assertNotIn("Not An Author", entry)
        self.assertIn(r"title = {{Example \& Python}}", entry)
        self.assertIn("year = {2025}", entry)
        self.assertIn("month = sep", entry)
        self.assertIn("url = {https://www.zybooks.com/catalog/example/}", entry)
        self.assertNotIn("learn.zybooks.com", entry)
        self.assertEqual(warnings, [])

    def test_tab_separated_author_extraction(self) -> None:
        self.assertEqual(bibtex.authors(PLAIN), ["First Person", "Second Person"])
        self.assertEqual(bibtex.authors("## Collection Notes\n" + PLAIN.replace("## About this material", "")), [])

    def test_unknown_author_and_release_are_not_invented(self) -> None:
        self.source.write_text(METADATA.replace('"2025-09"', '"<YYYY-MM>"') + PLAIN.replace("Author\t", "Contributor\t"), encoding="utf-8")
        key, entry, warnings = bibtex.make_entry(self.source, "example")
        self.assertIn("unknown-release", key)
        self.assertNotIn("author =", entry)
        self.assertNotIn("year =", entry)
        self.assertNotIn("month =", entry)
        self.assertNotIn("2026-12-20", entry)
        self.assertEqual(len(warnings), 2)

    def test_dry_run_apply_and_no_overwrite(self) -> None:
        pending = self.root / "zybooks/todo/pending"
        pending.mkdir(parents=True)
        (pending / "pending.md").write_text("not an inventory", encoding="utf-8")
        archived = self.book / "previous-releases/2024-01"
        archived.mkdir(parents=True)
        (archived / "old.md").write_text("not an active inventory", encoding="utf-8")
        self.assertEqual(self.run_script(), 0)
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.run_script("--apply"), 0)
        contents = self.destination.read_bytes()
        self.assertIn(b"@book{", contents)
        self.assertNotIn(b"\r\n", contents)
        self.assertEqual(self.run_script("--apply"), 0)
        self.assertEqual(self.destination.read_bytes(), contents)
        self.assertFalse(list(pending.glob("*.bib")))
        self.assertFalse(list(archived.glob("*.bib")))
        self.destination.write_text("reviewed citation", encoding="utf-8")
        self.assertEqual(self.run_script("--apply"), 1)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "reviewed citation")

    def test_multiple_configurations_one_bibliography(self) -> None:
        (self.book / "second.md").write_text(METADATA.replace("evaluation-with-zylabs", "evaluation") + PLAIN, encoding="utf-8")
        self.assertEqual(self.run_script("--apply"), 0)
        self.assertEqual(self.destination.read_text(encoding="utf-8").count("@book{"), 2)

    def test_ambiguous_identity_rejected(self) -> None:
        (self.book / "second.md").write_text(METADATA + PLAIN, encoding="utf-8")
        self.assertEqual(self.run_script("--apply"), 1)
        self.assertFalse(self.destination.exists())

    def test_duplicate_yaml_key_rejected(self) -> None:
        self.source.write_text(METADATA.replace('publisher: "zyBooks"', 'publisher: "zyBooks"\npublisher: "Other"') + TABLE, encoding="utf-8")
        self.assertEqual(self.run_script("--apply"), 1)
        self.assertFalse(self.destination.exists())

    def test_non_string_yaml_key_rejected(self) -> None:
        self.source.write_text(METADATA.replace('  catalog:', '  123:') + TABLE, encoding="utf-8")
        self.assertEqual(self.run_script("--apply"), 1)
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
