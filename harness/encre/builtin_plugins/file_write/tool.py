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

__doc__ = """EA File Write Tool - mandatory builtin package."""

import re
from typing import Any

from encre.pluginapi.fs import compute_diff, read_text, write_text
from encre.pluginapi.tools import build_tool, guard_tool_path
from encre.pluginapi.ui import ui_dict

_DIFF_ADD_RE = re.compile(r"^\+(?!\+\+)", re.MULTILINE)
_DIFF_DEL_RE = re.compile(r"^-(?!--)", re.MULTILINE)


async def _file_write_execute(**kwargs: Any) -> str:
    """Write content to a file, overwriting if it exists. Returns a diff summary."""
    file_path = kwargs.get("file_path", "")
    content = kwargs.get("content", "")
    guard = guard_tool_path(file_path, tool="file_write", for_write=True)
    if not guard.allowed:
        return f"Error: {guard.reason}"
    file_path = guard.resolved

    try:
        try:
            before = read_text(file_path)
        except (FileNotFoundError, UnicodeDecodeError):
            before = ""
        write_text(file_path, content)

        # Skip expensive diff for large files.
        large_file = len(before) > 100_000 or len(content) > 100_000
        if large_file:
            before_lines = before.splitlines()
            content_lines = content.splitlines()
            line_delta = len(content_lines) - len(before_lines)
            add_count = max(line_delta, 0)
            del_count = max(-line_delta, 0)
            if line_delta == 0 and before != content:
                changed = sum(1 for o, c in zip(before_lines, content_lines, strict=False) if o != c)
                add_count = del_count = changed
            return (
                f"Successfully wrote {len(content)} characters to {file_path}\n"
                f"{add_count} insertions(+), {del_count} deletions(-)\n"
                f"(large file \u2014 diff omitted)"
            )

        diff_text = compute_diff(before, content)
        add_count = len(_DIFF_ADD_RE.findall(diff_text))
        del_count = len(_DIFF_DEL_RE.findall(diff_text))
        return (
            f"Successfully wrote {len(content)} characters to {file_path}\n"
            f"{add_count} insertions(+), {del_count} deletions(-)\n"
            f"```diff\n{diff_text}\n```"
        )
    except PermissionError:
        return f"Error: Permission denied: {file_path}"
    except Exception as e:
        return f"Error: Error writing file: {e}"


file_write_tool = build_tool(
    name="file_write",
    description=(
        "Create a file or fully overwrite an existing one with the complete content "
        "(not append). Creates parent directories and returns a unified diff with "
        "insertion/deletion counts. Prefer file_edit for small changes to existing files."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "Target file path, relative or absolute (required).",
            },
            "content": {
                "type": "string",
                "description": "Full final file content; overwrites existing content (required).",
            },
        },
        "required": ["file_path", "content"],
    },
    execute=_file_write_execute,
    ui=ui_dict(icon="pencil-line", label="Write File", body="diff", result="file").as_dict(),
    intents=["general", "coding", "data"],
    category="filesystem",
    triggers=["write file", "create file", "save file", "overwrite", "put"],
    semantic_type="write",
    cost_level="medium",
    retryability="guarded",
    safe_fallback="Check the file path and content before retrying. For small changes, prefer file_edit instead.",
    is_destructive=True,
    get_effective_path=lambda self, args: args.get("file_path") or None,  # noqa: ARG005
)
