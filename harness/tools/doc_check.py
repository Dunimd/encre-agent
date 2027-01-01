#!/usr/bin/env python
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

from __future__ import annotations

"""Documentation contract gate for per-source AGENTS pages.

Every component page that declares a ``| Size | N lines |`` row must link to
its real source file and report that file's exact line count. Stale sizes make
the agent reference lie about the tree; this gate fails closed on any mismatch,
missing source link, or malformed row. Pass ``--fix`` to rewrite stale sizes in
place before committing.
"""

import argparse
import re
import sys
from pathlib import Path

_SIZE_RE = re.compile(r"^\|\s*Size\s*\|\s*(\d+)\s+lines\s*\|$")
_LINK_RE = re.compile(r"^\|\s*Source\s*\|\s*\[[^\]]+\]\(([^)]+)\)\s*\|$")
_SKIP_NAMES = {"README.md", "_modules.md"}


def _line_count(path: Path) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text:
        return 0
    return len(text.splitlines())


def _source_link(lines: list[str]) -> tuple[int, str] | None:
    size_idx = -1
    link: str | None = None
    for idx, line in enumerate(lines):
        if size_idx < 0 and _SIZE_RE.match(line.strip()):
            size_idx = idx
        match = _LINK_RE.match(line.strip())
        if match:
            link = match.group(1)
    if size_idx < 0:
        return None
    if link is None:
        return (-1, "")
    return (size_idx, link)


def check_docs(root: Path, *, fix: bool = False) -> list[str]:
    errors: list[str] = []
    agents = root / "AGENTS"
    if not agents.is_dir():
        return [f"missing AGENTS directory: {agents}"]
    for page in sorted(agents.glob("*/*.md")):
        if page.name in _SKIP_NAMES:
            continue
        text = page.read_text(encoding="utf-8")
        lines = text.splitlines()
        found = _source_link(lines)
        if found is None:
            continue
        size_idx, link = found
        rel = page.relative_to(root)
        if not link:
            errors.append(f"{rel}: Size row present without a Source link")
            continue
        src = (page.parent / link).resolve()
        try:
            src.relative_to(root.resolve())
        except ValueError:
            errors.append(f"{rel}: Source link escapes repository: {link}")
            continue
        if not src.is_file():
            errors.append(f"{rel}: Source link target does not exist: {link}")
            continue
        actual = _line_count(src)
        declared = int(_SIZE_RE.match(lines[size_idx].strip()).group(1))  # type: ignore[union-attr]
        if declared != actual:
            if fix:
                lines[size_idx] = f"| Size | {actual} lines |"
                page.write_text(
                    "\n".join(lines) + ("\n" if text.endswith("\n") else ""),
                    encoding="utf-8",
                )
            else:
                errors.append(f"{rel}: Size {declared} != actual {actual} ({link})")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--fix", action="store_true", help="rewrite stale Size rows in place")
    args = parser.parse_args(argv)
    errors = check_docs(args.root.resolve(), fix=args.fix)
    if errors:
        for error in errors:
            print(f"[doc] {error}", file=sys.stderr)
        print(f"[doc] FAILED: {len(errors)} stale or malformed page(s)", file=sys.stderr)
        return 1
    print("[doc] OK: AGENTS source-page references are current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
