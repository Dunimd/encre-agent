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

"""Filesystem-backed store and secret codec for the harness storage seam.

By default the harness never persists anything: ``kernel.services`` holds an
in-memory store and an identity secret codec.  Calling :func:`install_storage`
replaces them with durable filesystem implementations.

Encryption is supplied by the host through ``_configure_storage_backend`` (the
product layer wires its AES-256-GCM cipher and per-session summary database
factory here).  Without a configured cipher the store reads and writes plain
bytes on disk; with a cipher installed, text values, append-log lines and binary
objects are encrypted on write and read back with tolerant decryption, matching
the product ``secure_io`` wire format byte for byte.
"""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from encre.capabilities.fs import (
    atomic_write,
    exists as _fs_exists,
    file_lock,
    open_append,
    read_bytes as _fs_read_bytes,
    read_text as _fs_read_text,
    remove as _fs_remove,
)
from encre.contracts.storage import StoreEntry
from encre.kernel.services import (
    set_secret_codec,
    set_store,
    set_summary_db_provider,
)

__all__ = ["CryptoSecretCodec", "FileStore", "install_storage"]

# Host-supplied encryption collaborator: must expose ``encrypt(str) -> str``,
# ``decrypt(str) -> str``, ``encrypt_raw(bytes) -> bytes`` and
# ``decrypt_raw(bytes) -> bytes``.  ``None`` means transparent (unencrypted) I/O.
_CIPHER: Any | None = None
_SESSION_DB_FACTORY: Callable[[Any], Any] | None = None


def _configure_storage_backend(
    *,
    cipher: Any | None = None,
    session_db_factory: Callable[[Any], Any] | None = None,
) -> None:
    """Register the host cipher and summary sidecar factory for ``FileStore``.

    Called once at import time by the product storage module so the harness
    itself never has to import product packages or native crypto bindings.
    """
    global _CIPHER, _SESSION_DB_FACTORY
    _CIPHER = cipher
    _SESSION_DB_FACTORY = session_db_factory


def _decrypt_text_or_none(cipher: Any, raw: str) -> str | None:
    """Decrypt *raw* text, returning ``None`` when it is not valid ciphertext."""
    if not raw:
        return None
    try:
        return cipher.decrypt(raw)
    except Exception:
        return None


class CryptoSecretCodec:
    """Codec for individual secret values such as provider API keys.

    Delegates to the host cipher when one is installed, otherwise behaves as
    the identity codec.
    """

    def protect(self, value: str) -> str:
        if _CIPHER is None:
            return value
        return _CIPHER.encrypt(value)

    def unprotect(self, value: str) -> str:
        if _CIPHER is None:
            return value
        return _CIPHER.decrypt(value)


class FileStore:
    """Filesystem-backed store implementing ``StorePort``.

    Keys are filesystem paths.  When a host cipher is configured, text values
    and binary objects are written as ciphertext atomically and read back with
    tolerant decryption; append logs store one independently encrypted line
    per record.  Without a cipher, values pass through unchanged.
    """

    # ---- key/value: text reads and writes ----------------------------------

    def read(self, key: str) -> bytes | None:
        if _CIPHER is None:
            try:
                return _fs_read_bytes(key)
            except OSError:
                return None
        try:
            raw = _fs_read_text(key, encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return None
        if not raw:
            return b""
        plain = _decrypt_text_or_none(_CIPHER, raw.strip())
        text = plain if plain is not None else raw
        return text.encode("utf-8")

    def write(self, key: str, data: bytes) -> None:
        if _CIPHER is None:
            atomic_write(key, data)
            return
        atomic_write(key, _CIPHER.encrypt(data.decode("utf-8")).encode("utf-8"))

    def compare_and_swap(self, key: str, expected: bytes | None, new: bytes) -> bool:
        with file_lock(key, timeout_seconds=10.0):
            current = self.read(key)
            if current != expected:
                return False
            self.write(key, new)
            return True

    def delete(self, key: str) -> None:
        try:
            _fs_remove(key)
        except (PermissionError, OSError):
            return

    def exists(self, key: str) -> bool:
        return _fs_exists(key)

    def is_dir(self, key: str) -> bool:
        return Path(key).is_dir()

    def list(self, key: str) -> list[StoreEntry]:
        entries: list[StoreEntry] = []
        try:
            with os.scandir(key) as scanned:
                for entry in scanned:
                    try:
                        stat = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    is_dir = entry.is_dir(follow_symlinks=False)
                    entries.append(
                        StoreEntry(
                            key=entry.path,
                            name=entry.name,
                            is_dir=is_dir,
                            size=0 if is_dir else stat.st_size,
                            mtime=stat.st_mtime,
                        )
                    )
        except (FileNotFoundError, NotADirectoryError, PermissionError, OSError):
            return []
        return entries

    # ---- append log: one independently encrypted line per record -----------

    def append(self, key: str, record: bytes) -> None:
        raw_record = bytes(record)
        if _CIPHER is not None:
            # Encrypted journals store one ciphertext text line per record.
            line = _CIPHER.encrypt(raw_record.decode("utf-8", errors="replace"))
            with open_append(key, encoding="utf-8", newline="") as handle:
                handle.write(line + "\n")
            return
        try:
            raw_record.decode("utf-8")
        except UnicodeDecodeError:
            # StorePort.append accepts arbitrary bytes: preserve non-UTF8
            # records verbatim so read_jsonl can skip them on decode error.
            try:
                existing = _fs_read_bytes(key)
            except OSError:
                existing = b""
            if existing and not existing.endswith(b"\n"):
                existing += b"\n"
            atomic_write(key, existing + raw_record + b"\n")
            return
        with open_append(key, encoding="utf-8", newline="") as handle:
            handle.write(raw_record.decode("utf-8") + "\n")

    def read_lines(self, key: str) -> list[bytes]:
        try:
            raw_bytes = _fs_read_bytes(key)
        except (FileNotFoundError, IsADirectoryError, PermissionError, OSError):
            return []
        lines: list[bytes] = []
        for raw_line in raw_bytes.split(b"\n"):
            line_b = raw_line.strip()
            if not line_b:
                continue
            text_line = line_b.decode("utf-8", errors="replace")
            if _CIPHER is not None:
                plain = _decrypt_text_or_none(_CIPHER, text_line)
                lines.append((plain if plain is not None else text_line).encode("utf-8"))
            else:
                lines.append(line_b)
        return lines

    # ---- binary object -----------------------------------------------------

    def put_object(self, key: str, data: bytes, *, content_type: str = "") -> None:
        _ = content_type
        payload = _CIPHER.encrypt_raw(data) if _CIPHER is not None else data
        atomic_write(key, payload)

    def get_object(self, key: str) -> bytes | None:
        try:
            raw = _fs_read_bytes(key)
        except OSError:
            return None
        if not raw or _CIPHER is None:
            return raw
        try:
            return _CIPHER.decrypt_raw(raw)
        except Exception:
            return raw

    def object_info(self, key: str) -> StoreEntry | None:
        path = Path(key)
        try:
            stat = path.stat()
        except (FileNotFoundError, IsADirectoryError, PermissionError, OSError):
            return None
        return StoreEntry(
            key=key,
            name=path.name,
            is_dir=path.is_dir(),
            size=0 if path.is_dir() else stat.st_size,
            mtime=stat.st_mtime,
        )

    # ---- host-only escape hatch: raw path for local tooling ----------------

    def local_root(self, key: str) -> str | None:
        path = Path(key)
        return str(path) if path.is_dir() else None


def install_storage() -> None:
    """Point the harness at the durable filesystem store and secret codec.

    When a host session database factory has been registered, also installs a
    summary database provider.  Safe to call repeatedly.
    """
    set_store(FileStore())
    set_secret_codec(CryptoSecretCodec())
    if _SESSION_DB_FACTORY is not None:
        factory = _SESSION_DB_FACTORY
        set_summary_db_provider(lambda session_dir: factory(session_dir))
