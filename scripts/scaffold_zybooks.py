#!/usr/bin/env python3
"""Create local collection folders from public zyBooks catalog links.

Python 3.10+; standard library only. Dry run unless --apply is supplied.
Place this file in <repository>/scripts/. Books are created in <repository>/zybooks/.
No existing book is overwritten.
"""
import argparse
import json
import re
import shutil
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

CATALOG = "https://www.zybooks.com/catalog/"
HOSTS = {"www.zybooks.com", "zybooks.com"}
ROOT = Path(__file__).resolve().parent.parent
DESTINATION = ROOT / "zybooks"
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
            *(f"lpt{i}" for i in range(1, 10)), "scripts", "zybook-template", "todo"}


class PageParser(HTMLParser):
    """Collect hyperlinks and visible H1 text without depending on CSS classes."""
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.headings: list[str] = []
        self.heading: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)
        elif tag == "h1":
            self.heading = []

    def handle_data(self, data: str) -> None:
        if self.heading is not None:
            self.heading.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h1" and self.heading is not None:
            self.headings.append(" ".join("".join(self.heading).split()))
            self.heading = None


def parse(html: str) -> PageParser:
    page = PageParser()
    page.feed(html)
    page.close()
    return page


def book_links(html: str) -> dict[str, str]:
    """Accept only direct, same-site /catalog/<slug>/ links."""
    links: dict[str, str] = {}
    for href in parse(html).links:
        u = urlsplit(urljoin(CATALOG, href))
        m = re.fullmatch(r"/catalog/([a-z0-9][a-z0-9-]*)/?", u.path, re.IGNORECASE)
        if u.scheme != "https" or u.hostname not in HOSTS or not m or u.query:
            continue
        slug = m[1].lower()
        if slug not in RESERVED:
            links[slug] = CATALOG + slug + "/"
    return links


def fetch(url: str) -> str:
    request = Request(url, headers={"User-Agent": "zyBooks-collection-scaffold/1.0"})
    with urlopen(request, timeout=30) as response:
        final_url: str = response.geturl()
        if urlsplit(final_url).hostname not in HOSTS:
            raise ValueError("Unexpected redirect outside zybooks.com")
        content: bytes = response.read()
        charset: str = response.headers.get_content_charset() or "utf-8"
        return content.decode(charset)


def fill_template(text: str, slug: str, title: str, url: str) -> str:
    """Fill only catalog-verifiable fields; leave other placeholders intact."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise ValueError("Expected YAML front matter at beginning of template")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("Missing closing YAML front matter delimiter")
    front = "".join(lines[:end + 1])
    body = "".join(lines[end + 1:])
    for key, value in (("title", title), ("book_id", slug), ("catalog", url)):
        indent = r"[ \t]+" if key == "catalog" else ""
        pattern = rf"(?m)^({indent}{key}:[ \t]*)[^\r\n]*$"
        front, count = re.subn(pattern, lambda m, value=value: m[1] + json.dumps(value, ensure_ascii=False), front)
        if count != 1:
            raise ValueError(f"Expected exactly one {key}: field in template metadata")
    body = body.replace("<Exact zyBook title>", title)
    return front + body


def create_book(template: Path, target: Path, filename: str, text: str) -> None:
    """Reserve a new directory exclusively and clean up only our own failed copy."""
    target.mkdir(exist_ok=False)
    try:
        shutil.copytree(template, target, dirs_exist_ok=True)
        (target / "previous-releases").mkdir(exist_ok=True)
        source = target / "zybook-title.md"
        dest = target / filename
        if source != dest and dest.exists():
            raise FileExistsError(dest)
        source.write_text(text, encoding="utf-8", newline="\n")
        if source != dest:
            source.rename(dest)
    except Exception:
        shutil.rmtree(target)
        raise


class Arguments(argparse.Namespace):
    """Typed namespace matching the command-line options declared below."""

    root: Path
    catalog_url: str
    catalog_html: Path | None
    apply: bool
    only: list[str] | None


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT, help="Repository root (default: parent of scripts directory)")
    p.add_argument("--catalog-url", default=CATALOG, help="Public catalog or subject-filtered catalog URL")
    p.add_argument("--catalog-html", type=Path, help="Read a locally saved catalog HTML page instead of fetching it")
    p.add_argument("--apply", action="store_true", help="Create folders; default is preview only")
    p.add_argument("--only", nargs="+", metavar="SLUG", help="Limit to specified catalog URL slugs")
    args = Arguments()
    p.parse_args(namespace=args)
    root = args.root.expanduser().resolve()
    destination = root / DESTINATION.relative_to(ROOT)
    template = root / "templates"
    source = template / "zybook-title.md"
    if not source.is_file():
        p.error(f"Expected {source}")
    u = urlsplit(args.catalog_url)
    if u.scheme != "https" or u.hostname not in HOSTS or u.path.rstrip("/") != "/catalog":
        p.error("--catalog-url must be a public zyBooks catalog URL")
    try:
        template_text = source.read_text(encoding="utf-8-sig")
        html = args.catalog_html.read_text(encoding="utf-8-sig") if args.catalog_html else fetch(args.catalog_url)
        links = book_links(html)
        if not links:
            raise ValueError("No direct catalog item links found; the site may have changed")
        # Validate template before any filesystem writes.
        fill_template(template_text, "test", "Test", CATALOG + "test/")
    except (OSError, ValueError, URLError) as exc:
        p.error(str(exc))
    print(f"Found {len(links)} distinct catalog links in supplied page.")
    if args.only:
        requested = {s.lower() for s in args.only}
        missing = requested - links.keys()
        if missing:
            p.error("Not found in catalog: " + ", ".join(sorted(missing)))
        links = {s: links[s] for s in requested}
    print(f"Root: {root}\nDestination: {destination}\nMode: {'APPLY' if args.apply else 'DRY RUN'}")
    try:
        if destination.exists() and not destination.is_dir():
            raise NotADirectoryError(f"Destination is not a directory: {destination}")
        if args.apply:
            destination.mkdir(parents=True, exist_ok=True)
        existing: set[str] = {x.name.casefold() for x in destination.iterdir()} if destination.exists() else set()
        pending = destination / "todo"
        if pending.is_dir():
            existing.update(x.name.casefold() if x.is_dir() else x.stem.casefold()
                            for x in pending.iterdir() if x.is_dir() or x.suffix.lower() == ".md")
    except OSError as exc:
        p.error(str(exc))
    created = skipped = failures = 0
    for slug, url in sorted(links.items()):
        target = destination / slug
        if slug.casefold() in existing:
            print(f"SKIP existing: {target}")
            skipped += 1
            continue
        try:
            time.sleep(0.5)  # Sequential, modest request rate.
            headings = list(dict.fromkeys(h for h in parse(fetch(url)).headings if h))
            if len(headings) != 1:
                raise ValueError("Cannot identify a unique book page H1")
            title = headings[0]
            text = fill_template(template_text, slug, title, url)
            if args.apply:
                create_book(template, target, f"{slug}.md", text)
                existing.add(slug.casefold())
            print(f"{'CREATED' if args.apply else 'WOULD CREATE'}: {target} | {title}")
            created += 1
        except (OSError, ValueError, URLError) as exc:
            failures += 1
            print(f"ERROR {slug}: {exc}", file=sys.stderr)
    print(f"{'Created' if args.apply else 'Would create'}: {created}; skipped: {skipped}; errors: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
