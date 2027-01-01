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

__doc__ = """Firmiana's "what needs me now" digest.

A personal agent should be able to answer one question before the user asks:
what is pending, overdue, failing or newly worth a decision?  This module is
the single product-layer aggregator for that view.  It reads only product-layer
state (goals, Firmiana tasks, activity) plus the built-in content-watch store
when that plugin is present, and feeds both the desktop status snapshot and the
``firmiana_briefing`` manage action.  It never sends messages; speaking stays
behind the proactive restraint gate.
"""

import time
from typing import Any

from encre.logging_config import get_logger
from encre_agent.firmiana.activity import recent_activity
from encre_agent.firmiana.goals import get_firmiana_goal_store
from encre_agent.firmiana.oversight import active_sessions, recent_session_events
from encre_agent.firmiana.watch import briefing_snapshot

logger = get_logger(__name__)

__all__ = ["briefing_brief", "build_briefing"]

_DUE_SOON_SECONDS = 48 * 3600


def _tasks() -> list[dict[str, Any]]:
    from encre_agent.firmiana.actions import list_firmiana_tasks

    return list_firmiana_tasks()


def _watch_state(now: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    snapshot = briefing_snapshot(now=now)
    watchers = [row for row in (snapshot.get("watchers") or []) if isinstance(row, dict)]
    updates = [row for row in (snapshot.get("updates") or []) if isinstance(row, dict)]
    return watchers, updates


def build_briefing(*, now: float | None = None, limit: int = 12) -> dict[str, Any]:
    """Assemble the actionable digest for Firmiana's thread and status card."""
    current = float(now if now is not None else time.time())
    capped = max(1, min(30, int(limit or 12)))
    items: list[dict[str, Any]] = []

    goals = []
    try:
        goals = get_firmiana_goal_store().list_goals(status="active")
    except Exception:
        logger.debug("briefing goal read failed", exc_info=True)
    for goal in goals:
        due_at = goal.get("due_at")
        title = str(goal.get("title") or "Goal")
        detail = str(goal.get("next_step") or goal.get("detail") or "")
        if due_at:
            try:
                remaining = float(due_at) - current
            except (TypeError, ValueError):
                remaining = None
            if remaining is not None and remaining < 0:
                items.append(
                    {
                        "kind": "goal_overdue",
                        "priority": 95,
                        "title": title,
                        "detail": detail,
                        "goal_id": str(goal.get("id") or ""),
                        "due_at": due_at,
                    }
                )
                continue
            if remaining is not None and remaining <= _DUE_SOON_SECONDS:
                items.append(
                    {
                        "kind": "goal_due_soon",
                        "priority": 80,
                        "title": title,
                        "detail": detail,
                        "goal_id": str(goal.get("id") or ""),
                        "due_at": due_at,
                    }
                )
                continue
        if detail:
            items.append(
                {
                    "kind": "goal_next_step",
                    "priority": 35,
                    "title": title,
                    "detail": detail,
                    "goal_id": str(goal.get("id") or ""),
                }
            )

    tasks = _tasks()
    for task in tasks:
        state = str(task.get("state") or "").upper()
        suspended = bool(task.get("suspended"))
        title = str(task.get("name") or "Task")
        job_id = str(task.get("id") or "")
        if state == "FAILED":
            items.append(
                {
                    "kind": "task_failed",
                    "priority": 90,
                    "title": title,
                    "detail": str(task.get("last_result") or "")[:400],
                    "job_id": job_id,
                    "goal_id": str(task.get("goal_id") or ""),
                }
            )
        elif suspended:
            items.append(
                {
                    "kind": "task_suspended",
                    "priority": 45,
                    "title": title,
                    "detail": str(task.get("cron") or ""),
                    "job_id": job_id,
                    "goal_id": str(task.get("goal_id") or ""),
                }
            )

    sessions = active_sessions(limit=10)
    for row in sessions:
        goal = row.get("goal")
        if not isinstance(goal, dict) or bool(goal.get("complete")):
            continue
        total = int(goal.get("total") or 0)
        if total <= 0:
            continue
        pending = [str(item) for item in (goal.get("pending") or []) if str(item)]
        next_line = f" · next: {pending[0]}" if pending else ""
        items.append(
            {
                "kind": "session_goal",
                "priority": 58,
                "title": f"{row.get('name') or row.get('session_id')}: {goal.get('title') or goal.get('kind') or 'Goal'}",
                "detail": (f"{int(goal.get('done') or 0)}/{total} done{next_line} · session {row.get('state') or 'idle'}"),
                "session_id": str(row.get("session_id") or ""),
                "state": str(row.get("state") or ""),
                "goal_kind": str(goal.get("kind") or ""),
                "ts": row.get("last_active"),
            }
        )

    watchers, updates = _watch_state(current)
    for update in updates[:5]:
        label = str(update.get("name") or update.get("target") or "Watched content")
        summary = " ".join(str(update.get("summary") or "").split())
        items.append(
            {
                "kind": "watch_update",
                "priority": 65,
                "title": label,
                "detail": summary[:400],
                "watcher_id": str(update.get("watcher_id") or ""),
                "target": str(update.get("target") or ""),
                "ts": update.get("at"),
            }
        )
    items.sort(
        key=lambda item: (
            -int(item.get("priority") or 0),
            -float(item.get("ts") or item.get("due_at") or 0),
            str(item.get("title") or ""),
        )
    )
    truncated = items[:capped]
    session_events = recent_session_events(limit=8)
    recent = recent_activity(limit=6) or []
    return {
        "generated_at": current,
        "items": truncated,
        "sessions": sessions,
        "session_events": session_events,
        "summary": {
            "urgent": sum(1 for item in items if int(item.get("priority") or 0) >= 80),
            "goals_active": len(goals),
            "goals_overdue": sum(1 for item in items if item.get("kind") == "goal_overdue"),
            "tasks_total": len(tasks),
            "tasks_failed": sum(1 for item in tasks if str(item.get("state") or "").upper() == "FAILED"),
            "watches_active": len(watchers),
            "watches_updated": len(updates),
            "sessions_total": len(sessions),
            "sessions_running": sum(1 for row in sessions if str(row.get("state") or "") in ("running", "awaiting_approval")),
            "sessions_with_goals": sum(1 for row in sessions if isinstance(row.get("goal"), dict) and not row["goal"].get("complete")),
            "session_events_recent": len(session_events),
        },
        "activity": recent[:3],
    }


def briefing_brief(limit: int = 5) -> str:
    """Render a compact prompt block for Firmiana's conversation/self-run."""
    try:
        digest = build_briefing(limit=limit)
    except Exception:
        logger.debug("briefing render failed", exc_info=True)
        return ""
    summary = digest.get("summary") or {}
    items = digest.get("items") or []
    sessions = digest.get("sessions") or []
    lines = [
        "## Needs attention (Firmiana briefing)",
        (
            f"Active goals: {summary.get('goals_active', 0)}; overdue: "
            f"{summary.get('goals_overdue', 0)}; tasks: {summary.get('tasks_total', 0)} "
            f"(failed {summary.get('tasks_failed', 0)}); content watches: "
            f"{summary.get('watches_active', 0)} active, "
            f"{summary.get('watches_updated', 0)} updated in 24h; agent sessions: "
            f"{summary.get('sessions_total', 0)} visible "
            f"({summary.get('sessions_running', 0)} running, "
            f"{summary.get('sessions_with_goals', 0)} with goals)."
        ),
    ]
    if sessions:
        lines.append("Agent sessions (read-only oversight):")
        for row in sessions[:6]:
            name = str(row.get("name") or row.get("session_id") or "Session")
            state = str(row.get("state") or "idle")
            mode = str(row.get("mode") or "normal")
            parts = [f"- {name} [{state}/{mode}]"]
            goal = row.get("goal")
            if isinstance(goal, dict):
                pending = goal.get("pending") or []
                nxt = f", next: {pending[0]}" if pending else ""
                parts.append(
                    f"goal[{goal.get('kind') or 'goal'}]: "
                    f"{goal.get('title') or ''} "
                    f"({int(goal.get('done') or 0)}/{int(goal.get('total') or 0)} done"
                    f"{', complete' if goal.get('complete') else nxt})"
                )
            recent = row.get("recent") or []
            if recent:
                last = recent[-1]
                snippet = " ".join(str(last.get("content") or "").split())[:140]
                if snippet:
                    parts.append(f"last {last.get('role') or 'msg'}: {snippet}")
            lines.append(" · ".join(parts))
    else:
        lines.append("No other agent sessions are currently active.")
    session_events = digest.get("session_events") or []
    if session_events:
        lines.append("Recent agent session events (newest first):")
        for event in session_events[:5]:
            name = str(event.get("name") or event.get("session_id") or "Session")
            reason = str(event.get("reason") or "activity")
            state = str(event.get("state") or "idle")
            goal = event.get("goal")
            goal_note = ""
            if isinstance(goal, dict) and goal.get("title"):
                goal_note = f" · goal {goal.get('title')} ({int(goal.get('done') or 0)}/{int(goal.get('total') or 0)})"
            lines.append(f"- {name}: {reason} [{state}]{goal_note}")
    if items:
        lines.append("Top items:")
        for item in items[: max(1, int(limit))]:
            detail = str(item.get("detail") or "").strip().replace("\n", " ")
            suffix = f" — {detail[:180]}" if detail else ""
            lines.append(f"- [{item.get('kind')}] {item.get('title')}{suffix}")
    else:
        lines.append("Nothing urgent is waiting; keep following active goals quietly.")
    return "\n".join(lines)
