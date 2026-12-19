"""Read tracked paths and strict YAML without changing repository sources."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate keys rather than silently losing metadata."""


def unique_mapping(loader: UniqueLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        try:
            duplicate = key in result
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(
                None, None, "unhashable YAML key", key_node.start_mark
            ) from exc
        if duplicate:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate YAML key {key!r}", key_node.start_mark
            )
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def load_yaml(text: str) -> Any:
    return yaml.load(text, Loader=UniqueLoader)


def tracked_files(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached"], cwd=root, check=True,
        capture_output=True,
    )
    paths = sorted(set(result.stdout.decode("utf-8").split("\0")) - {""})
    return [Path(p) for p in paths]


def authored_markdown(root: Path) -> list[Path]:
    return [p for p in tracked_files(root) if p.suffix.lower() == ".md"
            and (len(p.parts) == 1 or p.parts[0] in {".github", "docs"})]


def safe_file(root: Path, relative: Path) -> Path:
    """Do not read files outside the checkout or follow tracked symlinks."""
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()) or any(
        p.is_symlink() for p in [path, *path.parents] if p != root and
        p.is_relative_to(root)
    ):
        raise ValueError(f"unsafe source path: {relative.as_posix()}")
    if not path.is_file():
        raise ValueError(f"tracked file missing: {relative.as_posix()}")
    return path


def report_path(root: Path, destination: Path) -> Path:
    root, output = root.resolve(), destination.resolve()
    if output.is_relative_to(root / "zybooks"):
        raise ValueError("Generated outputs must be outside publisher inventory.")
    if output.is_relative_to(root) and output.relative_to(root) in tracked_files(root):
        raise ValueError("Generated outputs must not overwrite tracked files.")
    return output
