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

__doc__ = """Module: ea_tool_archive.actions.list

``list`` action: return an archive's entry metadata as pretty JSON.

For zip files we read the ZIP central directory (``infolist``) which
exposes both uncompressed and compressed sizes plus the mod-time encoded
by the archive. For tar files, ``getmembers`` returns one entry per
member; we translate ``isdir()`` into a readable ``type`` field and
expose the tar mtime as a plain Unix epoch for consumers.

All blocking I/O runs on the thread-pool executor through
:func:`ea_tool_archive._shared.run_blocking`.
"""


import json
import tarfile
import zipfile
from typing import Any

from ea_tool_archive._shared import fmt_date, run_blocking


async def run(**kwargs: Any) -> str:
    """List the entries of the archive at ``archive_path``.

    Args:
        kwargs: Tool call arguments. Recognised key is ``archive_path``.

    Returns:
        A JSON-encoded list of entry records on success or a
        machine-parseable error string on failure.
    """
    archive_path = kwargs.get("archive_path", "")

    def _list() -> str:
        """Collect entry metadata on a worker thread."""
        try:
            entries = []

            if zipfile.is_zipfile(archive_path):
                with zipfile.ZipFile(archive_path, "r") as zf:
                    for info in zf.infolist():
                        entries.append({
                            "name": info.filename,
                            "size": info.file_size,
                            "compressed": info.compress_size,
                            "date": fmt_date(info.date_time),
                        })
            else:
                with tarfile.open(archive_path, "r:*") as tf:
                    for member in tf.getmembers():
                        entries.append({
                            "name": member.name,
                            "size": member.size,
                            "type": "directory" if member.isdir() else "file",
                            "date": member.mtime,
                        })
            return json.dumps(entries, ensure_ascii=False, indent=2)
        except Exception as e:
            return f"Failed to list archive: {e}"

    return await run_blocking(_list)
