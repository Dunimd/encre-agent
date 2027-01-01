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

__doc__ = """Centralised path validation for builtin file tools.

Every file-family tool (``file_read`` / ``file_write`` / ``file_edit``)
funnels its path argument through :func:`guard_tool_path` before touching
the filesystem.  The guard performs, in order:

1. Normalisation: ``~`` expansion, virtual ``/workspace/`` prefix
   stripping, ``..`` traversal rejection and symlink-resolving
   ``resolve()`` (Windows backslash compatible).
2. Workspace containment: the resolved path must live inside one of the
   allowed workspace roots.  Explicit user-authorized paths from
   ``permissions.extra_paths`` (config) are the only exemption.
3. Dangerous write blacklist (write operations only): system directories
   (Windows ``C:\\Windows`` / ``Program Files`` and POSIX ``/etc`` etc.)
   plus the immune path fragments from :mod:`encre.safety`
   (``.git/``, ``.ssh/``, shell rc files, ...).

Relative / virtual paths are resolved with the existing
:func:`encre.capabilities.process.sandbox.remap_path` so the historical
session-files-dir behaviour is preserved; this module adds the explicit
rejection verdicts on top instead of duplicating the resolution logic.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from encre import native_api as native
from encre.capabilities.process.sandbox import (
    _loop_is_general,
    get_session_files_dir,
    loop_files_session_id,
    remap_path,
)
from encre.logging_config import get_logger
from encre.tools.runtime import _resolve_loop
from encre.utils.loop_helpers import loop_session_id

logger = get_logger(__name__)

_extra_roots_policy: Callable[[str], list[str]] | None = None


def set_extra_path_roots_policy(policy: Callable[[str], list[str]] | None) -> None:
    """Register (or clear) a session policy returning extra allowed root paths."""
    global _extra_roots_policy
    _extra_roots_policy = policy


# Extra-root policies are injected by their owning layer (improve.autonomy.bus).


@dataclass(frozen=True)
class PathGuardResult:
    """Outcome of a path validation.

    ``allowed`` is ``False`` when the operation must be refused and
    ``reason`` carries a ready-to-use error message fragment.  When
    allowed, ``resolved`` is the normalized absolute path to operate on.
    """

    allowed: bool
    reason: str = ""
    resolved: str = ""


def _iter_workspace_roots() -> list[str]:
    """Resolve the allowed workspace roots from the active loop config."""
    loop = _resolve_loop()
    if loop is None:
        return []
    ws = str(getattr(loop.config, "workspace", "") or "")
    return [ws] if ws and os.path.isdir(ws) else []


def _extra_paths(loop: Any = None) -> list[str]:
    """Load user-authorized exemption paths from ``permissions.extra_paths``.

    Each entry is ``~``-expanded and resolved to an absolute path; entries
    that cannot be resolved are skipped so a typo never widens the sandbox.
    """
    loop = loop if loop is not None else _resolve_loop()
    if loop is None:
        return []
    perms = getattr(loop.config, "permissions", None)
    raw = getattr(perms, "extra_paths", None)
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for entry in raw:
        if not isinstance(entry, str) or not entry.strip():
            continue
        try:
            out.append(str(Path(os.path.expanduser(entry.strip())).resolve()))
        except (OSError, ValueError):
            continue
    return out


def validate_path(
    path: str,
    *,
    tool: str,
    for_write: bool,
    workspace_roots: list[str],
    extra_paths: list[str] | None = None,
) -> PathGuardResult:
    """Validate *path* for a *tool* operation against *workspace_roots*.

    The verdict kernel (normalisation, ``..`` traversal, symlink-resolved
    workspace containment, the ``extra_paths`` exemption list and the
    dangerous-path write blacklist) runs inside Encre Agent Core's Rust
    engine; this wrapper maps the structured verdict kind onto the
    ready-to-use :class:`PathGuardResult` error messages.  With empty
    *workspace_roots* only the write blacklist applies; general-mode callers
    pass the session files directory as the containment root instead.
    """
    if not path or not path.strip():
        return PathGuardResult(False, f"{tool}: path is required", "")

    extra: list[str] = []
    if workspace_roots:
        extra = extra_paths if extra_paths is not None else _extra_paths()

    kind, detail, resolved = native.path_guard_validate(
        path, tool, for_write, workspace_roots, extra,
    )

    if kind == 0:
        return PathGuardResult(True, "", resolved)
    if kind == 2:
        return PathGuardResult(False, f"{tool}: path traversal rejected ('..' in {path!r})", "")
    if kind == 4:
        return PathGuardResult(
            False,
            f"{tool}: path '{detail}' is outside the workspace roots; "
            "grant access explicitly via permissions.extra_paths if intended",
            "",
        )
    if kind == 5:
        return PathGuardResult(
            False,
            f"{tool}: refused, '{resolved}' is a protected {detail} "
            "and cannot be written or deleted",
            "",
        )
    return PathGuardResult(False, f"{tool}: invalid path {path!r}", "")


def guard_tool_path(path: str, *, tool: str, for_write: bool) -> PathGuardResult:
    """Single entry point used by the builtin file tools.

    Resolves relative / virtual paths into the allowed root (workspace
    mode) or the session files directory (general mode) via the existing
    :func:`remap_path`, then runs the full :func:`validate_path` checks.
    A remap rejection falls through to :func:`validate_path` so an
    explicit ``permissions.extra_paths`` exemption can still authorise
    the path; without one the rejection reason is returned.
    """
    loop = _resolve_loop()
    if loop is None:
        # No active loop: keep the historical pass-through semantics and
        # still apply the write blacklist.
        return validate_path(path, tool=tool, for_write=for_write, workspace_roots=[])

    sid = loop_session_id(loop)
    files_sid = loop_files_session_id(loop)

    # General mode ignores any attached workspace: relative / virtual paths
    # resolve into the session files directory (shared with general-mode
    # sub-agents via loop.files_session_id), and that directory is the
    # containment root for absolute paths as well.  Absolute paths outside
    # it are rejected unless listed in ``permissions.extra_paths``.
    general = _loop_is_general(loop)
    if general:
        roots = [str(get_session_files_dir(files_sid))]
    else:
        roots = _iter_workspace_roots()
        if not roots:
            configured = str(getattr(loop.config, "workspace", "") or "").strip()
            reason = (
                f"{tool}: workspace directory is missing: {configured!r}"
                if configured
                else f"{tool}: no active workspace directory"
            )
            return PathGuardResult(False, reason, "")
    extra = _extra_paths(loop)

    # Session-specific extra roots (for example an autonomy session
    # and granted home trees) come from the registered policy provider so this
    # guard never imports upper-layer authority modules.  Without a provider
    # nothing extra is granted (fail-closed default).
    policy = _extra_roots_policy
    if policy is not None:
        try:
            for root in policy(sid):
                if root and root not in roots:
                    roots.append(root)
        except Exception as exc:
            logger.debug("path_guard home enumeration skipped: %s", exc)

    # Workspace mode resolves relative / virtual paths against the
    # workspace root; general mode resolves them into the session files
    # directory (empty workspace_root selects that path in remap_path) and
    # validate_path still enforces containment against roots above.
    pre = remap_path(
        path, session_id=files_sid if general else sid,
        workspace_root="" if general else (roots[0] if roots else ""),
    )
    if pre:
        return validate_path(
            pre, tool=tool, for_write=for_write,
            workspace_roots=roots, extra_paths=extra,
        )
    # remap_path rejected the path (workspace escape / traversal): give
    # validate_path a chance to honour an explicit exemption, else reject.
    return validate_path(
        path, tool=tool, for_write=for_write,
        workspace_roots=roots, extra_paths=extra,
    )


def resolve_write_target(path: str, session: Any = None) -> str:
    """The on-disk path a tool reaches for when handed *path*.

    Rollback stores pre-write snapshots keyed by this value, so capture and
    restore must compute it the same way the file tools do -- through
    :func:`guard_tool_path`'s resolution chain (virtual prefix, ``~``,
    workspace root or session files dir, symlink-resolving ``resolve()``).
    A model that says ``notes.txt`` and a workspace at ``D:\\proj`` therefore
    snapshot and restore ``D:\\proj\\notes.txt``, not a same-named file under
    the server's working directory.

    Returns ``""`` when the path is empty or would land outside the allowed
    roots: the tool would have refused the write, so there is nothing to
    snapshot.
    """
    raw = (path or "").strip().strip("'\"")
    if not raw:
        return ""
    loop = _resolve_loop()
    if session is None and loop is None:
        # No active session/loop context: there is no resolvable target root,
        # so report "no snapshot target" instead of probing the host store.
        return ""
    src = session if session is not None else loop
    cfg = getattr(src, "config", None)
    sid = str(
        getattr(src, "id", "")
        or loop_session_id(loop)
        or ""
    )
    if session is not None:
        # Explicit session context is authoritative: an unrelated active loop
        # left in the context must not switch this session's mode.
        general = not str(getattr(cfg, "workspace", "") or "").strip()
        files_sid = sid
    else:
        general = _loop_is_general(loop) if loop is not None else True
        files_sid = loop_files_session_id(loop) if general and loop is not None else sid
    ws_raw = "" if general else (str(getattr(cfg, "workspace", "") or "") if cfg is not None else "")
    if general:
        roots = [str(get_session_files_dir(files_sid))]
    elif ws_raw and os.path.isdir(ws_raw):
        roots = [ws_raw]
    else:
        roots = []
    try:
        extra = _extra_paths(session if session is not None else loop)
    except Exception:
        extra = []
    if not general and not roots:
        if not Path(raw).is_absolute():
            return ""
        pre = raw
    else:
        pre = remap_path(raw, session_id=files_sid, workspace_root="" if general else roots[0])
    verdict = validate_path(
        pre or raw, tool="path_guard", for_write=False,
        workspace_roots=roots, extra_paths=extra,
    )
    return verdict.resolved if verdict.allowed else ""


__all__ = ["PathGuardResult", "guard_tool_path", "resolve_write_target", "validate_path"]
