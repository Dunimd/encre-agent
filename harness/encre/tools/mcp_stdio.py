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

from encre.utils.task_tracking import track_task

__doc__ = """Stdio MCP transport with concurrent-safe response routing and reverse requests.

Extends ``_mcp_transport.StdioTransport`` (process owner) with a background stdout
reader loop that resolves per-request futures, logs notifications, and answers
server->client JSON-RPC requests instead of dropping them or deadlocking.
"""


import asyncio
import contextlib
from typing import Any

from encre.tools._mcp_transport import (
    MCPError,
    MCPTransportError,
)
from encre.tools._mcp_transport import (
    StdioTransport as _BaseStdioTransport,
)
from encre.tools.mcp_reverse import MCPReverseRequestHandlers
from encre.logging_config import get_logger

logger = get_logger("encre.tools.mcp.stdio")


def _consume_future_exception(fut: asyncio.Future) -> None:
    """Consume future exception to suppress unretrieved-exception warnings."""
    if not fut.cancelled():
        with contextlib.suppress(Exception):
            fut.exception()


class MCPStdioTransport(_BaseStdioTransport, MCPReverseRequestHandlers):
    """Stdio transport dispatching responses via futures and serving server requests."""

    def __init__(
        self,
        command: str | list[str],
        env: dict[str, str] | None = None,
        cwd: str | None = None,
        *,
        on_elicitation: Any = None,
        on_roots_list: Any = None,
        on_sampling: Any = None,
        roots: Any = None,
    ) -> None:
        super().__init__(command, env=env, cwd=cwd)
        self.configure_handlers(
            on_elicitation=on_elicitation,
            on_roots_list=on_roots_list,
            on_sampling=on_sampling,
            roots=roots,
        )
        self._pending: dict[Any, asyncio.Future[dict[str, Any]]] = {}
        self._reader_task: asyncio.Task[None] | None = None
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._write_lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        """Is connected."""
        return (
            self._connected
            and self._process is not None
            and getattr(self._process, "returncode", None) is None
        )

    async def connect(self) -> None:
        await super().connect()
        self._ensure_reader()

    async def disconnect(self) -> None:
        """Cancel reader/handler tasks, fail pending futures and stop subprocess."""
        tasks = list(self._bg_tasks)
        self._bg_tasks.clear()
        if self._reader_task is not None:
            tasks.append(self._reader_task)
            self._reader_task = None
        for t in tasks:
            if not t.done():
                t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for fut in list(self._pending.values()):
            if not fut.done():
                fut.set_exception(MCPTransportError("MCP stdio transport disconnected"))
        self._pending.clear()
        await super().disconnect()

    async def send_message(self, message: dict[str, Any]) -> dict[str, Any]:
        """Write request and await the future resolved for its matching id."""
        if not self.is_connected or self._process is None:
            raise MCPTransportError("Stdio transport is not connected")
        self._ensure_reader()
        self._request_id += 1
        req_id = self._request_id
        message["id"] = req_id
        fut: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        fut.add_done_callback(_consume_future_exception)
        self._pending[req_id] = fut
        try:
            async with self._write_lock:
                await self._write_message(message)
            return await fut
        finally:
            self._pending.pop(req_id, None)

    async def send_notification(self, message: dict[str, Any]) -> None:
        """Write a JSON-RPC notification (no id)."""
        if not self.is_connected or self._process is None:
            raise MCPTransportError("Stdio transport is not connected")
        message.pop("id", None)
        async with self._write_lock:
            await self._write_message(message)

    def _ensure_reader(self) -> None:
        if self._reader_task is None or self._reader_task.done():
            self._reader_task = asyncio.create_task(self._reader_loop())

    async def _reader_loop(self) -> None:
        """Route incoming messages: responses to futures, requests to handlers."""
        while True:
            try:
                msg = await self._read_one_message()
            except Exception as exc:
                err = exc if isinstance(exc, MCPError) else MCPTransportError(str(exc))
                for fut in list(self._pending.values()):
                    if not fut.done():
                        fut.set_exception(err)
                self._pending.clear()
                logger.debug("MCP stdio reader loop stopped: %s", exc)
                return
            if not isinstance(msg, dict):
                continue
            method = msg.get("method")
            has_id = "id" in msg and msg.get("id") is not None
            if method and has_id:
                # Server -> client request (must reply, must not drop)
                task = asyncio.create_task(self._serve_reverse_request(msg))
                track_task(task, self._bg_tasks)
            elif method:
                # Server -> client notification
                try:
                    self._handle_server_notification(msg)
                except Exception as exc:
                    logger.debug("MCP stdio notification handler error: %s", exc)
            elif has_id:
                # Ordinary JSON-RPC response with id and no method
                fut = self._pending.pop(msg.get("id"), None)
                if fut is not None and not fut.done():
                    fut.set_result(msg)
                else:
                    logger.debug("MCP stdio unexpected response id=%s", msg.get("id"))

    async def _serve_reverse_request(self, msg: dict[str, Any]) -> None:
        try:
            response = await self._handle_server_request(msg)
            if self.is_connected and self._process is not None:
                async with self._write_lock:
                    await self._write_message(response)
        except Exception as exc:
            logger.warning("MCP stdio server-request handling failed: %s", exc)
