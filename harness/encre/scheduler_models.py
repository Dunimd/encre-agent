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

__doc__ = """Data models for the Encre Agent Harness scheduler.

A pure leaf: it imports nothing from the scheduler orchestrator, so the
dependency arrow stays one-way (``scheduler -> scheduler_models``).  Owns
the value types the scheduler persists and exchanges -- the
ScheduleType``/``JobState`` enums, the ``CronSchedule`` 5-field cron with
its ``next_fire`` calculator, the ``JobExecution`` and ``ScheduledJob``
records with their ``to_dict``/``from_dict`` serialization contracts, and
the ``WakeIntent`` + ``_build_wake_prompt`` pair used to wake the agent.
"""


import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Any

from encre.logging_config import get_logger
from encre.time_format import format_datetime, resolve_timezone, to_configured_datetime

logger = get_logger("encre.scheduler")


class ScheduleType(Enum):
    ONE_SHOT = auto()
    RECURRING = auto()


class JobState(Enum):
    PENDING = auto()
    RUNNING = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()


@dataclass
class CronSchedule:
    """5-field cron expression: minute hour dom month dow"""

    minute: str = "*"
    hour: str = "*"
    day_of_month: str = "*"
    month: str = "*"
    day_of_week: str = "*"

    @classmethod
    def parse(cls, expr: str) -> CronSchedule:
        fields = expr.strip().split()
        if len(fields) != 5:
            raise ValueError(f"Invalid cron expression: {expr}. Expected 5 fields.")
        return cls(*fields)

    def to_expression(self) -> str:
        return f"{self.minute} {self.hour} {self.day_of_month} {self.month} {self.day_of_week}"

    def _match_field(self, value: int, field: str) -> bool:
        """Check if a numeric value matches a cron field."""
        for part in field.split(","):
            part = part.strip()
            if part == "*":
                return True
            if "/" in part:
                base_str, step_str = part.split("/")
                step = int(step_str)
                if base_str == "*":
                    if value % step == 0:
                        return True
                else:
                    base = int(base_str)
                    if value >= base and (value - base) % step == 0:
                        return True
            elif "-" in part:
                lo_s, hi_s = part.split("-")
                lo, hi = int(lo_s), int(hi_s)
                if lo <= value <= hi:
                    return True
            else:
                try:
                    if int(part) == value:
                        return True
                except ValueError:
                    logger.debug("exception suppressed", exc_info=True)
        return False

    @staticmethod
    def _normalize_dow(field: str) -> str:
        """Convert named days to numbers. Cron: 0=Sun, 1=Mon, ..., 6=Sat, 7=Sun."""
        _dow_map = {"sun": "0", "mon": "1", "tue": "2", "wed": "3", "thu": "4", "fri": "5", "sat": "6"}
        result = field.lower()
        for name, num in _dow_map.items():
            result = result.replace(name, num)
        return result

    @staticmethod
    def _weekday_cron(year: int, month: int, day: int) -> int:
        """Return cron-style weekday (0=Sun, 1=Mon, ..., 6=Sat)."""

        py_wday = datetime(year, month, day).weekday()  # 0=Mon, 6=Sun
        return (py_wday + 1) % 7  # Convert to 0=Sun

    def next_fire(self, from_ts: float | None = None) -> float | None:
        """Calculate the next fire time from the given timestamp.
        Returns None if no match within the next year.
        """
        if from_ts is None:
            from_ts = time.time()
        # Evaluate cron in the user's configured timezone so e.g. ``0 9 * * *``
        # fires at 09:00 there regardless of the host's OS timezone.
        zone = resolve_timezone()
        lt = to_configured_datetime(from_ts, zone)
        current = [lt.year, lt.month, lt.day, lt.hour, lt.minute]
        current[4] += 1  # increment minute

        # Pre-normalize DOW field -- convert named days to numbers once
        normalized_dow = self._normalize_dow(self.day_of_week)

        max_iter = 525600  # 1 year in minutes
        for _ in range(max_iter):
            year, month, day, hour, minute = current
            # Normalize
            if minute >= 60:
                minute = 0
                hour += 1
            if hour >= 24:
                hour = 0
                day += 1
            days_in_month = [
                31,
                29 if (year % 400 == 0 or (year % 4 == 0 and year % 100 != 0)) else 28,
                31,
                30,
                31,
                30,
                31,
                31,
                30,
                31,
                30,
                31,
            ]
            if day > days_in_month[month - 1]:
                day = 1
                month += 1
            if month > 12:
                month = 1
                year += 1

            current = [year, month, day, hour, minute]

            if (
                self._match_field(minute, self.minute)
                and self._match_field(hour, self.hour)
                and self._match_field(day, self.day_of_month)
                and self._match_field(month, self.month)
                and self._match_field(
                    self._weekday_cron(year, month, day),
                    normalized_dow,
                )
            ):
                from datetime import datetime

                dt = datetime(year, month, day, hour, minute, tzinfo=zone)
                return dt.timestamp()

            current[4] += 1  # next minute
        return None


_EXECUTION_STATE_LABELS = {
    "queued": "PENDING",
    "running": "RUNNING",
    "waiting": "PENDING",
    "completed": "COMPLETED",
    "failed": "FAILED",
    "cancelled": "CANCELLED",
    "quarantined": "FAILED",
}


@dataclass
class JobExecution:
    """Read-only projection of one durable scheduler execution record.

    ``execution_id`` identifies the ``scheduler_run`` record owned by
    :class:`~encre.execution.kernel.ExecutionKernel`. The sub-agent transcript
    remains under ``<data_dir>/sub_agents/<session_id>/``; this value object
    carries only the lightweight history fields needed by the automation UI.

    ``from_dict`` remains as the one-time legacy-history migration decoder.
    """

    time: float
    state: str
    result: str
    session_id: str | None = None
    fail_count: int = 0
    name: str = ""
    job_id: str = ""
    execution_id: str = ""

    @property
    def entry_id(self) -> str:
        """Return the stable history identity used by automation clients."""
        return self.execution_id or f"{self.job_id}_{self.time}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "time": self.time,
            "state": self.state,
            "result": self.result,
            "session_id": self.session_id,
            "fail_count": self.fail_count,
            "name": self.name,
            "job_id": self.job_id,
            "execution_id": self.execution_id,
        }

    @classmethod
    def from_record(cls, record: Any) -> JobExecution:
        """Project a durable ``scheduler_run`` record into a history entry."""
        payload = record.payload or {}
        stored = record.result or {}
        started_at = float(
            stored.get("started_at")
            or payload.get("fired_at")
            or record.created_at
        )
        state = str(stored.get("state_label") or _EXECUTION_STATE_LABELS.get(
            record.status.value,
            "FAILED",
        ))
        return cls(
            time=started_at,
            state=state,
            result=str(stored.get("result") or record.error or ""),
            session_id=stored.get("session_id") or payload.get("session_id"),
            fail_count=int(stored.get("fail_count") or 0),
            name=str(payload.get("custom_name") or payload.get("name") or ""),
            job_id=str(payload.get("job_id") or ""),
            execution_id=record.execution_id,
        )

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> JobExecution:
        """Decode a legacy ``automation_history.json`` entry for migration."""
        return cls(
            time=d["time"],
            state=d["state"],
            result=d.get("result", ""),
            session_id=d.get("session_id"),
            fail_count=d.get("fail_count", 0),
            name=d.get("name", ""),
            job_id=d.get("job_id", ""),
            execution_id=d.get("execution_id", ""),
        )


@dataclass
class ScheduledJob:
    """A job scheduled for future execution.

    Supports both simple prompt-based execution and DAG workflow
    execution.  When ``dag_definition`` is set, the scheduler uses
    :class:`encre.dag.executor.DagExecutor` to run the workflow
    instead of submitting the prompt directly to the agent.
    """

    id: str
    name: str
    prompt: str
    schedule_type: ScheduleType
    cron: CronSchedule | None = None
    fire_at: float | None = None  # absolute timestamp for one-shot
    state: JobState = JobState.PENDING
    created_at: float = field(default_factory=time.time)
    last_fired: float | None = None
    last_result: str | None = None
    fail_count: int = 0
    max_failures: int = 3
    suspended: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    model_index: int = -1
    session_id: str | None = None
    _agent_config: dict[str, Any] | None = None
    # DAG workflow fields -- when set, the job executes a multi-step
    # DAG instead of a single prompt.  ``dag_definition`` is a JSON
    # string compatible with ``EncreTaskPlanner.plan_from_json()``.
    dag_definition: str = ""
    push_gateways: list[str] = field(default_factory=list)
    # Per-task user-facing notification policy (a triggers.NotifyPolicy
    # value: always | on_change | on_failure | digest | never).
    notify_policy: str = "on_change"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "prompt": self.prompt,
            "schedule_type": self.schedule_type.name,
            "cron": self.cron.to_expression() if self.cron else None,
            "fire_at": self.fire_at,
            "state": self.state.name,
            "suspended": self.suspended,
            "created_at": self.created_at,
            "last_fired": self.last_fired,
            "last_result": self.last_result,
            "fail_count": self.fail_count,
            "max_failures": self.max_failures,
            "metadata": self.metadata,
            "model_index": self.model_index,
            "session_id": self.session_id,
            "agent_config": self._agent_config,
            "dag_definition": self.dag_definition,
            "push_gateways": list(self.push_gateways),
            "notify_policy": self.notify_policy,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScheduledJob:
        job = cls(
            id=data["id"],
            name=data["name"],
            prompt=data["prompt"],
            schedule_type=ScheduleType[data["schedule_type"]],
            cron=CronSchedule.parse(data["cron"]) if data.get("cron") else None,
            fire_at=data.get("fire_at"),
            state=JobState[data.get("state", "PENDING")],
            created_at=data.get("created_at", 0),
            last_fired=data.get("last_fired"),
            last_result=data.get("last_result"),
            fail_count=data.get("fail_count", 0),
            max_failures=data.get("max_failures", 3),
            suspended=data.get("suspended", False),
            metadata=data.get("metadata", {}),
            model_index=data.get("model_index", -1),
            dag_definition=data.get("dag_definition", ""),
            push_gateways=data.get("push_gateways", []),
            notify_policy=data.get("notify_policy", "on_change"),
        )
        job.session_id = data.get("session_id")
        job._agent_config = data.get("agent_config")
        return job


@dataclass
class WakeIntent:
    """Core -> Harness contract for a commitment wake.

    The Core layer (resident runtime) detects a due commitment in the memory
    graph and emits one intent per notification. The envelope is fully
    self-contained: everything the executor needs rides in ``prompt`` -- the
    harness reads no global state, runs once, and keeps nothing afterwards.
    When the scheduler sinks into Rust, this is the exact shape the native
    watcher will emit.
    """

    commitment_id: str
    content: str
    deadline_ts: float
    notify_stage: int
    max_reminds: int
    prompt: str
    push_gateways: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "commitment_id": self.commitment_id,
            "content": self.content,
            "deadline_ts": self.deadline_ts,
            "notify_stage": self.notify_stage,
            "max_reminds": self.max_reminds,
            "push_gateways": list(self.push_gateways),
        }


def _build_wake_prompt(
    commitment_id: str,
    content: str,
    deadline_ts: float,
    notify_stage: int,
    max_reminds: int,
) -> str:
    """Assemble the self-contained wake prompt for one commitment notification.

    Stage 1 is the pre-deadline warning; later stages are at/after the
    deadline. The prompt instructs the executor to verify the outcome, close
    the node when done, and report concisely -- in the user's language.
    """
    deadline_text = format_datetime(deadline_ts, seconds=True)
    stage_text = "pre-deadline warning" if notify_stage <= 1 else "deadline reached or overdue"
    return (
        "You were woken by the resident commitment watcher. A commitment has "
        "reached its notification point.\n\n"
        f"Commitment (id: {commitment_id}): {content}\n"
        f"Deadline: {deadline_text}\n"
        f"Notification: {notify_stage}/{max_reminds} ({stage_text})\n\n"
        "Tasks:\n"
        "1. Verify whether this commitment has been fulfilled "
        "(use memory_search and any relevant tools to check).\n"
        "2. If it is fulfilled, close it: "
        f'memory_update(ref="{commitment_id}", commitment_status="done").\n'
        "3. If it is not fulfilled, do whatever is practical to help right "
        "now (gather what is missing, draft the next step, prepare a "
        "concrete plan), then report what the user must know and do next.\n\n"
        "Report concisely, in the user's language."
    )
