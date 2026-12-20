"""Parse explicit zyBooks ToC locators without repairing publisher numbering."""

from __future__ import annotations

import re
from dataclasses import dataclass

CHAPTER = re.compile(r"^(?:Chapter\s+)?(\d+)\.\s+(.+)$", re.IGNORECASE)
APPENDIX = re.compile(r"^(\d+)\s+(Appendix\b.*)$", re.IGNORECASE)
ENTRY = re.compile(r"^(\d+(?:\.\d+)+)\.?\s+(.+)$")
# Accept a compact locator only when a complete dotted number is followed
# immediately by a letter. Never infer missing chapter digits (e.g. '.1').
COMPACT_ENTRY = re.compile(r"^(\d+(?:\.\d+)+)([^\W\d_].*)$")


@dataclass(frozen=True)
class ParsedLocator:
    locator: str
    title: str
    kind: str
    review: str = ""


def parse_locator(raw: str) -> ParsedLocator | None:
    """Recognize explicit locators, preserving title text and flagging odd syntax."""
    line = raw.strip()
    chapter = CHAPTER.fullmatch(line) or APPENDIX.fullmatch(line)
    if chapter:
        locator, title = chapter.groups()
        review = (
            f"Chapter {locator} ends with possible placeholder text 'Toggle Title'; verify source."
            if title.endswith("Toggle Title") else ""
        )
        return ParsedLocator(locator, title, "chapter", review)

    entry = ENTRY.fullmatch(line)
    review = ""
    if not entry:
        entry = COMPACT_ENTRY.fullmatch(line)
        if entry:
            review = f"Compact ToC locator {entry[1]} lacks a separating space; verify source."
        elif line.startswith("\u201c"):
            # A complete explicit locator preceded by a stray opening quote
            # was observed in a collected ToC. Keep the source line intact.
            entry = ENTRY.fullmatch(line[1:])
            if entry:
                review = f"ToC locator {entry[1]} has a leading opening quote; verify source."
    if not entry:
        return None
    locator, title = entry.groups()
    if locator.count(".") > 1:
        kind = "subsection"
    elif re.match(r"LAB\*?\s*:", title, re.IGNORECASE):
        kind = "lab"
    elif re.match(r"PRACTICE\s*:", title, re.IGNORECASE):
        kind = "practice_problem"
    else:
        kind = "section"
    return ParsedLocator(locator, title, kind, review)
