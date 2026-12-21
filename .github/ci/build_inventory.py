"""Export a deterministic, release-specific JSON inventory from tracked sources."""
from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import TypedDict

from check_inventory import audit_repository
from common import ROOT, report_path


class InventoryExport(TypedDict):
    format: str
    source_commit: str | None
    notes: list[str]
    counts: dict[str, int]
    inventories: list[dict[str, object]]


def build(root: Path) -> InventoryExport:
    audit = audit_repository(root)
    if audit.failed():
        raise ValueError("Inventory has validation errors; run check_inventory.py first.")
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                            capture_output=True, text=True, check=False)
    return {
        "format": "zybooks-inventory-v1",
        "source_commit": result.stdout.strip() if result.returncode == 0 else None,
        "notes": ["File SHA-256 values identify exact inputs, including local edits.",
                  "Titles and locators are recorded occurrences, not cross-release IDs.",
                  "Pending and historical records are explicitly labeled.",
                  "No semantic alignment or course adoption is established."],
        "counts": audit.totals(),
        "inventories": [asdict(i) for i in audit.inventories],
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    try:
        output = report_path(root, output)
        data = build(root)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8", newline="\n")
        print(f"Exported {len(data['inventories'])} inventory records.")
        return 0
    except (OSError, ValueError) as exc:
        print(f"Inventory export failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
