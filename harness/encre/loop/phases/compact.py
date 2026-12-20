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

"""Compaction phase: pre-API compression and post-tool compression.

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
from collections.abc import AsyncGenerator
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
from encre.session import compact_notice_anchor
from encre.utils.tokens import count_message_tokens, estimate_request_overhead
from encre.utils.types import CompactFailed, CompactNotification, CompactStarting

logger = get_logger(__name__)

# Minimum seconds between background summary precomputes.  The band below the
# compaction trigger can persist for many turns; without the throttle every
# turn would burn a summary call that the next turn's fingerprint immediately
# invalidates.
_PRECOMPUTE_MIN_INTERVAL_SECONDS = 45.0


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
        message_tokens: int | None = None,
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
                message_tokens=message_tokens,
            )
            if not updated:
                return
            if t is not None:
                t.context_usage = updated
            self.last_context_usage = updated
            self.session.metadata["context_usage"] = updated
        except Exception:
            logger.debug("[compact] context usage refresh failed", exc_info=True)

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
        # Tell the engine how large the installed view is: automatic
        # compaction refuses to re-run until the context grows past it again
        # (see ``CompactEngine.should_skip_recompaction``).
        self.compact_engine.note_compacted_tokens(count_message_tokens(compacted))
        self._compacted_this_turn = True
        self._update_user_requirements(compacted)
        self.session.record_ui_notice(
            "compact",
            {
                "old_tokens": old_tokens,
                "new_tokens": count_message_tokens(compacted),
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
        if getattr(t, "checkpoint_text", ""):
            t.backend_messages.append({"role": "user", "content": t.checkpoint_text})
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
                logger.info("[compact] background precompute failed: %s", exc)
                return
            if done.result():
                logger.info(
                    "[compact] background precompute ready session=%s",
                    session_id or "-",
                )

        self._precompute_task.add_done_callback(_report)

    async def force_compact(self) -> dict[str, int] | None:
        """Compact the session context outside of a turn (gateway ``/compact``).

        Runs the same engine as the automatic pre-model phase against the
        current context view.  Returns before/after token and message counts,
        or ``None`` when there is nothing to compact.  Callers must ensure
        the session is idle -- this touches the same view state the in-turn
        phase owns.
        """
        context_msgs = self.session.get_context_messages()
        if not context_msgs:
            return None
        self._cancel_summary_precompute()
        snap_max_seq = max(
            (m.get("seq_in_branch", -1) for m in context_msgs), default=-1,
        )
        compacted = await self.compact_engine.compact(
            copy.deepcopy(context_msgs), backend=self.backend,
            turn_count=self.session.turn_count,
            system_prompt="",
            enable_caching=self.config.enable_prompt_caching,
            session_id=self.session.id or "",
        )
        if compacted is None:
            return None
        old_tokens = count_message_tokens(context_msgs)
        notice_id, anchor_id = compact_notice_anchor(context_msgs)
        self._apply_compaction_result(
            None, context_msgs, compacted,
            upto=snap_max_seq,
            notice_id=notice_id,
            anchor_id=anchor_id,
            old_tokens=old_tokens,
            reason="manual",
        )
        return {
            "old_tokens": old_tokens,
            "new_tokens": count_message_tokens(compacted),
            "old_count": len(context_msgs),
            "new_count": len(compacted),
        }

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
        self._refresh_context_usage(t, context_msgs, message_tokens=est_tokens)
        logger.info(
            "[run] turn={turn} msgs={msgs} tokens={est_k}dk/{window_k}dk ({pct:.0f}%)",
            turn=self.session.turn_count, msgs=len(context_msgs),
            est_k=est_tokens // 1000, window_k=window // 1000,
            pct=100 * est_tokens / window if window else 0,
        )

        # ── Unified compression pipeline ───────────────────────────
        # The pipeline decides first and only applies preventive cleanup
        # (budget → collapse → microcompact) when no compaction is needed.
        # When it reports needs_compact, the summariser below receives the
        # ORIGINAL context -- never an already-stripped view.
        _notice_id = ""
        try:
            # Include the fixed per-request overhead (system prompt + tool
            # schemas) in the autocompact trigger so it compares the REAL
            # request size against the window, not just the message list.
            _overhead = estimate_request_overhead(
                t.system_prompt, getattr(t, "backend_tools", None),
            )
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
                # Install the compressed list as the model-context overlay:
                # the persisted branch history stays append-only and intact.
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
                self._refresh_context_usage(t, context_msgs, message_tokens=est_tokens)

            # Log any stages that did work
            for s in pipeline_report.stages:
                if s.did_work:
                    logger.info(
                        "[pipeline] %s turn=%d msgs %d->%d tokens %dk->%dk %s",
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
                    "[compact] skipping turn=%d -- removable headroom %dk "
                    "too small (floor %dk / est %dk); keep-window dominates",
                    self.session.turn_count, max(_headroom, 0) // 1000,
                    _floor_tokens // 1000, est_tokens // 1000,
                )
                pipeline_report.needs_compact = False
            elif pipeline_report.needs_compact and _over_window:
                logger.warning(
                    "[compact] turn=%d est %dk >= window %dk -- compacting "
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
                    "[compact] skipping turn=%d -- context did not grow since "
                    "the last compaction (est %dk); re-compacting would drop "
                    "the same content again",
                    self.session.turn_count, est_tokens // 1000,
                )
                pipeline_report.needs_compact = False

            if pipeline_report.needs_compact:
                self._compact_epoch += 1
                # The authoritative pass generates its own summary; a
                # speculative precompute would just duplicate backend load.
                self._cancel_summary_precompute()
                logger.info(
                    "[compact] starting turn=%d tokens=%dk window=%dk",
                    self.session.turn_count, est_tokens // 1000, window // 1000,
                )
                # Enter the compacting runtime state for the duration of the
                # synchronous autocompact; back to running once it settles.
                self._transition_loop(
                    LoopRunState.COMPACTING,
                    {"phase": "pre_model_compact", "turn": self.session.turn_count},
                )

                # Notice identity + anchor: shared by the live
                # CompactStarting indicator and the persisted session
                # notice recorded on success, so the frontend flips the
                # SAME timeline line from "compressing" to "compacted".
                _notice_id, _anchor_id = compact_notice_anchor(context_msgs)
                # Record the highest seq_in_branch at snapshot time
                # so we can detect messages added while compact ran.
                snap_max_seq = max(
                    (m.get("seq_in_branch", -1) for m in context_msgs),
                    default=-1,
                )
                # Signal frontend that compression is starting
                yield CompactStarting(notice_id=_notice_id, anchor_id=_anchor_id)
                # Complementary compression engineering: the pre_compact
                # hook lets plugins contribute ``preserve_points`` inside
                # ``modified_input`` -- must-keep facts the built-in engine
                # MUST digest into its summary.  The points JOIN the built-in
                # pipeline as a directive message; the built-in engine still
                # owns the strategy.  Neither side replaces the other, and a
                # plugin that blocks the compaction still wins outright.
                _pre_compact = await self.hook_system.emit_pre_compact(
                    len(context_msgs), est_tokens,
                )
                if isinstance(_pre_compact, dict) and _pre_compact.get("block"):
                    logger.info(
                        "[compact] plugin vetoed compaction turn=%d",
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
                # Core-owned evidence preservation: when the profile demands
                # it, the loop contributes its own preserve points BEFORE the
                # plugin ones -- verification evidence, the active plan state
                # and the budget state are facts the post-compaction verify
                # gates still need, and no plugin should be required to
                # report them.  Plugin points are appended (increment), never
                # replaced.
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
                if _preserve_points:
                    context_msgs = [*context_msgs, {
                        "role": "user",
                        "content": (
                            "[compact-directive] The following points MUST be "
                            "preserved verbatim in the compacted summary:\n- "
                            + "\n- ".join(_preserve_points)
                        ),
                    }]
                # Deep-copy the input: the compact engine may rewrite message
                # dicts while building the summary -- the persisted history
                # must stay untouched.
                compacted = await self.compact_engine.compact(
                    copy.deepcopy(context_msgs), backend=self.backend,
                    turn_count=self.session.turn_count,
                    system_prompt=t.system_prompt or "",
                    enable_caching=self.config.enable_prompt_caching,
                    session_id=self.session.id or "",
                )
                if compacted is not None:
                    new_tokens = count_message_tokens(compacted)
                    self._apply_compaction_result(
                        t, context_msgs, compacted,
                        upto=snap_max_seq,
                        notice_id=_notice_id,
                        anchor_id=_anchor_id,
                        old_tokens=est_tokens,
                        reason="pre_model",
                    )
                    yield CompactNotification(
                        old_count=len(context_msgs),
                        new_count=len(compacted),
                        old_tokens=est_tokens,
                        new_tokens=new_tokens,
                        notice_id=_notice_id,
                        anchor_id=_anchor_id,
                    )
                    context_msgs = self.session.get_context_messages()
                    est_tokens = new_tokens
                    logger.info(
                        "[compact] done turn=%d msgs %d->%d tokens %dk->%dk",
                        self.session.turn_count, len(context_msgs),
                        len(compacted), est_tokens // 1000, new_tokens // 1000,
                    )
                else:
                    logger.info("[compact] returned None -- no compaction applied")
                    # Dismiss the "compressing" indicator: nothing changed.
                    yield CompactFailed(reason="no compaction applied", notice_id=_notice_id)
                # Compaction settled (success or no-op): resume running.
                self._transition_loop(
                    LoopRunState.RUNNING,
                    {"phase": "pre_model_compact", "turn": self.session.turn_count},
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
            logger.warning("[pipeline] failed turn=%d: %s", self.session.turn_count, _pe)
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
            extra_tokens=estimate_request_overhead(
                t.system_prompt, getattr(t, "backend_tools", None),
            ),
        )
        # Same re-compaction guard as the pre-model phase: one user turn can
        # run many tool rounds, and a compaction whose result is still above
        # the trigger must not re-fire on each of them.
        if _post_tool_over and self.compact_engine.should_skip_recompaction(_post_tool_msgs):
            logger.info(
                "[run] post-tool compression skipped turn=%d -- no growth since "
                "the last compaction (msgs=%d)",
                self.session.turn_count, len(_post_tool_msgs),
            )
            _post_tool_over = False
        if _post_tool_over:
            logger.info(
                "[run] post-tool compression triggered turn=%d msgs=%d",
                self.session.turn_count, len(_post_tool_msgs),
            )
            try:
                # Authoritative synchronous pass: bump the epoch so any
                # in-flight background compaction discards its result.
                self._compact_epoch += 1
                self._cancel_summary_precompute()
                _pre_tokens = count_message_tokens(_post_tool_msgs)
                # Notice identity + anchor shared by the live indicator and
                # the persisted notice (same line, two states).
                _notice_id, _anchor_id = compact_notice_anchor(_post_tool_msgs)
                # Enter compacting for the duration of the post-tool
                # compression; back to running once it settles.
                self._transition_loop(
                    LoopRunState.COMPACTING,
                    {"phase": "post_tool_compact", "turn": self.session.turn_count},
                )
                # Signal the frontend before compressing.
                yield CompactStarting(notice_id=_notice_id, anchor_id=_anchor_id)
                _post_compacted = await self.compact_engine.compact(
                    copy.deepcopy(_post_tool_msgs), backend=self.backend,
                    turn_count=self.session.turn_count,
                    system_prompt=t.system_prompt or "",
                    enable_caching=self.config.enable_prompt_caching,
                    session_id=self.session.id or "",
                )
                if _post_compacted is not None:
                    _upto = max(
                        (m.get("seq_in_branch", -1) for m in _post_tool_msgs),
                        default=-1,
                    )
                    self._apply_compaction_result(
                        t, _post_tool_msgs, _post_compacted,
                        upto=_upto,
                        notice_id=_notice_id,
                        anchor_id=_anchor_id,
                        old_tokens=_pre_tokens,
                        rebuild_live=True,
                        reason="post_tool",
                    )
                    yield CompactNotification(
                        old_count=len(_post_tool_msgs),
                        new_count=len(_post_compacted),
                        old_tokens=_pre_tokens,
                        new_tokens=count_message_tokens(_post_compacted),
                        notice_id=_notice_id,
                        anchor_id=_anchor_id,
                    )
                    logger.info(
                        "[run] post-tool compact succeeded turn=%d",
                        self.session.turn_count,
                    )
                    # Refresh memory so next turn sees any new memories written this turn
                    if self.memory_system is not None:
                        try:
                            self.memory_system.refresh()
                        except Exception:
                            logger.warning("[run] post-tool memory refresh failed", exc_info=True)
                else:
                    # Compaction was a no-op: dismiss the indicator.
                    yield CompactFailed(reason="no compaction applied", notice_id=_notice_id)
                # Compaction settled (success or no-op): resume running.
                self._transition_loop(
                    LoopRunState.RUNNING,
                    {"phase": "post_tool_compact", "turn": self.session.turn_count},
                )
            except Exception as _ptc_err:
                logger.warning("[run] post-tool compact failed: %s", _ptc_err)
                # Never leave the runtime state stuck in compacting.
                self._transition_loop(
                    LoopRunState.RUNNING,
                    {"phase": "post_tool_compact", "recovered": True},
                )
                yield CompactFailed(reason=str(_ptc_err), notice_id=_notice_id)
