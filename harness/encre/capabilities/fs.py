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

from __future__ import annotations

__doc__ = """Filesystem seam: the only way the agent writes to disk.

Docker gives a container a read-only root filesystem plus a small set of
mounted writable volumes; a process cannot escape those mounts because the
kernel rejects the syscall.  This module is the Python-side equivalent and
the *single* implementation of disk access for everything the model or a
plugin can reach:

* **Writable roots.**  Writes are allowed only under an explicitly mounted
  root (workspace, data dir, temp).  Everything else -- ``/etc``,
  ``C:\\Windows``, another project -- is read-only by omission.  Per-task
  scopes can bind their own roots via :func:`use_roots` (a ``ContextVar``),
  so concurrent sub-agents never overwrite each other's mount table.
* **Escape-proof confinement.**  A path is resolved with ``realpath`` before
  the root check, so ``..`` traversal, symlinks, junctions and reparse
  points resolve to their real target and are rejected when they land
  outside the roots.  Existing files with ``st_nlink > 1`` are rejected for
  writes: a hardlink planted inside the workspace must not become a handle
  on a file outside it.
* **Device namespace.**  ``/dev``, ``/proc``, ``/sys`` and the Windows
  ``\\\\.\\`` device namespace are never writable, so a crafted path cannot
  turn a file write into a device or kernel write.
* **One atomic write.**  :func:`atomic_write` is the single temp-file +
  ``fsync`` + rename implementation for the whole project (base, product and
  plugins); no module carries its own copy.

The runtime counterpart lives in :mod:`encre.sandbox.guard`, which audits
every raw ``open``/``os.remove``/``os.rename`` and denies calls whose caller
is not a privileged seam.  This module is privileged by construction; code
elsewhere must call it rather than ``open``.
"""


import contextlib
import errno
import os
import sys
import tempfile
import threading
import time
from collections.abc import Iterable, Iterator
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.capabilities.fs_guard import (
    _active_guard_policy,
    _normcase,
    _normalise,
    _within,
    is_safe_plugin_write_root,
    protected_plugin_write_reason,
)

logger = get_logger(__name__)

__all__ = [
    "FsDenied",
    "add_root",
    "atomic_write",
    "confine",
    "copy_file",
    "compute_diff",
    "copy_tree",
    "ensure_private_dir",
    "exists",
    "file_lock",
    "file_size",
    "is_dir",
    "is_file",
    "is_safe_plugin_write_root",
    "is_writable",
    "iter_bytes",
    "protected_plugin_write_reason",
    "list_dir",
    "makedirs",
    "move",
    "open_append",
    "read_bytes",
    "read_text",
    "remove",
    "remove_dir",
    "remove_root",
    "remove_tree",
    "rename",
    "set_roots",
    "temp_dir",
    "temp_file",
    "use_roots",
    "writable_roots",
    "write_bytes",
    "write_exclusive",
    "write_text",
]


class FsDenied(PermissionError):
    """Raised when a path escapes the mounted writable roots."""


_DENIED_WRITE_PREFIXES: tuple[str, ...] = (
    "/dev/",
    "/proc/",
    "/sys/",
    "/dev/fd/",
    "/proc/self/fd/",
    "//./",
    "//?/globalroot",
)

_SYSTEM_READONLY: tuple[str, ...] = (
    "/etc/",
    "/bin/",
    "/sbin/",
    "/usr/",
    "/boot/",
    "/root/",
    "/system/",
    "/library/",
    "/private/etc/",
    "c:/windows/",
    "c:/program files/",
    "c:/program files (x86)/",
)

_WINDOWS_DEVICE_NAMES = {
    "AUX",
    "COM1",
    "COM2",
    "COM3",
    "COM4",
    "COM5",
    "COM6",
    "COM7",
    "COM8",
    "COM9",
    "CON",
    "LPT1",
    "LPT2",
    "LPT3",
    "LPT4",
    "LPT5",
    "LPT6",
    "LPT7",
    "LPT8",
    "LPT9",
    "NUL",
    "PRN",
}

# Process-wide default mount table; per-task scopes override via _ROOTS_VAR.
_ROOTS: list[str] = []
_ROOTS_LOCK = threading.RLock()
_ROOTS_VAR: ContextVar[tuple[str, ...] | None] = ContextVar(
    "encre_fs_writable_roots", default=None
)


class _LockState:
    """Per-path lock state: a thread reentrant guard over one OS lock."""

    __slots__ = ("rlock", "depth", "handle")

    def __init__(self) -> None:
        self.rlock = threading.RLock()
        self.depth = 0
        self.handle: Any = None


_LOCKS: dict[str, _LockState] = {}
_LOCKS_GUARD = threading.Lock()


def _default_roots() -> list[str]:
    from encre.storage.io import local_path

    roots: list[str] = []
    env_workspace = os.environ.get("ENCRE_WORKSPACE", "").strip()
    roots.append(env_workspace or os.getcwd())
    host_root = local_path("")
    if host_root is not None:
        roots.append(str(host_root))
    roots.append(tempfile.gettempdir())
    return roots


def writable_roots() -> tuple[str, ...]:
    """Currently mounted writable roots, resolved to real paths.

    Returns the calling async task's scoped roots when inside ``use_roots``,
    otherwise the process-wide mount table.
    """
    scoped = _ROOTS_VAR.get()
    if scoped is not None:
        return tuple(scoped)
    with _ROOTS_LOCK:
        if not _ROOTS:
            _ROOTS.extend(_normalise(p) for p in _default_roots())
        return tuple(_ROOTS)


def set_roots(paths: Iterable[str | os.PathLike[str]]) -> None:
    """Replace the process-wide writable mount table.

    Passing an empty iterable mounts nothing writable (strictest posture).
    Prefer :func:`use_roots` for per-task / concurrent isolation so sibling
    async tasks do not mutate the shared mount table.
    """
    roots = [_normalise(p) for p in paths]
    with _ROOTS_LOCK:
        _ROOTS[:] = roots
    logger.debug("writable roots: {}", roots)


@contextlib.contextmanager
def use_roots(
    paths: Iterable[str | os.PathLike[str]],
) -> Iterator[tuple[str, ...]]:
    """Bind writable roots for the current execution context only.

    The ``ContextVar`` token is restored on exit, so concurrent ``asyncio``
    tasks (and ``asyncio.to_thread`` workers inheriting the context) keep
    isolated mount tables without touching process-wide ``set_roots``.
    """
    normalized = tuple(_normalise(p) for p in paths)
    prev = _ROOTS_VAR.get()
    _ROOTS_VAR.set(normalized)
    try:
        yield normalized
    finally:
        _ROOTS_VAR.set(prev)


@contextlib.contextmanager
def _use_process_roots() -> Iterator[tuple[str, ...]]:
    """Temporarily ignore the task-scoped mount and use the process mount table.

    Used by the host guard boundary for trusted host-owned work (delegation
    engines, contract persistence) that must run outside a calling plugin's
    scoped writable roots.  The previous task scope is restored on exit.
    """
    token = _ROOTS_VAR.set(None)
    try:
        yield writable_roots()
    finally:
        _ROOTS_VAR.reset(token)


def add_root(path: str | os.PathLike[str]) -> bool:
    """Mount one additional directory writable for this process.

    Used when the user opens a workspace outside the cwd: the product calls
    this with the picked project folder so subsequent writes stay inside a
    declared root.  Returns ``True`` when the mount was newly added.

    Raises:
        FsDenied: *path* resolves to a device namespace or system path.
    """
    real = _normalise(path)
    _check_device(real)
    with _ROOTS_LOCK:
        if not _ROOTS:
            _ROOTS.extend(_normalise(p) for p in _default_roots())
        if any(_within(real, mount) for mount in _ROOTS):
            return False
        _ROOTS.append(real)
    logger.debug("mounted extra root: {}", real)
    return True


def remove_root(path: str | os.PathLike[str]) -> bool:
    """Unmount a previously added writable root; ``False`` when absent."""
    real = _normalise(path)
    with _ROOTS_LOCK:
        remaining = [mount for mount in _ROOTS if mount != real]
        removed = len(remaining) != len(_ROOTS)
        _ROOTS[:] = remaining
    return removed


def _check_device(path: str) -> None:
    """Reject device namespaces and OS system paths outright."""
    folded = _normcase(path)
    if sys.platform == "darwin":
        folded = folded.lower()
    for prefix in _DENIED_WRITE_PREFIXES:
        if folded.startswith(prefix):
            raise FsDenied(f"refusing to touch device namespace: {path}")
    for prefix in _SYSTEM_READONLY:
        if folded.startswith(prefix):
            raise FsDenied(f"refusing to write system path: {path}")
    if os.name == "nt":
        for part in folded.split("/"):
            stem = part.split(".", 1)[0].upper()
            if stem in _WINDOWS_DEVICE_NAMES:
                raise FsDenied(f"refusing to touch Windows device: {path}")


def _precheck_write_parent(parent: str, target: str) -> None:
    """Fail before ``mkstemp`` when an active guard policy denies the write.

    ``tempfile.mkstemp`` retries ``PermissionError`` up to ``TMP_MAX`` (10,000)
    times on Windows when the directory looks writable to ``os.access``; a
    guard denial is deterministic, so check before the first syscall loop.
    """
    policy = _active_guard_policy()
    if policy is None:
        return
    reason = protected_plugin_write_reason(target) or protected_plugin_write_reason(parent)
    if reason:
        raise FsDenied(f"{reason}: {target}")
    if not any(_within(parent, str(mount)) for mount in policy.writable_roots):
        raise FsDenied(f"write parent outside writable roots: {parent}")
    if policy.plugin_root and not _within(parent, str(policy.plugin_root)):
        raise FsDenied(f"write parent outside plugin root: {parent}")


def confine(
    path: str | os.PathLike[str],
    *,
    root: str | os.PathLike[str] | None = None,
    roots: Iterable[str | os.PathLike[str]] | None = None,
) -> str:
    """Resolve *path* and assert it is writable under a mounted root.

    Args:
        path: Candidate path; relative paths resolve against ``cwd``.
        root: Optional additional root the path must stay inside (a plugin
            confined to its own directory, for example).  It is checked in
            addition to the mount table, never instead of it.
        roots: Optional explicit writable mount tuple overriding
            :func:`writable_roots` for this check (used by sandbox policy).

    Returns:
        The resolved absolute path, safe to write.

    Raises:
        FsDenied: The path escapes the mounts, targets a device/system path,
            or is a hardlink pointing outside its root.
    """
    real = _normalise(path)
    _check_device(real)
    mounts = (
        tuple(_normalise(r) for r in roots)
        if roots is not None
        else writable_roots()
    )
    if not any(_within(real, mount) for mount in mounts):
        raise FsDenied(f"path outside writable roots: {real}")
    if root is not None and not _within(real, _normalise(root)):
        raise FsDenied(f"path outside plugin root: {real}")
    try:
        st = os.stat(real)
    except OSError:
        return real
    if os.path.isfile(real) and getattr(st, "st_nlink", 1) > 1:
        raise FsDenied(f"refusing to write hardlinked file: {real}")
    return real


def is_writable(
    path: str | os.PathLike[str],
    *,
    root: str | os.PathLike[str] | None = None,
) -> bool:
    """Non-raising :func:`confine` used by policy checks and the UI."""
    try:
        confine(path, root=root)
        return True
    except (FsDenied, OSError):
        return False


def read_text(
    path: str | os.PathLike[str], encoding: str = "utf-8"
) -> str:
    """Read a text file.

    Outside an active ``sandbox.guard`` scope, reads are not confined (a
    read-only mount is normal in Docker); inside an active plugin guard scope
    the audit hook additionally denies reading host credential stores and
    private keys (``.ssh``/``.aws``/``.env``/``*.key``) outside the plugin's own
    root.  Device paths stay unreadable here in every scope.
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


def is_file(path: str | os.PathLike[str]) -> bool:
    """True when *path* resolves to an existing regular file."""
    try:
        return os.path.isfile(_normalise(path))
    except (OSError, ValueError):
        return False


def is_dir(path: str | os.PathLike[str]) -> bool:
    """True when *path* resolves to an existing directory."""
    try:
        return os.path.isdir(_normalise(path))
    except (OSError, ValueError):
        return False


def file_size(path: str | os.PathLike[str]) -> int:
    """Size of *path* in bytes (raises ``OSError`` when missing or unreadable)."""
    real = _normalise(path)
    _check_device(real)
    return os.path.getsize(real)


def compute_diff(before: str, after: str) -> str:
    """Unified diff body between two text snapshots (headerless hunks)."""
    from encre import native_api as _native

    return _native.compute_diff(before, after)


def _clear_stray_directory(dst: str) -> None:
    if not os.path.isdir(dst):
        return
    try:
        os.rmdir(dst)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise IsADirectoryError(
            errno.EISDIR,
            f"cannot write {dst!r}: blocked by a non-empty directory",
        ) from exc


def _replace_with_retry(src: str, dst: str, *, attempts: int = 10) -> None:
    """``os.replace`` tolerating Windows transient AV/indexer locks."""
    _clear_stray_directory(dst)
    for attempt in range(attempts):
        try:
            Path(src).replace(dst)
            return
        except PermissionError as exc:
            # Sandbox guard denials are deterministic, never AV lock contention.
            if type(exc).__name__ == "SandboxViolation" or exc.__class__.__module__.startswith("encre.sandbox"):
                raise
            if attempt == attempts - 1:
                raise
            time.sleep(min(0.02 * (attempt + 1), 0.1))


def _fsync_directory(path: str) -> None:
    """Best-effort ``fsync`` on the parent directory for crash durability."""
    if os.name == "nt":
        return
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError as exc:
        logger.debug("directory fsync skipped for %s: %s", path, exc)
    finally:
        os.close(fd)


def atomic_write(
    path: str | os.PathLike[str],
    data: bytes,
    *,
    root: str | os.PathLike[str] | None = None,
    mkdirs: bool = True,
    mode: int | None = None,
) -> str:
    """Atomically replace *path* with *data*, inside the mounted roots.

    The one temp-file + ``fsync`` + rename implementation in the project:
    the temp file is created beside the target, synced, then moved onto it
    with transient-lock retries.  ``mode`` optionally restricts the new
    file's permissions before it becomes visible.
    """
    real = confine(path, root=root)
    if mkdirs:
        parent = os.path.dirname(real)
        if parent and not os.path.isdir(parent):
            _precheck_write_parent(parent, real)
            os.makedirs(parent, exist_ok=True)
    parent = os.path.dirname(real) or "."
    _precheck_write_parent(parent, real)
    fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".tmp-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(bytes(data))
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            with contextlib.suppress(OSError):
                os.chmod(tmp_path, mode)
        _replace_with_retry(tmp_path, real)
        _fsync_directory(parent)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp_path)
        raise
    return real


def _acquire_os_lock(handle: Any, lock_path: str, timeout_seconds: float) -> None:
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        if handle.read(1) == b"":
            handle.write(b"\x00")
            handle.flush()
        while True:
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"timed out acquiring file lock: {lock_path}") from None
                time.sleep(0.01)
    else:
        import fcntl

        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"timed out acquiring file lock: {lock_path}") from None
                time.sleep(0.01)


def _release_os_lock(handle: Any) -> None:
    with contextlib.suppress(Exception):
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextlib.contextmanager
def file_lock(
    path: str | os.PathLike[str], *, timeout_seconds: float = 30.0
) -> Iterator[None]:
    """Hold the single exclusive lock for *path* (thread- and process-wide).

    The lock is a sibling ``<path>.lock`` file guarded by an OS advisory
    lock, so it serialises both threads and processes and is released by the
    kernel on process exit.  Re-entrant within the owning thread.
    """
    key = os.path.normcase(_normalise(path))
    with _LOCKS_GUARD:
        state = _LOCKS.get(key)
        if state is None:
            state = _LockState()
            _LOCKS[key] = state
    if not state.rlock.acquire(timeout=max(0.0, timeout_seconds)):
        raise TimeoutError(f"timed out waiting for file lock {key}")
    try:
        if state.depth == 0:
            lock_path = confine(key + ".lock")
            parent = os.path.dirname(lock_path)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent, exist_ok=True)
            handle = open(lock_path, "a+b")
            try:
                _acquire_os_lock(handle, lock_path, timeout_seconds)
            except BaseException:
                handle.close()
                raise
            state.handle = handle
        state.depth += 1
        try:
            yield
        finally:
            state.depth -= 1
            if state.depth == 0 and state.handle is not None:
                handle = state.handle
                state.handle = None
                try:
                    _release_os_lock(handle)
                finally:
                    handle.close()
    finally:
        state.rlock.release()


def write_text(
    path: str | os.PathLike[str],
    text: str,
    *,
    encoding: str = "utf-8",
    root: str | os.PathLike[str] | None = None,
    mkdirs: bool = True,
) -> str:
    """Atomically write *text* (UTF-8 by default).

    Uses the same temp-file + fsync + replace sequence as :func:`atomic_write`,
    writing through ``Path.write_text(newline="")`` so no platform newline
    translation can alter the payload.
    """
    real = confine(path, root=root)
    if mkdirs:
        parent = os.path.dirname(real)
        if parent and not os.path.isdir(parent):
            _precheck_write_parent(parent, real)
            os.makedirs(parent, exist_ok=True)
    parent = os.path.dirname(real) or "."
    _precheck_write_parent(parent, real)
    fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".tmp-", suffix=".tmp")
    os.close(fd)
    try:
        Path(tmp_path).write_text(text, encoding=encoding, newline="")
        with open(tmp_path, "rb+") as handle:
            os.fsync(handle.fileno())
        _replace_with_retry(tmp_path, real)
        _fsync_directory(parent)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp_path)
        raise
    return real


def write_bytes(
    path: str | os.PathLike[str],
    data: bytes,
    *,
    root: str | os.PathLike[str] | None = None,
    mkdirs: bool = True,
    mode: int | None = None,
) -> str:
    """Atomically write *data* bytes (same contract as :func:`atomic_write`)."""
    return atomic_write(path, data, root=root, mkdirs=mkdirs, mode=mode)


# Directory/copy/temp primitives live in fs_dir.py and are re-exported here
# so encre.capabilities.fs remains the single public seam.
from encre.capabilities.fs_dir import (  # noqa: E402,F401
    copy_file,
    copy_tree,
    default_workspace,
    ensure_private_dir,
    exists,
    iter_bytes,
    list_dir,
    makedirs,
    move,
    open_append,
    remove,
    remove_dir,
    remove_tree,
    rename,
    temp_dir,
    temp_file,
    write_exclusive,
)
