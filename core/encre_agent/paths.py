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

__doc__ = """Product-owned on-disk layout for Encre Agent.

The harness stores logical data through the injected ``StorePort`` and never
knows where the product keeps its files.  This module is the product side of
that contract: it resolves the Encre data root (``~/.dunimd/encre`` by default,
overridable through ``ENCRE_DATA_DIR`` or :func:`set_data_root`) and exposes it
to the product FileStore, product handlers, and optional host-backed plugin
SDK exports.  Nothing here is imported by the harness.
"""

import os
from pathlib import Path

_DATA_DIR = Path("~/.dunimd/encre").expanduser()
_DATA_DIR_ENV_VAR = "ENCRE_DATA_DIR"
_INJECTED_ROOT: Path | None = None

__all__ = [
    "data_root",
    "get_data_dir",
    "get_log_dir",
    "get_log_file",
    "get_recent_logs",
    "set_data_root",
]


def set_data_root(root: str | os.PathLike[str] | None) -> None:
    """Set (or clear) the process-wide product data root.

    An explicit value wins over ``ENCRE_DATA_DIR`` so embedded hosts and tests
    can pin the tree without mutating the environment.
    """
    global _INJECTED_ROOT
    _INJECTED_ROOT = Path(root).expanduser() if root is not None else None


def data_root() -> Path:
    """Return the resolved product data root without creating it."""
    if _INJECTED_ROOT is not None:
        return _INJECTED_ROOT
    env = os.environ.get(_DATA_DIR_ENV_VAR)
    return Path(env).expanduser() if env else _DATA_DIR


def get_data_dir(*parts: str, ensure: bool = True) -> Path:
    """Return a path inside the product data directory.

    Args:
        *parts: Path fragments appended to the data root.
        ensure: Create the resulting directory (default).
    """
    path = data_root().joinpath(*parts) if parts else data_root()
    if ensure:
        path.mkdir(parents=True, exist_ok=True)
    return path


def get_log_dir() -> Path:
    """Return the product data directory hosting the active log file."""
    return get_data_dir()


def get_log_file() -> Path:
    """Return the full path to the product's active log file."""
    return get_data_dir() / "encre.log"


def get_recent_logs(n: int = 200) -> list[str]:
    """Return the last *n* lines from the active log file (oldest first)."""
    log_file = get_log_file()
    if not log_file.exists():
        return []
    try:
        with open(log_file, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            chunk = 256 * 1024
            data = b""
            lines: list[bytes] = []
            while size > 0 and len(lines) <= n + 1:
                read_size = min(chunk, size)
                size -= read_size
                fh.seek(size)
                data = fh.read(read_size) + data
                lines = data.splitlines()
        text_lines = [ln.decode("utf-8", errors="replace") for ln in lines[-n:]]
        return text_lines
    except Exception:
        return []
