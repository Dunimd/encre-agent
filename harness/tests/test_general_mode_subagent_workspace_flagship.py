#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
#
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

"""General-mode session-files binding for shells and delegated sub-agents."""

from __future__ import annotations

import asyncio
import types

from encre.capabilities._loop_context import reset_active_loop, set_active_loop
from encre.capabilities.process.sandbox import (
    confinement_workspace,
    get_session_files_dir,
    loop_files_session_id,
)
from encre.config import EncreConfig
from encre.contracts.delegation import DelegationResult, DelegationStatus
from encre.loop.sub_agent import SubAgentRunner
from encre.modes.mode_profiles import AgentMode
from encre.paths import set_data_root
from encre.tools.path_guard import guard_tool_path
from encre.tools.validation import unpack_tool_result


def _loop(mode, *, session_id="parent-1", files_session_id="", workspace=""):
    return types.SimpleNamespace(
        mode=mode,
        config=EncreConfig(workspace=workspace),
        session=types.SimpleNamespace(id=session_id, metadata={}),
        files_session_id=files_session_id,
    )


def _registry():
    return types.SimpleNamespace(
        list_tools=lambda: {},
        register=lambda _tool: None,
        get=lambda _name: None,
        unregister=lambda _name: None,
    )


class _ChildLoop:
    def __init__(self):
        self.sub_agent_depth = 0
        self.session = None
        self.event_bus = types.SimpleNamespace(on=lambda *_a, **_k: None)
        self.hook_system = types.SimpleNamespace(emit_pre_tool=None)


class _ChildSession:
    def __init__(self, session_id):
        self.id = session_id
        self.messages = []
        self.metadata = {}
        self.parent_session_id = ""

    def save_to_dir(self, *_args):
        return None


class _FakeSubAgent:
    def __init__(self, config, loop, session):
        self.config = config
        self.loop = loop
        self.session = session
        self.telemetry = None

    def add_message(self, role, content):
        self.session.messages.append({"role": role, "content": content})

    async def run(self, **_kwargs):
        if False:
            yield None


def test_general_mode_confinement_uses_session_files_dir(tmp_path):
    set_data_root(tmp_path)
    try:
        loop = _loop(AgentMode.GENERAL, session_id="parent-1", workspace=str(tmp_path / "attached"))
        root = get_session_files_dir("parent-1")
        assert confinement_workspace(loop) == str(root)
        assert loop_files_session_id(loop) == "parent-1"

        token = set_active_loop(loop)
        try:
            verdict = guard_tool_path("agent_test/hello.txt", tool="file_write", for_write=True)
        finally:
            reset_active_loop(token)
        assert verdict.allowed, verdict.reason
        assert verdict.resolved == str(root / "agent_test" / "hello.txt")
    finally:
        set_data_root(None)


def test_general_mode_child_shares_parent_files_dir(tmp_path):
    set_data_root(tmp_path)
    try:
        parent = _loop(AgentMode.GENERAL, session_id="parent-1")
        parent.event_bus = None
        parent.sub_agent_depth = 0
        child_loop = _ChildLoop()
        child_session = _ChildSession("sub-1")
        child_loop.session = child_session
        created = {}

        def factory(**kwargs):
            created["config"] = kwargs["config"]
            child_loop.mode = kwargs["mode"]
            child_loop.config = kwargs["config"]
            return _FakeSubAgent(kwargs["config"], child_loop, child_session)

        runner = SubAgentRunner(
            config=parent.config,
            tool_registry=_registry(),
            memory_system=None,
            profile_system=None,
            soul_system=None,
            skill_registry=None,
            hook_system=None,
            safety=None,
            sub_agent_depth=0,
            child_loops=set(),
            session=parent.session,
            mode=AgentMode.GENERAL,
            agent_factory=factory,
        )
        result = asyncio.run(
            runner.run(
                prompt="say hi",
                session_id="sub-1",
                mode=AgentMode.GENERAL,
            )
        )
        assert result["content"] == "No output from sub-agent"
        assert child_loop.files_session_id == "parent-1"
        assert confinement_workspace(child_loop) == str(get_session_files_dir("parent-1"))
        assert created["config"].workspace == ""
    finally:
        set_data_root(None)


def test_workspace_mode_child_inherits_parent_workspace(tmp_path):
    ws = tmp_path / "project"
    ws.mkdir()
    set_data_root(tmp_path / "data")
    try:
        parent = _loop(AgentMode.WORKSPACE, session_id="parent-ws", workspace=str(ws))
        parent.event_bus = None
        parent.sub_agent_depth = 0
        child_loop = _ChildLoop()
        child_session = _ChildSession("sub-ws")
        child_loop.session = child_session
        created = {}

        def factory(**kwargs):
            created["config"] = kwargs["config"]
            child_loop.mode = kwargs["mode"]
            child_loop.config = kwargs["config"]
            return _FakeSubAgent(kwargs["config"], child_loop, child_session)

        runner = SubAgentRunner(
            config=parent.config,
            tool_registry=_registry(),
            memory_system=None,
            profile_system=None,
            soul_system=None,
            skill_registry=None,
            hook_system=None,
            safety=None,
            sub_agent_depth=0,
            child_loops=set(),
            session=parent.session,
            mode=AgentMode.WORKSPACE,
            agent_factory=factory,
        )
        asyncio.run(
            runner.run(
                prompt="say hi",
                session_id="sub-ws",
                mode=AgentMode.WORKSPACE,
            )
        )
        assert created["config"].workspace == str(ws)
        assert confinement_workspace(child_loop) == str(ws)
        assert getattr(child_loop, "files_session_id", "") == ""
    finally:
        set_data_root(None)


def test_depth_one_child_does_not_inherit_agent_tool(tmp_path):
    set_data_root(tmp_path)
    try:
        parent = _loop(AgentMode.GENERAL, session_id="parent-depth")
        parent.event_bus = None
        parent.sub_agent_depth = 0
        child_loop = _ChildLoop()
        child_session = _ChildSession("sub-depth")
        child_loop.session = child_session
        captured = {}

        class _Tool:
            description = "test tool"
            input_schema = {"type": "object", "properties": {}}

            def __init__(self, name):
                self.name = name

            async def execute(self, *_args, **_kwargs):
                return "ok"

        registry = types.SimpleNamespace(
            list_tools=lambda: {"agent": _Tool("agent"), "echo": _Tool("echo")},
            register=lambda _tool: None,
            get=lambda _name: None,
            unregister=lambda _name: None,
        )

        def factory(**kwargs):
            captured["registry"] = kwargs["tool_registry"]
            child_loop.mode = kwargs["mode"]
            child_loop.config = kwargs["config"]
            return _FakeSubAgent(kwargs["config"], child_loop, child_session)

        runner = SubAgentRunner(
            config=parent.config,
            tool_registry=registry,
            memory_system=None,
            profile_system=None,
            soul_system=None,
            skill_registry=None,
            hook_system=None,
            safety=None,
            sub_agent_depth=0,
            child_loops=set(),
            session=parent.session,
            mode=AgentMode.GENERAL,
            agent_factory=factory,
        )
        asyncio.run(runner.run(prompt="say hi", session_id="sub-depth", mode=AgentMode.GENERAL))
        child_tools = captured["registry"].list_tools()
        assert "agent" not in child_tools
        assert "echo" in child_tools
    finally:
        set_data_root(None)


def test_normalize_tool_result_marks_failed_dict_as_error():
    from encre.loop.tool_execution import normalize_tool_result

    async def _noop(*_args, **_kwargs):
        return None

    loop = types.SimpleNamespace(
        safety=types.SimpleNamespace(validate_tool_output=lambda _name, text: text),
        hook_system=types.SimpleNamespace(emit_post_tool=_noop),
        session=types.SimpleNamespace(id="sess"),
    )
    state = types.SimpleNamespace(
        succeeded=True,
        raw_result={"content": "", "error": True, "error_message": "claim denied", "messages": []},
        final_result="",
        recovery_history=[],
    )
    out = asyncio.run(
        normalize_tool_result(
            loop,
            {"name": "agent", "args": {}, "tool": None},
            state,
            apply_budget=False,
            apply_wrap=False,
            apply_fault=False,
        )
    )
    assert out.is_error is True
    assert "claim denied" in out.result


def test_unpack_failed_delegation_result_surfaces_reason():
    result = DelegationResult(
        status=DelegationStatus.FAILED,
        content="",
        error="background delegation could not be claimed: disk locked",
    )
    mapping = result.as_mapping()
    assert mapping["error"] is True
    assert mapping["error_message"].startswith("background delegation could not be claimed")
    content, _messages, _sid, _refs, failed, error_message = unpack_tool_result(mapping)
    assert failed is True
    assert "background delegation could not be claimed" in content
    assert "background delegation could not be claimed" in error_message