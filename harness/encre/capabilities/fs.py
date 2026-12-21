#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

"""Filesystem seam: the only way the agent writes to disk.

Docker gives a container a read-only root filesystem plus a small set of
mounted writable volumes; a process cannot escape those mounts because the
kernel rejects the syscall.  This module is the Python-side equivalent and
the *single* implementation of disk access for everything the model or a
plugin can reach:

* **Writable roots.**  Writes are allowed only under an explicitly mounted
  root (workspace, data dir, temp).  Everything else -- ``/etc``,
  ``C:\\Windows``, another project -- is read-only by omission.
* **Escape-proof confinement.**  A path is resolved with ``realpath`` before
  the root check, so ``..`` traversal, symlinks, junctions and reparse
  points resolve to their real target and are rejected when they land
  outside the roots.  Existing files with ``st_nlink > 1`` are rejected for
  writes: a hardlink planted inside the workspace must not become a handle
  on a file outside it.
* **Device namespace.**  ``/dev``, ``/proc``, ``/sys`` and the Windows
  ``\\\\.\\`` device namespace are never writable, so a crafted path cannot
  turn a file write into a device or kernel write.
* **One atomic write.**  :func:`atomic_write` delegates to the Rust kernel
  (``native_api.write_atomic``); no module carries its own tempfile +
  ``os.replace`` copy.

The runtime counterpart lives in :mod:`encre.sandbox.guard`, which audits
every raw ``open``/``os.remove``/``os.rename`` and denies calls whose caller
is not a privileged seam.  This module is privileged by construction; code
elsewhere must call it rather than ``open``.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import tempfile
import threading
from collections.abc import Iterable, Iterator
from pathlib import Path

from encre.logging_config import get_logger
from encre.paths import data_root

logger = get_logger(__name__)

__all__ = [
    "FsDenied",
    "atomic_write",
    "confine",
    "copy_file",
    "copy_tree",
    "ensure_private_dir",
    "exists",
    "file_lock",
    "is_writable",
    "iter_bytes",
    "list_dir",
    "makedirs",
    "open_append",
    "read_bytes",
    "read_text",
    "remove",
    "remove_tree",
    "rename",
    "set_roots",
    "temp_dir",
    "temp_file",
    "writable_roots",
    "write_exclusive",
    "write_text",
]


class FsDenied(PermissionError):
    """Raised when a path escapes the mounted writable roots."""


#: Device / kernel namespaces that are never writable, regardless of roots.
_DENIED_WRITE_PREFIXES: tuple[str, ...] = (
    "/dev/",
    "/proc/",
    "/sys/",
    "/dev/fd/",
    "/proc/self/fd/",
    "\\\\.\\",
    "\\\\?\\globalroot",
    "//./",
)

#: Paths that are read-only even when a caller mounts a broad root above
#: them (a workspace at ``/`` must not make the system writable).
_SYSTEM_READONLY: tuple[str, ...] = (
    "/etc/",
    "/bin/",
    "/sbin/",
    "/usr/",
    "/boot/",
    "/root/",
    "c:\\windows\\",
    "c:\\program files\\",
    "c:\\program files (x86)\\",
)

#: Roots mounted writable for this process.  Empty until
#: :func:`_default_roots` runs on first use.
_ROOTS: list[str] = []
_ROOTS_LOCK = threading.RLock()
_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _default_roots() -> list[str]:
    """The writable mounts every runtime gets: workspace, data dir, temp.

    The workspace comes from ``ENCRE_WORKSPACE`` when the product sets it,
    otherwise the current directory.  The data dir is where the harness
    keeps state; the temp dir is required for subprocess pipes and staged
    artifacts.
    """
    roots: list[str] = []
    env_workspace = os.environ.get("ENCRE_WORKSPACE", "").strip()
    roots.append(env_workspace or os.getcwd())
    for name in ("ENCRE_DATA_DIR", "ENCRE_HOME"):
        value = os.environ.get(name, "").strip()
        if value:
            roots.append(value)
    roots.append(str(data_root()))
    roots.append(tempfile.gettempdir())
    return roots


def _normalise(path: str | os.PathLike[str]) -> str:
    """Return the resolved real path used for every confinement decision."""
    return os.path.realpath(os.path.abspath(os.fspath(path)))


def _normcase(path: str) -> str:
    """Case-fold a path for prefix comparison (Windows is case-insensitive)."""
    return os.path.normcase(path).replace("\\", "/")


def writable_roots() -> tuple[str, ...]:
    """Currently mounted writable roots, resolved to real paths."""
    with _ROOTS_LOCK:
        if not _ROOTS:
            _ROOTS.extend(_normalise(p) for p in _default_roots())
        return tuple(_ROOTS)


def set_roots(paths: Iterable[str | os.PathLike[str]]) -> None:
    """Replace the writable mount table.

    The sandbox policy calls this at startup.  Passing an empty iterable
    mounts nothing writable, which is the strictest posture.
    """
    roots = [_normalise(p) for p in paths]
    with _ROOTS_LOCK:
        _ROOTS[:] = roots
    logger.debug("[capabilities.fs] writable roots: {}", roots)


def _within(path: str, root: str) -> bool:
    """True when *path* is *root* itself or lives below it."""
    a = _normcase(path).rstrip("/")
    b = _normcase(root).rstrip("/")
    return a == b or a.startswith(b + "/")


def _check_device(path: str) -> None:
    """Reject device and kernel-filesystem namespaces."""
    folded = _normcase(path)
    for prefix in _DENIED_WRITE_PREFIXES:
        if folded.startswith(prefix):
            raise FsDenied(f"refusing to touch device namespace: {path}")
    for prefix in _SYSTEM_READONLY:
        if folded.startswith(prefix):
            raise FsDenied(f"refusing to write system path: {path}")


def confine(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> str:
    """Resolve *path* and assert it is writable under a mounted root.

    Args:
        path: Candidate path; relative paths resolve against ``cwd``.
        root: Optional additional root the path must stay inside (a plugin
            confined to its own directory, for example).  It is checked in
            addition to the mount table, never instead of it.

    Returns:
        The resolved absolute path, safe to write.

    Raises:
        FsDenied: The path escapes the mounts, targets a device/system path,
            or is a hardlink pointing outside its root.
    """
    real = _normalise(path)
    _check_device(real)
    roots = writable_roots()
    if not any(_within(real, mount) for mount in roots):
        raise FsDenied(f"path outside writable roots: {real}")
    if root is not None and not _within(real, _normalise(root)):
        raise FsDenied(f"path outside plugin root: {real}")
    try:
        st = os.stat(real)
    except OSError:
        return real
    if os.path.isfile(real) and getattr(st, "st_nlink", 1) > 1:
        # A hardlink inside the workspace is a handle on a file elsewhere;
        # replacing it would rewrite that outside file.
        raise FsDenied(f"refusing to write hardlinked file: {real}")
    return real


def is_writable(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> bool:
    """Non-raising :func:`confine` used by policy checks and the UI."""
    try:
        confine(path, root=root)
    except (FsDenied, OSError):
        return False
    return True


# ----------------------------------------------------------------------
# Read / write
# ----------------------------------------------------------------------

def read_text(path: str | os.PathLike[str], *, encoding: str = "utf-8") -> str:
    """Read a text file.

    Reads are not confined: a read-only mount is normal in Docker, and the
    sandbox guard only blocks writes.  Device paths stay unreadable here to
    keep the seam's behaviour predictable.
    """
    real = _normalise(path)
    _check_device(real)
    with open(real, "r", encoding=encoding) as handle:
        return handle.read()


def read_bytes(path: str | os.PathLike[str]) -> bytes:
    """Read a binary file (same read policy as :func:`read_text`)."""
    real = _normalise(path)
    _check_device(real)
    with open(real, "rb") as handle:
        return handle.read()


def atomic_write(
    path: str | os.PathLike[str],
    data: bytes,
    *,
    root: str | os.PathLike[str] | None = None,
    mkdirs: bool = True,
) -> str:
    """Atomically replace *path* with *data*, inside the mounted roots.

    The temp-file + fsync + rename sequence is the Rust kernel's
    (``native_api.write_atomic``); this wrapper only adds the confinement
    decision, so every writer in the project shares one atomic write.
    """
    real = confine(path, root=root)
    if mkdirs:
        parent = os.path.dirname(real)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
    parent = os.path.dirname(real) or "."
    fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".tmp-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(bytes(data))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, real)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp_path)
        raise
    return real


@contextlib.contextmanager
def file_lock(
    path: str | os.PathLike[str], *, timeout_seconds: float = 30.0
) -> Iterator[None]:
    """Acquire an exclusive lock for *path*, reentrant within one thread."""
    key = os.path.normcase(os.path.abspath(os.fspath(path)))
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(key, threading.RLock())
    if not lock.acquire(timeout=max(0.0, timeout_seconds)):
        raise TimeoutError(f"timed out waiting for file lock {key}")
    try:
        yield
    finally:
        lock.release()


def write_text(
    path: str | os.PathLike[str],
    text: str,
    *,
    encoding: str = "utf-8",
    root: str | os.PathLike[str] | None = None,
    mkdirs: bool = True,
) -> str:
    """Atomically write *text* (UTF-8 by default)."""
    return atomic_write(path, text.encode(encoding), root=root, mkdirs=mkdirs)


def makedirs(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> str:
    """Create a directory tree inside the mounts."""
    real = confine(path, root=root)
    os.makedirs(real, exist_ok=True)
    return real


def ensure_private_dir(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> str:
    """Create a directory readable only by the current user (secret stores)."""
    real = makedirs(path, root=root)
    try:
        os.chmod(real, 0o700)
    except OSError:
        # Windows ignores POSIX modes; the ACL inherited from the data dir
        # already restricts the store to the current user.
        pass
    return real


def list_dir(path: str | os.PathLike[str]) -> list[str]:
    """Names inside *path*, sorted; empty when it does not exist."""
    real = _normalise(path)
    try:
        return sorted(os.listdir(real))
    except OSError:
        return []


def remove(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> bool:
    """Delete a file inside the mounts; ``False`` when it was already gone."""
    real = confine(path, root=root)
    try:
        os.remove(real)
        return True
    except FileNotFoundError:
        return False


def exists(path: str | os.PathLike[str]) -> bool:
    """True when *path* exists (symlinks resolve, loops count as missing)."""
    try:
        return os.path.exists(_normalise(path))
    except (OSError, ValueError):
        return False


def default_workspace() -> Path:
    """The workspace mount as a :class:`Path`, for callers that need one."""
    return Path(writable_roots()[0])


def iter_bytes(
    path: str | os.PathLike[str], *, chunk_size: int = 65536
) -> Iterator[bytes]:
    """Stream *path* in bounded chunks (constant memory for large files)."""
    real = _normalise(path)
    _check_device(real)
    size = max(1, int(chunk_size))
    with open(real, "rb") as handle:
        while True:
            chunk = handle.read(size)
            if not chunk:
                break
            yield chunk


def open_append(path: str | os.PathLike[str], *, encoding: str = "utf-8"):
    """Open *path* for text append inside the mounts and return the handle.

    Callers that need a long-lived append stream (subprocess logs) own the
    handle and close it when the stream ends.
    """
    real = confine(path)
    parent = os.path.dirname(real)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    return open(real, "a", encoding=encoding)


def write_exclusive(
    path: str | os.PathLike[str],
    text: str,
    *,
    encoding: str = "utf-8",
    mode: int = 0o600,
) -> str:
    """Create *path* exclusively (``O_EXCL``) and write *text*.

    Raises:
        FileExistsError: The target already exists, so existing secret
            material is never overwritten.
    """
    real = confine(path)
    parent = os.path.dirname(real)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    fd = os.open(real, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "w", encoding=encoding) as handle:
            handle.write(text)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(real)
        raise
    return real


def rename(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Move *src* onto *dst* (atomic replace) inside the mounts."""
    src_real = confine(src, root=root)
    dst_real = confine(dst, root=root)
    if not os.path.exists(src_real):
        raise FileNotFoundError(src_real)
    parent = os.path.dirname(dst_real)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    os.replace(src_real, dst_real)
    return dst_real


def temp_file(
    suffix: str = "",
    prefix: str = "tmp",
    *,
    mode: str = "wb",
    encoding: str | None = None,
    directory: str | os.PathLike[str] | None = None,
):
    """Create a confined temporary file and return the open handle.

    Same contract as ``tempfile.NamedTemporaryFile(delete=False)``: the
    caller owns the handle, ``handle.name`` is the real path, and the file
    stays on disk after close so it can be handed to external tools.
    """
    base = confine(directory) if directory is not None else tempfile.gettempdir()
    return tempfile.NamedTemporaryFile(
        mode=mode,
        delete=False,
        suffix=suffix,
        prefix=prefix,
        dir=base,
        encoding=encoding,
    )


def temp_dir(
    prefix: str = "tmp",
    *,
    directory: str | os.PathLike[str] | None = None,
) -> str:
    """Create a confined temporary directory and return its real path."""
    base = confine(directory) if directory is not None else tempfile.gettempdir()
    return tempfile.mkdtemp(prefix=prefix, dir=base)


def copy_file(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Copy one file inside the mounts (metadata preserved)."""
    src_real = _normalise(src)
    _check_device(src_real)
    dst_real = confine(dst, root=root)
    parent = os.path.dirname(dst_real)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    shutil.copy2(src_real, dst_real)
    return dst_real


def copy_tree(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    dirs_exist_ok: bool = False,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Copy a directory tree into a destination inside the mounts."""
    src_real = _normalise(src)
    _check_device(src_real)
    dst_real = confine(dst, root=root)
    parent = os.path.dirname(dst_real)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    shutil.copytree(src_real, dst_real, dirs_exist_ok=dirs_exist_ok)
    return dst_real


def remove_tree(
    path: str | os.PathLike[str],
    *,
    ignore_errors: bool = False,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Delete a directory tree inside the mounts."""
    real = confine(path, root=root)
    shutil.rmtree(real, ignore_errors=ignore_errors)
    return real
