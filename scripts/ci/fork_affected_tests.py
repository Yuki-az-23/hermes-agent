#!/usr/bin/env python3
"""Print the test files a change affects, one per line, for .github/workflows/fork-ci.yml.

Affected means: a changed test file, a test naming a changed Python module by its import path, or an
i18n test when a locale file changed. ``tests/e2e`` and tests that reach a module only indirectly are left out.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]


def _git(*args: str) -> list[str]:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                            check=True, timeout=60)
    return result.stdout.splitlines()


def _module_pattern(path: str) -> str:
    parts = PurePosixPath(path).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    dotted = re.escape(".".join(parts))
    if len(parts) < 2:
        return rf"\b(?:import|from) {dotted}\b"
    return rf"\b{dotted}\b|\bfrom {re.escape('.'.join(parts[:-1]))} import [^\n]*\b{re.escape(parts[-1])}\b"


def affected(changed: list[str], tests: list[str]) -> list[str]:
    picked = set(changed) & set(tests)
    modules = [p for p in changed if p.endswith(".py") and not p.startswith("tests/")]
    if modules:
        pattern = re.compile("|".join(_module_pattern(p) for p in modules))
        picked |= {t for t in tests if pattern.search((ROOT / t).read_text(encoding="utf-8-sig"))}
    if any(p.startswith("locales/") for p in changed):
        picked |= {t for t in tests if PurePosixPath(t).name.startswith("test_i18n")}
    return sorted(picked)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--slice", default="1/1", help="K/N: every Nth file, starting at the Kth")
    args = parser.parse_args()
    index, count = (int(n) for n in args.slice.split("/"))
    # tests/e2e needs a built TUI and tmux; upstream runs it in its own job.
    tests = [p for p in _git("ls-files", "tests")
             if PurePosixPath(p).match("test_*.py") and not p.startswith("tests/e2e/")]
    for path in affected(_git("diff", "--name-only", args.base, "HEAD"), tests)[index - 1::count]:
        print(path)


if __name__ == "__main__":
    main()
