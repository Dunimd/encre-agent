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

"""Streaming tool pre-execution isolation across retries, cancels and turns."""

import asyncio

from encre.loop.phases.model import PhaseModelMixin
from encre.loop.support import LoopSupportMixin
from encre.loop.turn_ctx import TurnContext


class _FakeLoop:
    _reset_streaming_tool_state = LoopSupportMixin._reset_streaming_tool_state
    _store_streaming_tool_result = LoopSupportMixin._store_streaming_tool_result
    _pre_execute_in_background = LoopSupportMixin._pre_execute_in_background
    _discard_failed_attempt = PhaseModelMixin._discard_failed_attempt
    _should_pre_execute_streaming = LoopSupportMixin._should_pre_execute_streaming
    _streaming_pre_exec_candidate = LoopSupportMixin._streaming_pre_exec_candidate
    _STREAMING_PRE_EXECUTE_EXCLUDED = LoopSupportMixin._STREAMING_PRE_EXECUTE_EXCLUDED

    def __init__(self) -> None:
        self._streaming_tool_epoch = 0
        self._streaming_tool_results = {"call_old": {"result": "stale"}}
        self._streaming_tool_clients = {"call_old"}
        self._streaming_tool_tasks = set()
        self._pending_stream_text = ["old"]
        self._pending_stream_thinking = ["old"]


async def test_reset_cancels_tasks_and_rejects_stale_epoch():
    loop = _FakeLoop()

    async def _sleeper() -> None:
        await asyncio.sleep(30)

    task = asyncio.create_task(_sleeper())
    loop._streaming_tool_tasks.add(task)

    loop._reset_streaming_tool_state(cancel=True)
    await asyncio.sleep(0)
    assert task.cancelled()
    assert loop._streaming_tool_tasks == set()
    assert loop._streaming_tool_results == {}
    assert loop._streaming_tool_clients == set()
    assert loop._streaming_tool_epoch == 1

    assert loop._store_streaming_tool_result("call_old", {"result": "late"}, epoch=0) is False
    assert loop._streaming_tool_results == {}
    assert loop._store_streaming_tool_result("call_new", {"result": "fresh"}, epoch=1) is True
    assert loop._streaming_tool_results["call_new"]["result"] == "fresh"


async def test_discard_failed_attempt_resets_streaming_state():
    loop = _FakeLoop()
    t = TurnContext("prompt", None, "", "", None)
    t.text_parts = ["partial"]
    t.tool_call_buffers[0] = {"id": "call_old", "name": "bash", "arguments": "{}"}

    async def _sleeper() -> None:
        await asyncio.sleep(30)

    task = asyncio.create_task(_sleeper())
    loop._streaming_tool_tasks.add(task)

    loop._discard_failed_attempt(t)
    await asyncio.sleep(0)
    assert task.cancelled()
    assert t.text_parts == []
    assert t.tool_call_buffers == {}
    assert loop._streaming_tool_results == {}
    assert loop._streaming_tool_clients == set()
    assert loop._pending_stream_text == []
    assert loop._pending_stream_thinking == []


async def test_stale_pre_execution_task_returns_without_side_effects():
    loop = _FakeLoop()
    loop._streaming_tool_results.clear()
    loop._streaming_tool_epoch = 2
    await loop._pre_execute_in_background(
        "call_stale", "bash", "{}", epoch=1,
    )
    assert loop._streaming_tool_results == {}


async def test_only_readonly_tools_are_pre_executed():
    class _Tool:
        def __init__(self, readonly: bool) -> None:
            self._readonly = readonly

        def is_readonly(self, _args: dict) -> bool:
            return self._readonly

    class _Registry:
        _tools = {
            "read_file": _Tool(True),
            "bash": _Tool(False),
            "question": _Tool(True),
        }

        def get(self, name: str):
            return self._tools.get(name)

    class _Discovery:
        def is_tool_callable(self, name: str) -> bool:
            return name in _Registry._tools

    loop = _FakeLoop()
    loop.tool_registry = _Registry()
    loop.discovery = _Discovery()

    assert loop._should_pre_execute_streaming("read_file", '{"path": "a"}') is True
    assert loop._should_pre_execute_streaming("bash", '{"command": "ls"}') is False
    assert loop._should_pre_execute_streaming("question", "{}") is False
    assert loop._should_pre_execute_streaming("unknown", "{}") is False
    assert loop._should_pre_execute_streaming("read_file", "{broken") is False
    assert loop._should_pre_execute_streaming("read_file", "[]") is False
