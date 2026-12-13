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

"""Chat-domain handlers: interrupting, steering and editing a live turn.

Owned client-message domain: the frames that act on an in-flight or finished
conversation instead of starting one.  :class:`ChatHandlers` is mixed into
:class:`encre.transport.ws.EncreWSHandler` and its methods back the
``ClientCancel`` / ``ClientToolStop`` / ``ClientSteer`` /
``ClientRespondQuestion`` / ``ClientEditMessage`` / ``ClientDeleteMessage``
entries of that handler's ``_DISPATCH`` table.

The control primitives come from the agent loop inside
:class:`encre.server.session_manager.SessionInfo.agent`, which wraps the Rust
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
import logging
import time
from typing import Any

from encre.server.protocol import (
    ClientCancel,
    ClientDeleteMessage,
    ClientEditMessage,
    ClientRespondQuestion,
    ClientSteer,
    ClientToolStop,
)
from encre.server.session_manager import SessionState
from encre import get_bash_abort_event

logger = logging.getLogger("encre.transport.ws")


class ChatHandlers:
    """Interrupt, steer, answer and edit the active conversation.

    Mixed into :class:`encre.transport.ws.EncreWSHandler`; carries no state of
    its own and uses the per-connection attributes installed by
    :class:`~encre.protocol.handlers.base.HandlerBase` (``_manager``,
    ``_current_session_id``, ``_info``, ``_adapter_manager``).

    Lifecycle: stateless, constructed once per server along with the composed
    handler and shared across every socket.

    Invariants:

    - Interrupting a running turn must leave
      :class:`encre.server.session_manager.SessionState` at ``IDLE`` and must
      call ``release_slot()``; forgetting either leaves the session reporting
      "running" forever or leaks a concurrency slot.
    - ``_current_session_id`` / ``_info`` are cleared here only when the
      session has disappeared from disk, so the connection never points at a
      ghost session.
    - Editing and deleting a message always records a rollback commit before
      mutating, so the user can undo the edit from the rollback tree.

    Args:
        None.  Inherits ``__init__`` from
        :class:`~encre.protocol.handlers.base.HandlerBase` through the composed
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
            self._manager.get_session(self._current_session_id)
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

    def _session_bash_abort_event(self, session: Any) -> asyncio.Event | None:
        """Return the abort event for *session*'s running bash command.

        The terminal tool registers the event under the loop's internal session
        UUID, not under the id SessionManager handed out, so the lookup tries
        the loop's session id first and falls back to the manager-visible id.
        """
        loop = getattr(getattr(session, "agent", None), "loop", None)
        if loop is None:
            return None
        inner_sid = getattr(getattr(loop, "session", None), "id", "") or ""
        return (
            get_bash_abort_event(inner_sid)
            or get_bash_abort_event(getattr(session, "session_id", ""))
        )

    async def _pause_mode_for_cancel(self, ws: Any, session: Any) -> None:
        """Hold a stopped session's goal/spec drive state machine.

        The mode stays active (the dock bar persists) but its automatic rounds
        are held until the user starts it again.  This is the session-state
        machine to mode-state-machine edge: a Stop must not leave the mode
        reporting itself as still running.
        """
        loop = getattr(getattr(session, "agent", None), "loop", None)
        pm = getattr(loop, "_mode_mgr", None)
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
            session: The :class:`~encre.server.session_manager.SessionInfo`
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
            logger.info("[cancel] stopping desktop run session=%s", session.session_id)
            self._manager.set_session_state(session.session_id, SessionState.IDLE)
            session.agent.loop.cancel()
            session.agent_task.cancel()
            # A running terminal command lives outside the agent task (it only
            # watches its own abort event), so it must be signalled explicitly
            # or the shell survives the cancelled turn.
            evt = self._session_bash_abort_event(session)
            if evt is not None:
                evt.set()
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
                background.add(teardown)
                teardown.add_done_callback(background.discard)
            return
        logger.info("[cancel] session=%s already idle; kicking queue drain", session.session_id)
        self._manager.set_session_state(session.session_id, SessionState.IDLE)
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

        Closes the backend (aborting any in-flight model request), waits a
        bounded time for the run to unwind, releases the slot, schedules the
        history close-out and lets the queue advance only when the caller
        allows it.
        """
        with contextlib.suppress(Exception):
            await session.agent.loop.backend.aclose()
        try:
            await asyncio.wait_for(asyncio.shield(session.agent_task), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning(
                "[cancel] agent task still unwinding after 5s session=%s",
                session.session_id,
            )
        except asyncio.CancelledError:
            return
        except Exception:
            logger.debug(
                "[cancel] agent task unwind error session=%s",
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
            named = self._manager.get_session(msg.session_id)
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
            session = self._manager.get_session(msg.session_id)
        if session is None and self._current_session_id:
            session = self._manager.get_session(self._current_session_id)
        if session is None:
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
        info = self._manager.get_session(sid) if sid else None
        if info is None and self._current_session_id:
            info = self._manager.get_session(self._current_session_id)
        if info is not None and info.agent is not None and info.agent.loop is not None:
            loop = info.agent.loop
            loop.request_tool_stop()
            # The bash tool is a long-lived subprocess outside the loop's
            # control, so it needs its own abort event too.
            evt = self._session_bash_abort_event(info)
            if evt is not None:
                evt.set()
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
            info = self._manager.get_session(sid)
        else:
            info = self._get_or_create_session()
        if info and info.agent and info.agent.loop:
            info.agent.loop._steer_queue.push(msg.prompt or "")
            logger.info("[steer] queued instruction for session=%s", info.session_id)
            await self._send(ws, "steer_queued", session_id=info.session_id)
        else:
            await self._send(ws, "steer_queued", session_id=sid, error="no_active_session")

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
            Unlike :meth:`_h_delete_message` this handler does not gate on
            ``SessionState.IDLE``; editing a session while a turn is running is
            left to fail naturally rather than being refused up front.
        """
        session = self._get_or_create_session()
        self._manager.touch(session.session_id)
        try:
            await self._edit_message(
                session, msg.message_index, msg.new_content, msg.message_id)
            msgs = [m for m in session.agent.session.messages if m.get("role") != "system"]
            head = session.agent.loop.rollback.head(session.agent.session.id) or ""
            await self._send(ws, "messages_updated", messages=msgs,
                             session_id=session.session_id, commit_hash=head,
                             plan_items=session.agent.session.plan_items,
                             artifacts=session.agent.session.artifacts,
                             references=session.agent.session.references)
        except Exception as e:
            logger.error(f"Edit message failed: {e}")
            await self._send(ws, "error", message=str(e), code="edit_error",
                             session_id=session.session_id)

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
        if session.state != SessionState.IDLE:
            # Same reconciliation as the run handler: a force-cancel can leave
            # the flag set with the agent task already dead; without this the
            # session refuses edits and deletes until a restart.
            task_alive = session.agent_task is not None and not session.agent_task.done()
            if task_alive:
                await self._send(ws, "error", message="Session is running, cannot delete messages", code="busy",
                                 session_id=session.session_id)
                return
            self._manager.set_session_state(session.session_id, SessionState.IDLE)
        try:
            await self._delete_message(session, msg.message_index, msg.message_id)
            # Deleting the final message leaves a session with no turns.  It is
            # removed from disk and the connection is unbound, otherwise it
            # reappears as an empty "ghost" entry in the sidebar.
            if not session.agent.session.messages:
                sid = session.session_id
                self._manager.delete_session_from_disk(sid)
                self._current_session_id = None
                self._info = None
                await self._send(ws, "session_deleted", session_id=sid)
                return
            msgs = [m for m in session.agent.session.messages if m.get("role") != "system"]
            head = session.agent.loop.rollback.head(session.agent.session.id) or ""
            await self._send(ws, "messages_updated", messages=msgs,
                             session_id=session.session_id, commit_hash=head,
                             plan_items=session.agent.session.plan_items,
                             artifacts=session.agent.session.artifacts,
                             references=session.agent.session.references)
        except Exception as e:
            logger.error(f"Delete message failed: {e}")
            await self._send(ws, "error", message=str(e), code="delete_error",
                             session_id=session.session_id)

    @staticmethod
    def _resolve_user_target(sess: Any, index: int, message_id: str) -> int:
        """Resolve a renderer-visible user-message locator to a raw position.

        ``message_id`` wins: server message ids are stable across compaction,
        sibling branches and synthetic plumbing.  Without it, ``index`` is
        resolved against the RENDERER projection (the exact list the frontend
        numbers its ``data-user-idx`` on), never the raw stored list -- the
        raw list also holds sibling branches' user copies and compaction
        blocks, so counting it directly drifted the resolved target one turn
        above the message the user clicked.

        Args:
            sess: The agent session exposing ``messages`` and the renderer
                projection used by the desktop timeline.
            index: The user-visible ordinal of the target (fallback).
            message_id: The server message id of the target (preferred).

        Returns:
            The position of the target inside ``sess.messages``, or ``-1``
            when no message matches either locator.
        """
        msgs = list(sess.messages)
        if message_id:
            for i, m in enumerate(msgs):
                mid = m.get("id", "")
                if mid == message_id or mid.endswith(":M:" + message_id):
                    return i
        from encre.protocol.render import renderer_session_messages
        target_id = ""
        user_idx = -1
        for m in renderer_session_messages(sess):
            role = m.get("role", "")
            # The projection splices UI notices in under their own roles and
            # strips synthetic plumbing, so everything left with role "user"
            # is exactly what the frontend counts as a real user turn.
            if role != "user":
                continue
            user_idx += 1
            if user_idx == index:
                target_id = m.get("id", "")
                break
        if not target_id:
            return -1
        for i, m in enumerate(msgs):
            mid = m.get("id", "")
            if mid == target_id or mid.endswith(":M:" + target_id):
                return i
        return -1

    async def _edit_message(self, session: Any, index: int, new_content: str, message_id: str = "") -> None:
        """Rewrite one user message and discard every turn after it.

        This is a branch-level operation.  The target is resolved by
        ``message_id`` when present, otherwise ``index`` is matched against
        the renderer projection (0 is the first user message), which mirrors
        the frontend's ``data-user-idx``.

        Steps, in order:

        1. Commit the pre-edit state as a rollback checkpoint, so the edit can
           be undone from the rollback tree.
        2. Restore the file snapshots for paths touched only by the turns that
           are being thrown away.  Files that the surviving messages still
           touch are left exactly as they are -- restoring those would revert
           work the user chose to keep.
        3. Rewrite the message content, truncate ``messages`` to keep it and
           everything before it, and fix up ``turn_count`` and ``updated_at``.
        4. Rebuild the session's runtime caches, then commit the post-edit
           state as a second checkpoint.
        5. Persist asynchronously, unless this is a scratch ``temp_chat``.

        Args:
            session: The :class:`~encre.server.session_manager.SessionInfo` to
                edit.
            index: The user-visible ordinal of the message to rewrite.
            new_content: The replacement text.
            message_id: The server message id of the message to rewrite
                (preferred over ``index``).

        Returns:
            None.

        Raises:
            ValueError: When no user message at that index/id exists.

        Note:
            ``turn_count`` is clamped to at least 1 so an edit of the first
            message does not leave the session reporting zero turns.
        """
        sess = session.agent.session
        msgs = list(sess.messages)
        i = self._resolve_user_target(sess, index, message_id)
        if i < 0:
            raise ValueError(f"Message index {index} not found")
        target = msgs[i]
        from encre import extract_file_paths_from_messages
        session.agent.loop.rollback.commit(
            sess, f"before_edit_msg_{index}")
        # Only paths exclusively owned by the truncated turns are restored.
        # A file that an earlier surviving turn also wrote keeps its current
        # on-disk content.
        removed_files = extract_file_paths_from_messages(msgs[i + 1:], sess)
        kept_files = extract_file_paths_from_messages(msgs[:i + 1], sess)
        files_to_restore = removed_files - kept_files
        restored = sess.restore_file_snapshots_for_paths(files_to_restore)
        if restored:
            logger.info("[edit_msg] restored %d file(s) from snapshots", restored)
        target["content"] = new_content
        sess.messages = msgs[:i + 1]
        sess.turn_count = max(1, index + 1)
        # The redone turn's own summary still holds the pre-edit prompt text;
        # prune it together with everything after it.
        sess.prune_derived_state(sess.turn_count, inclusive=True)
        # Manage-tool lifecycle operations performed after the edit point
        # (plugin installs/uninstalls) are undone as part of the rollback so
        # the conversation and the runtime agree.
        #
        # The boundary is the number of surviving assistant turns: that is the
        # numbering those records and the memory nodes are tagged in (one
        # increment per loop iteration, not per user message).  Using the user
        # ordinal above instead leaves a multi-iteration turn's installs and
        # memories behind.
        kept_turns = sum(
            1 for kept in msgs[:i + 1] if kept.get("role") == "assistant"
        )
        sess.revert_manage_ops_after_turn(kept_turns)
        # Memory judged out of the edited turn and later ones must stop being
        # recalled; the turn is about to be redone.
        sess.purge_memory_after_turn(
            kept_turns,
            created_after=(target.get("created_at", 0) / 1000.0) or None,
        )
        # The compaction overlay was built from the pre-rewrite history; a
        # message rewrite invalidates it (same rule as rollback_to and checkout).
        sess.compacted_view = None
        ws_loop = getattr(session, "agent", None)
        ws_loop = getattr(ws_loop, "loop", None) if ws_loop is not None else None
        if ws_loop is not None and hasattr(ws_loop, "clear_transient_state"):
            ws_loop.clear_transient_state()
        sess.updated_at = time.time()
        sess.rebuild_runtime_caches()
        session.agent.loop.rollback.commit(
            sess, f"edit_msg_{index}")
        if not sess.metadata.get("temp_chat"):
            await self._manager._save_session_async(session)

    async def _delete_message(self, session: Any, index: int, message_id: str = "") -> None:
        """Drop one user message together with every turn after it.

        Same structure as :meth:`_edit_message` except the target message is
        removed too.

        Target resolution: ``message_id`` (the server message id) takes
        priority -- ids are stable across compaction and synthetic-message
        injection.  Without it, ``index`` is resolved as a renderer-visible
        user ordinal: compact markers count as user turns (the frontend
        renders them inside the user timeline) and synthetic loop plumbing
        (``is_synthetic`` user messages) does not.  Counting raw user roles
        here instead desynchronises the two sides after compaction and deletes
        the wrong turn, leaving the rolled-back message alive server-side so
        the next send shows it twice.

        Steps:

        1. Commit a rollback checkpoint of the pre-delete state.
        2. Restore file snapshots for paths touched only by the deleted turns.
        3. Truncate ``messages`` before the target, fix up ``turn_count`` and
           ``updated_at``, and rebuild the runtime caches.
        4. Commit the post-delete state, then persist asynchronously unless
           this is a scratch ``temp_chat``.

        Args:
            session: The :class:`~encre.server.session_manager.SessionInfo` to
                mutate.
            index: The user-visible ordinal of the message to remove (fallback).
            message_id: The server message id of the message to remove (preferred).

        Returns:
            None.

        Raises:
            ValueError: When no user message at that index/id exists.

        Note:
            ``turn_count`` is clamped to at least 1.  Deletion of the last user
            message is allowed here; the caller is responsible for removing the
            now-empty session.
        """
        sess = session.agent.session
        msgs = list(sess.messages)
        target_i = self._resolve_user_target(sess, index, message_id)
        if target_i < 0:
            raise ValueError(f"Message index {index} not found")
        target = msgs[target_i]
        from encre import extract_file_paths_from_messages
        session.agent.loop.rollback.commit(
            sess, f"before_delete_msg_{index}")
        # Restore only file snapshots from the deleted turns; leave files
        # touched by kept messages alone.
        removed_files = extract_file_paths_from_messages(msgs[target_i:], sess)
        kept_files = extract_file_paths_from_messages(msgs[:target_i], sess)
        files_to_restore = removed_files - kept_files
        restored = sess.restore_file_snapshots_for_paths(files_to_restore)
        if restored:
            logger.info("[delete_msg] restored %d file(s) from snapshots", restored)
        sess.messages = msgs[:target_i]
        sess.turn_count = max(1, index)
        # Summaries of the deleted turns would keep feeding the removed
        # prompts back to the model; drop them all.
        sess.prune_derived_state(sess.turn_count, inclusive=False)
        # Manage-tool lifecycle operations performed after the delete point
        # (plugin installs/uninstalls) are undone as part of the rollback.
        # Boundary = surviving assistant turns, the numbering those records and
        # the memory nodes carry (see ``_edit_message``).
        kept_turns = sum(
            1 for kept in msgs[:target_i] if kept.get("role") == "assistant"
        )
        sess.revert_manage_ops_after_turn(kept_turns)
        # Memory judged out of the deleted turns must no longer be recalled.
        sess.purge_memory_after_turn(
            kept_turns,
            created_after=(target.get("created_at", 0) / 1000.0) or None,
        )
        # The compaction overlay was built from the pre-rewrite history; a
        # message deletion invalidates it (same rule as rollback_to and checkout).
        sess.compacted_view = None
        ws_loop = getattr(session, "agent", None)
        ws_loop = getattr(ws_loop, "loop", None) if ws_loop is not None else None
        if ws_loop is not None and hasattr(ws_loop, "clear_transient_state"):
            ws_loop.clear_transient_state()
        sess.updated_at = time.time()
        sess.rebuild_runtime_caches()
        session.agent.loop.rollback.commit(
            sess, f"delete_msg_{index}")
        if not sess.metadata.get("temp_chat"):
            await self._manager._save_session_async(session)
