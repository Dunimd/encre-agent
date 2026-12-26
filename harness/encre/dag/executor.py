#!/usr/bin/env python3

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

"""DAG workflow executor -- the single TaskTree execution engine.

Runs :class:`TaskTree` nodes (from ``encre.dag.model``) in dependency
order.  Independent nodes execute concurrently via :func:`asyncio.gather`
(optionally bounded by a concurrency semaphore) and failures propagate
downstream: any node whose dependency failed or was skipped is itself
marked ``skipped`` so every node of the tree shows up in the results.

Optional hooks integrate the multi-agent collaboration channel:

- ``blackboard``: a shared :class:`~encre.swarm.blackboard.EncreBlackboard`;
  the executor publishes the goal and each completed node's result, and
  exposes the instance to node runners via ``context["blackboard"]``.
- ``context["mailboxes"]``: a per-node :class:`~encre.dag.mailbox.EncreMailbox`
  registry created for every run, so sub-agent runners can send/receive
  point-to-point messages between nodes.
- ``reviewer_gate``: an async-or-sync ``(node, result) -> bool`` callback;
  returning ``False`` fails the node with "Reviewer rejected the output".
- ``progress_cb``: sync-or-async ``(node_id, NodeResult)`` notifications.

Node runners may be plain callables (executed in a worker thread) or async
callables (awaited on the loop).
"""

import asyncio
import contextlib
import inspect
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from encre.dag.mailbox import EncreMailbox
from encre.dag.model import TaskNode, TaskTree
from encre.execution import (
    ExecutionConflict,
    ExecutionStatus,
    LostExecutionOwnership,
    get_execution_kernel,
)

logger = logging.getLogger("encre.dag.executor")

# Type alias: a node runner receives (node, context) and returns a result
# string, either synchronously or as an awaitable.  ``context`` is a mutable
# dict shared across all nodes in the workflow; the executor injects
# ``context["blackboard"]`` (when a blackboard is configured) and
# ``context["mailboxes"]`` (per-node mailboxes) so runners can coordinate.
NodeRunner = Callable[[TaskNode, dict[str, Any]], Any]

# Type alias: a reviewer gate receives (node, result) and returns -- directly
# or as an awaitable -- whether the output is approved.
ReviewerGate = Callable[..., Any]

# Durable execution status -> node status label used by ``NodeResult``. The
# label stored inside a node's durable result wins when present, because a
# skipped node settles as ``CANCELLED`` yet must project as ``skipped``.
_STATUS_LABELS = {
    ExecutionStatus.COMPLETED: "completed",
    ExecutionStatus.FAILED: "failed",
    ExecutionStatus.CANCELLED: "skipped",
    ExecutionStatus.QUARANTINED: "failed",
    ExecutionStatus.RUNNING: "running",
    ExecutionStatus.QUEUED: "queued",
    ExecutionStatus.WAITING: "waiting",
}


def _dependency_skip_reason(node: TaskNode, node_results: dict[str, NodeResult]) -> str:
    """Return the skip reason when a dependency failed or was skipped.

    This is the single skip-propagation rule shared by the live scheduler and
    the restart rebuild path, so both derive skips identically.
    """
    failed = [
        dep for dep in node.dependencies
        if dep in node_results and node_results[dep].status == "failed"
    ]
    if failed:
        return f"dependency failed: {failed[0]}"
    skipped = [
        dep for dep in node.dependencies
        if dep in node_results and node_results[dep].status == "skipped"
    ]
    if skipped:
        return f"dependency skipped: {skipped[0]}"
    return ""


class SkipNodeError(Exception):
    """Raise inside a node runner to skip this node (no error logged)."""


@dataclass
class NodeResult:
    """Projection of a single DAG node's durable execution record.

    This is never the fact source: the ``ExecutionKernel`` record keyed
    ``dag:<workflow_id>:<node_id>`` is. :meth:`from_record` rebuilds the
    projection from that record so a restarted process can reconstruct the
    graph view without trusting process-local memory.
    """

    node_id: str
    node_name: str
    status: str  # completed | failed | skipped
    result: str = ""
    error: str = ""
    started_at: float = 0.0
    finished_at: float = 0.0
    attempts: int = 1

    @classmethod
    def from_record(cls, record: Any) -> NodeResult:
        """Rebuild a ``NodeResult`` projection from a durable record."""
        payload = getattr(record, "payload", None) or {}
        stored = getattr(record, "result", None) or {}
        status = str(
            stored.get("status_label")
            or _STATUS_LABELS.get(record.status, "failed")
        )
        return cls(
            node_id=str(payload.get("node_id", record.execution_id)),
            node_name=str(payload.get("node_name", "")),
            status=status,
            result=str(stored.get("content", "")),
            error=str(getattr(record, "error", "") or ""),
            started_at=float(stored.get("started_at", 0.0) or 0.0),
            finished_at=float(stored.get("finished_at", 0.0) or 0.0),
            attempts=int(stored.get("attempts", 1) or 1),
        )


@dataclass
class DagExecutionResult:
    """Aggregated result of a full DAG workflow execution."""

    goal: str
    success: bool
    node_results: dict[str, NodeResult] = field(default_factory=dict)
    total_duration: float = 0.0
    error: str = ""


class DagExecutor:
    """Async DAG workflow executor.

    Usage::

        executor = DagExecutor(runner=my_async_node_runner)
        result = await executor.run(task_tree, context={})
    """

    def __init__(
        self,
        runner: NodeRunner,
        max_retries: int = 2,
        retry_delay: float = 1.0,
        fail_fast: bool = False,
        max_concurrent: int = 0,
        blackboard: Any = None,
        reviewer_gate: ReviewerGate | None = None,
        execution_kernel: Any = None,
    ) -> None:
        self._runner = runner
        self._max_retries = max_retries
        self._retry_delay = retry_delay
        self._fail_fast = fail_fast
        self._semaphore = asyncio.Semaphore(max_concurrent) if max_concurrent > 0 else None
        self._blackboard = blackboard
        self._reviewer_gate = reviewer_gate
        self._execution_kernel = execution_kernel or get_execution_kernel()
        self._run_id = ""
        # Node status is a projection of the durable kernel records, never a
        # process-local authority. ``_node_results`` is rebuilt from those
        # records at run start (and by :meth:`project` after a restart); the
        # queue is only scheduling transport for this process.
        self._node_results: dict[str, NodeResult] = {}
        self._context: dict[str, Any] = {}
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._tree: TaskTree | None = None
        self._cancelled = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def cancel(self) -> None:
        """Request cooperative cancellation.

        Stops the scheduling loop before the next batch of ready nodes;
        nodes already in flight finish their current attempt.  Unresolved
        nodes are then reported as ``skipped`` in the final result.
        """
        self._cancelled = True

    async def run(
        self,
        tree: TaskTree,
        context: dict[str, Any] | None = None,
        progress_cb: Callable[[str, NodeResult], Any] | None = None,
    ) -> DagExecutionResult:
        """Execute a ``TaskTree`` from root to leaves.

        Args:
            tree: The DAG to execute.
            context: Shared mutable dict passed to every node runner.
            progress_cb: Optional sync-or-async callback fired after each
                node reaches a terminal state (receives node_id, NodeResult).

        Returns:
            Aggregated ``DagExecutionResult``.
        """
        self._tree = tree
        self._context = context or {}
        self._run_id = str(self._context.get("workflow_id") or uuid.uuid4().hex)
        self._context["workflow_id"] = self._run_id
        # The node view is rebuilt from durable records rather than reset, so a
        # resumed run observes already-settled nodes instead of rerunning them.
        self._node_results = self.project(tree)
        self._cancelled = False

        if not tree.nodes:
            return self._build_result(success=True)

        # Inter-agent collaboration channel: publish the goal on the shared
        # blackboard, expose it to runners, and create one point-to-point
        # mailbox per node so sub-agents can coordinate.
        if self._blackboard is not None:
            self._blackboard.put("__orchestrator__", "goal", tree.goal)
            self._context["blackboard"] = self._blackboard
        self._context["mailboxes"] = {
            nid: EncreMailbox(owner_id=nid) for nid in tree.nodes
        }

        # Validate DAG -- check for missing dependencies and cycles
        validation_error = self._validate(tree)
        if validation_error:
            return self._build_result(success=False, error=validation_error)

        started = time.monotonic()

        # Seed the queue with entry nodes that are not already settled by a
        # prior (or recovered) run.
        enqueued: set[str] = set()
        for nid in tree.entry_nodes:
            if nid in tree.nodes and nid not in self._node_results:
                self._queue.put_nowait(nid)
                enqueued.add(nid)

        in_flight: set[str] = set()

        try:
            while not self._cancelled:
                # Dequeue as many ready nodes as possible
                ready_nodes: list[str] = []
                while not self._queue.empty():
                    try:
                        nid = self._queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                    if nid not in enqueued or nid in self._node_results:
                        continue
                    ready_nodes.append(nid)

                if ready_nodes:
                    # Execute ready nodes concurrently (bounded by the
                    # optional concurrency semaphore).
                    tasks = {nid: self._run_node(nid, tree.nodes[nid]) for nid in ready_nodes}
                    in_flight.update(ready_nodes)
                    enqueued.update(ready_nodes)

                    completed = await asyncio.gather(*tasks.values(), return_exceptions=True)

                    for nid, outcome in zip(tasks.keys(), completed, strict=False):
                        in_flight.discard(nid)
                        if not isinstance(outcome, NodeResult):
                            outcome = NodeResult(
                                node_id=nid,
                                node_name=tree.nodes[nid].name,
                                status="failed",
                                error=str(outcome),
                            )
                        self._node_results[nid] = outcome
                        await self._notify(progress_cb, nid, outcome)

                    if self._fail_fast and self._has_failure():
                        break

                # Schedule to a fixpoint: enqueue newly-ready nodes and
                # transitively mark nodes with failed/skipped dependencies
                # as skipped so they appear in the results.
                while await self._schedule_pass(tree, enqueued, progress_cb):
                    pass

                if self._queue.empty() and not in_flight:
                    break
        except asyncio.CancelledError:
            # The run() coroutine itself was cancelled (e.g. by a timeout):
            # mark in-flight nodes so none is left dangling in "running".
            for nid in in_flight:
                node = tree.nodes.get(nid)
                if node is not None and node.status == "running":
                    node.status = "cancelled"
                    node.error = "Cancelled by executor"
            raise

        # Finalization: after a cooperative cancel() or a fail_fast abort,
        # mark every node that never ran as skipped so the result set always
        # covers the full tree.
        if self._cancelled or (self._fail_fast and self._has_failure()):
            note = "Cancelled by executor" if self._cancelled else "Aborted by fail_fast"
            for nid, node in tree.nodes.items():
                if nid in self._node_results:
                    continue
                node.status = "skipped"
                node.error = note
                self._node_results[nid] = self._mark_skipped(nid, node, note)

        total_duration = time.monotonic() - started
        success = not self._has_failure() and len(self._node_results) == len(tree.nodes)
        return self._build_result(
            success=success,
            duration=total_duration,
        )

    # ------------------------------------------------------------------
    # Durable projection
    # ------------------------------------------------------------------

    def _execution_id(self, nid: str) -> str:
        """Return the canonical durable execution id for one node."""
        return f"dag:{self._run_id}:{nid}"

    def project(self, tree: TaskTree) -> dict[str, NodeResult]:
        """Rebuild the node view from durable records for this run.

        Reads every ``dag:<run_id>:<node_id>`` record and projects it into a
        :class:`NodeResult`. Only settled records are projected, so a restarted
        process sees completed/failed/skipped nodes and re-queues the rest.
        """
        projected: dict[str, NodeResult] = {}
        for nid in tree.nodes:
            record = self._execution_kernel.get(self._execution_id(nid))
            if record is None or record.status.active:
                continue
            projected[nid] = NodeResult.from_record(record)
        return projected

    def _has_failure(self) -> bool:
        """Return whether any projected node failed."""
        return any(item.status == "failed" for item in self._node_results.values())

    def _mark_skipped(self, nid: str, node: TaskNode, note: str) -> NodeResult:
        """Persist a transitively-skipped node and return its projection.

        A node that never ran has no claim, so its durable record is created
        with ``enqueue`` and closed with ``cancel``. An already-settled or
        live-claimed record is projected instead of being overwritten.
        """
        execution_id = self._execution_id(nid)
        existing = self._execution_kernel.get(execution_id)
        if existing is not None and existing.status is not ExecutionStatus.QUEUED:
            return NodeResult.from_record(existing)
        try:
            self._execution_kernel.enqueue(
                execution_id,
                kind="dag_node",
                payload={"node_id": nid, "node_name": node.name, "workflow_id": self._run_id},
            )
            self._execution_kernel.cancel(execution_id, reason=note)
            record = self._execution_kernel.get(execution_id)
            if record is not None:
                return NodeResult.from_record(record)
        except Exception:
            logger.warning("[dag] could not persist skipped node=%s", nid, exc_info=True)
        return NodeResult(
            node_id=nid,
            node_name=node.name,
            status="skipped",
            error=note,
        )

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _notify(self, cb: Callable[..., Any] | None, *args: Any) -> None:
        """Invoke a sync-or-async callback, swallowing its failures.

        Progress callbacks must never take down the execution engine.
        """
        if cb is None:
            return
        try:
            outcome = cb(*args)
            if inspect.isawaitable(outcome):
                await outcome
        except Exception:
            logger.warning("[dag] progress callback failed", exc_info=True)

    async def _run_node(self, nid: str, node: TaskNode) -> NodeResult:
        """Run one node, bounded by the concurrency semaphore when set."""
        try:
            claim = self._execution_kernel.claim(
                f"dag:{self._run_id}:{nid}",
                kind="dag_node",
                payload={"node_id": nid, "node_name": node.name, "workflow_id": self._run_id},
            )
        except ExecutionConflict as exc:
            node.status = "failed"
            node.error = str(exc)
            return NodeResult(
                node_id=nid,
                node_name=node.name,
                status="failed",
                error=str(exc),
            )

        heartbeat = asyncio.create_task(self._heartbeat_claim(claim, nid))
        result: NodeResult | None = None
        if self._semaphore is None:
            try:
                result = await self._execute_node(nid, node)
            except asyncio.CancelledError:
                self._settle_claim(claim, ExecutionStatus.CANCELLED, error="dag node cancelled")
                raise
            except BaseException as exc:
                self._settle_claim(claim, ExecutionStatus.FAILED, error=str(exc))
                raise
            finally:
                heartbeat.cancel()
                with contextlib.suppress(BaseException):
                    await heartbeat
        else:
            async with self._semaphore:
                try:
                    result = await self._execute_node(nid, node)
                except asyncio.CancelledError:
                    self._settle_claim(claim, ExecutionStatus.CANCELLED, error="dag node cancelled")
                    raise
                except BaseException as exc:
                    self._settle_claim(claim, ExecutionStatus.FAILED, error=str(exc))
                    raise
                finally:
                    heartbeat.cancel()
                    with contextlib.suppress(BaseException):
                        await heartbeat

        if result is None:
            result = NodeResult(
                node_id=nid,
                node_name=node.name,
                status="failed",
                error="DAG node produced no result",
            )
        status = ExecutionStatus.COMPLETED
        if result.status == "failed":
            status = ExecutionStatus.FAILED
        elif result.status == "skipped":
            status = ExecutionStatus.CANCELLED
        record = self._settle_claim(claim, status, result=result)
        # The durable record is the fact source; project the returned NodeResult
        # from it so the in-memory view never diverges from durable state.
        return NodeResult.from_record(record) if record is not None else result

    async def _heartbeat_claim(self, claim: Any, nid: str) -> None:
        """Keep one DAG node claim live while its runner is active."""
        interval = max(1.0, float(self._execution_kernel.lease_seconds) / 3.0)
        while True:
            await asyncio.sleep(interval)
            try:
                await asyncio.to_thread(self._execution_kernel.heartbeat, claim)
            except LostExecutionOwnership:
                logger.error("[dag] execution fence lost for node=%s", nid)
                return
            except Exception:
                logger.warning("[dag] execution heartbeat failed for node=%s", nid, exc_info=True)

    def _settle_claim(
        self,
        claim: Any,
        status: ExecutionStatus,
        error: str = "",
        result: NodeResult | None = None,
    ) -> Any:
        """Settle one node claim, persisting the full node projection.

        Returns the settled durable record (or ``None`` when a stale fence
        means another owner already advanced the execution). The record is the
        single fact source: :meth:`NodeResult.from_record` reads it back.
        """
        stored: dict[str, Any] = {}
        if result is not None:
            stored = {
                "content": result.result[:5000],
                "status_label": result.status,
                "started_at": result.started_at,
                "finished_at": result.finished_at,
                "attempts": result.attempts,
            }
        try:
            return self._execution_kernel.settle(
                claim,
                status,
                result=stored,
                error=error,
            )
        except LostExecutionOwnership:
            logger.warning("[dag] stale execution fence ignored for node=%s", claim.execution_id)
            return None

    async def _execute_node(self, nid: str, node: TaskNode) -> NodeResult:
        """Run a single node with retry logic, the reviewer gate, and a
        blackboard write on success."""
        node.status = "running"
        started = time.monotonic()
        last_error = ""
        for attempt in range(1, self._max_retries + 2):
            try:
                outcome = self._runner(node, self._context)
                if inspect.isawaitable(outcome):
                    outcome = await outcome
                result = outcome or ""
                node.result = result
                node.error = ""
                finished = time.monotonic()

                # Reviewer gate (optional): a rejected output fails the node.
                if self._reviewer_gate is not None:
                    approved = self._reviewer_gate(node, result)
                    if inspect.isawaitable(approved):
                        approved = await approved
                    if not approved:
                        node.status = "failed"
                        node.error = "Reviewer rejected the output"
                        return NodeResult(
                            node_id=nid,
                            node_name=node.name,
                            status="failed",
                            result=result,
                            error="Reviewer rejected the output",
                            started_at=started,
                            finished_at=finished,
                            attempts=attempt,
                        )

                node.status = "completed"
                if self._blackboard is not None:
                    self._blackboard.put(f"task:{nid}", "result", result, owner=nid)
                return NodeResult(
                    node_id=nid,
                    node_name=node.name,
                    status="completed",
                    result=result,
                    started_at=started,
                    finished_at=finished,
                    attempts=attempt,
                )
            except SkipNodeError:
                node.status = "skipped"
                return NodeResult(
                    node_id=nid,
                    node_name=node.name,
                    status="skipped",
                    started_at=started,
                    finished_at=time.monotonic(),
                    attempts=attempt,
                )
            except Exception as e:
                last_error = str(e)
                if attempt <= self._max_retries:
                    logger.info("[dag] retrying node=%s attempt=%d/%d error=%s",
                                nid, attempt, self._max_retries, last_error)
                    await asyncio.sleep(self._retry_delay * (2 ** (attempt - 1)))
                continue

        node.status = "failed"
        node.error = last_error
        return NodeResult(
            node_id=nid,
            node_name=node.name,
            status="failed",
            error=last_error,
            started_at=started,
            finished_at=time.monotonic(),
            attempts=self._max_retries + 1,
        )

    async def _schedule_pass(
        self,
        tree: TaskTree,
        enqueued: set[str],
        progress_cb: Callable[[str, NodeResult], Any] | None,
    ) -> bool:
        """One scheduling pass over unresolved nodes.

        Enqueues nodes whose dependencies are all completed and marks nodes
        with failed or skipped dependencies as ``skipped``.  Returns True
        when any node changed state; the caller loops until this returns
        False so skips propagate transitively.
        """
        changed = False
        for nid, node in tree.nodes.items():
            if nid in enqueued or nid in self._node_results:
                continue
            reason = _dependency_skip_reason(node, self._node_results)
            if reason:
                node.status = "skipped"
                node.error = reason
                skip_result = self._mark_skipped(nid, node, reason)
                self._node_results[nid] = skip_result
                enqueued.add(nid)
                await self._notify(progress_cb, nid, skip_result)
                changed = True
                continue
            if self._deps_met(node):
                enqueued.add(nid)
                self._queue.put_nowait(nid)
                changed = True
        return changed

    def _deps_met(self, node: TaskNode) -> bool:
        """Check whether all dependencies of *node* are completed."""
        if not node.dependencies:
            return True
        tree = self._tree
        if tree is None:
            return False
        return all(
            dep in tree.nodes and self._node_results.get(dep) is not None
            and self._node_results[dep].status == "completed"
            for dep in node.dependencies
        )

    def _validate(self, tree: TaskTree) -> str | None:
        """Validate the DAG: check for missing deps and obvious cycles."""
        all_ids = set(tree.nodes.keys())
        for nid, node in tree.nodes.items():
            for dep in node.dependencies:
                if dep not in all_ids:
                    return f"node {nid!r} depends on unknown node {dep!r}"
        # Quick cycle check via DFS
        visited: set[str] = set()
        stack: set[str] = set()

        def _has_cycle(nid: str) -> bool:
            visited.add(nid)
            stack.add(nid)
            for dep in tree.nodes[nid].dependencies:
                if dep not in visited:
                    if _has_cycle(dep):
                        return True
                elif dep in stack:
                    return True
            stack.discard(nid)
            return False

        for nid in all_ids:
            if nid not in visited and _has_cycle(nid):
                return f"cycle detected involving node {nid!r}"
        return None

    def _build_result(
        self,
        success: bool,
        error: str = "",
        duration: float = 0.0,
    ) -> DagExecutionResult:
        goal = self._tree.goal if self._tree else ""
        return DagExecutionResult(
            goal=goal,
            success=success,
            node_results=dict(self._node_results),
            total_duration=duration,
            error=error,
        )
