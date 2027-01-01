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

"""Gateway approval routing: connector callbacks resolve the live agent loop.

There is one approval source of truth: the live session loop's pending
permission prompt.  `resolve_gateway_approval` / `has_blocking_approval` map an
opaque IM session key through the active runner's routing store to that loop,
and the connector-common bridge used by platform adapters delegates to them.
"""

from types import SimpleNamespace

import pytest

from encre_agent.gateway.delivery import (
    clear_active_gateway_runner,
    set_active_gateway_runner,
)
from encre_agent.gateway.platforms.connector_common import (
    has_pending_exec_approval,
    resolve_exec_approval_choice,
)
from encre_agent.gateway.session import SessionSource, SessionStore, build_session_key
from encre_agent.host_tools.approval import has_blocking_approval, resolve_gateway_approval


class _FakeLoop:
    """Minimal live loop exposing the pending-permission contract."""

    def __init__(self, pending: bool = True) -> None:
        self.permission_pending = pending
        self.calls: list[tuple[bool, bool]] = []

    def resolve_permission(self, decision: bool, remember: bool = False) -> None:
        self.calls.append((decision, remember))


@pytest.fixture()
def routed_runner(tmp_path):
    """Install an active runner with one routed conversation backed by a live loop."""
    loop = _FakeLoop()
    store = SessionStore(tmp_path / "routing.db")
    source = SessionSource(platform="telegram", chat_id="chat-1", chat_type="dm", user_id="u1")
    key = build_session_key(source)
    store.put(source, "sid-1")
    live = SimpleNamespace(agent=SimpleNamespace(loop=loop))
    manager = SimpleNamespace(
        get_live_session=lambda sid: live if sid == "sid-1" else None,
    )
    runner = SimpleNamespace(
        session_store=store,
        router=SimpleNamespace(session_manager=manager),
    )
    set_active_gateway_runner(runner)
    try:
        yield SimpleNamespace(runner=runner, store=store, source=source, key=key, loop=loop)
    finally:
        clear_active_gateway_runner(runner)
        store.close()


def test_session_store_get_by_key_returns_routed_session(routed_runner):
    assert routed_runner.store.get_by_key(routed_runner.key) == "sid-1"
    assert routed_runner.store.get_by_key("agent:main:telegram:dm:missing") is None
    assert routed_runner.store.get_by_key("") is None


def test_resolve_gateway_approval_routes_choices_to_live_loop(routed_runner):
    loop = routed_runner.loop
    assert resolve_gateway_approval(routed_runner.key, "once") is True
    assert resolve_gateway_approval(routed_runner.key, "session") is True
    assert resolve_gateway_approval(routed_runner.key, "always") is True
    assert resolve_gateway_approval(routed_runner.key, "deny") is True
    assert resolve_gateway_approval(routed_runner.key, True) is True
    assert resolve_gateway_approval(routed_runner.key, False) is True
    assert loop.calls == [
        (True, False),
        (True, True),
        (True, True),
        (False, False),
        (True, False),
        (False, False),
    ]


def test_resolve_gateway_approval_rejects_unknown_choice_or_missing_prompt(routed_runner):
    loop = routed_runner.loop
    assert resolve_gateway_approval(routed_runner.key, "maybe") is False
    assert resolve_gateway_approval("agent:main:telegram:dm:missing", "once") is False
    assert loop.calls == []

    loop.permission_pending = False
    assert resolve_gateway_approval(routed_runner.key, "once") is False
    assert loop.calls == []


def test_gateway_approval_degrades_to_false_without_active_runner(routed_runner):
    clear_active_gateway_runner(routed_runner.runner)
    assert has_blocking_approval(routed_runner.key) is False
    assert resolve_gateway_approval(routed_runner.key, "once") is False
    assert routed_runner.loop.calls == []


def test_connector_common_bridge_uses_live_loop(routed_runner):
    loop = routed_runner.loop
    assert has_pending_exec_approval(routed_runner.key) is True
    assert resolve_exec_approval_choice(routed_runner.key, "once") is True
    assert loop.calls == [(True, False)]
    loop.permission_pending = False
    assert has_pending_exec_approval(routed_runner.key) is False
    assert has_pending_exec_approval(None) is False
