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

"""Regression tests for stopping a running terminal command.

The Stop control (per-tool ``tool_stop`` and the turn-wide ``cancel``) both
reach the terminal session through its abort event.  Two invariants keep
that path working:

1. Setting the event kills the command's process tree promptly, even while
   the command is silent (nothing streamed yet).
2. While a drain waits for output, the session lock stays free: probing
   liveness or killing must never block the caller's event loop.  The Rust
   session held its single mutex for the whole drain timeout, which froze
   the backend (and every pending Stop click) until the command produced
   output or timed out; the drain is now lock-free so those probes return
   immediately.
"""

import asyncio
import os
import sys
from pathlib import Path
import threading
import time

import pytest

from encre.capabilities.process.terminal_manager import TerminalSessionManager


def _sandbox_workspace() -> str:
    """Small confinement root on the repo volume.

    AppContainer grants an inheritable write ACE to the workspace on the
    first spawn; using the repository root propagates that ACE across every
    file in the tree (tens of seconds).  A dedicated empty directory keeps
    the spawn fast while still exercising real OS confinement.
    """
    root = Path(__file__).resolve().parents[2] / "tmp" / f"sandbox-ws-terminal-{os.getpid()}"
    root.mkdir(parents=True, exist_ok=True)
    return str(root)


def _silent_command(seconds: int) -> str:
    """A command that produces no output for ``seconds``.

    Args:
        seconds: How long the command stays silent before exiting.

    Returns:
        A shell command string for the current platform that sleeps silently.
    """
    if sys.platform == "win32":
        return f"Start-Sleep -Seconds {seconds}"
    return f"sleep {seconds}"


def _default_terminal() -> str:
    """Return the default shell name for the current platform."""
    return "powershell" if sys.platform == "win32" else "bash"


async def test_stop_event_kills_silent_command_and_keeps_loop_responsive():
    """tool_stop must kill the shell quickly without freezing the event loop."""
    mgr = TerminalSessionManager.instance()
    stop_event = asyncio.Event()
    max_gap = 0.0
    stop_beat = False

    async def heartbeat() -> None:
        nonlocal max_gap
        last = time.monotonic()
        while not stop_beat:
            await asyncio.sleep(0.05)
            now = time.monotonic()
            max_gap = max(max_gap, now - last)
            last = now

    beat = asyncio.create_task(heartbeat())
    exec_task = asyncio.create_task(
        mgr.execute(
            _default_terminal(),
            _silent_command(30),
            # Full 60s command budget: production _read_stream bounds each
            # native drain slice so Stop/timeout never strands worker threads.
            timeout=60,
            stop_event=stop_event,
            workspace=_sandbox_workspace(),
        )
    )
    try:
        # Let the shell spawn and enter its read loop.
        for _ in range(100):
            if mgr._sessions:
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.5)

        clicked = time.monotonic()
        stop_event.set()
        result = await asyncio.wait_for(exec_task, timeout=10)
        elapsed = time.monotonic() - clicked
    finally:
        stop_beat = True
        beat.cancel()
        if not exec_task.done():
            exec_task.cancel()
        await mgr.cleanup_all()

    assert result.get("interrupted") is True, result
    assert elapsed < 5.0, f"stop took {elapsed:.2f}s"
    assert max_gap < 1.0, f"event loop was blocked for {max_gap:.2f}s"


def test_native_drain_does_not_hold_the_session_lock():
    """is_running()/kill() stay reachable while a silent drain is waiting."""
    from encre import native_api

    session_cls = getattr(native_api, "SandboxSession", None)
    if session_cls is None:
        pytest.skip("native extension unavailable")

    argv = (
        ["powershell", "-NoProfile", "-Command", f"Start-Sleep -Seconds {6}"]
        if sys.platform == "win32"
        else ["/bin/sh", "-c", "sleep 6"]
    )
    try:
        sess, _level = session_cls.spawn(argv, None, None)
    except Exception as exc:  # pragma: no cover - platform without the shell
        pytest.skip(f"cannot spawn a silent child: {exc}")

    drained: dict[str, int] = {}

    def drain() -> None:
        drained["bytes"] = len(sess.drain_stdout(4096, 3000))

    thread = threading.Thread(target=drain)
    thread.start()
    try:
        time.sleep(0.2)
        started = time.monotonic()
        assert sess.is_running() is True
        probe = time.monotonic() - started

        started = time.monotonic()
        sess.kill()
        killed = time.monotonic() - started
    finally:
        thread.join(timeout=10)
        sess.kill()

    assert probe < 1.0, f"is_running blocked {probe:.2f}s on a waiting drain"
    assert killed < 1.0, f"kill blocked {killed:.2f}s on a waiting drain"
