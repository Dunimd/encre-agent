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

import asyncio
import shutil
from pathlib import Path
from typing import Any

from encre.capabilities._loop_context import reset_active_loop, set_active_loop
from encre.config import EncreConfig
from encre.contracts.decisions import PermissionAllow, PermissionAsk, PermissionDeny
from encre.loop import EncreLoop
from encre.session import EncreSession
from encre.tools.base import build_tool
from encre.tools.discovery import ToolDiscovery
from encre.tools.registry import ToolRegistry
from encre.tools.runtime import (
    reset_current_tool_call_id,
    set_current_tool_call_id,
    set_workspace,
)
from encre_agent.code_mode import (
    execute_run_code,
    install_code_mode_tool,
    run_code_tool,
)


class _PolicyPort:
    def __init__(self, decision: Any) -> None:
        self.decision = decision

    async def check_tool_permission(self, _name: str, _args: dict[str, Any]) -> Any:
        return self.decision


def _make_loop(tmp_path: Path, decision: Any) -> EncreLoop:
    cfg = EncreConfig(
        backend_type="openai",
        model="mock",
        api_key="test",
        workspace=str(tmp_path),
    )
    loop = EncreLoop(cfg, EncreSession(cfg))
    loop.policy_port = _PolicyPort(decision)

    async def echo_execute(text: str = "", **_kwargs: Any) -> str:
        return f"ECHO:{text}"

    loop.tool_registry.register(
        build_tool(
            name="echo_tool",
            description="Echo text back.",
            input_schema={
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
            execute=echo_execute,
        )
    )
    return loop


def test_product_default_registry_installs_run_code_once() -> None:
    from encre_agent.server.session_manager import _create_default_tool_registry

    registry = _create_default_tool_registry()
    assert "run_code" in registry.list_tools()
    install_code_mode_tool(registry)
    assert list(registry.list_tools()).count("run_code") == 1
    discovery = ToolDiscovery(registry)
    assert "run_code" not in discovery.get_default_tool_names()
    hits = discovery.search("programmatic tool calling python javascript code mode", top_k=5)
    assert any(hit.get("name") == "run_code" for hit in hits)


def test_install_code_mode_tool_registers_on_custom_registry() -> None:
    registry = ToolRegistry()
    assert registry.get("run_code") is None
    install_code_mode_tool(registry)
    assert registry.get("run_code") is run_code_tool


def test_run_code_executes_python_and_javascript(tmp_path: Path) -> None:
    async def run() -> None:
        set_workspace(str(tmp_path))
        py = await execute_run_code("print('hello')\n6 * 7")
        assert "stdout:\nhello" in py
        assert "result:\n42" in py
        if shutil.which("node"):
            js = await execute_run_code(
                "console.log('js-hello'); return [1, 2, 3].length;",
                language="javascript",
            )
            assert "stdout:\njs-hello" in js
            assert "result:\n3" in js

    asyncio.run(run())


def test_run_code_nested_tool_call_uses_parent_token_and_gate(tmp_path: Path) -> None:
    async def run() -> None:
        loop = _make_loop(tmp_path, PermissionAllow(reason="test allow", policy_id="test.allow"))
        token = set_active_loop(loop)
        set_workspace(str(tmp_path))
        parent = set_current_tool_call_id("parent-call-1")
        try:
            py = await run_code_tool.execute(
                code="print(tools.call('echo_tool', {'text': 'from-py'}))"
            )
            assert "ECHO:from-py" in py
            js = await run_code_tool.execute(
                code="console.log(await tools.call('echo_tool', {text: 'from-js'})); return 'ok';",
                language="javascript",
            )
            assert "ECHO:from-js" in js
            assert "result:\nok" in js

            scope = await run_code_tool.execute(
                code="print(tools.call('echo_tool', {'text': 'blocked'}))",
                allowed_tools=["other_tool"],
            )
            assert "outside the nested tool allowed_tools scope" in scope

            recursion = await run_code_tool.execute(
                code="print(tools.call('run_code', {'code': '1+1'}))"
            )
            assert "not available inside run_code" in recursion
        finally:
            reset_current_tool_call_id(parent)
            reset_active_loop(token)

    asyncio.run(run())


def test_run_code_nested_calls_fail_closed_without_allow_token(tmp_path: Path) -> None:
    async def run() -> None:
        loop = _make_loop(tmp_path, PermissionAsk(reason="needs approval", policy_id="test.ask"))
        token = set_active_loop(loop)
        set_workspace(str(tmp_path))
        try:
            no_token = await run_code_tool.execute(
                code="print(tools.call('echo_tool', {'text': 'no-token'}))"
            )
            assert "active tool call token" in no_token
            parent = set_current_tool_call_id("parent-call-2")
            try:
                ask = await run_code_tool.execute(
                    code="print(tools.call('echo_tool', {'text': 'ask'}))"
                )
                assert "interactive approval is unavailable" in ask
                loop.policy_port = _PolicyPort(
                    PermissionDeny(reason="policy deny", policy_id="test.deny")
                )
                deny = await run_code_tool.execute(
                    code="print(tools.call('echo_tool', {'text': 'deny'}))"
                )
                assert "policy deny" in deny
            finally:
                reset_current_tool_call_id(parent)
        finally:
            reset_active_loop(token)

    asyncio.run(run())


def test_run_code_timeout_output_budget_and_sandbox_boundary(tmp_path: Path) -> None:
    async def run() -> None:
        set_workspace(str(tmp_path))
        timed = await execute_run_code("import time\ntime.sleep(5)", timeout_seconds=1)
        assert "timed out" in timed
        capped = await execute_run_code("print('x' * 2000)", max_output_chars=500)
        assert "truncated" in capped
        assert len(capped) <= 520
        escape = tmp_path.parent / f"{tmp_path.name}-escape.txt"
        if escape.exists():
            escape.unlink()
        code = (
            "try:\n"
            f"    open({str(escape)!r}, 'w').write('nope')\n"
            "    print('WROTE')\n"
            "except Exception as exc:\n"
            "    print('BLOCKED', type(exc).__name__)\n"
        )
        result = await execute_run_code(code)
        assert "BLOCKED" in result
        assert not escape.exists()

    asyncio.run(run())
