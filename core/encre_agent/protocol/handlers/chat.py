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

__doc__ = """Chat-domain handlers: interrupting, steering and editing a live turn.

Owned client-message domain: the frames that act on an in-flight or finished
conversation instead of starting one.  :class:`ChatHandlers` is mixed into
:class:`encre_agent.transport.ws.EncreWSHandler` and its methods back the
``ClientCancel`` / ``ClientToolStop`` / ``ClientSteer`` /
``ClientRespondQuestion`` / ``ClientEditMessage`` / ``ClientDeleteMessage``
entries of that handler's ``_DISPATCH`` table.

The control primitives come from the agent loop inside
:class:`encre_agent.server.session_manager.SessionInfo.agent`, which wraps the Rust
core loop.  Three interruption granularities are exposed here:

- ``cancel`` stops the whole turn: it cancels the asyncio task, tells the loop
  to cancel, and force-closes the backend HTTP client so an in-flight model
  request aborts immediately instead of running to its timeout.
- ``tool_stop`` aborts only the running tool: the loop observes the request,
  surfaces a normal error result to the model, and the turn continues with
  that result in context.
- ``steer`` does not interrupt at all: it pushes a mid-turn instruction into
  the loop's steering queue, drained between steps.

Session lookup is uniform across the handlers: resolve the id carried by the
frame, fall back to the connection's current session, ``touch`` it so idle
cleanup keeps it alive, and reconcile its ``SessionState`` -- a cancelled or
stale session must end up ``IDLE`` and release its concurrency slot, otherwise
the slot leaks and eventually no session can run.

Message editing goes deeper than text replacement: it commits a rollback
checkpoint before mutating, restores the files the truncated turns had
touched, and truncates the branch.  See :meth:`ChatHandlers._edit_message` and
:meth:`ChatHandlers._delete_message`.

Public API:

- :class:`ChatHandlers`
"""

import asyncio
import contextlib
from typing import Any

from encre_agent.protocol.handlers.message_ops import MessageOpsMixin
from encre_agent.protocol.render import renderer_session_messages
from encre_agent.server.protocol import (
    ClientCancel,
    ClientDeleteMessage,
    ClientEditMessage,
    ClientRespondQuestion,
    ClientSteer,
    ClientToolStop,
)
from encre_agent.server.session_manager import SessionState
from encre import get_bash_abort_event
from encre.logging_config import get_logger

logger = get_logger(__name__)


class ChatHandlers(MessageOpsMixin):
    """Interrupt, steer, answer and edit the active conversation.

    Mixed into :class:`encre_agent.transport.ws.EncreWSHandler`; carries no state of
    its own and uses the per-connection attributes installed by
    :class:`~encre_agent.protocol.handlers.base.HandlerBase` (``_manager``,
    ``_current_session_id``, ``_info``, ``_adapter_manager``).

    Lifecycle: stateless, constructed once per server along with the composed
    handler and shared across every socket.

    Invariants:

    - Interrupting a running turn must leave
      :class:`encre_agent.server.session_manager.SessionState` at ``IDLE`` and must
      call ``release_slot()``; forgetting either leaves the session reporting
      "running" forever or leaks a concurrency slot.
    - ``_current_session_id`` / ``_info`` are cleared here only when the
      session has disappeared from disk, so the connection never points at a
      ghost session.
    - Editing and deleting a message always records a rollback commit before
      mutating, so the user can undo the edit from the rollback tree.

    Args:
        None.  Inherits ``__init__`` from
        :class:`~encre_agent.protocol.handlers.base.HandlerBase` through the composed
        handler.
    """

    async def _h_respond_question(self, ws: Any, msg: ClientRespondQuestion) -> None:
        """Answer a clarifying question the agent asked mid-turn.

        The loop suspends itself while a question is outstanding and resumes
        only when :meth:`EncreLoop.resolve_question` is called with the user's
        answers, so this handler is the unblocking step: it sends no response
        frame itself, and the next ``ask``/``finish`` event emitted by the loop
        is what the client sees.

        Args:
            ws: The connection that asked; unused beyond the dispatch contract.
            msg: ``ClientRespondQuestion`` carrying the ``answers`` value(s) the
                loop is waiting on -- a single string, or a list with one entry
                per question when the tool asked several at once.

        Returns:
            None.

        Note:
            If the session is not already live it is created on demand, so a
            late-arriving answer is not dropped because the session was cleaned
            up.  Creating a session just to record the answer is safe: the loop
            rejects answers that match no pending question.
        """
        session = (
            self._manager.get_live_session(self._current_session_id)
            if self._current_session_id else None
        )
        if session is None:
            session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        session.agent.loop.resolve_question(msg.answers)

    def _mark_cancel_reported(self, session_id: str) -> None:
        """Record that this stop was already reported to the client.

        The run task reports a cancellation from its own handler; when a
        socket-side cancel handler already sent the ``finish`` frame, that
        later report would be a duplicate and could land after a new run
        started.  The marker is one-shot: the run task consumes it once, so a
        later cancel for the same session sends again.
        """
        reported = getattr(self, "_cancel_reported_sessions", None)
        if reported is None:
            reported = set()
            self._cancel_reported_sessions = reported
        reported.add(session_id)

    async def _pause_mode_for_cancel(self, ws: Any, session: Any) -> None:
        """Hold a stopped session's goal/spec drive state machine.

        The mode stays active (the dock bar persists) but its automatic rounds
        are held until the user starts it again.  This is the session-state
        machine to mode-state-machine edge: a Stop must not leave the mode
        reporting itself as still running.
        """
        loop = getattr(getattr(session, "agent", None), "loop", None)
        pm = getattr(loop, "mode_manager", None)
        es = getattr(getattr(session, "agent", None), "session", None)
        meta = getattr(es, "metadata", None) or {}
        if pm is None or not str(meta.get("slash_command_mode") or "") or pm.mode_paused:
            return
        pm.set_run_state(True)
        # The session state machine is ending; force-stop the mode machine,
        # record that decision in the persisted MSM run state, and freeze its
        # clock.  The record is written only on explicit transitions like this
        # one, so every replay reads the same truth.
        meta["slash_command_mode_paused"] = True
        self._mode_elapsed_sync(meta, True)
        with contextlib.suppress(Exception):
            await self._send_session_mode(ws, session)
        with contextlib.suppress(Exception):
            await self._manager._save_session_async(session)

    async def _cancel_local_session(
        self, ws: Any, session: Any, *, drain_queue: bool = True,
    ) -> None:
        """Cancel one local-manager session's run and kick its queue drain.

        Shared body of every local cancel path, so an explicitly-named session
        and the current-session fallback cannot drift apart.  The queue drain
        is kicked on both branches by default: a cancelled run frees the
        conversation, and its queued prompts must move up whether the run was
        actually stopped or had already gone idle before the cancel arrived.
        A paused drive passes ``drain_queue=False`` and keeps its queue held.

        Cancelling ends the session state machine, so the session's mode
        machine is stopped first: the mode survives, but its drive must not
        outlive the run.

        Args:
            ws: The connection to answer; receives the ``finish`` frame.
            session: The :class:`~encre_agent.server.session_manager.SessionInfo`
                to cancel.
            drain_queue: Whether queued prompts may auto-run once the turn is
                settled.  A paused drive passes ``False`` -- the queue is
                held until the user resumes.
        """
        await self._pause_mode_for_cancel(ws, session)
        self._manager.touch(session.session_id)
        # The owning backlog; gateway-owned sessions queue in the router's
        # backlog rather than the desktop one.
        backlog = self._queue_backlog_for(session.session_id) or self._submit_backlog
        if session.agent_task and not session.agent_task.done():
            logger.info("stopping desktop run session=%s", session.session_id)
            self._manager.set_session_state(session.session_id, SessionState.IDLE)
            # Single cancellation primitive: loop cancel (cascades to child
            # loops, terminal abort events and background sub-agents) + task
            # cancel; teardown below owns the bounded unwind/finalize.
            self._manager._cancel_session_runtime_sync(session)
            # Report the stop BEFORE the teardown settles.  Awaiting the task
            # here would delay this frame while the backend closes and the
            # history finalises; the run task's own cancel handler skips its
            # duplicate report through the one-shot marker.
            self._mark_cancel_reported(session.session_id)
            await self._send(ws, "finish", reason="cancelled", session_id=session.session_id)
            # Teardown continues detached so the socket loop stays free: a
            # stop must never delay the next frame, whether it is another stop,
            # a pause, or the user's next message.
            teardown = asyncio.create_task(
                self._finish_cancelled_session(session, backlog, drain_queue)
            )
            background = getattr(self, "_background_tasks", None)
            if background is not None:
                self._track_task(teardown, background)
            return
        logger.info("session=%s already idle; kicking queue drain", session.session_id)
        # Single settlement primitive: durable execution to IDLE (when a
        # durable record outlived its task) and loop cancel when a loop is
        # still attached; then release the concurrency slot.
        self._manager._cancel_session_runtime_sync(session, settle_execution=True)
        self._manager.release_slot()
        # The session was already IDLE when the cancel arrived (nothing to
        # cancel), but a queued prompt may still be waiting on a run that never
        # started.  Trigger the drain so the queue advances even without a
        # prior live turn.
        if drain_queue:
            with contextlib.suppress(Exception):
                backlog.schedule_drain(session.session_id, grace=0.0)
        await self._send(ws, "finish", reason="cancelled", session_id=session.session_id)

    async def _finish_cancelled_session(
        self, session: Any, backlog: Any, drain_queue: bool,
    ) -> None:
        """Settle a cancelled turn's bookkeeping off the socket loop.

        Delegates cancellation teardown to the session manager's single
        runtime-cancel entry: abort the in-flight model request, cancel the
        loop/task, bounded unwind wait (5 s, with the durable execution
        settled terminal on timeout) and telemetry flush.  The history
        finalize + save is delegated once below to
        ``schedule_cancel_finalization`` (so the cancelled turn is not
        scanned twice).  Afterwards this handler only releases the concurrency
        slot, schedules the history close-out and lets the queue advance when
        the caller allows it.
        """
        try:
            await self._manager._cancel_session_runtime(
                session, timeout=5.0, finalize=False,
            )
        except asyncio.CancelledError:
            return
        except Exception:
            logger.debug(
                "cancelled teardown error session=%s",
                session.session_id, exc_info=True,
            )
        self._manager.release_slot()
        # Delegate the history close-out: the cancelled run's asyncgen finally
        # (orphan tool_use tombstones plus partial stream persist) only runs
        # when the loop's asyncgen finalizer reaches it, which can be deferred
        # indefinitely.  The delegated task closes the history promptly and
        # persists it without touching the session state the cancel path
        # already settled.
        with contextlib.suppress(Exception):
            self._manager.schedule_cancel_finalization(session)
        if drain_queue:
            # The grace window gives the agent task time to unwind so the run
            # handler's wait loop sees a clean start; duplicate
            # schedule_drain calls are no-ops because the drain waiter tracks
            # the pending task.
            with contextlib.suppress(Exception):
                backlog.schedule_drain(session.session_id, grace=0.4)

    async def _h_cancel(self, ws: Any, msg: ClientCancel) -> None:
        """Abort the currently running turn for a session.

        Four entry points are tried in order, because a run can live in several
        places and the client cannot know which one:

        1. A session explicitly named by ``session_id`` that resolves in the
           local :class:`SessionManager` -- the authoritative desktop path.
           The fallbacks below must never intercept it, otherwise the UI flips
           to "stopped" while the desktop turn keeps running server-side and
           queued prompts sit undrained.
        2. A gateway session known to the adapter manager's EventRouter -- the
           path used by IM platform traffic, which is not tracked in the local
           session store at all.
        3. The connection's current local session -- cancelled together with
           the backend HTTP client.

        Args:
            ws: The connection to answer; receives the ``finish`` frame.
            msg: ``ClientCancel``; ``session_id`` is optional and falls back
                to the connection's current session.

        Returns:
            None.  Sends ``finish`` with ``reason="cancelled"`` on every path
            that had something to cancel.

        Note:
            The ``finish`` frame is sent as soon as the cancel is signalled;
            the teardown (backend close, bounded unwind wait, slot release,
            queue drain) continues in a detached task so the socket loop and
            the client are never held up by it.  A running terminal command
            is signalled through its abort event at the same moment.
        """
        # Named local session first: an id resolving in this server's own
        # manager is the authoritative target (entry point 1).
        if msg.session_id:
            named = self._manager.get_live_session(msg.session_id)
            if named is not None:
                await self._cancel_local_session(ws, named)
                return

        # Fallback for adapter/gateway flows, where the session is owned by
        # the gateway EventRouter rather than this server's SessionManager (entry point 2).
        if self._adapter_manager and self._adapter_manager.router:
            sid = msg.session_id or self._current_session_id or ""
            if sid and self._adapter_manager.router.cancel_session(sid):
                await self._send(ws, "finish", reason="cancelled", session_id=sid)
                return

        session = None
        if msg.session_id:
            session = self._manager.get_live_session(msg.session_id)
        if session is None and self._current_session_id:
            session = self._manager.get_live_session(self._current_session_id)
        if session is None:
            # Always answer a Stop: the renderer disabled its Stop button and
            # entered "cancelling". Silent return left that state stuck forever
            # when the session had already been evicted or lived in another
            # process.
            await self._send(
                ws, "finish", reason="cancelled",
                session_id=msg.session_id or self._current_session_id or "",
            )
            return
        await self._cancel_local_session(ws, session)

    async def _h_tool_stop(self, ws: Any, msg: ClientToolStop) -> None:
        """Abort the tool running right now, keeping the turn alive.

        The loop's tool-stop request makes the execution sites cancel the tool
        task and hand the model a normal error result, so the model can react
        ("that command failed, let me try differently") instead of the whole
        turn ending.

        Args:
            ws: The connection to answer.
            msg: ``ClientToolStop``; ``session_id`` is optional and falls back
                to the connection's current session.

        Returns:
            None.  Always sends ``tool_stopped``, even when no session or no
            tool is live, so the client's spinner can reset in every case.

        Note:
            The session is resolved from ``msg.session_id`` first and then from
            the connection's current session, matching the other chat handlers.
        """
        sid = msg.session_id or self._current_session_id or ""
        info = self._manager.get_live_session(sid) if sid else None
        if info is None and self._current_session_id:
            info = self._manager.get_live_session(self._current_session_id)
        if info is not None and info.agent is not None and info.agent.loop is not None:
            loop = info.agent.loop
            # Signals the tool-stop flag and the running terminal command's
            # abort event for the loop and its sub-agent loops.
            loop.request_tool_stop()
        else:
            evt = get_bash_abort_event(sid)
            if evt is not None:
                evt.set()
        await self._send(ws, "tool_stopped", session_id=sid)

    async def _h_steer(self, ws: Any, msg: ClientSteer) -> None:
        """Queue a mid-turn instruction for a running session.

        Steering is the non-interrupting counterpart of cancel: the prompt is
        pushed into the loop's steering queue and picked up between steps, so
        the current work finishes and the extra guidance is injected into the
        next model call.

        Args:
            ws: The connection to answer.
            msg: ``ClientSteer`` with the instruction text in ``prompt``.

        Returns:
            None.  Sends ``steer_queued`` either way; when there is no live
            session the frame carries ``error="no_active_session"`` so the
            client can surface it rather than silently swallowing the input.

        Note:
            A missing session id resolves to a freshly created session instead
            of an error, so a steering request from an unbound connection is
            never dropped -- but without a running loop the queue push is
            skipped and the ``no_active_session`` frame is sent.
        """
        sid = msg.session_id or self._current_session_id or ""
        if sid:
            info = self._manager.get_live_session(sid)
        else:
            info = self._get_or_create_session()
        if info and info.agent and info.agent.loop:
            info.agent.loop._steer_queue.push(msg.prompt or "")
            logger.info("queued instruction for session=%s", info.session_id)
            await self._send(ws, "steer_queued", session_id=info.session_id)
        else:
            await self._send(ws, "steer_queued", session_id=sid, error="no_active_session")

    async def _gate_message_mutation(
        self, ws: Any, session: Any, operation: str,
    ) -> bool:
        """Refuse history mutations while a turn is live, or settle stale state."""
        if self._manager.is_execution_live(session.session_id):
            await self._send(
                ws,
                "error",
                message="Session is running, cannot modify messages",
                code="busy",
                session_id=session.session_id,
                operation=operation,
            )
            return False
        if session.state != SessionState.IDLE:
            # The durable record has settled; clear the advisory state hint so
            # a force-cancel cannot leave edits refused until a restart.
            self._manager.set_session_state(session.session_id, SessionState.IDLE)
        return True

    async def _h_edit_message(self, ws: Any, msg: ClientEditMessage) -> None:
        """Rewrite a user message and truncate everything after it.

        Editing a mid-conversation message is a real branch operation, not a
        string swap: the truncated turns are dropped, the files those turns
        touched are restored from snapshots, and two rollback commits bracket
        the change.  See :meth:`_edit_message`.

        Args:
            ws: The connection to answer.
            msg: ``ClientEditMessage`` with the user-role index (or, preferred,
                the server message id) and replacement text.

        Returns:
            None.  Sends ``messages_updated`` with the surviving messages, the
            new rollback head, and the plan/artifact/reference sidebars.

        Raises:
            Never.  An unknown index or any other failure is reported as an
            ``error`` frame with code ``edit_error``.

        Note:
            Editing is refused while the session is running (``code="busy"``)
            because a live turn keeps appending to the branch being truncated;
            a synthetic refusal is not a user-facing generic failure.
        """
        session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        if not await self._gate_message_mutation(ws, session, "edit_message"):
            return
        try:
            await self._edit_message(
                session, msg.message_index, msg.new_content, msg.message_id)
            sess = session.agent.session
            visible = renderer_session_messages(sess)
            head = session.agent.loop.rollback.head(sess.id) or ""
            await self._send(ws, "messages_updated", messages=visible,
                             session_id=session.session_id, commit_hash=head,
                             plan_items=sess.plan_items,
                             artifacts=sess.artifacts,
                             references=sess.references)
        except ValueError as e:
            logger.warning("edit message rejected: %s", e)
            await self._send_error(ws, "edit_error", str(e), session_id=session.session_id)
        except Exception as e:
            await self._send_internal_error(
                ws,
                e,
                operation="edit_message",
                session_id=session.session_id,
                code="edit_error",
            )

    async def _h_delete_message(self, ws: Any, msg: ClientDeleteMessage) -> None:
        """Delete a user message and everything after it.

        Args:
            ws: The connection to answer.
            msg: ``ClientDeleteMessage`` with the user-role index.

        Returns:
            None.  Sends ``session_deleted`` when the session becomes empty,
            ``messages_updated`` otherwise, or an ``error`` frame with code
            ``busy`` / ``delete_error``.

        Note:
            Deletion is refused while the session is running (``code="busy"``)
            because a live turn keeps appending to the branch being truncated.
            If the last message is removed the session is deleted from disk and
            the connection's session binding is cleared, so the empty
            conversation cannot resurface in the sidebar after a restart.
        """
        session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        if not await self._gate_message_mutation(ws, session, "delete_message"):
            return
        try:
            sess = session.agent.session
            # An execution-error card is an assistant message (errorMessage /
            # errorCode).  Deleting it removes ONLY that broken assistant
            # message -- not the user's prompt or later turns.
            delete_error_only = bool(msg.message_id) and any(
                m.get("id") == msg.message_id
                and m.get("role") == "assistant"
                and (m.get("errorMessage") or m.get("errorCode"))
                for m in sess.messages
            )
            await self._delete_message(
                session, msg.message_index, msg.message_id,
                error_only=delete_error_only,
            )
            visible = renderer_session_messages(sess)
            # Deleting the final message leaves a session with no visible
            # turns (the frozen system prompt remains in sess.messages).  It
            # is removed from disk and the connection is unbound, otherwise it
            # reappears as an empty "ghost" entry in the sidebar.
            if not visible:
                sid = session.session_id
                # Canonical delete entry: stops runtime, closes the loop
                # runtime and purges every store/index off-loop.
                await self._manager.delete_session(sid)
                self._current_session_id = None
                self._info = None
                await self._send(ws, "session_deleted", session_id=sid)
                return
            head = session.agent.loop.rollback.head(sess.id) or ""
            await self._send(ws, "messages_updated", messages=visible,
                             session_id=session.session_id, commit_hash=head,
                             plan_items=sess.plan_items,
                             artifacts=sess.artifacts,
                             references=sess.references)
        except ValueError as e:
            logger.warning("delete message rejected: %s", e)
            await self._send_error(ws, "delete_error", str(e), session_id=session.session_id)
        except Exception as e:
            await self._send_internal_error(
                ws,
                e,
                operation="delete_message",
                session_id=session.session_id,
                code="delete_error",
            )
