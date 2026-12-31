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

__doc__ = """Writable-root guard helpers for :mod:`encre.capabilities.fs`.

Owns path normalisation helpers, the protected host-control subtrees, and
plugin write-root classification.  Kept separate from ``fs.py`` so the core
file-operation module stays within its size budget and policy logic has one
home.
"""


import os
import sys
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)


def _host_data_root() -> str:
    """Return the active host store's physical root, or ``""`` when non-local."""
    from encre.storage.io import local_path

    resolved = local_path("")
    return str(resolved) if resolved is not None else ""

__all__ = [
    "_active_guard_policy",
    "_normcase",
    "_normalise",
    "_within",
    "is_safe_plugin_write_root",
    "protected_plugin_write_reason",
    "winapi_createfile_writes",
]

_WINAPI_WRITE_ACCESS = (
    0x40000000  # GENERIC_WRITE
    | 0x10000000  # GENERIC_ALL
    | 0x0002  # FILE_WRITE_DATA
    | 0x0004  # FILE_APPEND_DATA
    | 0x0100  # FILE_WRITE_ATTRIBUTES
    | 0x00010000  # DELETE
    | 0x00040000  # WRITE_DAC
    | 0x00080000  # WRITE_OWNER
)


def winapi_createfile_writes(access: Any, disposition: Any) -> bool:
    """True when ``_winapi.CreateFile`` access/disposition requests write/create."""
    acc = access if isinstance(access, int) else 0
    disp = disposition if isinstance(disposition, int) else 0
    return bool(acc & _WINAPI_WRITE_ACCESS) or disp in (1, 2, 4, 5)


def _normalise(path: str | os.PathLike[str]) -> str:
    return os.path.realpath(os.path.abspath(os.fspath(path)))


def _normcase(path: str) -> str:
    return os.path.normcase(path).replace("\\", "/")

def _within(path: str, root: str) -> bool:
    a = _normcase(path).rstrip("/")
    b = _normcase(root).rstrip("/")
    return a == b or a.startswith(b + "/")

_PROTECTED_DATA_SUBTREES: dict[str, str] = {
    "plugins": "installed plugin code and host plugin metadata are read-only",
    "plugin_trust": "host plugin trust store is protected",
    "cache": "host integrity and manifest caches are protected",
    "config": "host configuration directory is protected",
    "safety": "host safety policy directory is protected",
    "skills": "host skills directory is protected",
    "hooks": "host hooks directory is protected",
    "prompts": "host prompts directory is protected",
    "agents": "host agents directory is protected",
}
_SECRET_FALLBACK_DIRS = frozenset({".ssh", ".gnupg", ".aws", ".kube", ".azure"})
_PERSISTENCE_BASENAMES = frozenset({
    ".bashrc",
    ".zshrc",
    ".bash_profile",
    ".zprofile",
    ".profile",
    ".gitconfig",
    ".npmrc",
    ".pypirc",
    ".netrc",
    "authorized_keys",
})


def _active_guard_policy() -> Any:
    """Current guard policy object via ``sys.modules`` (no import edge to guard)."""
    guard = sys.modules.get("encre.sandbox.guard")
    singleton = getattr(guard, "guard", None) if guard is not None else None
    return getattr(singleton, "policy", None) if singleton is not None else None


def protected_plugin_write_reason(path: Any) -> str | None:
    """Why *path* is off-limits for plugin/guard writes, or ``None``.

    Protects the host control plane (``<data>/plugins`` code + metadata,
    ``<data>/plugin_trust``, integrity/manifest caches under ``<data>/cache``,
    and config/safety/skills/hooks/prompts/agents directories), built-in plugin
    sources, credential stores/keys and shell/git persistence files.  Both
    ``realpath`` and ``normcase`` are used so symlinks, junctions and ``..``
    traversal cannot disguise a protected target.
    """
    if path is None or isinstance(path, int):
        return None
    try:
        raw = os.fspath(path)
    except TypeError:
        return None
    text = os.fsdecode(raw).strip() if isinstance(raw, (str, bytes)) else ""
    if not text or "\x00" in text:
        return None
    try:
        real = _normalise(text)
        folded = _normcase(real)
        host_root = _host_data_root()
        base = _normcase(_normalise(host_root)) if host_root else ""
    except (OSError, ValueError, TypeError) as exc:
        logger.debug("write target normalisation failed: %s", exc)
        return "unresolvable write target"
    if base:
        for sub, reason in _PROTECTED_DATA_SUBTREES.items():
            if _within(folded, f"{base}/{sub}"):
                return reason
        if folded == f"{base}/plugin_data":
            return "plugin data root is shared across plugins"
    parts = [part for part in folded.split("/") if part]
    lower_parts = [part.lower() for part in parts]
    if ".git" in lower_parts:
        return "git repository metadata and hooks are protected"
    if any(part in (".claude", ".codex") for part in lower_parts[:-1]):
        return "agent configuration directories are protected"
    if lower_parts and lower_parts[-1] in _PERSISTENCE_BASENAMES:
        return "shell or git persistence file is protected"
    guard = sys.modules.get("encre.sandbox.guard")
    secret_dirs = (
        getattr(guard, "_SECRET_DIR_NAMES", _SECRET_FALLBACK_DIRS)
        if guard is not None
        else _SECRET_FALLBACK_DIRS
    )
    if any(part in secret_dirs for part in lower_parts):
        return "credential directory is protected from plugin writes"
    if guard is not None:
        is_secret = getattr(guard, "_is_sensitive_secret_path", None)
        if callable(is_secret) and is_secret(real):
            return "credential or private-key file is protected from plugin writes"
    elif lower_parts:
        last = lower_parts[-1]
        if last in (".env", "id_rsa", "id_ed25519") or last.endswith((".key", ".p12", ".pfx")):
            return "credential or private-key file is protected from plugin writes"
    builtin_root = _normcase(_normalise(Path(__file__).resolve().parent.parent / "builtin_plugins"))
    if _within(folded, builtin_root):
        return "built-in plugin source directory is protected"
    if base and _normcase(os.path.dirname(real)) == base and not os.path.isdir(real):
        return "files directly in the host data root are protected"
    locator = getattr(sys.modules.get("encre.plugins.ea_scan"), "_bundled_source", None)
    shipped = locator() if callable(locator) else None
    if shipped is not None and _within(folded, _normcase(_normalise(shipped))):
        return "host shipped plugin source tree is protected"
    return None


def is_safe_plugin_write_root(root: Any, *, own_data_dir: str = "") -> bool:
    """True when *root* may be mounted as a plugin writable directory root.

    Rejects filesystem roots, home, existing regular files, the host data root
    or its ancestors, any root containing protected control subtrees, any root
    inside protected control subtrees, and any ``plugin_data`` root outside the
    caller's own ``own_data_dir``.
    """
    try:
        raw = os.fspath(root)
    except TypeError:
        return False
    text = os.fsdecode(raw).strip() if isinstance(raw, (str, bytes)) else ""
    if not text or "\x00" in text:
        return False
    candidate = Path(text)
    if candidate.is_file():
        return False
    try:
        real = _normalise(text)
        folded = _normcase(real)
        host_root = _host_data_root()
        base = _normcase(_normalise(host_root)) if host_root else ""
        home_folded = _normcase(_normalise(Path.home()))
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        logger.debug("write-root normalisation failed: %s", exc)
        return False
    if candidate.parent == candidate or folded == home_folded:
        return False
    protected_dirs = ((base, *(f"{base}/{sub}" for sub in _PROTECTED_DATA_SUBTREES))
                      if base else ())
    if any(_within(protected, folded) for protected in protected_dirs):
        return False
    if protected_plugin_write_reason(real) is not None:
        return False
    plugin_data_base = f"{base}/plugin_data" if base else ""
    if plugin_data_base and _within(folded, plugin_data_base):
        own_folded = _normcase(_normalise(own_data_dir)) if own_data_dir else ""
        if not own_folded or folded == plugin_data_base or not _within(folded, own_folded):
            return False
    return True
