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

__doc__ = """Agent-event to WebSocket-frame bridge.

This is the producer half of the protocol: where the other modules in this
package all consume client frames, :class:`EventDispatchMixin` consumes agent
events produced by the Encre Agent Core loop and turns each one into a server
frame.  It is composed last into
:class:`encre_agent.transport.ws.EncreWSHandler` because it is not a client-message
domain and therefore has no entry in ``_DISPATCH`` -- it is invoked from the
per-connection event path that the session router drives.

The frame projection itself is deliberately *not* here.  It lives in
:mod:`encre.events.wire` as the single source of truth shared by every
transport: this WebSocket bridge, the headless JSONL transport in
:mod:`encre.headless`, and anything else that renders agent events.
Centralising the projection means the transports cannot drift apart -- a new
event type or a renamed field is added once and appears everywhere.

What remains here is the part that is genuinely transport-specific, i.e. the
side effects a frame has on live server state:

- the permission gate, which must mark the session as awaiting approval
  *before* the request reaches the client, since the user's answer may arrive
  on the very next frame;
- plan-item persistence plus the ``agent_state`` mirror push;
- the canvas ``context_usage`` refresh.

Public API:

- :class:`EventDispatchMixin`
"""

import contextlib
import time
from typing import Any

from encre import SessionSnapshot, project_event, session_snapshot_need
from encre.events.lifecycle import PromptCacheReported
from encre_agent.protocol.render import renderer_session_messages
from encre_agent.server.session_manager import SessionState
from encre import count_conversation_tokens
from encre import PermissionRequest, TextDelta, ThinkingDelta, ToolCallStart, ToolResult
from encre import AssistantBoundary, CompactFailed, CompactNotification, CompactStarting, Finish, ModelSwitch, PlanUpdate, SystemMessage
from encre.utils.types import GoalModeChanged, ReviewData
from encre.logging_config import get_logger

logger = get_logger(__name__)


class EventDispatchMixin:
    """Turns typed agent events into server frames plus their server side effects.

    Mixed into :class:`encre_agent.transport.ws.EncreWSHandler`.  The class holds no
    state; every method works from ``_info`` (the
    :class:`~encre_agent.server.session_manager.SessionInfo` attached to the event)
    and the collaborators installed by
    :class:`~encre_agent.protocol.handlers.base.HandlerBase` (``_manager``,
    ``_session_snapshot``, ``_send``, ``_renderer_session_messages``).

    Lifecycle: stateless, constructed once per server with the composed handler.

    Async safety: each event is processed serially by the single connection task
    that owns the stream, and every ``_send`` inside :meth:`_dispatch_event` is
    awaited.  That ordering is what keeps an ``agent_state`` push from arriving
    before the ``plan_update`` it describes, and it is why the snapshot work is
    done up front rather than in a background task.

    Invariant: an event that projects to ``None`` still runs the side-effect
    checks at the end, so a no-op frame (empty delta, unknown type) never
    suppresses a required usage refresh.

    Args:
        None.  Inherits ``__init__`` from
        :class:`~encre_agent.protocol.handlers.base.HandlerBase` through the composed
        handler.
    """

    def context_usage_payload(
        self,
        info: Any,
        breakdown: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Build the one canonical ``context_usage`` payload for a session.

        Every producer -- live event pushes, ``session_ready`` hydration and
        the model-switch refresh -- goes through this method, so the numbers
        and the frame shape can never drift apart again.

        The message segment is always reconciled against the live context
        (tool rounds grow it, compaction shrinks it); the cached composition
        is reused only for its system/tool/skill attribution.  The context
        window comes from the live backend first, so a model switch
        re-baselines the gauge even though the cached breakdown still holds
        the previous model's window.

        Returns:
            A dict with ``context_tokens``, ``context_window``,
            ``session_id`` and, when available, ``breakdown``; ``None`` when
            the info has no session.
        """
        if info is None:
            return None
        session = info.agent.session if getattr(info, "agent", None) else None
        if session is None:
            return None
        ctx_msgs = session.get_context_messages()
        # System prompt is its own breakdown segment: count non-system messages
        # here so the frozen system message is never added a second time.
        ctx_tokens = count_conversation_tokens(ctx_msgs)
        loop = getattr(info.agent, "loop", None)
        backend = getattr(loop, "backend", None)
        window = 0
        if backend is not None:
            try:
                window = int(backend.context_window_size() or 0)
            except Exception:
                window = 0
        from encre import adjust_context_usage_for_messages

        if breakdown is None:
            cached = getattr(loop, "last_context_usage", None) or session.metadata.get("context_usage")
            if cached:
                breakdown = adjust_context_usage_for_messages(
                    cached,
                    ctx_msgs,
                )
            elif loop is not None:
                recompute = getattr(loop, "current_context_usage", None)
                if callable(recompute):
                    breakdown = recompute()
                    if breakdown:
                        with contextlib.suppress(Exception):
                            session.metadata["context_usage"] = breakdown
            if not breakdown and int(ctx_tokens or 0) > 0:
                # Last-resort composition: the messages are real and counted,
                # even when no cached/recomputed breakdown is available.  Never
                # emit a payload with non-zero context_tokens and no breakdown
                # -- the renderer would show an empty context panel despite the
                # conversation clearly occupying context.
                breakdown = {
                    "context_window": int(window or 0),
                    "system_prompt_tokens": 0,
                    "messages_tokens": int(ctx_tokens),
                    "tools_tokens": {
                        "total": 0,
                        "builtin": 0,
                        "mcp": 0,
                        "plugin": 0,
                        "subagents": 0,
                    },
                    "skills_tokens": 0,
                    "total_tokens": int(ctx_tokens),
                    "free_tokens": (int(window) - int(ctx_tokens)) if window > 0 else None,
                }
        if breakdown is not None:
            # A finish-frame composition was frozen before the final
            # assistant message was persisted; reconcile it with the live
            # context so the post-turn gauge is exact.
            reconciled = adjust_context_usage_for_messages(
                breakdown,
                ctx_msgs,
            )
            if reconciled:
                breakdown = reconciled
            total = breakdown.get("total_tokens")
            if isinstance(total, int | float) and total > 0:
                ctx_tokens = int(total)
            cached_window = breakdown.get("context_window")
            if window <= 0 and isinstance(cached_window, int | float) and int(cached_window) > 0:
                window = int(cached_window)
            if window > 0 and int(breakdown.get("context_window") or 0) != window:
                breakdown = dict(breakdown)
                breakdown["context_window"] = window
                breakdown["free_tokens"] = window - ctx_tokens
            # Persist the reconciled composition so every consumer (and the
            # next rollback / resume hydrate) starts from the same numbers
            # instead of re-adjusting a stale pre-compaction cache forever.
            if loop is not None:
                loop.last_context_usage = dict(breakdown)
            with contextlib.suppress(Exception):
                session.metadata["context_usage"] = dict(breakdown)

        payload: dict[str, Any] = {
            "context_tokens": ctx_tokens,
            "context_window": window,
            "session_id": getattr(info, "session_id", None),
        }
        if breakdown:
            payload["breakdown"] = breakdown
        return payload

    @staticmethod
    def prompt_cache_payload(info: Any) -> dict[str, Any] | None:
        """Return the persisted latest prompt-cache report for session hydration."""
        if info is None:
            return None
        session = info.agent.session if getattr(info, "agent", None) else None
        metadata = getattr(session, "metadata", None)
        cached = metadata.get("prompt_cache") if isinstance(metadata, dict) else None
        return dict(cached) if isinstance(cached, dict) else None

    async def push_context_usage(
        self,
        ws: Any,
        info: Any,
        breakdown: dict[str, Any] | None = None,
    ) -> None:
        """Emit one ``context_usage`` frame for a session."""
        payload = self.context_usage_payload(info, breakdown)
        if payload is None:
            return
        await self._send(ws, "context_usage", **payload)

    async def _dispatch_event(self, ws, _info, event: Any) -> None:
        """Project one agent event into a server frame and apply its side effects.

        The sequence is fixed and matters:

        1. Record the permission gate *before* sending anything.  A
           :class:`PermissionRequest` means the loop is parked on a consent
           decision, so the session state has to flip to ``AWAITING_APPROVAL``
           before the frame leaves -- the user's answer can arrive on the very
           next frame and must find the session in the right state.
        2. Compute the snapshot budget with
           :func:`encre.events.wire.session_snapshot_need` and only then build
           a snapshot.  Snapshotting is comparatively expensive, so only the
           frames that actually carry one pay for it, and only a compacted
           ``finish`` pays for the renderer history.
        3. Project through :func:`encre.events.wire.project_event` and send the
           frame.  Events that project to ``None`` -- an empty delta, an
           unknown type, a malformed spec payload -- send nothing.
        4. Run the server-side mirror of whatever was just sent: plan
           persistence and ``agent_state`` for plan and compact events, a
           ``context_usage`` refresh for system messages, and both for
           ``finish``.

        Args:
            ws: The connection the event is delivered on.
            _info: The session info the event belongs to, or ``None`` when the
                event is not tied to a live session.  Used for the session id,
                the session object and the manager lookups.
            event: A typed event from :mod:`encre.utils.types`.

        Returns:
            None.

        Note:
            Everything is awaited in place.  A fire-and-forget send here would
            let a follow-up ``agent_state`` frame overtake the ``plan_update``
            that describes it, and the desktop plan panel would render stale
            state.

        Raises:
            Nothing escapes: a malformed event simply produces no frame.
        """
        sid = _info.session_id if _info else None
        session = _info.agent.session if _info else None

        # Heartbeat for zombie detection: every dispatched event refreshes the
        # session's event clock, so a RUNNING session whose stream has gone
        # quiet for ZOMBIE_SILENCE_SECONDS is flagged by the manager sweep.
        if sid:
            self._manager.mark_session_event(sid)

        async def _send_agent_state() -> None:
            """Push a fresh agent-state mirror frame for the current loop.

            Reads the loop's internal state manager and mode and emits an
            ``agent_state`` frame so the desktop status strip reflects the run
            the loop is actually in.  Called after plan, compact, and finish
            events, which are the moments the desktop's view of mode and state
            would otherwise go stale.

            Note:
                The state manager is fetched through the public ``state_manager``
                accessor and the mode from ``loop.mode``, both via ``getattr``
                with a ``None`` default.  This closure must not raise when the
                loop is only partly initialised, so every optional lookup is
                guarded and the closure simply returns without sending.
            """
            if _info is None:
                return
            state_mgr = getattr(_info.agent.loop, "state_manager", None)
            if state_mgr is None:
                return
            mode = getattr(_info.agent.loop, "mode", None)
            await self._send(
                ws,
                "agent_state",
                state=state_mgr.snapshot(),
                mode=str(mode.value) if mode is not None else "general",
                session_id=sid,
                session_state=self._manager.get_session_state(sid),
            )

        async def _send_context_usage(breakdown: dict[str, Any] | None = None) -> None:
            """Report how much of the context window the session is occupying.

            Thin wrapper over :meth:`push_context_usage` kept as a closure so
            the call sites stay short.

            Args:
                breakdown: Optional per-request category breakdown overriding
                    the loop-cached one (see :meth:`push_context_usage`).
            """
            await self.push_context_usage(ws, _info, breakdown)

        # Permission gate first, before the request can leave the server: the
        # user's answer may arrive on the very next frame and must find the
        # session already marked as awaiting consent (step 1).
        if isinstance(event, PermissionRequest):
            self._manager.set_session_state(sid, SessionState.AWAITING_APPROVAL)
            if sid:
                self._manager.notify_session_activity(sid, "permission_request")

        # Only the snapshot-bearing frames are worth building a snapshot for,
        # and only a compacted finish needs the comparatively costly renderer
        # history.  Everything else ships without one (step 2).
        need = session_snapshot_need(event)
        snapshot: SessionSnapshot | None = self._session_snapshot(session, renderer=need.renderer_history) if need.required else None

        frame = project_event(event, session_id=sid, snapshot=snapshot)
        if frame is not None:
            await self._send(ws, frame.name, **frame.payload)

        # Server state that mirrors whatever frame was just sent.  Order is
        # significant: the state push follows the frame it describes (step 4).
        if isinstance(event, PlanUpdate):
            await _send_agent_state()
            if session is not None:
                session.plan_items = event.plan_items
                self._manager._schedule_save(_info)
                if sid:
                    self._manager.notify_session_activity(sid, "plan_update")
        elif isinstance(event, (GoalModeChanged, ReviewData)):
            await _send_agent_state()
            if sid:
                reason = "goal_update" if isinstance(event, GoalModeChanged) else "review_data"
                self._manager.notify_session_activity(sid, reason)
        elif isinstance(event, (CompactStarting, CompactFailed)):
            # Mirror the real loop state (compacting / resumed running) so the
            # status strip reflects compaction even when the turn keeps going.
            await _send_agent_state()
        elif isinstance(event, (CompactNotification, ModelSwitch)):
            # A compaction or a model switch both change what the canvas gauge
            # must show: the compaction rewrote the context, and a switch
            # (manual or pool cycling) may have changed the context WINDOW
            # itself.  Refresh the mirror and the gauge together; a switch
            # also refreshes the model list so the toolbar selector follows it.
            await _send_agent_state()
            await _send_context_usage()
            if isinstance(event, ModelSwitch) and _info is not None:
                try:
                    await self._send_models_updated(ws, _info)
                except Exception:
                    logger.debug("models_updated push failed", exc_info=True)
        elif isinstance(event, SystemMessage):
            await _send_context_usage()
        elif isinstance(event, PromptCacheReported):
            if session is not None:
                session.metadata["prompt_cache"] = event.to_payload()
                if _info is not None:
                    self._manager._schedule_save(_info)
        elif isinstance(event, (TextDelta, ThinkingDelta)):
            # The prompt phase has just frozen this request's composition on the
            # first delta.  Keep the gauge live while a long answer streams:
            # push on the first delta of a turn and then at most once per second
            # (counting the whole context on every token would be wasteful).
            loop = getattr(getattr(_info, "agent", None), "loop", None)
            turn = getattr(session, "turn_count", None)
            now = time.monotonic()
            if loop is not None and (
                getattr(loop, "_ctx_usage_push_turn", None) != turn or now - float(getattr(loop, "_ctx_usage_push_ts", 0.0) or 0.0) >= 1.0
            ):
                loop._ctx_usage_push_turn = turn
                loop._ctx_usage_push_ts = now
                await _send_context_usage()
        elif isinstance(event, ToolCallStart):
            # Mid-turn refresh: the prompt phase already froze this turn's
            # composition into the loop cache, so the first tool call is the
            # earliest moment the gauge can show the current request's real
            # figures instead of waiting for the turn to finish.
            loop = getattr(getattr(_info, "agent", None), "loop", None)
            if loop is not None:
                loop._ctx_usage_push_turn = getattr(session, "turn_count", None)
            await _send_context_usage()
        elif isinstance(event, ToolResult | AssistantBoundary):
            # Every completed tool round adds (usually large) messages to the
            # context, and a boundary closes one.  Pushing after each keeps
            # the gauge live during a long multi-step run instead of freezing
            # at the turn-start figure until Finish (the old behaviour made
            # the panel look like it only worked after pausing).
            await _send_context_usage()
        elif isinstance(event, Finish):
            await _send_agent_state()
            await _send_context_usage(getattr(event, "context_usage", None))
            # Re-arm the per-turn first-delta push for the next run.  Doing it
            # here (rather than relying on the turn counter advancing) keeps
            # resumed/continued runs from skipping their opening frame.
            loop = getattr(getattr(_info, "agent", None), "loop", None)
            if loop is not None:
                loop._ctx_usage_push_turn = None

    @staticmethod
    def _session_snapshot(session: Any, *, renderer: bool) -> SessionSnapshot | None:
        """Collect the session extras that a snapshot-bearing frame carries.

        Builds the small bundle of session fields the projection needs beyond
        the event payload itself: the rendered history (only when a frame
        actually embeds it), the tail message, and the plan/artifact/reference
        sidebars.  Keeping this a staticmethod means the projection code in
        :mod:`encre.events.wire` stays the only thing that decides what a frame
        contains, while the transport decides which fields were worth
        gathering.

        Args:
            session: The live session, or ``None`` when the event is not tied
                to a session.  ``None`` short-circuits to ``None`` so callers
                do not have to branch.
            renderer: Whether the (O(n)) renderer history is actually needed.
                ``False`` ships an empty list instead of rendering the whole
                branch and then discarding it, which is what keeps ordinary
                ``plan_update`` and ``compact`` frames cheap.

        Returns:
            The :class:`encre.events.wire.SessionSnapshot`, or ``None`` when
            there is no session.

        Note:
            ``tail_message`` is the last message of the branch, not the full
            history.  Snapshot frames that need a single message -- the one
            the event refers to -- do not have to fetch the rest.
        """
        if session is None:
            return None
        messages = session.messages
        return SessionSnapshot(
            renderer_messages=(renderer_session_messages(session) if renderer else []),
            tail_message=messages[-1] if messages else None,
            plan_items=session.plan_items,
            artifacts=session.artifacts,
            references=session.references,
        )
