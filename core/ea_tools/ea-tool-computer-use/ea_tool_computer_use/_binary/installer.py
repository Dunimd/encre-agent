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

"""Materialise the vendored ``agent-desktop`` executable for this host.

The wheel ships binaries inside the package directory, which is usually
read-only (``site-packages``) and — importantly — loses the executable bit
because ``zip`` does not preserve POSIX modes.  Running ``agent-desktop`` from
its packaged location would therefore fail with ``EACCES`` on macOS and Linux.

The installer solves both problems: it verifies the packaged files against the
CI-generated SHA-256 index, copies them into a versioned directory under the
runtime data root, marks them executable, and swaps the directory in
atomically.  A directory-based lock keeps concurrent sessions from racing on
the first call.

Every failure raised here is a `BinaryUnavailableError` so the tool layer can
surface one actionable message instead of a traceback.
"""

import hashlib
import json
import os
import time
from pathlib import Path

from ea_tool_computer_use._binary import manifest
from encre.pluginapi.fs import copy_file, iter_bytes, makedirs, read_text, remove_tree, rename, write_text
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

#: Sentinel file written into an installed directory; records what was verified.
_STAMP = ".installed.json"

#: Maximum time to wait for another process to finish installing, in seconds.
_LOCK_TIMEOUT = 120.0

#: Sleep interval between lock-acquisition polls, in seconds.
_LOCK_POLL = 0.05


class BinaryUnavailableError(RuntimeError):
    """Raised when the agent-desktop executable cannot be located or materialised."""


def _sha256(path: Path) -> str:
    """Return the hexadecimal SHA-256 digest of ``path``.

    The file is streamed in bounded chunks so arbitrarily large artifacts do
    not have to be held in memory.
    """
    digest = hashlib.sha256()
    for chunk in iter_bytes(path, chunk_size=65536):
        digest.update(chunk)
    return digest.hexdigest()


def _expected_hashes(key: str) -> dict[str, str]:
    """Return the ``{filename: sha256}`` mapping for ``key`` from the CI index.

    Returns:
        The recorded digests, or an empty mapping when the package carries no
        index (a source checkout).  An empty mapping means verification is
        skipped and only the presence of files is checked.
    """
    index = manifest.load_index()
    platforms = index.get("platforms") or {}
    entry = platforms.get(key) or {}
    if not isinstance(entry, dict):
        return {}
    return {str(name): str(digest) for name, digest in entry.items()}


def _source_dir(key: str) -> Path:
    """Return the packaged directory holding ``key``'s binaries."""
    return manifest.vendor_root() / key


def _target_dir(key: str) -> Path:
    """Return the writable, installed directory for ``key``'s binaries."""
    return manifest.install_root() / key


def _is_installed(key: str, expected: dict[str, str]) -> bool:
    """Return True when ``key`` is already installed and still valid.

    An installation counts as valid only if its stamp file parses, names the
    current upstream version, matches the expected digests, and every
    advertised artifact is still present.
    """
    target = _target_dir(key)
    stamp = target / _STAMP
    if not stamp.is_file():
        return False
    try:
        recorded = json.loads(read_text(stamp))
    except (OSError, ValueError):
        return False
    if recorded.get("version") != manifest.UPSTREAM_VERSION:
        return False
    if expected and recorded.get("hashes") != expected:
        # The packaged artifact changed (an upgrade) — reinstall over it.
        return False
    return all((target / name).is_file() for name in manifest.ARTIFACT_FILES[key])


class _DirLock:
    """Cross-platform advisory lock built on atomic directory creation.

    ``os.mkdir`` fails atomically when the target already exists, which gives
    mutual exclusion without ``fcntl``/``msvcrt`` platform branches.  Stale
    locks left behind by a crashed process are reclaimed once they are older
    than ``_LOCK_TIMEOUT``.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._held = False

    def __enter__(self) -> _DirLock:
        deadline = time.monotonic() + _LOCK_TIMEOUT
        makedirs(self._path.parent)
        while True:
            try:
                self._path.mkdir()
                self._held = True
                return self
            except FileExistsError:
                if time.monotonic() > deadline or self._is_stale():
                    remove_tree(self._path, ignore_errors=True)
                    continue
                time.sleep(_LOCK_POLL)

    def __exit__(self, *_exc: object) -> None:
        if self._held:
            remove_tree(self._path, ignore_errors=True)
            self._held = False

    def _is_stale(self) -> bool:
        try:
            return (time.time() - self._path.stat().st_mtime) > _LOCK_TIMEOUT
        except OSError:
            return False


def _install(key: str, expected: dict[str, str]) -> Path:
    """Copy, verify and activate ``key``'s binaries; return the executable.

    Files are copied into a sibling staging directory first, hashed against the
    index there, and chmod'd executable; only then is the staging directory
    renamed into place, with any previous install retired beside it.  A partial
    or corrupt copy therefore never becomes the active install.
    """
    source = _source_dir(key)
    names = manifest.ARTIFACT_FILES[key]

    missing = [name for name in names if not (source / name).is_file()]
    if missing:
        raise BinaryUnavailableError(
            f"computer-use is missing its packaged agent-desktop build for "
            f"{key}: {', '.join(missing)}. This wheel was built without the "
            "CI artifact step — reinstall the plugin from the marketplace, or "
            f"set {manifest.ENV_BINARY} for local development."
        )

    install_root = manifest.install_root()
    makedirs(install_root)
    staging = install_root / f".{key}.tmp-{os.getpid()}"
    remove_tree(staging, ignore_errors=True)
    makedirs(staging)

    verified: dict[str, str] = {}
    try:
        for name in names:
            copy_file(source / name, staging / name)
            digest = _sha256(staging / name)
            if expected and name in expected and digest != expected[name]:
                raise BinaryUnavailableError(
                    f"agent-desktop {key}/{name} failed integrity verification "
                    f"(expected {expected[name]}, got {digest}). The packaged "
                    "binary is corrupt; reinstall the plugin."
                )
            verified[name] = digest
            if os.name != "nt":
                # zip lost the mode; the CLI must be executable.
                mode = (staging / name).stat().st_mode
                (staging / name).chmod(mode | 0o755)
    except Exception:
        remove_tree(staging, ignore_errors=True)
        raise

    write_text(
        staging / _STAMP,
        json.dumps(
            {
                "version": manifest.UPSTREAM_VERSION,
                "platform": key,
                "hashes": verified,
            },
            indent=2,
        ),
    )

    target = _target_dir(key)
    retired = install_root / f".{key}.old-{os.getpid()}"
    remove_tree(retired, ignore_errors=True)
    try:
        if target.exists():
            rename(target, retired)
        rename(staging, target)
    except OSError as exc:
        remove_tree(staging, ignore_errors=True)
        raise BinaryUnavailableError(f"could not activate agent-desktop in {target}: {exc}") from exc
    finally:
        remove_tree(retired, ignore_errors=True)

    logger.info(
        "installed agent-desktop %s for %s at %s",
        manifest.UPSTREAM_VERSION,
        key,
        target,
    )
    return target / names[0]


def ensure_binary(force: bool = False) -> Path:
    """Return a runnable ``agent-desktop`` executable for this host.

    Args:
        force: Reinstall even when a valid installed copy is present.

    Returns:
        Absolute path to the executable.

    Raises:
        UnsupportedPlatformError: This OS/arch has no upstream build.
        BinaryUnavailableError: The artifact is absent, corrupt, or not installable.
    """
    override = manifest.environment_binary()
    if override is not None:
        if not override.is_file():
            raise BinaryUnavailableError(f"{manifest.ENV_BINARY} points at {override}, which does not exist.")
        return override

    key = manifest.platform_key()
    expected = _expected_hashes(key)

    if not force and _is_installed(key, expected):
        return _target_dir(key) / manifest.ARTIFACT_FILES[key][0]

    lock = manifest.install_root() / ".install.lock"
    with _DirLock(lock):
        # Another process may have finished while we waited for the lock.
        if not force and _is_installed(key, expected):
            return _target_dir(key) / manifest.ARTIFACT_FILES[key][0]
        return _install(key, expected)


def describe() -> dict:
    """Return a diagnostic snapshot used by the tool's ``status`` action.

    Returns:
        A mapping with the upstream pin, the resolved platform key (empty when
        unsupported), any environment override, the installed directory, and
        whether the package carries a CI artifact index.
    """
    try:
        key = manifest.platform_key()
        error = ""
    except manifest.UnsupportedPlatform as exc:
        key, error = "", str(exc)

    override = manifest.environment_binary()
    installed = _target_dir(key) if key else None
    return {
        "upstream": {
            "repo": manifest.UPSTREAM_REPO,
            "tag": manifest.UPSTREAM_TAG,
            "version": manifest.UPSTREAM_VERSION,
            "license": manifest.UPSTREAM_LICENSE,
        },
        "platform_key": key,
        "unsupported_reason": error,
        "override": str(override) if override else "",
        "installed_path": str(installed) if installed and installed.is_dir() else "",
        "has_index": bool(manifest.load_index()),
        "install_root": str(manifest.install_root()),
    }
