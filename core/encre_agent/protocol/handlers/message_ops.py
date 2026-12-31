#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Branch-level message operations shared by protocol chat handlers.

Editing or deleting a user turn is not a string swap: it commits rollback
checkpoints, restores snapshots for files touched only by the removed turns,
reverts manage-tool lifecycle operations and memory judged after the cut,
invalidates the compaction overlay, rebuilds runtime caches and persists.
Error-card deletion is the narrower assistant-only variant.

:class:`MessageOpsMixin` is mixed into
:class:`~encre_agent.protocol.handlers.chat.ChatHandlers` (and therefore into
:class:`encre_agent.transport.ws.EncreWSHandler`).
"""

import time
from typing import Any

from encre_agent.protocol.render import renderer_session_messages
from encre.logging_config import get_logger

logger = get_logger(__name__)


class MessageOpsMixin:
    """Session-history mutation primitives for chat handlers."""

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
            # An explicit id that no longer resolves must fail closed; falling
            # back to the ordinal could edit/delete a different turn (data
            # loss when the frontend sends a stale error-card id).
            return -1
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

    @staticmethod
    def _restore_exclusive_file_snapshots(
        sess: Any, removed_msgs: list[dict[str, Any]], kept_msgs: list[dict[str, Any]], tag: str,
    ) -> None:
        """Restore snapshots for paths owned only by removed turns."""
        from encre import extract_file_paths_from_messages
        removed_files = extract_file_paths_from_messages(removed_msgs, sess)
        kept_files = extract_file_paths_from_messages(kept_msgs, sess)
        restored = sess.restore_file_snapshots_for_paths(removed_files - kept_files)
        if restored:
            logger.info('%s restored %d file(s) from snapshots', tag, restored)

    @staticmethod
    def _invalidate_runtime_after_history_cut(session: Any, sess: Any) -> None:
        """Drop overlays/transient state that no longer matches the branch."""
        sess.compacted_view = None
        ws_loop = getattr(session, "agent", None)
        ws_loop = getattr(ws_loop, "loop", None) if ws_loop is not None else None
        if ws_loop is not None and hasattr(ws_loop, "clear_transient_state"):
            ws_loop.clear_transient_state()

    async def _commit_history_mutation(
        self,
        session: Any,
        sess: Any,
        *,
        kept_msgs: list[dict[str, Any]],
        target: dict[str, Any],
        prune_inclusive: bool,
        commit_label: str,
    ) -> None:
        """Finish a branch truncation: derived state, caches, checkpoint, save."""
        kept_turns = sum(
            1 for kept in kept_msgs if kept.get("role") == "assistant"
        )
        # Same canonical accounting as session rollback: turn_count is the
        # number of surviving assistant turns (at least 1 so a first-message
        # edit never reports zero turns).
        sess.turn_count = max(1, kept_turns)
        sess.prune_derived_state(sess.turn_count, inclusive=prune_inclusive)
        sess.revert_manage_ops_after_turn(kept_turns)
        sess.purge_memory_after_turn(
            kept_turns,
            created_after=(target.get("created_at", 0) / 1000.0) or None,
        )
        self._invalidate_runtime_after_history_cut(session, sess)
        sess.updated_at = time.time()
        sess.rebuild_runtime_caches()
        session.agent.loop.rollback.commit(sess, commit_label)
        sess.allow_history_shrink()
        await self._manager._save_session_async(session)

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
        5. Persist asynchronously.

        Args:
            session: The :class:`~encre_agent.server.session_manager.SessionInfo` to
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
        session.agent.loop.rollback.commit(
            sess, f"before_edit_msg_{index}")
        # Only paths exclusively owned by the truncated turns are restored.
        # A file that an earlier surviving turn also wrote keeps its current
        # on-disk content.
        self._restore_exclusive_file_snapshots(sess, msgs[i + 1:], msgs[:i + 1], "edit_msg")
        target["content"] = new_content
        sess.messages = msgs[:i + 1]
        # The redone turn's own summary still holds the pre-edit prompt text;
        # prune it together with everything after it.  Manage-tool lifecycle
        # operations and memory judged after the cut are reverted using the
        # surviving assistant-turn count -- the numbering those records use.
        await self._commit_history_mutation(
            session,
            sess,
            kept_msgs=msgs[:i + 1],
            target=target,
            prune_inclusive=True,
            commit_label=f"edit_msg_{index}",
        )

    async def _delete_message(
        self, session: Any, index: int, message_id: str = "",
        *, error_only: bool = False,
    ) -> None:
        """Drop one user message (and its tail) or one error assistant message.

        Same structure as :meth:`_edit_message` except the target message is
        removed too.  With ``error_only=True`` (used by the error-card delete
        action) only the targeted assistant message carrying ``errorMessage``/
        ``errorCode`` is removed; the user's prompt and all other turns stay.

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
        4. Commit the post-delete state, then persist asynchronously.

        Args:
            session: The :class:`~encre_agent.server.session_manager.SessionInfo` to
                mutate.
            index: The user-visible ordinal of the message to remove (fallback).
            message_id: The server message id of the message to remove (preferred).
            error_only: When True, remove only the targeted assistant error
                message instead of truncating the conversation from a user
                message onward.

        Returns:
            None.

        Raises:
            ValueError: When no user message at that index/id exists, or the
                target is not a removable execution-error assistant message.

        Note:
            ``turn_count`` is clamped to at least 1.  Deletion of the last user
            message is allowed here; the caller is responsible for removing the
            now-empty session.
        """
        sess = session.agent.session
        msgs = list(sess.messages)
        if error_only:
            target_i = next(
                (
                    i for i, m in enumerate(msgs)
                    if message_id and m.get("id") == message_id
                ),
                -1,
            )
            if target_i < 0:
                raise ValueError(f"Error message {message_id!r} not found")
            target = msgs[target_i]
            if (
                target.get("role") != "assistant"
                or not (target.get("errorMessage") or target.get("errorCode"))
            ):
                raise ValueError("Target is not an execution error message")
        else:
            target_i = self._resolve_user_target(sess, index, message_id)
            if target_i < 0:
                raise ValueError(f"Message index {index} not found")
            target = msgs[target_i]
        session.agent.loop.rollback.commit(
            sess, f"before_delete_msg_{index}")
        if error_only:
            # Error cards are assistant-only: their own failure never wrote
            # files, snapshots, summaries or plugin lifecycle records, so just
            # drop the message and refresh the derived runtime caches.
            sess.messages = msgs[:target_i] + msgs[target_i + 1:]
            sess.turn_count = max(
                1, sum(1 for m in sess.messages if m.get("role") == "assistant")
            )
            self._invalidate_runtime_after_history_cut(session, sess)
            sess.updated_at = time.time()
            sess.rebuild_runtime_caches()
            session.agent.loop.rollback.commit(
                sess, f"delete_msg_{index}")
            sess.allow_history_shrink()
            await self._manager._save_session_async(session)
            return
        # Restore only file snapshots from the deleted turns; leave files
        # touched by kept messages alone.
        self._restore_exclusive_file_snapshots(sess, msgs[target_i:], msgs[:target_i], "delete_msg")
        sess.messages = msgs[:target_i]
        # Summaries of the deleted turns would keep feeding the removed
        # prompts back to the model; drop them all.  Manage-tool lifecycle
        # operations and memory judged after the cut are reverted using the
        # surviving assistant-turn count.
        await self._commit_history_mutation(
            session,
            sess,
            kept_msgs=msgs[:target_i],
            target=target,
            prune_inclusive=False,
            commit_label=f"delete_msg_{index}",
        )
