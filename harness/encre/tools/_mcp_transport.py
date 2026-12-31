#!/usr/bin/env python3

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

__doc__ = """Transport layer for the Encre Agent Harness MCP client.

A pure leaf: it imports nothing from :mod:`encre.tools.mcp`, so the
dependency arrow stays one-way (``mcp -> _mcp_transport``).  Owns the
:class:`MCPTransport` ABC and its two concrete implementations --
:class:`StdioTransport` (spawns a subprocess and speaks newline-delimited
JSON-RPC over its stdio) and :class:`HttpTransport` (streamable HTTP) --
plus the MCP error hierarchy and a small quote-stripping helper.
"""


import asyncio
import contextlib
import json
import os
import shlex
import subprocess
import sys
from abc import ABC, abstractmethod
from typing import Any

import httpx

from encre.capabilities._encoding import decode_bytes
from encre.capabilities.process import create_subprocess_exec
from encre.contracts.version import HARNESS_VERSION
from encre.logging_config import get_logger

logger = get_logger("encre.tools.mcp.transport")

CLIENT_NAME = "encre-mcp-client"
CLIENT_VERSION = HARNESS_VERSION


class MCPTransport(ABC):
    """Abstract transport for MCP client-server communication."""

    @abstractmethod
    async def connect(self) -> None:
        """Establish the transport connection."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Tear down the transport connection."""

    @abstractmethod
    async def send_message(self, message: dict[str, Any]) -> dict[str, Any]:
        """Send a JSON-RPC message and return the response.

        Args:
            message: A complete JSON-RPC 2.0 message dict.

        Returns:
            The response message dict.

        Raises:
            MCPError: On transport or protocol errors.
        """

    @abstractmethod
    async def send_notification(self, message: dict[str, Any]) -> None:
        """Send a JSON-RPC notification (fire-and-forget).

        Args:
            message: A JSON-RPC notification dict (no id field).
        """

    @property
    @abstractmethod
    def is_connected(self) -> bool:
        """Whether the transport is currently connected."""


class MCPError(Exception):
    """Base exception for MCP protocol errors."""


class MCPTransportError(MCPError):
    """Raised when the transport layer encounters an error."""


class MCPProtocolError(MCPError):
    """Raised for JSON-RPC protocol-level errors."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        """Initialize the MCP protocol error.

        Args:
            code: JSON-RPC error code.
            message: Human-readable error message.
            data: Optional additional error data.
        """
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.data = data


# ──────────────────────────────────────────────────────────────────────
# Stdio transport (subprocess with Content-Length framing)
# ──────────────────────────────────────────────────────────────────────


def _strip_surrounding_quotes(token: str) -> str:
    """Strip a single pair of matching surrounding quote characters."""
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ('"', "'"):
        return token[1:-1]
    return token


class StdioTransport(MCPTransport):
    """MCP transport over stdin/stdout of a subprocess.

    Implements the MCP stdio framing protocol:
    - Messages are framed with a Content-Length header followed by \r\n\r\n
    - The JSON body follows the header.

    Example wire format::

        Content-Length: 42\r\n\r\n{"jsonrpc":"2.0","id":1,"result":{}}
    """

    # Cap for the pending read buffer: a server that never emits a complete
    # frame would otherwise grow it without bound (OOM risk).
    _MAX_READ_BUFFER = 8 * 1024 * 1024

    def __init__(self, command: str | list[str], env: dict[str, str] | None = None,
                 cwd: str | None = None) -> None:
        """Initialize stdio transport.

        Args:
            command: Shell command string or list of args to spawn the MCP server.
            env: Optional environment variables to pass to the subprocess.
            cwd: Optional working directory for the subprocess.
        """
        self._raw_command = command
        self._env = env
        self._cwd = cwd
        self._process: asyncio.subprocess.Process | None = None
        self._request_id = 0
        self._lock = asyncio.Lock()
        self._connected = False
        # Bytes read from stdout but not yet consumed as a complete message.
        # Persists across reads so leftover bytes in a chunk that contained
        # multiple messages are not dropped.
        self._read_buffer = b""

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def is_connected(self) -> bool:
        """Is connected."""
        return self._connected and self._process is not None and self._process.returncode is None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        """Spawn the MCP server subprocess and attach to its stdio."""
        if self._connected:
            return

        if isinstance(self._raw_command, str):
            if sys.platform == "win32":
                # posix=False keeps backslashes literal (needed for
                # Windows drive-letter paths) but preserves quote
                # characters around tokens, so strip them afterwards.
                args = [
                    _strip_surrounding_quotes(t)
                    for t in shlex.split(self._raw_command, posix=False)
                ]
            else:
                args = shlex.split(self._raw_command)
        else:
            args = list(self._raw_command)

        logger.debug("Spawning MCP server: %s", args)

        try:
            # Merge parent env so subprocess inherits TMP, PATH, etc.
            merged_env = dict(os.environ)
            if self._env:
                merged_env.update(self._env)

            self._process = await create_subprocess_exec(
                *args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=merged_env,
                cwd=self._cwd,
            )
        except FileNotFoundError as exc:
            raise MCPTransportError(
                f"MCP server command not found: {args[0] if args else self._raw_command}"
            ) from exc
        except Exception as exc:
            raise MCPTransportError(
                f"Failed to spawn MCP server: {exc}"
            ) from exc

        self._connected = True
        self._request_id = 0
        self._read_buffer = b""
        logger.info("MCP stdio transport connected (pid=%s)", self._process.pid)

    async def disconnect(self) -> None:
        """Terminate the MCP server subprocess."""
        if not self._connected or self._process is None:
            return

        logger.debug("Disconnecting MCP stdio transport (pid=%s)", self._process.pid)

        try:
            if self._process.returncode is None:
                self._process.terminate()
                try:
                    await asyncio.wait_for(self._process.wait(), timeout=5.0)
                except TimeoutError:
                    logger.warning("MCP server did not terminate gracefully, killing")
                    self._process.kill()
                    await self._process.wait()
        except ProcessLookupError:
            logger.debug("stdio subprocess already exited during close")
        except Exception as exc:
            logger.warning("Error while terminating MCP server: %s", exc)

        self._connected = False
        self._process = None

    # ------------------------------------------------------------------
    # Message I/O
    # ------------------------------------------------------------------

    async def send_message(self, message: dict[str, Any]) -> dict[str, Any]:
        """Send a request and wait for the matching response."""
        if not self.is_connected or self._process is None:
            raise MCPTransportError("Stdio transport is not connected")

        # Assign request ID
        self._request_id += 1
        message["id"] = self._request_id

        async with self._lock:
            await self._write_message(message)
            return await self._read_response(self._request_id)

    async def send_notification(self, message: dict[str, Any]) -> None:
        """Send a notification (no response expected)."""
        if not self.is_connected or self._process is None:
            raise MCPTransportError("Stdio transport is not connected")

        # Notifications have no id
        message.pop("id", None)

        async with self._lock:
            await self._write_message(message)

    # ------------------------------------------------------------------
    # Internal: write
    # ------------------------------------------------------------------

    async def _write_message(self, message: dict[str, Any]) -> None:
        """Write a JSON-RPC message to the subprocess stdin with framing."""
        assert self._process is not None
        assert self._process.stdin is not None

        body = json.dumps(message, ensure_ascii=False).encode("utf-8")
        # Use newline-delimited JSON framing for rmcp compatibility.
        # The rmcp Rust crate Default transport expects raw JSON lines
        # rather than Content-Length headers.
        self._process.stdin.write(body + b"\n")
        await self._process.stdin.drain()

        logger.debug("Sent MCP request: id=%s method=%s", message.get("id", "<none>"), message.get("method"))

    # ------------------------------------------------------------------
    # Internal: read
    # ------------------------------------------------------------------

    async def _read_response(self, expected_id: int) -> dict[str, Any]:
        """Read and return the response matching *expected_id*.

        Reads framed messages from stdout until the matching response
        arrives.  Server-pushed notifications (no id) are logged and
        skipped.
        """
        assert self._process is not None
        assert self._process.stdout is not None

        while True:
            msg = await self._read_one_message()
            msg_id = msg.get("id")

            if msg_id is None:
                # Notification from server -- handle/log it but keep reading
                logger.debug("Received server notification: method=%s", msg.get("method"))
                self._handle_server_notification(msg)
                continue

            if msg_id == expected_id:
                return msg

            # Mismatched id -- a late response for an earlier request.  Do
            # not surface it as this request's result (cross-talk); keep
            # reading until the matching response arrives.
            logger.warning(
                "Received response with unexpected id=%s (expected %s)", msg_id, expected_id
            )
            continue

    def _extract_message(self, data: bytes) -> tuple[dict[str, Any] | None, bytes]:
        """Extract the first complete message from *data*.

        Returns ``(message, remaining_bytes)``, or ``(None, data)`` when no
        complete message is available yet.  Supports newline-delimited JSON
        (rmcp-native) and legacy Content-Length framing; bytes after a
        consumed message are preserved so a chunk holding several messages
        is not truncated.
        """
        # Newline-delimited JSON first: try the first complete line.
        newline = data.find(b"\n")
        if newline != -1:
            line = data[:newline].strip()
            if line:
                try:
                    return json.loads(line), data[newline + 1:]
                except json.JSONDecodeError:
                    logger.debug("newline line is not JSON, trying Content-Length framing")

        # Fallback: Content-Length framing
        header_end = data.find(b"\r\n\r\n")
        if header_end != -1:
            header = data[:header_end].decode("utf-8", errors="replace")
            body_start = header_end + 4
            cl = self._parse_content_length(header)
            if cl is not None:
                if len(data) >= body_start + cl:
                    body = data[body_start:body_start + cl]
                    try:
                        return json.loads(body), data[body_start + cl:]
                    except json.JSONDecodeError as exc:
                        raise MCPTransportError(
                            f"Failed to parse MCP response body: {body[:200]!r}"
                        ) from exc
                # Incomplete body -- wait for more data
                return None, data
        return None, data

    async def _read_one_message(self) -> dict[str, Any]:
        """Read a single JSON message from stdout.

        Bytes left over after a complete message (e.g. a chunk that carried
        several messages) persist in ``self._read_buffer`` and are consumed
        by the next read.  The buffer is capped at ``_MAX_READ_BUFFER`` so
        a server that never emits a complete frame raises instead of
        exhausting memory.
        """
        assert self._process is not None
        assert self._process.stdout is not None

        while True:
            # Consume any complete message already sitting in the buffer.
            msg, self._read_buffer = self._extract_message(self._read_buffer)
            if msg is not None:
                return msg

            # Check if the server process has died
            if self._process.returncode is not None:
                stderr_data = b""
                if self._process.stderr:
                    with contextlib.suppress(Exception):
                        stderr_data = await self._process.stderr.read()
                stderr_text = decode_bytes(stderr_data)[:500] if stderr_data else ""
                raise MCPTransportError(
                    f"MCP server exited with code {self._process.returncode}. "
                    f"Stderr: {stderr_text}"
                )

            # Read more data
            chunk = await self._process.stdout.read(4096)
            if not chunk:
                await asyncio.sleep(0.01)
                continue
            self._read_buffer += chunk
            if len(self._read_buffer) > self._MAX_READ_BUFFER:
                raise MCPTransportError(
                    f"MCP read buffer exceeded {self._MAX_READ_BUFFER} bytes "
                    "without a complete message"
                )

    @staticmethod
    def _parse_content_length(header: str) -> int | None:
        """Extract Content-Length value from a header string."""
        for line in header.split("\r\n"):
            if line.lower().startswith("content-length:"):
                try:
                    return int(line.split(":", 1)[1].strip())
                except (ValueError, IndexError):
                    return None
        return None

    def _handle_server_notification(self, msg: dict[str, Any]) -> None:
        """Handle a notification pushed by the MCP server.

        The MCP spec defines server->client notifications such as:
        ``notifications/tools/list_changed``, ``notifications/resources/list_changed``,
        ``notifications/prompts/list_changed``, etc.
        """
        method = msg.get("method", "")
        logger.debug("MCP server notification: %s params=%s", method, msg.get("params"))


# ──────────────────────────────────────────────────────────────────────
# HTTP transport (Streamable HTTP with SSE)
# ──────────────────────────────────────────────────────────────────────


class HttpTransport(MCPTransport):
    """MCP transport over HTTP with optional SSE streaming.

    Implements the MCP Streamable HTTP transport:
    - Client sends POST requests with JSON-RPC 2.0 bodies to the server endpoint.
    - Server can respond with ``Content-Type: application/json`` or
      ``Content-Type: text/event-stream`` for streaming responses.
    - Server->client notifications are delivered via SSE when the client
      establishes a streaming session.
    """

    def __init__(self, server_url: str,
                 timeout: float = 60.0,
                 headers: dict[str, str] | None = None) -> None:
        """Initialize HTTP transport.

        Args:
            server_url: The MCP server endpoint URL.
            timeout: HTTP request timeout in seconds.
            headers: Optional extra HTTP headers to include in requests.
        """
        self._server_url = server_url.rstrip("/")
        self._timeout = timeout
        self._extra_headers = headers or {}
        self._request_id = 0
        self._lock = asyncio.Lock()
        self._connected = False
        self._client: httpx.AsyncClient | None = None
        self._session_id: str | None = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def is_connected(self) -> bool:
        """Is connected."""
        return self._connected and self._client is not None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        """Create the HTTP client session."""
        if self._connected:
            return

        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout, connect=10.0),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "User-Agent": f"{CLIENT_NAME}/{CLIENT_VERSION}",
                **self._extra_headers,
            },
        )
        self._connected = True
        self._request_id = 0
        logger.info("MCP HTTP transport connected to %s", self._server_url)

    async def disconnect(self) -> None:
        """Close the HTTP client session."""
        if not self._connected or self._client is None:
            return

        logger.debug("Disconnecting MCP HTTP transport from %s", self._server_url)
        await self._client.aclose()
        self._client = None
        self._connected = False
        self._session_id = None

    # ------------------------------------------------------------------
    # Message I/O
    # ------------------------------------------------------------------

    async def send_message(self, message: dict[str, Any]) -> dict[str, Any]:
        """Send a JSON-RPC request via HTTP POST and return the response."""
        if not self.is_connected or self._client is None:
            raise MCPTransportError("HTTP transport is not connected")

        self._request_id += 1
        message["id"] = self._request_id

        async with self._lock:
            return await self._post_message(message)

    async def send_notification(self, message: dict[str, Any]) -> None:
        """Send a JSON-RPC notification via HTTP POST (fire-and-forget)."""
        if not self.is_connected or self._client is None:
            raise MCPTransportError("HTTP transport is not connected")

        message.pop("id", None)

        async with self._lock:
            await self._post_message(message, is_notification=True)

    # ------------------------------------------------------------------
    # Internal: HTTP POST
    # ------------------------------------------------------------------

    async def _post_message(self, message: dict[str, Any],
                            is_notification: bool = False) -> dict[str, Any]:
        """Post a JSON-RPC message and parse the HTTP response."""
        assert self._client is not None

        headers: dict[str, str] = {}
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id

        request_body = json.dumps(message, ensure_ascii=False).encode("utf-8")
        logger.debug("HTTP POST to %s: id=%s method=%s",
                     self._server_url, message.get("id", "<none>"), message.get("method"))

        try:
            response = await self._client.post(
                self._server_url,
                content=request_body,
                headers=headers,
            )
        except httpx.TimeoutException as exc:
            raise MCPTransportError(
                f"MCP HTTP request timed out to {self._server_url}"
            ) from exc
        except httpx.ConnectError as exc:
            raise MCPTransportError(
                f"Failed to connect to MCP server at {self._server_url}: {exc}"
            ) from exc
        except Exception as exc:
            raise MCPTransportError(
                f"MCP HTTP transport error: {exc}"
            ) from exc

        # Track session ID (set by server on initialize response)
        session_id = response.headers.get("Mcp-Session-Id")
        if session_id:
            self._session_id = session_id

        content_type = response.headers.get("Content-Type", "")

        # Notifications (fire-and-forget) may return 202 Accepted with no body
        if is_notification and not response.content:
            return {"_notification": True}

        # Empty body from any request -- nothing to parse
        if not response.content:
            return {}

        if "text/event-stream" in content_type:
            return await self._parse_sse_response(response)
        elif "application/json" in content_type:
            return response.json()
        else:
            # Try to parse as JSON anyway
            try:
                return response.json()
            except Exception:
                response_text = response.text[:1000]
                raise MCPTransportError(
                    f"Unexpected MCP HTTP response (status={response.status_code}, "
                    f"content-type={content_type}): {response_text}"
                ) from None

    # ------------------------------------------------------------------
    # SSE stream parsing
    # ------------------------------------------------------------------

    async def _parse_sse_response(self, response: httpx.Response) -> dict[str, Any]:
        """Parse an SSE (text/event-stream) response into a single result.

        SSE format::

            data: <json>\n
            \n

        Multiple events may be streamed.  Events with non-null ``id`` fields
        are JSON-RPC responses/errors; others are server notifications.
        Returns the final JSON-RPC response or error event.
        """
        last_response: dict[str, Any] | None = None
        data_buffer = ""

        async for raw_line in response.aiter_lines():
            line = raw_line.rstrip("\n").rstrip("\r")

            if line == "":
                # Empty line = event delimiter
                if data_buffer:
                    try:
                        event_data = json.loads(data_buffer)
                    except json.JSONDecodeError:
                        data_buffer = ""
                        continue

                    data_buffer = ""

                    event_id = event_data.get("id")
                    if event_id is not None:
                        # This is a JSON-RPC response or error
                        last_response = event_data
                    elif "method" in event_data:
                        # Server -> client notification
                        logger.debug("SSE server notification: method=%s", event_data.get("method"))
                    else:
                        # Some other event -- might be a partial result; capture it
                        last_response = event_data

                continue

            if line.startswith("data: "):
                # Strip "data:" prefix (and optional leading space)
                payload = line[5:]
                if payload.startswith(" "):
                    payload = payload[1:]
                data_buffer += payload
            # Ignore event:, id:, retry:, and comment lines

        # Flush any remaining buffered data
        if data_buffer:
            with contextlib.suppress(json.JSONDecodeError):
                last_response = json.loads(data_buffer)

        if last_response is None:
            raise MCPTransportError("SSE stream ended without a valid JSON-RPC response")

        return last_response


# ──────────────────────────────────────────────────────────────────────
# MCP Client -- protocol-level logic
# ──────────────────────────────────────────────────────────────────────
