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

__doc__ = """Unified, mode-scoped hook store.

Hooks used to load from exactly one place -- a workspace's
``.encre/hooks.yaml`` -- so general / automation agents had no user hooks
at all.  This module makes hook configuration a first-class store so one
settings surface can manage every mode:

* ``general``    -- a flat list shared by every general-mode session
* ``automation`` -- a flat list shared by every automation (scheduled) job
* ``workspace``  -- NOT a flat list: one bucket per configured workspace,
  so a project's hooks are configured the way a provider's models are --
  pick the workspace first, then edit its hooks.  Each bucket is applied in
  addition to whatever that workspace declares in its own files.
* (the internal ``idle`` self-run deliberately has no bucket of its own;
  it is handed the ``general`` list, because autonomy is designed to reuse
  whatever the user already configured)

A project's own hook files keep working and are still read by
:mod:`encre.hooks.file_loader`; a workspace bucket is the user layer applied
on top of them.  This store mirrors :mod:`encre.config_store`'s
one-file-per-responsibility layout.

An entry is a plain dict so the wire format and the file format are the
same shape the frontend edits::

    {
        "id": "h-<uuid>",
        "event_type": "pre_tool_exec",
        "matcher": "Bash|Edit",
        "hook_type": "command",     # or "python"
        "command": "echo hi",
        "timeout_ms": 5000,
        "enabled": true,
        "name": "optional label",
    }

A workspace bucket is ``{"enabled": bool, "hooks": [entry, ...]}`` keyed by
the normalized workspace path.
"""


import os
import re
import uuid
from typing import Any

from encre.config_store import load_group, save_group
from encre.hooks.file_loader import (
    _CLAUDE_TO_ENCRE_EVENT,
    _KNOWN_EVENTS,
    _PROJECT_HOOK_CANDIDATE_FILES,
)
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "MODE_SCOPES",
    "PROJECT_HOOK_SOURCE",
    "PROJECT_SCOPE",
    "SIMPLE_SCOPES",
    "WORKSPACE_SCOPE",
    "add_workspace",
    "apply_hooks_for_mode",
    "clear_mode_hooks",
    "clear_workspace_hooks",
    "delete_mode_hook",
    "delete_workspace_hook",
    "empty_store",
    "hooks_for_mode",
    "hooks_for_workspace",
    "list_workspaces",
    "load_mode_hooks",
    "normalize_entry",
    "project_hook_file",
    "read_project_hooks",
    "remove_workspace",
    "set_workspace_enabled",
    "upsert_mode_hook",
    "upsert_workspace_hook",
    "workspace_name",
]

#: Scopes the settings page shows as tabs, in run-mode order.  ``workspace``
#: is the drill-down scope: the page lists one row per configured workspace
#: and opens that workspace's hooks like a provider's model list.
MODE_SCOPES: tuple[str, ...] = ("general", "workspace", "automation")

#: Scopes stored as one flat list.
SIMPLE_SCOPES: tuple[str, ...] = ("general", "automation")

#: The scope whose entries are keyed by workspace path.
WORKSPACE_SCOPE = "workspace"

#: Where an internal mode gets its hooks from when it has no bucket.
_SCOPE_ALIASES: dict[str, str] = {"idle": "general"}

#: Kept for callers that still think of project hooks as a scope.
PROJECT_SCOPE = WORKSPACE_SCOPE

_GROUP = "hooks"
_WORKSPACES_KEY = "workspaces"
_DEFAULT_TIMEOUT_MS = 5000

#: Source marker shared by everything the workspace mode loads -- every
#: workspace bucket AND every project file -- so one sweep reloads both layers.
PROJECT_HOOK_SOURCE = "<hooks:workspace>"


def empty_store() -> dict[str, Any]:
    """Return the canonical, fully-populated store shape."""
    store: dict[str, Any] = {scope: [] for scope in SIMPLE_SCOPES}
    store[_WORKSPACES_KEY] = {}
    return store


def _coerce_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def normalize_entry(raw: dict[str, Any], *, for_save: bool = False) -> dict[str, Any] | None:
    """Validate and normalize one hook entry.

    Returns ``None`` when the entry is unusable (unknown event, empty
    command, unsupported hook type) so callers can skip it instead of
    persisting something the runtime would reject anyway.

    ``for_save`` adds the rules that only matter when writing a new entry: a
    hook must carry a name, and a ``command`` hook must be a single line
    (it is executed directly, never through a shell).  Reads stay tolerant so
    an older config can still be loaded.
    """
    if not isinstance(raw, dict):
        return None
    event_type = str(raw.get("event_type", "")).strip()
    if event_type not in _KNOWN_EVENTS:
        return None
    name = str(raw.get("name") or "").strip()
    if for_save and not name:
        return None
    command = str(raw.get("command", "")).strip()
    if not command:
        return None
    hook_type = str(raw.get("hook_type") or raw.get("type") or "command").strip().lower()
    if hook_type not in ("command", "python"):
        return None
    if for_save and hook_type == "command" and "\n" in command:
        # Executed directly with argv, so a multi-line body can never run.
        return None
    matcher = raw.get("matcher")
    matcher = "" if matcher is None else str(matcher).strip()
    if matcher:
        # Keep a bad regex from being stored: it would silently fall back to
        # a literal match at load time, which is confusing to debug later.
        try:
            re.compile(matcher)
        except re.error:
            matcher = re.escape(matcher)
    try:
        timeout_ms = int(raw.get("timeout_ms") or raw.get("timeout") or _DEFAULT_TIMEOUT_MS)
    except (TypeError, ValueError):
        timeout_ms = _DEFAULT_TIMEOUT_MS
    if timeout_ms <= 0:
        timeout_ms = _DEFAULT_TIMEOUT_MS
    return {
        "id": str(raw.get("id") or f"h-{uuid.uuid4().hex[:12]}"),
        "event_type": event_type,
        "matcher": matcher,
        "hook_type": hook_type,
        "command": command,
        "timeout_ms": timeout_ms,
        "enabled": _coerce_bool(raw.get("enabled"), default=True),
        "name": name,
    }


def _resolve_scope(scope: str) -> str:
    scope = (scope or "").strip().lower()
    return _SCOPE_ALIASES.get(scope, scope)


def _norm_workspace(path: Any) -> str:
    """Canonical key for a workspace bucket: one path, one spelling."""
    text = str(path or "").strip()
    if not text:
        return ""
    return os.path.normpath(os.path.expanduser(text))


def workspace_name(path: str) -> str:
    """Display name for a workspace row -- its folder name."""
    text = _norm_workspace(path)
    if not text:
        return ""
    return os.path.basename(text.rstrip("\\/")) or text


def _normalize_list(raw_list: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_list, list):
        return []
    return [e for e in (normalize_entry(r) for r in raw_list) if e is not None]


def _read_all() -> dict[str, Any]:
    data = load_group(_GROUP)
    store = empty_store()
    for scope in SIMPLE_SCOPES:
        store[scope] = _normalize_list(data.get(scope))
    raw_workspaces = data.get(_WORKSPACES_KEY)
    if isinstance(raw_workspaces, dict):
        for raw_path, bucket in raw_workspaces.items():
            path = _norm_workspace(raw_path)
            if not path or not isinstance(bucket, dict):
                continue
            store[_WORKSPACES_KEY][path] = {
                "enabled": _coerce_bool(bucket.get("enabled"), True),
                "hooks": _normalize_list(bucket.get("hooks")),
            }
    return store


def _write_all(store: dict[str, Any]) -> None:
    save_group(
        _GROUP,
        {
            "general": store.get("general", []),
            "automation": store.get("automation", []),
            _WORKSPACES_KEY: store.get(_WORKSPACES_KEY, {}),
        },
    )


def load_mode_hooks(scope: str) -> list[dict[str, Any]]:
    """Return the stored hook entries for a flat *scope* (``enabled`` kept).

    ``workspace`` is not flat -- use :func:`load_workspace_hooks` or, for the
    settings page, :func:`list_workspaces`.
    """
    resolved = _resolve_scope(scope)
    if resolved not in SIMPLE_SCOPES:
        return []
    return _read_all()[resolved]


def load_workspace_hooks(workspace_path: str) -> list[dict[str, Any]]:
    """Return one workspace bucket's entries (``enabled`` kept), or ``[]``."""
    path = _norm_workspace(workspace_path)
    if not path:
        return []
    bucket = _read_all()[_WORKSPACES_KEY].get(path)
    return list(bucket["hooks"]) if bucket else []


def list_workspaces() -> list[dict[str, Any]]:
    """Every configured workspace bucket, sorted by path.

    Each item is ``{"path", "name", "enabled", "hooks"}`` -- the row the
    settings page renders before drilling into one workspace.
    """
    workspaces = _read_all()[_WORKSPACES_KEY]
    return [
        {
            "path": path,
            "name": workspace_name(path),
            "enabled": bucket["enabled"],
            "hooks": bucket["hooks"],
        }
        for path, bucket in sorted(workspaces.items(), key=lambda kv: kv[0].lower())
    ]


def hooks_for_mode(mode: str, workspace: str | None = None) -> list[dict[str, Any]]:
    """Return the *enabled* hook entries that should run for agent *mode*.

    This is what the agent constructor calls: disabled entries are filtered
    out here so the runtime never has to check the flag.  Workspace mode only
    yields a bucket when the agent actually has a workspace.
    """
    resolved = _resolve_scope(mode)
    if resolved == WORKSPACE_SCOPE:
        path = _norm_workspace(workspace or "")
        if not path:
            return []
        bucket = _read_all()[_WORKSPACES_KEY].get(path)
        if not bucket or not bucket["enabled"]:
            return []
        return [e for e in bucket["hooks"] if e.get("enabled", True)]
    return [e for e in load_mode_hooks(resolved) if e.get("enabled", True)]


def hooks_for_workspace(workspace_path: str) -> list[dict[str, Any]]:
    """Every entry of one workspace bucket, regardless of the bucket toggle."""
    path = _norm_workspace(workspace_path)
    if not path:
        return []
    bucket = _read_all()[_WORKSPACES_KEY].get(path)
    if not bucket:
        return []
    return list(bucket["hooks"])


def upsert_mode_hook(scope: str, entry: dict[str, Any]) -> dict[str, Any] | None:
    """Insert or update one entry for a flat *scope*.

    The entry's ``id`` decides the operation: an existing id is replaced in
    place (preserving list order), an unknown or missing id is appended.
    Returns the stored entry, or ``None`` when the input was invalid.
    """
    resolved = _resolve_scope(scope)
    if resolved not in SIMPLE_SCOPES:
        return None
    normalized = normalize_entry(entry, for_save=True)
    if normalized is None:
        return None
    store = _read_all()
    bucket = store[resolved]
    for i, existing in enumerate(bucket):
        if existing.get("id") == normalized["id"]:
            bucket[i] = normalized
            break
    else:
        bucket.append(normalized)
    _write_all(store)
    return normalized


def delete_mode_hook(scope: str, hook_id: str) -> bool:
    """Remove one entry by id from a flat *scope*."""
    resolved = _resolve_scope(scope)
    if resolved not in SIMPLE_SCOPES:
        return False
    store = _read_all()
    bucket = store[resolved]
    kept = [e for e in bucket if e.get("id") != hook_id]
    if len(kept) == len(bucket):
        return False
    store[resolved] = kept
    _write_all(store)
    return True


def clear_mode_hooks(scope: str) -> int:
    """Drop every entry of a flat *scope*.  Returns how many were removed."""
    resolved = _resolve_scope(scope)
    if resolved not in SIMPLE_SCOPES:
        return 0
    store = _read_all()
    removed = len(store[resolved])
    store[resolved] = []
    _write_all(store)
    return removed


def add_workspace(workspace_path: str) -> bool:
    """Create an empty bucket for *workspace_path* unless it already exists."""
    path = _norm_workspace(workspace_path)
    if not path:
        return False
    store = _read_all()
    workspaces = store[_WORKSPACES_KEY]
    if path in workspaces:
        return False
    workspaces[path] = {"enabled": True, "hooks": []}
    _write_all(store)
    return True


def remove_workspace(workspace_path: str) -> bool:
    """Drop a workspace bucket entirely.  Returns True when one was removed."""
    path = _norm_workspace(workspace_path)
    if not path:
        return False
    store = _read_all()
    if store[_WORKSPACES_KEY].pop(path, None) is None:
        return False
    _write_all(store)
    return True


def set_workspace_enabled(workspace_path: str, enabled: bool) -> bool:
    """Turn a workspace bucket on or off.  Returns False when it is unknown."""
    path = _norm_workspace(workspace_path)
    if not path:
        return False
    store = _read_all()
    bucket = store[_WORKSPACES_KEY].get(path)
    if bucket is None:
        return False
    bucket["enabled"] = bool(enabled)
    _write_all(store)
    return True


def clear_workspace_hooks(workspace_path: str) -> int:
    """Drop every entry of one workspace bucket.  Returns how many were removed."""
    path = _norm_workspace(workspace_path)
    if not path:
        return 0
    store = _read_all()
    bucket = store[_WORKSPACES_KEY].get(path)
    if bucket is None:
        return 0
    removed = len(bucket["hooks"])
    bucket["hooks"] = []
    _write_all(store)
    return removed


def upsert_workspace_hook(workspace_path: str, entry: dict[str, Any]) -> dict[str, Any] | None:
    """Insert or update one entry inside a workspace bucket.

    An unknown workspace gets a bucket created for it, so "add this hook to
    that project" works from the editor without a separate add step.
    Returns the stored entry, or ``None`` when the input was invalid.
    """
    path = _norm_workspace(workspace_path)
    if not path:
        return None
    normalized = normalize_entry(entry, for_save=True)
    if normalized is None:
        return None
    store = _read_all()
    bucket = store[_WORKSPACES_KEY].get(path)
    if bucket is None:
        bucket = {"enabled": True, "hooks": []}
        store[_WORKSPACES_KEY][path] = bucket
    for i, existing in enumerate(bucket["hooks"]):
        if existing.get("id") == normalized["id"]:
            bucket["hooks"][i] = normalized
            break
    else:
        bucket["hooks"].append(normalized)
    _write_all(store)
    return normalized


def delete_workspace_hook(workspace_path: str, hook_id: str) -> bool:
    """Remove one entry by id from a workspace bucket."""
    path = _norm_workspace(workspace_path)
    if not path:
        return False
    store = _read_all()
    bucket = store[_WORKSPACES_KEY].get(path)
    if bucket is None:
        return False
    kept = [e for e in bucket["hooks"] if e.get("id") != hook_id]
    if len(kept) == len(bucket["hooks"]):
        return False
    bucket["hooks"] = kept
    _write_all(store)
    return True


def apply_hooks_for_mode(hook_system: Any, mode: str, workspace: str | None = None) -> int:
    """Register the stored hooks for *mode* onto *hook_system*.

    Uses the same entry -> handler translation as file-loaded hooks
    (:func:`encre.hooks.file_loader._register_entries`), so a hook behaves
    identically whether it came from a project file or this store.
    Returns the number of handlers registered.
    """
    from encre.hooks.file_loader import (
        HookEntry,
        _parse_matcher,
        _register_entries,
    )

    entries = hooks_for_mode(mode, workspace)
    if not entries:
        return 0
    resolved = _resolve_scope(mode)
    hook_entries = [
        HookEntry(
            event_type=e["event_type"],  # type: ignore[arg-type]
            matcher=_parse_matcher(e.get("matcher")),
            hook_type=e["hook_type"],
            command=e["command"],
            timeout_ms=e["timeout_ms"],
            # Workspace hooks share the project files' marker so one hot
            # reload sweeps both layers; every other scope marks its own.
            source_path=(
                PROJECT_HOOK_SOURCE if resolved == WORKSPACE_SCOPE else f"<hooks:{resolved}>"
            ),
        )
        for e in entries
    ]
    try:
        return _register_entries(hook_system, hook_entries)
    except Exception as e:  # pragma: no cover - defensive
        logger.warning("Failed to apply %s hooks: %s", mode, e)
        return 0


# --------------------------------------------------------------------------
# Project (workspace) hooks
# --------------------------------------------------------------------------
# These are the *files* an agent reads when it opens a workspace.  The settings
# page only READS them to show what a workspace already declares; everything
# editable lives in the per-mode store above.  Reading accepts both the Claude
# Code ``settings.json`` shape (``{"hooks": {"<Event>": [{"matcher": ...,
# "hooks": [{...}]}]}}``) and a flat ``{event: [...]}`` file, because
# :func:`encre.hooks.file_loader._extract_entries` accepts both too.

#: New project hooks go into the YAML file the loader scans first.
PROJECT_HOOK_RELPATH = ".encre/hooks.yaml"

#: Every file the loader scans under a workspace, in precedence order.  Kept
#: Derived from the loader's candidate list so the two can never drift.
PROJECT_HOOK_FILES: tuple[str, ...] = tuple(
    rel for rel, _fmt in _PROJECT_HOOK_CANDIDATE_FILES
)


def project_hook_file(workspace_path: str) -> str | None:
    """Return the absolute path of the project hook file to edit.

    An existing file always wins (in loader precedence order) so an edit never
    silently creates a second file next to the one the agent reads.  When the
    workspace has no hook file yet the default YAML path is returned.
    """
    if not workspace_path:
        return None
    for rel in PROJECT_HOOK_FILES:
        full = os.path.join(workspace_path, *rel.split("/"))
        if os.path.isfile(full):
            return full
    return os.path.join(workspace_path, *PROJECT_HOOK_RELPATH.split("/"))


def _is_json_path(path: str) -> bool:
    return path.lower().endswith(".json")


def _load_project_raw(path: str) -> dict[str, Any]:
    if not os.path.isfile(path):
        return {}
    if _is_json_path(path):
        from encre.hooks.file_loader import _load_json

        return _load_json(path) or {}
    from encre.hooks.file_loader import _load_yaml

    return _load_yaml(path) or {}


def _project_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Return the mapping that holds ``event -> [groups]`` for a hook file."""
    inner = raw.get("hooks")
    if isinstance(inner, dict):
        return inner
    return {k: v for k, v in raw.items() if k != "hooks"}


def _iter_project_groups(raw: dict[str, Any]):
    for raw_name, groups in _project_payload(raw).items():
        if not isinstance(groups, list):
            continue
        event_type = _CLAUDE_TO_ENCRE_EVENT.get(str(raw_name), str(raw_name))
        for group in groups:
            if not isinstance(group, dict):
                continue
            matcher = _unescape_matcher(group.get("matcher"))
            handlers = group.get("hooks")
            if not isinstance(handlers, list):
                # Flat form: the group itself is the handler.
                handlers = [group]
            for handler in handlers:
                if isinstance(handler, dict):
                    yield str(raw_name), event_type, matcher, handler


def _unescape_matcher(raw: Any) -> str:
    """Undo the escaping ``normalize_entry`` applies to a non-regex matcher.

    The loader compiles a matcher as a regex, so a plain tool name such as
    ``*`` gets stored as ``\\*``. Showing that back in the editor is confusing,
    so a fully escaped value is restored to the text the user typed.
    """
    text = "" if raw is None else str(raw).strip()
    if "\\" not in text:
        return text
    unescaped = re.sub(r"\\(.)", r"\1", text)
    try:
        re.compile(text)
    except re.error:
        return unescaped
    # Only reverse it when the escaping changed nothing but the spelling.
    return unescaped if re.escape(unescaped).replace("\\ ", " ") == text else text


def _ms_from_handler(handler: dict[str, Any]) -> int:
    raw = handler.get("timeout_ms")
    if raw is None:
        # Claude Code stores seconds under ``timeout``.
        seconds = handler.get("timeout")
        try:
            return max(1, int(float(seconds) * 1000)) if seconds else _DEFAULT_TIMEOUT_MS
        except (TypeError, ValueError):
            return _DEFAULT_TIMEOUT_MS
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return _DEFAULT_TIMEOUT_MS
    return value if value > 0 else _DEFAULT_TIMEOUT_MS


def read_project_hooks(workspace_path: str) -> list[dict[str, Any]]:
    """Read every hook a workspace declares, in the settings entry format.

    Each returned entry carries an extra ``source`` key naming the file, the
    event key and the matcher group it came from, so the editor can rewrite
    exactly that group without disturbing its neighbours.
    """
    if not workspace_path:
        return []
    out: list[dict[str, Any]] = []
    for rel in PROJECT_HOOK_FILES:
        path = os.path.join(workspace_path, *rel.split("/"))
        if not os.path.isfile(path):
            continue
        for raw_name, event_type, matcher, handler in _iter_project_groups(_load_project_raw(path)):
            if event_type not in _KNOWN_EVENTS:
                continue
            command = str(handler.get("command") or handler.get("prompt") or "").strip()
            if not command:
                continue
            out.append(
                {
                    "id": f"p-{uuid.uuid4().hex[:10]}",
                    "event_type": event_type,
                    "matcher": matcher,
                    "hook_type": str(handler.get("type") or "command").strip().lower(),
                    "command": command,
                    "timeout_ms": _ms_from_handler(handler),
                    "enabled": True,
                    "name": str(handler.get("name") or "").strip(),
                    "source": {"file": rel, "event": raw_name, "matcher": matcher},
                }
            )
    return out
