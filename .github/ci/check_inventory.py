"""Validate collected zyBooks inventories; never edit source files."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import TypeGuard
from urllib.parse import urlsplit

import yaml

from common import (
    ROOT,
    load_yaml,
    mapping,
    report_path,
    safe_file,
    sequence,
    tracked_files,
)

sys.path.insert(0, str(ROOT / "scripts"))
from toc_locators import parse_locator

FIELDS = ("publisher", "domain", "title", "book_id", "configuration", "release",
          "intended_adoption", "retrieved")
NESTED = {
    "sources": ("catalog", "toc", "about", "toc_mapping_guide"),
    "toc_mapping_guide": ("url", "file", "previous_release", "current_release",
                          "previous_version_id", "current_version_id"),
    "applicable_courses": ("course_code", "course_title"),
    "custom_course_zybooks": ("course_code", "course_title", "zybook_title",
                              "zybook_code", "source_release", "url"),
}
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
PLACEHOLDER = re.compile(r"^<[^<>\n]+>$")
HEADING = re.compile(r"^ {0,3}##\s+(.+?)\s*$")


def known(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and bool(value.strip()) and not PLACEHOLDER.fullmatch(value.strip())


def valid_date(value: str, month: bool) -> bool:
    pattern = r"\d{4}-\d{2}" if month else r"\d{4}-\d{2}-\d{2}"
    if not re.fullmatch(pattern, value):
        return False
    try:
        date.fromisoformat(value + "-01" if month else value)
        return True
    except ValueError:
        return False


def valid_url(value: str) -> bool:
    try:
        u = urlsplit(value)
        return (u.scheme in {"https", "http"} and bool(u.hostname)
                and u.username is None and u.password is None
                and not any(c.isspace() for c in value))
    except ValueError:
        return False


@dataclass
class Finding:
    severity: str
    path: str
    line: int
    code: str
    message: str


@dataclass
class Occurrence:
    kind: str
    locator: str
    title: str
    chapter: str | None
    line: int


@dataclass
class Inventory:
    path: str
    placement: str
    book_id: str | None = None
    title: str | None = None
    release: str | None = None
    configuration: str | None = None
    domain: str | None = None
    retrieved: str | None = None
    sha256: str = ""
    core_metadata_complete: bool = False
    toc_status: str = "uncollected"
    entries: list[Occurrence] = field(default_factory=list[Occurrence])
    guide: str | None = None


@dataclass
class Audit:
    inventories: list[Inventory] = field(default_factory=list[Inventory])
    findings: list[Finding] = field(default_factory=list[Finding])

    def add(self, severity: str, path: Path, line: int, code: str, message: str) -> None:
        self.findings.append(Finding(severity, path.as_posix(), line, code, message))

    def totals(self) -> dict[str, int]:
        counts: Counter[str] = Counter()
        counts.update({"inventory files": len(self.inventories),
                       "distinct recorded book IDs": len({x.book_id for x in self.inventories if x.book_id}),
                       "inventories with complete core metadata": sum(x.core_metadata_complete for x in self.inventories),
                       "referenced supporting guides": len({x.guide for x in self.inventories if x.guide})})
        for x in self.inventories:
            counts[f"placement: {x.placement}"] += 1
            counts[f"ToC status: {x.toc_status}"] += 1
            if not x.core_metadata_complete:
                counts["inventories with incomplete core metadata"] += 1
            for e in x.entries:
                counts[f"occurrences: {e.kind}"] += 1
        for severity in ("ERROR", "WARNING", "INFO"):
            counts[severity] = sum(f.severity == severity for f in self.findings)
        return dict(sorted(counts.items()))

    def failed(self, strict: bool = False) -> bool:
        return any(x.severity == "ERROR" or (strict and x.severity == "WARNING")
                   for x in self.findings)


def layout(path: Path) -> tuple[str, str | None, str | None]:
    parts = path.parts[1:]
    placement = "active"
    if parts and parts[0] == "todo":
        placement = "pending"
        parts = parts[1:]
    if len(parts) == 1 and placement == "pending":
        return placement, None, None  # legacy flat pending record
    if len(parts) == 2:
        return placement, parts[0], None
    if len(parts) == 4 and parts[1] == "previous-releases":
        return "historical", parts[0], parts[2]
    return "unexpected", None, None


def inspect_toc(lines: list[str], offset: int, path: Path, inv: Inventory,
                audit: Audit) -> None:
    headings = [(i, m[1].strip()) for i, s in enumerate(lines)
                if (m := HEADING.match(s))]
    hcounts = Counter(title for _, title in headings)
    for title, count in hcounts.items():
        if count > 1:
            audit.add("WARNING" if inv.placement != "pending" else "INFO", path,
                      offset + next(i for i, t in headings if t == title) + 1,
                      "duplicate-heading", f"Repeated body heading ({count} occurrences).")
    starts = [i for i, title in headings if title.casefold() == "table of contents"]
    if not starts:
        audit.add("WARNING" if inv.placement != "pending" else "INFO", path,
                  offset + 1, "missing-toc", "No Table of Contents heading found.")
        return
    start = starts[0]
    end = next((i for i, _ in headings if i > start), len(lines))
    chapter: str | None = None
    seen: set[str] = set()
    last_chapter = 0
    last_entry: tuple[int, ...] | None = None
    unparsed = 0
    for i in range(start + 1, end):
        raw = lines[i]
        line = offset + i + 1
        s = raw.strip()
        if not s or PLACEHOLDER.fullmatch(s) or re.fullmatch(r"(?:`{3,}|~{3,})\w*", s):
            continue
        parsed = parse_locator(raw)
        if parsed is None:
            unparsed += 1
            audit.add("WARNING", path, line, "unparsed-toc", "Unrecognized ToC line; not classified.")
            continue
        locator, title, kind = parsed.locator, parsed.title, parsed.kind
        if parsed.review:
            audit.add("WARNING", path, line, "locator-format", parsed.review)
        if kind == "chapter":
            chapter = locator
            if int(locator) < last_chapter:
                audit.add("WARNING", path, line, "chapter-order", f"Chapter {locator} is out of numerical order; verify publisher ordering.")
            last_chapter = int(locator)
            last_entry = None
        else:
            if chapter != locator.split(".")[0]:
                audit.add("ERROR", path, line, "orphan-entry", f"Entry {locator} has no matching preceding chapter.")
            numeric = tuple(int(n) for n in locator.split("."))
            if last_entry is not None and numeric < last_entry:
                audit.add("WARNING", path, line, "entry-order", f"Entry {locator} is out of numerical order; verify publisher ordering.")
            last_entry = numeric
        if locator in seen:
            audit.add("ERROR", path, line, "duplicate-locator", f"Repeated locator {locator}.")
        else:
            seen.add(locator)
            inv.entries.append(Occurrence(kind, locator, title, None if kind == "chapter" else chapter, line))
    if inv.entries:
        inv.toc_status = "partial" if unparsed or len(starts) > 1 else "collected"
        if inv.placement == "pending":
            audit.add("INFO", path, offset + start + 1, "pending-toc", "Pending record contains usable ToC entries.")
    else:
        audit.add("INFO" if inv.placement == "pending" else "WARNING", path,
                  offset + start + 1, "uncollected-toc", "No numbered ToC entries collected.")


def inspect(root: Path, path: Path, paths: set[Path], audit: Audit) -> Inventory:
    placement, directory_id, archive_month = layout(path)
    inv = Inventory(path.as_posix(), placement)
    if placement == "unexpected":
        audit.add("ERROR", path, 1, "layout", "Unexpected inventory path.")
    if directory_id is None and placement == "pending":
        audit.add("WARNING", path, 1, "flat-pending", "Pending inventory is not in a book directory.")
    try:
        data = safe_file(root, path).read_bytes()
        inv.sha256 = hashlib.sha256(data).hexdigest()
        lines = data.decode("utf-8-sig").splitlines()
        if not lines or lines[0].strip() != "---":
            raise ValueError("Missing opening YAML delimiter.")
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if end is None:
            raise ValueError("Missing closing YAML delimiter.")
        meta = mapping(load_yaml("\n".join(lines[1:end])))
        if meta is None:
            raise TypeError("YAML front matter must be a mapping.")
    except yaml.YAMLError as exc:
        mark = exc.problem_mark if isinstance(exc, yaml.MarkedYAMLError) else None
        problem = exc.problem if isinstance(exc, yaml.MarkedYAMLError) else "parse failure"
        audit.add("ERROR", path, mark.line + 2 if mark else 1, "yaml", "Invalid YAML: " + str(problem))
        return inv
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        audit.add("ERROR", path, 1, "read", str(exc))
        return inv

    def field_line(key: str) -> int:
        return next((i + 1 for i, s in enumerate(lines[:end]) if re.match(r"\s*" + re.escape(key) + r":", s)), 1)

    def note(severity: str, key: str, code: str, message: str) -> None:
        audit.add(severity, path, field_line(key), code, message)

    def string_fields(obj: dict[object, object], fields: tuple[str, ...], label: str,
                      optional: set[str] | None = None) -> None:
        for k in obj.keys() - set(fields):
            note("WARNING", label or str(k), "unknown-field", f"Unrecognized field in {label or 'front matter'}: {k!s}.")
        for k in fields:
            if k not in obj:
                if k not in (optional or set()):
                    note("WARNING", label or k, "missing-field", f"Missing {label + '.' if label else ''}{k}.")
            elif not isinstance(obj[k], str):
                note("ERROR", label or k, "field-type", f"{label + '.' if label else ''}{k} must be a string.")

    top = set(FIELDS) | set(NESTED)
    for k in meta.keys() - top:
        note("WARNING", str(k), "unknown-field", f"Unrecognized top-level field: {k!s}.")
    string_fields({k: v for k, v in meta.items() if k in FIELDS}, FIELDS, "")
    for k, fields in NESTED.items():
        if k not in meta:
            note("WARNING", k, "missing-field", f"Missing {k}.")
            continue
        value = meta[k]
        if k in ("applicable_courses", "custom_course_zybooks"):
            items = sequence(value)
            objects = [mapping(x) for x in items] if items is not None else None
            if objects is None or any(obj is None for obj in objects):
                note("ERROR", k, "field-type", f"{k} must be a sequence of mappings.")
                continue
            for obj in objects:
                if obj is None:
                    continue
                string_fields(obj, fields, k)
                if k == "custom_course_zybooks":
                    source_release = obj.get("source_release")
                    url = obj.get("url")
                    if known(source_release) and not valid_date(source_release, True):
                        note("ERROR", k, "date", "Invalid custom source release date.")
                    if known(url) and not valid_url(url):
                        note("ERROR", k, "url", "Invalid custom source URL.")
        else:
            obj = mapping(value)
            if obj is None:
                note("ERROR", k, "field-type", f"{k} must be a mapping.")
            else:
                string_fields(obj, fields, k, {"toc_mapping_guide"} if k == "sources" else set())
    for k in ("book_id", "title", "release", "configuration", "domain", "retrieved"):
        value = meta.get(k)
        setattr(inv, k, value if known(value) else None)
    incomplete = [k for k in ("publisher", "domain", "title", "book_id", "release", "configuration", "retrieved")
                  if not known(meta.get(k))]
    if incomplete:
        note("INFO" if placement == "pending" else "WARNING", incomplete[0], "incomplete-core", "Missing or placeholder core fields: " + ", ".join(incomplete))
    inv.core_metadata_complete = not incomplete
    if inv.book_id and not SLUG.fullmatch(inv.book_id):
        note("ERROR", "book_id", "book-id", "Book ID must be a lowercase catalog slug.")
    if directory_id and inv.book_id and directory_id != inv.book_id:
        note("ERROR", "book_id", "book-id-path", "Book ID differs from its directory name.")
    if not inv.book_id:
        note("WARNING" if placement == "pending" else "ERROR", "book_id", "missing-id", "Book identity is unavailable.")
    for k, month in (("release", True), ("retrieved", False)):
        value = meta.get(k)
        if known(value) and not valid_date(value, month):
            note("ERROR", k, "date", f"Invalid {k} date.")
            inv.core_metadata_complete = False
    if inv.release and inv.retrieved and valid_date(inv.release, True) and valid_date(inv.retrieved, False) and inv.release > inv.retrieved[:7]:
        note("WARNING", "release", "chronology", "Release month follows retrieval month; verify source.")
    if archive_month:
        if not valid_date(archive_month, True):
            note("ERROR", "release", "archive-date", "Historical directory must use a valid YYYY-MM.")
        elif inv.release and inv.release != archive_month:
            note("ERROR", "release", "archive-release", "Historical directory month differs from recorded release.")
    src: dict[object, object] = mapping(meta.get("sources")) or {}
    guide: dict[object, object] = mapping(meta.get("toc_mapping_guide")) or {}
    for k, value in src.items():
        if known(value) and not valid_url(value):
            note("ERROR", "sources", "url", f"Invalid source URL in {k}.")
    if not known(src.get("catalog")):
        note("WARNING", "sources", "catalog", "Catalog source URL is not recorded.")
    guide_url = guide.get("url")
    if known(guide_url) and not valid_url(guide_url):
        note("ERROR", "toc_mapping_guide", "url", "Invalid guide URL.")
    if known(src.get("toc_mapping_guide")) and known(guide_url) and src["toc_mapping_guide"] != guide_url:
        note("WARNING", "toc_mapping_guide", "guide-conflict", "Duplicate guide URL fields disagree.")
    for k in ("previous_release", "current_release"):
        value = guide.get(k)
        if known(value) and not valid_date(value, True):
            note("ERROR", "toc_mapping_guide", "date", f"Invalid guide {k} date.")
    previous_release = guide.get("previous_release")
    current_release = guide.get("current_release")
    if known(previous_release) and known(current_release) and previous_release >= current_release:
        note("WARNING", "toc_mapping_guide", "guide-chronology", "Guide release chronology requires review.")
    if inv.release and known(current_release) and inv.release != current_release:
        note("WARNING", "toc_mapping_guide", "guide-release", "Guide destination month differs from inventory release.")
    filename = guide.get("file")
    if known(filename):
        rel = PurePosixPath(filename)
        if rel.is_absolute() or PureWindowsPath(filename).drive or ".." in rel.parts or "\\" in filename:
            note("ERROR", "toc_mapping_guide", "guide-path", "Guide reference must be a portable path within its release directory.")
        else:
            local = path.parent / Path(filename)
            try:
                if local not in paths:
                    raise ValueError("Referenced guide is not tracked.")
                source = safe_file(root, local)
                if source.suffix.lower() == ".csv":
                    with source.open(encoding="utf-8-sig", newline="") as stream:
                        rows = list(csv.reader(stream, strict=True))
                    if not rows or not any(any(cell.strip() for cell in row) for row in rows):
                        raise ValueError("CSV guide is empty.")
                inv.guide = local.as_posix()
            except (OSError, UnicodeError, ValueError, csv.Error) as exc:
                note("ERROR", "toc_mapping_guide", "guide-file", str(exc))
    elif known(guide.get("url")) or known(src.get("toc_mapping_guide")):
        note("WARNING", "toc_mapping_guide", "missing-guide", "Guide URL recorded but no local file reference.")
    inspect_toc(lines[end + 1:], end + 1, path, inv, audit)
    return inv


def audit_repository(root: Path) -> Audit:
    audit = Audit()
    paths = set(tracked_files(root))
    identity: dict[tuple[str, str, str], str] = {}
    for path in sorted(paths):
        if not path.parts or path.parts[0] != "zybooks" or path.suffix.lower() != ".md":
            continue
        inv = inspect(root, path, paths, audit)
        audit.inventories.append(inv)
        if inv.book_id and inv.release and inv.configuration and valid_date(inv.release, True):
            key = (inv.book_id, inv.release, inv.configuration)
            if key in identity:
                audit.add("ERROR", path, 1, "duplicate-identity", f"Inventory identity also recorded in {identity[key]}.")
            else:
                identity[key] = inv.path
    active_releases = {(i.book_id, i.configuration): i.release for i in audit.inventories
                       if i.placement == "active" and i.book_id and i.configuration
                       and i.release and valid_date(i.release, True)}
    for i in audit.inventories:
        current = active_releases.get((i.book_id, i.configuration)) if i.book_id and i.configuration else None
        if (i.placement == "historical" and current and i.release
                and valid_date(i.release, True) and i.release >= current):
            audit.add("WARNING", Path(i.path), 1, "archive-chronology",
                      "Archived release is not earlier than the active release for this configuration.")
    if not audit.inventories:
        audit.add("ERROR", Path("zybooks"), 1, "empty-inventory", "No tracked Markdown inventories found.")
    return audit


def summary(audit: Audit) -> str:
    lines = ["# zyBooks inventory audit", "", "Counts are collected occurrences, not unique cross-release content or verified curriculum coverage.", "", "| Metric | Count |", "| --- | ---: |"]
    lines.extend(f"| {key} | {value} |" for key, value in audit.totals().items())
    lines += ["", "## Findings", ""]
    lines.extend(f"- {x.severity} `{x.path}:{x.line}` ({x.code}): {x.message}" for x in audit.findings)
    return "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--strict", action="store_true", help="Treat warnings as failures.")
    p.add_argument("--report", type=Path, help="Write Markdown audit report outside source inventory.")
    p.add_argument("--json", type=Path, help="Write machine-readable audit findings (no ToC text).")
    args = p.parse_args()
    try:
        audit = audit_repository(args.root.resolve())
        report = summary(audit)
        print(report)
        for dest, content in ((args.report, report), (args.json, json.dumps({"counts": audit.totals(), "findings": [asdict(x) for x in audit.findings]}, indent=2) + "\n")):
            if dest:
                dest = report_path(args.root, dest)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8", newline="\n")
        return int(audit.failed(args.strict))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        print(f"Inventory audit failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
