"""Compare public catalog links with collected inventory IDs, without editing."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from check_inventory import audit_repository
from common import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from scaffold_zybooks import CATALOG, book_links, fetch


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--catalog-html", type=Path, help="Use a saved public catalog page offline.")
    args = p.parse_args()
    try:
        html = args.catalog_html.read_text(encoding="utf-8-sig") if args.catalog_html else fetch(CATALOG)
        catalog = set(book_links(html))
        if not catalog:
            raise ValueError("No catalog links found; verify the source/parser.")
        audit = audit_repository(args.root.resolve())
        if audit.failed():
            raise ValueError("Inventory validation errors prevent a reliable comparison.")
        local = {i.book_id for i in audit.inventories if i.book_id is not None and i.book_id}
        print(f"Public catalog links: {len(catalog)}; recorded book IDs: {len(local)}")
        print("Catalog links not represented in the collection:")
        for slug in sorted(catalog - local):
            print(f"- {slug}")
        print("Recorded IDs not linked on this catalog page (review; not proof of retirement):")
        for slug in sorted(local - catalog):
            print(f"- {slug}")
        return 0
    except (OSError, ValueError) as exc:
        print(f"Catalog audit failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
