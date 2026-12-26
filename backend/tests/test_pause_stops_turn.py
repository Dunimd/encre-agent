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

"""Regression tests for pausing a live goal/spec drive.

The MSM is subordinate to the session state machine (SSM).  A pause stops
the automatic drive and holds the queue, but it must NOT cancel the turn in
flight: the SSM keeps running until it ends on its own, and only then does
the run tail stop the MSM.  Pausing must never cancel a live turn or answer
immediately -- that hierarchy is what these tests pin down.
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


from encre.backends.base import BaseBackend
from encre.config import EncreConfig
from encre_agent.protocol.handlers.base import HandlerBase
from encre_agent.protocol.handlers.chat import ChatHandlers
from encre_agent.protocol.handlers.permissions import PermissionHandlers
from encre_agent.protocol.session_router import SubmitBacklog
from encre_agent.server.protocol import ClientSetModeRunState
from encre_agent.server.session_manager import SessionManager
from encre.tools import runtime as trt
from encre.builtin_plugins import iter_builtin_plugins
from encre.tools.builtin import register_control_tools
from encre.utils.types import BackendFinish, BackendText, BackendToolCall


def _sandbox_workspace() -> str:
    """Small confinement root on the repo volume.

    The first AppContainer spawn grants an inheritable write ACE to the
    workspace; pointing it at the repository root would propagate that ACE
    across the whole tree.  A dedicated empty directory keeps the spawn fast
    while still exercising real OS confinement.
    """
    root = Path(__file__).resolve().parents[2] / "tmp" / f"sandbox-ws-pause-{os.getpid()}"
    root.mkdir(parents=True, exist_ok=True)
    return str(root)


def _register_builtin_tools(registry) -> None:
    """Register loop control tools plus every built-in plugin tool."""
    register_control_tools(registry)
    existing = set(registry.list_tools())
    for plugin in iter_builtin_plugins():
        for tool in plugin.get_tools():
            if tool.name and tool.name not in existing:
                registry.register(tool)
                existing.add(tool.name)


class _SlowBashBackend(BaseBackend):
    """Ask for one long, silent shell command, then answer."""

    def __init__(self) -> None:
        self.calls = 0

    async def chat(self, messages, tools=None, tool_choice="auto", temperature=0.0,
                   max_tokens=4096, stream=True, enable_caching=False, cache_edits_state=None):
        self.calls += 1
        if self.calls == 1:
            yield BackendToolCall(
                id="call_1",
                name="bash",
                arguments=json.dumps({
                    "command": f'"{sys.executable}" -c "import time; time.sleep(5)"',
                    "timeout": 8,
                }),
            )
            yield BackendFinish(reason="tool_calls", usage={"input_tokens": 10, "output_tokens": 5})
        else:
            yield BackendText(text="final answer " * 20)
            yield BackendFinish(reason="stop", usage={"input_tokens": 10, "output_tokens": 5})

    def supports_tool_calling(self) -> bool:
        return True

    def supports_prompt_caching(self) -> bool:
        return False

    def context_window_size(self) -> int:
        return 200_000


class _HandlerShim(ChatHandlers, PermissionHandlers):
    """Composed handler surface without the transport plumbing."""


def _make_handler(manager: SessionManager) -> tuple[_HandlerShim, list[tuple[str, dict]]]:
    sent: list[tuple[str, dict]] = []

    handler = _HandlerShim.__new__(_HandlerShim)
    handler._manager = manager
    handler._default_config = None
    handler._adapter_manager = None
    handler._current_session_id = ""
    handler._submit_backlog = SubmitBacklog("desktop")
    # HandlerBase plumbing the cancel/pause paths rely on, bound without
    # constructing the connection registry.
    handler._queue_backlog_for = HandlerBase._queue_backlog_for.__get__(handler, _HandlerShim)
    handler._queue_drain_blocked = HandlerBase._queue_drain_blocked.__get__(handler, _HandlerShim)
    handler._mode_elapsed_sync = HandlerBase._mode_elapsed_sync.__get__(handler, _HandlerShim)

    async def _send(_ws, msg_type: str, **kwargs):
        sent.append((msg_type, kwargs))

    handler._send = _send
    return handler, sent


async def test_pause_keeps_the_live_turn_and_holds_the_queue(tmp_path, monkeypatch):
    """A pause while a terminal command runs stops only the MSM."""
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    cfg = EncreConfig(
        model="x", backend_type="openai", permission_mode="bypass",
        max_turns=4, max_tokens=512, log_level="CRITICAL",
        workspace=_sandbox_workspace(),
    )
    manager = SessionManager(sessions_dir=str(tmp_path / "data" / "sessions"))
    with patch("encre.loop.create_backend") as create_backend:
        create_backend.return_value = _SlowBashBackend()
        info = manager.create_session(config=cfg)
    _register_builtin_tools(info.agent.tool_registry)
    _register_builtin_tools(info.agent.loop.tool_registry)
    # Built-in tools are registered explicitly above, so the run reaches the
    # shell without paying for a full plugin-discovery pass first.
    handler, sent = _make_handler(manager)
    handler._current_session_id = info.session_id

    async def consume() -> None:
        async for _ev in info.agent.run("run the slow command"):
            pass

    task = asyncio.create_task(consume())
    info.agent_task = task
    manager.set_session_state(info.session_id, "running")
    try:
        # Wait until the shell is actually running (abort event registered).
        for _ in range(600):
            if trt._bash_abort_events:
                break
            await asyncio.sleep(0.1)
        assert trt._bash_abort_events, "terminal command never started"
        await asyncio.sleep(0.3)
        # Mark the drive as active only now: a goal-mode marker during the
        # run would gate the mutating bash call behind a plan proposal and
        # the test would never reach the pause it is about.
        info.agent.session.metadata["slash_command_mode"] = "goal"

        started = time.monotonic()
        await handler._h_set_mode_run_state(
            None, ClientSetModeRunState(session_id=info.session_id, paused=True),
        )
        handler_elapsed = time.monotonic() - started

        # The pause is a flag-only MSM edge: no finish frame, no cancellation.
        assert not [kw for name, kw in sent if name == "finish"], sent
        assert handler_elapsed < 1.5, f"pause handler took {handler_elapsed:.2f}s"
        await asyncio.sleep(0.4)
        assert not task.done(), "pause ended the live SSM turn"
        assert trt._bash_abort_events, "pause killed the running terminal"
        assert info.agent.loop._mode_mgr.mode_paused is True
    finally:
        # Test teardown ends the SSM.  Do it directly (this shim does not
        # compose the full transport surface); the product path for a real
        # Stop pauses the MSM via _pause_mode_for_cancel.
        info.agent.loop.cancel()
        for evt in list(trt._bash_abort_events.values()):
            evt.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    await manager.shutdown() if hasattr(manager, "shutdown") else None


async def test_paused_drive_does_not_block_the_user_queue(tmp_path):
    """Queued prompts are SSM starts; the subordinate MSM cannot hold them."""
    info = SimpleNamespace(
        agent=SimpleNamespace(loop=SimpleNamespace(_mode_mgr=SimpleNamespace(mode_paused=True)))
    )
    manager = SimpleNamespace(get_session=lambda sid: info if sid == "s1" else None)
    handler, _sent = _make_handler(manager)

    assert handler._queue_drain_blocked("s1") is False
    assert handler._queue_drain_blocked("other") is False

    runs: list[str] = []

    async def runner(session_id: str, entry: dict) -> None:
        runs.append(session_id)

    backlog = SubmitBacklog("desktop", runner=runner, blocked=handler._queue_drain_blocked)
    backlog.queue("s1", {"prompt": "next"})
    backlog.schedule_drain("s1", grace=0.0)
    await asyncio.sleep(0.3)
    assert runs == ["s1"], "paused MSM held a user-queued prompt"
