#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.

from __future__ import annotations

"""Agent Client Protocol (ACP) stdio adapter tests.

Drive :class:`encre_agent.acp.AcpServer` through its real JSON-RPC request /
notification / response paths: initialization negotiation, session creation,
streaming prompt updates, permission round-trips, cancel, and error handling.
"""

import asyncio
import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from encre.config import EncreConfig
from encre.utils.types import (
    BackendFinish,
    BackendText,
    Finish,
    PermissionRequest,
    TextDelta,
    ThinkingDelta,
    ToolCallStart,
    ToolResult,
)
from encre_agent.acp import (
    ACP_PROTOCOL_VERSION,
    AcpServer,
    _stop_reason,
)


class _FakeLoop:
    def __init__(self) -> None:
        self.resolved: list[tuple[bool, bool]] = []

    def resolve_permission(self, decision: bool, remember: bool = False) -> None:
        self.resolved.append((decision, remember))


class _FakeSDK:
    def __init__(self, *, script: str = "simple") -> None:
        self.config = EncreConfig()
        self.loop = _FakeLoop()
        self.script = script
        self.cancelled = False
        self.closed = False
        self.prompts: list[str] = []

    async def run(self, prompt: str, *args, **kwargs):
        self.prompts.append(prompt)
        if self.script == "permission":
            yield TextDelta("checking permissions")
            yield PermissionRequest(tool_name="bash", reason="run tests")
            while not self.loop.resolved:
                await asyncio.sleep(0.01)
            yield ToolCallStart(name="bash", id="call-1")
            yield ToolResult(id="call-1", content="ok", is_error=False)
            yield Finish(reason="stop")
        elif self.script == "cancel":
            yield ThinkingDelta("thinking...")
            while not self.cancelled:
                await asyncio.sleep(0.01)
            yield Finish(reason="cancelled")
        else:
            yield ToolCallStart(name="file_read", id="call-2")
            yield ToolCallStart(name="bash", id="call-3")
            yield ToolResult(id="call-2", content="x" * 10, is_error=False)
            yield ToolResult(id="call-3", content="boom", is_error=True)
            yield TextDelta("hello ")
            yield TextDelta("world")
            yield Finish(reason="stop")

    def cancel(self) -> None:
        self.cancelled = True

    async def aclose(self) -> None:
        self.closed = True


def _make_server(script: str = "simple"):
    out = io.StringIO()
    sdks: list[_FakeSDK] = []

    def factory(config):
        sdk = _FakeSDK(script=script)
        sdk.config = config
        sdks.append(sdk)
        return sdk

    server = AcpServer(stdin=io.StringIO(), stdout=out, sdk_factory=factory)
    return server, out, sdks


def _lines(out: io.StringIO) -> list[dict]:
    return [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]


async def _init(server: AcpServer, req_id: int = 1) -> dict:
    await server.handle_message({
        "jsonrpc": "2.0",
        "id": req_id,
        "method": "initialize",
        "params": {"protocolVersion": 1, "clientCapabilities": {}},
    })
    return _lines(server._stdout)[-1]


async def _new_session(server: AcpServer, req_id: int, tmp_path: Path) -> str:
    await server.handle_message({
        "jsonrpc": "2.0",
        "id": req_id,
        "method": "session/new",
        "params": {"cwd": str(tmp_path), "mcpServers": []},
    })
    reply = _lines(server._stdout)[-1]
    assert "result" in reply, reply
    return reply["result"]["sessionId"]


async def test_initialize_negotiates_v1_and_reports_capabilities():
    server, out, _ = _make_server()
    reply = await _init(server)
    result = reply["result"]
    assert result["protocolVersion"] == ACP_PROTOCOL_VERSION
    assert result["agentInfo"]["name"] == "encre-agent"
    assert result["agentCapabilities"]["loadSession"] is False
    assert result["authMethods"] == []


async def test_initialize_rejects_unsupported_version_and_bad_types():
    server, _, _ = _make_server()
    await server.handle_message({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": 0},
    })
    reply = _lines(server._stdout)[-1]
    assert reply["error"]["code"] == -32022
    assert reply["error"]["data"]["supported"] == [1]

    await server.handle_message({
        "jsonrpc": "2.0", "id": 2, "method": "initialize",
        "params": {"protocolVersion": "1"},
    })
    reply = _lines(server._stdout)[-1]
    assert reply["error"]["code"] == -32602


async def test_requests_before_initialize_are_rejected():
    server, _, _ = _make_server()
    await server.handle_message({
        "jsonrpc": "2.0", "id": 1, "method": "session/new",
        "params": {"cwd": "C:/tmp"},
    })
    reply = _lines(server._stdout)[-1]
    assert reply["error"]["code"] == -32600


async def test_session_new_requires_absolute_cwd(tmp_path: Path):
    server, _, _ = _make_server()
    await _init(server)
    await server.handle_message({
        "jsonrpc": "2.0", "id": 2, "method": "session/new",
        "params": {"cwd": "relative/path"},
    })
    reply = _lines(server._stdout)[-1]
    assert reply["error"]["code"] == -32602


async def test_prompt_streams_updates_and_returns_stop_reason(tmp_path: Path):
    server, out, sdks = _make_server()
    await _init(server)
    session_id = await _new_session(server, 2, tmp_path)
    assert sdks[0].config.workspace == str(tmp_path)

    await server.handle_message({
        "jsonrpc": "2.0", "id": 3, "method": "session/prompt",
        "params": {"sessionId": session_id, "prompt": [{"type": "text", "text": "hi"}]},
    })

    messages = _lines(out)
    prompt_reply = messages[-1]
    assert prompt_reply["id"] == 3
    assert prompt_reply["result"]["stopReason"] == "end_turn"

    updates = [m["params"]["update"] for m in messages if m.get("method") == "session/update"]
    kinds = [u["sessionUpdate"] for u in updates]
    assert kinds.count("agent_message_chunk") == 2
    assert kinds.count("tool_call") == 2
    updates_by_id = {
        u["toolCallId"]: u
        for u in updates
        if u["sessionUpdate"] == "tool_call_update"
    }
    assert updates_by_id["call-2"]["status"] == "completed"
    assert updates_by_id["call-3"]["status"] == "failed"
    tool_call = next(u for u in updates if u["sessionUpdate"] == "tool_call")
    assert tool_call["kind"] == "read"
    assert any(
        u.get("kind") == "execute" and u.get("status") == "in_progress"
        for u in updates
        if u["sessionUpdate"] == "tool_call"
    )


async def test_prompt_round_trips_permission_request(tmp_path: Path):
    server, out, sdks = _make_server("permission")
    await _init(server)
    session_id = await _new_session(server, 2, tmp_path)

    prompt_task = asyncio.create_task(server.handle_message({
        "jsonrpc": "2.0", "id": 3, "method": "session/prompt",
        "params": {"sessionId": session_id, "prompt": [{"type": "text", "text": "run"}]},
    }))

    perm_request = None
    for _ in range(100):
        await asyncio.sleep(0.01)
        for message in _lines(out):
            if message.get("method") == "session/request_permission":
                perm_request = message
                break
        if perm_request is not None:
            break
    assert perm_request is not None
    assert perm_request["params"]["sessionId"] == session_id
    assert [o["kind"] for o in perm_request["params"]["options"]] == [
        "allow_once", "allow_always", "reject_once", "reject_always",
    ]
    assert perm_request["params"]["toolCall"]["title"] == "bash"

    await server.handle_message({
        "jsonrpc": "2.0",
        "id": perm_request["id"],
        "result": {"outcome": {"outcome": "selected", "optionId": "allow-always"}},
    })
    await prompt_task

    assert sdks[0].loop.resolved == [(True, True)]
    reply = _lines(out)[-1]
    assert reply["id"] == 3
    assert reply["result"]["stopReason"] == "end_turn"


async def test_session_cancel_stops_inflight_turn(tmp_path: Path):
    server, out, sdks = _make_server("cancel")
    await _init(server)
    session_id = await _new_session(server, 2, tmp_path)

    prompt_task = asyncio.create_task(server.handle_message({
        "jsonrpc": "2.0", "id": 3, "method": "session/prompt",
        "params": {"sessionId": session_id, "prompt": [{"type": "text", "text": "wait"}]},
    }))
    await asyncio.sleep(0.05)
    await server.handle_message({
        "jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": session_id},
    })
    await prompt_task

    assert sdks[0].cancelled is True
    reply = _lines(out)[-1]
    assert reply["result"]["stopReason"] == "cancelled"


async def test_unknown_method_and_bad_json_errors():
    server, out, _ = _make_server()
    await _init(server)
    await server.handle_message({
        "jsonrpc": "2.0", "id": 2, "method": "does/not/exist", "params": {},
    })
    reply = _lines(out)[-1]
    assert reply["error"]["code"] == -32601

    assert server._parse_line("{not json") is None
    last = _lines(out)[-1]
    assert last["error"]["code"] == -32700


async def test_real_sdk_prompt_end_to_end(tmp_path: Path):
    """The adapter drives a real EncreSDK session (scripted backend)."""
    from encre.backends.base import BaseBackend
    from encre.sdk import EncreSDK

    class _ScriptedBackend(BaseBackend):
        async def chat(self, *args, **kwargs):
            yield BackendText(text="real answer")
            yield BackendFinish(reason="stop", usage={"input_tokens": 4, "output_tokens": 2})

        def supports_tool_calling(self) -> bool:
            return True

        def context_window_size(self) -> int:
            return 200_000

    out = io.StringIO()
    config = EncreConfig(
        model="acp-model", backend_type="openai", permission_mode="bypass",
        log_level="ERROR", enable_prompt_caching=False,
    )
    server = AcpServer(
        config,
        stdout=out,
        sdk_factory=lambda cfg: EncreSDK.from_config(cfg, register_builtins=False),
    )
    await _init(server)
    with patch("encre.loop.create_backend", return_value=_ScriptedBackend()):
        session_id = await _new_session(server, 2, tmp_path)
        await server.handle_message({
            "jsonrpc": "2.0", "id": 3, "method": "session/prompt",
            "params": {"sessionId": session_id, "prompt": [{"type": "text", "text": "say hi"}]},
        })
    messages = _lines(out)
    reply = messages[-1]
    assert reply["id"] == 3
    assert reply["result"]["stopReason"] == "end_turn"
    chunks = [
        m["params"]["update"]["content"]["text"]
        for m in messages
        if m.get("method") == "session/update"
        and m["params"]["update"]["sessionUpdate"] == "agent_message_chunk"
    ]
    assert "".join(chunks) == "real answer"


@pytest.mark.parametrize(
    ("finish_reason", "stop_reason"),
    [
        ("stop", "end_turn"),
        ("max_tokens", "max_tokens"),
        ("length", "max_tokens"),
        ("cancelled", "cancelled"),
        ("content_filter", "refusal"),
    ],
)
def test_stop_reason_mapping(finish_reason: str, stop_reason: str):
    assert _stop_reason(finish_reason) == stop_reason
