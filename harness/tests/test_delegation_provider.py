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

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from encre.contracts.delegation import (
    DelegationKind,
    DelegationRequest,
    DelegationResult,
    DelegationStatus,
)
from encre.delegation import DelegationEngine
from encre.delegation.a2a_provider import A2AProvider
from encre.execution import ExecutionKernel
from encre.storage.memory import MemoryStore


def _engine() -> DelegationEngine:
    kernel = ExecutionKernel(
        store=MemoryStore(),
        root="/execution",
        owner_id="test:provider:1",
        lease_seconds=60.0,
    )

    class _NeverAgent:
        async def run(self, **_kwargs):
            raise AssertionError("agent runner must not be called for provider requests")

    return DelegationEngine(_NeverAgent(), execution_kernel=kernel)


@pytest.mark.asyncio
async def test_provider_dispatch_registration_and_result() -> None:
    engine = _engine()
    seen: list[DelegationRequest] = []

    class _Provider:
        async def run(self, request: DelegationRequest) -> DelegationResult:
            seen.append(request)
            return DelegationResult(
                content="provider-ok",
                session_id="remote-context",
                status=DelegationStatus.COMPLETED,
            )

    engine.register_provider("demo", _Provider())
    result = await engine.delegate(
        DelegationRequest(
            prompt="hello",
            kind=DelegationKind.PROVIDER,
            provider="demo",
            provider_options={"x": 1},
        )
    )
    assert result.status is DelegationStatus.COMPLETED
    assert result.content == "provider-ok"
    assert result.session_id == "remote-context"
    assert len(seen) == 1 and seen[0].provider == "demo"
    assert seen[0].provider_options == {"x": 1}
    assert engine.unregister_provider("demo") is True
    assert engine.unregister_provider("demo") is False

    with pytest.raises(ValueError):
        engine.register_provider("  ", _Provider())
    with pytest.raises(TypeError):
        engine.register_provider("bad", object())


@pytest.mark.asyncio
async def test_unknown_and_builtin_a2a_provider_fail_closed() -> None:
    engine = _engine()
    missing = await engine.delegate(
        DelegationRequest(
            prompt="x",
            kind=DelegationKind.PROVIDER,
            provider="no-such-provider",
        )
    )
    assert missing.status is DelegationStatus.FAILED
    assert "Unknown subagent provider: no-such-provider" in missing.error

    no_url = await engine.delegate(
        DelegationRequest(
            prompt="x",
            kind=DelegationKind.PROVIDER,
            provider="a2a",
        )
    )
    assert no_url.status is DelegationStatus.FAILED
    assert "requires base_url" in no_url.error

    no_command = await engine.delegate(
        DelegationRequest(
            prompt="x",
            kind=DelegationKind.PROVIDER,
            provider="acp",
        )
    )
    assert no_command.status is DelegationStatus.FAILED
    assert "command" in no_command.error


def test_a2a_provider_normalizes_terminal_tasks() -> None:
    completed = A2AProvider.normalize(
        {
            "status": {
                "state": "completed",
                "message": {"parts": [{"kind": "text", "text": "status fallback"}]},
            },
            "artifacts": [{"parts": [{"kind": "text", "text": "artifact answer"}]}],
        }
    )
    assert completed.status is DelegationStatus.COMPLETED
    assert completed.content == "artifact answer"

    message_only = A2AProvider.normalize(
        {
            "status": {
                "state": "completed",
                "message": {"parts": [{"kind": "text", "text": "status answer"}]},
            }
        }
    )
    assert message_only.content == "status answer"

    history_only = A2AProvider.normalize(
        {
            "status": {"state": "completed"},
            "history": [
                {"role": "user", "parts": [{"kind": "text", "text": "old"}]},
                {"role": "agent", "parts": [{"kind": "text", "text": "final"}]},
            ],
        }
    )
    assert history_only.content == "final"

    failed = A2AProvider.normalize(
        {"status": {"state": "failed", "message": {"parts": [{"text": "boom"}]}}}
    )
    assert failed.status is DelegationStatus.FAILED
    assert failed.error == "boom"

    cancelled = A2AProvider.normalize(
        {"status": {"state": "canceled", "message": {"parts": [{"text": "stopped"}]}}}
    )
    assert cancelled.status is DelegationStatus.CANCELLED
    assert cancelled.cancelled is True

    bogus = A2AProvider.normalize(["not", "a", "task"])
    assert bogus.status is DelegationStatus.FAILED
    assert "Invalid A2A task payload" in bogus.error


@pytest.mark.asyncio
async def test_a2a_provider_run_wires_options_and_closes_client() -> None:
    clients: list[Any] = []

    class _Client:
        def __init__(self, base_url: str, **kwargs) -> None:
            self.info = {"base_url": base_url, **kwargs}
            self.closed = False
            self.last_task_id = "task-1"
            clients.append(self)

        async def send_and_wait(self, text, **kwargs):
            self.info["prompt"] = text
            self.info["wait"] = kwargs
            return {
                "status": {"state": "completed"},
                "artifacts": [{"parts": [{"kind": "text", "text": "remote answer"}]}],
            }

        async def aclose(self) -> None:
            self.closed = True

    def factory(base_url: str, *, timeout: float, auth):
        return _Client(base_url, timeout=timeout, auth=auth)

    provider = A2AProvider(client_factory=factory)
    result = await provider.run(
        DelegationRequest(
            prompt="ask remote",
            provider="a2a",
            timeout_s=12.0,
            base_url="https://remote.test",
            provider_options={"context_id": "ctx-9", "poll_interval": 0.25, "auth": {"type": "none"}},
        )
    )
    assert result.status is DelegationStatus.COMPLETED
    assert result.content == "remote answer"
    assert len(clients) == 1
    sent = clients[0]
    assert sent.info["base_url"] == "https://remote.test"
    assert sent.info["timeout"] == 12.0
    assert sent.info["prompt"] == "ask remote"
    assert sent.info["wait"]["timeout"] == 12.0
    assert sent.info["wait"]["context_id"] == "ctx-9"
    assert sent.info["wait"]["poll_interval"] == 0.25
    assert sent.closed is True


@pytest.mark.asyncio
async def test_a2a_provider_cancellation_cancels_remote_task() -> None:
    state: dict = {}

    class _Client:
        def __init__(self) -> None:
            self.last_task_id = "remote-cancel"
            self.cancelled: list[str] = []
            self.closed = False

        async def send_and_wait(self, _text, **_kwargs):
            state["started"].set()
            await asyncio.Event().wait()

        async def cancel_task(self, task_id: str):
            self.cancelled.append(task_id)
            return {}

        async def aclose(self) -> None:
            self.closed = True

    created: list[_Client] = []

    def factory(_base_url: str, *, timeout: float, auth):
        client = _Client()
        created.append(client)
        return client

    state["started"] = asyncio.Event()
    provider = A2AProvider(client_factory=factory)
    task = asyncio.create_task(
        provider.run(
            DelegationRequest(
                prompt="long",
                kind=DelegationKind.PROVIDER,
                provider="a2a",
                base_url="https://remote.test",
            )
        )
    )
    await state["started"].wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert len(created) == 1
    assert created[0].cancelled == ["remote-cancel"]
    assert created[0].closed is True
