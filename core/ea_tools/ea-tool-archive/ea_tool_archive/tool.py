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

__doc__ = """Module: ea_tool_archive.tool

Tool assembly for the ``ea-tool-archive`` plugin.

This module is intentionally thin: it declares the ``archive`` tool's
schema and UI metadata, validates the common ``archive_path`` argument,
and forwards every call to the per-action modules in
:mod:`ea_tool_archive.actions`. All blocking behaviour lives there --
``create`` / ``extract`` / ``list`` / ``info`` each in its own module.

Supported formats:

- ``zip`` -- Python ``zipfile`` (deflate compression).
- ``tar`` -- uncompressed tar stream (Python ``tarfile``).
- ``gz`` / ``bz2`` / ``xz`` -- gzip / bzip2 / xz compressed tar streams.

Security note: ``extract`` unpacks archives as-is. Archive entries can
contain absolute or ``..`` paths ("zip-slip"), so callers should inspect
with ``action='list'`` before extracting untrusted archives into sensitive
directories. The sandbox layer is responsible for path confinement if one
is configured.
"""


from typing import Any

from ea_tool_archive.actions import dispatch
from encre.pluginapi.tools import build_tool


async def _archive_execute(**kwargs: Any) -> str:
    """Validate the common argument and dispatch to the requested action.

    Args:
        kwargs: Tool call arguments. Recognised keys are ``action``,
            ``archive_path``, ``source_paths``, ``dest_dir``, ``format``,
            and ``compression``. Unknown keys are ignored.

    Returns:
        A human-readable status string on success or a machine-parseable
        error string on failure. The ``list`` and ``info`` actions return
        JSON-encoded payloads so downstream agents can consume structured
        metadata without extra parsing.
    """
    action = kwargs.get("action", "")
    archive_path = kwargs.get("archive_path", "")

    # ``archive_path`` is required for every action -- failing fast here
    # avoids running an executor job that would just return a confusing
    # "missing path" error from the underlying library.
    if not archive_path:
        return "Missing required field: archive_path"

    return await dispatch(action, **kwargs)


# UI metadata declared by the plugin itself, via the SDK's ``ui`` argument.
# The desktop renders ``archive`` as a non-expandable item card whose inline
# summary is the target archive path -- never the raw tool result.
_TOOL_UI: dict[str, Any] = {
    "icon": "archive",
    "label": "Archive",
    "card": "item",
    "result": "path",
    "keys": ["archive_path"],
}

archive_tool = build_tool(
    name="archive",
    description=(
        "Create, extract, list, or inspect archives in zip, tar, gz, bz2, or "
        "xz format. Use this instead of bash `tar`/`zip`/`unzip` -- it "
        "provides a single interface across formats, returns structured JSON "
        "for list/info actions, and handles directory recursion. Create from "
        "files or directories, extract to a destination, list entries, or get "
        "archive metadata (size, entry count, format). "
        "TIP: For 'create', set 'format' explicitly to avoid ambiguity from "
        "the file extension. Pass a low 'level' (1-3) when compressing large "
        "trees where speed matters more than archive size. "
        "AVOID: Extracting untrusted archives with action='extract' into "
        "sensitive directories -- inspect with action='list' first."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["create", "extract", "list", "info"],
                "description": "Archive action (required). 'create' builds a new archive; 'extract' unpacks; 'list' returns entry metadata; 'info' returns archive-level metadata.",
            },
            "archive_path": {"type": "string", "description": "Path to the archive file (required). For 'create', parent directories are created automatically."},
            "source_paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of files or directories to archive (required for action='create'). Directories are added recursively.",
            },
            "dest_dir": {"type": "string", "description": "Destination directory for extraction (optional for action='extract'; defaults to the archive's parent directory)."},
            "format": {
                "type": "string",
                "enum": ["zip", "tar", "gz", "bz2", "xz"],
                "description": "Archive format for action='create' (optional, default 'zip').",
            },
            "compression": {
                "type": "string",
                "enum": ["", "gz", "bz2", "xz"],
                "description": "Compression type for tar archives (optional). Overrides the format-implied compression.",
            },
            "level": {
                "type": "integer",
                "minimum": 1,
                "maximum": 9,
                "description": "Compression effort for action='create', 1-9 (optional, default 6). Lower is faster with larger output; use 1-3 for big trees where speed matters.",
            },
        },
        "required": ["action", "archive_path"],
    },
    execute=_archive_execute,
    intents=["general", "coding", "data"],
    category="filesystem",
    semantic_type="write",
    cost_level="low",
    retryability="auto",
    # Archive I/O is not concurrency-safe: parallel create/extract calls
    # can race on the destination path and corrupt the entry list.
    is_concurrency_safe=lambda _: False,
    is_destructive=lambda args: args.get("action") in ("create", "extract"),
    ui=_TOOL_UI,
)
