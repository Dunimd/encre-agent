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

"""Deleting execution-error assistant messages and emptied sessions."""

import asyncio
from types import SimpleNamespace

from encre.config import EncreConfig
from encre.session import EncreSession
from encre_agent.protocol.handlers.chat import ChatHandlers
from encre_agent.server.session_manager import SessionState


class _Rollback:
    def __init__(self) -> None:
        self.labels: list[str] = []

    def commit(self, _sess: object, label: str) -> None:
        self.labels.append(label)

    def head(self, _sid: str) -> str:
        return "head"


class _Loop:
    def __init__(self) -> None:
        self.rollback = _Rollback()

    def clear_transient_state(self) -> None:
        pass


class _Manager:
    def __init__(self) -> None:
        self.deleted: list[str] = []
        self.saved: list[object] = []

    def is_execution_live(self, _sid: str) -> bool:
        return False

    def touch(self, _sid: str) -> None:
        pass

    def set_session_state(self, _sid: str, _state: object) -> None:
        pass

    async def delete_session(self, sid: str) -> None:
        self.deleted.append(sid)

    async def _save_session_async(self, session: object) -> None:
        self.saved.append(session)


class _Handlers:
    def __init__(self, session: object, manager: _Manager) -> None:
        self._manager = manager
        self._session = session
        self._current_session_id = None
        self._info = None
        self.frames: list[tuple[str, dict]] = []

    def _get_or_create_session(self) -> object:
        return self._session

    async def _send(self, _ws: object, kind: str, **kwargs: object) -> None:
        self.frames.append((kind, kwargs))

    async def _send_error(self, _ws: object, code: str, message: str, **kwargs: object) -> None:
        self.frames.append(("error", {"code": code, "message": message, **kwargs}))

    async def _delete_message(self, *args, **kwargs):
        return await ChatHandlers._delete_message(self, *args, **kwargs)

    async def _edit_message(self, *args, **kwargs):
        return await ChatHandlers._edit_message(self, *args, **kwargs)

    _gate_message_mutation = ChatHandlers._gate_message_mutation
    _invalidate_runtime_after_history_cut = staticmethod(
        ChatHandlers._invalidate_runtime_after_history_cut
    )
    _restore_exclusive_file_snapshots = staticmethod(
        ChatHandlers._restore_exclusive_file_snapshots
    )
    _commit_history_mutation = ChatHandlers._commit_history_mutation

    async def _h_edit_message(self, *args, **kwargs):
        return await ChatHandlers._h_edit_message(self, *args, **kwargs)

    @staticmethod
    def _resolve_user_target(*args, **kwargs):
        return ChatHandlers._resolve_user_target(*args, **kwargs)


def _make_session() -> tuple[EncreSession, SimpleNamespace]:
    sess = EncreSession(EncreConfig())
    sess.id = "s1"
    sess.add_message("system", "frozen system prompt")
    sess.add_message("user", "first")
    sess.add_message(
        "assistant", "[Backend API Error]\nHTTP 400",
        errorMessage="HTTP 400", errorCode="execution_error",
    )
    sess.add_message("user", "继续")
    sess.add_message(
        "assistant", "[Backend API Error]\nHTTP 400",
        errorMessage="HTTP 400", errorCode="execution_error",
    )
    agent = SimpleNamespace(session=sess, loop=_Loop())
    info = SimpleNamespace(agent=agent, session_id="s1", state=SessionState.IDLE)
    return sess, info


def test_delete_error_assistant_message_only_removes_that_card() -> None:
    sess, info = _make_session()
    handler = _Handlers(info, _Manager())
    target_id = sess.messages[4]["id"]

    asyncio.run(ChatHandlers._h_delete_message(
        handler, object(),
        SimpleNamespace(message_index=0, message_id=target_id),
    ))

    assert [(m["role"], (m.get("content") or "")[:7]) for m in sess.messages] == [
        ("system", "frozen "),
        ("user", "first"),
        ("assistant", "[Backen"),
        ("user", "继续"),
    ]
    assert handler.frames[-1][0] == "messages_updated"
    sent_ids = [m.get("id") for m in handler.frames[-1][1]["messages"]]
    assert target_id not in sent_ids
    assert len(sent_ids) == 3  # system message is not part of the projection


def test_deleting_last_user_turn_with_system_prompt_deletes_session() -> None:
    sess = EncreSession(EncreConfig())
    sess.id = "s2"
    sess.add_message("system", "frozen system prompt")
    sess.add_message("user", "only question")
    sess.add_message(
        "assistant", "[Backend API Error]\nHTTP 400",
        errorMessage="HTTP 400", errorCode="execution_error",
    )
    agent = SimpleNamespace(session=sess, loop=_Loop())
    info = SimpleNamespace(agent=agent, session_id="s2", state=SessionState.IDLE)
    manager = _Manager()
    handler = _Handlers(info, manager)

    asyncio.run(ChatHandlers._h_delete_message(
        handler, object(),
        SimpleNamespace(message_index=0, message_id=sess.messages[1]["id"]),
    ))

    assert manager.deleted == ["s2"]
    assert handler.frames[-1][0] == "session_deleted"
    assert sess.messages == [sess.messages[0]]


def test_stale_message_id_fails_closed_instead_of_deleting_by_index() -> None:
    sess, info = _make_session()
    before = list(sess.messages)
    handler = _Handlers(info, _Manager())

    asyncio.run(ChatHandlers._h_delete_message(
        handler, object(),
        SimpleNamespace(message_index=0, message_id="missing-id"),
    ))

    assert sess.messages == before
    assert handler.frames[-1][0] == "error"
    assert handler.frames[-1][1]["code"] == "delete_error"


def test_edit_message_is_refused_while_session_is_live() -> None:
    class _LiveManager(_Manager):
        def is_execution_live(self, _sid: str) -> bool:
            return True

    sess, info = _make_session()
    before = [dict(m) for m in sess.messages]
    handler = _Handlers(info, _LiveManager())

    asyncio.run(ChatHandlers._h_edit_message(
        handler, object(),
        SimpleNamespace(message_index=0, message_id="", new_content="changed"),
    ))

    assert sess.messages == before
    assert handler.frames[-1][0] == "error"
    assert handler.frames[-1][1]["code"] == "busy"
    assert handler.frames[-1][1]["operation"] == "edit_message"


def test_edit_message_recounts_surviving_assistant_turns() -> None:
    sess = EncreSession(EncreConfig())
    sess.id = "s3"
    sess.add_message("system", "frozen")
    sess.add_message("user", "q1")
    sess.add_message("assistant", "a1")
    sess.add_message("assistant", "a1-continued")
    sess.add_message("assistant", "a1-finished")
    sess.add_message("user", "q2")
    sess.add_message("assistant", "a2")
    agent = SimpleNamespace(session=sess, loop=_Loop())
    info = SimpleNamespace(agent=agent, session_id="s3", state=SessionState.IDLE)
    handler = _Handlers(info, _Manager())
    target_id = sess.messages[5]["id"]

    asyncio.run(ChatHandlers._h_edit_message(
        handler, object(),
        SimpleNamespace(message_index=1, message_id=target_id, new_content="q2-edited"),
    ))

    assert handler.frames[-1][0] == "messages_updated"
    assert sess.turn_count == 3
    assert sess.messages[-1]["content"] == "q2-edited"
