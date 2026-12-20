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

import asyncio
import contextlib
import hashlib
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from encre.execution import (
    ExecutionConflict,
    ExecutionStatus,
    LostExecutionOwnership,
    get_execution_kernel,
)
from encre.logging_config import get_logger
from encre.scheduler_models import (
    CronSchedule,
    JobExecution,
    JobState,
    ScheduledJob,
    ScheduleType,
    WakeIntent,
    _build_wake_prompt,
)
from encre.storage.io import read_text as read_stored_text
from encre.storage.io import write_text as write_stored_text
from encre.time_format import format_datetime

logger = get_logger("encre.scheduler")


class CommitmentWatcher:
    """Core-side consumer of the Firmiana governor's commitment announcements.

    The governor's single commitment scan (harness side) writes the stage
    metadata and announces each transition as a ``commitment_due`` surface
    event.  This watcher converts one announcement into a
    :class:`WakeIntent` dispatched through the scheduler's standard one-shot
    pipeline, so execution, history, progress streaming and gateway push all
    reuse the existing automation path unchanged.  It runs no scan loop of
    its own -- there is exactly one scanner, and it lives in the governor.
    """

    def __init__(
        self,
        scheduler: EncreScheduler,
        push_gateways: list[str] | Callable[[], list[str]] | None = None,
        agent_config: dict[str, Any] | None = None,
    ) -> None:
        self._scheduler = scheduler
        # Static list or a provider callable -- a callable lets the Core
        # resolve the currently-connected gateways at dispatch time, so
        # adapters that come online later still receive wakes.
        if callable(push_gateways):
            self._push_gateways_fn = push_gateways
        else:
            resolved = list(push_gateways or [])
            self._push_gateways_fn = lambda: resolved
        self._agent_config = agent_config

    def on_commitment_due(self, payload: dict[str, Any]) -> WakeIntent | None:
        """Handle one ``commitment_due`` announcement: build and dispatch.

        The governor already wrote the stage metadata before announcing, so
        a crash between announce and dispatch can skip one wake but never
        spam duplicates.

        Args:
            payload: The event payload (``entry_id``/``stage``/
                ``max_reminds``/``deadline_ts``/``content``).

        Returns:
            The dispatched :class:`WakeIntent`, or ``None`` when the
            announcement lacks a usable deadline.
        """
        entry_id = str(payload.get("entry_id", "") or "")
        try:
            stage = int(payload.get("stage") or 0)
        except (TypeError, ValueError):
            stage = 0
        try:
            deadline_ts = float(payload.get("deadline_ts") or 0.0)
        except (TypeError, ValueError):
            return None
        try:
            max_reminds = max(1, int(payload.get("max_reminds") or 2))
        except (TypeError, ValueError):
            max_reminds = 2
        content = str(payload.get("content", "") or "")
        if not entry_id or deadline_ts <= 0.0:
            return None
        intent = WakeIntent(
            commitment_id=entry_id,
            content=content,
            deadline_ts=deadline_ts,
            notify_stage=stage,
            max_reminds=max_reminds,
            prompt=_build_wake_prompt(entry_id, content, deadline_ts, stage, max_reminds),
            push_gateways=list(self._push_gateways_fn() or []),
        )
        self._dispatch(intent)
        logger.info(
            "[commitment_watcher] wake dispatched: commitment={} stage={}/{}",
            entry_id,
            stage,
            max_reminds,
        )
        return intent

    def _dispatch(self, intent: WakeIntent) -> None:
        """Hand the intent to the scheduler's standard one-shot pipeline."""
        self._scheduler.schedule(
            name=f"commitment wake {intent.commitment_id[:8]}",
            prompt=intent.prompt,
            fire_at=time.time() + 1.0,
            max_failures=1,
            metadata={
                "origin": "commitment_wake",
                "commitment_id": intent.commitment_id,
                "notify_stage": intent.notify_stage,
                "wake": intent.to_dict(),
            },
            agent_config=self._agent_config,
            push_gateways=list(intent.push_gateways),
        )


class EncreScheduler:
    """Persistent cron-based job scheduler for autonomous agent workflows.

    Jobs survive restarts when `durable_path` is set.
    Supports one-shot reminders and recurring cron jobs.

    Usage:
        sched = EncreScheduler()  # persists to <data_root>/jobs.json when durable_path is set
        job_id = sched.schedule(
            name="daily PR review",
            prompt="Review all open PRs and report issues",
            cron="0 9 * * 1-5",
        )
        await sched.start(agent)  # starts background polling
    """

    def __init__(
        self,
        durable_path: str = "",
        poll_interval_seconds: float = 30.0,
        execution_kernel: Any = None,
    ) -> None:
        self._jobs: dict[str, ScheduledJob] = {}
        if not durable_path:
            from encre.config import get_data_dir

            durable_path = str(get_data_dir() / "runtime" / "jobs.json")
        self._durable_path = Path(durable_path)
        self._history_path = self._durable_path.with_name("automation_history.json")
        self._history_namespace = hashlib.sha256(
            str(self._durable_path).encode("utf-8")
        ).hexdigest()[:16]
        self._poll_interval = poll_interval_seconds
        # Short-lived projection caches. The automation panel builds the whole
        # history on every broadcast, and the poll loop asks for the same data
        # every tick. Re-reading every durable record file for each of those
        # calls scales with history size, so projections are memoised briefly
        # and invalidated on every local mutation.
        self._history_cache: list[JobExecution] = []
        self._history_cache_at = 0.0
        self._latest_cache: dict[str, JobExecution] = {}
        self._latest_cache_at = 0.0
        # Wall-clock moment this scheduler session began. Recurring jobs only
        # fire for occurrences that fall within this session; occurrences that
        # passed while the process was offline are skipped (never fired late).
        self._started_at: float = time.time()
        self._running = False
        self._task: asyncio.Task[Any] | None = None
        # Background tasks for in-flight automation jobs. Automations are
        # unrestricted: any number may run concurrently (bounded only by the
        # machine), so each due job is launched as its own task and tracked
        # here to keep a strong reference and surface any crash.
        self._job_tasks: set[asyncio.Task[Any]] = set()
        self._agent_factory: Callable[[dict[str, Any] | None], Any] | None = None
        self._on_complete: Callable[[ScheduledJob], None] | None = None
        self._on_progress: Callable[[ScheduledJob, str, dict[str, Any]], Awaitable[None]] | None = None
        self._execution_kernel = execution_kernel or get_execution_kernel()

        self._load()
        try:
            self._execution_kernel.recover_orphaned()
            self._recover_interrupted_runs()
        except Exception:
            logger.warning("[scheduler] execution recovery failed", exc_info=True)

    def schedule(
        self,
        name: str,
        prompt: str,
        cron: str = "",
        fire_at: float | None = None,
        max_failures: int = 3,
        metadata: dict[str, Any] | None = None,
        agent_config: dict[str, Any] | None = None,
        model_index: int = -1,
        push_gateways: list[str] | None = None,
    ) -> str:
        """Schedule a new job. Returns the job ID."""
        import uuid

        job_id = uuid.uuid4().hex[:12]

        if cron:
            schedule_type = ScheduleType.RECURRING
            cron_obj = CronSchedule.parse(cron)
        elif fire_at:
            schedule_type = ScheduleType.ONE_SHOT
            cron_obj = None
        else:
            # Default: fire immediately once
            schedule_type = ScheduleType.ONE_SHOT
            cron_obj = None
            fire_at = time.time() + 1

        job = ScheduledJob(
            id=job_id,
            name=name,
            prompt=prompt,
            schedule_type=schedule_type,
            cron=cron_obj,
            fire_at=fire_at,
            max_failures=max_failures,
            metadata=metadata or {},
            model_index=model_index,
            push_gateways=push_gateways or [],
        )
        job._agent_config = agent_config
        self._jobs[job_id] = job
        if self._durable_path:
            self._save()
        return job_id

    def schedule_workflow(
        self,
        name: str,
        dag_definition: str,
        cron: str = "",
        fire_at: float | None = None,
        max_failures: int = 3,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Schedule a DAG workflow job. Returns the job ID.

        Args:
            name: Human-readable name for this workflow.
            dag_definition: JSON string compatible with
                ``EncreTaskPlanner.plan_from_json()``.  Contains
                ``tasks``, ``entry_tasks``, and ``exit_tasks``.
            cron: Optional cron expression for recurring execution.
            fire_at: Optional absolute timestamp for one-shot execution.
            max_failures: Maximum consecutive failures before suspension.
            metadata: Optional metadata dict.

        Returns:
            The newly-created job ID.
        """
        import uuid

        job_id = uuid.uuid4().hex[:12]

        if cron:
            schedule_type = ScheduleType.RECURRING
            cron_obj = CronSchedule.parse(cron)
        elif fire_at:
            schedule_type = ScheduleType.ONE_SHOT
            cron_obj = None
        else:
            schedule_type = ScheduleType.ONE_SHOT
            cron_obj = None
            fire_at = time.time() + 1

        job = ScheduledJob(
            id=job_id,
            name=name,
            prompt="",  # DAG workflows do not use the prompt directly
            schedule_type=schedule_type,
            cron=cron_obj,
            fire_at=fire_at,
            max_failures=max_failures,
            metadata=metadata or {},
            dag_definition=dag_definition,
        )
        self._jobs[job_id] = job
        if self._durable_path:
            self._save()
        return job_id

    def cancel(self, job_id: str) -> bool:
        """Cancel a pending or recurring job."""
        job = self._jobs.get(job_id)
        if job is None:
            return False
        job.state = JobState.CANCELLED
        if self._durable_path:
            self._save()
        return True

    def toggle_job(self, job_id: str) -> bool:
        """Suspend or resume a job. Returns True if now running (resumed), False if suspended."""
        job = self._jobs.get(job_id)
        if job is None or job.state == JobState.CANCELLED:
            return False
        job.suspended = not job.suspended
        if self._durable_path:
            self._save()
        return not job.suspended

    def update_job(
        self,
        job_id: str,
        *,
        name: str,
        prompt: str,
        cron: str,
        tag: str,
        model_index: int = -1,
        agent_config: dict[str, Any] | None = None,
        push_gateways: list[str] | None = None,
    ) -> bool:
        """Update a job's properties. Returns True on success."""
        job = self._jobs.get(job_id)
        if job is None:
            return False
        job.name = name
        job.prompt = prompt
        job.cron = CronSchedule.parse(cron) if cron else None
        job.metadata["tag"] = tag
        job.model_index = model_index
        job._agent_config = agent_config
        job.state = JobState.PENDING
        if push_gateways is not None:
            job.push_gateways = push_gateways
        if self._durable_path:
            self._save()
        return True

    def delete_job(self, job_id: str) -> bool:
        """Remove a job configuration. Execution history is preserved."""
        if job_id not in self._jobs:
            return False
        del self._jobs[job_id]
        if self._durable_path:
            self._save()
        return True

    def _scheduler_records(self) -> list[Any]:
        """Return durable records owned by the scheduler history surface."""
        return [
            record
            for record in self._execution_kernel.list_records()
            if record.kind == "scheduler_run"
            and record.payload.get("namespace") == self._history_namespace
        ]

    def _find_execution_record(self, entry_id: str) -> Any | None:
        """Resolve a stable execution id or a legacy ``job_id_timestamp`` id."""
        record = self._execution_kernel.get(entry_id)
        if (
            record is not None
            and record.kind == "scheduler_run"
            and record.payload.get("namespace") == self._history_namespace
        ):
            return record
        try:
            job_id, time_text = entry_id.rsplit("_", 1)
            wanted = float(time_text)
        except (ValueError, IndexError):
            return None
        for candidate in self._scheduler_records():
            projection = JobExecution.from_record(candidate)
            if (
                projection.job_id == job_id
                and abs((projection.time or 0.0) - wanted) < 0.001
            ):
                return candidate
        return None

    def delete_job_execution_by_session_id(self, session_id: str) -> bool:
        """Delete every durable execution projection for ``session_id``."""
        removed = False
        for record in self._scheduler_records():
            if JobExecution.from_record(record).session_id == session_id:
                self._execution_kernel.delete(record.execution_id)
                removed = True
        if removed:
            self._invalidate_execution_cache()
        return removed

    def delete_job_execution(self, entry_id: str) -> str | None:
        """Delete one execution record and return its sub-agent session id."""
        record = self._find_execution_record(entry_id)
        if record is None:
            return None
        session_id = JobExecution.from_record(record).session_id
        self._execution_kernel.delete(record.execution_id)
        self._invalidate_execution_cache()
        return session_id

    def rename_job_execution(self, entry_id: str, new_name: str) -> bool:
        """Store a per-entry display name on the durable record."""
        record = self._find_execution_record(entry_id)
        if record is None:
            return False
        self._execution_kernel.update_payload(
            record.execution_id,
            {"custom_name": new_name.strip()[:64]},
        )
        self._invalidate_execution_cache()
        return True

    def _invalidate_execution_cache(self) -> None:
        """Drop memoised projections after any local execution mutation."""
        self._history_cache = []
        self._history_cache_at = 0.0
        self._latest_cache = {}
        self._latest_cache_at = 0.0

    def get_execution_history(self) -> list[JobExecution]:
        """Project all durable firings, newest first.

        The result is memoised for one second because the automation panel
        rebuilds the full list on every broadcast while the poll loop asks for
        it every tick; without this, both scale with the number of past runs.
        """
        now = time.time()
        if self._history_cache_at and now - self._history_cache_at < 1.0:
            return list(self._history_cache)
        history = [JobExecution.from_record(record) for record in self._scheduler_records()]
        history.sort(key=lambda entry: entry.time or 0, reverse=True)
        self._history_cache = history
        self._history_cache_at = now
        return list(history)

    def latest_executions(self) -> dict[str, JobExecution]:
        """Return the newest durable firing projection for each job."""
        now = time.time()
        if self._latest_cache_at and now - self._latest_cache_at < 1.0:
            return dict(self._latest_cache)
        latest: dict[str, JobExecution] = {}
        for entry in self.get_execution_history():
            current = latest.get(entry.job_id)
            if current is None or (entry.time or 0.0) > (current.time or 0.0):
                latest[entry.job_id] = entry
        self._latest_cache = latest
        self._latest_cache_at = now
        return dict(latest)

    def _failure_streak(self, job_id: str, *, ignore_active: bool = True) -> int:
        """Count consecutive failed terminal firings for ``job_id``.

        Active firings are skipped when ``ignore_active`` is true so callers
        inside a running execution see the streak of prior terminal outcomes.
        """
        count = 0
        for entry in self.get_execution_history():
            if entry.job_id != job_id:
                continue
            if entry.state in ("RUNNING", "PENDING"):
                if ignore_active:
                    continue
                break
            if entry.state == "FAILED":
                count += 1
            else:
                break
        return count

    def _project_job(
        self,
        job: ScheduledJob,
        history: list[JobExecution] | None = None,
    ) -> ScheduledJob:
        """Build the read-only runtime view of one job definition.

        Runtime state, last result, failure streak, session identity and last
        firing time are derived from durable ``scheduler_run`` records.  The
        stored definition owns only schedule configuration, the ``CANCELLED``
        lifecycle flag, and the recurring ``last_fired`` schedule cursor.
        """
        entries = history if history is not None else self.get_execution_history()
        records = [entry for entry in entries if entry.job_id == job.id]
        latest = records[0] if records else None
        fail_streak = 0
        for entry in records:
            if entry.state == "FAILED":
                fail_streak += 1
            elif entry.state in ("COMPLETED", "CANCELLED"):
                break
        if job.state == JobState.CANCELLED:
            state = JobState.CANCELLED
        elif latest is None:
            state = JobState.PENDING
        elif latest.state in ("RUNNING", "PENDING"):
            state = JobState.RUNNING if latest.state == "RUNNING" else JobState.PENDING
        elif job.schedule_type == ScheduleType.ONE_SHOT:
            if latest.state == "COMPLETED":
                state = JobState.COMPLETED
            elif latest.state == "CANCELLED":
                state = JobState.CANCELLED
            else:
                state = JobState.FAILED
        else:
            state = (
                JobState.FAILED
                if latest.state == "FAILED" and fail_streak >= job.max_failures
                else JobState.PENDING
            )
        last_fired = job.last_fired
        if latest is not None and (last_fired is None or latest.time > last_fired):
            last_fired = latest.time
        return replace(
            job,
            state=state,
            last_fired=last_fired,
            last_result=latest.result if latest is not None else None,
            fail_count=fail_streak,
            session_id=latest.session_id if latest is not None else None,
        )

    def projected_job_state(
        self,
        job: ScheduledJob,
        latest: JobExecution | None = None,
    ) -> JobState:
        """Overlay durable firing projections on the job definition state.

        ``RUNNING`` is never persisted as a separate local authority: it is
        derived from the durable firing record. Queued and waiting claims are
        shown as ``PENDING`` because that is the automation panel's existing
        label for work that has not produced a terminal result yet.
        """
        if latest is None:
            return self._project_job(job).state
        if job.state == JobState.CANCELLED:
            return JobState.CANCELLED
        if latest.state in {"RUNNING", "PENDING"}:
            return JobState.RUNNING if latest.state == "RUNNING" else JobState.PENDING
        if job.schedule_type == ScheduleType.ONE_SHOT:
            if latest.state == "COMPLETED":
                return JobState.COMPLETED
            if latest.state == "CANCELLED":
                return JobState.CANCELLED
            return JobState.FAILED
        if latest.state == "FAILED" and self._failure_streak(job.id) >= job.max_failures:
            return JobState.FAILED
        return JobState.PENDING

    def cancel_all(self) -> int:
        """Cancel all jobs. Returns count of cancelled jobs."""
        count = 0
        history = self.get_execution_history()
        for job in self._jobs.values():
            view = self._project_job(job, history)
            if view.state in (JobState.PENDING, JobState.RUNNING):
                job.state = JobState.CANCELLED
                count += 1
        if self._durable_path and count > 0:
            self._save()
        return count

    def get_job(self, job_id: str) -> ScheduledJob | None:
        """Return a projected view of one job definition.

        The stored definition is never mutated here, so a projected
        ``RUNNING`` state can never be persisted back as a second authority.
        """
        job = self._jobs.get(job_id)
        if job is None:
            return None
        return self._project_job(job)

    def list_jobs(self, state: JobState | None = None, include_finished: bool = False) -> list[ScheduledJob]:
        """List projected job views, optionally filtered by runtime state.

        The returned objects are detached copies; callers may serialize them
        without writing projection state back into the durable job definition.
        By default, CANCELLED jobs and completed/failed ONE_SHOT jobs are
        excluded to avoid cluttering the UI with stale entries.
        """
        history = self.get_execution_history()
        jobs = [self._project_job(job, history) for job in self._jobs.values()]
        if state is not None:
            jobs = [j for j in jobs if j.state == state]
        elif not include_finished:
            jobs = [
                j
                for j in jobs
                if j.state != JobState.CANCELLED
                and not (j.schedule_type == ScheduleType.ONE_SHOT and j.state in (JobState.COMPLETED, JobState.FAILED))
            ]
        return sorted(jobs, key=lambda j: j.created_at, reverse=True)

    def on_job_complete(self, callback: Callable[[ScheduledJob], None]) -> None:
        """Register a callback for job completion."""
        self._on_complete = callback

    def on_job_progress(self, callback: Callable[[ScheduledJob, str, dict[str, Any]], Awaitable[None]]) -> None:
        """Register an async callback for real-time job execution progress.

        Called for each streaming event during ``agent.run()`` with
        the job, event type name (e.g. ``"text_delta"``), and event data dict.
        The callback is awaited so events are broadcast in order.
        """
        self._on_progress = callback

    async def start(self, agent_factory: Callable[[dict[str, Any] | None], Any]) -> None:
        """Start the background scheduler loop.

        Args:
            agent_factory: A callable(config_dict) that returns a fresh EncreAgent instance.
                          Called for each job execution with the job's stored agent_config.
        """
        self._agent_factory = agent_factory
        self._started_at = time.time()
        self._running = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """Stop the scheduler loop."""
        self._running = False
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        # Cancel any automation jobs still in flight so shutdown is clean.
        if self._job_tasks:
            for t in list(self._job_tasks):
                t.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.gather(*self._job_tasks, return_exceptions=True)
            self._job_tasks.clear()

    async def _loop(self) -> None:
        """Main scheduler loop -- polls for due jobs."""
        while self._running:
            try:
                now = time.time()
                due_jobs: list[ScheduledJob] = []
                # Durable record files are read on a worker thread: a large
                # history must never stall the shared event loop that also
                # serves chat streaming.
                history = await asyncio.to_thread(self.get_execution_history)

                for job in self._jobs.values():
                    view = self._project_job(job, history)
                    if view.state is not JobState.PENDING:
                        continue
                    if job.suspended:
                        continue
                    if job.schedule_type == ScheduleType.ONE_SHOT:
                        if job.fire_at and now >= job.fire_at:
                            due_jobs.append(job)
                        else:
                            pass
                    elif job.schedule_type == ScheduleType.RECURRING and job.cron:
                        # First occurrence: compute next_fire from the fixed
                        # creation timestamp so the result is stable across
                        # poll cycles.  Using the current poll time (now)
                        # would make next_fire keep shifting forward (e.g.
                        # "every minute" would return now+60s on every call,
                        # making now >= next_fire *always* false -- the job
                        # would never fire).
                        cursor = max(job.last_fired or 0.0, view.last_fired or 0.0)
                        next_fire = job.cron.next_fire(job.created_at) if cursor <= 0 else job.cron.next_fire(cursor)
                        if next_fire and now >= next_fire:
                            if next_fire >= self._started_at:
                                # The scheduled occurrence fell within this
                                # scheduler session, so the process was alive
                                # at that time -- fire it (normal catch-up
                                # within the same session, e.g. a poll tick
                                # a few seconds late).
                                due_jobs.append(job)
                            else:
                                # The occurrence already passed while the
                                # process was offline (e.g. the app was
                                # started after the scheduled time). Never
                                # fire a missed occurrence on startup: advance
                                # the durable schedule cursor past it so the
                                # job is armed for the next future occurrence.
                                logger.info(
                                    "[scheduler] recurring job {} (name={}) skipped a missed"
                                    " occurrence at {} (scheduler was offline);"
                                    " will wait for the next scheduled time",
                                    job.id,
                                    job.name,
                                    format_datetime(next_fire, seconds=True),
                                )
                                job.last_fired = next_fire
                        else:
                            logger.debug(
                                "[scheduler] recurring job {} not due yet: next_fire={} now={} last_fired={}",
                                job.id,
                                next_fire,
                                now,
                                cursor,
                            )
                    else:
                        logger.debug("[scheduler] job {} skipped: type={} cron={}", job.id, job.schedule_type, job.cron)

                logger.debug("[scheduler] poll: {} jobs, {} due", len(self._jobs), len(due_jobs))

                for job in due_jobs:
                    logger.info("[scheduler] executing job {} (name={})", job.id, job.name)
                    # Automations are unrestricted: launch each due job as an
                    # independent background task so any number can run in
                    # parallel (limited only by the machine), instead of
                    # serializing them one-after-another behind ``await``.
                    self._spawn_job(job)

                if self._durable_path:
                    self._save()

                await asyncio.sleep(self._poll_interval)
            except Exception as e:
                logger.exception("[scheduler] _loop iteration crashed: {}", e)
                await asyncio.sleep(self._poll_interval)

    def _spawn_job(self, job: ScheduledJob) -> None:
        """Launch a job as an independent, unrestricted background task.

        Automations run in parallel with no artificial concurrency cap: the
        only limit is what the machine can handle. The task is tracked so it
        keeps a strong reference (otherwise it could be garbage-collected
        mid-run) and so any unhandled exception is logged instead of lost.
        """
        task = asyncio.create_task(self._execute_job(job))
        self._job_tasks.add(task)

        def _done(t: asyncio.Task[Any]) -> None:
            self._job_tasks.discard(t)
            if not t.cancelled():
                exc = t.exception()
                if exc is not None:
                    logger.error("[scheduler] job {} crashed: {}", job.id, exc)

        task.add_done_callback(_done)

    async def _execute_job(self, job: ScheduledJob) -> None:
        """Claim one firing and own its durable execution lifecycle."""
        if self._agent_factory is None:
            logger.warning("[scheduler] _agent_factory is none, cannot execute job {}", job.id)
            return
        try:
            schedule_claim = self._execution_kernel.claim(
                f"scheduler:{job.id}",
                kind="scheduler_job",
                payload={"job_id": job.id, "name": job.name},
            )
        except ExecutionConflict as exc:
            logger.warning("[scheduler] job {} already owned: {}", job.id, exc)
            return

        fired_at = time.time()
        execution_id = f"scheduler_run:{job.id}:{uuid.uuid4().hex}"
        session_id = None if job.dag_definition else uuid.uuid4().hex
        execution = JobExecution(
            time=fired_at,
            state="RUNNING",
            result="",
            session_id=session_id,
            name=job.name,
            job_id=job.id,
            execution_id=execution_id,
        )
        try:
            run_claim = self._execution_kernel.claim(
                execution_id,
                kind="scheduler_run",
                payload={
                    "namespace": self._history_namespace,
                    "job_id": job.id,
                    "name": job.name,
                    "fired_at": fired_at,
                    "session_id": session_id or "",
                },
            )
        except ExecutionConflict as exc:
            logger.warning("[scheduler] firing {} already owned: {}", execution_id, exc)
            self._settle_schedule_claim(schedule_claim, ExecutionStatus.FAILED, str(exc))
            return
        self._invalidate_execution_cache()

        heartbeat = asyncio.create_task(
            self._heartbeat_claims([schedule_claim, run_claim])
        )
        status = ExecutionStatus.FAILED
        error = ""
        try:
            status = await self._execute_claimed_job(job, execution)
        except asyncio.CancelledError:
            status = ExecutionStatus.CANCELLED
            error = "scheduler job cancelled"
            execution.state = "CANCELLED"
            execution.result = error
            raise
        except BaseException as exc:
            status = ExecutionStatus.FAILED
            error = f"{type(exc).__name__}: {exc}"
            execution.state = "FAILED"
            execution.result = error
            raise
        finally:
            heartbeat.cancel()
            with contextlib.suppress(BaseException):
                await heartbeat
            self._settle_run_claim(run_claim, status, execution, error)
            self._settle_schedule_claim(schedule_claim, status, error)
            self._invalidate_execution_cache()
        await self._notify_finished(job, execution)

    async def _notify_finished(self, job: ScheduledJob, execution: JobExecution) -> None:
        """Broadcast the settled terminal projection to transport listeners."""
        projected = self.get_job(job.id) or job
        if self._on_progress:
            try:
                err_code = ""
                if execution.state == "FAILED":
                    try:
                        from encre.errors import classify_error_code

                        err_code = classify_error_code(execution.result or "").value
                    except Exception:
                        err_code = "AUTOMATION_EXECUTION_FAILED"
                await self._on_progress(
                    projected,
                    "finish",
                    {
                        "state": execution.state,
                        "result": (execution.result or "")[:2000],
                        "error_code": err_code,
                    },
                )
            except Exception:
                logger.warning("[scheduler] progress callback failed for 'finish' event", exc_info=True)
        if self._on_complete:
            try:
                self._on_complete(projected)
            except Exception:
                logger.warning("[scheduler] on_complete callback failed for job {}", job.id, exc_info=True)

    def _settle_schedule_claim(self, claim: Any, status: ExecutionStatus, error: str) -> None:
        """Close the per-job scheduler mutex under its current fence."""
        try:
            self._execution_kernel.settle(claim, status, error=error)
        except LostExecutionOwnership:
            logger.warning(
                "[scheduler] lost schedule fence for {}",
                claim.execution_id,
            )

    def _settle_run_claim(
        self,
        claim: Any,
        status: ExecutionStatus,
        execution: JobExecution,
        error: str,
    ) -> None:
        """Persist the final history projection on the firing record."""
        if execution.state == "RUNNING":
            # Early-return or factory-failure paths never reached the normal
            # state assignment; settle must not leave a permanent RUNNING row.
            execution.state = (
                "COMPLETED"
                if status is ExecutionStatus.COMPLETED
                else "CANCELLED"
                if status is ExecutionStatus.CANCELLED
                else "FAILED"
            )
        try:
            self._execution_kernel.settle(
                claim,
                status,
                result={
                    "started_at": execution.time,
                    "finished_at": time.time(),
                    "state_label": execution.state,
                    "result": execution.result[:5000],
                    "session_id": execution.session_id or "",
                    "fail_count": execution.fail_count,
                },
                error=error,
            )
        except LostExecutionOwnership:
            logger.warning(
                "[scheduler] lost run fence for {}",
                claim.execution_id,
            )

    async def _heartbeat_claims(self, claims: list[Any]) -> None:
        """Keep the schedule mutex and current firing leases alive."""
        interval = max(1.0, float(self._execution_kernel.lease_seconds) / 3.0)
        while True:
            await asyncio.sleep(interval)
            for claim in claims:
                try:
                    await asyncio.to_thread(self._execution_kernel.heartbeat, claim)
                except LostExecutionOwnership:
                    logger.error(
                        "[scheduler] execution fence lost: {}",
                        claim.execution_id,
                    )
                except Exception:
                    logger.warning(
                        "[scheduler] execution heartbeat failed: {}",
                        claim.execution_id,
                        exc_info=True,
                    )

    async def _execute_claimed_job(
        self,
        job: ScheduledJob,
        exec_entry: JobExecution,
    ) -> ExecutionStatus:
        """Execute a single scheduled job.

        Every job execution is ALWAYS a sub-agent -- the same ``agent``
        tool path used by the main conversation. The parent ``EncreAgent``
        built by ``agent_factory`` is just a config/transport holder;
        the actual work is delegated to :meth:`EncreLoop.delegate`,
        which:

        * creates a fresh ``EncreAgent`` (depth 1),
        * tags it with ``channel = "sub_agent"``,
        * persists it under ``<data_dir>/sub_agents/<session_id>/``,
        * returns ``{"content", "messages", "session_id"}``.

        DAG jobs follow the same rule: each node is run via
        :meth:`EncreLoop.delegate` and produces its own sub-agent
        session.
        """
        if self._agent_factory is None:
            logger.warning("[scheduler] _agent_factory is None, cannot execute job {}", job.id)
            exec_entry.state = "FAILED"
            exec_entry.result = "agent factory is not configured"
            return ExecutionStatus.FAILED

        logger.debug(
            "[scheduler] _execute_job {} (name={}) starting, state={}, cron={}, last_fired={}",
            job.id,
            job.name,
            job.state,
            job.cron.to_expression() if job.cron else None,
            job.last_fired,
        )

        definition = self._jobs.get(job.id)
        if definition is not None:
            definition.last_fired = exec_entry.time
        if self._durable_path:
            self._save()

        # Notify frontend immediately that the job is now RUNNING so the
        # automation panel can update its state (status → RUNNING, history
        # entry appears) without waiting for execution to finish.
        if self._on_complete:
            try:
                self._on_complete(self.get_job(job.id) or job)
            except Exception:
                logger.debug("[scheduler] start-state broadcast failed for job {}", job.id, exc_info=True)

        # Build an event translator that turns raw AgentEvents into the
        # existing automation_stream_event wire format. This is the only
        # place that knows the wire format -- everything else speaks the
        # sub-agent protocol.
        async def _translate_event(event: Any) -> None:
            from encre.utils.types import (
                TextDelta,
                ThinkingDelta,
                ToolCallDelta,
                ToolCallEnd,
                ToolCallStart,
                ToolProgress,
                ToolResult,
            )

            event_data: dict[str, Any] = {}
            event_name = ""
            if isinstance(event, TextDelta):
                event_name = "text_delta"
                event_data = {"text": event.text}
            elif isinstance(event, ThinkingDelta):
                event_name = "thinking_delta"
                event_data = {"text": event.text}
            elif isinstance(event, ToolCallStart):
                event_name = "tool_call_start"
                event_data = {"id": event.id, "name": event.name}
            elif isinstance(event, ToolCallDelta):
                event_name = "tool_call_delta"
                event_data = {"id": event.id, "key": event.key, "value": event.value}
            elif isinstance(event, ToolCallEnd):
                event_name = "tool_call_end"
                event_data = {"id": event.id}
            elif isinstance(event, ToolProgress):
                event_name = "tool_progress"
                event_data = {
                    "id": event.id,
                    "tool_name": event.tool_name,
                    "status": event.status,
                    "sub_agent_messages": event.sub_agent_messages,
                }
            elif isinstance(event, ToolResult):
                event_name = "tool_result"
                content = event.content
                if len(content) > 100000:
                    content = content[:100000] + "\n... (truncated)"
                event_data = {
                    "id": event.id,
                    "content": content,
                    "is_error": event.is_error,
                    "sub_agent_messages": event.sub_agent_messages,
                }
            else:
                return
            if self._on_progress is not None:
                try:
                    await self._on_progress(job, event_name, event_data)
                except Exception:
                    logger.warning("[scheduler] progress callback failed for '{}'", event_name, exc_info=True)

        try:
            # Parent agent is a transport/config holder only. delegate
            # will create a fresh sub-EncreAgent internally. This call is
            # INSIDE the try block so that factory failures (e.g. invalid
            # model config causing rebuild_backend to raise) are caught by
            # the exception handler below, which correctly resets job state
            # to PENDING/FAILED instead of crashing the entire _loop().
            parent_agent = self._agent_factory(job._agent_config)

            # Notify frontend that execution has started. session_id is
            # filled in once the sub-agent is created.
            if self._on_progress:
                try:
                    await self._on_progress(
                        job,
                        "start",
                        {
                            "id": job.id,
                            "name": job.name,
                            "prompt": job.prompt,
                            "session_id": exec_entry.session_id,
                        },
                    )
                except Exception:
                    logger.warning("[scheduler] progress callback failed for 'start' event", exc_info=True)

            if job.dag_definition:
                # DAG path: each node is a sub-agent run.
                node_session_ids, dag_succeeded, dag_summary = await self._execute_dag_job(
                    job,
                    parent_agent,
                    _translate_event,
                    workflow_id=exec_entry.execution_id,
                )
                exec_entry.session_id = node_session_ids[0] if node_session_ids else None
                exec_entry.state = "COMPLETED" if dag_succeeded else "FAILED"
                exec_entry.fail_count = 0 if dag_succeeded else self._failure_streak(job.id) + 1
                exec_entry.result = dag_summary[:5000]
            else:
                # Non-DAG path: a single sub-agent run. The sub-agent
                # owns the session -- we just consume its return value.
                sub_result = await parent_agent.loop.delegate(
                    prompt=job.prompt,
                    system_prompt=None,
                    tool_policy="all",
                    progress_callback=lambda messages: self._emit_execution_snapshot(
                        job,
                        exec_entry,
                        messages,
                    ),
                    event_callback=_translate_event,
                    session_id=exec_entry.session_id,
                )

                session_id = sub_result.get("session_id")
                exec_entry.session_id = session_id

                final_content = sub_result.get("content") or ""
                # A sub-agent can finish with an in-band failure
                # ("Error: Sub-agent failed" from Finish(reason="error")).
                # Treating that as COMPLETED lied to the history view --
                # surface it as a real FAILED execution instead.
                sub_failed = bool(sub_result.get("error")) or final_content.startswith("Error:")
                if sub_failed:
                    logger.warning(
                        "[scheduler] sub-agent reported failure: job={} name={} result={:.200s}", job.id, job.name, final_content
                    )
                    exec_entry.state = "FAILED"
                    exec_entry.result = final_content[:5000]
                    exec_entry.fail_count = self._failure_streak(job.id) + 1
                else:
                    exec_entry.state = "COMPLETED"
                    exec_entry.result = final_content[:5000]
                    exec_entry.fail_count = 0

        except Exception as e:
            logger.exception("[scheduler] job execution failed: job={} name={} error={}", job.id, job.name, e)
            # This execution is terminal even when the recurring job itself
            # remains pending for a later retry.
            exec_entry.state = "FAILED"
            exec_entry.result = f"Error: {e}"
            exec_entry.fail_count = self._failure_streak(job.id) + 1

        if exec_entry.state == "COMPLETED":
            return ExecutionStatus.COMPLETED
        if exec_entry.state == "CANCELLED":
            return ExecutionStatus.CANCELLED
        return ExecutionStatus.FAILED

    async def _emit_execution_snapshot(
        self,
        job: ScheduledJob,
        execution: JobExecution,
        messages: list[dict[str, Any]],
    ) -> None:
        """Publish the current canonical sub-agent transcript to clients."""
        if self._on_progress is None:
            return
        await self._on_progress(
            job,
            "snapshot",
            {
                "session_id": execution.session_id,
                "messages": messages,
            },
        )

    async def _execute_dag_job(
        self,
        job: ScheduledJob,
        parent_agent: Any,
        event_callback: Any = None,
        workflow_id: str = "",
    ) -> tuple[list[str], bool, str]:
        """Execute a scheduled DAG and return ``(session_ids, success, summary)``.

        ``workflow_id`` is stable for one firing. Reusing it after a process
        restart lets :class:`DagExecutor` project already settled nodes instead
        of running them again.
        """
        from encre.dag.executor import DagExecutor
        from encre.swarm.planner import EncreTaskPlanner

        if not job.dag_definition.strip():
            raise ValueError("dag_definition is empty")

        planner = EncreTaskPlanner()
        task_tree = planner.plan_from_json(job.name, job.dag_definition)

        if not task_tree.nodes:
            raise ValueError("dag_definition produced an empty task tree")

        node_session_ids: list[str] = []
        node_summaries: list[str] = []

        def _dag_node_runner(node, context):
            """Run a single DAG node as a sub-agent.

            ``DagExecutor`` invokes runners synchronously, so we bridge
            to the asyncio loop via :func:`asyncio.run_coroutine_threadsafe`
            (or :func:`asyncio.run` if no loop is running).
            """
            nonlocal node_session_ids, node_summaries
            prompt = node.description or node.name
            coro = self._run_dag_node_sub_agent(
                parent_agent=parent_agent,
                prompt=prompt,
                node_name=node.name,
                event_callback=event_callback,
            )
            try:
                loop = asyncio.get_running_loop()
                future = asyncio.run_coroutine_threadsafe(coro, loop)
                result = future.result()
            except RuntimeError:
                # No running loop -- execute in a fresh one.
                result = asyncio.run(coro)
            session_id, content = result
            if session_id:
                node_session_ids.append(session_id)
            context[node.id] = content
            node_summaries.append(f"[{node.name}] session={session_id or '-'} text_len={len(content)}")
            node.result = content
            return content

        executor = DagExecutor(
            runner=_dag_node_runner,
            max_retries=1,
            retry_delay=1.0,
            execution_kernel=self._execution_kernel,
        )

        dag_result = await executor.run(
            task_tree,
            context={"workflow_id": workflow_id or f"scheduler-dag:{job.id}:{uuid.uuid4().hex}"},
        )

        # Build a human-readable summary for the job record.
        summary_lines = [
            f"DAG workflow completed: success={dag_result.success}",
            f"Total duration: {dag_result.total_duration:.2f}s",
            f"Sub-agent sessions: {len(node_session_ids)}",
        ]
        for _nid, nr in dag_result.node_results.items():
            summary_lines.append(f"  [{nr.status}] {nr.node_name} ({nr.attempts} attempt(s), {nr.finished_at - nr.started_at:.1f}s)")
            if nr.error:
                summary_lines.append(f"    error: {nr.error}")

        dag_succeeded = bool(dag_result.success)
        return node_session_ids, dag_succeeded, "\n".join(summary_lines)[:5000]

    async def _run_dag_node_sub_agent(
        self,
        parent_agent: Any,
        prompt: str,
        node_name: str,
        event_callback: Any = None,
    ) -> tuple[str | None, str]:
        """Run a single DAG node via ``delegate``.

        Returns ``(session_id, content)``. The session_id is the
        sub-agent's persisted session, the content is the assistant
        text extracted from the sub-agent's messages.
        """
        result = await parent_agent.loop.delegate(
            prompt=prompt,
            system_prompt=f"You are executing a single step of a scheduled workflow. Step: {node_name}",
            tool_policy="all",
            progress_callback=None,
            event_callback=event_callback,
        )
        session_id = result.get("session_id")
        content = result.get("content") or ""
        return session_id, content

    def _save(self) -> None:
        if not self._durable_path:
            return
        data = [j.to_dict() for j in self._jobs.values()]
        payload = json.dumps(data, indent=2, ensure_ascii=False)
        try:
            # The store encrypts and atomically replaces the file.
            write_stored_text(self._durable_path, payload)
        except Exception:
            # Fail-closed: skip the durable save rather than write plaintext.
            logger.error("scheduler: failed to persist jobs", exc_info=True)

    def _recover_interrupted_runs(self) -> None:
        """Close expired scheduler firings without touching live owners.

        ``recover_orphaned`` requeues dead claims. A scheduler firing cannot
        resume its in-process sub-agent after a restart, so its queued record
        is closed as failed instead of remaining a permanent PENDING overlay.
        """
        for record in self._scheduler_records():
            if not record.status.active or self._execution_kernel.is_record_live(record):
                continue
            projection = JobExecution.from_record(record)
            try:
                claim = self._execution_kernel.claim(
                    record.execution_id,
                    kind="scheduler_run",
                    payload=dict(record.payload),
                )
                self._execution_kernel.settle(
                    claim,
                    ExecutionStatus.FAILED,
                    result={
                        "started_at": projection.time,
                        "finished_at": time.time(),
                        "state_label": "FAILED",
                        "result": "interrupted by scheduler restart",
                        "session_id": projection.session_id or "",
                        "fail_count": projection.fail_count,
                    },
                    error="interrupted by scheduler restart",
                )
            except (ExecutionConflict, LostExecutionOwnership):
                continue
        self._invalidate_execution_cache()

    def _migrate_history(self, entries: dict[tuple[str, float], JobExecution]) -> None:
        """Import legacy history rows once, then remove the old document.

        Deterministic execution ids make repeated imports idempotent. Rows
        left active by an unclean shutdown are closed as failed because their
        original transport task no longer exists.
        """
        all_migrated = True
        for entry in entries.values():
            identity = f"{entry.job_id}:{entry.time:.6f}"
            digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
            execution_id = (
                entry.execution_id
                or f"scheduler_run:legacy:{self._history_namespace}:{digest}"
            )
            if self._execution_kernel.get(execution_id) is not None:
                continue
            state = entry.state.upper()
            if state in {"RUNNING", "PENDING", "WAITING", "QUEUED"}:
                state = "FAILED"
                if not entry.result:
                    entry.result = "interrupted by scheduler restart"
            status = {
                "COMPLETED": ExecutionStatus.COMPLETED,
                "CANCELLED": ExecutionStatus.CANCELLED,
            }.get(state, ExecutionStatus.FAILED)
            try:
                claim = self._execution_kernel.claim(
                    execution_id,
                    kind="scheduler_run",
                    payload={
                        "namespace": self._history_namespace,
                        "job_id": entry.job_id,
                        "name": entry.name,
                        "custom_name": entry.name,
                        "fired_at": entry.time,
                        "session_id": entry.session_id or "",
                        "legacy": True,
                    },
                )
                self._execution_kernel.settle(
                    claim,
                    status,
                    result={
                        "started_at": entry.time,
                        "state_label": state,
                        "result": entry.result,
                        "session_id": entry.session_id or "",
                        "fail_count": entry.fail_count,
                    },
                    error=entry.result if status is ExecutionStatus.FAILED else "",
                )
            except (ExecutionConflict, LostExecutionOwnership):
                continue
            except Exception:
                all_migrated = False
                logger.warning(
                    "[scheduler] failed to migrate history entry %s",
                    entry.entry_id,
                    exc_info=True,
                )
        if all_migrated:
            try:
                self._history_path.unlink(missing_ok=True)
            except Exception:
                logger.warning("[scheduler] failed to remove migrated history", exc_info=True)

    def _load(self) -> None:
        if not self._durable_path:
            return
        try:
            raw = read_stored_text(self._durable_path, default="").strip()
            data = json.loads(raw) if raw else []
            legacy_history: dict[tuple[str, float], JobExecution] = {}
            jobs_changed = False
            for item in data:
                job = ScheduledJob.from_dict(item)
                # Legacy job documents stored runtime state locally. Only the
                # user-owned CANCELLED flag survives; runtime state, result,
                # failure streak and session identity are projected from the
                # durable scheduler_run records below.
                if job.state is not JobState.CANCELLED:
                    if job.state is not JobState.PENDING:
                        jobs_changed = True
                    job.state = JobState.PENDING
                if job.last_result is not None or job.fail_count or job.session_id is not None:
                    jobs_changed = True
                    job.last_result = None
                    job.fail_count = 0
                    job.session_id = None
                self._jobs[job.id] = job
                raw_executions = item.get("executions") or []
                for raw_execution in raw_executions:
                    exec_entry = JobExecution.from_dict(raw_execution)
                    if exec_entry.job_id == "":
                        exec_entry.job_id = job.id
                    if exec_entry.name == "":
                        exec_entry.name = job.name
                    legacy_history[(exec_entry.job_id, exec_entry.time)] = exec_entry
                if raw_executions:
                    jobs_changed = True
            # The dedicated history document is the newer, user-edited source
            # for entries that also exist inside the legacy job document.
            raw_history = read_stored_text(self._history_path, default="").strip()
            if raw_history:
                try:
                    for item in json.loads(raw_history):
                        exec_entry = JobExecution.from_dict(item)
                        legacy_history[(exec_entry.job_id, exec_entry.time)] = exec_entry
                except (json.JSONDecodeError, KeyError, TypeError):
                    # A damaged legacy history document must not discard the
                    # still-valid job definitions loaded above.
                    logger.warning(
                        "[scheduler] ignored unreadable legacy history %s",
                        self._history_path,
                        exc_info=True,
                    )
            if legacy_history:
                self._migrate_history(legacy_history)
                self._invalidate_execution_cache()
                jobs_changed = True
            if jobs_changed:
                self._save()
        except json.JSONDecodeError as e:
            logger.warning(f"Could not parse durable job store {self._durable_path}: {e} - resetting to empty")
            self._jobs = {}
        except KeyError as e:
            logger.warning(f"Missing key in durable job store entry: {e}")
        except Exception as e:
            logger.error(f"Failed to load durable job store {self._durable_path}: {e}", exc_info=True)
