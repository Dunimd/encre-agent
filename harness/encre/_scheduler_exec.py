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

from encre.utils.task_tracking import track_task
import asyncio
import contextlib
import time
import uuid
from collections.abc import Callable
from typing import Any
from encre.contracts.delegation import DelegationRequest, DelegationStatus
from encre.execution import ExecutionConflict, ExecutionStatus, LostExecutionOwnership
from encre.logging_config import get_logger
from encre.scheduler_models import JobExecution, JobState, ScheduledJob, ScheduleType
from encre.time_format import format_datetime

logger = get_logger('encre.scheduler')


class _SchedulerExecMixin:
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
                                    "recurring job {} (name={}) skipped a missed"
                                    " occurrence at {} (scheduler was offline);"
                                    " will wait for the next scheduled time",
                                    job.id,
                                    job.name,
                                    format_datetime(next_fire, seconds=True),
                                )
                                job.last_fired = next_fire
                        else:
                            logger.debug(
                                "recurring job {} not due yet: next_fire={} now={} last_fired={}",
                                job.id,
                                next_fire,
                                now,
                                cursor,
                            )
                    else:
                        logger.debug("job {} skipped: type={} cron={}", job.id, job.schedule_type, job.cron)

                logger.debug("poll: {} jobs, {} due", len(self._jobs), len(due_jobs))

                for job in due_jobs:
                    logger.info("executing job {} (name={})", job.id, job.name)
                    # Automations are unrestricted: launch each due job as an
                    # independent background task so any number can run in
                    # parallel (limited only by the machine), instead of
                    # serializing them one-after-another behind ``await``.
                    self._spawn_job(job)

                if self._durable_path:
                    self._save()

                await asyncio.sleep(self._poll_interval)
            except Exception as e:
                logger.exception("_loop iteration crashed: {}", e)
                await asyncio.sleep(self._poll_interval)

    def _spawn_job(self, job: ScheduledJob) -> None:
        """Launch a job as an independent, unrestricted background task.

        Automations run in parallel with no artificial concurrency cap: the
        only limit is what the machine can handle. The task is tracked so it
        keeps a strong reference (otherwise it could be garbage-collected
        mid-run) and so any unhandled exception is logged instead of lost.
        """
        task = asyncio.create_task(self._execute_job(job))
        track_task(task, self._job_tasks, logger=logger, label=f"[scheduler] job {job.id}")

    async def _execute_job(self, job: ScheduledJob) -> None:
        """Claim one firing and own its durable execution lifecycle."""
        if self._agent_factory is None:
            logger.warning("_agent_factory is none, cannot execute job {}", job.id)
            return
        try:
            schedule_claim = self._execution_kernel.claim(
                f"scheduler:{job.id}",
                kind="scheduler_job",
                payload={"job_id": job.id, "name": job.name},
            )
        except ExecutionConflict as exc:
            logger.warning("job {} already owned: {}", job.id, exc)
            return

        fired_at = time.time()
        execution_id = f"scheduler_run:{job.id}:{uuid.uuid4().hex}"
        session_prefix = "".join(
            ch
            for ch in str((job.metadata or {}).get("session_prefix") or "")
            if ch.isalnum() or ch in "-_"
        )[:32]
        session_id = None if job.dag_definition else f"{session_prefix}{uuid.uuid4().hex}"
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
            logger.warning("firing {} already owned: {}", execution_id, exc)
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
                logger.warning("progress callback failed for 'finish' event", exc_info=True)
        if self._on_complete:
            try:
                self._on_complete(projected)
            except Exception:
                logger.warning("on_complete callback failed for job {}", job.id, exc_info=True)
        self._publish_completion(projected, execution)

    def _publish_completion(self, job: ScheduledJob, execution: JobExecution) -> None:
        """Publish the terminal event, honouring the job's notify policy.

        The policy decides whether the outcome is voiced to user-facing
        listeners (via the shared trigger registry's backbone); the ledger
        always records the completion regardless of policy.
        """
        from encre.triggers import NotifyPolicy, should_notify

        failed = execution.state == "FAILED"
        try:
            policy = NotifyPolicy(job.notify_policy)
        except ValueError:
            policy = NotifyPolicy.ON_CHANGE
        changed = (execution.result or "") != (job.last_result or "")
        if not should_notify(policy, changed=changed, failed=failed):
            logger.debug("job {} completion withheld by policy '{}'",
                         job.id, policy.value)
            return
        try:
            from types import SimpleNamespace

            from encre.triggers import get_shared_registry

            kind = "task_failed" if failed else "task_completed"
            get_shared_registry().publish(
                SimpleNamespace(
                    kind=kind,
                    payload={
                        "job_id": job.id,
                        "job_name": job.name,
                        "state": execution.state,
                        "result": (execution.result or "")[:2000],
                        "policy": policy.value,
                    },
                )
            )
        except Exception:
            logger.warning("completion publish failed for job {}", job.id,
                           exc_info=True)

    def _settle_schedule_claim(self, claim: Any, status: ExecutionStatus, error: str) -> None:
        """Close the per-job scheduler mutex under its current fence."""
        try:
            self._execution_kernel.settle(claim, status, error=error)
        except LostExecutionOwnership:
            logger.warning(
                "lost schedule fence for {}",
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
                "lost run fence for {}",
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
                        "execution fence lost: {}",
                        claim.execution_id,
                    )
                except Exception:
                    logger.warning(
                        "execution heartbeat failed: {}",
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
        the actual work is submitted through the loop's single
        :meth:`EncreLoop.submit_delegation` entry (via the exported
        ``encre.delegate`` mapping adapter), which:

        * creates a fresh ``EncreAgent`` (depth 1),
        * tags it with ``channel = "sub_agent"``,
        * persists it under ``<data_dir>/sub_agents/<session_id>/``,
        * returns ``{"content", "messages", "session_id"}``.

        DAG jobs follow the same rule: each node is submitted through
        :meth:`EncreLoop.submit_delegation` and produces its own sub-agent
        session.
        """
        if self._agent_factory is None:
            logger.warning("_agent_factory is None, cannot execute job {}", job.id)
            exec_entry.state = "FAILED"
            exec_entry.result = "agent factory is not configured"
            return ExecutionStatus.FAILED

        logger.debug(
            "_execute_job {} (name={}) starting, state={}, cron={}, last_fired={}",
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
                logger.debug("start-state broadcast failed for job {}", job.id, exc_info=True)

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
                    logger.warning("progress callback failed for '{}'", event_name, exc_info=True)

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
                    logger.warning("progress callback failed for 'start' event", exc_info=True)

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
                sub_result = await parent_agent.loop.submit_delegation(
                    DelegationRequest(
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
                        origin_metadata=dict(job.metadata) if job.metadata else None,
                    )
                )

                session_id = sub_result.session_id
                exec_entry.session_id = session_id

                final_content = sub_result.content or ""
                # A sub-agent can finish with an in-band failure
                # ("Error: Sub-agent failed" from Finish(reason="error")).
                # Treating that as COMPLETED lied to the history view --
                # surface it as a real FAILED execution instead.
                sub_failed = sub_result.status == DelegationStatus.FAILED or final_content.startswith("Error:")
                if sub_failed:
                    logger.warning(
                        "sub-agent reported failure: job={} name={} result={:.200s}", job.id, job.name, final_content
                    )
                    exec_entry.state = "FAILED"
                    exec_entry.result = final_content[:5000]
                    exec_entry.fail_count = self._failure_streak(job.id) + 1
                else:
                    exec_entry.state = "COMPLETED"
                    exec_entry.result = final_content[:5000]
                    exec_entry.fail_count = 0

        except Exception as e:
            logger.exception("job execution failed: job={} name={} error={}", job.id, job.name, e)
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
