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
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any
from encre.scheduler_models import CronSchedule, JobExecution, JobState, ScheduledJob, ScheduleType

class _SchedulerCrudMixin:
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
        notify_policy: str = "on_change",
    ) -> str:
        """Schedule a new job. Returns the job ID.

        Args:
            notify_policy: When the job's outcome may reach the user —
                ``always`` | ``on_change`` | ``on_failure`` | ``digest`` |
                ``never`` (triggers.NotifyPolicy values).  Default
                ``on_change``: repeated identical results stay silent.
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
            notify_policy=notify_policy,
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
