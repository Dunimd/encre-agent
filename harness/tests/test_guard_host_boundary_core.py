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

"""Host guard boundary and manifest wildcard policy checks.

Cover the plugin-adaptation seams that must remain real:

* list-form ``network: ["*"]`` and ``process_spawn: ["*"]`` manifest grants
  compile into effective in-process guard policies;
* delegated agent runs, background watchers, and host-managed contract writes
  execute outside a calling plugin's guard scope while plugin callbacks
  re-enter it;
* raw ``guard.host_scope`` calls from untrusted modules stay refused.
"""


import asyncio
import os
import types

import pytest

from encre.capabilities._loop_context import reset_active_loop, set_active_loop
from encre.contracts.delegation import DelegationRequest
from encre.delegation import DelegationEngine
from encre.execution import ExecutionKernel
from encre.loop.background_subagents import BackgroundSubAgentManager
from encre.modes.architecture_contract import save_architecture_contract
from encre.plugins._transport_core import guard_policy_kwargs_for
from encre.sandbox import guard
from encre.storage.memory import MemoryStore
from encre.tools import runtime


def _kernel() -> ExecutionKernel:
    return ExecutionKernel(
        store=MemoryStore(),
        root="/execution",
        owner_id="host:9:guard-boundary-test",
        lease_seconds=60.0,
    )


def test_guard_policy_wildcard_lists_are_effective() -> None:
    manifest = types.SimpleNamespace(
        name="ea-tool-agent",
        pkg_dir="",
        permissions=["tools:register"],
        resources={
            "network": ["*"],
            "file_read": ["**"],
            "file_write": ["**"],
            "process_spawn": ["*"],
        },
    )
    kwargs = guard_policy_kwargs_for(manifest, "ea-tool-agent")
    assert kwargs["network_default"] == "allow"
    assert kwargs["network_patterns"] == {"*": "allow"}
    assert kwargs["allowed_commands"] == ("*",)

    with guard.use_policy(**kwargs):
        policy = guard.guard.policy
        assert policy is not None
        assert policy.network_default == "allow"
        assert "*" in policy.allowed_commands
        guard._check_exec("any-binary --flag", "test")

    permission_manifest = types.SimpleNamespace(
        name="ea-tool-agent",
        pkg_dir="",
        permissions=["network:*"],
        resources={},
    )
    permission_kwargs = guard_policy_kwargs_for(permission_manifest, "ea-tool-agent")
    assert permission_kwargs["network_default"] == "allow"
    assert permission_kwargs["network_patterns"] == {"*": "allow"}


def test_host_scope_refuses_untrusted_direct_callers() -> None:
    with pytest.raises(PermissionError):
        with guard.host_scope():
            pass


def test_architecture_contract_write_runs_under_host_boundary(tmp_path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside.txt"
    with guard.use_policy(
        writable_roots=[],
        network_default="deny",
        allowed_commands=(),
    ):
        with pytest.raises(guard.SandboxViolation):
            outside.write_text("blocked", encoding="utf-8")
        saved = save_architecture_contract(
            str(workspace),
            "architect",
            "architecture body",
            parent_task="task",
        )
        assert saved is not None
        assert os.path.isfile(saved)
        assert guard.guard.policy is not None
        with pytest.raises(guard.SandboxViolation):
            outside.write_text("still blocked", encoding="utf-8")


@pytest.mark.asyncio
async def test_delegation_and_callbacks_cross_host_boundary_safely(tmp_path) -> None:
    outside = tmp_path / "subagent.txt"
    callback_path = tmp_path / "callback.txt"
    observed: dict[str, object] = {}
    callback_seen: dict[str, object] = {}
    loop = asyncio.get_running_loop()

    class Runner:
        async def run(self, progress_callback=None, **_kwargs):
            observed["child_policy"] = guard.guard.policy
            outside.write_text("host work ok", encoding="utf-8")
            loop.create_task(asyncio.sleep(0))
            await asyncio.sleep(0)
            if progress_callback is not None:
                await progress_callback(
                    [{"role": "assistant", "content": "tick"}]
                )
            return {"content": "done", "session_id": "child"}

    engine = DelegationEngine(Runner(), execution_kernel=_kernel())
    fake_loop = types.SimpleNamespace(
        delegation=engine,
        submit_delegation=engine.delegate,
        config=types.SimpleNamespace(sub_agents=[], workspace=str(tmp_path)),
        session=types.SimpleNamespace(id="parent"),
        sub_agent_depth=0,
        _sys_prompt_cache=None,
    )
    token = set_active_loop(fake_loop)
    try:
        async def plugin_progress(_messages) -> None:
            callback_seen["policy"] = guard.guard.policy
            try:
                callback_path.write_text("escape", encoding="utf-8")
            except Exception as exc:  # noqa: BLE001 - assertion records outcome
                callback_seen["error"] = type(exc).__name__
            else:
                callback_seen["escaped"] = True

        with guard.use_policy(
            writable_roots=[],
            network_default="deny",
            allowed_commands=(),
        ):
            result = await runtime.submit_delegation(
                DelegationRequest(prompt="work", progress_callback=plugin_progress)
            )
            assert guard.guard.policy is not None
    finally:
        reset_active_loop(token)

    assert result.content == "done"
    assert observed["child_policy"] is None
    assert outside.read_text(encoding="utf-8") == "host work ok"
    assert callback_seen.get("policy") is not None
    assert callback_seen.get("escaped") is None
    assert callback_seen.get("error") == "SandboxViolation"
    assert not callback_path.exists()


@pytest.mark.asyncio
async def test_background_watcher_runs_outside_plugin_guard(tmp_path) -> None:
    wake_path = tmp_path / "wake.txt"
    seen: dict[str, object] = {}

    class Runner:
        async def run(self, **_kwargs):
            return {"content": "bg done", "session_id": "bg-child"}

    engine = DelegationEngine(Runner(), execution_kernel=_kernel())
    fake_loop = types.SimpleNamespace(
        delegation=engine,
        is_turn_active=lambda: False,
    )
    manager = BackgroundSubAgentManager(fake_loop)

    def handler(_notice: str) -> None:
        seen["policy"] = guard.guard.policy
        wake_path.write_text("woken", encoding="utf-8")
        return None

    manager.set_completion_handler(handler)
    with guard.use_policy(
        writable_roots=[],
        network_default="deny",
        allowed_commands=(),
    ):
        record = manager.spawn("background work", agent_name="test")
        assert guard.guard.policy is not None

    for _ in range(200):
        if seen:
            break
        await asyncio.sleep(0.01)

    assert seen.get("policy") is None
    assert wake_path.read_text(encoding="utf-8") == "woken"
    assert record.status in {"completed", "failed"}
    assert record.notice