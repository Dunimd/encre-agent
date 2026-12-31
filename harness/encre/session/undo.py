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

from __future__ import annotations

__doc__ = """Session LIFO undo stack for write-tool side effects.

Lives in the session layer so :class:`EncreSession` and the loop execute phase
share one implementation without a ``session -> loop`` dependency cycle.
"""


import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from encre.capabilities.fs import makedirs, remove
from encre.capabilities.fs import read_bytes as read_fs_bytes
from encre.capabilities.fs import write_bytes as write_fs_bytes
from encre.logging_config import get_logger
from encre.storage.io import (
    append_jsonl,
    delete_stored,
    get_store,
    key_exists,
    read_bytes as read_stored_bytes,
    read_jsonl,
    write_bytes as write_stored_bytes,
    write_text as write_stored_text,
)
from encre.storage.keys import storage_key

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
        raw = str(session_dir).replace("\\", "/")
        base = Path(raw)
        if base.is_absolute():
            root = base / "undo"
            self._root_key = str(root)
            self._stack_path = str(root / "stack.jsonl")
            self._log_path = str(root / "undo.jsonl")
        else:
            self._root_key = storage_key(raw, "undo")
            self._stack_path = storage_key(self._root_key, "stack.jsonl")
            self._log_path = storage_key(self._root_key, "undo.jsonl")
        self._lock = threading.Lock()
        self._records: list[dict[str, Any]] = []
        self._pending: dict[str, dict[str, Any]] = {}
        self._counter = 0
        self._load()

    def _backup_key(self, seq: int, path: str) -> str:
        name = _undo_backup_name(seq, path)
        if Path(self._root_key).is_absolute():
            return str(Path(self._root_key) / name)
        return storage_key(self._root_key, name)

    # -- Persistence ---------------------------------------------------------

    def _load(self) -> None:
        """Load persisted records and re-sync the backup sequence counter.

        A missing stack key is the normal initial state -- never logged as an
        exception traceback.
        """
        try:
            for rec in read_jsonl(self._stack_path):
                if isinstance(rec, dict) and rec.get("path"):
                    self._records.append(rec)
        except Exception:
            logger.debug("failed to load undo stack")
        # The counter continues past both the loaded records and any backup
        # file left in the store (e.g. orphaned by a discarded pending capture).
        seqs = [int(rec.get("undo_seq", 0) or 0) for rec in self._records]
        try:
            for entry in get_store().list(self._root_key):
                head = entry.name.split("_", 1)[0]
                if head.isdigit():
                    seqs.append(int(head))
        except Exception:
            logger.debug("failed to list undo dir")
        self._counter = max(seqs, default=0)

    def _persist_append(self, record: dict[str, Any]) -> None:
        """Append one record line to ``stack.jsonl`` (best effort)."""
        try:
            append_jsonl(self._stack_path, record)
        except Exception:
            logger.debug("failed to persist stack record", exc_info=True)

    def _persist_rewrite(self) -> None:
        """Rewrite ``stack.jsonl`` from memory after a pop (best effort)."""
        try:
            payload = "".join(
                json.dumps(rec, ensure_ascii=False, default=str) + "\n"
                for rec in self._records
            )
            write_stored_text(self._stack_path, payload)
        except Exception:
            logger.debug("failed to rewrite stack file", exc_info=True)

    def log_operation(self, entry: dict[str, Any]) -> None:
        """Append one audit line to ``undo.jsonl`` (redo trail, best effort)."""
        try:
            append_jsonl(self._log_path, entry)
        except Exception:
            logger.debug("failed to append undo log", exc_info=True)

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
                        seq = self._counter + 1
                        bpath = self._backup_key(seq, path)
                        write_stored_bytes(bpath, read_fs_bytes(path))
                        pending["backup_path"] = bpath
                        pending["content_available"] = True
                        pending["undo_seq"] = seq
                        self._counter = seq
                except Exception:
                    logger.debug("failed to back up %s", path, exc_info=True)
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
        """Delete the backup object of a pending capture, if any."""
        bpath = pending.get("backup_path")
        if not bpath:
            return
        try:
            if Path(str(bpath)).is_absolute():
                remove(bpath)
            else:
                delete_stored(bpath)
        except Exception:
            logger.debug("failed to remove backup %s", bpath, exc_info=True)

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
                if not bpath:
                    return False
                if Path(str(bpath)).is_absolute():
                    if not os.path.isfile(bpath):
                        return False
                    data = read_fs_bytes(bpath)
                else:
                    if not key_exists(bpath):
                        return False
                    stored = read_stored_bytes(bpath)
                    if stored is None:
                        return False
                    data = stored
                parent = os.path.dirname(path)
                if parent:
                    makedirs(parent)
                write_fs_bytes(path, data)
                return True
        except OSError:
            logger.debug("restore failed for %s", path, exc_info=True)
        return False
