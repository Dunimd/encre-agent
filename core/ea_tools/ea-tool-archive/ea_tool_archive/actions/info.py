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

__doc__ = """Module: ea_tool_archive.actions.info

``info`` action: return archive-level metadata (size, entry count, format).

Format detection prefers the caller-supplied ``format`` value and only
falls back to the file extension when the caller omitted it, so the
reported format is stable even for extensionless archives.

All blocking I/O runs on the thread-pool executor through
:func:`ea_tool_archive._shared.run_blocking`.
"""


import json
import tarfile
import zipfile
from pathlib import Path
from typing import Any

from ea_tool_archive._shared import run_blocking, size_str


async def run(**kwargs: Any) -> str:
    """Return metadata for the archive at ``archive_path``.

    Args:
        kwargs: Tool call arguments. Recognised keys are ``archive_path``
            and ``format`` (used only for format reporting).

    Returns:
        A JSON-encoded metadata record on success or a machine-parseable
        error string on failure.
    """
    archive_path = kwargs.get("archive_path", "")
    archive_format = kwargs.get("format", "")

    def _info() -> str:
        """Collect archive-level metadata on a worker thread."""
        try:
            p = Path(archive_path)
            if not p.exists():
                return f"File not found: {archive_path}"
            stat = p.stat()
            count = 0
            if zipfile.is_zipfile(archive_path):
                with zipfile.ZipFile(archive_path, "r") as zf:
                    count = len(zf.infolist())
            else:
                with tarfile.open(archive_path, "r:*") as tf:
                    count = len(tf.getmembers())
            ext = str(archive_path).lower()
            info_data = {
                "path": str(p),
                "size": stat.st_size,
                "size_str": size_str(stat.st_size),
                "entries": count,
                "format": archive_format if archive_format else ext.rsplit(".", 1)[-1],
                "modified": stat.st_mtime,
            }
            return json.dumps(info_data, ensure_ascii=False, indent=2)
        except Exception as e:
            return f"Failed to get archive info: {e}"

    return await run_blocking(_info)
