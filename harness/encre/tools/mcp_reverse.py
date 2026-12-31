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

__doc__ = """Server->client JSON-RPC request handling (elicitation, roots, sampling).

Pure protocol helper module (leaf): no transport or httpx imports.  Used by both
the stdio transport and the Streamable HTTP transport, as well as ``MCPClient``.
"""


import inspect
import os
from pathlib import Path
from typing import Any
from encre.logging_config import get_logger

logger = get_logger("encre.tools.mcp.reverse")

JSONRPC_VERSION = "2.0"
METHOD_NOT_FOUND = -32601
INTERNAL_ERROR = -32603

_UNSET = object()


def _path_to_uri(value: str) -> str:
    if "://" in value:
        return value
    return Path(os.path.abspath(value)).as_uri()


def _to_root(item: Any) -> dict[str, Any] | None:
    if isinstance(item, dict):
        if "uri" in item:
            return dict(item)
        raw = item.get("root") if item.get("root") is not None else item.get("path")
        if raw is None:
            return None
        out: dict[str, Any] = {"uri": _path_to_uri(str(raw))}
        if item.get("name") is not None:
            out["name"] = str(item["name"])
        return out
    if isinstance(item, (str, os.PathLike)):
        text = os.fspath(item)
        name = text.rstrip("/\\").replace("\\", "/").rsplit("/", 1)[-1] or text
        return {"uri": _path_to_uri(text), "name": name}
    return None


def normalize_roots(roots: Any) -> list[dict[str, Any]]:
    """Normalize configured roots (path string, dict with ``root``/``roots``, list)."""
    if roots is None:
        return []
    if isinstance(roots, dict) and "uri" not in roots and ("roots" in roots or "root" in roots):
        inner = roots.get("roots") if "roots" in roots else roots.get("root")
        return normalize_roots(inner)
    if isinstance(roots, (list, tuple, set)):
        out: list[dict[str, Any]] = []
        for item in roots:
            root = _to_root(item)
            if root is not None:
                out.append(root)
        return out
    single = _to_root(roots)
    return [single] if single is not None else []


async def call_callback(cb: Any, params: dict[str, Any]) -> Any:
    """Call a sync or async callback, passing ``params`` unless it takes zero args."""
    use_arg = True
    try:
        if not list(inspect.signature(cb).parameters.values()):
            use_arg = False
    except (ValueError, TypeError):
        use_arg = True
    res = cb(params) if use_arg else cb()
    return await res if inspect.isawaitable(res) else res


async def handle_server_request(
    message: dict[str, Any],
    *,
    on_elicitation: Any = None,
    on_roots_list: Any = None,
    on_sampling: Any = None,
    roots: Any = None,
) -> dict[str, Any]:
    """Handle one server->client JSON-RPC request and return its response dict."""
    req_id = message.get("id")
    method = str(message.get("method") or "")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}

    def _ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": JSONRPC_VERSION, "id": req_id, "result": result}

    def _err(code: int, msg: str) -> dict[str, Any]:
        return {"jsonrpc": JSONRPC_VERSION, "id": req_id, "error": {"code": code, "message": msg}}

    if method == "elicitation/create":
        if callable(on_elicitation):
            try:
                res = await call_callback(on_elicitation, params)
                if isinstance(res, dict):
                    return _ok(res)
            except Exception as exc:
                logger.warning("MCP elicitation callback failed: %s", exc)
        return _ok({"action": "decline"})

    if method == "roots/list":
        if callable(on_roots_list):
            try:
                res = await call_callback(on_roots_list, params)
                if isinstance(res, dict) and "roots" in res:
                    return _ok({"roots": normalize_roots(res["roots"])})
                if res is not None:
                    return _ok({"roots": normalize_roots(res)})
            except Exception as exc:
                logger.warning("MCP roots/list callback failed: %s", exc)
        return _ok({"roots": normalize_roots(roots)})

    if method == "sampling/createMessage":
        if callable(on_sampling):
            try:
                res = await call_callback(on_sampling, params)
                if isinstance(res, dict):
                    return _ok(res)
                return _err(INTERNAL_ERROR, "Invalid sampling response")
            except Exception as exc:
                logger.warning("MCP sampling callback failed: %s", exc)
                return _err(INTERNAL_ERROR, f"sampling failed: {exc}")
        return _err(METHOD_NOT_FOUND, "sampling not supported")

    if method == "ping":
        return _ok({})

    return _err(METHOD_NOT_FOUND, "Method not found")


class MCPReverseRequestHandlers:
    """Mixin holding server->client callbacks shared by client and transports."""

    def configure_handlers(
        self,
        on_elicitation: Any = _UNSET,
        on_roots_list: Any = _UNSET,
        on_sampling: Any = _UNSET,
        roots: Any = _UNSET,
    ) -> None:
        for attr, val in (
            ("_on_elicitation", on_elicitation),
            ("_on_roots_list", on_roots_list),
            ("_on_sampling", on_sampling),
            ("_roots", roots),
        ):
            if val is not _UNSET:
                setattr(self, attr, val)

    async def handle_server_request(self, message: dict[str, Any]) -> dict[str, Any]:
        """Handle a server->client JSON-RPC request message."""
        return await handle_server_request(
            message,
            on_elicitation=getattr(self, "_on_elicitation", None),
            on_roots_list=getattr(self, "_on_roots_list", None),
            on_sampling=getattr(self, "_on_sampling", None),
            roots=getattr(self, "_roots", None),
        )

    _handle_server_request = handle_server_request
