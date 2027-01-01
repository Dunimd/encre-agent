#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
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

__doc__ = """ACP (Agent Client Protocol) subagent provider for the delegation engine.

A ``DelegationKind.PROVIDER`` request with ``provider="acp"`` launches an
external ACP agent over newline-delimited JSON-RPC 2.0 (stdio), performs the
``initialize -> session/new -> session/prompt`` handshake, collects streamed
``session/update`` text chunks and maps the terminal ``stopReason`` onto
:class:`DelegationResult`.  Durable claims, timeouts, cancellation ownership
and handle status stay in :class:`~encre.delegation.engine.DelegationEngine`.

The child receives the same minimal environment policy as external CLI
bundles; agent-initiated filesystem/terminal requests are refused with
JSON-RPC ``Method not found`` and permission requests follow ``deny`` unless
the parent request's ``permission_mode`` is ``bypass`` (or the caller sets
``provider_options.permission_policy = "allow"``).
"""

import asyncio
import contextlib
import json
import os
from collections.abc import Mapping
from typing import Any

from encre.capabilities.process import (
    CREATE_NEW_PROCESS_GROUP,
    PIPE,
    create_subprocess_exec,
)
from encre.contracts.delegation import (
    DelegationRequest,
    DelegationResult,
    DelegationStatus,
)
from encre.contracts.version import HARNESS_VERSION
from encre.delegation.bundle import (
    _IS_WINDOWS,
    _kill_process_tree,
    build_minimal_child_env,
)
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["AcpProvider"]

_ACP_PROTOCOL_VERSION = 1
_DEFAULT_TIMEOUT_S = 120.0
_CANCEL_TIMEOUT_S = 2.0
_MAX_STDERR_CHARS = 4000
_RPC_METHOD_NOT_FOUND = -32601
_COMPLETED_STOP_REASONS = frozenset(
    {"end_turn", "max_tokens", "max_turn_requests", "refusal"}
)


class _AcpRpcError(RuntimeError):
    """JSON-RPC error returned by the remote ACP agent."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = int(code)
        self.message = str(message)
        self.data = data


class _AcpConnection:
    """One stdio JSON-RPC connection to an external ACP agent process."""

    def __init__(
        self,
        proc: Any,
        *,
        permission_policy: str = "deny",
        permission_handler: Any = None,
    ) -> None:
        self._proc = proc
        self._permission_policy = permission_policy
        self._permission_handler = permission_handler
        self._next_id = 0
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._write_lock = asyncio.Lock()
        self._chunks: list[str] = []
        self._stderr = bytearray()
        self._read_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self.session_id = ""

    def start(self) -> None:
        self._read_task = asyncio.create_task(self._read_loop())
        self._stderr_task = asyncio.create_task(self._drain_stderr())

    @property
    def output_text(self) -> str:
        return "".join(self._chunks)

    @property
    def stderr_tail(self) -> str:
        return bytes(self._stderr).decode("utf-8", errors="replace").strip()

    async def _drain_stderr(self) -> None:
        stderr = getattr(self._proc, "stderr", None)
        if stderr is None:
            return
        try:
            while True:
                chunk = await stderr.read(1024)
                if not chunk:
                    return
                self._stderr.extend(chunk)
                if len(self._stderr) > _MAX_STDERR_CHARS:
                    del self._stderr[: len(self._stderr) - _MAX_STDERR_CHARS]
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.debug("ACP stderr reader ended", exc_info=True)

    async def _read_loop(self) -> None:
        stdout = getattr(self._proc, "stdout", None)
        if stdout is None:
            self._fail_pending(RuntimeError("ACP agent has no stdout"))
            return
        try:
            while True:
                line = await stdout.readline()
                if not line:
                    break
                if isinstance(line, bytes):
                    line = line.decode("utf-8", errors="replace")
                if not line.strip():
                    continue
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    logger.debug("ACP agent emitted invalid JSON: %s", line[:200])
                    continue
                if isinstance(message, dict):
                    await self._handle_message(message)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("ACP read loop ended: %s", exc)
        finally:
            self._fail_pending(RuntimeError("ACP agent closed stdout"))

    def _fail_pending(self, error: Exception) -> None:
        for future in list(self._pending.values()):
            if not future.done():
                future.set_exception(error)
        self._pending.clear()

    async def _handle_message(self, message: dict[str, Any]) -> None:
        if "method" in message:
            if "id" in message:
                await self._handle_agent_request(message)
            else:
                self._handle_notification(message)
            return
        req_id = message.get("id")
        future = self._pending.pop(req_id, None) if isinstance(req_id, int) else None
        if future is None or future.done():
            return
        error = message.get("error")
        if error is not None:
            payload = error if isinstance(error, Mapping) else {}
            future.set_exception(
                _AcpRpcError(
                    int(payload.get("code", -32603)),
                    str(payload.get("message", "ACP agent error")),
                    payload.get("data"),
                )
            )
        else:
            future.set_result(message.get("result"))

    async def _handle_agent_request(self, message: dict[str, Any]) -> None:
        req_id = message.get("id")
        method = str(message.get("method") or "")
        if method == "session/request_permission":
            params = message.get("params")
            params = params if isinstance(params, dict) else {}
            outcome = await self._permission_outcome(params)
            result: dict[str, Any] = {"outcome": outcome}
        else:
            await self._write(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": _RPC_METHOD_NOT_FOUND,
                        "message": f"Method not found: {method}",
                    },
                }
            )
            return
        await self._write({"jsonrpc": "2.0", "id": req_id, "result": result})

    async def _permission_outcome(
        self, params: Mapping[str, Any]
    ) -> dict[str, str]:
        options = params.get("options")
        options = options if isinstance(options, list) else []

        def _option_id(kind: str) -> str:
            for option in options:
                if not isinstance(option, Mapping):
                    continue
                if str(option.get("kind") or "") != kind:
                    continue
                option_id = option.get("optionId")
                if isinstance(option_id, str) and option_id:
                    return option_id
            return ""

        def _selected(option_id: str) -> dict[str, str]:
            if not option_id:
                return {"outcome": "cancelled"}
            return {"outcome": "selected", "optionId": option_id}

        if self._permission_handler is not None:
            try:
                decision = self._permission_handler(params)
                if hasattr(decision, "__await__"):
                    decision = await decision
            except Exception:
                logger.debug("ACP permission handler failed; denying", exc_info=True)
                decision = False
            if decision is True:
                return _selected(
                    _option_id("allow_once") or _option_id("allow_always")
                )
            if decision is False:
                return _selected(
                    _option_id("reject_once") or _option_id("reject_always")
                )
            if isinstance(decision, str) and decision:
                # Either an explicit optionId or a canonical kind/decision name.
                if any(
                    isinstance(option, Mapping)
                    and str(option.get("optionId") or "") == decision
                    for option in options
                ):
                    return _selected(decision)
                alias = {
                    "allow": "allow_once",
                    "allow_once": "allow_once",
                    "allow_always": "allow_always",
                    "deny": "reject_once",
                    "reject": "reject_once",
                    "reject_once": "reject_once",
                    "reject_always": "reject_always",
                }.get(decision.strip().lower(), "")
                if alias:
                    return _selected(_option_id(alias))
            if decision is not None:
                return _selected(
                    _option_id("reject_once") or _option_id("reject_always")
                )

        if self._permission_policy == "allow":
            option_id = _option_id("allow_once") or _option_id("allow_always")
        else:
            option_id = _option_id("reject_once") or _option_id("reject_always")
        return _selected(option_id)

    def _handle_notification(self, message: dict[str, Any]) -> None:
        if str(message.get("method") or "") != "session/update":
            return
        params = message.get("params")
        if not isinstance(params, Mapping):
            return
        update = params.get("update")
        if not isinstance(update, Mapping):
            return
        if str(update.get("sessionUpdate") or "") != "agent_message_chunk":
            return
        content = update.get("content")
        if not isinstance(content, Mapping) or content.get("type") != "text":
            return
        text = content.get("text")
        if isinstance(text, str) and text:
            self._chunks.append(text)

    async def _write(self, message: dict[str, Any]) -> None:
        stdin = getattr(self._proc, "stdin", None)
        if stdin is None:
            raise RuntimeError("ACP agent has no stdin")
        payload = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
        async with self._write_lock:
            stdin.write(payload)
            await stdin.drain()

    async def request(self, method: str, params: dict[str, Any]) -> Any:
        self._next_id += 1
        req_id = self._next_id
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._pending[req_id] = future
        try:
            await self._write(
                {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}
            )
            return await future
        except BaseException:
            self._pending.pop(req_id, None)
            raise

    async def notify(self, method: str, params: dict[str, Any]) -> None:
        await self._write({"jsonrpc": "2.0", "method": method, "params": params})

    async def cancel_session(self) -> None:
        if not self.session_id:
            return
        try:
            await asyncio.wait_for(
                self.notify("session/cancel", {"sessionId": self.session_id}),
                _CANCEL_TIMEOUT_S,
            )
        except BaseException:
            logger.debug("ACP session/cancel notification failed", exc_info=True)

    async def aclose(self) -> None:
        proc = self._proc
        if getattr(proc, "returncode", None) is None:
            _kill_process_tree(proc)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), timeout=5.0)
        for task in (self._read_task, self._stderr_task):
            if task is not None and not task.done():
                task.cancel()
        for task in (self._read_task, self._stderr_task):
            if task is not None:
                with contextlib.suppress(BaseException):
                    await task
        self._fail_pending(RuntimeError("ACP connection closed"))
        stdin = getattr(proc, "stdin", None)
        closer = getattr(stdin, "close", None)
        if callable(closer):
            with contextlib.suppress(Exception):
                closer()


def _resolve_cwd(options: Mapping[str, Any], request: DelegationRequest) -> str:
    raw_cwd = options.get("cwd") or request.cwd or os.getcwd()
    return os.path.abspath(str(raw_cwd))


class AcpProvider:
    """Delegation provider that runs one prompt against an external ACP agent."""

    name = "acp"

    def __init__(
        self,
        process_factory: Any = None,
        permission_handler: Any = None,
    ) -> None:
        self._process_factory = process_factory
        self._permission_handler = permission_handler

    async def _spawn(
        self,
        argv: list[str],
        cwd: str,
        env: dict[str, str],
    ) -> Any:
        if self._process_factory is not None:
            return await self._process_factory(argv, cwd, env)
        popen_kwargs: dict[str, Any] = {
            "stdin": PIPE,
            "stdout": PIPE,
            "stderr": PIPE,
            "cwd": cwd,
            "env": env,
        }
        if _IS_WINDOWS:
            popen_kwargs["creationflags"] = CREATE_NEW_PROCESS_GROUP
        else:
            popen_kwargs["start_new_session"] = True
        return await create_subprocess_exec(*argv, **popen_kwargs)

    async def run(self, request: DelegationRequest) -> DelegationResult:
        """Launch the configured ACP agent and complete one prompt turn."""
        options = dict(request.provider_options or {})
        command = options.get("command") or request.command
        if not isinstance(command, (list, tuple)) or not command or not all(
            isinstance(part, str) and part.strip() for part in command
        ):
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error="ACP provider requires command as a non-empty list of strings",
                content="",
            )
        argv = [str(part) for part in command]

        cwd = _resolve_cwd(options, request)
        allowlist = options.get("env_allowlist")
        if allowlist is None:
            allowlist = request.env_allowlist
        if not isinstance(allowlist, (list, tuple)) or not all(
            isinstance(key, str) for key in allowlist
        ):
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error="ACP provider env_allowlist must be a list of strings",
                content="",
            )
        extra_env = options.get("env") or {}
        if not isinstance(extra_env, Mapping) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in extra_env.items()
        ):
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error="ACP provider env must map strings to strings",
                content="",
            )
        env = build_minimal_child_env(list(allowlist))
        env.update(extra_env)

        permission_policy = str(options.get("permission_policy") or "").strip().lower()
        if not permission_policy:
            parent_mode = str(request.permission_mode or "").strip().lower()
            permission_policy = "allow" if parent_mode == "bypass" else "deny"
        if permission_policy not in {"allow", "deny"}:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error="ACP provider permission_policy must be 'allow' or 'deny'",
                content="",
            )
        permission_handler = options.get("permission_handler")
        if permission_handler is None:
            permission_handler = self._permission_handler
        if permission_handler is not None and not callable(permission_handler):
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error="ACP provider permission_handler must be callable",
                content="",
            )

        try:
            timeout = float(
                request.timeout_s
                if request.timeout_s and request.timeout_s > 0
                else options.get("timeout") or options.get("timeout_s") or _DEFAULT_TIMEOUT_S
            )
        except (TypeError, ValueError) as exc:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=f"Invalid ACP provider option: {exc}",
                content="",
            )
        if timeout <= 0:
            timeout = _DEFAULT_TIMEOUT_S

        try:
            proc = await self._spawn(argv, cwd, env)
        except (FileNotFoundError, PermissionError, OSError) as exc:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=f"ACP agent launch failed ({argv[0]}): {exc}",
                content="",
            )
        except Exception as exc:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=f"ACP agent launch failed: {exc}",
                content="",
            )

        conn = _AcpConnection(
            proc,
            permission_policy=permission_policy,
            permission_handler=permission_handler,
        )
        conn.start()
        try:
            return await asyncio.wait_for(
                self._converse(conn, request, cwd),
                timeout=timeout,
            )
        except asyncio.CancelledError:
            await conn.cancel_session()
            raise
        except TimeoutError:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=f"ACP delegation timed out after {timeout:g}s",
                content=conn.output_text,
            )
        except Exception as exc:
            tail = conn.stderr_tail
            detail = f"ACP delegation failed: {exc}"
            if tail:
                detail += f"\n--- stderr ---\n{tail[-_MAX_STDERR_CHARS:]}"
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=detail,
                content=conn.output_text,
            )
        finally:
            await conn.aclose()

    async def _converse(
        self,
        conn: _AcpConnection,
        request: DelegationRequest,
        cwd: str,
    ) -> DelegationResult:
        initialized = await conn.request(
            "initialize",
            {
                "protocolVersion": _ACP_PROTOCOL_VERSION,
                "clientCapabilities": {},
                "clientInfo": {"name": "encre-agent", "version": HARNESS_VERSION},
            },
        )
        if not isinstance(initialized, Mapping):
            raise RuntimeError("ACP initialize returned an invalid payload")
        version = initialized.get("protocolVersion")
        if isinstance(version, bool) or not isinstance(version, int) or version != _ACP_PROTOCOL_VERSION:
            raise RuntimeError(
                f"Unsupported ACP protocol version: {version!r}"
            )
        created = await conn.request(
            "session/new",
            {"cwd": cwd, "mcpServers": []},
        )
        session_id = created.get("sessionId") if isinstance(created, Mapping) else None
        if not isinstance(session_id, str) or not session_id:
            raise RuntimeError("ACP session/new returned no sessionId")
        conn.session_id = session_id
        response = await conn.request(
            "session/prompt",
            {
                "sessionId": session_id,
                "prompt": [{"type": "text", "text": str(request.prompt or "")}],
            },
        )
        stop_reason = (
            response.get("stopReason") if isinstance(response, Mapping) else None
        )
        stop_reason = str(stop_reason or "")
        content = conn.output_text
        if stop_reason == "cancelled":
            return DelegationResult(
                status=DelegationStatus.CANCELLED,
                content=content,
                cancelled=True,
                error="ACP session cancelled",
            )
        if stop_reason not in _COMPLETED_STOP_REASONS:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                content=content,
                error=f"Unexpected ACP stopReason: {stop_reason or 'missing'}",
            )
        return DelegationResult(
            status=DelegationStatus.COMPLETED,
            content=content,
        )
