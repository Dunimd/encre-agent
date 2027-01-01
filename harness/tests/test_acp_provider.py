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
import json
from typing import Any, Callable

import pytest

from encre.contracts.delegation import (
    DelegationKind,
    DelegationRequest,
    DelegationStatus,
)
from encre.delegation import acp_provider as acp_module
from encre.delegation.acp_provider import AcpProvider


class _FakeStdin:
    def __init__(self, process: "_FakeProcess") -> None:
        self._process = process
        self.closed = False

    def write(self, data: bytes) -> None:
        for line in data.decode("utf-8").splitlines():
            if line.strip():
                self._process.received.append(json.loads(line))
                self._process.handler(self._process, json.loads(line))

    async def drain(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True


class _FakeProcess:
    def __init__(self, handler: Callable[["_FakeProcess", dict[str, Any]], None]) -> None:
        self.handler = handler
        self.stdout = asyncio.StreamReader()
        self.stderr = asyncio.StreamReader()
        self.stdin = _FakeStdin(self)
        self.pid = 424242
        self.returncode: int | None = None
        self.killed = False
        self.received: list[dict[str, Any]] = []
        self.argv: list[str] = []
        self.cwd = ""
        self.env: dict[str, str] = {}

    def feed(self, message: dict[str, Any]) -> None:
        self.stdout.feed_data((json.dumps(message) + "\n").encode("utf-8"))

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    async def wait(self) -> int:
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


def _provider(monkeypatch, handler) -> tuple[AcpProvider, _FakeProcess]:
    proc = _FakeProcess(handler)
    monkeypatch.setattr(acp_module, "_kill_process_tree", lambda p: p.kill())

    async def factory(argv: list[str], cwd: str, env: dict[str, str]) -> _FakeProcess:
        proc.argv = argv
        proc.cwd = cwd
        proc.env = env
        return proc

    return AcpProvider(process_factory=factory), proc


def _request(**kwargs: Any) -> DelegationRequest:
    return DelegationRequest(
        prompt=str(kwargs.pop("prompt", "do the task")),
        kind=DelegationKind.PROVIDER,
        provider="acp",
        provider_options=kwargs.pop("provider_options", {}),
        **kwargs,
    )


@pytest.mark.asyncio
async def test_acp_provider_runs_prompt_and_collects_chunks(monkeypatch) -> None:
    monkeypatch.setenv("ACP_TEST_SECRET", "must-not-leak")

    def handler(proc: _FakeProcess, msg: dict[str, Any]) -> None:
        method = msg.get("method")
        if method == "initialize":
            proc.feed(
                {
                    "jsonrpc": "2.0",
                    "id": msg["id"],
                    "result": {"protocolVersion": 1},
                }
            )
        elif method == "session/new":
            proc.feed({"jsonrpc": "2.0", "id": msg["id"], "result": {"sessionId": "s-1"}})
        elif method == "session/prompt":
            proc.feed(
                {
                    "jsonrpc": "2.0",
                    "method": "session/update",
                    "params": {
                        "sessionId": "s-1",
                        "update": {
                            "sessionUpdate": "agent_message_chunk",
                            "content": {"type": "text", "text": "Hello "},
                        },
                    },
                }
            )
            proc.feed(
                {
                    "jsonrpc": "2.0",
                    "method": "session/update",
                    "params": {
                        "sessionId": "s-1",
                        "update": {
                            "sessionUpdate": "agent_thought_chunk",
                            "content": {"type": "text", "text": "thinking"},
                        },
                    },
                }
            )
            proc.feed(
                {
                    "jsonrpc": "2.0",
                    "method": "session/update",
                    "params": {
                        "sessionId": "s-1",
                        "update": {
                            "sessionUpdate": "agent_message_chunk",
                            "content": {"type": "text", "text": "world"},
                        },
                    },
                }
            )
            proc.feed(
                {"jsonrpc": "2.0", "id": msg["id"], "result": {"stopReason": "end_turn"}}
            )

    provider, proc = _provider(monkeypatch, handler)
    result = await provider.run(
        _request(
            provider_options={
                "command": ["fake-acp-agent", "--stdio"],
                "cwd": ".",
                "env": {"ACP_EXTRA": "1"},
            }
        )
    )
    assert result.status is DelegationStatus.COMPLETED
    assert result.content == "Hello world"
    assert proc.argv == ["fake-acp-agent", "--stdio"]
    assert proc.killed is True
    assert proc.env["ACP_EXTRA"] == "1"
    assert "ACP_TEST_SECRET" not in proc.env
    methods = [msg.get("method") for msg in proc.received if msg.get("method")]
    assert methods == ["initialize", "session/new", "session/prompt"]
    init = proc.received[0]
    assert init["params"]["protocolVersion"] == 1
    new = proc.received[1]
    assert new["params"]["mcpServers"] == []
    assert new["params"]["cwd"] == proc.cwd
    prompt = proc.received[2]
    assert prompt["params"]["sessionId"] == "s-1"
    assert prompt["params"]["prompt"] == [{"type": "text", "text": "do the task"}]


@pytest.mark.asyncio
async def test_acp_provider_permission_policy_and_unknown_request(monkeypatch) -> None:
    def make_handler(proc_holder: dict[str, Any]):
        def handler(proc: _FakeProcess, msg: dict[str, Any]) -> None:
            method = msg.get("method")
            if method == "initialize":
                proc.feed(
                    {
                        "jsonrpc": "2.0",
                        "id": msg["id"],
                        "result": {"protocolVersion": 1},
                    }
                )
            elif method == "session/new":
                proc.feed(
                    {"jsonrpc": "2.0", "id": msg["id"], "result": {"sessionId": "s-2"}}
                )
            elif method == "session/prompt":
                proc_holder["prompt_id"] = msg["id"]
                proc.feed(
                    {
                        "jsonrpc": "2.0",
                        "id": "agent-1",
                        "method": "session/request_permission",
                        "params": {
                            "options": [
                                {"optionId": "allow-1", "kind": "allow_once"},
                                {"optionId": "deny-1", "kind": "reject_once"},
                            ]
                        },
                    }
                )
                proc.feed(
                    {
                        "jsonrpc": "2.0",
                        "id": "agent-2",
                        "method": "fs/read_text_file",
                        "params": {"path": "/etc/passwd"},
                    }
                )
            elif msg.get("id") in {"agent-1", "agent-2"}:
                proc_holder.setdefault("replies", {})[msg["id"]] = msg
                if len(proc_holder.get("replies", {})) == 2:
                    proc.feed(
                        {
                            "jsonrpc": "2.0",
                            "id": proc_holder["prompt_id"],
                            "result": {"stopReason": "end_turn"},
                        }
                    )

        return handler

    for policy, request_mode, expected_option in (
        ("deny", "", "deny-1"),
        ("allow", "", "allow-1"),
        ("", "bypass", "allow-1"),
    ):
        holder: dict[str, Any] = {}
        provider, proc = _provider(monkeypatch, make_handler(holder))
        options: dict[str, Any] = {"command": ["fake-acp-agent"]}
        if policy:
            options["permission_policy"] = policy
        result = await provider.run(_request(provider_options=options, permission_mode=request_mode))
        assert result.status is DelegationStatus.COMPLETED
        replies = holder["replies"]
        assert replies["agent-1"]["result"]["outcome"] == {
            "outcome": "selected",
            "optionId": expected_option,
        }
        assert replies["agent-2"]["error"]["code"] == -32601


@pytest.mark.asyncio
async def test_acp_provider_permission_handler_and_fallback(monkeypatch) -> None:
    seen: list[dict[str, Any]] = []

    async def handler(params: dict[str, Any]) -> str:
        seen.append(params)
        return "allow_once"

    def make_handler(holder: dict[str, Any]):
        def agent(proc: _FakeProcess, msg: dict[str, Any]) -> None:
            method = msg.get("method")
            if method == "initialize":
                proc.feed(
                    {"jsonrpc": "2.0", "id": msg["id"], "result": {"protocolVersion": 1}}
                )
            elif method == "session/new":
                proc.feed(
                    {"jsonrpc": "2.0", "id": msg["id"], "result": {"sessionId": "s-h"}}
                )
            elif method == "session/prompt":
                holder["prompt_id"] = msg["id"]
                proc.feed(
                    {
                        "jsonrpc": "2.0",
                        "id": "perm-h",
                        "method": "session/request_permission",
                        "params": {
                            "options": [
                                {"optionId": "allow-once", "kind": "allow_once"},
                                {"optionId": "reject-once", "kind": "reject_once"},
                            ]
                        },
                    }
                )
            elif msg.get("id") == "perm-h":
                holder["reply"] = msg
                proc.feed(
                    {
                        "jsonrpc": "2.0",
                        "id": holder["prompt_id"],
                        "result": {"stopReason": "end_turn"},
                    }
                )

        return agent

    holder: dict[str, Any] = {}
    proc = _FakeProcess(make_handler(holder))
    monkeypatch.setattr(acp_module, "_kill_process_tree", lambda p: p.kill())

    async def factory(argv: list[str], cwd: str, env: dict[str, str]) -> _FakeProcess:
        return proc

    result = await AcpProvider(
        process_factory=factory,
        permission_handler=handler,
    ).run(_request(provider_options={"command": ["agent"]}))
    assert result.status is DelegationStatus.COMPLETED
    assert seen and seen[0]["options"][0]["optionId"] == "allow-once"
    assert holder["reply"]["result"]["outcome"] == {
        "outcome": "selected",
        "optionId": "allow-once",
    }

    holder2: dict[str, Any] = {}
    proc2 = _FakeProcess(make_handler(holder2))
    monkeypatch.setattr(acp_module, "_kill_process_tree", lambda p: p.kill())

    async def factory2(argv: list[str], cwd: str, env: dict[str, str]) -> _FakeProcess:
        return proc2

    result2 = await AcpProvider(process_factory=factory2).run(
        _request(
            provider_options={
                "command": ["agent"],
                "permission_handler": lambda _params: None,
            }
        )
    )
    assert result2.status is DelegationStatus.COMPLETED
    assert holder2["reply"]["result"]["outcome"] == {
        "outcome": "selected",
        "optionId": "reject-once",
    }


@pytest.mark.asyncio
async def test_acp_provider_errors_cancel_and_timeout(monkeypatch) -> None:
    missing = await AcpProvider().run(_request(provider_options={}))
    assert missing.status is DelegationStatus.FAILED
    assert "command" in missing.error

    def error_handler(proc: _FakeProcess, msg: dict[str, Any]) -> None:
        if msg.get("method") == "initialize":
            proc.feed(
                {"jsonrpc": "2.0", "id": msg["id"], "result": {"protocolVersion": 1}}
            )
        elif msg.get("method") == "session/new":
            proc.feed(
                {
                    "jsonrpc": "2.0",
                    "id": msg["id"],
                    "error": {"code": -32602, "message": "cwd rejected"},
                }
            )

    provider, proc = _provider(monkeypatch, error_handler)
    failed = await provider.run(_request(provider_options={"command": ["agent"]}))
    assert failed.status is DelegationStatus.FAILED
    assert "cwd rejected" in failed.error
    assert proc.killed is True

    def cancelled_handler(proc: _FakeProcess, msg: dict[str, Any]) -> None:
        if msg.get("method") == "initialize":
            proc.feed(
                {"jsonrpc": "2.0", "id": msg["id"], "result": {"protocolVersion": 1}}
            )
        elif msg.get("method") == "session/new":
            proc.feed(
                {"jsonrpc": "2.0", "id": msg["id"], "result": {"sessionId": "s-3"}}
            )
        elif msg.get("method") == "session/prompt":
            proc.feed(
                {"jsonrpc": "2.0", "id": msg["id"], "result": {"stopReason": "cancelled"}}
            )

    provider, _proc = _provider(monkeypatch, cancelled_handler)
    cancelled = await provider.run(_request(provider_options={"command": ["agent"]}))
    assert cancelled.status is DelegationStatus.CANCELLED
    assert cancelled.cancelled is True

    def silent_handler(proc: _FakeProcess, msg: dict[str, Any]) -> None:
        if msg.get("method") == "initialize":
            return None
        return None

    provider, proc = _provider(monkeypatch, silent_handler)
    timed_out = await provider.run(
        _request(provider_options={"command": ["agent"]}, timeout_s=0.02)
    )
    assert timed_out.status is DelegationStatus.FAILED
    assert "timed out" in timed_out.error
    assert proc.killed is True

    prompt_seen = asyncio.Event()

    def hanging_handler(proc: _FakeProcess, msg: dict[str, Any]) -> None:
        if msg.get("method") == "initialize":
            proc.feed(
                {"jsonrpc": "2.0", "id": msg["id"], "result": {"protocolVersion": 1}}
            )
        elif msg.get("method") == "session/new":
            proc.feed(
                {"jsonrpc": "2.0", "id": msg["id"], "result": {"sessionId": "s-4"}}
            )
        elif msg.get("method") == "session/prompt":
            prompt_seen.set()

    provider, proc = _provider(monkeypatch, hanging_handler)
    task = asyncio.create_task(
        provider.run(_request(provider_options={"command": ["agent"]}))
    )
    await asyncio.wait_for(prompt_seen.wait(), timeout=1.0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert proc.killed is True
    cancel_notices = [
        msg
        for msg in proc.received
        if msg.get("method") == "session/cancel"
        and msg.get("params", {}).get("sessionId") == "s-4"
    ]
    assert len(cancel_notices) == 1
