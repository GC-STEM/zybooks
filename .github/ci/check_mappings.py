"""Check references in optional, provisional candidate mapping JSON records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from check_inventory import Audit, audit_repository, known
from check_repository import unique_json
from common import ROOT, mapping, safe_file, sequence, tracked_files


def validate(data: object, audit: Audit) -> list[str]:
    meta = mapping(data)
    records = sequence(meta.get("mappings")) if meta is not None else None
    if meta is None or meta.get("format") != "zybooks-candidate-mappings-v1" or records is None:
        return ["Expected zybooks-candidate-mappings-v1 with a mappings array."]
    errors: list[str] = []
    inventories = {i.path: i for i in audit.inventories}
    for n, raw in enumerate(records, 1):
        prefix = f"mapping {n}"
        record = mapping(raw)
        if record is None:
            errors.append(f"{prefix}: must be an object")
            continue
        fields = ("target_id", "curriculum_revision", "source_path", "source_sha256", "resource_type", "title", "review_status")
        if any(not known(record.get(k)) for k in fields):
            errors.append(f"{prefix}: missing required string field(s)")
            continue
        if record["review_status"] != "candidate":
            errors.append(f"{prefix}: this provisional format accepts candidates only")
        source_path = record.get("source_path")
        if not known(source_path):
            errors.append(f"{prefix}: missing required string field(s)")
            continue
        inv = inventories.get(source_path)
        if inv is None:
            errors.append(f"{prefix}: source inventory not found")
            continue
        if record["source_sha256"] != inv.sha256:
            errors.append(f"{prefix}: source fingerprint changed; recheck the mapping")
        if record["resource_type"] == "book":
            if record.get("locator") not in (None, "") or record["title"] != inv.title:
                errors.append(f"{prefix}: book title or locator mismatch")
        elif not any(e.kind == record["resource_type"] and e.locator == record.get("locator") and e.title == record["title"] for e in inv.entries):
            errors.append(f"{prefix}: resource type, exact title or locator not found")
    return errors


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--file", type=Path, default=Path("mappings/candidates.json"))
    p.add_argument("--if-present", action="store_true")
    args = p.parse_args()
    root = args.root.resolve()
    try:
        if args.file not in tracked_files(root):
            if args.if_present and not (root / args.file).exists():
                print("No tracked candidate mappings supplied; validation not applicable.")
                return 0
            raise ValueError("Mapping input must be a tracked repository-relative file.")
        audit = audit_repository(root)
        if audit.failed():
            raise ValueError("Inventory validation must pass before validating references.")
        data = json.loads(safe_file(root, args.file).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_json)
        errors = validate(data, audit)
        for error in errors:
            print(f"ERROR: {error}")
        print(f"Candidate reference validation: {len(errors)} error(s). No academic alignment evaluated.")
        return int(bool(errors))
    except (OSError, ValueError) as exc:
        print(f"Mapping validation failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
