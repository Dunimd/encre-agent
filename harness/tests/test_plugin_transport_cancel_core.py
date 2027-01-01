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

"""Cancelling a process-plugin tool must kill its blocked RPC worker promptly."""

import threading
import time

import pytest

from encre.plugins._transport_core import PluginToolCancelled
from encre.plugins.transport import ProcessTransport


class _BlockingStdout:
    def __init__(self) -> None:
        self.released = threading.Event()

    def readline(self) -> str:
        self.released.wait(10.0)
        return ""


class _BlockingProc:
    def __init__(self) -> None:
        self.stdin = self
        self.stdout = _BlockingStdout()
        self.stderr = self

    def write(self, _text: str) -> int:
        return len(_text)

    def flush(self) -> None:
        pass

    def kill(self) -> None:
        self.stdout.released.set()

    def wait(self, timeout: float | None = None) -> int:
        return 0


class _FakeTransport:
    def __init__(self) -> None:
        self._respawned = False
        self._was_activated = False
        self._limits = {"timeout_s": 5.0}
        self._proc = _BlockingProc()
        self.killed = False

    def _ensure_process(self) -> bool:
        return True

    def _next_id(self) -> int:
        return 1

    def _kill_process(self, reason: str = "") -> None:
        self.killed = True
        self._proc = None

    _rpc_locked = ProcessTransport._rpc_locked


def test_rpc_cancel_kills_worker_and_raises_cancelled() -> None:
    transport = _FakeTransport()
    cancel = threading.Event()
    outcome: list[BaseException] = []

    def _call() -> None:
        try:
            transport._rpc_locked("execute_tool", {"name": "slow"}, cancel_event=cancel)
        except Exception as exc:
            outcome.append(exc)

    thread = threading.Thread(target=_call)
    thread.start()
    time.sleep(0.15)
    cancel.set()
    thread.join(timeout=3.0)

    assert not thread.is_alive()
    assert transport.killed is True
    assert outcome and isinstance(outcome[0], PluginToolCancelled)


def test_rpc_pre_cancelled_never_writes_request() -> None:
    transport = _FakeTransport()
    cancel = threading.Event()
    cancel.set()

    with pytest.raises(PluginToolCancelled):
        transport._rpc_locked("execute_tool", {"name": "slow"}, cancel_event=cancel)

    assert transport.killed is False
