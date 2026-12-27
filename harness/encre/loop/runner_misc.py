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

"""Auxiliary run-loop methods split out of :mod:`encre.loop.runner`.

Composed into ``EncreLoop`` as ``RunnerMiscMixin``: heartbeat, phase-pipeline driving, session-end recording, short-error formatting and delegation entry points."""

from __future__ import annotations

import os
from encre.logging_config import get_logger
import asyncio
import contextlib
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any
from encre.contracts.delegation import DelegationRequest
from encre.execution import ExecutionClaim, LostExecutionOwnership
from encre.loop.phase_api import PhaseAction, PhaseContext, PhaseOutcome, PhaseResult
from encre.loop.state import PHASE_COMPLETED_EVENT_TYPE
from encre.loop.turn_ctx import TurnContext, TurnExit
from encre.utils.types import AgentEvent

logger = get_logger(__name__)


# Hard safety ceiling for the main session.  Config/workspace may set
# ``max_turns`` freely (0 = unlimited), but a runaway loop -- e.g. one that
# defeats stuck-detection with an alternating or non-erroring no-op tool --
# must never run forever.  This is deliberately very high so legitimate
# long-running sessions are never cut short; it exists only to bound an
# otherwise-unbounded loop.  Env override for operators/CI.
_MAIN_SESSION_HARD_TURN_CAP = int(os.environ.get("ENCRE_MAX_TURNS_HARD_CAP", "100000"))


class RunnerMiscMixin:
    """Auxiliary methods for the run loop."""

    async def _heartbeat_execution(self, claim: ExecutionClaim, fence_ctx: Any = None) -> None:
        """Renew the durable run lease until the execution settles.

        On lease loss, marks the shared ``fence_ctx`` (blocking all further
        side-effect tool calls immediately) and cancels the active run.
        """
        interval = max(1.0, float(self.execution_kernel.lease_seconds) / 3.0)
        while True:
            await asyncio.sleep(interval)
            try:
                claim = await asyncio.to_thread(self.execution_kernel.heartbeat, claim)
                if fence_ctx is not None:
                    fence_ctx.update_claim(claim)
            except LostExecutionOwnership as exc:
                logger.error(
                    "[run] execution fence lost during active run: %s",
                    claim.execution_id,
                )
                if fence_ctx is not None:
                    fence_ctx.mark_lost(str(exc) or "execution fence lost")
                self._cancel_event.set()
                return
            except Exception:
                logger.warning(
                    "[run] execution heartbeat failed: %s",
                    claim.execution_id,
                    exc_info=True,
                )

    @staticmethod
    def _short_detail(text: Any, limit: int = 200) -> str:
        """Collapse *text* to a bounded single-line detail string."""
        if not text:
            return ""
        collapsed = " ".join(str(text).split())
        return collapsed[:limit]

    def _record_session_end(
        self,
        *,
        exc: BaseException | None = None,
        hint: str = "",
    ) -> None:
        """Attribute the session termination and persist it exactly once.

        Converges every termination path (normal stop, turn/cap limit,
        guardrail halt, user abort, released error, hard exception) into one
        writer.  Two artefacts are produced:

        * a ``session_ended`` event on the session state ledger
          (:class:`encre.events.EventSourcedBus`) with payload
          ``{reason, detail, tool?, error_class?, failed_tool_count?}``;
        * an ``end_reason`` entry in the session's ``meta.json`` metadata
          (written through the session's existing meta writer, only when the
          session directory already exists).

        Reason derivation priority: context overflow (error classification
        of the terminating exception) -> user abort (cancel event /
        ``CancelledError``) -> guardrail halt (repetitive tool loop) ->
        max turns -> last failed tool -> exception class -> normal stop
        hint.  Must never raise: attribution failures are logged and
        swallowed.
        """
        if getattr(self, "_session_end_recorded", False):
            return
        self._session_end_recorded = True
        payload: dict[str, Any] = {"reason": "", "detail": ""}
        try:
            detail_text: Any = hint
            overflow = False
            if exc is not None:
                detail_text = exc
                if isinstance(exc, Exception):
                    try:
                        from encre.errors import is_context_overflow

                        overflow = is_context_overflow(exc)
                    except Exception:
                        overflow = False
            if "overflow" in (hint or "").lower():
                overflow = True
            if overflow:
                payload["reason"] = "context_overflow"
                payload["detail"] = self._short_detail(detail_text) or "context overflow"
            elif (exc is not None and isinstance(exc, asyncio.CancelledError)) or (exc is None and self._cancelled()):
                payload["reason"] = "user_abort"
                payload["detail"] = "cancelled by user"
            elif self._guardrail_halt:
                payload["reason"] = "tool_failure"
                payload["detail"] = "guardrail halt: repetitive tool loop"
            elif self.session.is_max_turns_reached() or self.session.turn_count >= _MAIN_SESSION_HARD_TURN_CAP:
                payload["reason"] = "max_turns"
                payload["detail"] = f"turn limit reached (turns={self.session.turn_count})"
            else:
                failed = [tc for tc in self.telemetry.tool_calls if not tc.success] if self.telemetry is not None else []
                if failed:
                    payload["reason"] = "tool_failure"
                    payload["tool"] = failed[-1].tool_name
                    payload["failed_tool_count"] = len(failed)
                    payload["detail"] = self._short_detail(failed[-1].error_message) or "last tool call failed"
                elif exc is not None:
                    payload["reason"] = "model_error"
                    payload["detail"] = self._short_detail(detail_text)
                    try:
                        from encre.errors import classify_exception

                        payload["error_class"] = classify_exception(exc).value
                    except Exception:
                        payload["error_class"] = type(exc).__name__
                elif hint == "stop" and not self._recent_run_error():
                    payload["reason"] = "completed"
                    payload["detail"] = "run finished normally"
                else:
                    payload["reason"] = "model_error"
                    payload["detail"] = self._short_detail(hint) or "run ended"
        except Exception:
            logger.debug("[run] session end attribution failed", exc_info=True)
            return
        # Persist 1: state-ledger entry (never breaks the loop).
        try:
            self._state_mgr.record("session_ended", payload)
        except Exception:
            logger.debug("[run] session_ended event failed", exc_info=True)
        # Persist 2: end_reason in meta.json via the session's own writer.
        try:
            meta_dir = Path(
                "data",
                "sessions",
                getattr(self.session, "id", "") or "unknown",
            )
            if meta_dir.is_dir():
                self.session.metadata["end_reason"] = payload
                self.session._save_meta_file(meta_dir)
        except Exception:
            logger.debug("[run] end_reason meta write failed", exc_info=True)

    def _recent_run_error(self) -> bool:
        """Return True when a recent persisted message carries an error.

        Used to distinguish a normal stop from a released backend error
        (which stores ``errorMessage``/``errorCode`` on the assistant
        message before exiting).
        """
        try:
            for msg in self.session.messages[-5:]:
                if isinstance(msg, dict) and (msg.get("errorMessage") or msg.get("errorCode")):
                    return True
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
        return False

    async def _drive_phases(
        self,
        phases: list[Any],
        t: TurnContext,
        outcome: PhaseOutcome,
    ) -> AsyncGenerator[AgentEvent]:
        """Run ``phases`` sequentially while streaming their events.

        Each phase runs to completion inside a worker task while this
        generator streams the events the phase emits to the caller.  The
        rendezvous queue (``maxsize=1``) keeps the pull semantics of the
        original inline ``async for ... yield`` sequence: the pipeline runs
        at most one event ahead of the consumer, so a slow or paused
        consumer (review approval, backpressured websocket) suspends the
        pipeline exactly as the old generator-based phases did.

        Control flow: the first phase that returns a non-``CONTINUE``
        :class:`~encre.loop.phase_api.PhaseResult` ends the pipeline and its
        action is recorded in ``outcome``.  A phase raising
        :class:`~encre.loop.turn_ctx.TurnExit` is translated into
        :attr:`PhaseAction.EXIT`; any other exception is re-raised to the
        caller **after** the events already emitted have been drained, so
        the consumer never loses events that were produced before the
        failure (identical to the old inline sequence).  When the consumer
        abandons or is cancelled mid-stream, the worker task is cancelled
        and reaped -- no orphan task outlives the pipeline.

        Args:
            phases: The snapshot of the pipeline to execute, in order.
            t: The shared turn context handed to every phase.
            outcome: Mutable accumulator receiving the final action/reason.

        Yields:
            The :class:`~encre.utils.types.AgentEvent` items the phases emit.
        """
        # Allow the model phase to run ahead of the consumer.  With the
        # transport writer decoupled, dispatch is a cheap enqueue; a deep
        # queue absorbs snapshot/context work between events instead of
        # stalling token generation on it.
        queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=256)
        errors: list[BaseException] = []

        async def _worker() -> None:
            try:
                for phase in phases:
                    ctx = PhaseContext(_loop=self, turn=t, sink=queue.put)
                    result: PhaseResult = await phase.run(ctx)
                    # Phase journal: persist that this phase ran to
                    # completion so a crash mid-turn is detectable on
                    # restart (see LoopStateMachine.last_incomplete_turn).
                    self._state_mgr.record(
                        PHASE_COMPLETED_EVENT_TYPE,
                        {
                            "turn": self.session.turn_count,
                            "phase": getattr(phase, "name", "") or type(phase).__name__,
                        },
                    )
                    if result.action is not PhaseAction.CONTINUE:
                        outcome.action = result.action
                        outcome.reason = result.reason
                        return
            except TurnExit:
                # Historical monolith ``return``: stop everything, skip the
                # post-loop finalisation -- expressed as the EXIT action.
                outcome.action = PhaseAction.EXIT
            except BaseException as exc:
                # Re-raised on the caller side after the queue is drained.
                errors.append(exc)

        worker = asyncio.create_task(_worker())
        get_op: asyncio.Future[Any] | None = None
        try:
            while True:
                if queue.empty() and worker.done():
                    break
                if get_op is None:
                    get_op = asyncio.ensure_future(queue.get())
                _done, _ = await asyncio.wait(
                    {get_op, worker},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if get_op in _done:
                    yield get_op.result()
                    get_op = None
        finally:
            if get_op is not None and not get_op.done():
                get_op.cancel()
            if not worker.done():
                worker.cancel()
            # Reap the worker so nothing outlives the pipeline; its exception
            # (if any) is re-raised below on the normal completion path.
            with contextlib.suppress(BaseException):
                await worker
        if errors:
            raise errors[0]

    async def delegate(
        self,
        prompt: str,
        system_prompt: str = "",
        max_turns: int = 0,
        max_tokens: int = 0,
        model: str = "",
        api_key: str = "",
        base_url: str = "",
        tool_policy: str = "all",
        progress_callback: Any = None,
        event_callback: Any = None,
        session_id: str | None = None,
        resume_session_id: str | None = None,
        cache_context: Any = None,
        permission_mode: str = "",
        model_index: int | None = None,
        mode: Any = None,
        isolated: bool = False,
    ) -> dict[str, Any]:
        """Delegate one unit of work to a child agent (public entry).

        Every delegation in the harness -- tool dispatch, swarm nodes, DAG
        nodes, tracked tasks, autonomy self-runs -- goes through this method,
        which submits a :class:`DelegationRequest` to the single delegation
        engine.  The returned mapping keeps the historical sub-agent result
        shape (``content`` / ``messages`` / ``session_id`` / ``references`` /
        ``handoff``), so consumers need no result-shape changes.
        """
        result = await self.delegation.delegate(
            DelegationRequest(
                prompt=prompt,
                system_prompt=system_prompt,
                max_turns=max_turns,
                max_tokens=max_tokens,
                model=model,
                api_key=api_key,
                base_url=base_url,
                tool_policy=tool_policy,
                progress_callback=progress_callback,
                event_callback=event_callback,
                session_id=session_id,
                resume_session_id=resume_session_id,
                cache_context=cache_context,
                permission_mode=permission_mode,
                model_index=model_index,
                mode=mode,
                isolated=isolated,
            )
        )
        return result.as_mapping()
