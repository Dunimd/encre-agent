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

"""Document helpers on top of the active :class:`StorePort`.

These functions are the harness-facing replacement for ``encre_agent.secure_io``
inside feature packages: they keep the same call shapes (text, JSON, JSONL,
raw bytes) but route every operation through
:func:`encre.kernel.services.get_store`.  Encryption, atomicity and legacy
plaintext tolerance belong to the store implementation (the product's
``FileStore``); the harness default keeps everything in memory.

Feature packages such as :mod:`encre.memdir` import from here instead of
``encre_agent.secure_io`` so the base never depends on the product encryption layer.
"""

from __future__ import annotations

import json
from typing import Any

from encre.kernel.services import get_store

__all__ = [
    "append_jsonl",
    "read_bytes",
    "read_json",
    "read_jsonl",
    "read_jsonl_lines",
    "read_text",
    "write_bytes",
    "write_json",
    "write_text",
]


def read_text(path: Any, *, encoding: str = "utf-8", default: str = "") -> str:
    """Read one stored document, returning *default* when absent or undecodable."""
    data = get_store().read(str(path))
    if data is None:
        return default
    try:
        return data.decode(encoding)
    except UnicodeDecodeError:
        return default


def write_text(path: Any, content: str, *, encoding: str = "utf-8") -> None:
    """Store one UTF-8 document through the active store."""
    get_store().write(str(path), content.encode(encoding))


def read_json(path: Any, *, default: Any = None) -> Any:
    """Read and parse a stored JSON document, returning *default* on failure."""
    text = read_text(path, default=None)  # type: ignore[arg-type]
    if text is None:
        return default
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return default


def write_json(path: Any, data: Any, *, indent: int = 2) -> None:
    """Serialise *data* and store it as one JSON document."""
    write_text(path, json.dumps(data, ensure_ascii=False, indent=indent))


def read_bytes(path: Any, *, default: bytes | None = None) -> bytes | None:
    """Return the binary object stored at *path*, or *default*."""
    data = get_store().get_object(str(path))
    return default if data is None else data


def write_bytes(path: Any, data: bytes) -> None:
    """Store *data* as one binary object."""
    get_store().put_object(str(path), data)


def append_jsonl(path: Any, record: Any) -> None:
    """Append one JSON *record* as a new log line."""
    get_store().append(str(path), json.dumps(record, ensure_ascii=False).encode("utf-8"))


def read_jsonl(path: Any) -> list[Any]:
    """Parse every log line stored at *path*, skipping unparsable records."""
    out: list[Any] = []
    for line in get_store().read_lines(str(path)):
        try:
            out.append(json.loads(line.decode("utf-8")))
        except (ValueError, UnicodeDecodeError):
            continue
    return out


def read_jsonl_lines(path: Any) -> list[str]:
    """Return every log line at *path* as text (for callers with their own parser)."""
    return [
        line.decode("utf-8", errors="replace")
        for line in get_store().read_lines(str(path))
    ]
