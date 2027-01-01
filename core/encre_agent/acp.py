#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

from encre.utils.task_tracking import track_task

__doc__ = """Agent Client Protocol (ACP) stdio adapter.

Speaks ACP v1 over newline-delimited JSON-RPC 2.0 on stdin/stdout so ACP
clients (editors such as Zed, VS Code extensions, JetBrains plugins) can drive
:class:`~encre.sdk.EncreSDK` sessions:

* ``initialize`` -- negotiate protocol version 1 and report capabilities.
* ``session/new`` -- create an SDK session scoped to the client's absolute
  ``cwd``; returns ``sessionId``.
* ``session/prompt`` -- run one turn, streaming ``session/update``
  notifications (``agent_message_chunk``, ``agent_thought_chunk``,
  ``tool_call``, ``tool_call_update``) and returning the terminal
  ``stopReason``.
* ``session/cancel`` -- notification that cancels the in-flight turn.
* ``session/request_permission`` (agent -> client) -- asks the client to
  approve a tool call and resolves it through
  :meth:`EncreLoop.resolve_permission`.

Run as ``python -m encre_agent.acp`` (product layer; installs durable storage
from the product data root before serving).  Embedders may also construct
:class:`AcpServer` with a custom ``sdk_factory`` or pre-built config.
"""

import asyncio
import copy
import json
import os
import sys
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, TextIO

from encre.config import EncreConfig
from encre.contracts.version import HARNESS_VERSION
from encre.logging_config import get_logger
from encre.sdk import EncreSDK
from encre_agent.code_mode import install_code_mode_tool
from encre.utils.types import (
    BackendError,
    Finish,
    PermissionRequest,
    TextDelta,
    ThinkingDelta,
    ToolCallDelta,
    ToolCallEnd,
    ToolCallStart,
    ToolResult,
)

logger = get_logger(__name__)

__all__ = ["AcpServer", "ACP_PROTOCOL_VERSION", "main"]

ACP_PROTOCOL_VERSION = 1
#: ACP JSON-RPC error codes used by this adapter.
ERR_PARSE = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL = -32603
ERR_UNSUPPORTED_VERSION = -32022

_TOOL_KINDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("file_read", "read_file", "read"), "read"),
    (("file_write", "file_edit", "write_file", "edit_file", "edit"), "edit"),
    (("bash", "shell", "terminal", "run_command"), "execute"),
    (("web_search", "web_fetch", "search", "grep", "glob"), "search"),
    (("think", "todo"), "think"),
    (("fetch", "http"), "fetch"),
)


def _tool_kind(name: str) -> str:
    lowered = (name or "").lower()
    for prefixes, kind in _TOOL_KINDS:
        if any(p in lowered for p in prefixes):
            return kind
    return "other"


def _truncate(text: str, limit: int = 40_000) -> str:
    text = str(text or "")
    return text if len(text) <= limit else text[:limit] + "\n... [truncated]"


class _RpcError(Exception):
    """Internal exception carrying a JSON-RPC error payload."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = int(code)
        self.message = str(message)
        self.data = data

    def to_dict(self) -> dict[str, Any]:
        err: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data is not None:
            err["data"] = self.data
        return err


@dataclass
class _AcpSession:
    """One ACP session: an SDK runtime scoped to the client's ``cwd``."""

    session_id: str
    sdk: Any
    cwd: str
    busy: bool = False
    tool_inputs: dict[str, str] = field(default_factory=dict)
    last_tool_call_id: str = ""
    task: asyncio.Task[Any] | None = None


class AcpServer:
    """ACP v1 JSON-RPC server bound to stdin/stdout (or injected streams)."""

    def __init__(
        self,
        config: EncreConfig | None = None,
        *,
        sdk_factory: Callable[[EncreConfig], Any] | None = None,
        stdin: TextIO | None = None,
        stdout: TextIO | None = None,
        register_builtins: bool = True,
    ) -> None:
        self._base_config = config
        self._sdk_factory = sdk_factory
        self._register_builtins = register_builtins
        self._stdin: TextIO = stdin if stdin is not None else sys.stdin
        self._stdout: TextIO = stdout if stdout is not None else sys.stdout
        self._sessions: dict[str, _AcpSession] = {}
        self._initialized = False
        self._outbound_seq = 0
        self._pending: dict[Any, asyncio.Future[Any]] = {}
        self._tasks: set[asyncio.Task[Any]] = set()
        self._closed = False

    # ------------------------------------------------------------------
    # Wire helpers
    # ------------------------------------------------------------------

    def _write(self, message: dict[str, Any]) -> None:
        self._stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
        self._stdout.flush()

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        self._write({"jsonrpc": "2.0", "method": method, "params": params})

    def _send_update(self, session_id: str, update: dict[str, Any]) -> None:
        self._notify("session/update", {"sessionId": session_id, "update": update})

    async def _request(self, method: str, params: dict[str, Any]) -> Any:
        """Send an agent -> client request and await its result."""
        self._outbound_seq += 1
        req_id = f"encre-{self._outbound_seq}"
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Any] = loop.create_future()
        self._pending[req_id] = future
        self._write({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
        try:
            return await future
        finally:
            self._pending.pop(req_id, None)

    # ------------------------------------------------------------------
    # Entry points
    # ------------------------------------------------------------------

    async def serve(self) -> int:
        """Read newline-delimited JSON-RPC from stdin until EOF."""
        try:
            while not self._closed:
                line = await asyncio.to_thread(self._stdin.readline)
                if line == "":
                    break
                if not line.strip():
                    continue
                message = self._parse_line(line)
                if message is None:
                    continue
                if "method" in message and "id" in message:
                    # Requests run as tasks so the read loop keeps serving
                    # cancel / permission responses during a prompt.
                    task = asyncio.create_task(self.handle_message(message))
                    track_task(task, self._tasks)
                else:
                    await self.handle_message(message)
        finally:
            await self._cleanup()
        return 0

    def _parse_line(self, line: str) -> dict[str, Any] | None:
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            self._write({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": ERR_PARSE, "message": f"Parse error: {exc}"},
            })
            return None
        if not isinstance(message, dict):
            self._write({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": ERR_INVALID_REQUEST, "message": "Invalid Request"},
            })
            return None
        return message

    async def handle_message(self, message: dict[str, Any]) -> None:
        """Handle one decoded JSON-RPC message (request, response, or notification)."""
        if "method" not in message:
            if "id" in message and ("result" in message or "error" in message):
                self._resolve_response(message)
                return
            self._write({
                "jsonrpc": "2.0",
                "id": message.get("id") if isinstance(message.get("id"), (str, int)) else None,
                "error": {"code": ERR_INVALID_REQUEST, "message": "Invalid Request"},
            })
            return

        method = str(message.get("method") or "")
        params = message.get("params")
        params = params if isinstance(params, dict) else {}
        req_id = message.get("id")
        is_request = "id" in message

        if not is_request:
            await self._handle_notification(method, params)
            return

        try:
            result = await self._dispatch(method, params)
        except _RpcError as exc:
            self._write({"jsonrpc": "2.0", "id": req_id, "error": exc.to_dict()})
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.exception("internal error on %s", method)
            self._write({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": ERR_INTERNAL, "message": f"{type(exc).__name__}: {exc}"},
            })
        else:
            self._write({"jsonrpc": "2.0", "id": req_id, "result": result})

    def _resolve_response(self, message: dict[str, Any]) -> None:
        req_id = message.get("id")
        future = self._pending.get(req_id)
        if future is None or future.done():
            return
        if "error" in message and message["error"] is not None:
            future.set_exception(
                _RpcError(
                    int((message["error"] or {}).get("code", ERR_INTERNAL)),
                    str((message["error"] or {}).get("message", "client error")),
                    (message["error"] or {}).get("data"),
                )
            )
        else:
            future.set_result(message.get("result"))

    async def _handle_notification(self, method: str, params: dict[str, Any]) -> None:
        if method == "session/cancel":
            session_id = params.get("sessionId")
            if isinstance(session_id, str):
                session = self._sessions.get(session_id)
                if session is not None:
                    try:
                        session.sdk.cancel()
                    except Exception as exc:
                        logger.warning("cancel failed for %s: %s", session_id, exc)
            return
        if not self._initialized:
            return
        # Notifications without a handler (e.g. session/update from client)
        # are ignored per JSON-RPC semantics.

    # ------------------------------------------------------------------
    # Method dispatch
    # ------------------------------------------------------------------

    async def _dispatch(self, method: str, params: dict[str, Any]) -> Any:
        if method == "initialize":
            return self._initialize(params)
        if not self._initialized:
            raise _RpcError(ERR_INVALID_REQUEST, "Not initialized")
        if method == "session/new":
            return await self._new_session(params)
        if method == "session/prompt":
            return await self._prompt(params)
        if method == "session/cancel":
            await self._handle_notification("session/cancel", params)
            return {}
        raise _RpcError(ERR_METHOD_NOT_FOUND, f"Method not found: {method}")

    def _initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        version = params.get("protocolVersion")
        if isinstance(version, bool) or not isinstance(version, int):
            raise _RpcError(ERR_INVALID_PARAMS, "protocolVersion must be an integer")
        if not 0 <= version <= 65535:
            raise _RpcError(ERR_INVALID_PARAMS, "protocolVersion out of range 0..65535")
        if version < ACP_PROTOCOL_VERSION:
            raise _RpcError(
                ERR_UNSUPPORTED_VERSION,
                "Unsupported protocol version",
                {"requested": version, "supported": [ACP_PROTOCOL_VERSION]},
            )
        self._initialized = True
        return {
            "protocolVersion": ACP_PROTOCOL_VERSION,
            "agentCapabilities": {
                "loadSession": False,
                "promptCapabilities": {
                    "image": False,
                    "audio": False,
                    "embeddedContext": False,
                },
                "mcpCapabilities": {"http": False, "sse": False},
            },
            "agentInfo": {
                "name": "encre-agent",
                "title": "Encre Agent",
                "version": HARNESS_VERSION,
            },
            "authMethods": [],
        }

    def _make_sdk(self, config: EncreConfig) -> Any:
        if self._sdk_factory is not None:
            sdk = self._sdk_factory(config)
        else:
            sdk = EncreSDK.from_config(
                config, register_builtins=self._register_builtins
            )
        registry = getattr(sdk, "tool_registry", None)
        if registry is not None:
            install_code_mode_tool(registry)
        return sdk

    async def _new_session(self, params: dict[str, Any]) -> dict[str, Any]:
        cwd = params.get("cwd")
        if not isinstance(cwd, str) or not cwd or not os.path.isabs(cwd):
            raise _RpcError(ERR_INVALID_PARAMS, "cwd must be an absolute path")
        mcp_servers = params.get("mcpServers")
        if mcp_servers is not None and not isinstance(mcp_servers, list):
            raise _RpcError(ERR_INVALID_PARAMS, "mcpServers must be an array")
        if mcp_servers:
            # MCP is not advertised in initialize; continue without it and
            # leave a trace rather than failing the whole session.
            logger.warning(
                "ignoring %d MCP server configuration(s): unsupported",
                len(mcp_servers),
            )
        config = copy.deepcopy(self._base_config) if self._base_config is not None else EncreConfig()
        config.workspace = cwd
        sdk = self._make_sdk(config)
        session_id = f"encre-{uuid.uuid4().hex}"
        self._sessions[session_id] = _AcpSession(
            session_id=session_id, sdk=sdk, cwd=cwd
        )
        return {"sessionId": session_id}

    async def _prompt(self, params: dict[str, Any]) -> dict[str, Any]:
        session_id = params.get("sessionId")
        if not isinstance(session_id, str) or not session_id:
            raise _RpcError(ERR_INVALID_PARAMS, "sessionId must be a string")
        session = self._sessions.get(session_id)
        if session is None:
            raise _RpcError(ERR_INVALID_PARAMS, f"Unknown sessionId: {session_id}")
        prompt = params.get("prompt")
        if not isinstance(prompt, list) or not prompt:
            raise _RpcError(ERR_INVALID_PARAMS, "prompt must be a non-empty array")
        texts: list[str] = []
        for item in prompt:
            if not isinstance(item, dict) or item.get("type") != "text":
                raise _RpcError(
                    ERR_INVALID_PARAMS,
                    "only text prompt content is supported",
                )
            text = item.get("text")
            if not isinstance(text, str):
                raise _RpcError(ERR_INVALID_PARAMS, "text prompt item requires 'text'")
            texts.append(text)
        if session.busy:
            raise _RpcError(ERR_INVALID_REQUEST, "Session is busy with another prompt")

        session.busy = True
        session.task = asyncio.current_task()
        finish_reason = ""
        finish_error = ""
        finish_code = ""
        try:
            async for event in session.sdk.run("\n".join(texts)):
                if isinstance(event, TextDelta):
                    self._send_update(session_id, {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": event.text},
                    })
                elif isinstance(event, ThinkingDelta):
                    self._send_update(session_id, {
                        "sessionUpdate": "agent_thought_chunk",
                        "content": {"type": "text", "text": event.text},
                    })
                elif isinstance(event, ToolCallStart):
                    session.last_tool_call_id = event.id
                    session.tool_inputs[event.id] = ""
                    self._send_update(session_id, {
                        "sessionUpdate": "tool_call",
                        "toolCallId": event.id,
                        "title": event.name,
                        "kind": _tool_kind(event.name),
                        "status": "in_progress",
                        "rawInput": {},
                    })
                elif isinstance(event, ToolCallDelta):
                    session.tool_inputs[event.id] = (
                        session.tool_inputs.get(event.id, "") + str(event.value or "")
                    )
                elif isinstance(event, ToolCallEnd):
                    raw = session.tool_inputs.pop(event.id, "")
                    parsed: Any = {}
                    if raw:
                        try:
                            parsed = json.loads(raw)
                        except (TypeError, ValueError):
                            parsed = {"raw": raw}
                    self._send_update(session_id, {
                        "sessionUpdate": "tool_call_update",
                        "toolCallId": event.id,
                        "rawInput": parsed if isinstance(parsed, dict) else {"raw": raw},
                    })
                elif isinstance(event, ToolResult):
                    self._send_update(session_id, {
                        "sessionUpdate": "tool_call_update",
                        "toolCallId": event.id,
                        "status": "failed" if event.is_error else "completed",
                        "rawOutput": _truncate(event.content),
                        "content": [{
                            "type": "content",
                            "content": {"type": "text", "text": _truncate(event.content)},
                        }],
                    })
                elif isinstance(event, PermissionRequest):
                    decision, remember = await self._request_permission(
                        session_id, session, event
                    )
                    session.sdk.loop.resolve_permission(decision, remember)
                elif isinstance(event, BackendError):
                    logger.warning("backend error: %s", event.error)
                elif isinstance(event, Finish):
                    finish_reason = str(event.reason or "")
                    finish_error = str(event.error or "")
                    finish_code = str(event.error_code or "")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("prompt failed session=%s", session_id)
            raise _RpcError(ERR_INTERNAL, f"{type(exc).__name__}: {exc}") from exc
        finally:
            session.busy = False
            session.task = None

        if finish_reason == "error" and finish_error:
            logger.warning(
                "turn ended with error session=%s code=%s error=%s",
                session_id,
                finish_code,
                finish_error[:300],
            )
        return {"stopReason": _stop_reason(finish_reason)}

    async def _request_permission(
        self,
        session_id: str,
        session: _AcpSession,
        event: PermissionRequest,
    ) -> tuple[bool, bool]:
        tool_call_id = session.last_tool_call_id or f"perm-{uuid.uuid4().hex[:8]}"
        options = [
            {"optionId": "allow-once", "name": "Allow once", "kind": "allow_once"},
            {"optionId": "allow-always", "name": "Always allow", "kind": "allow_always"},
            {"optionId": "reject-once", "name": "Reject", "kind": "reject_once"},
            {"optionId": "reject-always", "name": "Reject always", "kind": "reject_always"},
        ]
        try:
            result = await self._request(
                "session/request_permission",
                {
                    "sessionId": session_id,
                    "toolCall": {
                        "toolCallId": tool_call_id,
                        "title": event.tool_name,
                        "kind": _tool_kind(event.tool_name),
                        "status": "pending",
                        "rawInput": {},
                    },
                    "options": options,
                },
            )
        except Exception as exc:
            logger.warning(
                "permission request failed (%s); denying %s",
                exc,
                event.tool_name,
            )
            return False, False

        result = result if isinstance(result, dict) else {}
        outcome = result.get("outcome")
        if not isinstance(outcome, dict):
            outcome = result
        if str(outcome.get("outcome", "")) != "selected":
            return False, False
        option_id = str(outcome.get("optionId", ""))
        if option_id == "allow-always":
            return True, True
        if option_id == "allow-once":
            return True, False
        return False, False

    async def _cleanup(self) -> None:
        self._closed = True
        for task in list(self._tasks):
            if not task.done():
                task.cancel()
        for future in list(self._pending.values()):
            if not future.done():
                future.cancel()
        self._pending.clear()
        for session in list(self._sessions.values()):
            closer = getattr(session.sdk, "aclose", None)
            if callable(closer):
                try:
                    await closer()
                except Exception as exc:  # pragma: no cover - defensive
                    logger.warning("session close failed: %s", exc)
        self._sessions.clear()


def _stop_reason(finish_reason: str) -> str:
    mapping = {
        "stop": "end_turn",
        "max_tokens": "max_tokens",
        "length": "max_tokens",
        "cancelled": "cancelled",
        "cancelled_by_user": "cancelled",
        "content_filter": "refusal",
        "refusal": "refusal",
        "error": "end_turn",
    }
    return mapping.get(finish_reason, "end_turn")


def build_arg_parser():
    """Build the CLI parser for the ACP entry point."""
    import argparse

    from encre_agent.cli_config import add_runtime_arguments

    parser = argparse.ArgumentParser(
        prog="python -m encre_agent.acp",
        description="Serve the Encre agent over the Agent Client Protocol (stdio).",
    )
    add_runtime_arguments(parser)
    parser.add_argument(
        "--no-builtins", action="store_true",
        help="Do not register the harness's six builtin tools.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the ACP stdio server."""
    from encre_agent.cli_config import load_runtime_config
    from encre_agent.file_store import install_storage

    args = build_arg_parser().parse_args(argv)
    install_storage()
    config = load_runtime_config(args)
    server = AcpServer(config, register_builtins=not args.no_builtins)
    try:
        return asyncio.run(server.serve())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
