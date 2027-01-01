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

__doc__ = """Encre data lifecycle -- single source of truth for storage layout and deletion.

Why this module exists
======================

Every feature that touched persistent storage used to invent its own key
helper *and* its own delete logic::

    sessions/<sid>/            session_manager._delete_session_from_disk()
    telemetry/<sid>.jsonl      (never deleted)
    rollback/<sid>/            (never deleted)
    sub_agents/<sid>/          (never deleted)
    spillover/<sid>/           (never deleted)
    workspaces/<ws_id>/             workspaces._h_remove_workspace()

The result was five independent places accumulating orphans, and a workspace
folder that outlived its own deletion because the index was cleared while the
subtree was left behind.

Contract
========

* :func:`session_paths` / :func:`workspace_paths` enumerate **every** logical
  key an entity owns.  **New per-session storage must be registered here** --
  if it is not, :func:`purge_session` will not clean it and it becomes an
  orphan.
* :func:`purge_session` / :func:`purge_workspace` delete everything at once.
* :func:`purge_orphans` scans the active store for data whose owner no longer
  exists (storage facts only -- an index entry is not required).

Scope: this module touches **only the active StorePort**.  The host product
owns the physical root, while callers stay responsible for pulling the
in-memory object out of their own caches and for rewriting the indices
(``SessionManager``, ``workspaces`` handler).
"""


import json
from dataclasses import dataclass, field
from pathlib import Path

from encre.storage.io import get_store, key_exists, read_text
from encre.storage.keys import storage_key
from encre.storage.session_store import iter_session_store_roots, session_storage_key
from encre.logging_config import get_logger

logger = get_logger("encre.lifecycle")

__all__ = [
    "PurgeReport",
    "SessionPaths",
    "WorkspacePaths",
    "purge_orphans",
    "purge_session",
    "purge_workspace",
    "rollback_root",
    "session_paths",
    "workspace_paths",
]

# ---------------------------------------------------------------------------
# Roots
# ---------------------------------------------------------------------------


def rollback_root() -> str:
    """Return the logical rollback object-store namespace."""
    return "rollback"


# ---------------------------------------------------------------------------
# Path enumeration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SessionPaths:
    """Every on-disk path owned by a single session.

    This is the *only* place a per-session path may be constructed.  Adding a
    new per-session store without adding a field here is what turns data into
    orphans -- see the module docstring.
    """

    session_id: str
    #: ``sessions/<sid>/`` -- holds ``meta.json``, ``turn_*.json``, ``session.db``.
    dir: str
    #: ``telemetry/<sid>.jsonl``
    telemetry: str
    #: ``rollback/<sid>/`` (object store for conversation rollback)
    rollback: str
    #: ``sub_agents/<sid>/``
    sub_agents: str
    #: ``sessions/<sid>/files/spillover/`` (oversized tool output)
    spillover: str

    def owned(self) -> tuple[str, ...]:
        """Return every logical key that must disappear with this session."""
        return (self.dir, self.telemetry, self.rollback, self.sub_agents, self.spillover)


@dataclass(frozen=True)
class WorkspacePaths:
    """Every logical key owned by a registered workspace."""

    ws_id: str
    #: ``workspaces/<ws_id>/`` -- holds ``icon.*``, ``sessions/``, index caches.
    dir: str

    def owned(self) -> tuple[str, ...]:
        return (self.dir,)


def session_paths(session_id: str) -> SessionPaths:
    """Resolve every logical key owned by *session_id*."""
    return SessionPaths(
        session_id=session_id,
        dir=session_storage_key(session_id),
        telemetry=storage_key("telemetry", f"{session_id}.jsonl"),
        rollback=storage_key("rollback", session_id),
        sub_agents=storage_key("sub_agents", session_id),
        # Spillover lives inside the session's own files tree (written by
        # encre.utils.loop_helpers._spillover_dir), so the plain session-key
        # removal already covers it; the explicit key keeps the purge
        # contract complete if the session subtree was partially deleted.
        spillover=session_storage_key(session_id, "files", "spillover"),
    )


def workspace_paths(ws_id: str) -> WorkspacePaths:
    """Resolve every logical key owned by workspace *ws_id*."""
    return WorkspacePaths(ws_id=ws_id, dir=storage_key("workspaces", ws_id))


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


@dataclass
class PurgeReport:
    """Outcome of a purge operation -- inspectable by callers and tests."""

    removed: list[str | Path] = field(default_factory=list)
    bytes_freed: int = 0
    failed: list[tuple[str | Path, str]] = field(default_factory=list)
    dry_run: bool = False

    def merge(self, other: PurgeReport) -> None:
        self.removed.extend(other.removed)
        self.bytes_freed += other.bytes_freed
        self.failed.extend(other.failed)

    def __bool__(self) -> bool:
        """True when something was (or, in dry-run, would be) removed."""
        return bool(self.removed)

    def __len__(self) -> int:
        return len(self.removed)

    def describe(self) -> str:
        verb = "would remove" if self.dry_run else "removed"
        text = "%s %d path(s), %.1f KB" % (verb, len(self.removed), self.bytes_freed / 1024)
        if self.failed:
            text += "; %d failure(s)" % len(self.failed)
        return text


# ---------------------------------------------------------------------------
# Removal primitives
# ---------------------------------------------------------------------------


def _tree_size(store: object, key: str) -> int:
    total = 0
    for entry in getattr(store, "list")(key):
        if entry.is_dir:
            total += _tree_size(store, entry.key)
        else:
            total += int(getattr(entry, "size", 0) or 0)
    return total


def _path_size(path: str | Path) -> int:
    """Best-effort size of a stored document or subtree."""
    key = str(path)
    store = get_store()
    try:
        if store.is_dir(key):
            return _tree_size(store, key)
        info = store.object_info(key)
        return int(getattr(info, "size", 0) or 0) if info is not None else 0
    except Exception:
        return 0


def _remove(path: str | Path, report: PurgeReport) -> None:
    """Delete *path* (document or subtree); failures are recorded, never raised."""
    key = str(path)
    store = get_store()
    if not store.exists(key) and not store.is_dir(key):
        return
    size = _path_size(key)
    try:
        store.delete_tree(key)
        if store.exists(key) or store.is_dir(key):
            report.failed.append((key, "delete left residue behind"))
            return
        report.removed.append(key)
        report.bytes_freed += size
    except Exception as exc:
        report.failed.append((key, str(exc)[:200]))
        logger.warning("lifecycle: failed to remove %s", key, exc_info=True)


def _plan(path: str | Path, report: PurgeReport) -> None:
    """Record *path* as a removal candidate without touching storage (dry-run)."""
    report.removed.append(str(path))
    report.bytes_freed += _path_size(path)


def _emit(path: str | Path, report: PurgeReport, dry_run: bool) -> None:
    _plan(path, report) if dry_run else _remove(path, report)


# ---------------------------------------------------------------------------
# Purge entry points
# ---------------------------------------------------------------------------


def purge_session(session_id: str, sessions_dir: str | Path | None = None) -> PurgeReport:
    """Delete a session and **all** of its associated storage.  Idempotent.

    Covers ``sessions/``, ``telemetry/``, ``rollback/``, ``sub_agents/`` and
    ``spillover/`` in one shot -- previously only the first was cleaned.

    Args:
        session_id: The session to purge.
        sessions_dir: Directory *containing* the session folder, when the
            session does not live in the default ``<data_dir>/sessions``
            (workspace sessions live under ``workspaces/<ws_id>/sessions``).
            The derived stores (telemetry / rollback / sub_agents / spillover)
            are keyed by session id and are always shared, so they are cleaned
            regardless of which directory the session itself came from.

    The caller still owns the in-memory side: drop the object from caches and
    strip it from every index (see ``SessionManager._delete_session_from_disk``).
    """
    from dataclasses import replace

    paths = session_paths(session_id)
    if sessions_dir:
        raw = str(sessions_dir).replace("\\", "/")
        candidate = Path(str(sessions_dir)).is_absolute()
        override = (
            str(Path(sessions_dir) / session_id)
            if candidate
            else storage_key(raw, session_id)
        )
        paths = replace(paths, dir=override)

    report = PurgeReport()
    for path in paths.owned():
        _remove(path, report)
    if report.removed:
        logger.info(
            "purge_session %s: %s", session_id[:8], report.describe()
        )
    return report


def purge_workspace(ws_id: str) -> PurgeReport:
    """Delete every on-disk artefact of workspace *ws_id*.

    Removes the whole ``workspaces/<ws_id>/`` tree -- icon, session directories and
    index caches -- so no empty folder is left behind after the registry entry
    is dropped.  Deregistering from ``workspace/index.json`` is the caller's job.
    """
    report = PurgeReport()
    for path in workspace_paths(ws_id).owned():
        _remove(path, report)
    if report.removed:
        logger.info("purge_workspace %s: %s", ws_id, report.describe())
    return report


def _live_session_ids() -> set[str]:
    """Session ids that still own a valid subtree (containing ``meta.json``)."""
    store = get_store()
    out: set[str] = set()
    for root in iter_session_store_roots():
        for entry in store.list(root):
            if entry.is_dir and key_exists(storage_key(entry.key, "meta.json")):
                out.add(entry.name)
    return out


def _registered_workspace_ids() -> set[str] | None:
    """Workspace ids present in ``workspaces/index.json``.

    Returns ``None`` when the registry cannot be read -- the caller must then
    refrain from deleting workspace directories, because an unreadable registry
    is *not* evidence that a workspace was removed.
    """
    index = storage_key("workspaces", "index.json")
    if not key_exists(index):
        return None
    try:
        raw = read_text(index, default="").strip()
        items = json.loads(raw) if raw else []
        return {
            str(w["id"])
            for w in items
            if isinstance(w, dict) and w.get("id")
        }
    except Exception:
        logger.warning("lifecycle: cannot read %s", index, exc_info=True)
        return None


def purge_orphans(dry_run: bool = True) -> PurgeReport:
    """Find (and optionally delete) data whose owning session/workspace is gone.

    Orphan detection is based on **disk facts**, not on index entries:

    * a ``sessions/<sid>/`` directory without ``meta.json`` is a shell left by
      a half-finished deletion;
    * ``telemetry/<sid>.jsonl``, ``sub_agents/<sid>/``, ``spillover/<sid>/``
      (legacy layout; current spills live inside the session files tree) and
      ``rollback/<sid>/`` are orphans when ``sessions/<sid>/`` is gone;
    * ``workspaces/<ws_id>/`` is an orphan when the id is absent from the registry
      (skipped entirely if the registry cannot be read).

    Defaults to ``dry_run=True``: the caller must opt in to actual deletion.
    """
    store = get_store()
    report = PurgeReport(dry_run=dry_run)

    live = _live_session_ids()

    # 1) Session subtrees that are not real sessions (no meta.json).
    #    Entries only -- session namespaces also hold index files, which must
    #    never be mistaken for sessions.
    for root in iter_session_store_roots():
        for entry in sorted(store.list(root), key=lambda item: item.name):
            if entry.is_dir and entry.name not in live:
                _emit(entry.key, report, dry_run)

    # 2) Per-session derived storage whose owner is gone.  Each namespace has
    #    its own shape: telemetry holds one *document* per session, the others
    #    hold one *directory* per session -- and a namespace may carry its own
    #    index file (``rollback/index.json``) that belongs to nobody and is skipped.
    for root, kind in (
        ("telemetry", "file"),
        ("sub_agents", "dir"),
        # Legacy pre-session-files layout: oversized tool output now spills
        # into ``sessions/<sid>/files/spillover/``; this scan only cleans up
        # stores written by older builds.
        ("spillover", "dir"),
        ("rollback", "dir"),
    ):
        for entry in sorted(store.list(root), key=lambda item: item.name):
            if kind == "file":
                if entry.is_dir or not entry.name.endswith(".jsonl"):
                    continue
                sid = entry.name[: -len(".jsonl")]
            else:
                if not entry.is_dir or entry.name == "index.json":
                    continue
                sid = entry.name
            if sid not in live:
                _emit(entry.key, report, dry_run)

    # 3) Workspace subtrees with no registry entry.
    registered = _registered_workspace_ids()
    if registered is not None:
        for entry in sorted(store.list("workspaces"), key=lambda item: item.name):
            if entry.is_dir and entry.name not in registered:
                _emit(entry.key, report, dry_run)

    logger.info("purge_orphans(dry_run=%s): %s", dry_run, report.describe())
    return report
