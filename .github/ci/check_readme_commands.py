"""Parse explicitly labeled Bash and PowerShell examples; never execute examples."""
from __future__ import annotations

import argparse
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

from markdown_it import MarkdownIt

from common import ROOT, authored_markdown, safe_file

LANGUAGES = {"bash": "bash", "powershell": "powershell", "pwsh": "powershell", "ps1": "powershell"}
PS_PARSE = r'''
$source = [Console]::In.ReadToEnd()
$tokens = $null
$errors = $null
[void][System.Management.Automation.Language.Parser]::ParseInput($source, [ref]$tokens, [ref]$errors)
if ($errors.Count -gt 0) {
    $errors | ForEach-Object { [Console]::Error.WriteLine($_.Message) }
    exit 1
}
exit 0
'''


def examples(source: str) -> Iterator[tuple[int, str, str]]:
    for token in MarkdownIt("commonmark").parse(source):
        if token.type == "fence" and token.info.strip():
            label = token.info.strip().split()[0].lower()
            if label in LANGUAGES and token.map:
                yield token.map[0] + 1, LANGUAGES[label], token.content


def syntax_check(shell: str, source: str, executable: str | None = None) -> str | None:
    env = os.environ.copy()
    for key in ("BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS"):
        env.pop(key, None)
    cmd = ([executable or "bash", "--noprofile", "--norc", "-n"] if shell == "bash" else
           [executable or "pwsh", "-NoProfile", "-NonInteractive", "-Command", PS_PARSE])
    result = subprocess.run(cmd, input=source, encoding="utf-8", capture_output=True,
                            env=env, timeout=15, check=False)
    return None if result.returncode == 0 else (result.stderr.strip() or "parser failed")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--shell", choices=("bash", "powershell"), required=True)
    p.add_argument("--executable")
    args = p.parse_args()
    failures, count = 0, 0
    root = args.root.resolve()
    try:
        for path in authored_markdown(root):
            for line, shell, code in examples(safe_file(root, path).read_text(encoding="utf-8-sig")):
                if shell != args.shell:
                    continue
                count += 1
                error = syntax_check(shell, code, args.executable)
                if error:
                    failures += 1
                    print(f"{path.as_posix()}:{line}: {error}")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        p.exit(1, f"Command syntax check failed: {exc}\n")
    print(f"{args.shell}: checked {count} examples; {failures} failed.")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
