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

"""Product-layer encrypted file store.

The harness ships an in-memory store that writes nothing to disk.  This module
supplies the durable implementation: a filesystem-backed
:class:`~encre.contracts.ports.StorePort` that encrypts every write with
AES-256-GCM and degrades gracefully on values it cannot authenticate.

Product entry points (gateway and desktop server) call :func:`install_storage`
once, before any session is loaded, so the harness in-memory default is never
the store that persists anything.
"""

import contextlib
import os
import time
from collections.abc import Iterator
from pathlib import Path

from encre import StoreEntry, set_secret_codec, set_store, set_summary_db_provider
from encre.crypto import decrypt, encrypt
from encre.secure_io import read_bytes, read_text, write_bytes, write_text

__all__ = ["CryptoSecretCodec", "FileStore", "install_storage"]


@contextlib.contextmanager
def _exclusive_file_lock(path: Path, *, timeout_s: float = 10.0) -> Iterator[None]:
    """Hold an OS-level exclusive lock for one store path.

    OS locks are released by the kernel when a process exits, so a crash cannot
    leave a permanent stale lock file behind. The lock file itself is harmless
    and intentionally retained; ownership is the OS lock, not file existence.
    """
    lock_path = path.with_name(path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout_s
    with open(lock_path, "a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                if handle.read(1) == b"":
                    handle.write(b"\0")
                    handle.flush()
                while True:
                    try:
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(
                                f"timed out acquiring store lock: {lock_path}"
                            ) from None
                        time.sleep(0.01)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            yield
        finally:
            with contextlib.suppress(Exception):
                if os.name == "nt":
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class CryptoSecretCodec:
    """AES-256-GCM codec for individual secret values such as provider API keys.

    ``unprotect`` is deliberately tolerant: a value it cannot authenticate --
    because it was written by hand or encrypted under a rotated key -- is
    returned unchanged, so the surrounding config still loads.
    """

    def protect(self, value: str) -> str:
        return encrypt(value)

    def unprotect(self, value: str) -> str:
        return decrypt(value)


class FileStore:
    """Filesystem-backed store that encrypts every value it persists.

    Keys are filesystem paths.  Text documents round-trip through
    :mod:`encre.secure_io`, which writes atomically by replacement and reads
    with tolerant decryption; binary objects use the packed ``encrypt_raw``
    format instead.  Append logs store one independently encrypted line per
    record.
    """

    # ---- key/value: encrypted text reads and writes ------------------------

    def read(self, key: str) -> bytes | None:
        try:
            text = read_text(key, default=None)  # type: ignore[arg-type]
        except (UnicodeDecodeError, OSError):
            return None
        return None if text is None else text.encode("utf-8")

    def write(self, key: str, data: bytes) -> None:
        write_text(key, data.decode("utf-8"))

    def compare_and_swap(self, key: str, expected: bytes | None, new: bytes) -> bool:
        path = Path(key)
        with _exclusive_file_lock(path):
            current = self.read(key)
            if current != expected:
                return False
            self.write(key, new)
            return True

    def delete(self, key: str) -> None:
        try:
            Path(key).unlink(missing_ok=True)
        except (IsADirectoryError, PermissionError, OSError):
            return

    def exists(self, key: str) -> bool:
        return Path(key).exists()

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

    # ---- append log: one encrypted line per record ------------------------

    def append(self, key: str, record: bytes) -> None:
        path = Path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = encrypt(record.decode("utf-8"))
        with open(path, "a", encoding="utf-8", newline="") as handle:
            handle.write(line + "\n")

    def read_lines(self, key: str) -> list[bytes]:
        try:
            raw = Path(key).read_text(encoding="utf-8")
        except (FileNotFoundError, IsADirectoryError, PermissionError, OSError):
            return []
        lines: list[bytes] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                lines.append(decrypt(line).encode("utf-8"))
            except Exception:
                lines.append(line.encode("utf-8"))
        return lines

    # ---- binary object: base64-free encrypted blobs -----------------------

    def put_object(self, key: str, data: bytes, *, content_type: str = "") -> None:
        _ = content_type
        write_bytes(key, data)

    def get_object(self, key: str) -> bytes | None:
        return read_bytes(key, default=None)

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

    # ---- host-only escape hatch: raw path for local tooling -------------

    def local_root(self, key: str) -> str | None:
        path = Path(key)
        return str(path) if path.is_dir() else None


def install_storage() -> None:
    """Point the harness at the encrypted filesystem store.

    Installs three collaborators at once: the durable :class:`FileStore`, the
    :class:`CryptoSecretCodec` used for per-value secrets, and a factory that
    builds one :class:`SessionDB` per session directory for summary storage.

    Safe to call repeatedly: product entry points may import one another, and
    each call merely rebinds the same stateless implementations.
    """
    set_store(FileStore())
    set_secret_codec(CryptoSecretCodec())
    from encre.session_db import SessionDB

    set_summary_db_provider(lambda session_dir: SessionDB(session_dir=session_dir))
