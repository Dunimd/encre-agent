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

"""Offline core tests for modern MCP client capabilities.

Covers:
- Streamable HTTP session headers (Mcp-Session-Id, MCP-Protocol-Version), DELETE
  session teardown (best-effort), JSON and SSE responses (multi-line data,
  event/id fields, Last-Event-ID pass-through and tracking)
- Legal client capabilities in initialize (roots/elicitation/sampling, no
  server-only tools/resources/prompts)
- Bearer auth (token strictly from env) and OAuth2 client_credentials (async
  token fetch, env-only secret, token cache with expiry skew) plus 401
  refresh-and-retry-once
- Server->client JSON-RPC requests over stdio and Streamable HTTP SSE:
  elicitation/create (callback accept, decline when missing or on error),
  roots/list (configured roots and on_roots_list hook), sampling/createMessage
  (callback result or JSON-RPC -32601 error), and ordinary id-only responses.

All HTTP traffic goes through ``httpx.MockTransport`` and stdio through in-memory
fake stream objects -- no real network connections or subprocesses are spawned.
"""


import asyncio
import json
import os
import urllib.parse
from typing import Any

import httpx
import pytest

from encre.tools import _mcp_transport as base_transport
from encre.tools.mcp import (
    MCP_PROTOCOL_VERSION,
    MCPClient,
    MCPError,
    HttpTransport,
    StdioTransport,
)
from encre.tools.mcp_manager import MCPServerSpec

SERVER_URL = "https://mcp.test/mcp"
TOKEN_URL = "https://oauth.test/token"


def _hdr(headers: Any, name: str) -> str | None:
    for k, v in dict(headers).items():
        if str(k).lower() == name.lower():
            return str(v)
    return None


def _json_response(rpc_id: Any, result: dict[str, Any], **extra_headers: str) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"Content-Type": "application/json", **extra_headers},
        json={"jsonrpc": "2.0", "id": rpc_id, "result": result},
    )


def _init_result(protocol_version: str = MCP_PROTOCOL_VERSION) -> dict[str, Any]:
    return {
        "protocolVersion": protocol_version,
        "capabilities": {"tools": {}, "resources": {}},
        "serverInfo": {"name": "mock-mcp-server", "version": "1.0.0"},
    }


def _make_client(
    handler: Any,
    *,
    client_kwargs: dict[str, Any] | None = None,
    transport_kwargs: dict[str, Any] | None = None,
) -> tuple[MCPClient, httpx.AsyncClient]:
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    t_kwargs = dict(transport_kwargs or {})
    t_kwargs["http_client"] = http_client
    transport = HttpTransport(SERVER_URL, **t_kwargs)
    client = MCPClient(transport, **(client_kwargs or {}))
    return client, http_client


# ──────────────────────────────────────────────────────────────────────
# 1. Streamable HTTP session headers, capabilities, JSON + SSE, DELETE
# ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_streamable_http_session_headers_and_delete():
    calls: list[tuple[str, dict[str, str], dict[str, Any] | None]] = []

    async def handler(req: httpx.Request) -> httpx.Response:
        body_bytes = await req.aread()
        body = json.loads(body_bytes) if body_bytes else None
        calls.append((req.method, dict(req.headers), body))
        if req.method == "DELETE":
            return httpx.Response(200, content=b"")
        method = (body or {}).get("method")
        if method == "initialize":
            # Lowercase header name on purpose to verify case-insensitive lookup.
            return _json_response(body["id"], _init_result(), **{"mcp-session-id": "sess-ABC-123"})
        if method == "notifications/initialized":
            return httpx.Response(202, content=b"")
        if method == "tools/list":
            return _json_response(body["id"], {"tools": [{"name": "echo", "inputSchema": {"type": "object"}}]})
        raise AssertionError(f"unexpected request: {method}")

    client, http_client = _make_client(handler)
    async with http_client:
        result = await client.initialize()
        assert result["serverInfo"]["name"] == "mock-mcp-server"
        tools = await client.list_tools()
        assert tools[0]["name"] == "echo"
        await client.close()

    init_call = calls[0]
    assert init_call[0] == "POST"
    init_params = init_call[2]["params"]
    caps = init_params["capabilities"]
    assert "roots" in caps
    for server_only in ("tools", "resources", "prompts"):
        assert server_only not in caps
    assert init_params["protocolVersion"] == MCP_PROTOCOL_VERSION

    # Subsequent POSTs and the DELETE must carry session + protocol version headers.
    post_and_delete = [c for c in calls[1:] if c[0] in ("POST", "DELETE")]
    assert [c[0] for c in post_and_delete].count("DELETE") == 1
    for method, headers, _body in post_and_delete:
        assert _hdr(headers, "Mcp-Session-Id") == "sess-ABC-123", (method, headers)
        assert _hdr(headers, "MCP-Protocol-Version") == MCP_PROTOCOL_VERSION


@pytest.mark.asyncio
async def test_session_delete_failure_is_swallowed():
    async def handler(req: httpx.Request) -> httpx.Response:
        if req.method == "DELETE":
            raise httpx.ConnectError("connection lost during DELETE", request=req)
        body = json.loads(await req.aread())
        if body.get("method") == "initialize":
            return _json_response(body["id"], _init_result(), **{"Mcp-Session-Id": "sess-del-fail"})
        return httpx.Response(202, content=b"")

    client, http_client = _make_client(handler)
    async with http_client:
        await client.initialize()
        # Must not raise even though DELETE fails on the wire.
        await client.close()
    assert client.is_initialized is False


@pytest.mark.asyncio
async def test_capabilities_and_negotiated_protocol_version():
    init_bodies: list[dict[str, Any]] = []
    later_posts: list[tuple[dict[str, str], dict[str, Any] | None]] = []

    async def handler(req: httpx.Request) -> httpx.Response:
        raw = await req.aread()
        body = json.loads(raw) if raw else None
        if body and body.get("method") == "initialize":
            init_bodies.append(body)
            # Server negotiates an older supported protocol version.
            return _json_response(body["id"], _init_result("2025-03-26"), **{"Mcp-Session-Id": "s-neg"})
        later_posts.append((dict(req.headers), body))
        if body and body.get("method") == "tools/list":
            return _json_response(body["id"], {"tools": []})
        return httpx.Response(202, content=b"")

    client, http_client = _make_client(
        handler,
        client_kwargs={"on_elicitation": lambda p: {"action": "accept"}, "on_sampling": lambda p: {}},
    )
    async with http_client:
        await client.initialize()
        await client.list_tools()
        await client.close()

    caps = init_bodies[0]["params"]["capabilities"]
    assert "roots" in caps and "elicitation" in caps and "sampling" in caps
    assert not ({"tools", "resources", "prompts"} & caps.keys())
    # Subsequent POSTs use the negotiated protocol version, session id attached.
    list_post = next(h for h, b in later_posts if b and b.get("method") == "tools/list")
    assert _hdr(list_post, "MCP-Protocol-Version") == "2025-03-26"
    assert _hdr(list_post, "Mcp-Session-Id") == "s-neg"


@pytest.mark.asyncio
async def test_sse_multi_line_data_and_last_event_id():
    sse_headers: list[dict[str, str]] = []
    call_count = 0

    async def handler(req: httpx.Request) -> httpx.Response:
        nonlocal call_count
        raw = await req.aread()
        body = json.loads(raw) if raw else None
        if body and body.get("method") == "initialize":
            sse_headers.append(dict(req.headers))
            return _json_response(body["id"], _init_result())
        if body and body.get("method") == "notifications/initialized":
            return httpx.Response(202, content=b"")
        if body and body.get("method") == "tools/call":
            call_count += 1
            sse_headers.append(dict(req.headers))
            if call_count == 1:
                # Multi-line data + event/id fields + comment line; SSE id must become
                # Last-Event-ID on subsequent POSTs. Note data: without space too.
                sse = (
                    ": keep-alive\n"
                    "id: evt-42\n"
                    "event: message\n"
                    'data: {"jsonrpc":"2.0",\n'
                    f'data: "id": {body["id"]},\n'
                    'data: "result": {"content": [{"type": "text", "text": "multi"}]}}\n'
                    "\n"
                )
            else:
                # No space after data: colon; also chunk JSON across data lines mid-key.
                sse = (
                    f"data:{{\"jsonrpc\":\"2.0\",\"id\":{body['id']},\n"
                    'data:"result":{"content":[{"type":"text","text":"ok2"}]}}\n\n'
                )
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, content=sse.encode())
        raise AssertionError("unexpected request")

    client, http_client = _make_client(handler, transport_kwargs={"last_event_id": "evt-0"})
    async with http_client:
        await client.initialize()
        out1 = await client.call_tool("a")
        out2 = await client.call_tool("b")
        await client.close()

    assert out1 == [{"type": "text", "text": "multi"}]
    assert out2 == [{"type": "text", "text": "ok2"}]
    first_tool_headers = sse_headers[1]
    assert _hdr(first_tool_headers, "Last-Event-ID") == "evt-0"
    second_tool_headers = sse_headers[2]
    assert _hdr(second_tool_headers, "Last-Event-ID") == "evt-42"


# ──────────────────────────────────────────────────────────────────────
# 2. Bearer / OAuth2 auth and 401 refresh-and-retry-once
# ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("auth_cfg", [
    {"type": "bearer", "token_env": "CORE_BEARER_ENV"},
    "CORE_BEARER_ENV",
])
async def test_bearer_token_from_env(monkeypatch: pytest.MonkeyPatch, auth_cfg: Any):
    monkeypatch.setenv("CORE_BEARER_ENV", "bearer-tok-from-env")
    auth_headers: list[str | None] = []

    async def handler(req: httpx.Request) -> httpx.Response:
        auth_headers.append(_hdr(req.headers, "Authorization"))
        raw = await req.aread()
        body = json.loads(raw) if raw else {}
        if body.get("method") == "initialize":
            return _json_response(body["id"], _init_result())
        if body.get("method") == "tools/list":
            return _json_response(body["id"], {"tools": []})
        return httpx.Response(202, content=b"")

    client, http_client = _make_client(handler, transport_kwargs={"auth": auth_cfg, "server_name": "bearer-srv"})
    async with http_client:
        await client.initialize()
        await client.list_tools()
        await client.close()

    assert len(auth_headers) >= 3
    assert all(h == "Bearer bearer-tok-from-env" for h in auth_headers)


@pytest.mark.asyncio
async def test_default_bearer_env_name_via_mcp_server_spec(monkeypatch: pytest.MonkeyPatch):
    # Default env name is MCP_<SERVER>_TOKEN when token_env is omitted.
    monkeypatch.setenv("MCP_REMOTE_PROD_TOKEN", "default-env-tok")
    seen_auth: list[str | None] = []

    async def handler(req: httpx.Request) -> httpx.Response:
        seen_auth.append(_hdr(req.headers, "Authorization"))
        raw = await req.aread()
        body = json.loads(raw) if raw else {}
        if body.get("method") == "initialize":
            return _json_response(body["id"], _init_result())
        return httpx.Response(202, content=b"")

    spec = MCPServerSpec.from_dict(
        "remote-prod",
        {"url": SERVER_URL, "auth": {"type": "bearer"}},
    )
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    async with http_client:
        transport = spec.build_transport()
        transport._injected_client = http_client
        transport._owns_client = False
        client = MCPClient(transport)
        await client.initialize()
        await client.close()

    assert seen_auth and all(a == "Bearer default-env-tok" for a in seen_auth)


@pytest.mark.asyncio
async def test_oauth2_client_credentials_fetch_cache_and_secret_from_env(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    monkeypatch.setenv("OAUTH_SECRET_ENV", "top-secret-value-999")
    monkeypatch.setenv("OAUTH_CLIENT_ID_ENV", "client-abc")
    token_calls = 0
    mcp_auth_headers: list[str | None] = []
    token_content_types: list[str | None] = []

    async def handler(req: httpx.Request) -> httpx.Response:
        nonlocal token_calls
        raw = await req.aread()
        if str(req.url) == TOKEN_URL:
            token_calls += 1
            token_content_types.append(_hdr(req.headers, "Content-Type"))
            form = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}
            assert form["grant_type"] == "client_credentials"
            assert form["client_id"] == "client-abc"
            assert form["client_secret"] == "top-secret-value-999"
            assert form["scope"] == "read write"
            return httpx.Response(
                200,
                headers={"Content-Type": "application/json"},
                json={"access_token": "oauth-access-1", "token_type": "Bearer", "expires_in": 3600},
            )
        mcp_auth_headers.append(_hdr(req.headers, "Authorization"))
        body = json.loads(raw) if raw else {}
        if body.get("method") == "initialize":
            return _json_response(body["id"], _init_result())
        if body.get("method") == "tools/list":
            return _json_response(body["id"], {"tools": []})
        return httpx.Response(202, content=b"")

    auth = {
        "type": "oauth2",
        "grant_type": "client_credentials",
        "token_url": TOKEN_URL,
        "client_id_env": "OAUTH_CLIENT_ID_ENV",
        "client_secret_env": "OAUTH_SECRET_ENV",
        "scope": "read write",
    }
    client, http_client = _make_client(handler, transport_kwargs={"auth": auth, "timeout": 10.0})
    with caplog.at_level("DEBUG"):
        async with http_client:
            await client.initialize()
            await client.list_tools()
            await client.close()

    assert token_calls == 1, "OAuth2 token must be cached across requests"
    assert token_content_types == ["application/x-www-form-urlencoded"]
    assert mcp_auth_headers and all(h == "Bearer oauth-access-1" for h in mcp_auth_headers)
    assert "top-secret-value-999" not in caplog.text


@pytest.mark.asyncio
async def test_oauth2_401_refresh_and_retry_once():
    token_calls = 0
    init_auth_attempts: list[str | None] = []

    async def handler(req: httpx.Request) -> httpx.Response:
        nonlocal token_calls
        raw = await req.aread()
        if str(req.url) == TOKEN_URL:
            token_calls += 1
            return httpx.Response(200, json={"access_token": f"oauth-tok-{token_calls}", "expires_in": 3600})

        body = json.loads(raw) if raw else {}
        if body.get("method") == "initialize":
            init_auth_attempts.append(_hdr(req.headers, "Authorization"))
            if len(init_auth_attempts) == 1:
                return httpx.Response(401, json={"error": "expired_token"})
            return _json_response(body["id"], _init_result())
        return httpx.Response(202, content=b"")

    auth = {
        "type": "client_credentials",
        "token_url": TOKEN_URL,
        "client_id": "cid",
        "client_secret_env": "OAUTH_401_SECRET",
    }
    os.environ["OAUTH_401_SECRET"] = "s3cr3t"
    try:
        client, http_client = _make_client(handler, transport_kwargs={"auth": auth})
        async with http_client:
            await client.initialize()
            await client.close()
    finally:
        os.environ.pop("OAUTH_401_SECRET", None)

    assert init_auth_attempts == ["Bearer oauth-tok-1", "Bearer oauth-tok-2"]
    assert token_calls == 2


@pytest.mark.asyncio
async def test_bearer_401_retry_once_reads_rotated_env_token(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ROTATING_BEARER", "tok-old")
    seen: list[str | None] = []

    async def handler(req: httpx.Request) -> httpx.Response:
        raw = await req.aread()
        body = json.loads(raw) if raw else {}
        if body.get("method") == "initialize":
            seen.append(_hdr(req.headers, "Authorization"))
            if len(seen) == 1:
                monkeypatch.setenv("ROTATING_BEARER", "tok-new")
                return httpx.Response(401, content=b"")
            return _json_response(body["id"], _init_result())
        return httpx.Response(202, content=b"")

    client, http_client = _make_client(handler, transport_kwargs={"auth": "ROTATING_BEARER"})
    async with http_client:
        await client.initialize()
        await client.close()

    assert seen == ["Bearer tok-old", "Bearer tok-new"]


@pytest.mark.asyncio
async def test_401_persistent_failure_retries_at_most_once(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STUCK_TOKEN", "tok-stuck")
    attempts = 0

    async def handler(req: httpx.Request) -> httpx.Response:
        nonlocal attempts
        raw = await req.aread()
        body = json.loads(raw) if raw else {}
        if body.get("method") == "initialize":
            attempts += 1
            return httpx.Response(401, content=b"unauthorized")
        return httpx.Response(202, content=b"")

    client, http_client = _make_client(handler, transport_kwargs={"auth": "STUCK_TOKEN"})
    async with http_client:
        with pytest.raises(MCPError):
            await client.initialize()
        await client.close()

    assert attempts == 2


# ──────────────────────────────────────────────────────────────────────
# 3. Server->client reverse requests over stdio
# ──────────────────────────────────────────────────────────────────────


class FakeStdin:
    """Captures newline-delimited JSON-RPC bytes written by the client."""

    def __init__(self, on_line: Any = None) -> None:
        self._buf = b""
        self.messages: list[dict[str, Any]] = []
        self._on_line = on_line

    def write(self, data: bytes) -> None:
        self._buf += data
        while b"\n" in self._buf:
            line, self._buf = self._buf.split(b"\n", 1)
            line = line.strip()
            if line:
                msg = json.loads(line.decode("utf-8"))
                self.messages.append(msg)
                if self._on_line is not None:
                    self._on_line(msg)

    async def drain(self) -> None:
        await asyncio.sleep(0)


class FakeStdout:
    """In-memory async byte stream fed by the simulated server."""

    def __init__(self) -> None:
        self._buf = bytearray()
        self._event = asyncio.Event()
        self._eof = False

    def feed(self, data: bytes) -> None:
        self._buf.extend(data)
        self._event.set()

    def feed_message(self, msg: dict[str, Any]) -> None:
        self.feed((json.dumps(msg) + "\n").encode("utf-8"))

    def close(self) -> None:
        self._eof = True
        self._event.set()

    async def read(self, n: int = -1) -> bytes:
        while not self._buf:
            if self._eof:
                return b""
            self._event.clear()
            await self._event.wait()
        chunk = bytes(self._buf[:n if n > 0 else len(self._buf)])
        del self._buf[: len(chunk)]
        return chunk


class FakeStdioProcess:
    def __init__(self, on_stdin_line: Any = None) -> None:
        self.stdin = FakeStdin(on_line=on_stdin_line)
        self.stdout = FakeStdout()
        self.stderr = FakeStdout()
        self.returncode: int | None = None
        self.pid = 43210
        self._terminated = False

    def terminate(self) -> None:
        self._terminated = True
        self.returncode = 0
        self.stdout.close()

    def kill(self) -> None:
        self.returncode = -9
        self.stdout.close()

    async def wait(self) -> int:
        while self.returncode is None:
            await asyncio.sleep(0.005)
        return self.returncode


def _stdio_client(
    monkeypatch: pytest.MonkeyPatch,
    proc_factory: Any,
    **client_kwargs: Any,
) -> MCPClient:
    async def fake_exec(*args: Any, **kwargs: Any) -> FakeStdioProcess:
        proc = proc_factory()
        fake_exec.last_proc = proc  # type: ignore[attr-defined]
        return proc

    monkeypatch.setattr(base_transport, "create_subprocess_exec", fake_exec)
    transport = StdioTransport("fake-mcp-server")
    return MCPClient(transport, **client_kwargs)


async def _wait_for_stdin_responses(proc: FakeStdioProcess, ids: list[Any], timeout: float = 2.0) -> dict[Any, dict[str, Any]]:
    async def _poll() -> dict[Any, dict[str, Any]]:
        while True:
            found = {
                m["id"]: m for m in proc.stdin.messages
                if "method" not in m and m.get("id") in ids
            }
            if len(found) == len(ids):
                return found
            await asyncio.sleep(0.01)

    return await asyncio.wait_for(_poll(), timeout=timeout)


@pytest.mark.asyncio
async def test_stdio_reverse_requests_callbacks_and_sampling_unsupported(monkeypatch: pytest.MonkeyPatch):
    def on_client_msg(msg: dict[str, Any]) -> None:
        if msg.get("method") == "initialize":
            proc.stdout.feed_message({"jsonrpc": "2.0", "id": msg["id"], "result": _init_result()})
        elif msg.get("method") == "tools/call":
            # Bundle notifications, 3 server requests, and the real response in one chunk
            # (plus split across two chunks for partial-line robustness).
            burst = b"".join(
                (json.dumps(m) + "\n").encode("utf-8")
                for m in [
                    {"jsonrpc": "2.0", "method": "notifications/tools/list_changed"},
                    {
                        "jsonrpc": "2.0", "id": "srv-el-1", "method": "elicitation/create",
                        "params": {"message": "Choose a color"},
                    },
                    {"jsonrpc": "2.0", "id": "srv-roots-1", "method": "roots/list", "params": {}},
                    {
                        "jsonrpc": "2.0", "id": "srv-samp-1", "method": "sampling/createMessage",
                        "params": {"messages": []},
                    },
                    {
                        "jsonrpc": "2.0", "id": msg["id"],
                        "result": {"content": [{"type": "text", "text": "tool-done"}]},
                    },
                ]
            )
            proc.stdout.feed(burst[:37])
            proc.stdout.feed(burst[37:])

    proc = FakeStdioProcess(on_stdin_line=on_client_msg)

    async def elicitation_cb(params: dict[str, Any]) -> dict[str, Any]:
        assert params["message"] == "Choose a color"
        return {"action": "accept", "content": {"color": "blue"}}

    client = _stdio_client(
        monkeypatch,
        lambda: proc,
        on_elicitation=elicitation_cb,
        roots=["/workspace/one", {"root": "/workspace/two", "name": "second"}],
    )
    await client.initialize()
    content = await client.call_tool("echo", {"hello": "world"})
    assert content == [{"type": "text", "text": "tool-done"}]

    responses = await _wait_for_stdin_responses(proc, ["srv-el-1", "srv-roots-1", "srv-samp-1"])
    assert responses["srv-el-1"]["jsonrpc"] == "2.0"
    assert responses["srv-el-1"]["result"] == {"action": "accept", "content": {"color": "blue"}}
    assert "error" not in responses["srv-el-1"]

    roots_res = responses["srv-roots-1"]["result"]["roots"]
    assert len(roots_res) == 2
    assert roots_res[0]["uri"].startswith("file://")
    assert roots_res[1]["name"] == "second"

    assert responses["srv-samp-1"]["jsonrpc"] == "2.0"
    assert responses["srv-samp-1"]["error"]["code"] == -32601
    assert "sampling" in responses["srv-samp-1"]["error"]["message"].lower()

    await client.close()
    assert proc._terminated is True


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["no_callback", "sync_callback_raises", "async_callback_raises"])
async def test_stdio_elicitation_decline_fallbacks(monkeypatch: pytest.MonkeyPatch, mode: str):
    def on_client_msg(msg: dict[str, Any]) -> None:
        if msg.get("method") == "initialize":
            proc.stdout.feed_message({"jsonrpc": "2.0", "id": msg["id"], "result": _init_result()})
        elif msg.get("method") == "tools/list":
            proc.stdout.feed_message({
                "jsonrpc": "2.0", "id": "el-decl", "method": "elicitation/create",
                "params": {"message": "ok?"},
            })
            proc.stdout.feed_message({
                "jsonrpc": "2.0", "id": "roots-decl", "method": "roots/list", "params": {},
            })
            proc.stdout.feed_message({
                "jsonrpc": "2.0", "id": msg["id"], "result": {"tools": []},
            })

    proc = FakeStdioProcess(on_stdin_line=on_client_msg)
    client_kwargs: dict[str, Any] = {"roots": "/single/root"}
    if mode == "sync_callback_raises":
        def _boom(params: dict[str, Any]) -> Any:
            raise RuntimeError("elicitation cancelled by user")
        client_kwargs["on_elicitation"] = _boom
    elif mode == "async_callback_raises":
        async def _aboom(params: dict[str, Any]) -> Any:
            raise RuntimeError("async elicitation failure")
        client_kwargs["on_elicitation"] = _aboom

    client = _stdio_client(monkeypatch, lambda: proc, **client_kwargs)
    await client.initialize()
    await client.list_tools()

    responses = await _wait_for_stdin_responses(proc, ["el-decl", "roots-decl"])
    assert responses["el-decl"]["result"] == {"action": "decline"}
    assert "error" not in responses["el-decl"]
    roots = responses["roots-decl"]["result"]["roots"]
    assert len(roots) == 1 and roots[0]["uri"].endswith("/single/root")
    await client.close()


@pytest.mark.asyncio
async def test_stdio_hooks_priority_and_sampling_callback_and_concurrency(monkeypatch: pytest.MonkeyPatch):
    def on_client_msg(msg: dict[str, Any]) -> None:
        if msg.get("method") == "initialize":
            proc.stdout.feed_message({"jsonrpc": "2.0", "id": msg["id"], "result": _init_result()})
        elif msg.get("method") == "tools/call":
            # Push reverse requests and another request's response before this response.
            for m in [
                {"jsonrpc": "2.0", "id": "hook-roots", "method": "roots/list"},
                {"jsonrpc": "2.0", "id": "hook-samp", "method": "sampling/createMessage", "params": {"maxTokens": 16}},
            ]:
                proc.stdout.feed_message(m)
            proc.stdout.feed_message({
                "jsonrpc": "2.0", "id": msg["id"],
                "result": {"content": [{"type": "text", "text": f"tool:{msg['params']['name']}"}]},
            })

    proc = FakeStdioProcess(on_stdin_line=on_client_msg)
    client = _stdio_client(
        monkeypatch,
        lambda: proc,
        roots=["/should-not-be-used"],
        on_roots_list=lambda: [{"uri": "file:///hooked", "name": "hooked"}],
        on_sampling=lambda params: {
            "model": "mock-model", "role": "assistant",
            "content": [{"type": "text", "text": "sampled"}],
        },
    )
    await client.initialize()
    # Concurrent tool calls resolve by id without cross-talk.
    res1, res2 = await asyncio.gather(client.call_tool("one"), client.call_tool("two"))
    assert res1[0]["text"] == "tool:one"
    assert res2[0]["text"] == "tool:two"

    responses = await _wait_for_stdin_responses(proc, ["hook-roots", "hook-samp"])
    assert responses["hook-roots"]["result"] == {"roots": [{"uri": "file:///hooked", "name": "hooked"}]}
    assert responses["hook-samp"]["result"]["model"] == "mock-model"
    await client.close()


@pytest.mark.asyncio
async def test_stdio_unsolicited_server_request_and_empty_method_response(monkeypatch: pytest.MonkeyPatch):
    proc = FakeStdioProcess()

    async def fake_exec(*args: Any, **kwargs: Any) -> FakeStdioProcess:
        return proc

    monkeypatch.setattr(base_transport, "create_subprocess_exec", fake_exec)
    transport = StdioTransport("fake-mcp-server")
    await transport.connect()
    try:
        # Server pushes an elicitation request BEFORE any client request is in flight.
        proc.stdout.feed_message({
            "jsonrpc": "2.0", "id": 9001, "method": "elicitation/create", "params": {"message": "hi"},
        })
        responses = await _wait_for_stdin_responses(proc, [9001])
        assert responses[9001]["result"] == {"action": "decline"}

        # A message with id but method == "" is an ordinary response, matched by id.
        send_task = asyncio.create_task(transport.send_message({"jsonrpc": "2.0", "method": "ping"}))
        for _ in range(100):
            if proc.stdin.messages and any(m.get("method") == "ping" for m in proc.stdin.messages):
                break
            await asyncio.sleep(0.005)
        ping_req = next(m for m in proc.stdin.messages if m.get("method") == "ping")
        proc.stdout.feed_message({"jsonrpc": "2.0", "id": ping_req["id"], "method": "", "result": {"pong": True}})
        resp = await asyncio.wait_for(send_task, timeout=2.0)
        assert resp["result"] == {"pong": True}
    finally:
        await transport.disconnect()


# ──────────────────────────────────────────────────────────────────────
# 4. Server->client reverse requests inside Streamable HTTP SSE
# ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_http_sse_reverse_requests_post_responses_back():
    posted_responses: list[tuple[dict[str, str], dict[str, Any]]] = []

    async def handler(req: httpx.Request) -> httpx.Response:
        raw = await req.aread()
        body = json.loads(raw) if raw else {}
        method = body.get("method")

        # A JSON-RPC response POSTed back to the endpoint (no "method").
        if "method" not in body and ("result" in body or "error" in body):
            posted_responses.append((dict(req.headers), body))
            return httpx.Response(202, content=b"")

        if method == "initialize":
            return _json_response(body["id"], _init_result(), **{"Mcp-Session-Id": "sess-sse-rev"})
        if method == "notifications/initialized":
            return httpx.Response(202, content=b"")
        if method == "tools/call":
            events = [
                {"jsonrpc": "2.0", "method": "notifications/message", "params": {"level": "info"}},
                {
                    "jsonrpc": "2.0", "id": "rev-el-1", "method": "elicitation/create",
                    "params": {"message": "Proceed?"},
                },
                {"jsonrpc": "2.0", "id": "rev-roots-1", "method": "roots/list", "params": {}},
                {"jsonrpc": "2.0", "id": "rev-samp-1", "method": "sampling/createMessage", "params": {}},
            ]
            sse_parts = []
            for i, ev in enumerate(events):
                sse_parts.append(f"id: sse-{i}\nevent: message\ndata: {json.dumps(ev)}\n\n")
            # Response JSON itself split across two data: lines.
            resp_json = json.dumps({
                "jsonrpc": "2.0", "id": body["id"],
                "result": {"content": [{"type": "text", "text": "sse-rev-ok"}]},
            })
            mid = len(resp_json) // 2
            sse_parts.append(f"id: sse-final\ndata: {resp_json[:mid]}\ndata: {resp_json[mid:]}\n\n")
            return httpx.Response(
                200,
                headers={"Content-Type": "text/event-stream"},
                content="".join(sse_parts).encode("utf-8"),
            )
        raise AssertionError(f"unexpected method {method}")

    def el_cb(params: dict[str, Any]) -> dict[str, Any]:
        return {"action": "accept", "content": {"confirmed": True}}

    client, http_client = _make_client(
        handler,
        client_kwargs={"on_elicitation": el_cb, "roots": [{"uri": "file:///proj", "name": "proj"}]},
    )
    async with http_client:
        await client.initialize()
        out = await client.call_tool("run")
        assert out == [{"type": "text", "text": "sse-rev-ok"}]
        # Last-Event-ID from SSE id: lines must be tracked.
        assert client._transport._last_event_id == "sse-final"
        await client.close()

    by_id = {r["id"]: r for _h, r in posted_responses}
    assert set(by_id) == {"rev-el-1", "rev-roots-1", "rev-samp-1"}
    assert by_id["rev-el-1"]["jsonrpc"] == "2.0"
    assert by_id["rev-el-1"]["result"] == {"action": "accept", "content": {"confirmed": True}}
    assert by_id["rev-roots-1"]["result"] == {"roots": [{"uri": "file:///proj", "name": "proj"}]}
    assert by_id["rev-samp-1"]["error"]["code"] == -32601

    # Every reverse-response POST must carry session and protocol version headers.
    for headers, _r in posted_responses:
        assert _hdr(headers, "Mcp-Session-Id") == "sess-sse-rev"
        assert _hdr(headers, "MCP-Protocol-Version") == MCP_PROTOCOL_VERSION
