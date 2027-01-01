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

"""SDK sub-agent control-plane facade checks.

Covers the ``encre.pluginapi.orchestration`` entries that let plugins delegate
without touching host internals: ``list_sub_agents``, ``get_sub_agent_depth``,
``get_parent_cache_context``, ``submit_delegation``,
``spawn_background_sub_agent`` and ``create_sub_agent_task_divider``.
"""


import asyncio
import types

import pytest

import encre.pluginapi.orchestration as orchestration
from encre.capabilities import _loop_context
from encre.capabilities._loop_context import reset_active_loop, set_active_loop
from encre.config import SubAgentConfig
from encre.contracts.delegation import DelegationRequest, DelegationResult, DelegationStatus


@pytest.fixture(autouse=True)
def _isolate_parent_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_loop_context, "_parent_loop", None)


class _FakeDelegation:
    def __init__(self, result: DelegationResult) -> None:
        self.result = result
        self.requests: list[DelegationRequest] = []

    async def delegate(self, request: DelegationRequest) -> DelegationResult:
        self.requests.append(request)
        return self.result


class _FakeLoop:
    def __init__(self, *, depth: int = 0, delegation: _FakeDelegation | None = None) -> None:
        self.config = types.SimpleNamespace(
            sub_agents=[
                SubAgentConfig(
                    name="researcher",
                    description="Read-only researcher",
                    system_prompt="You research.",
                    tool_policy="readonly",
                    permission_mode="bypass",
                )
            ],
        )
        self.session = types.SimpleNamespace(id="sess-parent")
        self.sub_agent_depth = depth
        self._sys_prompt_cache = "cached system prefix"
        self.delegation = delegation
        self.background_calls: list[tuple[str, dict]] = []

    async def submit_delegation(self, request):
        if self.delegation is None:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                content="Error: delegation engine is unavailable on the active session.",
            )
        return await self.delegation.delegate(request)

    def spawn_background_sub_agent(self, prompt: str, **kwargs):
        self.background_calls.append((prompt, kwargs))
        return types.SimpleNamespace(
            handle_id="h-bg",
            session_id=kwargs.get("session_id") or "sub-bg",
            status="running",
        )


def _run_with_loop(loop, coro_factory):
    token = set_active_loop(loop)
    try:
        return asyncio.run(coro_factory())
    finally:
        reset_active_loop(token)


def test_facade_exports_sub_agent_control_plane() -> None:
    for name in (
        "list_sub_agents",
        "get_sub_agent_depth",
        "get_parent_cache_context",
        "submit_delegation",
        "spawn_background_sub_agent",
        "create_sub_agent_task_divider",
    ):
        assert name in orchestration.__all__, name
        assert getattr(orchestration, name) is not None, name


def test_roster_depth_cache_and_spawn_with_active_loop() -> None:
    loop = _FakeLoop(depth=1)
    token = set_active_loop(loop)
    try:
        roster = orchestration.list_sub_agents()
        assert [role.name for role in roster] == ["researcher"]
        assert orchestration.get_sub_agent_depth() == 1

        cache = orchestration.get_parent_cache_context()
        assert cache is not None
        assert cache.parent_session_id == "sess-parent"
        assert "cached system prefix" in cache.prefix_text

        record = orchestration.spawn_background_sub_agent(
            "bg work",
            system_prompt="You research.",
            tool_policy="readonly",
            agent_name="researcher",
            session_id="sub-bg",
            permission_mode="bypass",
            model_index=2,
            isolated=True,
            timeout_seconds=30.0,
            origin_metadata={"surface": "agent", "role": "researcher-abc12345"},
        )
        assert record.handle_id == "h-bg"
        prompt, kwargs = loop.background_calls[-1]
        assert prompt == "bg work"
        assert kwargs["permission_mode"] == "bypass" and kwargs["model_index"] == 2
        assert kwargs["isolated"] is True and kwargs["timeout_seconds"] == 30.0
        assert kwargs["origin_metadata"]["role"] == "researcher-abc12345"
    finally:
        reset_active_loop(token)


def test_submit_delegation_uses_active_engine_and_reports_missing_engine() -> None:
    expected = DelegationResult(content="ok", session_id="sub-1")
    delegation = _FakeDelegation(expected)
    loop = _FakeLoop(delegation=delegation)
    request = DelegationRequest(prompt="hi", origin_metadata={"surface": "agent"})

    result = _run_with_loop(
        loop,
        lambda: orchestration.submit_delegation(request),
    )
    assert result is expected
    assert delegation.requests == [request]

    # No active loop: failed result instead of raising.
    no_loop = asyncio.run(orchestration.submit_delegation(DelegationRequest(prompt="x")))
    assert no_loop.status == DelegationStatus.FAILED
    assert "delegation engine" in no_loop.content

    # Active loop without an engine: same failed result.
    loop.delegation = None
    missing = _run_with_loop(loop, lambda: orchestration.submit_delegation(request))
    assert missing.status == DelegationStatus.FAILED
    assert "delegation engine" in missing.content


def test_no_active_loop_fallbacks() -> None:
    token = set_active_loop(None)
    try:
        assert orchestration.list_sub_agents() == []
        assert orchestration.get_sub_agent_depth() == 0
        assert orchestration.get_parent_cache_context() is None
        assert orchestration.spawn_background_sub_agent("bg") is None
    finally:
        reset_active_loop(token)


def test_create_sub_agent_task_divider_contract() -> None:
    marker = orchestration.create_sub_agent_task_divider(2, "researcher", "queued")
    assert marker["role"] == "assistant"
    assert marker["mode"] == "task_divider"
    assert marker["task_index"] == 2
    assert marker["task_name"] == "researcher"
    assert marker["task_status"] == "queued"
    assert marker["content"] == "researcher"
    assert isinstance(marker["created_at"], float)