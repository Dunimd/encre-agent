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

from __future__ import annotations

"""General-mode session-files binding for shells and delegated sub-agents."""


import asyncio
import os
import types
from pathlib import Path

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
from conftest import use_data_root as set_data_root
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


def test_worktree_isolation_tracks_changes_without_chdir(tmp_path):
    from encre.sub_agent.worktree import WorktreeIsolation

    ws = tmp_path / "project"
    ws.mkdir()
    (ws / "keep.txt").write_text("original", encoding="utf-8")
    (ws / "deleted.txt").write_text("remove me", encoding="utf-8")
    (ws / "concurrent.txt").write_text("parent before", encoding="utf-8")
    (ws / ".agents").mkdir()
    (ws / ".agents" / "rule.md").write_text("rule", encoding="utf-8")
    before_cwd = os.getcwd()

    async def _run():
        wt = WorktreeIsolation(workspace_root=str(ws))
        await wt.__aenter__()
        try:
            assert os.getcwd() == before_cwd
            assert wt.temp_dir and wt.temp_dir != str(ws)
            assert (ws / ".agents" / "rule.md").read_text(encoding="utf-8") == "rule"
            temp = Path(wt.temp_dir)
            assert (temp / ".agents" / "rule.md").read_text(encoding="utf-8") == "rule"
            (temp / "keep.txt").write_text("child edit", encoding="utf-8")
            (temp / "deleted.txt").unlink()
            (temp / "new.txt").write_text("child new", encoding="utf-8")
            (ws / "concurrent.txt").write_text("parent after", encoding="utf-8")
            assert os.getcwd() == before_cwd
            changed = wt.sync_back()
            assert sorted(changed) == ["deleted.txt", "keep.txt", "new.txt"]
        finally:
            await wt.__aexit__()
            temp_dir = wt.temp_dir
            wt.cleanup()
        assert temp_dir
        assert not os.path.exists(temp_dir)
        assert os.getcwd() == before_cwd

    asyncio.run(_run())
    assert (ws / "keep.txt").read_text(encoding="utf-8") == "child edit"
    assert (ws / "new.txt").read_text(encoding="utf-8") == "child new"
    assert not (ws / "deleted.txt").exists()
    assert (ws / "concurrent.txt").read_text(encoding="utf-8") == "parent after"


def test_worktree_isolation_skip_delete_for_concurrently_modified_file(tmp_path):
    from encre.sub_agent.worktree import WorktreeIsolation

    ws = tmp_path / "project"
    ws.mkdir()
    (ws / "gone.txt").write_text("old", encoding="utf-8")
    (ws / "edited.txt").write_text("old", encoding="utf-8")

    async def _run():
        wt = WorktreeIsolation(workspace_root=str(ws))
        await wt.__aenter__()
        try:
            temp = Path(wt.temp_dir)
            (temp / "gone.txt").unlink()
            (temp / "edited.txt").unlink()
            (ws / "edited.txt").write_text("parent concurrent edit", encoding="utf-8")
            changed = wt.sync_back()
            assert changed == ["gone.txt"]
        finally:
            wt.cleanup()

    asyncio.run(_run())
    assert not (ws / "gone.txt").exists()
    assert (ws / "edited.txt").read_text(encoding="utf-8") == "parent concurrent edit"


def test_isolated_subagent_binds_temp_workspace_and_syncs(tmp_path):
    ws = tmp_path / "project"
    ws.mkdir()
    (ws / "seed.txt").write_text("seed", encoding="utf-8")
    set_data_root(tmp_path / "data")
    try:
        parent = _loop(AgentMode.WORKSPACE, session_id="parent-iso", workspace=str(ws))
        parent.event_bus = None
        parent.sub_agent_depth = 0
        child_loop = _ChildLoop()
        child_session = _ChildSession("sub-iso")
        child_loop.session = child_session
        captured = {}
        before_cwd = os.getcwd()

        def factory(**kwargs):
            captured["config"] = kwargs["config"]
            child_loop.mode = kwargs["mode"]
            child_loop.config = kwargs["config"]
            captured["confinement"] = confinement_workspace(child_loop)
            temp_ws = kwargs["config"].workspace
            with open(os.path.join(temp_ws, "from_child.txt"), "w", encoding="utf-8") as handle:
                handle.write("written in temp")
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
                session_id="sub-iso",
                mode=AgentMode.WORKSPACE,
                isolated=True,
            )
        )
        assert captured["config"].workspace != str(ws)
        assert captured["config"].workspace
        assert captured["confinement"] == captured["config"].workspace
        assert os.getcwd() == before_cwd
        assert not os.path.exists(captured["config"].workspace)
        assert (ws / "from_child.txt").read_text(encoding="utf-8") == "written in temp"
        assert (ws / "seed.txt").read_text(encoding="utf-8") == "seed"
    finally:
        set_data_root(None)


def test_isolated_subagent_fails_closed_when_worktree_start_fails(tmp_path, monkeypatch):
    from encre.sub_agent.worktree import WorktreeIsolation

    ws = tmp_path / "project"
    ws.mkdir()
    (ws / "seed.txt").write_text("seed", encoding="utf-8")
    set_data_root(tmp_path / "data")
    try:
        parent = _loop(AgentMode.WORKSPACE, session_id="parent-fail", workspace=str(ws))
        parent.event_bus = None
        parent.sub_agent_depth = 0
        child_loop = _ChildLoop()
        child_session = _ChildSession("sub-fail")
        child_loop.session = child_session
        called = {"factory": False}

        def fail_start(self):
            raise RuntimeError("disk full")

        def factory(**_kwargs):
            called["factory"] = True
            return _FakeSubAgent(_kwargs["config"], child_loop, child_session)

        monkeypatch.setattr(WorktreeIsolation, "__aenter__", fail_start)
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
        result = asyncio.run(
            runner.run(
                prompt="say hi",
                session_id="sub-fail",
                mode=AgentMode.WORKSPACE,
                isolated=True,
            )
        )
        assert called["factory"] is False
        assert result["session_id"] is None
        assert "isolated worktree could not start" in result["content"]
        assert result["error"] == "disk full"
        assert (ws / "seed.txt").read_text(encoding="utf-8") == "seed"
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


def test_general_mode_degrades_without_local_store():
    """An ephemeral host store has no local files directory: prompt/confinement resolve empty, not crash."""
    set_data_root(None)
    try:
        loop = _loop(AgentMode.GENERAL, session_id="ephemeral-1")
        assert confinement_workspace(loop) == ""
        from encre.prompts.blocks import _session_files_root

        assert _session_files_root("ephemeral-1") == ""
    finally:
        set_data_root(None)