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

"""Persistent MCP client for ``agent-desktop mcp``.

Why a long-lived child instead of one process per action
-------------------------------------------------------
The CLI is stateless: every call pays process spawn plus engine
initialisation (measured 40-80 ms on an idle Windows box, 147 ms under load).
That tax is merely annoying for a single ``click``, but it makes *simulated
pointer motion* impossible: a human-looking move needs 15-30 intermediate
positions, which would mean 15-30 spawns per click.

``agent-desktop mcp`` serves the same commands over line-delimited JSON-RPC on
stdio and keeps the platform adapter warm, so an intermediate ``mouse-move``
costs a few milliseconds. `McpSession` speaks that protocol.

Notes
-----
* ``headed`` is a **global** flag of the ``mcp`` invocation, not a per-call
  argument, so a session is either headless or physical for its whole life.
  The tool layer keeps one session of each and routes per call.
* Responses interleave with server notifications; we match on the JSON-RPC
  ``id`` and drop everything else.
* Any protocol or transport failure marks the session dead so the caller can
  fall back to the one-shot CLI path instead of hanging.
"""

import contextlib
import json
import queue
import threading
import time
from pathlib import Path
from typing import Any

from encre.pluginapi.process import DEVNULL, PIPE, create_popen
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

#: MCP protocol revision the engine implements.
PROTOCOL_VERSION = "2024-11-05"

#: Maximum time to wait for the handshake before declaring the session unusable.
HANDSHAKE_TIMEOUT = 15.0

#: Default per-call deadline in seconds.
DEFAULT_TIMEOUT = 60.0


class McpError(RuntimeError):
    """Raised when the MCP session could not start or returned a protocol error."""


class _Reader(threading.Thread):
    """Drains the child's stdout into a queue, one decoded JSON object each."""

    def __init__(self, stream: Any) -> None:
        super().__init__(daemon=True)
        self._stream = stream
        self.queue: queue.Queue[dict | None] = queue.Queue()

    def run(self) -> None:
        try:
            for line in self._stream:
                line = line.strip()
                if not line or not line.startswith("{"):
                    continue
                try:
                    self.queue.put(json.loads(line))
                except ValueError:
                    continue
        finally:
            self.queue.put(None)


class McpSession:
    """One warm ``agent-desktop mcp`` child.

    Args:
        binary: Path to the ``agent-desktop`` executable.
        headed: Start with ``--headed`` (physical pointer/keyboard) or not.
        session: Optional ``--session`` namespace for ref scoping.

    Call `start` once, then `call_tool`; `close` releases the child. A failed
    call marks the session unusable and raises so the caller can fall back to
    the one-shot CLI path.
    """

    def __init__(self, binary: Path, *, headed: bool = False, session: str = "") -> None:
        self.binary = binary
        self.headed = headed
        self.session = session
        self._proc: Any = None
        self._reader: _Reader | None = None
        self._lock = threading.Lock()
        self._next_id = 0
        self._dead = False
        self._tools: dict[str, dict] = {}

    # -- lifecycle ---------------------------------------------------------

    @property
    def alive(self) -> bool:
        """Whether the child is running and the handshake succeeded."""
        return not self._dead and self._proc is not None and self._proc.poll() is None

    def start(self) -> None:
        """Spawn the child and perform the MCP handshake."""
        if self.alive:
            return
        argv = [str(self.binary), "mcp"]
        if self.headed:
            argv.append("--headed")
        if self.session:
            argv += ["--session", self.session]

        try:
            self._proc = create_popen(
                argv,
                stdin=PIPE,
                stdout=PIPE,
                stderr=DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            self._dead = True
            raise McpError(f"cannot start agent-desktop mcp: {exc}") from exc

        self._reader = _Reader(self._proc.stdout)
        self._reader.start()

        result = self._request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "encre-agent", "version": "0.6"},
            },
            timeout=HANDSHAKE_TIMEOUT,
        )
        server = ((result or {}).get("_meta") or {}).get("io.modelcontextprotocol/serverInfo") or {}
        logger.info(
            "agent-desktop mcp ready (%s v%s, headed=%s)",
            server.get("name", "agent-desktop"),
            server.get("version", "?"),
            self.headed,
        )
        self._notify("notifications/initialized", {})

    def close(self) -> None:
        """Terminate the child; safe to call repeatedly."""
        proc, self._proc = self._proc, None
        self._dead = True
        if proc is None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            with contextlib.suppress(Exception):
                proc.kill()

    # -- protocol ----------------------------------------------------------

    def _send(self, payload: dict) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None:
            raise McpError("mcp session is not running")
        try:
            proc.stdin.write(json.dumps(payload) + "\n")
            proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            self._dead = True
            raise McpError(f"mcp transport closed: {exc}") from exc

    def _notify(self, method: str, params: dict) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _await(self, want_id: int, timeout: float) -> dict:
        reader = self._reader
        if reader is None:
            raise McpError("mcp session has no reader")
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._dead = True
                raise McpError(f"mcp call timed out after {timeout:.0f}s")
            try:
                payload = reader.queue.get(timeout=remaining)
            except queue.Empty:
                self._dead = True
                raise McpError(f"mcp call timed out after {timeout:.0f}s") from None
            if payload is None:
                self._dead = True
                raise McpError("mcp server exited")
            if payload.get("id") != want_id:
                continue  # a server notification, or a response for a stale id
            if "error" in payload:
                raise McpError(f"mcp error: {payload['error']}")
            return payload.get("result") or {}

    def _request(self, method: str, params: dict, timeout: float) -> dict:
        with self._lock:
            self._next_id += 1
            request_id = self._next_id
            self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
            return self._await(request_id, timeout)

    # -- public API --------------------------------------------------------

    def tools(self) -> dict[str, dict]:
        """Return the server's tool catalogue, cached after the first fetch."""
        if not self._tools:
            result = self._request("tools/list", {}, timeout=HANDSHAKE_TIMEOUT)
            self._tools = {t.get("name", ""): t for t in result.get("tools") or []}
        return self._tools

    def call_tool(self, name: str, arguments: dict[str, Any], timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
        """Invoke one MCP tool and return its decoded JSON envelope.

        Args:
            name: MCP tool name, e.g. ``desktop_snapshot``.
            arguments: Tool arguments, already in MCP naming (``ref_id``, ...).
            timeout: Deadline for the round trip.

        Returns:
            The ``agent-desktop`` envelope (``{"ok": true, "data": ...}``).

        Raises:
            McpError: Transport failure, protocol error, or unparseable payload.
        """
        if not self.alive:
            self.start()
        result = self._request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout)
        if result.get("isError"):
            content = result.get("content") or []
            text = content[0].get("text") if content else "unknown error"
            raise McpError(f"{name} failed: {text}")

        content = result.get("content") or []
        for item in content:
            if item.get("type") != "text":
                continue
            raw = item.get("text") or ""
            try:
                payload = json.loads(raw)
            except ValueError:
                continue
            if isinstance(payload, dict):
                return payload
        raise McpError(f"{name} returned no JSON envelope")
