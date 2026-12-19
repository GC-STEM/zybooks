"""Validate repository configuration, paths and workflow safety policy."""
from __future__ import annotations

import argparse
import json
import re
import tomllib
from pathlib import Path
from typing import Any

import yaml
from common import ROOT, load_yaml, safe_file, tracked_files


def unique_json(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key}")
        result[key] = value
    return result


def workflow_errors(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["workflow must be a mapping"]
    events = data.get("on", data.get(True))  # YAML 1.1 parses 'on' as true
    if isinstance(events, str):
        events = [events]
    if isinstance(events, (dict, list)) and "pull_request_target" in events:
        errors.append("pull_request_target is prohibited")
    if data.get("permissions") != {"contents": "read"}:
        errors.append("workflow must declare contents: read only")
    jobs = data.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        return errors + ["workflow must contain jobs"]
    for name, job in jobs.items():
        if not isinstance(job, dict):
            errors.append(f"{name}: job must be a mapping")
            continue
        if job.get("permissions", {"contents": "read"}) != {"contents": "read"}:
            errors.append(f"{name}: job permissions must be contents: read only")
        if not isinstance(job.get("timeout-minutes"), int) or job["timeout-minutes"] <= 0:
            errors.append(f"{name}: missing positive timeout-minutes")
        if "uses" in job:
            errors.append(f"{name}: reusable jobs require separate policy review")
        for step in job.get("steps", []):
            if not isinstance(step, dict) or "uses" not in step:
                continue
            uses = step["uses"]
            if not isinstance(uses, str) or not re.fullmatch(r"[^@\s]+@[0-9a-fA-F]{40}", uses):
                errors.append(f"{name}: action must be pinned to full commit SHA")
            if isinstance(uses, str) and uses.startswith("actions/checkout@"):
                if step.get("with", {}).get("persist-credentials") not in (False, "false"):
                    errors.append(f"{name}: checkout must disable persisted credentials")
    return errors


def check(root: Path) -> list[str]:
    errors: list[str] = []
    paths = set(tracked_files(root))
    try:
        policy = json.loads(safe_file(root, Path(".github/ci/repository-policy.json")).read_text(encoding="utf-8"), object_pairs_hook=unique_json)
        for name in policy["required_files"]:
            if Path(name) not in paths:
                errors.append(f"Missing tracked required file: {name}")
    except (ValueError, OSError, KeyError) as exc:
        errors.append(f"Invalid repository policy: {exc}")
    for path in sorted(paths):
        if path.parts[0] == "books":
            errors.append(f"Obsolete inventory root: {path.as_posix()}")
        # Publisher-supplied material is checked by the inventory validator.
        if path.parts[0] == "zybooks":
            continue
        try:
            source = safe_file(root, path)
            suffix = path.suffix.lower()
            if suffix == ".json":
                json.loads(source.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_json)
            elif suffix == ".toml":
                tomllib.loads(source.read_text(encoding="utf-8-sig"))
            elif suffix in {".yaml", ".yml"}:
                data = load_yaml(source.read_text(encoding="utf-8-sig"))
                if path.parts[:2] == (".github", "workflows"):
                    errors.extend(f"{path.as_posix()}: {e}" for e in workflow_errors(data))
            elif suffix == ".md" and path.parts[:2] == (".github", "prompts"):
                lines = source.read_text(encoding="utf-8-sig").splitlines()
                if lines and lines[0] == "---":
                    end = lines.index("---", 1)
                    data = load_yaml("\n".join(lines[1:end]))
                    if not isinstance(data, dict):
                        raise ValueError("Prompt front matter must be a mapping")
            if path == Path("README.md") or path.parts[0] in {"docs", "scripts"}:
                if suffix in {".md", ".py"}:
                    for i, line in enumerate(source.read_text(encoding="utf-8-sig").splitlines(), 1):
                        if re.search(r"(?<![\w.-])books/", line):
                            errors.append(f"{path.as_posix()}:{i}: obsolete books/ path; review")
        except (OSError, ValueError, yaml.YAMLError, UnicodeError) as exc:
            errors.append(f"{path.as_posix()}: {exc}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    errors = check(parser.parse_args().root.resolve())
    for error in errors:
        print(f"ERROR: {error}")
    print(f"Repository validation: {len(errors)} error(s).")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
