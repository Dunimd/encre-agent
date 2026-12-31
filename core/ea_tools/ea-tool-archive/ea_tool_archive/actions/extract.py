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

__doc__ = """Module: ea_tool_archive.actions.extract

``extract`` action: unpack an archive into a destination directory.

Format is sniffed at runtime: ``zipfile.is_zipfile`` routes zip archives
to the zip reader, anything else must satisfy ``tarfile.is_tarfile``.
All blocking I/O runs on the thread-pool executor through
:func:`ea_tool_archive._shared.run_blocking`.

Security note: the sandbox layer is responsible for path confinement of
``dest_dir`` if one is configured. The tar reader applies the ``data``
extraction filter where available, which rejects absolute and
``..``-escaping members; Python's ``zipfile`` already sanitises such
entries itself.
"""


import os
import tarfile
import zipfile
from pathlib import Path
from typing import Any

from ea_tool_archive._shared import ProgressReporter, run_blocking
from encre.pluginapi.fs import makedirs


async def run(**kwargs: Any) -> str:
    """Extract the archive at ``archive_path`` into ``dest_dir``.

    Args:
        kwargs: Tool call arguments. Recognised keys are ``archive_path``
            and ``dest_dir``. When ``dest_dir`` is omitted the archive's
            parent directory is used.

    Returns:
        A human-readable status string on success or a machine-parseable
        error string on failure.
    """
    archive_path = kwargs.get("archive_path", "")
    dest_dir = kwargs.get("dest_dir", "")

    if not dest_dir:
        dest_dir = os.path.dirname(archive_path)

    # The reporter must be built here (async context) rather than inside the
    # worker thread: the progress emitter lives in a contextvar that the
    # executor thread does not inherit. The captured emitter callable is a
    # plain closure append, which is thread-safe.
    reporter = ProgressReporter()

    def _extract() -> str:
        """Extract the archive on a worker thread.

        Directory creation is idempotent -- callers can point ``dest_dir``
        at an existing folder and entries will be merged. Members are
        extracted one by one (instead of a single ``extractall``) so byte
        progress can be reported through the SDK emitter as the operation
        runs; end results are identical.
        """
        try:
            dest_path = Path(dest_dir)
            makedirs(dest_path)

            if zipfile.is_zipfile(archive_path):
                with zipfile.ZipFile(archive_path, "r") as zf:
                    infos = zf.infolist()
                    total = sum(i.file_size for i in infos)
                    done = 0
                    for info in infos:
                        zf.extract(info, str(dest_path))
                        done += info.file_size
                        reporter.update(done, total)
            else:
                if not tarfile.is_tarfile(archive_path):
                    return f"Not a valid archive: {archive_path}"
                with tarfile.open(archive_path, "r:*") as tf:
                    members = tf.getmembers()
                    total = sum(m.size for m in members)
                    done = 0
                    for member in members:
                        # ``filter="data"`` rejects absolute and
                        # ``..``-escaping members. The parameter landed in
                        # the 3.11+ security backports and is the default
                        # from 3.14 on; fall back to the unfiltered call on
                        # runtimes without it so the behaviour stays uniform
                        # across Python versions.
                        try:
                            tf.extract(member, str(dest_path), filter="data")
                        except TypeError:
                            tf.extract(member, str(dest_path))
                        done += member.size
                        reporter.update(done, total)

            # Count everything the walk sees so the caller gets a
            # single summary figure rather than having to re-stat.
            extracted = sum(len(files) for _, _, files in os.walk(str(dest_path)))
            return f"Extracted to {dest_path} ({extracted} files)"
        except Exception as e:
            return f"Failed to extract archive: {e}"

    return await run_blocking(_extract)
