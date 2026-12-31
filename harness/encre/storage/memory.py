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

__doc__ = """In-memory :class:`~encre.contracts.ports.StorePort` implementation.

This is the harness default: sessions, checkpoints and memory live in plain
dictionaries for the lifetime of the process and vanish on exit.  It exists so
the kernel can run without a data root, not as a cache in front of a durable
store -- a host that wants persistence injects its own implementation.

Keys are treated as path-like strings so the same call sites work against the
product file store; directory listing splits on both ``/`` and ``\\``.
"""


import threading
import time

from encre.contracts.storage import StoreEntry

__all__ = ["MemoryStore"]


def _normalize(key: str) -> str:
    """Collapse both separators so listing works on any host platform."""
    return key.replace("\\", "/").rstrip("/")


class MemoryStore:
    """Process-local store: key/value documents, append logs and binary objects."""

    def __init__(self) -> None:
        self._documents: dict[str, bytes] = {}
        self._logs: dict[str, list[bytes]] = {}
        self._objects: dict[str, tuple[bytes, str]] = {}
        self._mtimes: dict[str, float] = {}
        self._lock = threading.RLock()

    # ---- key/value -----------------------------------------------------

    def read(self, key: str) -> bytes | None:
        with self._lock:
            return self._documents.get(key)

    def write(self, key: str, data: bytes) -> None:
        with self._lock:
            self._documents[key] = bytes(data)
            self._mtimes[key] = time.time()

    def compare_and_swap(self, key: str, expected: bytes | None, new: bytes) -> bool:
        with self._lock:
            current = self._documents.get(key)
            if current != expected:
                return False
            self._documents[key] = bytes(new)
            self._mtimes[key] = time.time()
            return True

    def delete(self, key: str) -> None:
        with self._lock:
            self._documents.pop(key, None)
            self._logs.pop(key, None)
            self._objects.pop(key, None)
            self._mtimes.pop(key, None)

    def exists(self, key: str) -> bool:
        with self._lock:
            if key in self._documents or key in self._logs or key in self._objects:
                return True
            return self.is_dir(key)

    def is_dir(self, key: str) -> bool:
        with self._lock:
            prefix = _normalize(key) + "/"
            return any(
                _normalize(stored).startswith(prefix)
                for stored in (*self._documents, *self._logs, *self._objects)
            )

    def list(self, key: str) -> list[StoreEntry]:
        with self._lock:
            prefix = _normalize(key) + "/"
            entries: dict[str, StoreEntry] = {}
            for stored in (*self._documents, *self._logs, *self._objects):
                normalized = _normalize(stored)
                if not normalized.startswith(prefix):
                    continue
                remainder = normalized[len(prefix):]
                if not remainder:
                    continue
                name, separator, _ = remainder.partition("/")
                child = stored if not separator else prefix + name
                size = 0
                if not separator:
                    size = len(self._documents.get(stored, b""))
                    if stored in self._objects:
                        size = len(self._objects[stored][0])
                entries[child] = StoreEntry(
                    key=child,
                    name=name,
                    is_dir=bool(separator),
                    size=size,
                    mtime=self._mtimes.get(stored, 0.0),
                )
            return sorted(entries.values(), key=lambda entry: entry.name)

    def rename(self, key: str, new_key: str) -> None:
        with self._lock:
            for mapping in (self._documents, self._logs, self._objects, self._mtimes):
                if key in mapping:
                    mapping[new_key] = mapping.pop(key)
            prefix = _normalize(key) + "/"
            for stored in list(self._documents):
                if _normalize(stored).startswith(prefix):
                    suffix = _normalize(stored)[len(prefix):]
                    self._documents[f"{_normalize(new_key)}/{suffix}"] = self._documents.pop(stored)
            for stored in list(self._logs):
                if _normalize(stored).startswith(prefix):
                    suffix = _normalize(stored)[len(prefix):]
                    self._logs[f"{_normalize(new_key)}/{suffix}"] = self._logs.pop(stored)
            for stored in list(self._objects):
                if _normalize(stored).startswith(prefix):
                    suffix = _normalize(stored)[len(prefix):]
                    self._objects[f"{_normalize(new_key)}/{suffix}"] = self._objects.pop(stored)

    def delete_tree(self, key: str) -> None:
        root = _normalize(key)
        if not root:
            raise ValueError("cannot delete the store root")
        prefix = root + "/"
        with self._lock:
            for mapping in (self._documents, self._logs, self._objects, self._mtimes):
                for stored in list(mapping):
                    normalized = _normalize(stored)
                    if normalized == root or normalized.startswith(prefix):
                        mapping.pop(stored, None)

    # ---- append log ----------------------------------------------------

    def append(self, key: str, record: bytes) -> None:
        with self._lock:
            self._logs.setdefault(key, []).append(bytes(record))
            self._mtimes[key] = time.time()

    def read_lines(self, key: str) -> list[bytes]:
        with self._lock:
            return list(self._logs.get(key, ()))

    # ---- binary object -------------------------------------------------

    def put_object(self, key: str, data: bytes, *, content_type: str = "") -> None:
        with self._lock:
            self._objects[key] = (bytes(data), content_type)
            self._mtimes[key] = time.time()

    def get_object(self, key: str) -> bytes | None:
        with self._lock:
            stored = self._objects.get(key)
            return stored[0] if stored is not None else None

    def object_info(self, key: str) -> StoreEntry | None:
        with self._lock:
            if key in self._objects:
                data, _content_type = self._objects[key]
                return StoreEntry(
                    key=key,
                    name=key.replace("\\", "/").rsplit("/", 1)[-1],
                    is_dir=False,
                    size=len(data),
                    mtime=self._mtimes.get(key, 0.0),
                )
            if key in self._documents:
                return StoreEntry(
                    key=key,
                    name=key.replace("\\", "/").rsplit("/", 1)[-1],
                    is_dir=False,
                    size=len(self._documents[key]),
                    mtime=self._mtimes.get(key, 0.0),
                )
            if key in self._logs:
                size = sum(len(record) + 1 for record in self._logs[key])
                return StoreEntry(
                    key=key,
                    name=key.replace("\\", "/").rsplit("/", 1)[-1],
                    is_dir=False,
                    size=size,
                    mtime=self._mtimes.get(key, 0.0),
                )
            return None

    # ---- host-local bridge ---------------------------------------------

    def local_path(self, _key: str) -> str | None:
        return None

    def prepare_dir(self, _key: str) -> str | None:
        return None
