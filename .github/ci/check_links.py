"""Check locally authored documentation links using a pinned Lychee executable."""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from common import ROOT, authored_markdown, report_path, safe_file


def command(root: Path, mode: str, output: Path, executable: str = "lychee") -> list[str]:
    paths = [str(safe_file(root, p)) for p in authored_markdown(root)]
    if not paths:
        raise ValueError("No tracked authored Markdown documents to check")
    cmd = [executable, "--config", str(root / ".github/ci/lychee.toml"),
           "--format", "markdown", "--output", str(output)]
    cmd += ["--offline"] if mode == "internal" else ["--scheme", "http", "--scheme", "https"]
    return cmd + paths


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--mode", choices=("internal", "external"), required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--executable", default="lychee")
    args = p.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    try:
        output = report_path(root, output)
        output.parent.mkdir(parents=True, exist_ok=True)
        return subprocess.run(command(root, args.mode, output, args.executable), cwd=root,
                              check=False, timeout=900).returncode
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"Link check failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
