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


import asyncio


import contextlib as contextlib


import hashlib


import json


import time


import uuid


from collections.abc import Awaitable  # noqa: F401
from collections.abc import Callable  # noqa: F401


from dataclasses import replace  # noqa: F401


from pathlib import Path


from typing import Any  # noqa: F401


from encre.contracts.delegation import DelegationRequest
from encre.execution import ExecutionConflict, ExecutionStatus, LostExecutionOwnership, get_execution_kernel


from encre.logging_config import get_logger


from encre.scheduler_models import JobExecution, JobState, ScheduledJob, WakeIntent, _build_wake_prompt
from encre.scheduler_models import CronSchedule  # noqa: F401
from encre.scheduler_models import ScheduleType  # noqa: F401


from encre.storage.io import read_text as read_stored_text


from encre.storage.io import write_text as write_stored_text


from encre.time_format import format_datetime  # noqa: F401


from ._scheduler_crud import _SchedulerCrudMixin as _SchedulerCrudMixin

from ._scheduler_exec import _SchedulerExecMixin as _SchedulerExecMixin


logger = get_logger("encre.scheduler")


class CommitmentWatcher:
    """Core-side consumer of the background driver's commitment announcements.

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
            "wake dispatched: commitment={} stage={}/{}",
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


class EncreScheduler(_SchedulerCrudMixin, _SchedulerExecMixin):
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
            from encre.storage.keys import storage_key

            durable_path = storage_key("runtime", "jobs.json")
        self._durable_path = str(durable_path)
        if Path(self._durable_path).is_absolute():
            self._history_path = str(
                Path(self._durable_path).with_name("automation_history.json")
            )
        else:
            from encre.storage.keys import join_storage_path

            parent = self._durable_path.rsplit("/", 1)[0] if "/" in self._durable_path else ""
            self._history_path = (
                join_storage_path(parent, "automation_history.json")
                if parent
                else "automation_history.json"
            )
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
            logger.warning("execution recovery failed", exc_info=True)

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
        from encre.dag.planner import EncreTaskPlanner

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
        """Run a single DAG node via ``EncreLoop.submit_delegation``.

        Returns ``(session_id, content)``. The session_id is the
        sub-agent's persisted session, the content is the assistant
        text extracted from the sub-agent's messages.
        """
        result = await parent_agent.loop.submit_delegation(
            DelegationRequest(
                prompt=prompt,
                system_prompt=f"You are executing a single step of a scheduled workflow. Step: {node_name}",
                tool_policy="all",
                progress_callback=None,
                event_callback=event_callback,
            )
        )
        return result.session_id, result.content or ""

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
                    "failed to migrate history entry %s",
                    entry.entry_id,
                    exc_info=True,
                )
        if all_migrated:
            try:

                from encre.storage.io import delete_stored

                delete_stored(self._history_path)
            except Exception:
                logger.warning("failed to remove migrated history", exc_info=True)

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
                        "ignored unreadable legacy history %s",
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
            logger.warning('Could not parse durable job store %s: %s - resetting to empty', self._durable_path, e)
            self._jobs = {}
        except KeyError as e:
            logger.warning('Missing key in durable job store entry: %s', e)
        except Exception as e:
            logger.error('Failed to load durable job store %s: %s', self._durable_path, e, exc_info=True)
