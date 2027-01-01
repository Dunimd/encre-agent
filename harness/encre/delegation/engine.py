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

__doc__ = """The single delegation engine.

Every unit of work handed to another agent -- an isolated in-process child
loop, an external agent CLI, or a registered sub-agent provider -- goes
through :class:`DelegationEngine`.  It owns the handle registry
(spawn / wait / cancel / status / active) and normalises every mechanism into
:class:`~encre.contracts.delegation.DelegationResult`.

The mechanisms themselves are not reimplemented here:

* ``AGENT`` -> :class:`~encre.loop.sub_agent.SubAgentRunner` (isolation,
  streaming relay, transcript persistence, permission clamping).
* ``EXTERNAL_CLI`` -> :class:`~encre.delegation.bundle.SubAgentBundle`
  (argv-only spawn, minimal environment, process-tree kill).
* ``PROVIDER`` -> a named :class:`~encre.contracts.delegation.SubagentProvider`
  registered on the engine (the built-in ``"a2a"`` and ``"acp"`` providers
  are resolved lazily).

Orchestration layers (``encre.team``, ``encre.dag``) sit on top of this
engine; they never spawn an agent themselves.
"""

import asyncio
import threading
import time
import weakref
from collections.abc import Mapping
from typing import Any

from encre.contracts.delegation import (
    DelegationHandle,
    DelegationKind,
    DelegationRequest,
    DelegationResult,
    DelegationStatus,
)
from encre.delegation.bundle import (
    DEFAULT_MAX_OUTPUT_CHARS,
    SubAgentBundle,
)
from encre.execution import (
    ExecutionClaim,
    ExecutionStatus,
    LostExecutionOwnership,
    get_execution_kernel,
)
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["DelegationEngine"]

_TERMINAL_STATUSES = frozenset(
    {
        DelegationStatus.COMPLETED,
        DelegationStatus.FAILED,
        DelegationStatus.CANCELLED,
    }
)

# Orphan recovery scans every durable execution record (decrypt + JSON) and
# cancels queued delegation records.  Session resume constructs one
# DelegationEngine per newly loaded session, so repeating that sweep on every
# open made even a tiny session pay a full execution-store scan and several
# locked, fsynced rewrites.  The recovery is process-wide per kernel: once a
# kernel's orphaned delegations have been cleaned up, later engines share the
# result.  A new kernel (tests, restarted server) still performs its own pass.
_RECOVERED_KERNELS: "weakref.WeakSet[Any]" = weakref.WeakSet()
_RECOVERED_KERNELS_LOCK = threading.Lock()


def _delegation_status(record: Any) -> DelegationStatus:
    """Map one durable execution record to the delegation status contract."""
    status = getattr(record, "status", ExecutionStatus.QUEUED)
    if status is ExecutionStatus.COMPLETED:
        return DelegationStatus.COMPLETED
    if status is ExecutionStatus.CANCELLED:
        return DelegationStatus.CANCELLED
    if status in (ExecutionStatus.FAILED, ExecutionStatus.QUARANTINED):
        return DelegationStatus.FAILED
    if status in (ExecutionStatus.RUNNING, ExecutionStatus.WAITING):
        return DelegationStatus.RUNNING
    return DelegationStatus.PENDING


class DelegationEngine:
    """Spawn, track and collect delegated work through every delegation mechanism.

    Args:
        agent_runner: The in-process mechanism (``SubAgentRunner``).  It is
            passed in by the loop wiring so the engine cannot import the
            kernel surface directly.
        session: Optional parent session, forwarded to external CLI bundles
            for workspace resolution and event publication.
        event_bus: Optional explicit bus override for external CLI events.
    """

    def __init__(
        self,
        agent_runner: Any,
        *,
        session: Any = None,
        event_bus: Any = None,
        execution_kernel: Any = None,
        providers: Mapping[str, Any] | None = None,
    ) -> None:
        self._agent_runner = agent_runner
        self._session = session
        self._event_bus = event_bus
        self._kernel = execution_kernel or get_execution_kernel()
        self._local: dict[str, DelegationHandle] = {}
        self._heartbeats: dict[str, asyncio.Task[None]] = {}
        self._providers: dict[str, Any] = {}
        for name, provider in (providers or {}).items():
            self.register_provider(name, provider)
        self._recover_orphaned_delegations()

    def register_provider(self, name: str, provider: Any) -> None:
        """Register *provider* under *name* for ``DelegationKind.PROVIDER``."""
        key = str(name or "").strip()
        if not key:
            raise ValueError("subagent provider name must be non-empty")
        if not callable(getattr(provider, "run", None)):
            raise TypeError("subagent provider must define an async run(request) method")
        self._providers[key] = provider

    def unregister_provider(self, name: str) -> bool:
        """Remove a registered provider; return whether it existed."""
        return self._providers.pop(str(name or "").strip(), None) is not None

    def _resolve_provider(self, name: str) -> Any:
        provider = self._providers.get(name)
        if provider is None and name in {"a2a", "acp"}:
            if name == "a2a":
                from encre.delegation.a2a_provider import A2AProvider

                provider = A2AProvider()
            else:
                from encre.delegation.acp_provider import AcpProvider

                provider = AcpProvider()
            self._providers[name] = provider
        return provider

    def _recover_orphaned_delegations(self) -> None:
        """Cancel queued delegations orphaned by a dead owner, once per kernel."""
        try:
            with _RECOVERED_KERNELS_LOCK:
                if self._kernel in _RECOVERED_KERNELS:
                    return
                _RECOVERED_KERNELS.add(self._kernel)
        except TypeError:
            # Non-weakrefable test double: fall back to one pass per engine.
            logger.debug("kernel is not weakrefable; recovery dedupe disabled")
        for record in self._kernel.recover_orphaned():
            if not record.kind.startswith("delegation:"):
                continue
            if record.status is ExecutionStatus.QUEUED:
                self._kernel.cancel(
                    record.execution_id,
                    reason="orphaned delegation cannot resume without its runtime",
                )

    # ------------------------------------------------------------------
    # DelegationPort surface
    # ------------------------------------------------------------------

    async def delegate(self, request: DelegationRequest) -> DelegationResult:
        """Run ``request`` to completion and return its normalised result."""
        return await self.wait(self.spawn(request))

    def spawn(self, request: DelegationRequest) -> DelegationHandle:
        """Start ``request`` in the background and return its handle.

        Runs the claim, durable state, and task creation under
        :func:`encre.sandbox.guard.host_scope` so a delegated run started
        from a plugin executes as trusted host work instead of inheriting
        the calling plugin's in-process guard policy.
        """
        from encre.sandbox.guard import host_scope

        handle = DelegationHandle(
            kind=request.kind,
            status=DelegationStatus.RUNNING,
            session_id=request.session_id,
            request=request,
        )
        with host_scope():
            try:
                claim = self._kernel.claim(
                    handle.id,
                    kind=f"delegation:{request.kind.value}",
                    payload={
                        "session_id": request.session_id or "",
                        "name": request.name,
                        "description": str(
                            (request.origin_metadata or {}).get("description", "")
                        ),
                        "parent_id": str(
                            (request.origin_metadata or {}).get("parent_id", "")
                        ),
                        "surface": str(
                            (request.origin_metadata or {}).get("surface", "")
                        ),
                        "prompt_chars": len(request.prompt or ""),
                    },
                )
            except Exception as exc:
                handle.status = DelegationStatus.FAILED
                handle.error = f"{type(exc).__name__}: {exc}"
                logger.warning("claim failed: %s", exc)
                return handle
            self._local[handle.id] = handle
            self._heartbeats[handle.id] = asyncio.create_task(
                self._heartbeat_claim(handle.id, claim)
            )
            handle.task = asyncio.create_task(self._execute(handle, claim))
            handle.task.add_done_callback(lambda done, hid=handle.id: self._finish_task(hid, done))
        return handle

    async def wait(self, handle: DelegationHandle) -> DelegationResult:
        """Await ``handle`` and return its result (cancellation tolerated)."""
        if handle.task is None:
            if handle.status == DelegationStatus.FAILED and handle.error:
                return DelegationResult(
                    status=DelegationStatus.FAILED,
                    error=handle.error,
                    content=f"Error: {handle.error}",
                    session_id=handle.session_id,
                )
            record = self._kernel.get(handle.id)
            if record is None:
                reason = handle.error or "Delegation handle has no durable record"
                return DelegationResult(
                    status=DelegationStatus.FAILED,
                    error=reason,
                    content=f"Error: {reason}",
                    session_id=handle.session_id,
                )
            handle.status = _delegation_status(record)
            return DelegationResult(
                content=str(record.result.get("content", "")),
                session_id=record.result.get("session_id", handle.session_id),
                status=handle.status,
                error=record.error,
                cancelled=handle.status is DelegationStatus.CANCELLED,
            )
        try:
            result = await handle.task
        except asyncio.CancelledError:
            if handle.status == DelegationStatus.CANCELLED:
                return DelegationResult(
                    status=DelegationStatus.CANCELLED,
                    cancelled=True,
                    content="[Cancelled by user]",
                    session_id=handle.session_id,
                )
            raise
        handle.status = result.status
        return result

    def cancel(self, handle: DelegationHandle) -> None:
        """Request cancellation of ``handle`` (idempotent)."""
        if handle.status in _TERMINAL_STATUSES:
            return
        handle.status = DelegationStatus.CANCELLED
        record = self._kernel.cancel(handle.id, reason="cancelled by user")
        if record is not None:
            handle.status = _delegation_status(record)
        if handle.task is not None and not handle.task.done():
            handle.task.cancel()

    def cancel_by_id(self, handle_id: str) -> DelegationStatus:
        """Cancel a delegation through its durable id (idempotent)."""
        handle = self._local.get(handle_id)
        if handle is not None:
            self.cancel(handle)
            return handle.status
        record = self._kernel.cancel(handle_id, reason="cancelled by user")
        if record is None:
            return DelegationStatus.FAILED
        return _delegation_status(record)

    def status(self, handle: DelegationHandle) -> DelegationStatus:
        """Return the current lifecycle state of ``handle``."""
        record = self._kernel.get(handle.id)
        if record is not None:
            handle.status = _delegation_status(record)
        return handle.status

    def active(self) -> list[DelegationHandle]:
        """Return every durable delegation that has not reached a terminal state."""
        handles: list[DelegationHandle] = []
        for record in self._kernel.list_records():
            if not record.kind.startswith("delegation:") or not record.status.active:
                continue
            local = self._local.get(record.execution_id)
            handles.append(
                local
                or DelegationHandle(
                    id=record.execution_id,
                    status=_delegation_status(record),
                    session_id=str(record.payload.get("session_id") or "") or None,
                    created_at=record.created_at,
                )
            )
        return handles

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _execute(
        self,
        handle: DelegationHandle,
        claim: ExecutionClaim,
    ) -> DelegationResult:
        """Run one handle's request through the matching mechanism."""
        request = handle.request
        if request is None:
            handle.status = DelegationStatus.FAILED
            self._settle_claim(
                claim,
                ExecutionStatus.FAILED,
                error="Delegation handle has no request",
            )
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error="Delegation handle has no request",
            )
        started = time.monotonic()
        try:
            if request.kind == DelegationKind.EXTERNAL_CLI:
                result = await self._run_external_cli(request)
            elif request.kind == DelegationKind.PROVIDER:
                result = await self._run_provider(request)
            else:
                result = await self._run_agent(request)
        except asyncio.CancelledError:
            handle.status = DelegationStatus.CANCELLED
            self._settle_claim(
                claim,
                ExecutionStatus.CANCELLED,
                error="delegation cancelled",
            )
            raise
        except Exception as exc:
            result = DelegationResult(
                status=DelegationStatus.FAILED,
                error=f"{type(exc).__name__}: {exc}",
                content=f"Error: {exc}",
                session_id=request.session_id,
            )
        result.duration_s = time.monotonic() - started
        if result.session_id is None:
            result.session_id = request.session_id
        handle.session_id = result.session_id
        handle.status = result.status
        durable_status = {
            DelegationStatus.COMPLETED: ExecutionStatus.COMPLETED,
            DelegationStatus.FAILED: ExecutionStatus.FAILED,
            DelegationStatus.CANCELLED: ExecutionStatus.CANCELLED,
        }.get(result.status, ExecutionStatus.FAILED)
        self._settle_claim(
            claim,
            durable_status,
            result={
                "content": result.content,
                "session_id": result.session_id,
                "status": result.status.value,
            },
            error=result.error,
        )
        self._request_evolution_reflect(request, result)
        return result

    def _settle_claim(
        self,
        claim: ExecutionClaim,
        status: ExecutionStatus,
        *,
        result: dict[str, Any] | None = None,
        error: str = "",
    ) -> None:
        """Settle a delegation without allowing stale ownership to overwrite."""
        try:
            self._kernel.settle(claim, status, result=result, error=error)
        except LostExecutionOwnership:
            logger.warning(
                "stale fence ignored: %s",
                claim.execution_id,
            )

    async def _heartbeat_claim(
        self,
        handle_id: str,
        claim: ExecutionClaim,
    ) -> None:
        """Keep a long-running delegation lease live."""
        interval = max(1.0, float(self._kernel.lease_seconds) / 3.0)
        try:
            while True:
                await asyncio.sleep(interval)
                await asyncio.to_thread(self._kernel.heartbeat, claim)
        except asyncio.CancelledError:
            raise
        except LostExecutionOwnership:
            logger.warning("execution fence lost: %s", handle_id)
        except Exception:
            logger.warning(
                "execution heartbeat failed: %s",
                handle_id,
                exc_info=True,
            )

    def _finish_task(self, handle_id: str, done: asyncio.Task[Any]) -> None:
        """Forget a completed handle task and log any unhandled failure."""
        self._forget(handle_id)
        if done.cancelled():
            return
        exc = done.exception()
        if exc is not None:
            logger.error(
                "execution task failed: %s",
                handle_id,
                exc_info=(type(exc), exc, exc.__traceback__),
            )

    def _forget(self, handle_id: str) -> None:
        """Drop process-local task references after durable settlement."""
        self._local.pop(handle_id, None)
        heartbeat = self._heartbeats.pop(handle_id, None)
        if heartbeat is not None:
            heartbeat.cancel()

    def _request_evolution_reflect(
        self, request: DelegationRequest, result: DelegationResult
    ) -> None:
        """Close the delegation loop into the evolution control plane.

        A finished delegation leaves fresh memory candidates in the buffer;
        queueing a reflect duty makes the background driver consolidate them on
        its next tick and voice the outcome on the agent surface.
        The control queue is deduped and bounded, so a delegation storm
        cannot flood it; failures here must never break the delegation.
        """
        if result.status is not DelegationStatus.COMPLETED:
            return
        try:
            from encre.improve.evolution.engine import get_shared_evolution_engine

            engine = get_shared_evolution_engine()
            engine.request_reflect(
                reason=(
                    "delegation completed: "
                    f"{request.name or request.kind.value}"
                ),
                scope="buffer",
            )
        except Exception:
            logger.debug(
                "evolution reflect request failed", exc_info=True
            )

    async def _run_provider(self, request: DelegationRequest) -> DelegationResult:
        """Dispatch a provider request to the registered provider named on it."""
        name = str(request.provider or "").strip()
        provider = self._resolve_provider(name)
        if provider is None:
            reason = f"Unknown subagent provider: {name or '<empty>'}"
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=reason,
                content=f"Error: {reason}",
                session_id=request.session_id,
            )
        result = await provider.run(request)
        if not isinstance(result, DelegationResult):
            raise TypeError(
                f"subagent provider {name!r} returned {type(result).__name__}, "
                "expected DelegationResult"
            )
        return result

    async def _run_agent(self, request: DelegationRequest) -> DelegationResult:
        """Run an in-process child agent through ``SubAgentRunner``."""
        if self._agent_runner is None:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error="No in-process delegation runner configured",
                content="Error: delegation is unavailable",
            )
        raw = await self._agent_runner.run(**request.agent_kwargs())
        if isinstance(raw, DelegationResult):
            return raw
        if isinstance(raw, dict):
            failed = bool(raw.get("error"))
            content = str(raw.get("content") or "")
            return DelegationResult(
                content=content,
                messages=list(raw.get("messages") or []),
                session_id=raw.get("session_id"),
                references=list(raw.get("references") or []),
                handoff=raw.get("handoff"),
                status=(
                    DelegationStatus.FAILED if failed else DelegationStatus.COMPLETED
                ),
                error=content if failed else "",
            )
        return DelegationResult(content=str(raw or ""))

    async def _run_external_cli(self, request: DelegationRequest) -> DelegationResult:
        """Run an external agent CLI through ``SubAgentBundle``."""
        bundle = SubAgentBundle(
            name=request.name or "external-agent",
            command=list(request.command),
            description="",
            timeout_s=request.timeout_s,
            cwd=request.cwd,
            env_allowlist=list(request.env_allowlist),
            session=self._session,
            bus=self._event_bus,
            max_output_chars=request.max_output_chars or DEFAULT_MAX_OUTPUT_CHARS,
        )
        content = await bundle.run(
            request.prompt,
            _session_id=request.session_id or "",
        )
        failed = content.startswith("Error:")
        return DelegationResult(
            content=content,
            session_id=request.session_id,
            status=(
                DelegationStatus.FAILED if failed else DelegationStatus.COMPLETED
            ),
            error=content if failed else "",
        )

