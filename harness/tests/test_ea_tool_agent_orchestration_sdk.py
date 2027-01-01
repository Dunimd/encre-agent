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

"""SDK-only orchestration checks for the bundled ``ea-tool-agent`` plugin.

The merged ``agent`` tool drives workflow (DAG) and team modes through
the SDK delegation entry (``encre.pluginapi.orchestration.submit_delegation``),
fences recursion via ``get_sub_agent_depth``, and emits renderer-vocabulary
task dividers built by ``create_sub_agent_task_divider`` -- without touching
host loop internals. The package is split across sibling modules under
``ea_tool_agent/``; every module must stay SDK-only.
"""


import asyncio
import json
import sys
import types
from pathlib import Path

from encre.capabilities._loop_context import reset_active_loop, set_active_loop
from encre.contracts.delegation import (
    DelegationRequest,
    DelegationResult,
    DelegationStatus,
)
from encre.plugins import sdk_guard

_PLUGIN_DIR = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-agent"
_PACKAGE_DIR = _PLUGIN_DIR / "ea_tool_agent"


def _load_agent():
    if str(_PLUGIN_DIR) not in sys.path:
        sys.path.insert(0, str(_PLUGIN_DIR))
    import ea_tool_agent.constants as constants
    import ea_tool_agent.delegation as delegation
    import ea_tool_agent.plugin as plugin
    import ea_tool_agent.tool as tool

    return constants, delegation, plugin, tool


class _FakeDelegation:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.requests: list[DelegationRequest] = []

    async def delegate(self, request: DelegationRequest) -> DelegationResult:
        self.requests.append(request)
        data = await self.handler(request)
        return data if isinstance(data, DelegationResult) else DelegationResult(**data)


class _FakeLoop:
    def __init__(self, handler, *, depth: int = 0) -> None:
        self.config = types.SimpleNamespace(
            sub_agents=[
                types.SimpleNamespace(
                    name="general",
                    tool_policy="all",
                    system_prompt="",
                    permission_mode="",
                    model_index=None,
                )
            ],
            workspace="",
        )
        self.session = types.SimpleNamespace(id="sess-parent")
        self.sub_agent_depth = depth
        self._sys_prompt_cache = None
        self.delegation = _FakeDelegation(handler)

    async def submit_delegation(self, request: DelegationRequest) -> DelegationResult:
        return await self.delegation.delegate(request)


def _run(loop, coro_factory):
    token = set_active_loop(loop)
    try:
        return asyncio.run(coro_factory())
    finally:
        reset_active_loop(token)


def test_agent_package_source_is_sdk_only() -> None:
    modules = sorted(_PACKAGE_DIR.rglob("*.py"))
    assert any(p.name == "delegation.py" for p in modules)
    assert any(p.parent.name == "workflow" for p in modules)
    for path in modules:
        assert sdk_guard.scan_source(path, strict=True) == [], path
        src = path.read_text(encoding="utf-8")
        for banned in ("resolve_loop", "loop.delegate", "loop.sub_agent_depth", "getattr(loop"):
            assert banned not in src, (path, banned)


def test_agent_tool_exposes_merged_modes_only() -> None:
    _constants, _delegation, plugin, tool = _load_agent()
    schema = tool.agent_tool.input_schema
    mode_enum = schema["properties"]["mode"]["enum"]
    assert mode_enum == [
        "sync",
        "async",
        "isolated",
        "workflow",
        "team",
    ]
    manifest = plugin.create_plugin().manifest
    assert manifest.version == "0.5.1"
    assert list(manifest.provides_tools) == ["agent"]
    assert list(manifest.provides_skills) == ["tool-agent"]
    assert list(manifest.permissions) == ["tools:register", "skills:register"]
    assert manifest.resources == {
        "network": ["*"],
        "file_read": ["**"],
        "file_write": ["**"],
        "process_spawn": ["*"],
    }


def test_agent_tool_definition_stays_compact_and_points_to_guide() -> None:
    _constants, _delegation, _plugin, tool = _load_agent()
    description = tool.agent_tool.description
    schema = tool.agent_tool.input_schema
    assert 'skill(name="tool-agent")' in description
    assert len(description) < 700
    assert len(json.dumps(schema, ensure_ascii=False)) < 2000
    assert set(schema["properties"]) == {
        "prompt",
        "resume_session_id",
        "agent_name",
        "mode",
        "isolated",
        "timeout_seconds",
        "tasks",
        "workflow_id",
    }


def test_workflow_mode_uses_sdk_delegation_and_shared_dividers() -> None:
    constants, delegation, _plugin, _tool = _load_agent()
    events: list[dict] = []

    async def handler(request: DelegationRequest) -> dict:
        await request.progress_callback([{"role": "assistant", "content": "streaming"}])
        return {
            "content": "light done",
            "messages": [{"role": "assistant", "content": "node body"}],
            "session_id": "sub-light",
            "references": [],
            "handoff": None,
        }

    async def progress(payload: list[dict]) -> None:
        events.extend(payload)

    loop = _FakeLoop(handler)
    res = _run(
        loop,
        lambda: delegation.execute_agent(
            prompt="Do the thing",
            mode="workflow",
            timeout_seconds=30,
            progress_callback=progress,
        ),
    )

    assert len(loop.delegation.requests) == 1
    req = loop.delegation.requests[0]
    assert req.origin_metadata["surface"] == "agent"
    assert req.origin_metadata["workflow_mode"] == "workflow"
    assert req.origin_metadata["agent_name"] == "Execute"
    assert req.origin_metadata["role"].startswith("Execute-")
    assert req.origin_metadata["description"] == "Execute"
    assert req.max_turns == constants.NODE_MAX_TURNS
    assert req.system_prompt == ""
    assert req.prompt.startswith("## Task: Execute")
    assert req.progress_callback is not None

    assert "Workflow Results: Do the thing" in res["content"]
    assert "light done" in res["content"]
    dividers = [m for m in res["messages"] if m.get("mode") == "task_divider"]
    assert len(dividers) == 1
    assert dividers[0]["task_index"] == 0 and dividers[0]["task_name"] == "Execute"
    assert dividers[0]["task_status"] == "done"
    assert any(m.get("content") == "streaming" for m in res["messages"])

    typed = [m for m in events if isinstance(m, dict) and m.get("type")]
    types_ = [m["type"] for m in typed]
    assert "workflow_started" in types_ and "workflow_completed" in types_
    completed = [m for m in typed if m["type"] == "workflow_completed"][-1]
    assert completed["success"] is True and completed["completed_count"] == 1


def test_orchestration_modes_validate_depth_session_and_goal() -> None:
    _constants, delegation, _plugin, _tool = _load_agent()
    calls: list[DelegationRequest] = []

    async def handler(request: DelegationRequest) -> dict:
        calls.append(request)
        return {"content": "should not run"}

    loop = _FakeLoop(handler, depth=1)
    nested = _run(
        loop,
        lambda: delegation.execute_agent(prompt="Do the thing", mode="workflow"),
    )
    assert nested["content"] == "Error: Maximum sub-agent recursion depth reached"
    assert calls == []

    token = set_active_loop(None)
    try:
        missing = asyncio.run(delegation.execute_agent(prompt="Do the thing", mode="workflow"))
    finally:
        reset_active_loop(token)
    assert missing == {"content": "Error: No active agent loop found", "messages": []}

    loop = _FakeLoop(handler)
    with_tasks = _run(
        loop,
        lambda: delegation.execute_agent(
            prompt="Do the thing",
            mode="workflow",
            tasks=[{"prompt": "x"}],
        ),
    )
    assert "cannot be combined with 'tasks'" in with_tasks["content"]
    empty_goal = _run(
        loop,
        lambda: delegation.execute_agent(prompt="  ", mode="team"),
    )
    assert "'prompt' is required as the goal for mode 'team'" in empty_goal["content"]
    assert calls == []


def test_team_mode_uses_persistent_sdk_team_and_formats_result(monkeypatch) -> None:
    _constants, delegation, _plugin, _tool = _load_agent()
    import ea_tool_agent.workflow.team as team_flow

    captured: list[dict] = []

    async def fake_run_team_task(prompt: str, *, leader_role: str = "", timeout_seconds: float = 0.0, **kwargs) -> dict:
        captured.append({"prompt": prompt, "leader_role": leader_role, "timeout_seconds": timeout_seconds})
        return {
            "content": "team done",
            "messages": [{"role": "assistant", "content": "team body"}],
            "leader_session_id": "leader-sess",
            "team_id": "team_abc123",
            "leader_role": leader_role or "general",
            "members": [
                {"role": "coder", "status": "completed", "result": "member ok"},
            ],
            "elapsed": 1.5,
        }

    monkeypatch.setattr(team_flow, "run_team_task", fake_run_team_task)
    loop = _FakeLoop(lambda req: None)
    res = _run(
        loop,
        lambda: delegation.execute_agent(
            prompt="Do the thing",
            mode="team",
            agent_name="architect",
            timeout_seconds=30,
        ),
    )

    assert captured == [{"prompt": "Do the thing", "leader_role": "architect", "timeout_seconds": 30}]
    assert len(loop.delegation.requests) == 0
    assert "Workflow Result (team mode)" in res["content"]
    assert "> team done" in res["content"]
    assert "[Team Leader · architect] team done" in res["content"]
    assert "[coder] member ok" in res["content"]
    assert res["team_id"] == "team_abc123"
    assert res["session_id"] == "leader-sess"


def test_failed_sync_delegation_surfaces_error_instead_of_empty_content() -> None:
    _constants, delegation, _plugin, _tool = _load_agent()

    async def handler(request: DelegationRequest) -> DelegationResult:
        return DelegationResult(
            status=DelegationStatus.FAILED,
            content="",
            error="background delegation could not be claimed: execution store locked",
        )

    loop = _FakeLoop(handler)
    res = _run(
        loop,
        lambda: delegation.run_one_sub_agent("Do the thing", "general"),
    )
    assert res["error"] is True and res["failed"] is True
    assert "background delegation could not be claimed" in res["content"]
    assert res["content"].startswith("Error:")


def test_failed_delegation_result_fails_node() -> None:
    _constants, delegation, _plugin, _tool = _load_agent()
    calls: list[DelegationRequest] = []

    async def handler(request: DelegationRequest) -> DelegationResult:
        calls.append(request)
        return DelegationResult(
            status=DelegationStatus.FAILED,
            content="Error: boom",
            error="boom",
            session_id="sub-x",
        )

    loop = _FakeLoop(handler)
    res = _run(
        loop,
        lambda: delegation.execute_agent(prompt="Do the thing", mode="workflow"),
    )

    # A failed DelegationResult marks the node failed; the DAG retries twice.
    assert len(calls) == 3
    assert "- [!] **Execute**: failed" in res["content"]
    dividers = [m for m in res["messages"] if m.get("mode") == "task_divider"]
    assert dividers and dividers[0]["task_status"] == "error"
