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

"""Resume routing for breadcrumb-scoped sub-agent transcripts."""

from types import SimpleNamespace

import encre
from encre_agent.protocol.handlers.base import HandlerBase
from encre_agent.protocol.handlers.run import RunHandlers


class _Manager:
    def __init__(self, known: set[str] | None = None) -> None:
        self.known = known or set()

    def has_session(self, session_id: str) -> bool:
        return session_id in self.known


def _handler(manager: _Manager, *, info=None) -> SimpleNamespace:
    handler = SimpleNamespace(_manager=manager, _info=info)
    handler._load_sub_agent_transcript = HandlerBase._load_sub_agent_transcript.__get__(handler)
    handler._renderer_session_messages = HandlerBase._renderer_session_messages
    return handler


class _FakeSession:
    def __init__(self) -> None:
        self.messages = [
            {"id": "m1", "role": "user", "content": "inspect the module"},
            {"id": "m2", "role": "system", "content": "secret system prompt"},
            {"id": "m3", "role": "assistant", "content": "done"},
        ]

    def get_renderer_messages(self):
        return [dict(m) for m in self.messages]


def test_sub_agent_resume_loads_transcript_from_sub_agents_store(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    sid = "sub-session-1"
    (tmp_path / "sub_agents" / sid).mkdir(parents=True)
    monkeypatch.setattr(encre.EncreSession, "load_from_dir", classmethod(lambda cls, *a, **k: _FakeSession()))

    result = RunHandlers._load_sub_agent_view(_handler(_Manager()), sid)

    assert result is not None
    messages, state = result
    assert state == "idle"
    assert [m.get("role") for m in messages] == ["user", "assistant"]
    assert messages[1].get("content") == "done"


def test_sub_agent_resume_never_hijacks_existing_conversation(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    sid = "conversation-1"
    (tmp_path / "sub_agents" / sid).mkdir(parents=True)

    assert RunHandlers._load_sub_agent_view(_handler(_Manager({sid})), sid) is None


def test_live_background_run_resumes_as_running_without_transcript(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    sid = "bg-running-1"
    record = SimpleNamespace(session_id=sid, handle_id="handle-1", status="running")
    loop = SimpleNamespace(background_sub_agents=lambda: [record])
    info = SimpleNamespace(agent=SimpleNamespace(loop=loop))

    result = RunHandlers._load_sub_agent_view(_handler(_Manager(), info=info), sid)

    assert result == ([], "running")