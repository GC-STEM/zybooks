#!/usr/bin/env python3
"""Collect public catalog metadata and ToCs into review-only inventory drafts.

Python 3.10+ and PyYAML. No authenticated access or changes to existing records.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import itertools
import json
import re
import sys
import time
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from http.client import HTTPMessage
from pathlib import Path
from typing import IO, Protocol, TypedDict, TypeGuard, cast
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

import yaml

from toc_locators import parse_locator

ROOT = Path(__file__).resolve().parent.parent
CATALOG = "https://www.zybooks.com/catalog/"
HOSTS = {"zybooks.com", "www.zybooks.com"}
AGENT = "zyBooks-catalog-collector/1.0"
LIMIT = 10 * 1024 * 1024
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
RESERVED = {
    "con",
    "prn",
    "aux",
    "nul",
    "todo",
    "scripts",
    "zybook-template",
    "catalog",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
HEADING = re.compile(r"^ {0,3}##\s+(.+?)\s*$")
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
BLOCK = {
    "address",
    "article",
    "aside",
    "blockquote",
    "div",
    "dl",
    "dt",
    "dd",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "td",
    "th",
    "tr",
    "ul",
}
SKIP = {"script", "style", "noscript", "svg", "template"}
TOP = (
    "publisher",
    "domain",
    "title",
    "book_id",
    "configuration",
    "release",
    "intended_adoption",
    "retrieved",
)
SOURCE_FIELDS = ("catalog", "toc", "about", "toc_mapping_guide")
GUIDE_FIELDS = (
    "url",
    "file",
    "previous_release",
    "current_release",
    "previous_version_id",
    "current_version_id",
)
BODY_HEADINGS = (
    "Catalog Description",
    "Table of Contents",
    "About this material",
    "Additional Material Information",
    "Collection Notes",
)

PUBLIC_CATALOG_NOTICES = (
    (
        "Publisher release and intended adoption are unverified; "
        "catalog update is not a release date."
    ),
    (
        "Public catalog configuration is a local snapshot label; "
        "actual zyBook configuration unknown."
    ),
    (
        "Local subject domain and course/custom-book associations "
        "are not inferred."
    ),
    (
        "Public catalog may omit labs, practice problems, objectives, "
        "and other resources."
    ),
)


def clean(text: str) -> str:
    return " ".join(text.split())


def title_key(title: str) -> str:
    """Compare book-title typography only; never rewrite the recorded title."""
    punctuation = str.maketrans({
        "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    })
    return clean(unicodedata.normalize("NFC", title).translate(punctuation))


def valid_slug(slug: str) -> bool:
    return bool(SLUG.fullmatch(slug) and slug not in RESERVED)


def known(value: object) -> TypeGuard[str]:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and not re.fullmatch(r"<[^<>]+>", value.strip())
    )


def node_children() -> list[Node | str]:
    return []


@dataclass
class Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict[str, str])
    parent: Node | None = field(default=None, repr=False)
    children: list[Node | str] = field(default_factory=node_children, repr=False)

    def walk(self) -> Iterator[Node]:
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def has(self, name: str) -> bool:
        return name in self.attrs.get("class", "").split()

    def raw_text(self) -> str:
        if self.tag in SKIP:
            return ""
        if self.tag == "br":
            return "\n"
        result = "".join(
            child.raw_text()
            if isinstance(child, Node)
            else (child if self.tag == "pre" else re.sub(r"[\t\r\n]+", " ", child))
            for child in self.children
        )
        return "\n" + result + "\n" if self.tag in BLOCK else result

    def text(self) -> str:
        return clean(self.raw_text())

    def lines(self) -> list[str]:
        return [line for raw in self.raw_text().splitlines() if (line := clean(raw))]


class DOM(HTMLParser):
    """Minimal DOM for the server-rendered HTML, including hidden accordions."""

    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.stack = [self.root]
        self.feed(source)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.stack[-1].tag in {"p", "li"} and (
            tag == self.stack[-1].tag or (self.stack[-1].tag == "p" and tag in BLOCK)
        ):
            self.stack.pop()
        node = Node(tag, {k: v or "" for k, v in attrs}, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self.stack[-1].tag not in SKIP:
            self.stack[-1].children.append(data)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class Card:
    slug: str
    url: str
    title: str = ""
    description: str = ""
    issues: list[str] = field(default_factory=list[str])


def catalog_slug(url: str) -> str | None:
    try:
        parts = urlsplit(urljoin(CATALOG, url))
        port = parts.port
    except ValueError:
        return None
    m = re.fullmatch(r"/catalog/([a-z0-9][a-z0-9-]*)/?", parts.path)
    if (
        parts.scheme != "https"
        or parts.hostname not in HOSTS
        or parts.username
        or parts.password
        or port not in (None, 443)
        or not m
    ):
        return None
    return m[1] if valid_slug(m[1]) else None


def catalog_link(node: Node) -> bool:
    return node.tag == "a" and node.has("zybook-catalog-link")


def card_wrapper(node: Node) -> bool:
    return node.has("slide-entry") or node.has("zybook-catalog-card")


def catalog_nodes(root: Node) -> Iterator[Node]:
    """Walk content markup, excluding scripts, templates and other non-content nodes."""
    for child in root.children:
        if isinstance(child, Node) and child.tag not in SKIP:
            yield child
            yield from catalog_nodes(child)


def card_fields(anchor: Node, slug: str) -> tuple[dict[str, set[str]], list[str]]:
    """Collect candidates within the link or an unambiguous explicit card wrapper."""
    scope = anchor
    issues: list[str] = []
    parent = anchor.parent
    while parent is not None and not card_wrapper(parent):
        parent = parent.parent
    if parent is not None:
        # A known card wrapper may contain the title/excerpt beside the link.
        # Never enlarge the scope to an arbitrary parent or a multi-book wrapper.
        links = [
            n for n in catalog_nodes(parent)
            if n.tag == "a" and (
                catalog_link(n) or catalog_slug(n.attrs.get("href", "")) is not None
            )
        ]
        if all(catalog_slug(n.attrs.get("href", "")) == slug for n in links):
            scope = parent
        else:
            issues.append("Ambiguous catalog-card wrapper; only link-owned metadata considered.")
    if any(catalog_link(n) for n in catalog_nodes(anchor)):
        issues.append("Nested catalog-card link detected; verify card boundaries.")

    def owned(node: Node) -> Iterator[Node]:
        for child in node.children:
            if not isinstance(child, Node) or child.tag in SKIP:
                continue
            if card_wrapper(child) and any(
                catalog_link(n) for n in catalog_nodes(child)
            ):
                continue
            if catalog_link(child) and (
                scope is anchor or catalog_slug(child.attrs.get("href", "")) != slug
            ):
                # HTMLParser does not repair malformed nested anchors as a browser
                # would. A nested catalog link must not supply the outer book's text.
                continue
            yield child
            yield from owned(child)

    nodes = list(owned(scope))
    owned_ids = {id(n) for n in nodes}
    fields: dict[str, set[str]] = {"title": set(), "excerpt": set()}
    for label, css_class in (
        ("title", "slide-entry-title"), ("excerpt", "slide-entry-excerpt")
    ):
        for node in nodes:
            if not node.has(css_class):
                continue
            # Even a field in the right scope is unsafe if its text encloses an
            # excluded card/link subtree. Do not concatenate unrelated text.
            if any(
                id(n) not in owned_ids and (catalog_link(n) or card_wrapper(n))
                for n in catalog_nodes(node)
            ):
                issues.append(f"Catalog-card {label} contains another card; candidate omitted.")
                continue
            if value := node.text():
                fields[label].add(value)
    return fields, issues


def discover(source: str) -> tuple[dict[str, Card], list[str]]:
    nodes = list(catalog_nodes(DOM(source).root))
    anchors = [n for n in nodes if catalog_link(n)]
    warnings: list[str] = []
    if not anchors:
        raise ValueError(
            "No recognized catalog cards. Catalog layout may have changed."
        )
    result: dict[str, Card] = {}
    candidates: dict[str, dict[str, set[str]]] = {}
    for anchor in anchors:
        slug = catalog_slug(anchor.attrs.get("href", ""))
        if not slug:
            warnings.append("An invalid or external catalog card URL was excluded.")
            continue
        card = result.setdefault(slug, Card(slug, CATALOG + slug + "/"))
        fields, issues = card_fields(anchor, slug)
        values = candidates.setdefault(slug, {"title": set(), "excerpt": set()})
        for label, texts in fields.items():
            values[label].update(texts)
        card.issues.extend(issues)
    if not result:
        raise ValueError("No valid catalog book URLs.")

    by_excerpt: dict[str, list[str]] = {}
    for slug, card in result.items():
        values = candidates[slug]
        title_keys = {title_key(title) for title in values["title"]}
        for label, attr in (("title", "title"), ("excerpt", "description")):
            texts = values[label]
            if len(texts) == 1:
                setattr(card, attr, next(iter(texts)))
            elif label == "title" and len(title_keys) == 1:
                card.title = min(texts)
                card.issues.append(
                    "Catalog-card title typography varies: " + " | ".join(sorted(texts))
                )
            elif len(texts) > 1:
                card.issues.append(
                    f"Conflicting catalog-card {label} candidates; field not collected."
                )
        if len(title_keys) > 1 and card.description:
            card.description = ""
            card.issues.append("Catalog-card excerpt withheld because card titles conflict.")
        elif not card.title and card.description:
            card.issues.append("No catalog-card title found; verify excerpt association.")
        if card.description:
            by_excerpt.setdefault(card.description, []).append(slug)

    for slugs in by_excerpt.values():
        if len(slugs) > 1:
            # Explicitly associated identical text may be publisher reuse, not
            # a parser error. Keep the wording but flag every affected record.
            for slug in slugs:
                others = ", ".join(sorted(s for s in slugs if s != slug))
                result[slug].issues.append(
                    f"Identical catalog-card excerpt also associated with {others}; "
                    "verify publisher association before use."
                )
    for slug, card in result.items():
        card.issues = list(dict.fromkeys(card.issues))
        warnings.extend(f"{slug}: {issue}" for issue in card.issues)
    if any(n.attrs.get("rel") == "next" or n.has("facetwp-load-more") for n in nodes):
        warnings.append("Pagination/load-more detected; discovery may be incomplete.")
    warnings.append(
        "Discovery covers cards returned in this catalog HTML, "
        "not proof of an exhaustive publisher list."
    )
    return result, warnings


@dataclass(frozen=True)
class Occurrence:
    locator: str
    title: str
    kind: str


def occurrence(line: str) -> Occurrence | None:
    if parsed := parse_locator(line):
        return Occurrence(parsed.locator, parsed.title, parsed.kind)
    return None


def inspect_lines(lines: list[str]) -> tuple[list[Occurrence], list[str]]:
    result: list[Occurrence] = []
    issues: list[str] = []
    chapter = ""
    locators: set[str] = set()
    previous: tuple[int, ...] = ()
    previous_chapter = 0
    previous_by_parent: dict[tuple[int, ...], int] = {}
    for raw in lines:
        line = raw.strip()
        if not line or re.fullmatch(r"(?:`{3,}|~{3,})\w*", line):
            continue
        if re.fullmatch(r"<[^<>]+>", line):
            issues.append("Placeholder in ToC.")
            continue
        parsed = parse_locator(line)
        if parsed is None:
            issues.append(f"Unrecognized ToC line: {line}")
            continue
        item = Occurrence(parsed.locator, parsed.title, parsed.kind)
        if parsed.review:
            issues.append(parsed.review)
        if item.kind == "chapter":
            chapter = item.locator
        elif chapter != item.locator.split(".")[0]:
            issues.append(f"Orphan entry {item.locator}.")
        if item.locator in locators:
            issues.append(f"Duplicate locator {item.locator}.")
        locators.add(item.locator)
        numeric = tuple(int(n) for n in item.locator.split("."))
        if item.kind == "chapter":
            if numeric[0] != previous_chapter + 1:
                issues.append(
                    f"Nonconsecutive chapter locator {item.locator}; "
                    "verify displayed sequence."
                )
            previous_chapter = numeric[0]
        else:
            last = previous_by_parent.get(numeric[:-1], 0)
            if numeric[-1] > last + 1:
                issues.append(
                    f"Numbering gap before {item.locator}; verify displayed sequence."
                )
            previous_by_parent[numeric[:-1]] = numeric[-1]
        if numeric < previous:
            issues.append(f"Out-of-order locator {item.locator}.")
        previous = numeric
        result.append(item)
    if not result:
        issues.append("No numbered ToC entries.")
    chapters = {item.locator for item in result if item.kind == "chapter"}
    parents = {item.locator.split(".")[0] for item in result if item.kind != "chapter"}
    issues.extend(
        f"Chapter {empty} has no numbered entries; coverage may be incomplete."
        for empty in sorted(chapters - parents)
    )
    return result, list(dict.fromkeys(issues))


@dataclass
class Snapshot:
    slug: str
    title: str
    url: str
    retrieved: str
    description: str = ""
    description_source: str = ""
    updated: str = ""
    author_text: str = ""
    about_text: str = ""
    lines: list[str] = field(default_factory=list[str])
    entries: list[Occurrence] = field(default_factory=list[Occurrence])
    issues: list[str] = field(default_factory=list[str])
    toc_issues: list[str] = field(default_factory=list[str])
    html_sha256: str = ""
    page_description: str = ""
    page_description_source: str = ""


def heading_section(heading: Node) -> str:
    # The publisher uses an enclosing avia_textblock, with heading and paragraphs.
    parent = heading.parent
    if parent is None or not parent.has("avia_textblock"):
        return ""
    content: list[str] = []
    started = False
    for child in parent.children:
        if child is heading:
            started = True
            continue
        if not started:
            continue
        if isinstance(child, Node):
            if child.tag in {"h1", "h2", "h3", "h4"}:
                break
            content.extend(child.lines())
        elif clean(child):
            content.append(clean(child))
    return "\n".join(content)


DESCRIPTION_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
DESCRIPTION_BOUNDARIES = (
    "what is a zybook",
    "what is a zyversion",
    "what is a zylab",
    "zybooks utilize",
    "zybooks benefits",
    "zybooks benefit",
    "author",
    "key contributors",
    "contributors",
    "related books",
    "related zybooks",
    "check out these related",
)


def escape_markdown(value: str) -> str:
    """Treat publisher text as text, not Markdown or embedded HTML."""
    return re.sub(r"([\\`*_[\]<>#])", r"\\\1", value)


def markdown_inline(children: list[Node | str], url: str) -> str:
    fragments: list[str] = []
    for child in children:
        if isinstance(child, str):
            fragments.append(escape_markdown(child))
        elif child.tag in SKIP or child.tag in {"img", "ul", "ol"}:
            continue
        elif child.tag == "br":
            fragments.append(" ")
        elif child.tag == "a":
            label = clean(markdown_inline(child.children, url))
            href = child.attrs.get("href", "").strip()
            target = ""
            if href:
                try:
                    resolved = urljoin(url, href)
                    parts = urlsplit(resolved)
                    if (
                        parts.scheme in {"http", "https"}
                        and parts.hostname
                        and not parts.username
                        and not parts.password
                        and not any(char.isspace() for char in resolved)
                        and not any(char in resolved for char in "<>\\")
                    ):
                        target = resolved.replace("(", "%28").replace(")", "%29")
                except ValueError:
                    pass
            fragments.append(f"[{label}]({target})" if label and target else label)
        else:
            fragments.append(markdown_inline(child.children, url))
    return "".join(fragments)


def markdown_list(node: Node, url: str, depth: int = 0) -> list[str]:
    result: list[str] = []
    try:
        index = int(node.attrs.get("start", "1"))
    except ValueError:
        index = 1
    for child in node.children:
        if not isinstance(child, Node) or child.tag != "li":
            continue
        label = clean(markdown_inline(child.children, url))
        if node.tag == "ol":
            with contextlib.suppress(ValueError):
                index = int(child.attrs.get("value", str(index)))
            marker = f"{index}."
        else:
            marker = "-"
        if label:
            result.append("    " * depth + f"{marker} {label}")
        for nested in child.children:
            if isinstance(nested, Node) and nested.tag in {"ol", "ul"}:
                result.extend(markdown_list(nested, url, depth + 1))
        index += 1
    return result


def description_elements(node: Node) -> Iterator[Node]:
    """Yield structural blocks without processing their inline children twice."""
    for child in node.children:
        if (
            not isinstance(child, Node)
            or child.tag in SKIP
            or child.tag in {"aside", "nav", "footer", "form", "button"}
        ):
            continue
        if child.tag in DESCRIPTION_HEADINGS or child.tag in {"p", "ul", "ol"}:
            yield child
        else:
            yield from description_elements(child)


def extract_page_description(nodes: list[Node], url: str) -> tuple[str, str]:
    """Collect book-specific blocks in the catalog page's principal text column.

    Refuse uncertain layouts instead of substituting SEO or site-wide copy.
    """
    candidates: list[Node] = []
    mains = [node for node in nodes if node.tag == "main"]
    if len(mains) != 1:
        return "", "Missing or ambiguous main page content; manual review required."
    for wrapper in mains[0].walk():
        if not wrapper.has("entry-content-wrapper"):
            continue
        columns = [
            child
            for child in wrapper.children
            if isinstance(child, Node) and child.has("flex_column")
        ]
        for left, right in itertools.pairwise(columns):
            if (
                left.has("av_one_third")
                and (right.has("av_two_third") or right.has("av_three_fifth"))
                and any(n.has("avia_textblock") for n in right.walk())
            ):
                candidates.append(right)
    if len(candidates) != 1:
        return (
            "",
            "Missing or ambiguous book-page description column; review needed."
        )

    output: list[str] = []
    for block in candidates[0].walk():
        if not block.has("avia_textblock"):
            continue
        content: list[str] = []
        substantive = False
        boundary = False
        for element in description_elements(block):
            if element.tag in DESCRIPTION_HEADINGS:
                heading = element.text().casefold()
                if heading.startswith(DESCRIPTION_BOUNDARIES):
                    boundary = True
                    break
                value = clean(markdown_inline(element.children, url))
                if value:
                    level = min(6, max(4, int(element.tag[1]) + 2))
                    content.append("#" * level + " " + value)
            elif element.tag in {"ol", "ul"}:
                items = markdown_list(element, url)
                if items:
                    content.append("\n".join(items))
                    substantive = True
            else:
                value = clean(markdown_inline(element.children, url))
                if value:
                    content.append(value)
                    substantive = True
        # Omit standalone promotional headings and empty text blocks.
        if substantive:
            output.extend(content)
        if boundary:
            break
    if not output:
        return "", "No substantive book-page description found; manual review required."
    return "\n\n".join(output), ""


def extract(card: Card, source: str, retrieved: str, sha256: str) -> Snapshot:
    nodes = list(DOM(source).root.walk())
    titles = list(dict.fromkeys(n.text() for n in nodes if n.tag == "h1" and n.text()))
    if len(titles) != 1:
        raise ValueError("Cannot identify a unique page H1; no inventory generated.")
    snap = Snapshot(card.slug, titles[0], card.url, retrieved, html_sha256=sha256)
    snap.issues.extend(card.issues)
    title_conflict = bool(card.title and title_key(card.title) != title_key(snap.title))
    if title_conflict:
        snap.issues.append(
            f"Catalog card and page titles differ: {card.title!r} vs {snap.title!r}."
        )
    elif card.title and card.title != snap.title:
        snap.issues.append(
            f"Catalog card and page titles differ only typographically: {card.title!r} vs {snap.title!r}."
        )
    updates = list(
        dict.fromkeys(n.text() for n in nodes if n.has("zybook-eyebrow") and n.text())
    )
    if len(updates) == 1:
        snap.updated = updates[0]
    elif len(updates) > 1:
        snap.issues.append(
            "Conflicting publisher update labels: " + " | ".join(updates)
        )
    else:
        snap.issues.append("No explicit public update label found.")
    if card.description and title_conflict:
        snap.issues.append("Catalog-card excerpt withheld because card and page titles differ.")
    elif card.description:
        snap.description, snap.description_source = card.description, CATALOG
    else:
        snap.issues.append("No catalog-card excerpt found.")
    snap.page_description, description_issue = extract_page_description(nodes, card.url)
    if snap.page_description:
        snap.page_description_source = card.url
    if description_issue:
        snap.issues.append(description_issue)
    for label, attr in (
        ("author", "author_text"),
        ("authors", "author_text"),
        ("about this material", "about_text"),
    ):
        matches = [
            n for n in nodes if n.tag in {"h2", "h3"} and n.text().casefold() == label
        ]
        if len(matches) == 1:
            setattr(snap, attr, heading_section(matches[0]))
        elif len(matches) > 1:
            snap.issues.append(f"Multiple {label} headings; not collected.")
    headings = [
        n
        for n in nodes
        if n.tag in {"h2", "h3"} and n.text().casefold() == "table of contents"
    ]
    if len(headings) != 1:
        snap.toc_issues.append("Missing or multiple Table of Contents headings.")
    else:
        scope = headings[0].parent
        toggles: list[Node] = []
        while scope is not None and scope.tag not in {
            "main",
            "body",
            "html",
            "document",
        }:
            toggles = [n for n in scope.walk() if n.has("toggler")]
            if toggles:
                break
            scope = scope.parent
        if not toggles or scope is None:
            snap.toc_issues.append(
                "Unrecognized ToC structure; manual collection required."
            )
        else:
            id_nodes: dict[str, list[Node]] = {}
            for node in scope.walk():
                if node.attrs.get("id"):
                    id_nodes.setdefault(node.attrs["id"], []).append(node)
            panel_references = Counter(t.attrs.get("aria-controls", "") for t in toggles)
            for toggle in toggles:
                title = toggle.text()
                panel_id = toggle.attrs.get("aria-controls", "")
                panels = id_nodes.get(panel_id, [])
                parsed_title = parse_locator(title)
                if parsed_title is None or parsed_title.kind != "chapter":
                    snap.toc_issues.append(
                        f"Unnumbered or unsupported toggle: {title!r}."
                    )
                if title:
                    snap.lines.append(title)
                if panel_id and panel_references[panel_id] > 1:
                    snap.toc_issues.append(
                        f"ToC panel {panel_id!r} referenced by multiple toggles; "
                        "ambiguous panel contents omitted."
                    )
                    continue
                if len(panels) != 1 or not panels[0].has("toggle_wrap"):
                    snap.toc_issues.append(
                        f"Missing/ambiguous ToC panel for {title!r}."
                    )
                    continue
                contents = [n for n in panels[0].walk() if n.has("toggle_content")]
                if len(contents) != 1:
                    snap.toc_issues.append(
                        f"Missing/ambiguous panel contents for {title!r}."
                    )
                    continue
                lines = contents[0].lines()
                if (
                    parsed_title is not None
                    and parsed_title.kind == "chapter"
                    and lines
                    and lines[0] == title
                ):
                    # The accordion already supplies this exact chapter heading.
                    # Only omit the leading copy in its own unambiguous panel.
                    snap.issues.append(
                        f"ToC normalization: omitted redundant chapter heading {title!r} "
                        "repeated at the start of its own accordion panel."
                    )
                    lines = lines[1:]
                snap.lines.extend("   " + line for line in lines)
                snap.lines.append("")
    snap.entries, issues = inspect_lines(snap.lines)
    snap.toc_issues.extend(issues)
    snap.toc_issues = list(dict.fromkeys(snap.toc_issues))
    snap.issues.extend(PUBLIC_CATALOG_NOTICES)
    if not snap.about_text:
        snap.issues.append(
            "Authorized About this material/release history not collected."
        )
    else:
        snap.issues.append(
            "Public About this material text is not a verified platform release record."
        )
    if not snap.author_text:
        snap.issues.append(
            "No explicit visible author section collected; CMS author metadata ignored."
        )
    return snap


class UniqueLoader(yaml.SafeLoader):
    pass


class YamlConstructor(Protocol):
    def construct_object(self, node: yaml.Node, deep: bool = False) -> object: ...


def unique_mapping(loader: UniqueLoader, node: yaml.MappingNode) -> dict[str, object]:
    result: dict[str, object] = {}
    # PyYAML's stubs leave the node parameter and constructed value unspecified.
    construct = cast(YamlConstructor, loader).construct_object
    for k, v in cast(list[tuple[yaml.Node, yaml.Node]], node.value):
        key = construct(k)
        if not isinstance(key, str) or key in result:
            raise ValueError(f"Non-string or duplicate YAML key: {key!r}")
        result[key] = construct(v)
    return result


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def front_matter(source: str) -> tuple[dict[str, object], list[str]]:
    lines = source.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening YAML front matter.")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("Missing closing YAML front matter.")
    raw: object = yaml.load("\n".join(lines[1:end]), Loader=UniqueLoader)
    meta = string_key_mapping(raw)
    if meta is None:
        raise ValueError("YAML front matter must be a mapping with string keys.")
    return meta, lines[end + 1 :]


def string_key_mapping(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None
    result: dict[str, object] = {}
    for key, item in cast(dict[object, object], value).items():
        if not isinstance(key, str):
            return None
        result[key] = item
    return result


def template_fields(source: str) -> dict[str, object]:
    meta, body = front_matter(source)
    sources = string_key_mapping(meta.get("sources"))
    guide = string_key_mapping(meta.get("toc_mapping_guide"))
    if (
        set(meta)
        != set(TOP)
        | {
            "sources",
            "applicable_courses",
            "custom_course_zybooks",
            "toc_mapping_guide",
        }
        or sources is None
        or set(sources) != set(SOURCE_FIELDS)
        or guide is None
        or set(guide) != set(GUIDE_FIELDS)
        or any(re.match(r"^ {0,3}#\s+", line) for line in body)
        or [m[1] for line in body if (m := HEADING.match(line))] != list(BODY_HEADINGS)
    ):
        raise ValueError(
            "Repository template has changed; review collector compatibility."
        )
    return meta


class QuotedDumper(yaml.SafeDumper):
    pass


class YamlRepresenter(Protocol):
    def represent_scalar(
        self, tag: str, value: str, style: str | None = None
    ) -> yaml.ScalarNode: ...


def quote_string(dumper: QuotedDumper, value: str) -> yaml.ScalarNode:
    # The value parameter in PyYAML's represent_scalar stub is untyped.
    represent = cast(YamlRepresenter, dumper).represent_scalar
    return represent("tag:yaml.org,2002:str", value, '"')


QuotedDumper.add_representer(str, quote_string)


def fenced(lines: list[str]) -> str:
    text = "\n".join(lines).strip("\n")
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    mark = "`" * max(3, longest + 1)
    return f"{mark}text\n{text}\n{mark}" if text else ""


def inventory(snap: Snapshot, template: dict[str, object]) -> str:
    fields: dict[str, object] = dict.fromkeys(template, "")
    sources: dict[str, str] = dict.fromkeys(SOURCE_FIELDS, "")
    sources["catalog"] = snap.url
    sources["toc"] = snap.url if snap.lines else ""
    sources["about"] = snap.url if snap.about_text else ""
    applicable_courses: list[dict[str, str]] = []
    custom_course_zybooks: list[dict[str, str]] = []
    fields.update(
        publisher="zyBooks",
        title=snap.title,
        book_id=snap.slug,
        configuration="public-catalog",
        retrieved=snap.retrieved,
        sources=sources,
        applicable_courses=applicable_courses,
        custom_course_zybooks=custom_course_zybooks,
        toc_mapping_guide=dict.fromkeys(GUIDE_FIELDS, ""),
    )
    yaml_text = yaml.dump(
        fields, Dumper=QuotedDumper, sort_keys=False, allow_unicode=True, width=10000
    )
    notes = [
        f"Public catalog snapshot collected {snap.retrieved}.",
        f"Source HTML SHA-256: {snap.html_sha256}.",
        "Publisher update label: " + (snap.updated or "not available") + ".",
        "Catalog-card excerpt source: "
        + (snap.description_source or "not available")
        + ".",
        "Book-page description source: "
        + (snap.page_description_source or "not available")
        + ".",
        (
            "Markup and layout whitespace normalized; wording, ordering "
            "and explicit locators retained."
        ),
        "No course associations or authorized source files copied into this draft.",
    ]
    notes.extend(snap.issues + snap.toc_issues)
    # Quoted strings for values, plain keys for established repository style.
    yaml_text = re.sub(r'(?m)^( *)"([a-z_]+)":', r"\1\2:", yaml_text)
    return (
        "---\n"
        + yaml_text
        + "---\n\n## Catalog Description\n\n"
        + "### Catalog-card excerpt\n\n"
        + (escape_markdown(snap.description) if snap.description else "Not collected.")
        + "\n\n### Book-page description\n\n"
        + (snap.page_description or "Not collected.")
        + "\n\n## Table of Contents\n\n"
        + fenced(snap.lines)
        + "\n\n## About this material\n\n"
        + (snap.about_text or "Not collected from the authorized platform.")
        + "\n\n## Additional Material Information\n\n"
        + (
            "### Publisher-listed author information\n\n" + snap.author_text
            if snap.author_text
            else "Not collected."
        )
        + "\n\n## Collection Notes\n\n"
        + "\n".join("- " + note for note in notes)
        + "\n"
    )


@dataclass
class Baseline:
    path: str
    placement: str
    title: str = ""
    release: str = ""
    configuration: str = ""
    entries: list[Occurrence] = field(default_factory=list[Occurrence])
    issues: list[str] = field(default_factory=list[str])
    sha256: str = ""


def read_baseline(root: Path, path: Path, placement: str, slug: str) -> Baseline:
    result = Baseline(path.relative_to(root).as_posix(), placement)
    try:
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("Unsafe baseline path.")
        data = path.read_bytes()
        result.sha256 = digest(data)
        meta, body = front_matter(data.decode("utf-8-sig"))
        if known(meta.get("book_id")) and meta["book_id"] != slug:
            raise ValueError("Metadata book ID differs from expected slug.")
        if not known(meta.get("book_id")):
            result.issues.append(
                "Baseline book identity not verified in metadata; "
                "directory/filename used."
            )
        for key in ("title", "release", "configuration"):
            value = meta.get(key)
            if known(value):
                setattr(result, key, value)
        headings = [
            (i, m[1]) for i, line in enumerate(body) if (m := HEADING.match(line))
        ]
        starts = [i for i, h in headings if h.casefold() == "table of contents"]
        if len(starts) != 1:
            result.issues.append(f"Expected one ToC heading, found {len(starts)}.")
        candidates: list[tuple[list[Occurrence], list[str]]] = []
        for begin in starts:
            end = next((i for i, _ in headings if i > begin), len(body))
            entries, issues = inspect_lines(body[begin + 1 : end])
            if entries:
                candidates.append((entries, issues))
        if len(candidates) == 1 or (
            candidates and all(c[0] == candidates[0][0] for c in candidates)
        ):
            result.entries, issues = candidates[0]
            result.issues.extend(issues)
        elif candidates:
            result.issues.append("Conflicting populated ToCs; no baseline chosen.")
        else:
            result.issues.append("No populated baseline ToC available.")
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
        result.issues.append(str(exc))
    return result


def records(root: Path) -> tuple[dict[str, list[Baseline]], list[str]]:
    result: dict[str, list[Baseline]] = {}
    warnings: list[str] = []
    base = root / "zybooks"
    if not base.is_dir() or base.is_symlink():
        raise ValueError("Expected a real zybooks inventory directory.")
    for placement, parent in (("active", base), ("pending", base / "todo")):
        if not parent.exists():
            continue
        if parent.is_symlink():
            raise ValueError("Unsafe pending directory.")
        for item in sorted(parent.iterdir()):
            if item.is_symlink():
                warnings.append(f"Skipped symlink {item.relative_to(root).as_posix()}.")
                continue
            if item.is_dir() and valid_slug(item.name):
                slug, paths = (
                    item.name,
                    sorted(
                        p
                        for p in item.iterdir()
                        if p.suffix.lower() == ".md" and p.is_file()
                    ),
                )
                result.setdefault(slug, [])
            elif (
                placement == "pending"
                and item.is_file()
                and item.suffix.lower() == ".md"
                and valid_slug(item.stem)
            ):
                slug, paths = item.stem, [item]
            else:
                continue
            for path in paths:
                result.setdefault(slug, []).append(
                    read_baseline(root, path, placement, slug)
                )
    return result, warnings


class OccurrenceRecord(TypedDict):
    locator: str
    title: str
    kind: str


class ChangeRecord(TypedDict):
    type: str
    old: OccurrenceRecord | None
    new: OccurrenceRecord | None


class ComparisonReport(TypedDict):
    path: str
    placement: str
    baseline_title: str
    baseline_release: str
    baseline_configuration: str
    baseline_sha256: str
    issues: list[str]
    changes: list[ChangeRecord]
    counts: dict[str, int]
    comparable: bool


class BookResultRequired(TypedDict):
    slug: str
    url: str
    status: str
    issues: list[str]


class BookResult(BookResultRequired, total=False):
    title: str
    updated: str
    catalog_card_excerpt: str
    catalog_card_excerpt_source: str
    page_description: str
    page_description_source: str
    retrieved: str
    draft: str
    html_sha256: str
    html_path: str
    counts: dict[str, int]
    comparisons: list[ComparisonReport]


class CollectionReport(TypedDict):
    retrieved: str
    catalog_sha256: str
    catalog_html_path: str
    discovered: int
    selected: int
    notes: list[str]
    books: list[BookResult]


def occurrence_record(item: Occurrence | None) -> OccurrenceRecord | None:
    if item is None:
        return None
    return {"locator": item.locator, "title": item.title, "kind": item.kind}


def compare(old: Baseline, new: Snapshot) -> ComparisonReport:
    report: ComparisonReport = {
        "path": old.path,
        "placement": old.placement,
        "baseline_title": old.title,
        "baseline_release": old.release,
        "baseline_configuration": old.configuration,
        "baseline_sha256": old.sha256,
        "issues": list(old.issues),
        "changes": [],
        "counts": {},
        "comparable": False,
    }
    changes = report["changes"]
    if old.title and old.title != new.title:
        qualifier = " only typographically" if title_key(old.title) == title_key(new.title) else ""
        report["issues"].append(
            f"Book title differs{qualifier}: {old.title!r} vs {new.title!r}."
        )
    if old.configuration != "public-catalog":
        report["issues"].append(
            "Configuration differs or is unverified; "
            "differences are not confirmed release changes."
        )
    report["issues"].append(
        "Catalog absence cannot establish removal from the actual book; "
        "exact title matches are not content identities."
    )
    if not old.entries or not new.entries:
        report["issues"].append(
            "No usable ToC on one or both sides; no additions/removals inferred."
        )
        return report
    if any(
        "Duplicate locator" in x or "Orphan entry" in x
        for x in old.issues + new.toc_issues
    ):
        report["issues"].append(
            "Unsafe locators; comparison omitted until manual review."
        )
        return report
    report["comparable"] = True
    left = {e.locator: e for e in old.entries}
    right = {e.locator: e for e in new.entries}

    def emit(kind: str, a: Occurrence | None, b: Occurrence | None) -> None:
        changes.append(
            {"type": kind, "old": occurrence_record(a), "new": occurrence_record(b)}
        )

    same = 0
    for loc in list(left):
        if loc in right and left[loc] == right[loc]:
            same += 1
            del left[loc], right[loc]

    # Unique exact title + type is evidence for a candidate move.
    def key(item: Occurrence) -> tuple[str, str]:
        return item.kind, item.title

    old_counts = Counter(key(e) for e in old.entries)
    new_counts = Counter(key(e) for e in new.entries)
    right_keys = {key(e): loc for loc, e in right.items() if new_counts[key(e)] == 1}
    for loc, item in list(left.items()):
        target = right_keys.get(key(item))
        if old_counts[key(item)] == 1 and target is not None and target in right:
            emit("possible_renumbering", item, right.pop(target))
            del left[loc]
    ambiguities = {key(e) for e in left.values()} & {key(e) for e in right.values()}
    if ambiguities:
        report["issues"].append(
            "Repeated titles prevent unique correspondence; "
            "unmatched occurrences need review."
        )
    for loc in list(left):
        if loc in right:
            a, b = left[loc], right[loc]
            if (
                a.kind == b.kind
                and key(a) not in ambiguities
                and key(b) not in ambiguities
            ):
                emit("possible_title_change_or_replacement", a, b)
                del left[loc], right[loc]
    for item in left.values():
        emit(
            "not_seen_in_catalog" if new.toc_issues else "possible_removal", item, None
        )
    for item in right.values():
        emit("not_seen_in_baseline" if old.issues else "possible_addition", None, item)
    report["counts"] = dict(sorted(Counter(c["type"] for c in changes).items()))
    report["counts"]["same_locator_title_type"] = same
    if new.toc_issues or old.issues:
        report["issues"].append(
            "Partial/ambiguous inventory: absence is not evidence "
            "of removal or addition."
        )
    return report


class StopCollectionError(Exception):
    """Publisher refusal or rate limit: do not continue sending requests."""


# Backward-compatible name used by the existing tests and callers.
StopCollection = StopCollectionError


class RedirectPolicy(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> Request | None:
        # Avoid redirects to login, unrelated pages, and unapproved origins.
        a, b = urlsplit(req.full_url), urlsplit(newurl)
        if (
            b.scheme != "https"
            or b.hostname not in HOSTS
            or b.username
            or b.password
            or b.port not in (None, 443)
            or a.path.rstrip("/") != b.path.rstrip("/")
        ):
            raise StopCollection("Unexpected redirect; manual review required.")
        # Every redirect is another request; honor the publisher delay.
        time.sleep(10)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass(frozen=True)
class Capture:
    data: bytes
    encoding: str
    retrieved: str

    @property
    def text(self) -> str:
        try:
            return self.data.decode(self.encoding)
        except LookupError as exc:
            raise ValueError("Unknown source HTML encoding.") from exc

    @property
    def sha256(self) -> str:
        return digest(self.data)


class CaptureMetadata(TypedDict):
    url: str
    sha256: str
    encoding: str
    retrieved: str


class CaptureManifest(TypedDict):
    format: str
    files: dict[str, CaptureMetadata]


def retain_html(folder: Path, filename: str, capture: Capture, url: str,
                manifest: CaptureManifest) -> None:
    """Retain exact response bytes, even if subsequent parsing fails."""
    with (folder / filename).open("xb") as stream:
        stream.write(capture.data)
    manifest["files"][filename] = {
        "url": url, "sha256": capture.sha256, "encoding": capture.encoding,
        "retrieved": capture.retrieved,
    }
    (folder / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )


class Fetcher:
    def __init__(self, delay: float) -> None:
        self.delay = max(10.0, delay)
        self.last: float | None = None
        self.opener = build_opener(RedirectPolicy())
        self.robots = RobotFileParser()
        url = "https://www.zybooks.com/robots.txt"
        try:
            text = self._fetch(url, html=False).text
        except (OSError, ValueError) as exc:
            raise StopCollection(f"Unable to verify robots.txt: {exc}") from exc
        if not re.search(r"(?im)^\s*user-agent\s*:", text):
            raise StopCollection(
                "robots.txt response has no recognizable user-agent directives."
            )
        self.robots.parse(text.splitlines())
        for line in text.splitlines():
            if m := re.match(
                r"\s*crawl-delay\s*:\s*(\d+(?:\.\d+)?)", line, re.IGNORECASE
            ):
                self.delay = max(self.delay, float(m[1]))

    def _fetch(self, url: str, html: bool = True) -> Capture:
        if self.last is not None:
            time.sleep(max(0, self.delay - (time.monotonic() - self.last)))
        try:
            with self.opener.open(
                Request(url, headers={"User-Agent": AGENT}), timeout=30
            ) as response:
                if html and response.headers.get_content_type() != "text/html":
                    raise ValueError("Unexpected content type.")
                data = response.read(LIMIT + 1)
                if len(data) > LIMIT:
                    raise ValueError("Response exceeds size limit.")
                return Capture(data, response.headers.get_content_charset() or "utf-8",
                               date.today().isoformat())
        except HTTPError as exc:
            if exc.code in (401, 403, 429, 503):
                raise StopCollection(
                    f"Publisher returned HTTP {exc.code}; "
                    "collection stopped without retry."
                ) from exc
            raise
        finally:
            self.last = time.monotonic()

    def get(self, url: str) -> Capture:
        if not self.robots.can_fetch(AGENT, url):
            raise StopCollection("robots.txt disallows collection; stopped.")
        return self._fetch(url)


def offline(path: Path, retrieved: str, url: str) -> Capture:
    if not path.is_file() or path.is_symlink() or path.stat().st_size > LIMIT:
        raise ValueError(f"Missing, unsafe or oversized HTML fixture: {path}")
    data = path.read_bytes()
    metadata_path = path.parent / "manifest.json"
    if not metadata_path.exists():
        return Capture(data, "utf-8-sig", retrieved)
    if (metadata_path.is_symlink() or not metadata_path.is_file()
            or metadata_path.stat().st_size > LIMIT):
        raise ValueError("Unsafe or oversized HTML capture manifest.")
    manifest = json.loads(metadata_path.read_text(encoding="utf-8"))
    try:
        if manifest["format"] != "zybooks-html-capture-v1":
            raise ValueError("Unsupported HTML capture manifest format.")
        meta = manifest["files"][path.name]
        if meta["url"] != url or meta["sha256"] != digest(data):
            raise ValueError(f"HTML source URL or hash differs from manifest: {path.name}")
        if not isinstance(meta["encoding"], str) or not isinstance(meta["retrieved"], str):
            raise TypeError(f"Invalid HTML capture metadata: {path.name}")
        recorded = date.fromisoformat(meta["retrieved"]).isoformat()
        if path.name == "catalog.html" and recorded != retrieved:
            raise ValueError("--retrieved differs from the saved catalog capture date.")
        return Capture(data, meta["encoding"], recorded)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Invalid or incomplete HTML capture manifest: {path.name}") from exc


def report_text(report: CollectionReport) -> str:
    lines = [
        "# Public zyBooks catalog collection report",
        "",
        (
            "Drafts are pending catalog observations, "
            "not confirmed releases or content changes."
        ),
        (
            "Existing source files were not modified. Historical inventories "
            "were not used as current baselines."
        ),
        "",
        f"- Retrieval date: {report['retrieved']}",
        f"- Catalog cards: {report['discovered']}; selected: {report['selected']}",
        f"- Catalog HTML SHA-256: {report['catalog_sha256']}",
        *([f"- Saved catalog HTML: {report['catalog_html_path']}"]
          if report.get("catalog_html_path") else []),
        "",
        "## Discovery and review notes",
        "",
    ]
    lines.extend("- " + x for x in report["notes"])
    lines += ["", "## Book results", ""]
    for book in report["books"]:
        lines += [f"### {book['slug']}", "", f"- Status: {book['status']}"]
        for label_name, value in (
            ("url", book["url"]),
            ("title", book.get("title")),
            ("updated", book.get("updated")),
            ("retrieved", book.get("retrieved")),
            ("draft", book.get("draft")),
            ("html_sha256", book.get("html_sha256")),
            ("html_path", book.get("html_path")),
        ):
            if value:
                lines.append(f"- {label_name}: {value}")
        if "catalog_card_excerpt" in book:
            excerpt_status = (
                "collected" if book["catalog_card_excerpt"] else "not collected"
            )
            lines.append(f"- Catalog-card excerpt: {excerpt_status}")
        if "page_description" in book:
            page_status = "collected" if book["page_description"] else "not collected"
            lines.append(f"- Book-page description: {page_status}")
        if "counts" in book:
            lines.append(
                "- Occurrences: "
                + ", ".join(f"{k}={v}" for k, v in book["counts"].items())
            )
        for issue in book.get("issues", []):
            lines.append("- Review: " + issue)
        for comparison in book.get("comparisons", []):
            lines += [
                "",
                f"Baseline: `{comparison['path']}` ({comparison['placement']}; ",
                f"release {comparison['baseline_release'] or 'unknown'}; ",
                f"configuration {comparison['baseline_configuration'] or 'unknown'})",
                "",
            ]
            for issue in comparison["issues"]:
                lines.append("- Review: " + issue)
            lines.append(
                "- Counts: " + json.dumps(comparison["counts"], ensure_ascii=False)
            )
            for change in comparison["changes"]:

                def label(e: OccurrenceRecord | None) -> str:
                    return f"{e['locator']} {e['title']}" if e else "—"

                lines.append(
                    f"- {change['type']}: {label(change['old'])} "
                    f"→ {label(change['new'])}"
                )
        lines.append("")
    return "\n".join(lines) + "\n"


class Arguments(argparse.Namespace):
    root: Path
    live: bool
    html_dir: Path | None
    retrieved: str | None
    only: list[str] | None
    delay: float
    output: Path | None
    save_html: bool


def run(args: Arguments) -> int:
    root = args.root.expanduser().resolve()
    template = template_fields(
        (root / "templates/zybook-title.md").read_text(encoding="utf-8-sig")
    )
    baseline, notes = records(root)
    out = args.output.expanduser().resolve() if args.output else None
    if out and (out.exists() or out.is_relative_to(root) or root.is_relative_to(out)):
        raise ValueError("--output must be a new directory outside the repository.")
    if args.save_html and out is None:
        raise ValueError("--save-html requires --output; preview mode writes nothing.")
    if args.html_dir:
        if args.retrieved is None:
            raise ValueError("--html-dir requires --retrieved YYYY-MM-DD")
        retrieved = date.fromisoformat(args.retrieved).isoformat()
        source = args.html_dir.expanduser().resolve()

        def get_offline(slug: str) -> Capture:
            url = CATALOG if slug == "catalog" else CATALOG + slug + "/"
            return offline(source / (slug + ".html"), retrieved, url)

        get = get_offline
        catalog = get("catalog")
    else:
        if args.retrieved:
            raise ValueError("--retrieved is only for saved HTML.")
        fetcher = Fetcher(args.delay)
        catalog = fetcher.get(CATALOG)
        retrieved = catalog.retrieved

        def get_live(slug: str) -> Capture:
            return fetcher.get(CATALOG + slug + "/")

        get = get_live
    manifest: CaptureManifest = {"format": "zybooks-html-capture-v1", "files": {}}
    html_folder = out / "html" if args.save_html and out is not None else None
    if html_folder is not None:
        # Save before discovery so even unexpected catalog layouts can be diagnosed.
        assert out is not None
        out.mkdir(parents=True, exist_ok=False)
        html_folder.mkdir()
        retain_html(html_folder, "catalog.html", catalog, CATALOG, manifest)
        notes.append("Exact public HTML captures retained under html/; "
                     "manifest.json records source URLs, hashes, encodings and capture dates.")
    cards, discovery_notes = discover(catalog.text)
    notes += discovery_notes
    selected = sorted(set(args.only or cards))
    if missing := set(selected) - cards.keys():
        raise ValueError("Not found in returned catalog: " + ", ".join(sorted(missing)))
    if args.only:
        notes.append("Filtered run; unselected titles were not fetched or compared.")
    notes.append(
        "Recorded IDs not in returned catalog (not proof of retirement): "
        + (", ".join(sorted(baseline.keys() - cards.keys())) or "none")
    )
    report: CollectionReport = {
        "retrieved": retrieved,
        "catalog_sha256": catalog.sha256,
        "catalog_html_path": "html/catalog.html" if html_folder is not None else "",
        "discovered": len(cards),
        "selected": len(selected),
        "notes": notes,
        "books": [],
    }
    if out and html_folder is None:
        out.mkdir(parents=True, exist_ok=False)
    errors = 0
    stopped = False
    for slug in selected:
        card = cards[slug]
        row: BookResult = {
            "slug": slug,
            "url": card.url,
            "issues": [],
            "status": "not_attempted",
        }
        report["books"].append(row)
        if stopped:
            row.update(
                status="not_attempted",
                issues=["Collection stopped by publisher response or robots policy."],
            )
            continue
        try:
            page = get(slug)
            row.update(html_sha256=page.sha256, retrieved=page.retrieved)
            if html_folder is not None:
                filename = slug + ".html"
                retain_html(html_folder, filename, page, card.url, manifest)
                row["html_path"] = f"html/{filename}"
            snap = extract(
                card,
                page.text,
                page.retrieved,
                page.sha256,
            )
            relative = Path("zybooks") / "todo" / slug / f"{slug}.md"
            row.update(
                status="toc_review_required" if snap.toc_issues else "review_required",
                title=snap.title,
                updated=snap.updated,
                catalog_card_excerpt=snap.description,
                catalog_card_excerpt_source=snap.description_source,
                page_description=snap.page_description,
                page_description_source=snap.page_description_source,
                draft=relative.as_posix(),
                retrieved=snap.retrieved,
                html_sha256=page.sha256,
                counts=dict(sorted(Counter(x.kind for x in snap.entries).items())),
                issues=snap.issues + snap.toc_issues,
            )
            if slug not in baseline:
                row["issues"].append("New catalog ID, no active or pending baseline.")
            elif not baseline[slug]:
                row["issues"].append(
                    "Book folder exists but no baseline inventory found."
                )
            if len(baseline.get(slug, [])) > 1:
                row["issues"].append(
                    "Multiple existing inventories; each compared independently."
                )
            row["comparisons"] = [compare(old, snap) for old in baseline.get(slug, [])]
            if out:
                dest = out / relative
                dest.parent.mkdir(parents=True, exist_ok=False)
                (dest.parent / "previous-releases").mkdir()
                dest.write_text(
                    inventory(snap, template), encoding="utf-8", newline="\n"
                )
            if snap.toc_issues:
                errors += 1
            print(
                f"{slug}: {len(snap.entries)} numbered occurrences, "
                f"{len(row['comparisons'])} baseline(s), "
                f"{len(snap.toc_issues)} ToC issue(s)",
                flush=True,
            )
        except (OSError, ValueError, UnicodeError, StopCollection) as exc:
            row.update(status="error", issues=[str(exc)])
            errors += 1
            stopped = isinstance(exc, StopCollection)
            print(f"{slug}: {exc}", file=sys.stderr, flush=True)
    if out:
        (out / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        (out / "report.md").write_text(
            report_text(report), encoding="utf-8", newline="\n"
        )
        print(f"Review drafts and reports: {out}")
    else:
        print(report_text(report))
        print("Preview only; no files written. Provide --output to stage drafts.")
    print(f"Books processed: {len(selected)}; extraction/ToC failures: {errors}")
    return int(bool(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository checkout")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--live",
        action="store_true",
        help="Explicitly fetch public publisher pages; check authorization first",
    )
    mode.add_argument(
        "--html-dir",
        type=Path,
        help="Offline: catalog.html and <slug>.html in this folder",
    )
    parser.add_argument(
        "--retrieved", help="Actual capture date YYYY-MM-DD (required offline)"
    )
    parser.add_argument(
        "--only", nargs="+", metavar="SLUG", help="Restrict to discovered book IDs"
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=10,
        help="Live minimum seconds between requests; cannot lower below 10",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="New output directory outside checkout; default preview",
    )
    parser.add_argument(
        "--save-html", action="store_true",
        help="Retain exact public HTML and capture manifest under OUTPUT/html (requires --output)",
    )
    args = parser.parse_args(namespace=Arguments())
    if args.save_html and args.output is None:
        parser.error("--save-html requires --output")
    if args.html_dir and (
        not args.retrieved or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.retrieved)
    ):
        parser.error("--html-dir requires --retrieved YYYY-MM-DD")
    if args.delay < 10 or not args.delay < float("inf"):
        parser.error("--delay must be finite and at least 10")
    try:
        return run(args)
    except (OSError, ValueError, yaml.YAMLError, StopCollection) as exc:
        print(f"Collection failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
