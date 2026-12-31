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

__doc__ = """Module: ea_tool_archive.actions.create

``create`` action: build an archive from source files / directories.

Supports ``zip`` (Python ``zipfile``, deflate compression) and the tar
family (``tar``/``gz``/``bz2``/``xz`` via Python ``tarfile``). All blocking
I/O runs on the thread-pool executor through
:func:`ea_tool_archive._shared.run_blocking`.
"""


import tarfile
import zipfile
from pathlib import Path
from typing import Any

import os

from ea_tool_archive._shared import ProgressReporter, run_blocking, size_str
from encre.pluginapi.fs import makedirs


async def run(**kwargs: Any) -> str:
    """Create an archive from ``source_paths`` at ``archive_path``.

    Args:
        kwargs: Tool call arguments. Recognised keys are ``archive_path``,
            ``source_paths``, ``format`` and ``compression``.

    Returns:
        A human-readable status string on success or a machine-parseable
        error string on failure.
    """
    archive_path = kwargs.get("archive_path", "")
    source_paths = kwargs.get("source_paths", [])
    archive_format = kwargs.get("format", "zip")
    compression = kwargs.get("compression", "")
    # Compression effort, 1-9. Library defaults are expensive: tarfile's
    # ``w:gz``/``w:bz2`` modes default to compresslevel 9, which is several
    # times slower than 6 for a negligible ratio gain, and xz defaults to
    # preset 6 with a large dictionary. Level 6 is the balanced default;
    # the model can pass a lower ``level`` for speed on large trees.
    try:
        level = int(kwargs.get("level") or 6)
    except (TypeError, ValueError):
        level = 6
    level = min(max(level, 1), 9)

    if not source_paths:
        return "Missing required field: source_paths"

    # The reporter must be built here (async context) rather than inside the
    # worker thread: the progress emitter lives in a contextvar that the
    # executor thread does not inherit. The captured emitter callable is a
    # plain closure append, which is thread-safe.
    reporter = ProgressReporter()

    def _create() -> str:
        """Create the archive on a worker thread.

        The ``zip`` branch uses ``zipfile.ZipFile`` with deflate
        compression and preserves each source's path relative to its
        parent, so extracting the archive reproduces the original
        directory layout. Entry names are stored with forward slashes
        (``as_posix``) so archives written on Windows extract correctly
        on Linux and macOS, and vice versa. The tar-family branch selects
        the tarfile write mode based on the requested compression
        (``gz``/``bz2``/``xz``) with the file extension as a fallback hint.
        """
        try:
            archive_path_p = Path(archive_path)
            makedirs(archive_path_p.parent)

            # First pass: collect the exact entry list so progress can be
            # reported against a known total byte count.
            entries: list[tuple[Path, str, str, int]] = []  # (path, arcname, kind, size)
            if archive_format == "zip":
                # Zip entries: files only, relative to each source's parent,
                # with forward-slash names for cross-OS interop.
                for sp in source_paths:
                    sp_path = Path(sp)
                    if sp_path.is_dir():
                        for file_path in sp_path.rglob("*"):
                            if file_path.is_file():
                                entries.append((
                                    file_path,
                                    file_path.relative_to(sp_path.parent).as_posix(),
                                    "file",
                                    file_path.stat().st_size,
                                ))
                    elif sp_path.is_file():
                        entries.append((sp_path, sp_path.name, "file", sp_path.stat().st_size))
            elif archive_format in ("tar", "gz", "bz2", "xz"):
                # Tar entries: directories (sorted, mirroring tarfile.add's
                # recursive order) plus files, relative to each source's
                # parent so the layout matches the zip branch.
                for sp in source_paths:
                    sp_path = Path(sp)
                    if sp_path.is_dir():
                        entries.append((sp_path, sp_path.name, "dir", 0))
                        for root, dirs, files in os.walk(str(sp_path)):
                            dirs.sort()
                            files.sort()
                            root_p = Path(root)
                            for d in dirs:
                                dp = root_p / d
                                entries.append((
                                    dp, dp.relative_to(sp_path.parent).as_posix(),
                                    "dir", 0,
                                ))
                            for f in files:
                                fp = root_p / f
                                if fp.is_file():
                                    entries.append((
                                        fp, fp.relative_to(sp_path.parent).as_posix(),
                                        "file", fp.stat().st_size,
                                    ))
                    elif sp_path.is_file():
                        entries.append((sp_path, sp_path.name, "file", sp_path.stat().st_size))
            else:
                return f"Unsupported format: {archive_format}. Supported: zip, tar, gz, bz2, xz"

            total = sum(size for _, _, kind, size in entries if kind == "file")
            done = 0

            if archive_format == "zip":
                with zipfile.ZipFile(
                    str(archive_path_p), "w", zipfile.ZIP_DEFLATED, compresslevel=level
                ) as zf:
                    for file_path, arcname, _, fsize in entries:
                        zf.write(str(file_path), arcname)
                        done += fsize
                        reporter.update(done, total)
            else:
                ext = archive_format
                # Pick the tarfile mode from either the explicit
                # compression override or the format-derived extension.
                if compression == "gz" or ext == "gz":
                    mode = "w:gz"
                elif compression == "bz2" or ext == "bz2":
                    mode = "w:bz2"
                elif compression == "xz" or ext == "xz":
                    mode = "w:xz"
                else:
                    # Default: uncompressed tar when the format says so,
                    # otherwise fall back to gzip (a safe general choice).
                    mode = "w" if ext == "tar" else "w:gz"

                def _tar_kwargs() -> dict:
                    """Return the per-mode effort kwargs for tarfile.open.

                    gz/bz2 honour ``compresslevel``; xz maps the effort onto
                    the lzma ``preset``; the uncompressed ``w`` mode takes
                    none of them. Mixing them would be an unexpected kwarg
                    and raise.
                    """
                    if mode == "w":
                        return {}
                    if mode == "w:xz":
                        return {"preset": level}
                    return {"compresslevel": level}

                with tarfile.open(str(archive_path_p), mode, **_tar_kwargs()) as tf:
                    for entry_path, arcname, kind, fsize in entries:
                        tf.add(str(entry_path), arcname=arcname, recursive=False)
                        if kind == "file":
                            done += fsize
                            reporter.update(done, total)

            return f"Archive created: {archive_path_p} ({size_str(archive_path_p.stat().st_size)})"
        except Exception as e:
            return f"Failed to create archive: {e}"

    return await run_blocking(_create)
