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
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Firmiana's unified activity log: what the personal agent is actually doing.

Every product-layer event worth surfacing to the user lands in one append-only
JSONL file (``<data>/firmiana/activity.jsonl``): goal changes, task creation
and completion, outgoing proactive messages, memory review requests and user
feedback.  The settings panel and the ``firmiana_status`` snapshot read the same
trail, so "what is Firmiana working on" has a single source of truth instead of
being reconstructed from unrelated stores.
"""

import json
import threading
import time
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import (
    append_jsonl,
    read_jsonl_lines,
    write_text,
)
from encre.storage.keys import storage_key

logger = get_logger(__name__)

__all__ = [
    "FirmianaActivityLog",
    "get_firmiana_activity_log",
    "recent_activity",
    "record_activity",
]

#: Hard cap on retained rows; the log is a recent-activity view, not an archive.
_MAX_ROWS = 500
#: Trim threshold so a burst does not rewrite on every append.
_TRIM_AT = 600


class FirmianaActivityLog:
    """Thread-safe, bounded activity trail persisted under the data root."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root
        self._lock = threading.Lock()
        self._line_count: int | None = None

    def _path(self) -> str:
        if self._root is not None:
            return str(Path(self._root) / "activity.jsonl")
        return storage_key("firmiana", "activity.jsonl")

    def _lines(self) -> list[str]:
        try:
            return read_jsonl_lines(self._path())
        except Exception:
            logger.debug("activity read skipped", exc_info=True)
            return []

    def _append(self, record: dict[str, Any]) -> None:
        path = self._path()
        try:
            append_jsonl(path, record)
            if self._line_count is None:
                self._line_count = len(self._lines())
            else:
                self._line_count += 1
            if self._line_count > _TRIM_AT:
                lines = self._lines()
                kept = lines[-_MAX_ROWS:]
                write_text(path, "\n".join(kept) + ("\n" if kept else ""))
                self._line_count = len(kept)
        except Exception:
            logger.debug("activity append failed", exc_info=True)

    def record(
        self,
        kind: str,
        *,
        title: str = "",
        detail: str = "",
        goal_id: str = "",
        job_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Append one real activity record; failures are swallowed."""
        clean_meta: dict[str, Any] = {}
        if isinstance(metadata, dict):
            try:
                clean_meta = json.loads(json.dumps(metadata, default=str))
            except Exception:
                clean_meta = {}
        record: dict[str, Any] = {
            "ts": time.time(),
            "kind": str(kind or "activity"),
            "title": str(title or "").strip()[:200],
            "detail": str(detail or "").strip()[:1000],
        }
        if goal_id:
            record["goal_id"] = str(goal_id)
        if job_id:
            record["job_id"] = str(job_id)
        if clean_meta:
            record["metadata"] = clean_meta
        with self._lock:
            self._append(record)
        return record

    def recent(
        self,
        limit: int = 12,
        *,
        kinds: tuple[str, ...] | None = None,
    ) -> list[dict[str, Any]]:
        """Return the newest activity rows first."""
        wanted = set(kinds) if kinds else None
        rows: list[dict[str, Any]] = []
        try:
            for line in self._lines():
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(item, dict):
                    continue
                if wanted is not None and str(item.get("kind") or "") not in wanted:
                    continue
                rows.append(item)
        except Exception:
            return []
        count = max(1, min(int(limit or 12), 200))
        return list(reversed(rows[-count:]))


_shared_log: FirmianaActivityLog | None = None
_log_lock = threading.Lock()


def get_firmiana_activity_log() -> FirmianaActivityLog:
    """Return the process-wide Firmiana activity log (created lazily)."""
    global _shared_log
    with _log_lock:
        if _shared_log is None:
            _shared_log = FirmianaActivityLog()
        return _shared_log


def record_activity(
    kind: str,
    *,
    title: str = "",
    detail: str = "",
    goal_id: str = "",
    job_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Record one activity on the shared log."""
    return get_firmiana_activity_log().record(
        kind,
        title=title,
        detail=detail,
        goal_id=goal_id,
        job_id=job_id,
        metadata=metadata,
    )


def recent_activity(limit: int = 12, *, kinds: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    """Read recent activity from the shared log."""
    return get_firmiana_activity_log().recent(limit, kinds=kinds)
