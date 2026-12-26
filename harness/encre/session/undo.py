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

"""Session LIFO undo stack for write-tool side effects.

Lives in the session layer so :class:`EncreSession` and the loop execute phase
share one implementation without a ``session -> loop`` dependency cycle.
"""

from __future__ import annotations

import contextlib
import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from encre.capabilities.fs import atomic_write, copy_file, makedirs, open_append, remove
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["UndoStack"]


def _utc_now_iso() -> str:
    """Return the current UTC time as an ISO8601 string."""
    return datetime.now(UTC).isoformat()


def _undo_backup_name(seq: int, path: str) -> str:
    """Backup file name ``<seq>_<basename>`` inside the session undo dir."""
    base = os.path.basename(path.replace("\\", "/")) or "unnamed"
    return f"{seq:06d}_{base}"


class UndoStack:
    """Explicit LIFO undo stack for write-tool side effects.

    Every successful write-tool execution pushes one record describing how
    to revert the change:

    * ``created``  -- the tool created a new file; undo deletes it.
    * ``modified`` -- the tool overwrote an existing file; undo restores the
      backed-up prior content.
    * ``deleted``  -- the tool removed an existing file; undo recreates it
      from the backup.

    Record schema (one JSONL line in ``<session_dir>/undo/stack.jsonl``):
    ``{ts, tool, path, action, backup_path, content_available, undo_seq}``.
    The stack is loaded from that file on startup so undo keeps working after
    a process restart.  Prior content is backed up to
    ``<session_dir>/undo/<seq>_<basename>``; content larger than
    :attr:`BACKUP_SIZE_LIMIT` is NOT backed up and the record carries
    ``content_available: false`` so undo can report it honestly.  A pending
    capture made *before* the tool runs is turned into a record by
    :meth:`commit` only when the tool succeeded (:meth:`discard` on failure).
    """

    #: Cap for backed-up prior content (oversized content: unavailable marker).
    BACKUP_SIZE_LIMIT = 1024 * 1024

    def __init__(self, session_dir: str | os.PathLike[str]) -> None:
        self._dir = Path(session_dir) / "undo"
        self._stack_path = self._dir / "stack.jsonl"
        self._log_path = self._dir / "undo.jsonl"
        self._lock = threading.Lock()
        self._records: list[dict[str, Any]] = []
        self._pending: dict[str, dict[str, Any]] = {}
        self._counter = 0
        self._load()

    # -- Persistence ---------------------------------------------------------

    def _load(self) -> None:
        """Load persisted records and re-sync the backup sequence counter.

        A missing stack file or not-yet-created ``undo/`` directory is the
        normal initial state -- never logged as an exception traceback.
        """
        try:
            if self._stack_path.is_file():
                with self._stack_path.open("r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(rec, dict) and rec.get("path"):
                            self._records.append(rec)
        except FileNotFoundError:
            logger.debug("[undo] undo stack disappeared during load")
        except OSError:
            logger.debug("[undo] failed to load undo stack")
        # The counter continues past both the loaded records and any backup
        # file left on disk (e.g. orphaned by a discarded pending capture).
        seqs = [int(rec.get("undo_seq", 0) or 0) for rec in self._records]
        if self._dir.is_dir():
            try:
                for child in self._dir.iterdir():
                    head = child.name.split("_", 1)[0]
                    if head.isdigit():
                        seqs.append(int(head))
            except FileNotFoundError:
                logger.debug("[undo] undo dir disappeared during listing")
            except OSError:
                logger.debug("[undo] failed to list undo dir")
        self._counter = max(seqs, default=0)

    def _persist_append(self, record: dict[str, Any]) -> None:
        """Append one record line to ``stack.jsonl`` (best effort)."""
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            with open_append(self._stack_path, encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        except OSError:
            logger.debug("[undo] failed to persist stack record", exc_info=True)

    def _persist_rewrite(self) -> None:
        """Rewrite ``stack.jsonl`` from memory after a pop (best effort)."""
        try:
            payload = "".join(
                json.dumps(rec, ensure_ascii=False, default=str) + "\n"
                for rec in self._records
            )
            atomic_write(self._stack_path, payload.encode("utf-8"))
        except OSError:
            logger.debug("[undo] failed to rewrite stack file", exc_info=True)

    def log_operation(self, entry: dict[str, Any]) -> None:
        """Append one audit line to ``undo.jsonl`` (redo trail, best effort)."""
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            with open_append(self._log_path, encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        except OSError:
            logger.debug("[undo] failed to append undo log", exc_info=True)

    # -- Capture / commit / discard -------------------------------------------

    def capture(self, tool: str, path: str) -> dict[str, Any] | None:
        """Snapshot the pre-write state of ``path`` before a write tool runs.

        Returns a pending token to hand to :meth:`commit` (tool succeeded) or
        :meth:`discard` (tool failed), or ``None`` for an empty path.  A
        second capture for the same path supersedes the previous pending one.
        """
        if not path:
            return None
        with self._lock:
            old = self._pending.pop(path, None)
            if old is not None:
                self._remove_backup(old)
            pending: dict[str, Any] = {
                "tool": tool,
                "path": path,
                "existed": os.path.isfile(path),
                "backup_path": None,
                "content_available": False,
                "undo_seq": 0,
            }
            if pending["existed"]:
                try:
                    if os.path.getsize(path) <= self.BACKUP_SIZE_LIMIT:
                        self._dir.mkdir(parents=True, exist_ok=True)
                        seq = self._counter + 1
                        bpath = self._dir / _undo_backup_name(seq, path)
                        copy_file(path, bpath)
                        pending["backup_path"] = str(bpath)
                        pending["content_available"] = True
                        pending["undo_seq"] = seq
                        self._counter = seq
                except OSError:
                    logger.debug("[undo] failed to back up %s", path, exc_info=True)
            self._pending[path] = pending
            return pending

    def commit(self, pending: dict[str, Any] | None) -> dict[str, Any] | None:
        """Turn a pending capture into an undo record (tool succeeded).

        The action is derived by comparing the captured pre-state with the
        file system now: ``created`` (absent before, present now),
        ``deleted`` (present before, absent now) or ``modified`` (present
        both times).  Returns the pushed record or ``None`` when there is
        nothing to undo.
        """
        if pending is None:
            return None
        with self._lock:
            path = pending.get("path", "")
            if path and self._pending.get(path) is pending:
                self._pending.pop(path, None)
            existed = bool(pending.get("existed"))
            now_exists = os.path.isfile(path)
            if not existed and not now_exists:
                return None
            action = "created" if not existed else ("deleted" if not now_exists else "modified")
            keep_backup = action in ("modified", "deleted")
            record: dict[str, Any] = {
                "ts": _utc_now_iso(),
                "tool": pending.get("tool", ""),
                "path": path,
                "action": action,
                "backup_path": pending.get("backup_path") if keep_backup else None,
                "content_available": bool(pending.get("content_available")) if keep_backup else False,
                "undo_seq": pending.get("undo_seq") or (self._counter + 1),
            }
            if not keep_backup and record["undo_seq"] > self._counter:
                self._counter = int(record["undo_seq"])
            self._records.append(record)
            self._persist_append(record)
            return record

    def discard(self, pending: dict[str, Any] | None) -> None:
        """Drop a pending capture (tool failed); its backup is removed."""
        if pending is None:
            return
        with self._lock:
            path = pending.get("path", "")
            if path and self._pending.get(path) is pending:
                self._pending.pop(path, None)
        self._remove_backup(pending)

    @staticmethod
    def _remove_backup(pending: dict[str, Any]) -> None:
        """Delete the backup file of a pending capture, if any."""
        bpath = pending.get("backup_path")
        if bpath:
            with contextlib.suppress(OSError):
                remove(bpath)

    # -- Pop / restore --------------------------------------------------------

    def pop(self) -> dict[str, Any] | None:
        """Pop the most recent undo record (LIFO), or ``None`` when empty."""
        with self._lock:
            if not self._records:
                return None
            record = self._records.pop()
            self._persist_rewrite()
            return record

    def push_back(self, record: dict[str, Any]) -> None:
        """Re-append a popped record (retryable undo failure)."""
        with self._lock:
            self._records.append(record)
            self._persist_append(record)

    def restore(self, record: dict[str, Any]) -> bool:
        """Revert the filesystem change described by ``record``.

        ``created`` -> delete the file; ``modified``/``deleted`` -> copy the
        backed-up prior content back.  Returns ``False`` when the change
        cannot be reverted (unavailable content, missing backup, I/O error).
        """
        action = record.get("action")
        path = str(record.get("path", ""))
        try:
            if action == "created":
                if os.path.isfile(path):
                    remove(path)
                return True
            if action in ("modified", "deleted"):
                if not record.get("content_available"):
                    return False
                bpath = record.get("backup_path")
                if not bpath or not os.path.isfile(bpath):
                    return False
                parent = os.path.dirname(path)
                if parent:
                    makedirs(parent)
                copy_file(bpath, path)
                return True
        except OSError:
            logger.debug("[undo] restore failed for %s", path, exc_info=True)
        return False
