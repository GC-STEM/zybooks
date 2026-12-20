#!/usr/bin/env python3
"""Generate one BibTeX bibliography per active zyBook from local inventories.

Python 3.10+ and PyYAML. Dry run by default; --apply creates missing files.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path
from typing import Protocol, cast
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
PLACEHOLDER = re.compile(r"<[^<>]+>\Z")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


class UniqueLoader(yaml.SafeLoader):
    """Do not silently discard conflicting keys in source metadata."""


class YamlConstructor(Protocol):
    def construct_object(self, node: yaml.Node, deep: bool = False) -> object: ...


def unique_mapping(loader: UniqueLoader, node: yaml.MappingNode) -> dict[str, object]:
    result: dict[str, object] = {}
    # PyYAML's stubs do not fully specify the constructor's types.
    construct = cast(YamlConstructor, loader).construct_object
    for key_node, value_node in cast(list[tuple[yaml.Node, yaml.Node]], node.value):
        key = construct(key_node)
        if not isinstance(key, str):
            raise TypeError(f"non-string YAML key: {key!r}")
        if key in result:
            raise ValueError(f"duplicate YAML key: {key!r}")
        result[key] = construct(value_node)
    return result


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def known(value: object) -> str:
    """Return a recorded string, excluding empty values and placeholders."""
    if isinstance(value, str) and not PLACEHOLDER.fullmatch(value.strip()):
        return value.strip()
    return ""


def string_key_mapping(value: object) -> dict[str, object] | None:
    """Validate and narrow an untyped YAML mapping."""
    if not isinstance(value, dict):
        return None
    result: dict[str, object] = {}
    for key, item in cast(dict[object, object], value).items():
        if not isinstance(key, str):
            return None
        result[key] = item
    return result


def read_inventory(path: Path) -> tuple[dict[str, object], str]:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing YAML front matter")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("missing closing YAML delimiter")
    raw: object = yaml.load("\n".join(lines[1:end]), Loader=UniqueLoader)
    metadata = string_key_mapping(raw)
    if metadata is None:
        raise ValueError("front matter must be a mapping with string keys")
    return metadata, "\n".join(lines[end + 1:])


def about_lines(body: str) -> list[str]:
    """Locate the outer About section, retaining fenced publisher excerpts."""
    result: list[str] = []
    active = False
    fence = ""
    for line in body.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            if not fence:
                fence = marker[1]
            elif (marker[1][0] == fence[0] and len(marker[1]) >= len(fence)
                    and not marker[2].strip()):
                fence = ""
        if not fence and re.match(r"^##[ \t]+", line):
            if active:
                break
            active = line.strip().casefold() == "## about this material"
            continue
        if active:
            result.append(line)
    return result


def authors(body: str) -> list[str]:
    """Read only explicitly labeled Author/Authors in About this material.

    Support publisher text with tab-separated role labels and Markdown tables
    with continuation rows or HTML line breaks. Never promote contributors.
    """
    lines = about_lines(body)
    start = next((i for i, line in enumerate(lines) if re.fullmatch(
        r"(?:###\s+)?Authors and contributors", line.strip(), re.IGNORECASE
    )), None)
    if start is None:
        return []
    result: list[str] = []
    role = ""
    for line in lines[start + 1:]:
        line = line.strip()
        if line.startswith("### ") or line.casefold() == "current release":
            break
        if not line:
            continue
        if line.startswith("|") and line.endswith("|"):
            cells = line[1:-1].split("|", 1)
            if len(cells) != 2:
                continue
            label, value = (cell.strip() for cell in cells)
            if re.fullmatch(r"[:\- ]+", label):
                continue
        elif "\t" in line:
            label, value = line.split("\t", 1)
        elif " / " in line:
            label, value = "", line
        else:
            break
        if label:
            role = label.strip().casefold()
        if role not in {"author", "authors"}:
            continue
        for item in re.split(r"<br\s*/?>", value, flags=re.IGNORECASE):
            name = known(item.split(" / ", 1)[0])
            if name and name not in result:
                result.append(name)
    return result


def tex(value: str) -> str:
    """Escape LaTeX text characters without rewriting recorded names/titles."""
    escapes = {
        "\\": r"\textbackslash{}", "{": r"\textbraceleft{}", "}": r"\textbraceright{}",
        "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
        "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    }
    return "".join(escapes.get(char, char) for char in " ".join(value.split()))


def make_entry(path: Path, book_id: str) -> tuple[str, str, list[str]]:
    metadata, body = read_inventory(path)
    if known(metadata.get("book_id")) != book_id or not SLUG.fullmatch(book_id):
        raise ValueError("book_id does not match the active directory")
    title = known(metadata.get("title"))
    if not title:
        raise ValueError("no recorded title")
    publisher = known(metadata.get("publisher"))
    release = known(metadata.get("release"))
    configuration = known(metadata.get("configuration"))
    config_key = re.sub(r"[^a-z0-9]+", "-", configuration.lower()).strip("-")
    release_date = None
    if release:
        if not re.fullmatch(r"\d{4}-\d{2}", release):
            raise ValueError("release must be YYYY-MM")
        release_date = date.fromisoformat(f"{release}-01")
    key = f"zybooks-{book_id}-{release or 'unknown-release'}-{config_key or 'unknown-config'}"
    warnings: list[str] = []
    fields: list[str] = []
    names = authors(body)
    if names:
        fields.append(f"  author = {{{' and '.join(tex(name) for name in names)}}}")
    else:
        warnings.append("author not explicitly recorded; review before citing")
    fields.append(f"  title = {{{{{tex(title)}}}}}")
    if publisher:
        fields.append(f"  publisher = {{{tex(publisher)}}}")
    else:
        warnings.append("publisher unknown")
    if release_date is not None:
        fields.append(f"  year = {{{release_date.year:04d}}}")
        fields.append(f"  month = {MONTHS[release_date.month - 1]}")
    else:
        warnings.append("release unknown; year and month omitted")
    sources = string_key_mapping(metadata.get("sources"))
    url = known(sources.get("catalog")) if sources is not None else ""
    if url:
        parsed = urlsplit(url)
        if (parsed.scheme not in {"https", "http"} or not parsed.hostname
                or parsed.username or parsed.password or re.search(r"[\s{}\\]", url)):
            raise ValueError("invalid catalog URL")
        fields.append(f"  url = {{{url}}}")
    if not configuration:
        warnings.append("configuration unknown")
    note = f"Release: {release or 'unknown'}; configuration: {configuration or 'unknown'}"
    fields.append(f"  note = {{{tex(note)}}}")
    comments = [f"% Source: {path.name}", *(f"% WARNING: {msg}" for msg in warnings)]
    entry = "\n".join(comments) + f"\n@book{{{key},\n" + ",\n".join(fields) + "\n}\n"
    return key, entry, warnings


def bibliography(book: Path) -> tuple[str, list[str]]:
    """One file; separate entries for distinct active releases/configurations."""
    entries: dict[str, str] = {}
    warnings: list[str] = []
    for source in sorted(book.glob("*.md")):
        if source.is_symlink():
            raise ValueError(f"symlinked source: {source.name}")
        key, entry, notes = make_entry(source, book.name)
        if key in entries:
            raise ValueError(f"ambiguous inventory identity: {key}")
        entries[key] = entry
        warnings.extend(f"{source.name}: {note}" for note in notes)
    if not entries:
        raise ValueError("no active Markdown inventory")
    header = "% Generated by scripts/generate_bibtex.py from local inventories.\n"
    return header + "\n" + "\n".join(entries.values()), warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument("--apply", action="store_true", help="create missing .bib files")
    args = parser.parse_args()
    root = args.root.resolve()
    inventory = root / "zybooks"
    if not inventory.is_dir() or inventory.is_symlink():
        parser.error(f"expected inventory directory: {inventory}")
    failed = False
    for book in sorted(inventory.iterdir()):
        if not book.is_dir() or book.name == "todo":
            continue
        try:
            if book.is_symlink():
                raise ValueError("symlinked book directory")
            content, warnings = bibliography(book)
            for warning in warnings:
                print(f"WARNING: {book.name}/{warning}", file=sys.stderr)
            destination = book / f"{book.name}.bib"
            relative = destination.relative_to(root).as_posix()
            if destination.is_symlink():
                raise ValueError("symlinked bibliography")
            if destination.exists():
                if destination.read_text(encoding="utf-8") != content:
                    raise ValueError(f"existing bibliography differs; not overwritten: {relative}")
                print(f"Unchanged: {relative}")
            elif args.apply:
                with destination.open("x", encoding="utf-8", newline="\n") as stream:
                    stream.write(content)
                print(f"Created: {relative}")
            else:
                print(f"Would create: {relative}")
        except (OSError, ValueError, TypeError, yaml.YAMLError) as exc:
            print(f"ERROR: {book.name}: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
