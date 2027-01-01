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

__doc__ = """Firmiana's read-only oversight over the user's other agent sessions.

Firmiana is the user's personal agent and holds the highest authority the
user grants it; observing what other agent sessions are doing is therefore a
core capability, not something hidden behind a separate permission.  The
server registers one snapshot provider here (the live :class:`SessionManager`),
and both the briefing injected into Firmiana's prompt and the scheduled watch
duty consume the same rows:

* session name, lifecycle state, mode, last activity and a short recent tail;
* the session's standing Goal/Spec objective (``session.metadata.active_goal``)
  projected as title, kind, checklist total/done, pending items and completion.

The snapshot is strictly read-only: Firmiana never writes into another
session's state or interrupts its run.  ``watch_due`` is the generic
``evolution.watch_due`` host-hook provider: it tells the background governor
when active goals or running agent work exist so the watch duty can check on
them even while the user keeps working continuously.
"""

import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from encre.logging_config import get_logger
from encre_agent.firmiana.goals import get_firmiana_goal_store
from encre_agent.firmiana.sessions import is_firmiana_session

logger = get_logger(__name__)

__all__ = [
    "active_sessions",
    "notify_session_activity",
    "recent_session_events",
    "set_session_snapshot_provider",
    "set_wake_callback",
    "watch_due",
]

_SnapshotProvider = Callable[[], list[dict[str, Any]]]
_WakeCallback = Callable[[], Any]

_provider: _SnapshotProvider | None = None
_provider_lock = threading.Lock()

_RUNNING_STATES = frozenset({"running", "awaiting_approval"})
_EVENT_FRESH_SECONDS = 600.0
_MAX_EVENT_JOURNAL = 20

_wake_callback: _WakeCallback | None = None
_latest_event_seq = 0
_latest_event_reason = ""
_latest_event_at = 0.0
_event_journal: deque[dict[str, Any]] = deque(maxlen=_MAX_EVENT_JOURNAL)
_session_signatures: dict[str, tuple[Any, ...]] = {}


def set_session_snapshot_provider(provider: _SnapshotProvider | None) -> None:
    """Register the live read-only session snapshot provider (server-owned)."""
    global _provider
    with _provider_lock:
        _provider = provider if callable(provider) else None


def set_wake_callback(callback: _WakeCallback | None) -> None:
    """Register the server-owned callback that wakes the autonomy heartbeat."""
    global _wake_callback
    with _provider_lock:
        _wake_callback = callback if callable(callback) else None


def _row_signature(row: dict[str, Any]) -> tuple[Any, ...]:
    goal = row.get("goal") if isinstance(row.get("goal"), dict) else {}
    return (
        str(row.get("state") or ""),
        str(row.get("name") or ""),
        int(row.get("message_count") or 0),
        str(goal.get("kind") or ""),
        str(goal.get("title") or ""),
        int(goal.get("total") or 0),
        int(goal.get("done") or 0),
        int(goal.get("pending_count") or 0),
        float(goal.get("updated_at") or 0.0),
        bool(goal.get("complete")),
        tuple(goal.get("pending") or []),
        tuple(goal.get("files") or []),
    )


def notify_session_activity(session_id: str = "", reason: str = "") -> int:
    """Record one meaningful other-session transition and wake the governor.

    Called by the server's ``SessionManager`` change feed on state transitions,
    plan/goal updates, new sessions and run completions.  Firmiana-owned
    sessions are ignored, and repeated snapshots with the same state/goal/
    message signature do not create a new signal.  The returned sequence is
    the host watch-event sequence consumed by the governor's urgent watch.
    """
    global _latest_event_seq, _latest_event_reason, _latest_event_at
    sid = str(session_id or "")
    if sid and is_firmiana_session(sid):
        return _latest_event_seq
    row: dict[str, Any] | None = None
    if sid:
        for item in active_sessions(limit=50):
            if str(item.get("session_id") or "") == sid:
                row = item
                break
    signature = _row_signature(row) if row is not None else None
    with _provider_lock:
        if signature is not None and _session_signatures.get(sid) == signature:
            return _latest_event_seq
        if signature is not None:
            _session_signatures[sid] = signature
        seq = max(_latest_event_seq + 1, time.time_ns())
        now = time.time()
        _latest_event_seq = seq
        _latest_event_reason = str(reason or "session activity")[:120]
        _latest_event_at = now
        _event_journal.append(
            {
                "seq": seq,
                "at": now,
                "session_id": sid,
                "name": str((row or {}).get("name") or sid or "Session")[:120],
                "reason": _latest_event_reason,
                "state": str((row or {}).get("state") or "idle"),
                "goal": (row or {}).get("goal") if isinstance((row or {}).get("goal"), dict) else None,
            }
        )
        wake = _wake_callback
    if wake is not None:
        try:
            wake()
        except Exception:
            logger.debug("session activity wake callback failed", exc_info=True)
    return seq


def recent_session_events(*, limit: int = 8) -> list[dict[str, Any]]:
    """Return the newest other-session transition journal rows."""
    cap = max(1, min(20, int(limit or 8)))
    with _provider_lock:
        rows = list(_event_journal)[-cap:]
    return [dict(row) for row in reversed(rows)]


def active_sessions(*, limit: int = 10) -> list[dict[str, Any]]:
    """Return the readable snapshot rows for the user's other agent sessions."""
    with _provider_lock:
        provider = _provider
    if provider is None:
        return []
    try:
        raw = provider()
    except Exception:
        logger.debug("session snapshot provider failed", exc_info=True)
        return []
    if not isinstance(raw, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        goal = item.get("goal")
        rows.append(
            {
                "session_id": str(item.get("session_id") or ""),
                "name": str(item.get("name") or item.get("session_id") or "Session")[:120],
                "state": str(item.get("state") or "idle"),
                "mode": str(item.get("mode") or "normal"),
                "channel": str(item.get("channel") or "normal"),
                "last_active": item.get("last_active"),
                "message_count": int(item.get("message_count") or 0),
                "preview": str(item.get("preview") or "")[:200],
                "goal": goal if isinstance(goal, dict) else None,
                "recent": [
                    {
                        "role": str(entry.get("role") or ""),
                        "content": str(entry.get("content") or "")[:240],
                    }
                    for entry in (item.get("recent") or [])
                    if isinstance(entry, dict) and str(entry.get("content") or "").strip()
                ][-2:],
            }
        )
    cap = max(1, min(50, int(limit or 10)))
    return rows[:cap]


def _goal_in_progress(goal: Any) -> bool:
    if not isinstance(goal, dict):
        return False
    if bool(goal.get("complete")):
        return False
    return int(goal.get("total") or 0) > 0


def watch_due() -> dict[str, Any] | None:
    """Hook ``evolution.watch_due``: are there goals or running work to check?

    Returns a ``{"due": True, "reason": ...}`` dict when Firmiana has active
    goals, another session has an in-progress Goal/Spec objective, or any
    agent session is currently running; ``None`` otherwise.  Cadence and
    budget stay in the harness governor -- this only reports whether there is
    something worth observing.
    """
    firmiana_goals: list[dict[str, Any]] = []
    try:
        firmiana_goals = [dict(goal) for goal in get_firmiana_goal_store().list_goals(status="active") if isinstance(goal, dict)]
    except Exception:
        logger.debug("watch_due goal read failed", exc_info=True)
    rows = active_sessions(limit=50)
    goal_sessions = [row for row in rows if _goal_in_progress(row.get("goal"))]
    running_sessions = [row for row in rows if str(row.get("state") or "") in _RUNNING_STATES]
    with _provider_lock:
        event_seq = _latest_event_seq
        event_at = _latest_event_at
        event_reason = _latest_event_reason
    fresh_event = bool(event_seq and event_at and time.time() - event_at <= _EVENT_FRESH_SECONDS)
    if not firmiana_goals and not goal_sessions and not running_sessions and not fresh_event:
        return None
    reasons: list[str] = []
    if firmiana_goals:
        reasons.append(f"{len(firmiana_goals)} active Firmiana goal(s)")
    if goal_sessions:
        reasons.append(f"{len(goal_sessions)} session goal(s) in progress")
    if running_sessions:
        reasons.append(f"{len(running_sessions)} running agent session(s)")
    if fresh_event:
        reasons.append(f"session event: {event_reason or 'activity'}")
    result: dict[str, Any] = {
        "due": True,
        "reason": "; ".join(reasons),
        "firmiana_goals": len(firmiana_goals),
        "session_goals": len(goal_sessions),
        "running_sessions": len(running_sessions),
    }
    if fresh_event:
        result["event_seq"] = event_seq
    return result
