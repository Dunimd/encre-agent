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

__doc__ = """Host-store document SDK facade for logical-key persistence.

Plugins address their persisted documents (and shared host namespaces such as
``memory`` or ``content_watch``) with logical ``storage_key`` names instead of
filesystem paths.  The active host store owns where those keys physically live,
whether they are encrypted at rest, and how they are backed.
"""

import os
from typing import Any

from encre.pluginapi._resolver import install_facade
from encre.storage.io import (
    append_jsonl as _append_jsonl,
    delete_stored as _delete_stored,
    key_exists as _key_exists,
    read_json as _read_json,
    read_jsonl as _read_jsonl,
    read_text as _read_text,
    write_json as _write_json,
    write_text as _write_text,
)
from encre.storage.keys import storage_key as _storage_key


def _logical_key(path: Any) -> str:
    """Validate *path* as a non-empty portable logical key.

    The plugin SDK never accepts host absolute paths, traversal segments or
    empty keys: every operation must stay inside the host-owned store
    namespace, even if the process guard is bypassed.
    """
    if isinstance(path, (str, os.PathLike)):
        raw = os.fspath(path)
        if isinstance(raw, bytes):
            raw = os.fsdecode(raw)
    else:
        raise TypeError("storage key must be a string or path-like logical key")
    key = _storage_key(str(raw))
    if not key:
        raise ValueError("storage key must not be empty")
    return key


def join_storage_path(base: str, *parts: str) -> str:
    """Join logical key parts into one normalized logical key."""
    return _storage_key(base, *parts)


def storage_key(*parts: str) -> str:
    """Build one canonical relative logical key from *parts*."""
    return _storage_key(*parts)


def read_text(path: Any, *, encoding: str = "utf-8", default: str = "") -> str:
    """Read one stored document by logical key."""
    return _read_text(_logical_key(path), encoding=encoding, default=default)


def write_text(path: Any, content: str, *, encoding: str = "utf-8") -> None:
    """Write one stored document by logical key."""
    _write_text(_logical_key(path), content, encoding=encoding)


def read_json(path: Any, *, default: Any = None) -> Any:
    """Read and parse one JSON document by logical key."""
    return _read_json(_logical_key(path), default=default)


def write_json(path: Any, data: Any, *, indent: int = 2) -> None:
    """Serialise and write one JSON document by logical key."""
    _write_json(_logical_key(path), data, indent=indent)


def append_jsonl(path: Any, record: Any) -> None:
    """Append one JSON record to a logical-keyed append log."""
    _append_jsonl(_logical_key(path), record)


def read_jsonl(path: Any) -> list[Any]:
    """Read every valid JSON record from a logical-keyed append log."""
    return _read_jsonl(_logical_key(path))


def key_exists(path: Any) -> bool:
    """Return whether a logical key exists in the active host store."""
    return _key_exists(_logical_key(path))


def delete_stored(path: Any) -> None:
    """Delete one logical key from the active host store."""
    _delete_stored(_logical_key(path))


__all__ = sorted([
    "append_jsonl",
    "delete_stored",
    "join_storage_path",
    "key_exists",
    "read_json",
    "read_jsonl",
    "read_text",
    "storage_key",
    "write_json",
    "write_text",
])
_EXPORTS = {name: (__name__, name) for name in __all__}

install_facade(globals(), _EXPORTS, __all__)
