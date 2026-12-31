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

__doc__ = """Filesystem-backed store and secret codec for the harness storage seam.

By default the harness never persists anything: ``kernel.services`` holds an
in-memory store and an identity secret codec.  Calling :func:`install_storage`
replaces them with durable filesystem implementations.

Encryption is supplied by the host through ``_configure_storage_backend`` (the
product layer wires its AES-256-GCM cipher and per-session summary database
factory here).  Without a configured cipher the store reads and writes plain
bytes on disk; with a cipher installed, text values, append-log lines and binary
objects are encrypted on write and read back with tolerant decryption, matching the legacy
encrypted-file wire format byte for byte.
"""

import os
import shutil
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
    rename as _fs_rename,
)
from encre.contracts.storage import StoreEntry
from encre.kernel.services import (
    set_secret_codec,
    set_store,
    set_summary_db_provider,
)
from encre.storage.keys import storage_key

__all__ = ["CryptoSecretCodec", "FileStore", "install_storage", "storage_is_durable"]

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

    Relative keys are resolved under *root*, a path or zero-argument callable
    supplied by the host product.  Absolute keys are treated as explicit host
    paths and are never constructed by the harness itself.  When a host cipher
    is configured, text values and binary objects are written as ciphertext
    atomically and read back with tolerant decryption; append logs store one
    independently encrypted line per record.  Without a cipher, values pass
    through unchanged.

    Args:
        root: Product-owned data root.  A callable is evaluated per operation
            so the host can redirect its root at runtime (tests, portable
            installs, or settings changes).
    """

    def __init__(
        self,
        root: str | os.PathLike[str] | Callable[[], str | os.PathLike[str]] | None = None,
    ) -> None:
        self._root_spec = root

    def _root_dir(self) -> Path | None:
        spec = self._root_spec
        if spec is None:
            return None
        value = spec() if callable(spec) else spec
        if value is None or not str(value).strip():
            return None
        return Path(value).expanduser()

    def _resolve(self, key: str) -> str:
        """Resolve a logical key under the configured product root."""
        raw = str(key).replace("\\", "/")
        candidate = Path(raw)
        if candidate.is_absolute() or raw.startswith("/"):
            return str(candidate)
        root = self._root_dir()
        if root is None:
            raise RuntimeError(
                "FileStore requires a product-supplied root for relative storage keys"
            )
        clean = storage_key(raw)
        if not clean:
            return str(root)
        target = root.joinpath(*clean.split("/"))
        # A symlink placed inside the product root must not let a logical key
        # address files outside it.  Resolve the existing prefix without
        # requiring the final component to exist yet, then verify containment.
        try:
            root_real = root.resolve(strict=False)
            target_real = target.resolve(strict=False)
        except OSError as exc:
            raise ValueError(f"storage path cannot be resolved: {key!r}") from exc
        if not target_real.is_relative_to(root_real):
            raise ValueError(
                f"storage key escapes the configured root: {key!r}"
            )
        return str(target)

    # ---- key/value: text reads and writes ----------------------------------

    def read(self, key: str) -> bytes | None:
        path = self._resolve(key)
        if _CIPHER is None:
            try:
                return _fs_read_bytes(path)
            except OSError:
                return None
        try:
            raw = _fs_read_text(path, encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return None
        if not raw:
            return b""
        plain = _decrypt_text_or_none(_CIPHER, raw.strip())
        text = plain if plain is not None else raw
        return text.encode("utf-8")

    def write(self, key: str, data: bytes) -> None:
        path = self._resolve(key)
        if _CIPHER is None:
            atomic_write(path, data)
            return
        atomic_write(path, _CIPHER.encrypt(data.decode("utf-8")).encode("utf-8"))

    def compare_and_swap(self, key: str, expected: bytes | None, new: bytes) -> bool:
        path = self._resolve(key)
        with file_lock(path, timeout_seconds=10.0):
            current = self.read(key)
            if current != expected:
                return False
            self.write(key, new)
            return True

    def delete(self, key: str) -> None:
        try:
            _fs_remove(self._resolve(key))
        except (PermissionError, OSError):
            return

    def exists(self, key: str) -> bool:
        return _fs_exists(self._resolve(key))

    def is_dir(self, key: str) -> bool:
        return Path(self._resolve(key)).is_dir()

    def list(self, key: str) -> list[StoreEntry]:
        directory = self._resolve(key)
        logical_parent = not Path(str(key).replace("\\", "/")).is_absolute()
        entries: list[StoreEntry] = []
        try:
            with os.scandir(directory) as scanned:
                for entry in scanned:
                    try:
                        stat = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    is_dir = entry.is_dir(follow_symlinks=False)
                    if logical_parent:
                        try:
                            child_key = storage_key(key, entry.name)
                        except ValueError:
                            continue
                    else:
                        child_key = entry.path
                    entries.append(
                        StoreEntry(
                            key=child_key,
                            name=entry.name,
                            is_dir=is_dir,
                            size=0 if is_dir else stat.st_size,
                            mtime=stat.st_mtime,
                        )
                    )
        except (FileNotFoundError, NotADirectoryError, PermissionError, OSError):
            return []
        return entries

    def rename(self, key: str, new_key: str) -> None:
        candidate = Path(str(key))
        if candidate == candidate.parent or (
            not candidate.is_absolute() and not storage_key(str(key))
        ):
            raise ValueError("cannot rename the store root")
        source = self._resolve(key)
        target = self._resolve(new_key)
        _fs_rename(source, target)

    def delete_tree(self, key: str) -> None:
        candidate = Path(str(key))
        if candidate == candidate.parent or not str(key).strip("/\\"):
            raise ValueError("cannot delete the store root")
        path = Path(self._resolve(key))
        try:
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
        except OSError:
            return

    # ---- append log: one independently encrypted line per record -----------

    def append(self, key: str, record: bytes) -> None:
        path = self._resolve(key)
        raw_record = bytes(record)
        if _CIPHER is not None:
            # Encrypted journals store one ciphertext text line per record.
            line = _CIPHER.encrypt(raw_record.decode("utf-8", errors="replace"))
            with open_append(path, encoding="utf-8", newline="") as handle:
                handle.write(line + "\n")
            return
        try:
            raw_record.decode("utf-8")
        except UnicodeDecodeError:
            # StorePort.append accepts arbitrary bytes: preserve non-UTF8
            # records verbatim so read_jsonl can skip them on decode error.
            try:
                existing = _fs_read_bytes(path)
            except OSError:
                existing = b""
            if existing and not existing.endswith(b"\n"):
                existing += b"\n"
            atomic_write(path, existing + raw_record + b"\n")
            return
        with open_append(path, encoding="utf-8", newline="") as handle:
            handle.write(raw_record.decode("utf-8") + "\n")

    def read_lines(self, key: str) -> list[bytes]:
        path = self._resolve(key)
        try:
            raw_bytes = _fs_read_bytes(path)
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
        path = self._resolve(key)
        payload = _CIPHER.encrypt_raw(data) if _CIPHER is not None else data
        atomic_write(path, payload)

    def get_object(self, key: str) -> bytes | None:
        path = self._resolve(key)
        try:
            raw = _fs_read_bytes(path)
        except OSError:
            return None
        if not raw or _CIPHER is None:
            return raw
        try:
            return _CIPHER.decrypt_raw(raw)
        except Exception:
            return raw

    def object_info(self, key: str) -> StoreEntry | None:
        path = Path(self._resolve(key))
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

    # ---- host-local bridge ---------------------------------------------------

    def local_path(self, key: str) -> str | None:
        return self._resolve(key)

    def prepare_dir(self, key: str) -> str | None:
        path = Path(self._resolve(key))
        path.mkdir(parents=True, exist_ok=True)
        return str(path)


def storage_is_durable() -> bool:
    """Whether the active store persists beyond the process.

    The harness default is :class:`~encre.storage.memory.MemoryStore`; hosts
    install a durable implementation through :func:`install_storage` or
    :func:`~encre.kernel.services.set_store`.  Embedders use this to fail
    loudly (or warn) instead of silently losing sessions.
    """
    from encre.kernel.services import get_store
    from encre.storage.memory import MemoryStore

    return not isinstance(get_store(), MemoryStore)


def install_storage(
    root: str | os.PathLike[str] | Callable[[], str | os.PathLike[str]] | None = None,
) -> None:
    """Point the harness at the durable filesystem store and secret codec.

    Args:
        root: Host-supplied data root (a path or zero-argument callable).  The
            harness has no default root of its own; the caller decides where
            its application keeps its files.
    """
    set_store(FileStore(root=root))
    set_secret_codec(CryptoSecretCodec())
    if _SESSION_DB_FACTORY is not None:
        factory = _SESSION_DB_FACTORY
        set_summary_db_provider(lambda session_dir: factory(session_dir))
