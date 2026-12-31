#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Encrypted-at-rest file I/O adapter for product-owned explicit paths.

The encryption, atomic replace, append and tolerant-decryption mechanics live
in :class:`encre.storage.file_store.FileStore`.  This module gives product
code that holds a concrete file path the same call shapes as the logical
storage helpers without maintaining a second encryption/IO implementation:
every operation goes through the configured product cipher on the base store.
"""

import json as _json
from pathlib import Path
from typing import Any

from encre.storage.file_store import FileStore

# Importing the product storage assembly configures the FileStore cipher
# (``_configure_storage_backend``) exactly once at import time.
import encre_agent.file_store as _storage_assembly  # noqa: F401

__all__ = [
    "append_jsonl",
    "is_encrypted",
    "read_bytes",
    "read_json",
    "read_jsonl",
    "read_jsonl_lines",
    "read_text",
    "write_bytes",
    "write_json",
    "write_text",
]

_FILE_STORE = FileStore()


def _key(path: Any) -> str:
    """Absolute host path for explicit product files (resolved relative to cwd)."""
    return str(Path(path).expanduser().resolve())


def is_encrypted(raw: str) -> bool:
    """Report whether *raw* decrypts cleanly under the active master key.

    Empty input is not considered encrypted, and any decryption failure is
    treated as plaintext.
    """
    if not raw:
        return False
    try:
        from encre_agent.crypto import decrypt

        decrypt(raw.strip())
        return True
    except Exception:
        return False


def read_text(path: Any, *, encoding: str = "utf-8", default: str = "") -> str:
    """Read *path*, decrypting the content when it is stored as ciphertext."""
    data = _FILE_STORE.read(_key(path))
    if data is None:
        return default
    try:
        return data.decode(encoding)
    except UnicodeDecodeError:
        return default


def write_text(path: Any, content: str, *, encoding: str = "utf-8") -> None:
    """Encrypt *content* and store the ciphertext atomically at *path*."""
    _FILE_STORE.write(_key(path), content.encode(encoding))


def read_json(path: Any, *, default: Any = None) -> Any:
    """Read and parse a JSON file, decrypting its content first when needed."""
    text = read_text(path, default=None)  # type: ignore[arg-type]
    if text is None:
        return default
    try:
        return _json.loads(text)
    except (ValueError, TypeError):
        return default


def write_json(path: Any, data: Any, *, indent: int = 2) -> None:
    """Serialise *data* to JSON, encrypt it, and store it atomically at *path*."""
    write_text(path, _json.dumps(data, ensure_ascii=False, indent=indent))


def read_bytes(path: Any, *, default: bytes | None = None) -> bytes | None:
    """Read *path* as bytes, decrypting when it holds packed ciphertext."""
    data = _FILE_STORE.get_object(_key(path))
    return default if data is None else data


def write_bytes(path: Any, data: bytes) -> None:
    """Encrypt *data* and store the packed ciphertext atomically at *path*."""
    _FILE_STORE.put_object(_key(path), data)


def append_jsonl(path: Any, record: Any) -> None:
    """Append *record* as one encrypted JSON line to *path*."""
    _FILE_STORE.append(_key(path), _json.dumps(record, ensure_ascii=False).encode("utf-8"))


def read_jsonl(path: Any) -> list[Any]:
    """Parse a JSONL file whose individual records may each be encrypted."""
    out: list[Any] = []
    for line in _FILE_STORE.read_lines(_key(path)):
        try:
            out.append(_json.loads(line.decode("utf-8")))
        except (ValueError, UnicodeDecodeError):
            continue
    return out


def read_jsonl_lines(path: Any) -> list[str]:
    """Return the decrypted text of every record line in a JSONL file."""
    return [
        line.decode("utf-8", errors="replace")
        for line in _FILE_STORE.read_lines(_key(path))
    ]
