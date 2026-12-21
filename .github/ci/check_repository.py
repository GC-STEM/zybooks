"""Validate repository configuration, paths and workflow safety policy."""
from __future__ import annotations

import argparse
import json
import re
import tomllib
from pathlib import Path

import yaml

from common import ROOT, load_yaml, mapping, safe_file, sequence, tracked_files


def unique_json(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key}")
        result[key] = value
    return result


def workflow_errors(data: object) -> list[str]:
    errors: list[str] = []
    workflow = mapping(data)
    if workflow is None:
        return ["workflow must be a mapping"]
    events = workflow.get("on", workflow.get(True))  # YAML 1.1 parses 'on' as true
    event_map = mapping(events)
    event_list = [events] if isinstance(events, str) else sequence(events)
    if "pull_request_target" in (event_map or {}) or "pull_request_target" in (event_list or []):
        errors.append("pull_request_target is prohibited")
    if workflow.get("permissions") != {"contents": "read"}:
        errors.append("workflow must declare contents: read only")
    jobs = mapping(workflow.get("jobs"))
    if not jobs:
        return errors + ["workflow must contain jobs"]
    for name, value in jobs.items():
        job = mapping(value)
        if job is None:
            errors.append(f"{name}: job must be a mapping")
            continue
        if job.get("permissions", {"contents": "read"}) != {"contents": "read"}:
            errors.append(f"{name}: job permissions must be contents: read only")
        timeout = job.get("timeout-minutes")
        if not isinstance(timeout, int) or timeout <= 0:
            errors.append(f"{name}: missing positive timeout-minutes")
        if "uses" in job:
            errors.append(f"{name}: reusable jobs require separate policy review")
        steps = sequence(job.get("steps", []))
        if steps is None:
            errors.append(f"{name}: steps must be a sequence")
            continue
        for raw_step in steps:
            step = mapping(raw_step)
            if step is None or "uses" not in step:
                continue
            uses = step["uses"]
            if not isinstance(uses, str) or not re.fullmatch(r"[^@\s]+@[0-9a-fA-F]{40}", uses):
                errors.append(f"{name}: action must be pinned to full commit SHA")
            settings = mapping(step.get("with")) or {}
            if (isinstance(uses, str) and uses.startswith("actions/checkout@")
                    and settings.get("persist-credentials") not in (False, "false")):
                errors.append(f"{name}: checkout must disable persisted credentials")
    return errors


def check(root: Path) -> list[str]:
    errors: list[str] = []
    paths = set(tracked_files(root))
    try:
        policy = mapping(json.loads(safe_file(root, Path(".github/ci/repository-policy.json")).read_text(encoding="utf-8"), object_pairs_hook=unique_json))
        required = sequence(policy.get("required_files")) if policy is not None else None
        if required is None:
            raise ValueError("required_files must be an array")
        for name in required:
            if not isinstance(name, str):
                raise TypeError("required_files entries must be strings")
            if Path(name) not in paths:
                errors.append(f"Missing tracked required file: {name}")
    except (ValueError, OSError, KeyError, TypeError) as exc:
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
            if (path == Path("README.md") or path.parts[0] in {"docs", "scripts"}) and suffix in {".md", ".py"}:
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
