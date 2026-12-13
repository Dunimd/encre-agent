#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

"""Diff / file & directory comparison tool.

Produces unified diffs between files or directories, with optional
statistics and patch views to help the model review changes.

Supports four comparison actions:

* ``text``: Diff two text strings directly.
* ``file``: Diff two files on disk (auto-detects binary vs. text).
* ``directory``: Diff two directory trees, reporting files that are
  only-in-left, only-in-right, differing, or identical.
* ``statistics``: Return change counts and similarity ratio without
  producing the full diff output.

Text and file comparisons support four output formats:

* ``unified``: Standard unified diff format (default).
* ``context``: Context diff format.
* ``json``: Structured JSON with per-change details.
* ``html``: HTML table view of the diff.

Binary files are compared using SHA-256 hash equality rather than
line-based diffing, since binary data has no meaningful line structure.

Diff computation is owned by Encre Agent Core: ``native.diff_ops`` returns the
line operations of one comparison (``equal`` / ``delete`` / ``insert`` /
``replace`` over half-open ranges) and ``native.unified_diff`` renders standard
``---`` / ``+++`` / ``@@`` patch text.  This module only formats those ranges
into the requested presentation (context / JSON / HTML) and computes the
change statistics -- no Python code implements a line-alignment algorithm.
"""

import json
import os
from html import escape as _html_escape
from pathlib import Path
from typing import Any

from encre.pluginapi import native_glob as _native
from encre.pluginapi.tools import build_tool


async def _diff_execute(**kwargs: Any) -> str:
    """Execute the diff comparison and return the result.

    This is the internal executor function bound to the ``diff``
    tool's ``execute`` field. It dispatches to the appropriate
    comparison mode based on the ``action`` parameter.

    Args:
        **kwargs: Arbitrary keyword arguments passed through by the
            tool dispatcher. Recognised keys:

            * ``action`` (str): One of ``"text"``, ``"file"``,
              ``"directory"``, or ``"statistics"``.
            * ``text1`` / ``text2`` (str): Text content for text
              comparisons.
            * ``file1`` / ``file2`` (str): File or directory paths
              for file/directory comparisons.
            * ``context_lines`` (int): Context lines around changes
              (default 3).
            * ``ignore_case`` (bool): Case-insensitive comparison.
            * ``ignore_whitespace`` (bool): Ignore whitespace
              differences.
            * ``output_format`` (str): One of ``"unified"``,
              ``"context"``, ``"json"``, or ``"html"``.

    Returns:
        A string containing the diff output in the requested format,
        or an error message if validation fails.
    """
    action = kwargs.get("action", "")
    text1 = kwargs.get("text1", "")
    text2 = kwargs.get("text2", "")
    file1 = kwargs.get("file1", "")
    file2 = kwargs.get("file2", "")
    context_lines = kwargs.get("context_lines", 3)
    ignore_case = kwargs.get("ignore_case", False)
    ignore_whitespace = kwargs.get("ignore_whitespace", False)
    output_format = kwargs.get("output_format", "unified")
    try:
        context_lines = 3 if context_lines in (None, "") else int(context_lines)
    except (TypeError, ValueError):
        return f"Invalid context_lines: {context_lines!r}"
    if context_lines < 0:
        context_lines = 0

    if action == "text":
        if not text1 or not text2:
            return "Missing required fields: text1 and text2"
        return _format_diff(
            text1,
            text2,
            "text1",
            "text2",
            context_lines,
            output_format,
            ignore_whitespace,
            ignore_case,
        )

    elif action == "file":
        if not file1 or not file2:
            return "Missing required fields: file1 and file2"
        if not os.path.exists(file1):
            return f"File not found: {file1}"
        if not os.path.exists(file2):
            return f"File not found: {file2}"

        try:
            content1 = Path(file1).read_text(encoding="utf-8")
            content2 = Path(file2).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            # Binary files cannot be diffed line-by-line; fall back to
            # SHA-256 hash comparison.
            return _binary_diff(file1, file2)
        except OSError as e:
            return f"File error: {e}"

        return _format_diff(
            content1,
            content2,
            os.path.basename(file1),
            os.path.basename(file2),
            context_lines,
            output_format,
            ignore_whitespace,
            ignore_case,
        )

    elif action == "directory":
        if not file1 or not file2:
            return "Missing required fields: file1 and file2 (directory paths)"
        if not os.path.isdir(file1):
            return f"Directory not found: {file1}"
        if not os.path.isdir(file2):
            return f"Directory not found: {file2}"

        return _dir_diff(file1, file2)

    elif action == "statistics":
        if not text1 and not file1:
            return "Missing required field: text1 or file1"
        if not text2 and not file2:
            return "Missing required field: text2 or file2"

        # Resolve the source of the two texts: use file content if
        # both file paths are provided, otherwise fall back to text
        # inputs.
        try:
            if file1 and file2:
                t1 = Path(file1).read_text(encoding="utf-8")
                t2 = Path(file2).read_text(encoding="utf-8")
            else:
                t1, t2 = text1, text2
        except OSError as e:
            return f"File error: {e}"

        return _statistics(t1, t2, file1 or "text1", file2 or "text2", ignore_case)

    return f"Unknown action: {action}. Supported: text, file, directory, statistics"


def _normalise(text: str, ignore_case: bool, ignore_whitespace: bool) -> str:
    """Apply the case / whitespace normalisation requested by the caller."""
    if ignore_case:
        text = text.lower()
    if ignore_whitespace:
        text = "\n".join(line.strip() for line in text.splitlines())
    return text


def _format_diff(
    text1: str,
    text2: str,
    name1: str,
    name2: str,
    context: int,
    output_format: str,
    ignore_whitespace: bool,
    ignore_case: bool = False,
) -> str:
    """Format the diff between two texts in the requested output format.

    Unified output is rendered by the kernel; the other formats are
    presentations of the same kernel line operations.

    Args:
        text1: Original text.
        text2: Updated text.
        name1: Display name for the first input (used in diff headers).
        name2: Display name for the second input.
        context: Number of context lines to include around each change.
        output_format: One of ``"unified"``, ``"context"``, ``"json"``,
            or ``"html"``.
        ignore_whitespace: When true, strip whitespace before diffing.
        ignore_case: When true, lowercase both inputs before diffing.

    Returns:
        The formatted diff output string, or an error message if the
        format is unsupported.
    """
    text1 = _normalise(text1, ignore_case, ignore_whitespace)
    text2 = _normalise(text2, ignore_case, ignore_whitespace)

    if output_format == "unified":
        return _native.unified_diff(text1, text2, name1, name2, context) or "Files are identical"

    ops = _native.diff_ops(text1, text2)
    if not any(op[0] != "equal" for op in ops):
        return "Files are identical"

    lines1 = text1.splitlines()
    lines2 = text2.splitlines()

    if output_format == "context":
        return _render_context(lines1, lines2, ops, name1, name2, context)
    if output_format == "json":
        return _render_json(lines1, lines2, ops, name1, name2)
    if output_format == "html":
        return _render_html(lines1, lines2, ops, name1, name2)

    return f"Unsupported output format: {output_format}"


def _render_context(
    lines1: list[str],
    lines2: list[str],
    ops: list[tuple],
    name1: str,
    name2: str,
    context: int,
) -> str:
    """Render the kernel ops as a classic context diff.

    Every run of adjacent non-equal ops becomes one ``***************`` hunk
    whose two halves (``***`` old / ``---`` new) carry ``context`` unchanged
    lines taken from the neighbouring equal runs.
    """
    out = [f"*** {name1}", f"--- {name2}"]
    total = len(ops)
    idx = 0
    while idx < total:
        if ops[idx][0] == "equal":
            idx += 1
            continue
        start = idx
        while idx < total and ops[idx][0] != "equal":
            idx += 1
        group = ops[start:idx]
        lead = ops[start - 1] if start > 0 else None
        trail = ops[idx] if idx < total else None

        old_from = max(lead[1], group[0][1] - context) if lead else group[0][1]
        old_to = min(trail[2], group[-1][2] + context) if trail else group[-1][2]
        new_from = max(lead[3], group[0][3] - context) if lead else group[0][3]
        new_to = min(trail[4], group[-1][4] + context) if trail else group[-1][4]

        out.append("***************")
        out.append(f"*** {old_from + 1},{old_to} ****")
        for line in lines1[old_from : group[0][1]]:
            out.append(f"  {line}")
        for _tag, a1, a2, _b1, _b2 in group:
            for line in lines1[a1:a2]:
                out.append(f"- {line}")
        for line in lines1[group[-1][2] : old_to]:
            out.append(f"  {line}")

        out.append(f"--- {new_from + 1},{new_to} ----")
        for line in lines2[new_from : group[0][3]]:
            out.append(f"  {line}")
        for _tag, _a1, _a2, b1, b2 in group:
            for line in lines2[b1:b2]:
                out.append(f"+ {line}")
        for line in lines2[group[-1][4] : new_to]:
            out.append(f"  {line}")
    return "\n".join(out)


def _render_json(
    lines1: list[str],
    lines2: list[str],
    ops: list[tuple],
    name1: str,
    name2: str,
) -> str:
    """Render the kernel ops as a structured JSON change list."""
    changes: list[dict[str, Any]] = []
    for tag, a1, a2, b1, b2 in ops:
        if tag == "equal":
            continue
        change: dict[str, Any] = {"type": tag}
        if tag in ("delete", "replace"):
            change["original"] = {
                "start_line": a1 + 1,
                "end_line": a2,
                "content": "\n".join(lines1[a1:a2]),
            }
        if tag in ("insert", "replace"):
            change["modified"] = {
                "start_line": b1 + 1,
                "end_line": b2,
                "content": "\n".join(lines2[b1:b2]),
            }
        changes.append(change)
    return json.dumps(
        {
            "file1": name1,
            "file2": name2,
            "changes": changes,
            "total_changes": len(changes),
        },
        ensure_ascii=False,
        indent=2,
    )


def _render_html(
    lines1: list[str],
    lines2: list[str],
    ops: list[tuple],
    name1: str,
    name2: str,
) -> str:
    """Render the kernel ops as a side-by-side HTML table."""
    rows = [
        f"<tr><th>{_html_escape(name1)}</th><th>{_html_escape(name2)}</th></tr>"
    ]
    for tag, a1, a2, b1, b2 in ops:
        if tag == "equal":
            for line in lines1[a1:a2]:
                cell = _html_escape(line)
                rows.append(f'<tr><td class="diff-ctx">{cell}</td>'
                            f'<td class="diff-ctx">{cell}</td></tr>')
            continue
        old_lines = lines1[a1:a2]
        new_lines = lines2[b1:b2]
        for i in range(max(len(old_lines), len(new_lines))):
            has_old = i < len(old_lines)
            has_new = i < len(new_lines)
            left = _html_escape(old_lines[i]) if has_old else ""
            right = _html_escape(new_lines[i]) if has_new else ""
            cls_l = ' class="diff-del"' if has_old else ""
            cls_r = ' class="diff-add"' if has_new else ""
            rows.append(f"<tr><td{cls_l}>{left}</td><td{cls_r}>{right}</td></tr>")
    return "<html><body><table>" + "".join(rows) + "</table></body></html>"


def _statistics(
    text1: str,
    text2: str,
    name1: str,
    name2: str,
    ignore_case: bool = False,
) -> str:
    """Summarise one comparison as change counts plus a similarity ratio."""
    text1 = _normalise(text1, ignore_case, False)
    text2 = _normalise(text2, ignore_case, False)
    lines1 = text1.splitlines()
    lines2 = text2.splitlines()

    added = 0
    removed = 0
    matched = 0
    for tag, a1, a2, b1, b2 in _native.diff_ops(text1, text2):
        if tag == "insert":
            added += b2 - b1
        elif tag == "delete":
            removed += a2 - a1
        elif tag == "replace":
            removed += a2 - a1
            added += b2 - b1
        else:
            matched += a2 - a1

    total = len(lines1) + len(lines2)
    ratio = (2.0 * matched / total) if total else 1.0

    return json.dumps(
        {
            "file1": name1,
            "file2": name2,
            "lines_in_file1": len(lines1),
            "lines_in_file2": len(lines2),
            "added_lines": added,
            "removed_lines": removed,
            "changed_lines": added + removed,
            "similarity_ratio": round(ratio, 4),
            "similarity_percent": f"{ratio * 100:.1f}%",
        },
        ensure_ascii=False,
        indent=2,
    )


def _binary_diff(file1: str, file2: str) -> str:
    """Compare two binary files using SHA-256 hash equality.

    Binary files do not have a meaningful line structure, so instead of
    line-based diffing this function computes the SHA-256 hash and size
    of each file and reports whether they are identical.

    Files are read in 64 KB chunks to avoid loading large files entirely
    into memory at once.

    Args:
        file1: Path to the first file.
        file2: Path to the second file.

    Returns:
        A JSON string containing the hash comparison result, or an
        error message if a file cannot be read.
    """
    try:
        import hashlib
        h1 = hashlib.sha256()
        h2 = hashlib.sha256()
        size1 = 0
        size2 = 0

        # Stream each file in 64 KB chunks to keep memory usage flat
        # regardless of file size.
        with open(file1, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h1.update(chunk)
                size1 += len(chunk)

        with open(file2, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h2.update(chunk)
                size2 += len(chunk)

        return json.dumps({
            "file1": os.path.basename(file1),
            "file2": os.path.basename(file2),
            "type": "binary",
            "size1": size1,
            "size2": size2,
            "same_size": size1 == size2,
            "same_hash": h1.hexdigest() == h2.hexdigest(),
            "hash1": h1.hexdigest(),
            "hash2": h2.hexdigest(),
        }, ensure_ascii=False, indent=2)
    except OSError as e:
        return f"File error: {e}"


def _dir_diff(dir1: str, dir2: str) -> str:
    """Recursively compare two directory trees.

    Uses ``filecmp.dircmp`` to build a comparison tree, then walks it
    recursively to produce a JSON report of files that exist only in
    the left directory, only in the right directory, differ between
    the two, or are identical.

    The recursion is performed via a nested helper function ``_walk``
    that processes each subdirectory comparison object.

    Args:
        dir1: Path to the first directory.
        dir2: Path to the second directory.

    Returns:
        A JSON string containing the recursive directory comparison
        result.
    """
    import filecmp

    comparison = filecmp.dircmp(dir1, dir2)

    def _walk(cmp: filecmp.dircmp, path: str = "") -> dict:
        """Recursively process a dircmp object into a flat dict.

        This inner function avoids passing the current path as a
        closure variable, keeping the recursive traversal explicit.
        File paths are constructed relative to the root of the
        comparison, using forward-slash separators.

        Args:
            cmp: The ``dircmp`` object for the current directory
                level.
            path: The relative path prefix for files at this level
                (empty string for the root).

        Returns:
            A dictionary with keys ``only_in_left``,
            ``only_in_right``, ``differing_files``,
            ``identical_files``, and ``subdirs``.
        """
        result = {
            "only_in_left": [f"{path}/{f}" if path else f for f in cmp.left_only],
            "only_in_right": [f"{path}/{f}" if path else f for f in cmp.right_only],
            "differing_files": [f"{path}/{f}" if path else f for f in cmp.diff_files],
            "identical_files": [f"{path}/{f}" if path else f for f in cmp.same_files],
            "subdirs": {},
        }
        for subdir, sub_cmp in cmp.subdirs.items():
            sub_path = f"{path}/{subdir}" if path else subdir
            result["subdirs"][subdir] = _walk(sub_cmp, sub_path)
        return result

    return json.dumps(_walk(comparison), ensure_ascii=False, indent=2)


diff_tool = build_tool(
    name="diff",
    description=(
        "Compare text, files, or directories and return a structured diff. "
        "Supports unified/context/JSON/HTML output formats for text and file "
        "comparisons, SHA-256 binary diff for non-text files, directory tree "
        "diff (files only-in-left/right/differing/identical), and statistics "
        "(added/removed lines, similarity ratio). Use this instead of bash "
        "`diff` for richer structured output and for binary/directory modes. "
        "TIP: Use action='statistics' when you only need a similarity ratio "
        "and change counts, not the full diff. "
        "AVOID: Comparing huge directories with action='directory' when you "
        "only care about a few files -- scope the paths first."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["text", "file", "directory", "statistics"],
                "description": "Comparison action (required). 'text' diffs two text strings; 'file' diffs two files; 'directory' diffs two directory trees; 'statistics' returns change counts and similarity ratio.",
            },
            "text1": {"type": "string", "description": "First text content (required for action='text' or 'statistics' without file inputs)."},
            "text2": {"type": "string", "description": "Second text content (required for action='text' or 'statistics' without file inputs)."},
            "file1": {"type": "string", "description": "Path to the first file or directory (required for action='file'/'directory'; optional for 'statistics')."},
            "file2": {"type": "string", "description": "Path to the second file or directory (required for action='file'/'directory'; optional for 'statistics')."},
            "context_lines": {"type": "integer", "description": "Number of context lines to show around each change (optional, default 3)."},
            "ignore_case": {"type": "boolean", "description": "Case-insensitive comparison (optional, default false)."},
            "ignore_whitespace": {"type": "boolean", "description": "Ignore whitespace differences when diffing (optional, default false)."},
            "output_format": {
                "type": "string",
                "enum": ["unified", "context", "json", "html"],
                "description": "Output format for text/file actions (optional, default 'unified').",
            },
        },
        "required": ["action"],
    },
    execute=_diff_execute,
    intents=["general", "coding"],
    category="code_intel",
    semantic_type="read",
    cost_level="low",
    retryability="auto",
    is_concurrency_safe=lambda _: True,
    is_readonly=lambda _: True,
)
