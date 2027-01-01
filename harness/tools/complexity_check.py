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
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

"""Function-complexity ratchet gate for the Encre Agent Harness (G4).

Runs Ruff's own complexity rules against ``harness/encre`` using the
thresholds configured in the root ``pyproject.toml``:

* ``C901`` (mccabe ``max-complexity = 25``)
* ``PLR0912`` (pylint ``max-branches = 25``)
* ``PLR0915`` (pylint ``max-statements = 120``)

New offenders and existing offenders whose measured complexity grows are
rejected. ``complexity_baseline.json`` freezes the existing offender set and
its measured scores; fixing or reducing one is always allowed and the baseline
can be refreshed deliberately with ``--write-baseline``.
"""

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TARGET = REPO_ROOT / "harness" / "encre"
DEFAULT_BASELINE = Path(__file__).resolve().with_name("complexity_baseline.json")
RULES = ("C901", "PLR0912", "PLR0915")
_METRIC_RE = re.compile(r"\((\d+) > \d+\)")


def _function_spans(path: Path) -> list[tuple[int, int, str]]:
    """Return ``(start, end, qualified_name)`` for every function in *path*."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError):
        return []
    spans: list[tuple[int, int, str]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = f"{prefix}.{child.name}" if prefix else child.name
                spans.append((child.lineno, child.end_lineno or child.lineno, name))
                visit(child, name)
            elif isinstance(child, ast.ClassDef):
                name = f"{prefix}.{child.name}" if prefix else child.name
                visit(child, name)
            else:
                visit(child, prefix)

    visit(tree, "")
    return spans


def _enclosing_function(spans: list[tuple[int, int, str]], row: int) -> str | None:
    matches = [span for span in spans if span[0] <= row <= span[1]]
    if not matches:
        return None
    return min(matches, key=lambda span: span[1] - span[0])[2]


def ruff_command(ruff: str | None = None) -> list[str]:
    """Return the argv prefix used to invoke Ruff."""
    if ruff:
        return [ruff]
    found = shutil.which("ruff")
    if found:
        return [found]
    return [sys.executable, "-m", "ruff"]


def collect_violations(
    target: Path = DEFAULT_TARGET,
    *,
    root: Path = REPO_ROOT,
    pyproject: Path | None = None,
    ruff: str | None = None,
) -> dict[str, dict[str, int]]:
    """Return ``{rule: {"relative/path.py:rule:symbol": metric}}``."""
    config = pyproject or (root / "pyproject.toml")
    cmd = [
        *ruff_command(ruff),
        "check",
        "--config",
        str(config),
        "--select",
        ",".join(RULES),
        "--output-format",
        "json",
        str(target),
    ]
    proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True)
    if proc.returncode not in (0, 1):
        raise RuntimeError(
            f"ruff complexity check failed (exit {proc.returncode}): {proc.stderr.strip()}"
        )
    try:
        payload = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ruff returned non-JSON output: {proc.stderr.strip()}") from exc
    out: dict[str, dict[str, int]] = {rule: {} for rule in RULES}
    root_resolved = root.resolve()
    span_cache: dict[Path, list[tuple[int, int, str]]] = {}
    for item in payload:
        code = str(item.get("code") or "")
        if code not in out:
            continue
        raw_path = Path(str(item.get("filename") or ""))
        try:
            rel = raw_path.resolve().relative_to(root_resolved).as_posix()
        except ValueError:
            rel = raw_path.as_posix()
        match = _METRIC_RE.search(str(item.get("message") or ""))
        if not match:
            raise RuntimeError(f"unexpected ruff complexity message: {item.get('message')!r}")
        metric = int(match.group(1))
        row = int((item.get("location") or {}).get("row") or 0)
        spans = span_cache.setdefault(raw_path, _function_spans(raw_path))
        symbol = _enclosing_function(spans, row) or f"line_{row}"
        key = f"{rel}:{code}:{symbol}"
        out[code][key] = max(out[code].get(key, 0), metric)
    return out


def flatten(violations: dict[str, dict[str, int]]) -> dict[str, int]:
    """Flatten nested rule buckets into one sorted key -> metric mapping."""
    flat: dict[str, int] = {}
    for rule in RULES:
        flat.update(violations.get(rule, {}))
    return dict(sorted(flat.items()))


def load_baseline(path: Path = DEFAULT_BASELINE) -> dict[str, int]:
    """Load the frozen complexity baseline, failing closed on malformed data."""
    if not path.is_file():
        raise RuntimeError(f"missing complexity baseline: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(
        isinstance(k, str) and isinstance(v, int) and v > 0 for k, v in data.items()
    ):
        raise RuntimeError(f"malformed complexity baseline: {path}")
    return data


def compare(current: dict[str, int], baseline: dict[str, int]) -> tuple[list[str], list[str]]:
    """Return ``(regressions, stale_entries)`` comparing current to baseline."""
    regressions: list[str] = []
    for key, score in sorted(current.items()):
        frozen = baseline.get(key)
        if frozen is None:
            regressions.append(f"new offender {key} (metric {score})")
        elif score > frozen:
            regressions.append(f"worsened {key} (metric {score} > baseline {frozen})")
    stale = sorted(set(baseline) - set(current))
    return regressions, stale


def write_baseline(path: Path, violations: dict[str, dict[str, int]]) -> None:
    """Persist the sorted baseline mapping."""
    path.write_text(
        json.dumps(flatten(violations), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--ruff", default=None, help="explicit ruff executable path")
    parser.add_argument(
        "--write-baseline",
        action="store_true",
        help="freeze the current violations into the baseline file",
    )
    args = parser.parse_args(argv)
    violations = collect_violations(
        args.target, root=args.root, pyproject=args.root / "pyproject.toml", ruff=args.ruff
    )
    current = flatten(violations)
    if args.write_baseline:
        write_baseline(args.baseline, violations)
        print(f"[complexity] baseline written: {len(current)} violations")
        return 0
    try:
        baseline = load_baseline(args.baseline)
    except (OSError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"[complexity] {exc}", file=sys.stderr)
        return 1
    regressions, stale = compare(current, baseline)
    if regressions:
        for item in regressions:
            print(f"[complexity] {item}", file=sys.stderr)
        print(
            f"[complexity] FAILED: {len(regressions)} new/worsened "
            f"complexity violation(s); baseline is frozen",
            file=sys.stderr,
        )
        return 1
    stale_note = f" ({len(stale)} stale baseline entries)" if stale else ""
    print(
        f"[complexity] OK: {len(current)} frozen violations, "
        f"no new or worsened offenders{stale_note}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
