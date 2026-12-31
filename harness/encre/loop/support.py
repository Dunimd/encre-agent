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

__doc__ = """Runtime-support mixin for the agent loop.

Groups the cross-phase helper methods of :class:`~encre.loop.runner.EncreLoop`:
working-set / task-stage bridges, turn summaries, delegation
(advisor sub-agents), stuck-loop bookkeeping, cancel handling, cancelled-turn
finalisation, streaming timeout wrapper, skill bridges and streaming tool
pre-execution.  Bodies are unchanged from the original monolith.
"""

import asyncio
import contextlib
import json
import time
from collections.abc import AsyncGenerator
from typing import Any

from encre.backends.retry import RETRY_BUDGET_SINK, RETRY_NOTICE_SINK
from encre.compact.engine import extract_user_requirements
from encre.contracts.events import new_envelope
from encre.events.retry import RetryObservation
from encre.logging_config import get_logger
from encre.utils.loop_helpers import _PROMPT_CACHE_TTL_SECONDS, _WRITE_TOOL_NAMES, tool_call_name
from encre.utils.types import BackendError, BackendEvent

logger = get_logger(__name__)


def _retry_event_to_notice(ev: Any) -> RetryObservation:
    """Convert a retry engine :class:`~encre.backends.retry.RetryEvent` into the
    agent-level :class:`RetryObservation` the client renders.

    Field access is duck-typed on purpose: the loop's sink is installed as a
    callback and must keep working even if a provider ships its own event
    object, and a missing field is far less harmful here than an exception
    raised inside the retry engine.
    """
    error_class = getattr(ev, "error_class", None)
    status_code = int(getattr(ev, "status_code", 0) or 0)
    delay_ms = int(getattr(ev, "delay_ms", 0) or 0)
    message = str(getattr(ev, "message", "") or "")
    return RetryObservation(
        scope="request",
        attempt=int(getattr(ev, "attempt", 0) or 1),
        max_attempts=int(getattr(ev, "max_retries", 0) or 0),
        delay_ms=delay_ms,
        message=message,
        status_code=status_code,
        error_class=str(getattr(error_class, "value", "") or ""),
        error_type="http_status" if status_code else "exception",
        error_detail=message,
        delay_s=delay_ms / 1000.0,
    )


class LoopSupportMixin:
    """Cross-phase runtime-support helpers."""

    def _emit_event(
        self,
        kind: str,
        payload: dict[str, Any] | None = None,
        *,
        refs: list[str] | None = None,
    ) -> None:
        """Publish one observation event on the unified stream.

        Every phase reports through this single exit: the event is appended
        to the session's backbone by the :class:`~encre.events.port.BusEventPort`
        adapter, and subscribers (telemetry, transport projections, plugin
        taps) derive their output from it.  Publishing must never break a
        turn, so failures are suppressed.

        Args:
            kind: Event kind (``tool_call``, ``turn_completed``, ...).
            payload: Event load; kept JSON-native by the bus at persist time.
            refs: Related ids (tool call ids, memory entries).
        """
        port = getattr(self, "events", None)
        if port is None:
            return
        with contextlib.suppress(Exception):
            port.publish(new_envelope(kind, payload=payload or {}, refs=refs))

    def _emit_retry(self, notice: RetryObservation) -> None:
        """Publish one retry observation (``retry``) on the unified stream."""
        self._emit_event("retry", notice.to_payload())

    def _announce_retry(
        self,
        *,
        scope: str = "request",
        attempt: int = 1,
        max_attempts: int = 0,
        delay_ms: int = 0,
        message: str = "",
        status_code: int = 0,
        error_class: str = "",
    ) -> RetryObservation:
        """Create, publish and return a retry observation for direct loop yields."""
        notice = RetryObservation(
            scope=scope,
            attempt=attempt,
            max_attempts=max_attempts,
            delay_ms=delay_ms,
            message=message,
            status_code=status_code,
            error_class=error_class,
            error_type="http_status" if status_code else (scope or "retry"),
            error_detail=message,
            delay_s=delay_ms / 1000.0,
        )
        self._emit_retry(notice)
        return notice

    def _emit_tool_call(
        self,
        tool_name: str,
        latency_ms: float,
        success: bool = True,
        tokens_used: int = 0,
        error_message: str = "",
    ) -> None:
        """Emit one tool invocation observation (``tool_call``)."""
        self._emit_event(
            "tool_call",
            {
                "tool_name": tool_name,
                "latency_ms": latency_ms,
                "success": success,
                "tokens_used": tokens_used,
                "error_message": error_message,
            },
        )

    def _emit_permission_decision(
        self,
        tool_name: str,
        effect: str,
        source: str,
        matched_rule: str = "",
    ) -> None:
        """Emit one permission decision observation (``permission_decision``)."""
        self._emit_event(
            "permission_decision",
            {
                "tool_name": tool_name,
                "effect": effect,
                "source": source,
                "matched_rule": matched_rule,
            },
        )

    def _emit_context_breakdown(self, sections: dict[str, int]) -> None:
        """Emit the compiled-context section breakdown (``context_breakdown``)."""
        self._emit_event("context_breakdown", {"sections": dict(sections)})

    def _emit_context_usage(self, usage: dict[str, Any]) -> None:
        """Emit the per-request context composition (``context_usage``)."""
        self._emit_event("context_usage", {"usage": dict(usage)})

    def _emit_turn_metrics(
        self,
        turn_number: int,
        event_count: int,
        latency_ms: float,
        compact_triggered: bool = False,
        token_usage: dict[str, int] | None = None,
        model: str = "",
        channel: str = "",
    ) -> None:
        """Emit one finished turn's measurements (``turn_completed``)."""
        self._emit_event(
            "turn_completed",
            {
                "turn_number": turn_number,
                "event_count": event_count,
                "latency_ms": latency_ms,
                "compact_triggered": compact_triggered,
                "token_usage": dict(token_usage or {}),
                "model": model,
                "channel": channel,
            },
        )

    def _cache_fresh(self, built_at: float, ttl: float = _PROMPT_CACHE_TTL_SECONDS) -> bool:
        """Return ``True`` if a cached item built at ``built_at`` is still valid.

        Args:
            built_at: Epoch timestamp when the item was cached.
            ttl: Time-to-live in seconds; defaults to the module-level
                ``_PROMPT_CACHE_TTL_SECONDS``.

        Returns:
            ``True`` when ``ttl`` seconds have not elapsed since ``built_at``.
        """
        return (time.time() - built_at) < ttl

    def _resolve_slot_budget(self) -> int:
        """Resolve the per-turn output slot budget.

        Honors a one-shot max-tokens override (consumed once used), else falls
        back to the configured default slot tokens when smaller than max_tokens.
        Centralized so both the pre-API pressure check and the chat call use
        the identical budget without fragile in-scope name probing.
        """
        if self._max_output_tokens_override:
            budget = self._max_output_tokens_override
            self._max_output_tokens_override = None
            return budget
        if (
            self.config.default_slot_tokens
            and self.config.default_slot_tokens < self.config.max_tokens
        ):
            return self.config.default_slot_tokens
        return self.config.max_tokens

    def _set_task_stage(self, stage: str, reason: str = "") -> None:
        """Update the working-set task stage and its reason string.

        Args:
            stage: The new stage label (e.g. ``discover``/``execute``/
                ``verify``/``report``).
            reason: Optional human-readable explanation for the transition.

        Returns:
            None.
        """
        self._working_set.set_task_stage(stage, reason)

    def _update_user_requirements(self, messages: list[dict[str, Any]]) -> None:
        """Persist the user's core requirements after a compaction.

        Extracts the ``Primary Request and Intent`` section from the newest
        compact-summary block in ``messages`` and stores it in session
        metadata (``user_requirements_summary``), from where it is re-injected
        into the system prompt each turn.  Without this refresh the injected
        requirements stay stale after every compaction, so the model slowly
        forgets what the user actually asked for and starts repeating work.

        Args:
            messages: The compacted message list (result of a compaction).
        """
        try:
            summary = ""
            for m in reversed(messages or []):
                if m.get("is_compact_summary") or m.get("name") == "compact_summary":
                    content = m.get("content", "")
                    if isinstance(content, str) and content.strip():
                        summary = content
                        break
            if not summary:
                return
            req = extract_user_requirements(summary)
            if req:
                self._state_mgr.user_requirements_summary = req
                logger.debug("user requirements summary updated")
        except Exception:
            logger.warning("user requirements update failed", exc_info=True)

    def _infer_task_stage(self, prompt: str, prepared: list[dict[str, Any]] | None = None) -> str:
        """Infer the current task stage from the prompt and prepared tools.

        Args:
            prompt: The user prompt used to detect stage keywords.
            prepared: Optional prepared tool list whose semantics inform the
                stage.

        Returns:
            The inferred stage label as a string.
        """
        return self._working_set.infer_task_stage(prompt, prepared)

    def _summarize_args(self, args: dict[str, Any]) -> str:
        """Produce a short human-readable summary of a tool's arguments.

        Args:
            args: The tool argument mapping to summarise.

        Returns:
            A condensed string description of the arguments.
        """
        return self._working_set._summarize_args(args)

    def _refresh_working_set(
        self, prompt: str, prepared: list[dict[str, Any]] | None = None
    ) -> None:
        """Refresh the working-set view from the latest prompt and tools.

        Args:
            prompt: The latest user prompt.
            prepared: The latest prepared tool list.

        Returns:
            None.
        """
        self._working_set.refresh_working_set(prompt, prepared)

    def _build_working_set_prompt(self) -> str:
        """Render the working-set section of the system prompt.

        Returns:
            The working-set prompt fragment as a string.
        """
        return self._working_set.build_working_set_prompt()

    def _maybe_record_turn_summary(
        self,
        prompt: str,
        prepared: list[dict[str, Any]],
        tool_outcomes: list[dict[str, Any]],
    ) -> None:
        """Record a per-turn summary into the working set when appropriate.

        Args:
            prompt: The turn's user prompt.
            prepared: The prepared tools for the turn.
            tool_outcomes: The outcomes of the tool executions this turn.

        Returns:
            None.
        """
        self._working_set.maybe_record_turn_summary(prompt, prepared, tool_outcomes)

    def _build_turn_summary_prompt(self) -> str:
        """Render the accumulated turn summaries as a prompt fragment.

        Returns:
            The turn-summary prompt fragment as a string.
        """
        return self._working_set.build_turn_summary_prompt()

    def _build_stage_prompt(self) -> str:
        """Render the current task-stage prompt fragment.

        Returns:
            The stage prompt fragment as a string.
        """
        return self._working_set.build_stage_prompt()

    def _should_delegate_sub_agent(
        self, prompt: str, prepared: list[dict[str, Any]]
    ) -> tuple[bool, str, str]:
        """Decide whether to delegate the current task to a sub-agent.

        Delegation is only considered at the top level (``sub_agent_depth == 0``)
        to avoid nested sub-agents. The decision combines rule-based heuristics
        (current task stage plus counts of search/write tools, plus prompt
        keywords) with the evolution ``meta`` model's own ``should_delegate``
        judgement.

        Args:
            prompt: The user prompt, lower-cased internally for keyword checks.
            prepared: The prepared tool list whose ``semantics`` inform the
                counts.

        Returns:
            A ``(should_delegate, role, reason)`` tuple. ``role`` is one of
            ``"researcher"``, ``"coder"`` or ``"reviewer"`` and ``reason`` is a
            short explanation; both are empty strings when delegation is not
            recommended.
        """
        if self.sub_agent_depth > 0:
            return False, "", ""
        prompt_lower = (prompt or "").lower()
        stage = str(self._state_mgr.task_stage)
        tool_count = len(prepared)
        search_count = sum(
            1
            for p in prepared
            if p.get("semantics", {}).get("semantic_type") in {"search", "read", "network"}
        )
        write_count = sum(
            1 for p in prepared if p.get("semantics", {}).get("semantic_type") in {"write", "exec"}
        )

        if stage == "discover" and (
            # English and Chinese variants of the "dig in" verb: 调研 means
            # "investigate / survey", kept because some users phrase prompts in CJK.
            search_count >= 3
            or any(
                x in prompt_lower for x in ("compare", "investigate", "research", "analyze", "调研")
            )
        ):
            return True, "researcher", "parallel research would reduce repeated discovery turns"
        # WORKSPACE mode: before heavy implementation begins, force an
        # architect pass so the coder is anchored to a written design
        # contract instead of free-styling.  The architect output is persisted
        # as a contract artifact (see save_architecture_contract) and
        # re-injected on every turn.
        if self._profile.workspace_delegation and stage == "execute" and write_count >= 2:
            return (
                True,
                "architect",
                "workspace delivery requires a written architecture contract before implementation",
            )
        if stage == "execute" and write_count >= 2 and tool_count >= 4:
            return (
                True,
                "coder",
                "execution has become multi-step and benefits from a focused implementer",
            )
        if stage in {"verify", "report"} or any(
            x in prompt_lower for x in ("review", "audit", "check regression", "inspect", "复核")
        ):
            return True, "reviewer", "a reviewer sub-agent can inspect regressions and residual risks"
        should_delegate, reason = self.meta.should_delegate(prompt)
        if should_delegate:
            return True, "researcher", reason
        return False, "", ""

    async def _maybe_run_advisor_sub_agent(
        self, prompt: str, prepared: list[dict[str, Any]]
    ) -> str:
        """Run an advisor sub-agent and return its condensed guidance.

        First consults :meth:`_should_delegate_sub_agent`; if delegation is not
        recommended, or no configured sub-agent matches the chosen role, returns
        an empty string. Otherwise it spawns a short-lived advisor sub-agent
        (two turns max) with a focused prompt and returns up to 1500 characters
        of its reply. Success and failure are both recorded with the evolution
        ``meta`` tracker, and the delegation is appended to the session's
        delegate history (capped at 20 entries).

        Args:
            prompt: The parent task prompt.
            prepared: The prepared tool list used for the delegation decision.

        Returns:
            The advisor's trimmed guidance string, or ``""`` when no advisor ran.
        """
        should_delegate, delegate, reason = self._should_delegate_sub_agent(prompt, prepared)
        if not should_delegate or not delegate:
            return ""
        try:
            role = next(
                (
                    sa
                    for sa in getattr(self.config, "sub_agents", [])
                    if str(sa.name).lower() == delegate.lower()
                ),
                None,
            )
        except Exception:
            role = None
        if role is None:
            return ""
        # Build a tightly scoped prompt so the advisor stays concise and on-task.
        advisor_prompt = (
            f"Parent task: {prompt}\n\n"
            f"Current work phase: {self._state_mgr.task_stage}\n"
            f"Reason for delegation: {reason}\n\n"
            "Return only concise guidance for the parent agent:\n"
            "1. What facts matter most now\n"
            "2. What next step should be taken\n"
            "3. What to avoid repeating\n"
        )
        try:
            result = await self.delegate(
                prompt=advisor_prompt,
                system_prompt=role.system_prompt or "",
                max_turns=2,
                tool_policy=role.tool_policy or "all",
                permission_mode=getattr(role, "permission_mode", "") or "",
                model_index=getattr(role, "model_index", None),
            )
            content = str(result.get("content", "") or "").strip()
            if content:
                # Persist architect guidance as a binding architecture
                # contract artifact in the workspace (if any).  The contract is
                # re-injected into the system prompt on every turn, so the main
                # agent stays anchored to the agreed design instead of drifting.
                try:
                    from encre.modes.architecture_contract import is_contract_role, save_architecture_contract

                    if is_contract_role(delegate):
                        ws = getattr(self.config, "workspace", "") or ""
                        _saved = save_architecture_contract(
                            ws, delegate, content, parent_task=prompt
                        )
                        if _saved:
                            logger.info(
                                "saved %s contract artifact: %s", delegate, _saved
                            )
                except Exception:
                    logger.warning(
                        "failed to persist %s contract artifact", delegate, exc_info=True
                    )
                history = list(self._state_mgr.delegate_history)
                history.append(
                    {
                        "delegate": delegate,
                        "reason": reason,
                        "turn": self.session.turn_count,
                        "timestamp": time.time(),
                    }
                )
                # Keep the delegate history bounded to the most recent 20 events.
                if len(history) > 20:
                    history = history[-20:]
                self._state_mgr.delegate_history = history
                self.meta.record_delegation(prompt, delegate, True)
                return content[:1500]
        except Exception:
            logger.warning("advisor sub-agent failed", exc_info=True)
            self.meta.record_delegation(prompt, delegate, False)
        return ""

    def _build_stuck_recovery_prompt(self) -> str:
        """Build an instruction prompt injected when the loop is stuck.

        Returns an empty string when no stuck events have been recorded;
        otherwise returns a short remediation checklist that names the repeated
        tool-call signature and tells the model to diverge from the loop.

        Returns:
            The stuck-recovery prompt fragment, or ``""`` if not stuck.
        """
        stuck_events = self._state_mgr.stuck_events
        if not stuck_events:
            return ""
        latest = stuck_events[-1]
        lines = ["## Stuck Recovery"]
        lines.append("You are repeating similar tool calls without enough new information.")
        lines.append(f"Repeated signature: {latest.get('signature', '')}")
        lines.append("Before calling another tool, do all of the following:")
        lines.append("1. State what is already known.")
        lines.append("2. State the smallest missing fact.")
        lines.append("3. Choose one next action that differs from the repeated loop.")
        lines.append(
            "4. Prefer reading existing artifacts or summarizing rather than repeating the same call."
        )
        return "\n".join(lines)

    def _record_stuck_event(self, signature: tuple[str, ...]) -> None:
        """Record a repeated tool-call signature as a stuck event.

        Appends a ``(turn, signature, timestamp)`` record to the session's stuck
        event list, keeping at most the most recent 20 entries.

        Args:
            signature: The tuple identifying the repeated tool-call pattern.

        Returns:
            None.
        """
        stuck = list(self._state_mgr.stuck_events)
        stuck.append(
            {
                "turn": self.session.turn_count,
                "signature": " | ".join(signature),
                "timestamp": time.time(),
            }
        )
        if len(stuck) > 20:
            stuck = stuck[-20:]
        self._state_mgr.stuck_events = stuck

    async def aclose(self) -> None:
        """Release backend resources (httpx clients, model memory, etc.).

        Returns:
            None.
        """
        # Final teardown owns the whole agent tree: stop the loop, cascade
        # cancel to child loops (signalling their terminal abort events) and
        # cancel detached background sub-agents before the backend goes away.
        with contextlib.suppress(Exception):
            self.cancel()
        # Lazy plugins may listen for the loop lifecycle (``session_end``).
        self._emit_plugin_event("session_end")
        # The self-evolution engine is a PROCESS-WIDE singleton: this loop
        # only unbinds its own runtime handle -- it must never stop the
        # shared engine or the background driver heartbeat, which other live
        # sessions still depend on.
        engine = getattr(self, "evolution_engine", None)
        if engine is not None:
            try:
                engine.unbind_runtime(self)
            except Exception:
                logger.warning("engine unbind failed", exc_info=True)
        # A speculative summary precompute must not outlive the loop (its
        # backend is about to be closed).
        self._cancel_summary_precompute()
        await self.abort_inflight()

    async def abort_inflight(self) -> None:
        """Drop the backend HTTP client to abort any in-flight model request.

        Unlike :meth:`aclose`, this is not a loop teardown: the backend keeps
        its configuration and lazily recreates the client on the next request,
        so the session stays reusable after a Stop, rollback or eviction.
        Product layers call this single contract instead of poking
        ``loop.backend.aclose`` directly.  The abort cascades through
        ``_child_loops`` because each sub-agent loop owns its own backend and
        an in-flight child model request must stop with the parent turn.
        No-op when no backend is configured anywhere in the tree.
        """
        seen: set[int] = set()
        backends: list[Any] = []
        stack: list[Any] = [self]
        while stack:
            current = stack.pop()
            if id(current) in seen:
                continue
            seen.add(id(current))
            backend = getattr(current, "backend", None)
            if backend is not None:
                backends.append(backend)
            children = getattr(current, "_child_loops", None)
            if children:
                stack.extend(list(children))
        unique_backends: list[Any] = []
        seen_backends: set[int] = set()
        for backend in backends:
            if id(backend) in seen_backends:
                continue
            seen_backends.add(id(backend))
            unique_backends.append(backend)
        for backend in unique_backends:
            try:
                await backend.aclose()
            except Exception as e:
                logger.warning('Error closing backend: %s', e, extra={'backend': type(backend).__name__})

    def _signal_running_tool_abort(self, *, include_children: bool = True) -> None:
        """Signal the shell abort event of this loop (and optionally its children).

        Long-lived terminal commands run as subprocesses outside the asyncio
        task tree: cancelling the task or setting the tool-stop flag never
        reaches them on its own.  The terminal tool registers an abort event
        under the owning session id and watches it directly, so every stop
        path (whole-turn cancel, per-tool stop, parent cancel cascading into
        sub-agents) must set the matching events here.  Event lookup is by
        session id and tolerates a missing event (no terminal command is
        running).

        Args:
            include_children: When ``True`` (whole-turn cancel) also signal
                every loop in ``_child_loops``.  Per-tool stop passes
                ``False``: it must abort only the terminal tool this loop is
                currently running, never a detached background sub-agent's
                shell.
        """
        from encre.tools.runtime import get_bash_abort_event

        loops = [self, *(getattr(self, "_child_loops", None) or ())] if include_children else [self]
        for lp in loops:
            sid = str(getattr(getattr(lp, "session", None), "id", "") or "")
            if not sid:
                continue
            evt = get_bash_abort_event(sid)
            if evt is not None:
                evt.set()

    def cancel(self) -> None:
        """Signal the agent loop to stop at the next checkpoint.

        Also cancels any active sub-agent loops spawned by this loop so a
        single Stop click terminates the entire agent tree.
        """
        self._cancel_event.set()
        # Abort in-flight model requests as part of the single Stop path.
        # Product layers may also await abort_inflight() explicitly; both
        # paths share idempotent backend aclose(), and this guard keeps one
        # scheduled abort per loop while a previous abort is still running.
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None
        if running_loop is not None:
            abort_task = getattr(self, "_abort_task", None)
            if abort_task is None or abort_task.done():
                self._abort_task = running_loop.create_task(self.abort_inflight())
        # A terminal command runs outside the asyncio task tree; signal its
        # abort event for this loop and every child loop so the whole tree's
        # subprocesses stop with the turn.
        self._signal_running_tool_abort()
        # Stop any in-flight speculative summary; the turn is being cancelled.
        self._cancel_summary_precompute()
        # Streaming pre-execution tasks must stop with the turn: without this
        # a long bash command launched while streaming would outlive Stop and
        # could later write its result into a new attempt's result map.
        self._reset_streaming_tool_state(cancel=True)
        # Snapshot to avoid mutation-during-iteration: a child cancel may
        # synchronously trigger cleanup that touches ``_child_loops``.
        for child in list(self._child_loops):
            try:
                child.cancel()
            except Exception:
                logger.warning("failed to cancel child loop", exc_info=True)
        # Background sub-agents are NOT child loops (the parent turn never
        # awaits them): cancel their handles explicitly so a terminated
        # Team Leader takes its detached members with it.
        manager = getattr(self, "_bg_sub_agents", None)
        if manager is not None:
            try:
                manager.cancel_all()
            except Exception:
                logger.warning(
                    "failed to cancel background sub-agents", exc_info=True
                )
        # Allow sanitize to re-run on the next turn so any incomplete
        # assistant+tool_calls message (from an interrupted tool execution)
        # is cleaned up before the backend sees it, preventing 400 errors.
        self._sanitized_branches.clear()

    def _cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def _clear_pending_stream(self) -> None:
        """Forget the streamed tail once this turn's assistant output is committed.

        ``_pending_stream_text`` / ``_pending_stream_thinking`` mirror what was
        streamed to the client and exist only to rescue text that never reached
        the transcript (cancelled between stream and commit).  Once the turn's
        assistant message is written the tail IS in the transcript -- and since
        :meth:`_finalize_cancelled_turn` also runs on normally-finishing turns,
        a stale buffer makes it append the same text a second time to the
        message it just committed, and stamp ``interrupted: true`` on a turn
        that ended fine.

        Call this immediately after every successful assistant commit.
        """
        self._pending_stream_text = []
        self._pending_stream_thinking = []

    def _finalize_cancelled_turn(self) -> int:
        """Defense layer: close any half-finished tool_use in session state.

        After a cancel breaks out of the run loop, the last assistant
        message may declare tool_calls whose results were never written (the
        tool was cancelled before it ran). That orphan tool_use breaks the
        history sidebar, rollback, and the next API request. This scans the
        *persisted* session messages and synthesizes an error tombstone for
        every tool_call id lacking a matching tool_result, so the session
        history is always self-consistent -- not merely repaired at request
        time by the sanitize gateway.

        Returns the number of tombstones added. Idempotent: a second call on
        an already-closed history adds nothing.
        """
        # Persist any partially-streamed assistant content (text/thinking) that
        # was never committed because the run was cancelled before a text block
        # completed. Without this, a refresh loses the tail the user already saw.
        pending_text = "".join(self._pending_stream_text).strip()
        pending_thinking = "".join(self._pending_stream_thinking).strip()
        if pending_text or pending_thinking:
            msgs = self.session.messages
            # The streamed tail belongs to the turn's assistant output. When a
            # committed assistant already exists for this turn (typically the
            # tool-calling message), append to it instead of dropping the
            # content -- it was already streamed to the client, so losing it
            # here makes a session switch show a truncated thought.
            last = msgs[-1] if msgs else None
            if last is not None and last.get("role") == "assistant":
                if pending_thinking:
                    last["reasoning_content"] = (
                        last.get("reasoning_content") or ""
                    ) + pending_thinking
                if pending_text:
                    existing = last.get("content") or ""
                    last["content"] = (
                        (existing + "\n\n" + pending_text) if existing else pending_text
                    )
                segs = list(last.get("segments") or [])
                if pending_thinking:
                    segs.append({"kind": "thinking", "text": pending_thinking})
                if pending_text:
                    segs.append({"kind": "text", "text": pending_text})
                last["segments"] = segs
                last["interrupted"] = True
                self.session.mark_messages_dirty()
                logger.info(
                    "merged partial streamed assistant into last message (%d text, %d thinking chars)",
                    len(pending_text),
                    len(pending_thinking),
                )
            elif last is None or last.get("role") != "assistant":
                # No committed assistant for the current turn yet. This also
                # covers a trailing tool/system result -- the model was
                # streaming fresh thinking about a tool result when the cancel
                # landed. Without this branch the pending thinking fell
                # through both arms and was silently dropped, leaving the
                # turn as an empty round after a session switch.
                msg_kwargs: dict[str, Any] = {}
                segs: list[dict[str, Any]] = []
                if pending_thinking:
                    msg_kwargs["reasoning_content"] = pending_thinking
                    segs.append({"kind": "thinking", "text": pending_thinking})
                if pending_text:
                    segs.append({"kind": "text", "text": pending_text})
                if segs:
                    msg_kwargs["segments"] = segs
                msg_kwargs["interrupted"] = True
                self.session.add_message("assistant", pending_text or None, **msg_kwargs)
                logger.info(
                    "persisted partial streamed assistant (%d text, %d thinking chars)",
                    len(pending_text),
                    len(pending_thinking),
                )
            self._pending_stream_text = []
            self._pending_stream_thinking = []

        msgs = self.session.messages
        if not msgs:
            return 0
        # Walk from the end; the only assistant whose tool_calls can be
        # unmatched is the last assistant with tool_calls (results, if any,
        # sit right after it).
        last_asst_idx = -1
        for i in range(len(msgs) - 1, -1, -1):
            if msgs[i].get("role") == "assistant" and msgs[i].get("tool_calls"):
                last_asst_idx = i
                break
        if last_asst_idx < 0:
            return 0
        asst = msgs[last_asst_idx]
        declared = {
            tc.get("id", "")
            for tc in (asst.get("tool_calls") or [])
            if isinstance(tc, dict) and tc.get("id")
        }
        if not declared:
            return 0
        # Collect tool_result ids that immediately follow this assistant.
        have: set[str] = set()
        j = last_asst_idx + 1
        while j < len(msgs) and msgs[j].get("role") == "tool":
            tid = msgs[j].get("tool_call_id", "")
            if tid:
                have.add(tid)
            j += 1
        missing = declared - have
        if not missing:
            return 0
        tombstone = (
            "[Error: This tool call was cancelled before it completed. No result was produced.]"
        )
        added = 0
        for mid in sorted(missing):
            self.session.add_tool_result(mid, tombstone, is_error=True)
            added += 1
        if added:
            logger.info(
                "finalized cancelled turn: %d tombstone(s) for orphan tool_use",
                added,
            )
        # A tombstoned ``submit_review`` means nobody is waiting on the review
        # any more. Close the record too, or the card keeps claiming the user
        # still has a decision to make.
        cancelled_names = {
            tool_call_name(tc)
            for tc in asst.get("tool_calls") or []
            if isinstance(tc, dict) and tc.get("id") in missing
        }
        if "submit_review" in cancelled_names:
            self._pending_review_notice = self._cancel_pending_review()
        return added

    def _cancel_pending_review(self) -> dict[str, Any] | None:
        """Mark the unresolved review record ``cancelled``; return its dict.

        Returns ``None`` when nothing is pending, so callers can skip the
        echo. Also drops the wake-up handle: a late approve/reject click must
        not be treated as a decision the loop is still waiting for.
        """
        reviews = self.session.metadata.get("reviews") or []
        for entry in reversed(reviews):
            if isinstance(entry, dict) and entry.get("status") == "review":
                entry["status"] = "cancelled"
                current = getattr(self, "_current_review", None)
                if current is not None and current.review_id == entry.get("review_id"):
                    current.status = "cancelled"
                # Wake any coroutine still awaiting event.wait() before
                # dropping our reference; clearing without set() would leave
                # it parked until its 1800s timeout.
                event = self._review_event
                if event is not None:
                    event.set()
                self._review_event = None
                self._review_decision = None
                logger.info(
                    "pending review cancelled with the turn: %s", entry.get("review_id")
                )
                return entry
        return None

    async def _chat_with_retry_notices(
        self,
        gen: AsyncGenerator[BackendEvent],
        timeout: float = 120.0,
    ) -> AsyncGenerator[Any]:
        """Drive ``gen`` with the ambient retry-notice sink installed.

        Retries performed deep inside the request (the layered backoff in
        :mod:`encre.backends.retry`) have no stream of their own to announce
        themselves on, so the loop hands them
        :data:`~encre.backends.retry.RETRY_NOTICE_SINK` -- a per-call callback
        that converts each :class:`RetryEvent` into a :class:`RetryObservation` and
        interleaves it into the stream as it happens.

        The sink is scoped to this call: it is reset as soon as the stream
        ends, so a compaction or a background probe issued later in the same
        task can never leak a notice into a turn that is no longer running.
        """
        from encre.backends.retry import CURRENT_ATTEMPT_BUDGET, RequestAttemptBudget

        notices: asyncio.Queue[Any] = asyncio.Queue()
        token = RETRY_NOTICE_SINK.set(lambda ev: notices.put_nowait(_retry_event_to_notice(ev)))
        budget_token = RETRY_BUDGET_SINK.set(self.recovery_engine.budget)
        prev_cab = CURRENT_ATTEMPT_BUDGET.get()
        if prev_cab is None:
            CURRENT_ATTEMPT_BUDGET.set(RequestAttemptBudget(self.recovery_engine.budget))
        try:
            async for item in self._chat_with_timeout(gen, timeout=timeout, notices=notices):
                if isinstance(item, RetryObservation):
                    self._emit_retry(item)
                yield item
        finally:
            # A cancelled turn may close this generator from a different
            # asyncio Context (``async_generator_athrow`` runs in its own
            # task).  ``ContextVar.reset`` rejects a token created in another
            # context; ``.set(prev)`` never raises across Contexts.
            if prev_cab is None:
                CURRENT_ATTEMPT_BUDGET.set(None)
            with contextlib.suppress(ValueError):
                RETRY_NOTICE_SINK.reset(token)
            with contextlib.suppress(ValueError):
                RETRY_BUDGET_SINK.reset(budget_token)

    async def _chat_with_timeout(
        self,
        gen: AsyncGenerator[BackendEvent],
        timeout: float = 120.0,
        notices: asyncio.Queue[Any] | None = None,
    ) -> AsyncGenerator[Any]:
        """Iterate ``gen`` with a per-iteration timeout so a hanging API call
        (wrong key, no network, overloaded provider) surfaces an error instead
        of freezing the UI indefinitely.

        When ``notices`` is given, items pushed onto it are yielded as they
        arrive, concurrently with the backend stream.  This is what makes a
        retry visible *while* it is being waited out: the retry engine sleeps
        inside ``gen``, so nothing would be yielded until the wait was already
        over.  A notice also restarts the timeout window -- a provider that is
        deliberately backing off is not a hung request.
        """
        anext_task: asyncio.Future[Any] | None = None
        notice_task: asyncio.Future[Any] | None = None
        cancel_task: asyncio.Future[Any] | None = None
        timed_out = False
        try:
            while True:
                if self._cancelled():
                    # Mid-stream cancel: stop pumping backend events so a
                    # Stop click takes effect on the next chunk instead of
                    # waiting for the whole response to finish streaming.
                    break
                if anext_task is None:
                    anext_task = asyncio.ensure_future(gen.__anext__())
                waiters: list[asyncio.Future[Any]] = [anext_task]
                if notices is not None:
                    if notice_task is None:
                        notice_task = asyncio.ensure_future(notices.get())
                    waiters.append(notice_task)
                if cancel_task is None:
                    cancel_task = asyncio.ensure_future(self._cancel_event.wait())
                if not cancel_task.done():
                    waiters.append(cancel_task)
                done, _pending = await asyncio.wait(
                    waiters,
                    timeout=timeout,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if not done:
                    timed_out = True
                    break
                if cancel_task in done and self._cancelled():
                    break
                # Notices are drained before the backend event so an
                # announcement can never be reordered behind the output that
                # ends the wait it describes.
                if notice_task is not None and notice_task in done:
                    notice = notice_task.result()
                    notice_task = None
                    yield notice
                if anext_task in done:
                    try:
                        event = anext_task.result()
                    except StopAsyncIteration:
                        return
                    anext_task = None
                    yield event
        except TimeoutError:
            logger.error(
                "backend.chat() timed out after %.0fs -- check API key / network", timeout
            )
            yield BackendError(f"API request timed out after {timeout}s")
        except Exception:
            raise
        finally:
            for pending_task in (anext_task, notice_task, cancel_task):
                if pending_task is not None and not pending_task.done():
                    pending_task.cancel()
        if timed_out:
            logger.error(
                "backend.chat() timed out after %.0fs -- check API key / network", timeout
            )
            yield BackendError(f"API request timed out after {timeout}s")

    # --- Skill bridges ---

    async def _activate_skills(self, prompt: str) -> tuple[str, str]:
        """Activate relevant skills for the prompt via the skill manager.

        Args:
            prompt: The user prompt used to match skill triggers.

        Returns:
            The ``(skill_prompt, sources_block)`` tuple from the manager.
        """
        return await self._skill_mgr.activate_skills(prompt)

    async def _collect_tool_skill(self, tool_name: str) -> None:
        """Collect a tool-referenced skill for ``tool_name`` in the background.

        Args:
            tool_name: The tool whose associated skill should be collected.

        Returns:
            None.
        """
        await self._skill_mgr.collect_tool_skill(tool_name)

    async def _collect_doc_skills(self, args: dict) -> None:
        """Collect documentation skills described by ``args``.

        Args:
            args: Arguments describing which doc skills to collect.

        Returns:
            None.
        """
        await self._skill_mgr.collect_doc_skills(args)

    def _render_active_tool_skills(self) -> str:
        """Render the active tool-skill block for inclusion in the prompt.

        Returns:
            The rendered tool-skill markdown string.
        """
        return self._skill_mgr.render_active_tool_skills()

    def _render_active_doc_skills(self) -> str:
        """Render the active documentation-skill block for the prompt.

        Returns:
            The rendered doc-skill markdown string.
        """
        return self._skill_mgr.render_active_doc_skills()

    def _cache_activated_skill(self, skill_name: str, body: str) -> str:
        """Cache a skill activated through the ``skill`` tool.

        Args:
            skill_name: Canonical skill name that was activated.
            body: The activated guidance body.

        Returns:
            The channel used: ``"tool"``, ``"doc"``, or ``""``.
        """
        return self._skill_mgr.cache_activated_skill(skill_name, body)

    # --- Context building ---
    # Delegates to :class:`ContextBuilder`.

    # Tools whose invocation touches runtime/session state or waits for user
    # input; even a read-only flag on them is not a licence to run mid-stream.
    _STREAMING_PRE_EXECUTE_EXCLUDED = frozenset({"question", "agent", "manage"})

    def _should_pre_execute_streaming(
        self, tool_name: str, args_raw: str | dict[str, Any] | None,
    ) -> bool:
        """Whether a streamed tool call is safe to pre-execute in background.

        Only read-only tools may run while the model is still streaming.  A
        write/shell call pre-executed before the response commits could fire a
        side effect that the failed/retried attempt never records; read-only
        tools are free of that risk and still hide their latency behind the
        rest of the stream.
        """
        if not tool_name or tool_name in self._STREAMING_PRE_EXECUTE_EXCLUDED:
            return False
        try:
            args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
        except (json.JSONDecodeError, TypeError):
            return False
        if not isinstance(args, dict):
            return False
        try:
            tool = self.tool_registry.get(tool_name)
            if tool is None or not self.discovery.is_tool_callable(tool_name):
                return False
            return bool(tool.is_readonly(args))
        except Exception:
            return False

    def _store_streaming_tool_result(
        self,
        client_id: str,
        payload: dict[str, Any],
        *,
        epoch: int,
    ) -> bool:
        """Store one pre-execution result only when its attempt is still live."""
        current = int(getattr(self, "_streaming_tool_epoch", 0))
        if int(epoch) != current:
            logger.debug(
                "dropping stale result for %s (epoch %s != %s)",
                client_id,
                epoch,
                current,
            )
            return False
        self._streaming_tool_results[client_id] = payload
        return True

    def _reset_streaming_tool_state(self, *, cancel: bool = True) -> None:
        """Invalidate all streaming pre-execution tasks and cached results.

        One canonical reset used by: retry/model-fallback discard, turn start,
        Stop, and run teardown.  Bumping the epoch first guarantees a task
        that ignores cancellation cannot publish a late result into the next
        attempt; cancelling the tasks then stops their work as soon as the
        event loop can deliver the cancellation.
        """
        self._streaming_tool_epoch = int(
            getattr(self, "_streaming_tool_epoch", 0)
        ) + 1
        tasks = getattr(self, "_streaming_tool_tasks", None)
        if tasks:
            if cancel:
                for task in list(tasks):
                    if not task.done():
                        task.cancel()
            tasks.clear()
        results = getattr(self, "_streaming_tool_results", None)
        if results is not None:
            results.clear()
        clients = getattr(self, "_streaming_tool_clients", None)
        if clients is not None:
            clients.clear()

    async def _pre_execute_in_background(
        self,
        client_id: str,
        tool_name: str,
        args_raw: str | dict[str, Any],
        *,
        epoch: int | None = None,
    ) -> None:
        """Pre-execute a tool in background during streaming tool execution.

        Called when ``enable_streaming_tool_execution`` is True and a
        ``BackendToolCall`` event arrives.  Only tools with auto-allow
        permission are pre-executed -- ``ask``/``deny`` tools and
        interactive tools (``question``, ``agent``) are handled by the
        normal post-streaming flow.

        Arbitration parity: this fast path runs the same hook chain as the
        post-streaming executor (``pre_tool_exec`` block/rewrite, the bash
        command gate, and ``post_tool_exec`` extra context) and journals
        write tools into the idempotency ledger, so plugin arbitration and
        crash-replay stay effective regardless of which path runs a tool.

        Stores the raw execution result in ``self._streaming_tool_results``
        so the post-streaming execution phase can skip re-execution.
        """
        if epoch is None:
            epoch = int(getattr(self, "_streaming_tool_epoch", 0))
        if int(epoch) != int(getattr(self, "_streaming_tool_epoch", 0)):
            return
        try:
            args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
        except (json.JSONDecodeError, TypeError):
            logger.debug(
                "skipping %s for %s -- arguments not yet valid JSON",
                tool_name,
                client_id,
            )
            # This call is not actually being pre-executed, so it must not be
            # announced as "running" by the tool phase; the normal post-stream
            # path owns its status frames.
            self._streaming_tool_clients.discard(client_id)
            return

        try:
            # Resolve the tool before consulting the permission engine: an
            # unknown or inactive call must fail fast without invoking an AI
            # classifier (which may attempt a network request) for a tool that
            # can never execute.  The normal prepare phase owns its error.
            tool = self.tool_registry.get(tool_name)
            if tool is None:
                logger.warning(
                    "unknown tool %s for %s",
                    tool_name,
                    client_id,
                )
                self._streaming_tool_clients.discard(client_id)
                return
            if not self.discovery.is_tool_callable(tool_name):
                logger.info(
                    "unregistered tool %s for %s; deferring to normal gate",
                    tool_name,
                    client_id,
                )
                self._streaming_tool_clients.discard(client_id)
                return
            try:
                readonly = bool(tool.is_readonly(args))
            except Exception:
                readonly = False
            if not readonly:
                logger.debug(
                    "%s for %s is not read-only; deferring to normal execution",
                    tool_name,
                    client_id,
                )
                self._streaming_tool_clients.discard(client_id)
                return

            from encre.loop.tool_execution import gate_tool_call, normalize_tool_result

            # Same canonical gate as post-stream primary/secondary prepare:
            # permission (interactive=False never prompts; non-allow defers to
            # the post-stream path), pre_tool hook and bash gate.
            p: dict[str, Any] = {
                "id": str(client_id or ""),
                "client_id": str(client_id or ""),
                "name": tool_name,
                "args": args,
                "tool": tool,
                "skip": False,
            }
            _mode = self._mode_mgr.run_mode.wire
            if (
                _mode == "spec"
                and self.spec_engine is not None
                and tool_name in _WRITE_TOOL_NAMES
                and tool_name not in ("bash", "terminal")
            ):
                _md_artifact = tool_name in (
                    "file_write",
                    "write_file",
                    "writeFile",
                    "file_edit",
                ) and str(args.get("file_path", "") or "").lower().endswith(".md")
                if not _md_artifact and not self._mode_mgr.spec_write_allowed(self.spec_engine):
                    self._store_streaming_tool_result(
                        client_id,
                        {
                            "result": (
                                "Blocked: Spec mode is active and the specification has not been "
                                "approved yet. Write tools are disabled. Present the specification "
                                "for user review first."
                            ),
                            "is_error": True,
                            "latency_ms": 0.0,
                            "recovery_history": [],
                            "tool": tool,
                        },
                        epoch=epoch,
                    )
                    return

            gate = await gate_tool_call(
                self, p, t=None, interactive=False, check_retry_guard=False
            )
            if gate.deferred or not (gate.ok or gate.block_result):
                logger.debug(
                    "skipping %s for %s -- deferred to normal gate",
                    tool_name,
                    client_id,
                )
                self._streaming_tool_clients.discard(client_id)
                return
            if gate.block_result:
                self._store_streaming_tool_result(
                    client_id,
                    {
                        "result": gate.error,
                        "is_error": True,
                        "latency_ms": 0.0,
                        "recovery_history": [],
                        "tool": tool,
                    },
                    epoch=epoch,
                )
                return

            # Execution via the exact same _run_capability -> CapabilityGateway
            # pipeline (same call_id/idem_key, ledger, timeout, fence checks).
            args = p["args"]
            _turn_key = f"{getattr(self.session, 'id', '') or ''}|{getattr(self.session, 'active_branch_id', '') or ''}|{self.session.turn_count}"
            execution = await self._run_capability(p, turn_key=_turn_key)
            _outcome = await normalize_tool_result(
                self,
                p,
                execution.state,
                latency_ms=execution.latency_ms,
                apply_budget=False,
                apply_wrap=False,
                apply_fault=False,
            )

            self._store_streaming_tool_result(
                client_id,
                {
                    "result": _outcome.result,
                    "is_error": _outcome.is_error,
                    "latency_ms": _outcome.latency_ms,
                    "recovery_history": _outcome.recovery_history,
                    "tool": tool,
                    "sub_agent_messages": _outcome.messages,
                    "sub_agent_references": _outcome.references,
                },
                epoch=epoch,
            )
        except Exception as exc:
            logger.warning(
                "%s for %s failed: %s",
                tool_name,
                client_id,
                exc,
                exc_info=True,
            )
            self._store_streaming_tool_result(
                client_id,
                {
                    "result": f"Tool pre-execution crashed: {type(exc).__name__}: {exc}",
                    "is_error": True,
                    "latency_ms": 0.0,
                    "recovery_history": [],
                    "tool": self.tool_registry.get(tool_name),
                },
                epoch=epoch,
            )
