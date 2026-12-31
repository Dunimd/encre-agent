#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# Licensed under the Apache License, Version 2.0.

from __future__ import annotations

__doc__ = """Directory, copy/move and temp-file primitives of the filesystem seam.

Re-exported verbatim from :mod:`encre.capabilities.fs` so ``fs.mkdirs``,
``fs.remove_tree`` etc. keep working; all root confinement and device checks
still resolve through ``encre.capabilities.fs`` at call time.
"""


import contextlib
import os
import secrets
import shutil
import tempfile
from collections.abc import Iterable, Iterator
from pathlib import Path

import encre.capabilities.fs as _fs
from encre.logging_config import get_logger

logger = get_logger("encre.capabilities.fs")


def _makedirs_parent(parent: str) -> None:
    """Create *parent* via native dir helper when present, else ``os.makedirs``."""
    native_makedirs = getattr(os, "_fs_dir_makedirs", None)
    if callable(native_makedirs):
        native_makedirs(parent, exist_ok=True)
    else:
        os.makedirs(parent, exist_ok=True)


def makedirs(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> str:
    """Create a directory tree inside the mounts."""
    real = _fs.confine(path, root=root)
    os.makedirs(real, exist_ok=True)
    return real


def ensure_private_dir(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> str:
    """Create a directory readable only by the current user (secret stores)."""
    real = makedirs(path, root=root)
    try:
        os.chmod(real, 0o700)
    except OSError as exc:
        # Windows ignores POSIX modes; the ACL inherited from the data dir
        # already restricts the store to the current user.
        logger.debug("private dir chmod skipped for %s: %s", real, exc)
    return real


def list_dir(path: str | os.PathLike[str]) -> list[str]:
    """Names inside *path*, sorted; empty when it does not exist."""
    real = _fs._normalise(path)
    try:
        return sorted(os.listdir(real))
    except OSError:
        return []


def remove(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> bool:
    """Delete a file inside the mounts; ``False`` when it was already gone."""
    real = _fs.confine(path, root=root)
    try:
        os.remove(real)
        return True
    except FileNotFoundError:
        return False


def remove_dir(path: str | os.PathLike[str], *, root: str | os.PathLike[str] | None = None) -> bool:
    """Remove an empty directory inside the mounts (``False`` when missing).

    Non-empty directories raise :class:`OSError`, exactly like ``os.rmdir``,
    so callers that preserve conflicting contents keep that behaviour.
    """
    real = _fs.confine(path, root=root)
    try:
        os.rmdir(real)
        return True
    except FileNotFoundError:
        return False


def exists(path: str | os.PathLike[str]) -> bool:
    """True when *path* exists (symlinks resolve, loops count as missing)."""
    try:
        return os.path.exists(_fs._normalise(path))
    except (OSError, ValueError):
        return False


def default_workspace() -> Path:
    """The workspace mount as a :class:`Path`, for callers that need one."""
    return Path(_fs.writable_roots()[0])


def iter_bytes(path: str | os.PathLike[str], *, chunk_size: int = 65536) -> Iterator[bytes]:
    """Stream *path* in bounded chunks (constant memory for large files)."""
    real = _fs._normalise(path)
    _fs._check_device(real)
    size = max(1, int(chunk_size))
    with open(real, "rb") as handle:
        while True:
            chunk = handle.read(size)
            if not chunk:
                break
            yield chunk


def open_append(
    path: str | os.PathLike[str],
    *,
    encoding: str = "utf-8",
    newline: str | None = "",
    root: str | os.PathLike[str] | None = None,
    roots: Iterable[str | os.PathLike[str]] | None = None,
):
    """Open *path* for text append inside the mounts and return the handle.

    Newline translation is disabled by default so appended content is
    byte-identical on Windows, macOS and Linux.  Callers that need a
    long-lived append stream (subprocess logs) own the handle and close it
    when the stream ends.  ``root``/``roots`` forward to :func:`fs.confine`
    for dedicated trust-store files whose parent is outside default mounts.
    """
    real = _fs.confine(path, root=root, roots=roots)
    parent = os.path.dirname(real)
    if parent and not os.path.isdir(parent):
        _makedirs_parent(parent)
    return open(real, "a", encoding=encoding, newline=newline)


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
    real = _fs.confine(path)
    parent = os.path.dirname(real)
    if parent and not os.path.isdir(parent):
        _makedirs_parent(parent)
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
    src_real = _fs.confine(src, root=root)
    dst_real = _fs.confine(dst, root=root)
    if not os.path.exists(src_real):
        raise FileNotFoundError(src_real)
    parent = os.path.dirname(dst_real)
    if parent and not os.path.isdir(parent):
        _makedirs_parent(parent)
    _fs._replace_with_retry(src_real, dst_real)
    return dst_real


_TEMP_MAX_ATTEMPTS = 64


class _TempFileHandle:
    """Minimal owned temp-file handle with ``.name`` like NamedTemporaryFile."""

    def __init__(self, file: object, name: str) -> None:
        self._file = file
        self.name = name

    def __enter__(self) -> _TempFileHandle:
        self._file.__enter__()  # type: ignore[attr-defined]
        return self

    def __exit__(self, *exc: object) -> object:
        return self._file.__exit__(*exc)  # type: ignore[attr-defined]

    def __iter__(self) -> object:
        return iter(self._file)  # type: ignore[arg-type]

    def __next__(self) -> object:
        return next(self._file)  # type: ignore[call-overload]

    def __getattr__(self, name: str) -> object:
        return getattr(self._file, name)


def _temp_path(base: str, prefix: str, suffix: str = "") -> str:
    return os.path.join(base, f"{prefix}{secrets.token_hex(4)}{suffix}")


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
    stays on disk after close so it can be handed to external tools.  Unlike
    stdlib ``tempfile`` on Windows, non-collision ``OSError`` denials are
    raised immediately instead of retrying ``TMP_MAX`` (10,000) times.
    """
    base = _fs.confine(directory) if directory is not None else tempfile.gettempdir()
    _fs._precheck_write_parent(base, base)
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if "b" in mode and hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    for _ in range(_TEMP_MAX_ATTEMPTS):
        path = _temp_path(base, prefix, suffix)
        try:
            fd = os.open(path, flags, 0o600)
        except FileExistsError:
            continue
        file = os.fdopen(fd, mode, encoding=encoding if "b" not in mode else None)
        return _TempFileHandle(file, path)
    raise FileExistsError(f"no usable temporary file name found in {base}")


def temp_dir(
    prefix: str = "tmp",
    *,
    directory: str | os.PathLike[str] | None = None,
) -> str:
    """Create a confined temporary directory and return its real path."""
    base = _fs.confine(directory) if directory is not None else tempfile.gettempdir()
    # Guard denials are deterministic; fail before any stdlib retry loop.
    _fs._precheck_write_parent(base, base)
    for _ in range(_TEMP_MAX_ATTEMPTS):
        path = _temp_path(base, prefix)
        try:
            os.mkdir(path, 0o700)
        except FileExistsError:
            continue
        return os.path.abspath(path)
    raise FileExistsError(f"no usable temporary directory name found in {base}")


def copy_file(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Copy one file inside the mounts (metadata preserved)."""
    src_real = _fs._normalise(src)
    _fs._check_device(src_real)
    dst_real = _fs.confine(dst, root=root)
    parent = os.path.dirname(dst_real)
    if parent and not os.path.isdir(parent):
        _makedirs_parent(parent)
    shutil.copy2(src_real, dst_real)
    return dst_real


def copy_tree(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    dirs_exist_ok: bool = False,
    ignore=None,
    symlinks: bool = False,
    ignore_dangling_symlinks: bool = False,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Copy a directory tree into a destination inside the mounts.

    ``ignore``, ``symlinks`` and ``ignore_dangling_symlinks`` mirror
    :func:`shutil.copytree` so callers with filtering or link-preserving
    requirements use the same seam as plain copies.
    """
    src_real = _fs._normalise(src)
    _fs._check_device(src_real)
    dst_real = _fs.confine(dst, root=root)
    parent = os.path.dirname(dst_real)
    if parent and not os.path.isdir(parent):
        _makedirs_parent(parent)
    shutil.copytree(
        src_real,
        dst_real,
        dirs_exist_ok=dirs_exist_ok,
        ignore=ignore,
        symlinks=symlinks,
        ignore_dangling_symlinks=ignore_dangling_symlinks,
    )
    return dst_real


def move(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Move a file or directory inside the mounts.

    Matches :func:`shutil.move` semantics (an existing directory *dst* gains
    the source as a child; cross-device moves fall back to copy + delete), so
    callers that used ``shutil.move`` keep identical behaviour on every
    platform while staying confined to the writable roots.
    """
    src_real = _fs.confine(src, root=root)
    dst_real = _fs.confine(dst, root=root)
    if not os.path.exists(src_real):
        raise FileNotFoundError(src_real)
    parent = os.path.dirname(dst_real)
    if parent and not os.path.isdir(parent):
        _makedirs_parent(parent)
    return shutil.move(src_real, dst_real)


def remove_tree(
    path: str | os.PathLike[str],
    *,
    ignore_errors: bool = False,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Delete a directory tree inside the mounts."""
    real = _fs.confine(path, root=root)
    shutil.rmtree(real, ignore_errors=ignore_errors)
    return real
