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

__doc__ = """Compaction phase: pre-API compression and post-tool compression.

The only automatic compaction entry point is ``_phase_pre_model_compact``:
it runs the unified pipeline (decision -> preventive cleanup) and, when the
decision fires, the model-driven summary.  ``_phase_post_tool_compact``
re-checks after tool rounds with the SAME canonical trigger, because one
user turn can add a lot of context.  ``force_compact`` serves the gateway
``/compact`` command.

All three install results through ``_apply_compaction_result`` so the view
overlay, UI divider, usage refresh and live-message rebuild cannot drift
apart.
"""

import asyncio
import contextlib
import copy
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

from encre.logging_config import get_logger
from encre.loop.phase_api import (
    LoopPhase,
    PhaseContext,
    PhaseResult,
)
from encre.loop.stability import (
    append_to_last_user_message,
    repair_messages,
    should_post_tool_compact,
)
from encre.loop.state import LoopState as LoopRunState
from encre.loop.turn_ctx import TurnContext
from encre.session import compact_notice_anchor, compact_notice_position
from encre.utils.tokens import count_message_tokens, estimate_request_overhead
from encre.utils.types import CompactFailed, CompactNotification, CompactStarting

logger = get_logger(__name__)

# Minimum seconds between background summary precomputes.  The band below the
# compaction trigger can persist for many turns; without the throttle every
# turn would burn a summary call that the next turn's fingerprint immediately
# invalidates.
_PRECOMPUTE_MIN_INTERVAL_SECONDS = 45.0

# Preventive pipeline cleanup (tool-result budget / microcompact) runs below the
# autocompact trigger and is invisible to the user: only threshold-triggered or
# manually requested model compaction is surfaced as a "context compacted"
# notice.


class PreModelCompactPhase(LoopPhase):
    """Turn-scoped phase: pre-API-call compaction (Claude Code style).

    Wraps :meth:`PhaseCompactMixin._phase_pre_model_compact` -- the exact
    code the runner used to call first inside every turn iteration.
    """

    name = "pre_model_compact"

    async def run(self, ctx: PhaseContext) -> PhaseResult:
        await self._stream_through(ctx, self._loop._phase_pre_model_compact(ctx.turn))
        return PhaseResult.continue_()


class PostToolCompactPhase(LoopPhase):
    """Turn-scoped phase: post-tool compression check.

    Wraps :meth:`PhaseCompactMixin._phase_post_tool_compact` -- the exact
    code the runner used to call after tool execution.
    """

    name = "post_tool_compact"

    async def run(self, ctx: PhaseContext) -> PhaseResult:
        await self._stream_through(ctx, self._loop._phase_post_tool_compact(ctx.turn))
        return PhaseResult.continue_()


class PhaseCompactMixin:
    """Context compaction for one ``run()`` invocation."""

    def _refresh_context_usage(
        self,
        t: TurnContext | None,
        messages: list[dict[str, Any]],
    ) -> None:
        """Refresh the cached context-usage breakdown after a context change.

        The prompt phase measures the composition once per run, but the
        message segment keeps changing: tool rounds grow it and compaction
        shrinks it.  Feeding the new message count back into the cached
        breakdown keeps the gauge (and the persisted session metadata) in
        step with what the next request will actually send.
        """
        try:
            from encre.context_compiler import adjust_context_usage_for_messages

            usage = (
                (t.context_usage if t is not None else None)
                or getattr(self, "last_context_usage", None)
                or self.session.metadata.get("context_usage")
            )
            updated = adjust_context_usage_for_messages(
                usage,
                messages,
                getattr(self.config, "model", ""),
            )
            if not updated:
                return
            anchor = getattr(self, "_usage_anchor", None)
            if anchor is not None and anchor.valid:
                total = anchor.calibrate(int(updated.get("total_tokens", 0) or 0))
                updated["total_tokens"] = total
                window = int(updated.get("context_window", 0) or 0)
                updated["free_tokens"] = (window - total) if window > 0 else None
                updated["usage_anchor"] = anchor.to_dict()
            if t is not None:
                t.context_usage = updated
            self.last_context_usage = updated
            self.session.metadata["context_usage"] = updated
        except Exception:
            logger.debug("context usage refresh failed", exc_info=True)

    def _request_overhead(
        self,
        t: TurnContext | None,
        messages: list[dict[str, Any]],
    ) -> int:
        """Fixed per-request tokens not part of the message list.

        The tool schemas always travel outside the message list.  The frozen
        system prompt normally lives *inside* the list as the ``system``
        message, so it is already counted by ``count_message_tokens``; adding
        it again through :func:`estimate_request_overhead` inflated every
        compaction trigger by a whole system prompt.  Only when the list has
        no system message (e.g. a custom prompt that was not persisted) is the
        system prompt counted as extra.
        """
        has_system = any(
            isinstance(m, dict) and m.get("role") == "system" for m in messages
        )
        system_prompt = "" if has_system else (getattr(t, "system_prompt", "") or "")
        return estimate_request_overhead(
            system_prompt, getattr(t, "backend_tools", None),
        )

    def _apply_compaction_result(
        self,
        t: TurnContext | None,
        source: list[dict[str, Any]],
        compacted: list[dict[str, Any]],
        *,
        upto: int,
        notice_id: str,
        anchor_id: str,
        old_tokens: int,
        rebuild_live: bool = False,
        reason: str = "unknown",
    ) -> None:
        """Install a compaction result exactly once, for every caller.

        The pre-model phase, ``/compact`` and the reactive overflow path all
        need the same sequence: overlay the compacted view, flag the turn,
        refresh the user-requirement anchor, persist the UI divider, refresh
        the usage gauge, and (when retrying in place) rebuild the live
        backend message list with its runtime injections.  Duplicating this
        per call site is how the paths drifted apart -- the reactive path
        used to retry with the overflowing messages still in place.
        """
        self.session.apply_compacted_view(
            self.session.active_branch_id,
            compacted,
            upto,
            reason=reason,
            source_count=len(source),
        )
        anchor = getattr(self, "_usage_anchor", None)
        if anchor is not None:
            anchor.reset(reason=reason)
            self.session.metadata.pop("usage_anchor", None)
        # Tell the engine how large the installed view is: automatic
        # compaction refuses to re-run until the context grows past it again
        # (see ``CompactEngine.should_skip_recompaction``).
        new_tokens = count_message_tokens(compacted)
        self.compact_engine.note_compacted_tokens(new_tokens)
        self._compacted_this_turn = True
        self._publish_compaction_event(
            old_tokens=old_tokens,
            new_tokens=new_tokens,
            old_count=len(source),
            new_count=len(compacted),
            reason=reason,
        )
        self._update_user_requirements(compacted)
        self.session.record_ui_notice(
            "compact",
            {
                "old_tokens": old_tokens,
                "new_tokens": new_tokens,
                "old_count": len(source),
                "new_count": len(compacted),
            },
            notice_id=notice_id,
            anchor_id=anchor_id,
        )
        context_msgs = self.session.get_context_messages()
        if t is not None:
            t.context_msgs = context_msgs
            t.est_tokens = count_message_tokens(context_msgs)
        self._refresh_context_usage(t, context_msgs)
        if rebuild_live and t is not None:
            self._rebuild_live_messages(t)

    def _publish_compaction_event(
        self,
        *,
        old_tokens: int,
        new_tokens: int,
        old_count: int,
        new_count: int,
        reason: str,
    ) -> None:
        """Publish the durable compaction boundary to the session ledger."""
        stream = getattr(self, "event_stream", None)
        if stream is None:
            return
        try:
            view = getattr(self.session, "compacted_view", None) or {}
            boundary = view.get("boundary") or {}
            boundary_id = str(
                boundary.get("boundary_id")
                or view.get("boundary_id")
                or getattr(self.session, "active_branch_id", "")
                or ""
            )
            branch_id = str(
                boundary.get("branch_id")
                or view.get("branch_id")
                or getattr(self.session, "active_branch_id", "")
                or ""
            )
            strategy = str(view.get("strategy") or "summary")
            from encre.events.lifecycle import CompactionCompleted

            stream.publish(
                CompactionCompleted(
                    session_id=str(getattr(self.session, "id", "") or ""),
                    branch_id=branch_id,
                    boundary_id=boundary_id,
                    reason=str(reason or "unknown"),
                    strategy=strategy,
                    old_tokens=int(old_tokens or 0),
                    new_tokens=int(new_tokens or 0),
                    old_count=int(old_count or 0),
                    new_count=int(new_count or 0),
                )
            )
        except Exception:
            logger.debug("failed to publish compaction event", exc_info=True)

    def _rebuild_live_messages(self, t: TurnContext) -> None:
        """Rebuild ``t.backend_messages`` after the context view changed.

        ``get_context_messages()`` splices the compacted view with the
        persisted tail, which can start mid tool-group and loses runtime
        injections.  Re-apply the injections, then repair pairing so
        OpenAI/DeepSeek do not reject the next request with HTTP 400.
        """
        t.backend_messages = list(self.session.get_context_messages())
        if getattr(t, "injected_system_entries", None):
            _reinsert_at = 0
            for _i, _m in enumerate(t.backend_messages):
                if _m.get("role") == "system":
                    _reinsert_at = _i + 1
                else:
                    break
            for _offset, _entry in enumerate(t.injected_system_entries):
                t.backend_messages.insert(_reinsert_at + _offset, dict(_entry))
        if getattr(t, "steer_text", ""):
            t.backend_messages.append({"role": "user", "content": t.steer_text})
        if getattr(t, "standing_orders_text", ""):
            append_to_last_user_message(t.backend_messages, t.standing_orders_text)
        t.backend_messages = repair_messages(t.backend_messages)
        t.backend_messages = self.compact_engine.sanitize(t.backend_messages)

    def _cancel_summary_precompute(self) -> None:
        """Cancel an in-flight background summary precompute.

        The authoritative compaction re-runs the summary itself, so letting a
        speculative call run alongside it would only duplicate backend load.
        Cancelling is always safe: nothing consumes the precompute result
        until ``compact()`` performs the fingerprint check.
        """
        task = getattr(self, "_precompute_task", None)
        if task is not None and not task.done():
            task.cancel()
        self._precompute_task = None

    def _schedule_summary_precompute(
        self,
        t: TurnContext,
        context_msgs: list[dict[str, Any]],
        overhead: int,
    ) -> None:
        """Pre-generate the summary while the context is below the trigger.

        Runs only in the precompute band (see
        :meth:`CompactEngine.should_precompute`), at most once per
        ``_PRECOMPUTE_MIN_INTERVAL_SECONDS``, and never for a tool-round
        context that is already at the trigger.  The summary call consumes
        its own stream locally, so the frontend sees no stray "thinking"
        text, and ``compact()`` reuses the result only when the exact
        compact request still hashes identically.

        Args:
            t: The shared turn context (for the system prompt).
            context_msgs: Current context view (snapshotted by deep copy).
            overhead: Fixed per-request overhead used by the trigger math.
        """
        try:
            window = self.backend.context_window_size()
        except Exception:
            return
        if getattr(self.backend, "supports_native_compaction", lambda: False)():
            return
        if not self.compact_engine.should_precompute(
            context_msgs, window,
            getattr(self.config, "max_tokens", 0) or 32_768,
            extra_tokens=overhead,
        ):
            return
        now = time.time()
        if now - getattr(self, "_precompute_last_at", 0.0) < _PRECOMPUTE_MIN_INTERVAL_SECONDS:
            return
        task = getattr(self, "_precompute_task", None)
        if task is not None and not task.done():
            return
        self._precompute_last_at = now
        session_id = self.session.id or ""
        # The loop keeps compressing the persisted branch through views; the
        # snapshot must not observe later in-place edits.
        snapshot = copy.deepcopy(context_msgs)
        self._precompute_task = asyncio.create_task(
            self.compact_engine.precompute_summary(
                snapshot,
                self.backend,
                system_prompt=t.system_prompt or "",
                enable_caching=self.config.enable_prompt_caching,
                session_id=session_id,
            )
        )

        def _report(done: asyncio.Task) -> None:
            if done.cancelled():
                return
            exc = done.exception()
            if exc is not None:
                logger.info("background precompute failed: %s", exc)
                return
            if done.result():
                logger.info(
                    "background precompute ready session=%s",
                    session_id or "-",
                )

        self._precompute_task.add_done_callback(_report)

    async def _run_in_turn_compaction(
        self,
        t: TurnContext,
        messages: list[dict[str, Any]],
        *,
        reason: str,
        old_tokens: int,
        preserve_points: list[str] | None = None,
        rebuild_live: bool = False,
    ) -> AsyncGenerator:
        """Single canonical in-turn model-compaction lifecycle.

        Owns epoch bump, notice identity/anchor, ``COMPACTING`` state entry
        and exit, ``CompactStarting`` -> ``CompactNotification`` /
        ``CompactFailed`` events, and execution through
        ``_compact_and_apply_context``.  Shared by the pre-model and post-tool
        threshold passes so neither duplicates the event/state/apply logic.
        """
        self._compact_epoch += 1
        self._cancel_summary_precompute()
        notice_id, anchor_id = compact_notice_anchor(messages)
        anchor_message_id, anchor_segment_index = compact_notice_position(
            self.session.messages, anchor_id,
        )
        upto = max((m.get("seq_in_branch", -1) for m in messages), default=-1)
        phase = "post_tool_compact" if rebuild_live else "pre_model_compact"
        self._transition_loop(
            LoopRunState.COMPACTING,
            {"phase": phase, "turn": self.session.turn_count},
        )
        try:
            yield CompactStarting(
                notice_id=notice_id,
                anchor_id=anchor_id,
                anchor_message_id=anchor_message_id,
                anchor_segment_index=anchor_segment_index,
            )
            compacted = await self._compact_and_apply_context(
                messages,
                turn_ctx=t,
                system_prompt=t.system_prompt or "",
                enable_caching=self.config.enable_prompt_caching,
                session_id=self.session.id or "",
                upto=upto,
                notice_id=notice_id,
                anchor_id=anchor_id,
                old_tokens=old_tokens,
                reason=reason,
                rebuild_live=rebuild_live,
                preserve_points=preserve_points or None,
            )
            if compacted is not None:
                yield CompactNotification(
                    old_count=len(messages),
                    new_count=len(compacted),
                    old_tokens=old_tokens,
                    new_tokens=count_message_tokens(compacted),
                    notice_id=notice_id,
                    anchor_id=anchor_id,
                    anchor_message_id=anchor_message_id,
                    anchor_segment_index=anchor_segment_index,
                )
            else:
                yield CompactFailed(reason="no compaction applied", notice_id=notice_id)
        except Exception as exc:
            logger.warning("%s failed turn=%d: %s", reason, self.session.turn_count, exc)
            yield CompactFailed(reason=str(exc), notice_id=notice_id)
        finally:
            self._transition_loop(
                LoopRunState.RUNNING,
                {"phase": phase, "turn": self.session.turn_count},
            )

    async def _compact_and_apply_context(
        self,
        messages: list[dict[str, Any]],
        *,
        turn_ctx: Any = None,
        system_prompt: str = "",
        enable_caching: bool = True,
        session_id: str = "",
        upto: int = -1,
        notice_id: str = "",
        anchor_id: str = "",
        old_tokens: int = 0,
        reason: str = "manual",
        rebuild_live: bool = False,
        force: bool = False,
        preserve_points: list[str] | None = None,
    ) -> list[dict[str, Any]] | None:
        """Single canonical model-driven compaction executor.

        Used by manual ``/compact``, the pre-model threshold pass and the
        post-tool threshold pass: deep-copies the context (persisted branch
        history never mutates), optionally appends preserve directives, calls
        the shared ``CompactEngine`` and applies the result through the one
        ``_apply_compaction_result`` path.  Deterministic T-minus reduction
        (tool-result budget / collapse / microcompact) stays in
        ``CompactionPipeline`` and only runs below the model-compaction
        threshold.
        """
        compact_input = copy.deepcopy(messages)
        if preserve_points:
            compact_input = [*compact_input, {
                "role": "user",
                "content": (
                    "[compact-directive] The following points MUST be "
                    "preserved verbatim in the compacted summary:\n- "
                    + "\n- ".join(preserve_points)
                ),
            }]
        compacted = await self.compact_engine.compact(
            compact_input,
            backend=self.backend,
            turn_count=self.session.turn_count,
            system_prompt=system_prompt,
            enable_caching=enable_caching,
            session_id=session_id,
            force=force,
            tools=getattr(turn_ctx, "tools", None),
        )
        if compacted is not None:
            self._apply_compaction_result(
                turn_ctx, messages, compacted,
                upto=upto,
                notice_id=notice_id,
                anchor_id=anchor_id,
                old_tokens=old_tokens,
                rebuild_live=rebuild_live,
                reason=reason,
            )
        return compacted

    async def force_compact(
        self,
        *,
        force: bool = False,
        on_start: Callable[[str, str], Awaitable[None]] | None = None,
    ) -> dict[str, int] | None:
        """Compact the session context outside of a turn (gateway ``/compact``).

        Enters the real ``COMPACTING`` loop state first, then awaits
        ``on_start(notice_id, anchor_id)`` so transports notify the frontend
        only after the backend actually entered compaction.  The previous
        loop state is restored on success, failure and cancellation.

        Runs the same engine as the automatic pre-model phase against the
        current context view.  Returns before/after token and message counts,
        or ``None`` when there is nothing to compact.  Callers must ensure
        the session is idle -- this touches the same view state the in-turn
        phase owns.
        """
        from encre.loop.state import LoopState

        context_msgs = self.session.get_context_messages()
        if not context_msgs:
            return None
        self._cancel_summary_precompute()
        snap_max_seq = max(
            (m.get("seq_in_branch", -1) for m in context_msgs), default=-1,
        )
        notice_id, anchor_id = compact_notice_anchor(context_msgs)
        old_tokens = count_message_tokens(context_msgs)
        state_mgr = getattr(self, "_state_mgr", None)
        machine = getattr(state_mgr, "loop_state", None)
        prev_state = getattr(machine, "state", None)
        entered_compacting = False
        if prev_state is LoopState.IDLE:
            # IDLE -> RUNNING -> COMPACTING is the only legal path into the
            # compacting state; a manual compaction is a short pseudo-run.
            self._transition_loop(LoopState.RUNNING, {"phase": "manual_compact"})
            self._transition_loop(LoopState.COMPACTING, {"phase": "manual_compact"})
            entered_compacting = True
        elif prev_state in (LoopState.RUNNING, LoopState.COMPACTING):
            self._transition_loop(LoopState.COMPACTING, {"phase": "manual_compact"})
            entered_compacting = True
        result: dict[str, int] | None = None
        try:
            if on_start is not None:
                await on_start(notice_id, anchor_id)
            compacted = await self._compact_and_apply_context(
                context_msgs,
                turn_ctx=None,
                system_prompt="",
                enable_caching=self.config.enable_prompt_caching,
                session_id=self.session.id or "",
                upto=snap_max_seq,
                notice_id=notice_id,
                anchor_id=anchor_id,
                old_tokens=old_tokens,
                reason="manual",
                force=force,
            )
            result = None if compacted is None else {
                "old_tokens": old_tokens,
                "new_tokens": count_message_tokens(compacted),
                "old_count": len(context_msgs),
                "new_count": len(compacted),
            }
        finally:
            if entered_compacting and prev_state is not None:
                restore = LoopState.IDLE if prev_state is LoopState.IDLE else LoopState.RUNNING
                self._transition_loop(restore, {"phase": "manual_compact", "done": True})
        return result

    async def _phase_pre_model_compact(
        self, t: TurnContext,
    ) -> AsyncGenerator:
        """Pre-API-call compaction (Claude Code style).

        BEFORE the model sees the messages, check the token budget against
        the model's actual context window and run the unified compression
        pipeline.  Yields ``CompactStarting`` / ``CompactNotification`` when
        a synchronous autocompact runs.

        Args:
            t: The shared turn context.

        Yields:
            ``CompactStarting`` before compression and ``CompactNotification``
            after a successful compaction.
        """
        context_msgs = t.context_msgs
        # This is pure arithmetic -- no fixed turn count.  The compact agent
        # uses the SAME backend as the main loop to produce a structured
        # summary that preserves task intent, key decisions, files, errors,
        # and current state.
        window = self.backend.context_window_size()
        est_tokens = count_message_tokens(context_msgs)
        t.window = window
        t.est_tokens = est_tokens
        # Keep the usage gauge honest across tool rounds: the prompt phase
        # measured once per run, so without this refresh every later turn
        # under-reported the live context size.
        self._refresh_context_usage(t, context_msgs)
        logger.info('turn=%s msgs=%s tokens=%sk/%sk (%.0f%%)', self.session.turn_count, len(context_msgs), est_tokens // 1000, window // 1000, 100 * est_tokens / window if window else 0)

        # ── Unified compression pipeline ───────────────────────────
        # The pipeline decides first and only applies preventive cleanup
        # (image offload → session memory → budget → microcompact) when no
        # compaction is needed.  When it reports needs_compact, the summariser
        # below receives the ORIGINAL context -- never an already-stripped view.
        _notice_id = ""
        try:
            # Include the fixed per-request overhead (tool schemas, and the
            # system prompt only when it is not already a message entry) in
            # the autocompact trigger so it compares the REAL request size
            # against the window without counting anything twice.
            _overhead = self._request_overhead(t, context_msgs)
            # The pipeline may rewrite message dicts in place (e.g.
            # microcompact truncating tool outputs).  Feed it deep copies so
            # the persisted branch history is NEVER touched -- compression is
            # a view-layer operation only.
            pipeline_input = copy.deepcopy(context_msgs)
            # Core-owned evidence markers: with preserve_verify_evidence the
            # verification/plan/budget facts must survive microcompact even
            # on the pipeline path (the async autocompact below receives the
            # same points as a [compact-directive]).
            _pipeline_protected: list[str] = []
            if getattr(self._profile, "preserve_verify_evidence", False):
                with contextlib.suppress(Exception):
                    _pipeline_protected.extend(self._verif_ledger.preservation_notes())
                if self._pdr_active:
                    with contextlib.suppress(Exception):
                        _pctx = self._pdr.get_context()
                        if _pctx:
                            _pipeline_protected.append(str(_pctx))
            pipeline_report = await self._compaction_pipeline.run(
                pipeline_input,
                backend=self.backend,
                config=self.config,
                extra_tokens=_overhead,
                protected_texts=_pipeline_protected or None,
            )
            if pipeline_report.changed:
                # Install the cleaned list as the model-context overlay: the
                # persisted branch history stays append-only and intact.  This
                # preventive cleanup is silent -- it is not model compaction,
                # so it never records a compact notice nor emits a
                # CompactNotification (those belong only to threshold-triggered
                # or manual model compaction).
                upto = max(
                    (m.get("seq_in_branch", -1) for m in context_msgs),
                    default=-1,
                )
                self.session.apply_compacted_view(
                    self.session.active_branch_id,
                    pipeline_report.messages,
                    upto,
                    reason="pipeline",
                    source_count=len(context_msgs),
                )
                self._compacted_this_turn = True
                context_msgs = self.session.get_context_messages()
                t.context_msgs = context_msgs
                est_tokens = count_message_tokens(context_msgs)
                t.est_tokens = est_tokens
                self._refresh_context_usage(t, context_msgs)

            # Log any stages that did work
            for s in pipeline_report.stages:
                if s.did_work:
                    logger.info(
                        "%s turn=%d msgs %d->%d tokens %dk->%dk %s",
                        s.name, self.session.turn_count,
                        s.msgs_before, s.msgs_after,
                        s.tokens_before // 1000, s.tokens_after // 1000,
                        s.detail or "",
                    )

            # ── Synchronous autocompact (was async background) ─────
            # Instead of running the compact as a detached background task
            # while the model continues to generate output (which causes
            # confusing "thinking" text from the user's perspective), we
            # now run compact synchronously: signal the frontend, pause,
            # compact, then resume.  This keeps the model from generating
            # during compression and provides a clear UI indicator.
            #
            # Benefit pre-check: _build_compacted always keeps the system
            # message, the first-user anchor and the last turns verbatim.
            # When nearly all tokens live in that keep-window (few turns
            # or one giant early message), compaction cannot shrink the
            # context meaningfully -- skip it instead of burning a summary
            # LLM call and emitting misleading CompactStarting events.
            #
            # EXCEPT when the context is at/over the window itself: that is
            # exactly the state a model switch to a SMALLER window creates
            # (1M -> 128K with a 200K context).  Skipping there would leave
            # the next request guaranteed to overflow, so the compaction
            # must run (the engine's budget fallback still truncates to
            # fit when the summary path cannot free enough).
            _floor_tokens = 0
            for _m in context_msgs:
                if _m.get("role") == "system":
                    _floor_tokens += count_message_tokens([_m])
            if context_msgs:
                _floor_tokens += count_message_tokens([context_msgs[0]])
                _floor_tokens += count_message_tokens(context_msgs[-8:])
            _headroom = est_tokens - _floor_tokens
            _over_window = window > 0 and est_tokens >= window
            if (
                pipeline_report.needs_compact
                and _headroom < max(4000, int(est_tokens * 0.15))
                and not _over_window
            ):
                logger.info(
                    "skipping turn=%d -- removable headroom %dk "
                    "too small (floor %dk / est %dk); keep-window dominates",
                    self.session.turn_count, max(_headroom, 0) // 1000,
                    _floor_tokens // 1000, est_tokens // 1000,
                )
                pipeline_report.needs_compact = False
            elif pipeline_report.needs_compact and _over_window:
                logger.warning(
                    "turn=%d est %dk >= window %dk -- compacting "
                    "regardless of headroom %dk (window shrank or context "
                    "overflowed)",
                    self.session.turn_count, est_tokens // 1000,
                    window // 1000, max(_headroom, 0) // 1000,
                )

            # Re-compaction guard: the trigger is pure arithmetic, so a view
            # whose keep-window alone stays above it would fire again on every
            # iteration -- each pass re-summarises the same irreducible content
            # and wipes the model's working memory.  Compact only after real
            # growth; a genuine provider overflow still goes through the
            # reactive path with ``force=True``.
            if (
                pipeline_report.needs_compact
                and self.compact_engine.should_skip_recompaction(context_msgs)
            ):
                logger.warning(
                    "skipping turn=%d -- context did not grow since "
                    "the last compaction (est %dk); re-compacting would drop "
                    "the same content again",
                    self.session.turn_count, est_tokens // 1000,
                )
                pipeline_report.needs_compact = False

            if pipeline_report.needs_compact:
                logger.info(
                    "starting turn=%d tokens=%dk window=%dk",
                    self.session.turn_count, est_tokens // 1000, window // 1000,
                )
                # Pre-compact hook runs before entering COMPACTING: a veto
                # must never leave the loop stuck in the compacting state.
                _pre_compact = await self.hook_system.emit_pre_compact(
                    len(context_msgs), est_tokens,
                )
                if isinstance(_pre_compact, dict) and _pre_compact.get("block"):
                    logger.info(
                        "plugin vetoed compaction turn=%d",
                        self.session.turn_count,
                    )
                    t.turn_events += 1
                    return
                _preserve_points: list[str] = []
                if isinstance(_pre_compact, dict):
                    _mi = _pre_compact.get("modified_input")
                    if isinstance(_mi, dict):
                        _cand = _mi.get("preserve_points")
                        if isinstance(_cand, list):
                            _preserve_points = [str(p).strip() for p in _cand if str(p).strip()]
                if getattr(self._profile, "preserve_verify_evidence", False):
                    _core_points: list[str] = []
                    with contextlib.suppress(Exception):
                        _core_points.extend(self._verif_ledger.preservation_notes())
                    if self._pdr_active:
                        with contextlib.suppress(Exception):
                            _ctx = self._pdr.get_context()
                            if _ctx:
                                _core_points.append(
                                    "Active plan state at compaction time:\n" + str(_ctx)
                                )
                    with contextlib.suppress(Exception):
                        _bs = self._budget_state
                        _core_points.append(
                            f"Token budget state: {_bs.used_tokens}/{_bs.max_tokens} used."
                        )
                    _preserve_points = [*_core_points, *_preserve_points]
                async for _compact_event in self._run_in_turn_compaction(
                    t, context_msgs,
                    reason="pre_model",
                    old_tokens=est_tokens,
                    preserve_points=_preserve_points or None,
                ):
                    yield _compact_event
                    if isinstance(_compact_event, CompactNotification):
                        context_msgs = self.session.get_context_messages()
                        est_tokens = _compact_event.new_tokens
                        logger.info(
                            "done turn=%d msgs %d->%d tokens %dk->%dk",
                            self.session.turn_count, len(context_msgs),
                            _compact_event.new_count, est_tokens // 1000,
                            _compact_event.new_tokens // 1000,
                        )
            else:
                # Below the trigger: pre-generate the summary in the
                # background so the eventual compaction only validates and
                # assembles it.  No frontend events are emitted -- the
                # summary call consumes its own stream -- and the cached
                # result is reused only when the compact request still
                # hashes identically.
                self._schedule_summary_precompute(t, context_msgs, _overhead)

        except Exception as _pe:
            logger.warning("failed turn=%d: %s", self.session.turn_count, _pe)
            # Never leave the runtime state stuck in compacting when the
            # pipeline blows up mid-compaction; running -> running is an
            # idempotent no-op when we never entered compacting.
            self._transition_loop(
                LoopRunState.RUNNING,
                {"phase": "pre_model_compact", "recovered": True},
            )
            # If a CompactStarting was already sent, dismiss the indicator;
            # when none was sent this is a harmless no-op on the frontend.
            yield CompactFailed(reason=str(_pe), notice_id=_notice_id)

    async def _phase_post_tool_compact(self, t: TurnContext) -> AsyncGenerator:
        """Post-tool compression check.

        After tool execution, check if the context has grown too large
        and compact before the next iteration.  Mirrors Hermes agent's
        post-response compression in conversation_loop.py.

        Yields ``CompactStarting`` before compression and
        ``CompactNotification`` after a successful compaction so the
        frontend shows the compression indicator instead of appearing to
        stall silently.

        Args:
            t: The shared turn context.

        Yields:
            ``CompactStarting`` / ``CompactNotification`` events.
        """
        _post_tool_msgs = self.session.get_context_messages()
        # Tool rounds grow the context inside one user turn; refresh the
        # gauge before deciding so the reading matches the live request.
        self._refresh_context_usage(t, _post_tool_msgs)
        _post_tool_over = should_post_tool_compact(
            _post_tool_msgs,
            self.backend.context_window_size(),
            self.config.max_tokens,
            extra_tokens=self._request_overhead(t, _post_tool_msgs),
        )
        # Same re-compaction guard as the pre-model phase: one user turn can
        # run many tool rounds, and a compaction whose result is still above
        # the trigger must not re-fire on each of them.
        if _post_tool_over and self.compact_engine.should_skip_recompaction(_post_tool_msgs):
            logger.info(
                "post-tool compression skipped turn=%d -- no growth since "
                "the last compaction (msgs=%d)",
                self.session.turn_count, len(_post_tool_msgs),
            )
            _post_tool_over = False
        if _post_tool_over:
            logger.info(
                "post-tool compression triggered turn=%d msgs=%d",
                self.session.turn_count, len(_post_tool_msgs),
            )
            _pre_tokens = count_message_tokens(_post_tool_msgs)
            async for _compact_event in self._run_in_turn_compaction(
                t, _post_tool_msgs,
                reason="post_tool",
                old_tokens=_pre_tokens,
                rebuild_live=True,
            ):
                yield _compact_event
                if isinstance(_compact_event, CompactNotification):
                    logger.info(
                        "post-tool compact succeeded turn=%d",
                        self.session.turn_count,
                    )
                    if self.memory_system is not None:
                        try:
                            self.memory_system.refresh()
                        except Exception:
                            logger.warning("post-tool memory refresh failed", exc_info=True)
