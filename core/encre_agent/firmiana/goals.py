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

__doc__ = """Firmiana's long-running goals and responsibilities.

A flagship personal agent is not only reactive: it keeps track of what the user
is working toward, what it is watching for them, and what the next step is.
This module is the product-layer goal ledger (``<data>/firmiana/goals.json``).
Goals are written through the ``firmiana_goal`` manage verb or the settings
panel, included in Firmiana's prompt/self-run brief so unattended work can
advance them, and linked to real scheduled tasks created via ``firmiana_task``.
"""

import threading
import time
import uuid
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import read_json, write_json
from encre.storage.keys import storage_key

from encre_agent.firmiana.activity import FirmianaActivityLog, record_activity
from encre_agent.firmiana.times import parse_timestamp

logger = get_logger(__name__)

__all__ = [
    "FIRMIANA_GOAL_STATUSES",
    "FirmianaGoalStore",
    "get_firmiana_goal_store",
    "goals_brief",
]

FIRMIANA_GOAL_STATUSES: tuple[str, ...] = ("active", "paused", "done", "dropped")
_STATUS_ORDER = {"active": 0, "paused": 1, "done": 2, "dropped": 3}
_MAX_TITLE = 160
_MAX_DETAIL = 2000
_MAX_NEXT_STEP = 500
_MAX_GOALS = 100


def _clamp_text(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit].strip()


def _coerce_progress(value: Any, *, fallback: int = 0) -> int:
    if value is None or value == "":
        return fallback
    try:
        number = int(float(value))
    except (TypeError, ValueError) as exc:
        raise ValueError("progress must be a number between 0 and 100") from exc
    if number < 0 or number > 100:
        raise ValueError("progress must be between 0 and 100")
    return number


def _coerce_due_at(value: Any) -> float | None:
    try:
        return parse_timestamp(value, field="due_at")
    except ValueError as exc:
        raise ValueError(str(exc)) from exc


class FirmianaGoalStore:
    """Thread-safe persisted ledger of Firmiana's goals and responsibilities."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root
        self._lock = threading.Lock()
        self._activity = FirmianaActivityLog(root) if root is not None else None

    def _path(self) -> str:
        if self._root is not None:
            return str(Path(self._root) / "goals.json")
        return storage_key("firmiana", "goals.json")

    def _load(self) -> list[dict[str, Any]]:
        try:
            raw = read_json(self._path(), default=None)
        except Exception:
            logger.debug("goals load skipped", exc_info=True)
            return []
        items = raw.get("goals") if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            return []
        goals: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            goal_id = str(item.get("id") or "").strip()
            title = _clamp_text(item.get("title"), _MAX_TITLE)
            if not goal_id or not title:
                continue
            status = str(item.get("status") or "").strip().lower()
            if status not in FIRMIANA_GOAL_STATUSES:
                status = "active"
            try:
                progress = _coerce_progress(item.get("progress"), fallback=0)
            except ValueError:
                progress = 0
            try:
                due_at = _coerce_due_at(item.get("due_at"))
            except ValueError:
                due_at = None
            goal: dict[str, Any] = {
                "id": goal_id,
                "title": title,
                "detail": _clamp_text(item.get("detail"), _MAX_DETAIL),
                "status": status,
                "progress": progress,
                "next_step": _clamp_text(item.get("next_step"), _MAX_NEXT_STEP),
                "due_at": due_at,
                "created_at": float(item.get("created_at") or 0.0),
                "updated_at": float(item.get("updated_at") or 0.0),
                "last_note": _clamp_text(item.get("last_note"), _MAX_NEXT_STEP),
                "job_ids": [
                    str(job_id)
                    for job_id in list(item.get("job_ids") or [])
                    if str(job_id).strip()
                ],
            }
            completed_at = item.get("completed_at")
            if isinstance(completed_at, (int, float)):
                goal["completed_at"] = float(completed_at)
            goals.append(goal)
        return goals

    def _save(self, goals: list[dict[str, Any]]) -> None:
        write_json(
            self._path(),
            {"goals": goals, "updated_at": time.time()},
        )

    @staticmethod
    def _sort(goals: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            goals,
            key=lambda item: (
                _STATUS_ORDER.get(str(item.get("status") or ""), 9),
                -float(item.get("updated_at") or 0.0),
            ),
        )

    def create_goal(
        self,
        *,
        title: str,
        detail: str = "",
        next_step: str = "",
        progress: int = 0,
        due_at: float | None = None,
    ) -> dict[str, Any]:
        """Create one active goal and record it as activity."""
        clean_title = _clamp_text(title, _MAX_TITLE)
        if not clean_title:
            raise ValueError("goal title is required")
        now = time.time()
        goal: dict[str, Any] = {
            "id": f"g_{uuid.uuid4().hex[:10]}",
            "title": clean_title,
            "detail": _clamp_text(detail, _MAX_DETAIL),
            "status": "active",
            "progress": _coerce_progress(progress, fallback=0),
            "next_step": _clamp_text(next_step, _MAX_NEXT_STEP),
            "due_at": _coerce_due_at(due_at),
            "created_at": now,
            "updated_at": now,
            "last_note": "",
            "job_ids": [],
        }
        with self._lock:
            goals = self._load()
            if len(goals) >= _MAX_GOALS:
                raise ValueError(f"at most {_MAX_GOALS} goals are supported")
            goals.append(goal)
            self._save(goals)
        self._record("goal_created", goal, goal.get("next_step") or goal.get("detail"))
        return dict(goal)

    def _find(self, goals: list[dict[str, Any]], goal_id: str) -> dict[str, Any] | None:
        target = str(goal_id or "").strip()
        for goal in goals:
            if goal.get("id") == target:
                return goal
        return None

    def update_goal(self, goal_id: str, **fields: Any) -> dict[str, Any]:
        """Update editable content fields of an existing goal."""
        allowed = {"title", "detail", "next_step", "progress", "due_at"}
        provided = {key: value for key, value in fields.items() if value is not None}
        unknown = sorted(set(provided) - allowed)
        if unknown:
            raise ValueError(f"unknown goal field(s): {', '.join(unknown)}")
        with self._lock:
            goals = self._load()
            goal = self._find(goals, goal_id)
            if goal is None:
                raise ValueError("goal not found")
            if "title" in provided:
                title = _clamp_text(provided["title"], _MAX_TITLE)
                if not title:
                    raise ValueError("goal title is required")
                goal["title"] = title
            if "detail" in provided:
                goal["detail"] = _clamp_text(provided["detail"], _MAX_DETAIL)
            if "next_step" in provided:
                goal["next_step"] = _clamp_text(provided["next_step"], _MAX_NEXT_STEP)
            if "progress" in provided:
                goal["progress"] = _coerce_progress(provided["progress"])
            if "due_at" in provided:
                goal["due_at"] = _coerce_due_at(provided["due_at"])
            goal["updated_at"] = time.time()
            self._save(goals)
            result = dict(goal)
        self._record("goal_updated", result, result.get("next_step") or result.get("last_note"))
        return result

    def record_progress(
        self,
        goal_id: str,
        *,
        note: str = "",
        progress: int | None = None,
        next_step: str | None = None,
    ) -> dict[str, Any]:
        """Record a progress update (note / progress / next step) on a goal."""
        clean_note = _clamp_text(note, _MAX_NEXT_STEP)
        with self._lock:
            goals = self._load()
            goal = self._find(goals, goal_id)
            if goal is None:
                raise ValueError("goal not found")
            if progress is not None:
                goal["progress"] = _coerce_progress(progress)
            if next_step is not None:
                goal["next_step"] = _clamp_text(next_step, _MAX_NEXT_STEP)
            if clean_note:
                goal["last_note"] = clean_note
            goal["updated_at"] = time.time()
            self._save(goals)
            result = dict(goal)
        self._record(
            "goal_progress",
            result,
            clean_note or result.get("next_step") or f"{result['progress']}%",
        )
        return result

    def set_status(self, goal_id: str, action: str) -> dict[str, Any]:
        """Apply a status transition: complete, pause, resume or drop."""
        op = str(action or "").strip().lower()
        if op not in {"complete", "pause", "resume", "drop"}:
            raise ValueError("status action must be complete, pause, resume or drop")
        with self._lock:
            goals = self._load()
            goal = self._find(goals, goal_id)
            if goal is None:
                raise ValueError("goal not found")
            current = str(goal.get("status") or "active")
            if op == "complete":
                goal["status"] = "done"
                goal["progress"] = 100
                goal["completed_at"] = time.time()
            elif op == "pause":
                if current == "done":
                    raise ValueError("a completed goal cannot be paused; resume or drop it")
                goal["status"] = "paused"
            elif op == "resume":
                if current not in {"paused", "done", "dropped"}:
                    raise ValueError("only a paused, completed or dropped goal can be resumed")
                goal["status"] = "active"
                goal.pop("completed_at", None)
            else:
                goal["status"] = "dropped"
            goal["updated_at"] = time.time()
            self._save(goals)
            result = dict(goal)
        kind = {
            "complete": "goal_completed",
            "pause": "goal_paused",
            "resume": "goal_resumed",
            "drop": "goal_dropped",
        }[op]
        self._record(kind, result, result.get("next_step") or result.get("last_note"))
        return result

    def add_job(self, goal_id: str, job_id: str) -> dict[str, Any] | None:
        """Link a scheduled task to a goal (no-op for an unknown goal)."""
        target = str(job_id or "").strip()
        if not target:
            return None
        with self._lock:
            goals = self._load()
            goal = self._find(goals, goal_id)
            if goal is None:
                return None
            jobs = list(goal.get("job_ids") or [])
            if target not in jobs:
                jobs.append(target)
                goal["job_ids"] = jobs
                goal["updated_at"] = time.time()
                self._save(goals)
            return dict(goal)

    def list_goals(
        self,
        *,
        status: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """List goals sorted by priority and recency."""
        with self._lock:
            goals = self._load()
        if status:
            wanted = str(status).strip().lower()
            goals = [goal for goal in goals if goal.get("status") == wanted]
        goals = self._sort(goals)
        if limit is not None and int(limit) > 0:
            goals = goals[: int(limit)]
        return [dict(goal) for goal in goals]

    def summary(self) -> dict[str, int]:
        """Return per-status goal counts."""
        with self._lock:
            goals = self._load()
        counts = {status: 0 for status in FIRMIANA_GOAL_STATUSES}
        for goal in goals:
            status = str(goal.get("status") or "active")
            if status in counts:
                counts[status] += 1
        counts["total"] = len(goals)
        return counts

    def _record(self, kind: str, goal: dict[str, Any], detail: Any) -> None:
        try:
            record = self._activity.record if self._activity is not None else record_activity
            record(
                kind,
                title=str(goal.get("title") or ""),
                detail=str(detail or ""),
                goal_id=str(goal.get("id") or ""),
                metadata={"status": goal.get("status"), "progress": goal.get("progress")},
            )
        except Exception:
            logger.debug("goal activity record failed", exc_info=True)


_shared_goals: FirmianaGoalStore | None = None
_goals_lock = threading.Lock()


def get_firmiana_goal_store() -> FirmianaGoalStore:
    """Return the process-wide Firmiana goal store (created lazily)."""
    global _shared_goals
    with _goals_lock:
        if _shared_goals is None:
            _shared_goals = FirmianaGoalStore()
        return _shared_goals


def goals_brief(limit: int = 6) -> str:
    """Render open goals as a compact prompt block for Firmiana turns/self-runs."""
    try:
        goals = [
            goal
            for goal in get_firmiana_goal_store().list_goals()
            if goal.get("status") in {"active", "paused"}
        ]
    except Exception:
        return ""
    if not goals:
        return ""
    lines = ["## Goals and responsibilities"]
    for goal in goals[: max(1, int(limit))]:
        status = "paused" if goal.get("status") == "paused" else "active"
        parts = [
            f"[{goal.get('id')}] {goal.get('title')}",
            f"{status} {int(goal.get('progress') or 0)}%",
        ]
        next_step = str(goal.get("next_step") or "").strip()
        if next_step:
            parts.append(f"next: {next_step}")
        due_at = goal.get("due_at")
        if due_at:
            try:
                from encre.time_format import format_datetime

                parts.append(f"due: {format_datetime(float(due_at), include_year=True)}")
            except Exception:
                pass
        lines.append("- " + " · ".join(parts))
    lines.append(
        "Advance these goals when you have a useful next step; update them with the "
        "manage tool action firmiana_goal (op=progress), and tie scheduled follow-ups "
        "to them via firmiana_task with goal_id."
    )
    return "\n".join(lines)
