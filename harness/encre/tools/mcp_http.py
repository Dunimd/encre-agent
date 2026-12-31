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

__doc__ = """MCP Streamable HTTP transport (sessions, SSE, bearer/OAuth2, reverse requests).

Reuses the async httpx client created by ``_mcp_transport.HttpTransport`` (the
network seam owner); this module never imports httpx directly.
"""


import contextlib
import json
from typing import Any

from encre.capabilities import net as _net
from encre.tools._mcp_transport import (
    HttpTransport as _BaseHttpTransport,
)
from encre.tools._mcp_transport import (
    MCPTransportError,
)
from encre.tools.mcp_auth import MCPAuthTokenProvider
from encre.tools.mcp_reverse import MCPReverseRequestHandlers
from encre.tools.mcp_sse import MCPSSEDecoder
from encre.logging_config import get_logger

logger = get_logger("encre.tools.mcp.http")

DEFAULT_PROTOCOL_VERSION = "2025-06-18"


def _header_get(headers: Any, name: str) -> str | None:
    """Case-insensitive header lookup supporting httpx.Headers and plain dicts."""
    if not headers:
        return None
    getter = getattr(headers, "get", None)
    if callable(getter):
        val = getter(name)
        if val is None:
            val = getter(name.lower())
        if val is not None:
            return str(val)
    try:
        items = list(headers.items())
    except AttributeError:
        return None
    low = name.lower()
    for k, v in items:
        if str(k).lower() == low:
            return str(v)
    return None


async def _text_lines(response: Any):
    """Fallback async line iterator for response fakes without ``aiter_lines``."""
    text = getattr(response, "text", "") or ""
    if not text and getattr(response, "content", None):
        text = response.content.decode("utf-8", errors="replace")
    for line in str(text).split("\n"):
        yield line


class MCPStreamableHTTPTransport(_BaseHttpTransport, MCPReverseRequestHandlers):
    """Streamable HTTP transport with session headers, SSE, auth and reverse requests."""

    def __init__(
        self,
        server_url: str,
        timeout: float = 60.0,
        headers: dict[str, str] | None = None,
        *,
        auth: Any = None,
        server_name: str | None = None,
        protocol_version: str | None = None,
        last_event_id: str | None = None,
        http_client: Any = None,
        on_elicitation: Any = None,
        on_roots_list: Any = None,
        on_sampling: Any = None,
        roots: Any = None,
    ) -> None:
        super().__init__(server_url, timeout=timeout, headers=headers)
        self._server_name = server_name
        self._auth = MCPAuthTokenProvider(auth=auth, server_name=server_name)
        self._auth_config = self._auth.auth  # kept for introspection/back-compat
        self._protocol_version = protocol_version or DEFAULT_PROTOCOL_VERSION
        self._last_event_id = last_event_id or (_header_get(headers, "Last-Event-ID") if headers else None)
        self._injected_client = http_client
        self._owns_client = True
        self.configure_handlers(
            on_elicitation=on_elicitation,
            on_roots_list=on_roots_list,
            on_sampling=on_sampling,
            roots=roots,
        )

    @property
    def protocol_version(self) -> str:
        """Negotiated (or configured) MCP protocol version."""
        return self._protocol_version

    def set_protocol_version(self, version: str) -> None:
        if version:
            self._protocol_version = version

    def set_auth(self, auth: Any) -> None:
        """Set or replace auth configuration and invalidate cached tokens."""
        self._auth.set_auth(auth)
        self._auth_config = self._auth.auth

    async def connect(self) -> None:
        if self._connected and self._client is not None:
            return
        self._session_id = None
        self._request_id = 0
        injected = self._injected_client if self._injected_client is not None else self._client
        if injected is not None:
            self._client = injected
            self._owns_client = False
            self._connected = True
            logger.debug("MCP HTTP transport using provided async client for %s", self._server_url)
            return
        await super().connect()

    async def disconnect(self) -> None:
        """Close MCP session with DELETE (best effort) and close owned client."""
        client = self._client
        if client is not None and self._session_id:
            try:
                self._check_policy(self._server_url)
                await client.delete(self._server_url, headers=self._http_headers(token=self._sync_token()))
            except Exception as exc:
                logger.debug("MCP session DELETE failed (ignored): %s", exc)
        if client is not None and self._owns_client:
            with contextlib.suppress(Exception):
                await client.aclose()
        self._client = None
        self._connected = False
        self._session_id = None

    async def send_message(self, message: dict[str, Any]) -> dict[str, Any]:
        """Send a JSON-RPC request via POST and return its matching response."""
        if not self.is_connected or self._client is None:
            raise MCPTransportError("HTTP transport is not connected")
        self._request_id += 1
        message["id"] = self._request_id
        return await self._post_message(message, expected_id=self._request_id)

    async def send_notification(self, message: dict[str, Any]) -> None:
        """Send a JSON-RPC notification via POST."""
        if not self.is_connected or self._client is None:
            raise MCPTransportError("HTTP transport is not connected")
        message.pop("id", None)
        await self._post_message(message, is_notification=True)

    def _check_policy(self, url: str) -> None:
        """Enforce sandbox egress policy when the sandbox guard is active."""
        from encre.sandbox.guard import is_active
        if is_active():
            _net.check_url(url)

    def _sync_token(self) -> str | None:
        """Best-effort non-network token lookup for teardown headers."""
        if not self._auth.enabled:
            return None
        cfg = self._auth.auth or {}
        if cfg.get("type") == "bearer":
            import os
            env_name = cfg.get("token_env")
            return os.environ.get(str(env_name)) if env_name else None
        return self._auth.access_token

    async def _post_oauth_form(self, token_url: str, form: dict[str, Any]) -> Any:
        """POST OAuth2 form fields via the transport's async httpx client."""
        if self._client is None:
            await self.connect()
        assert self._client is not None
        return await self._client.post(
            token_url,
            data=form,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
        )

    def _http_headers(self, token: str | None = None) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        if self._protocol_version:
            headers["MCP-Protocol-Version"] = self._protocol_version
        if self._last_event_id:
            headers["Last-Event-ID"] = self._last_event_id
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def _post_message(
        self,
        message: dict[str, Any],
        is_notification: bool = False,
        expected_id: Any = None,
    ) -> dict[str, Any]:
        """POST JSON-RPC message, handling session, auth, 401 retry and SSE/JSON parsing."""
        request_body = json.dumps(message, ensure_ascii=False).encode("utf-8")
        for attempt in range(2):
            if self._client is None:
                raise MCPTransportError("HTTP transport is not connected")
            self._check_policy(self._server_url)
            token = await self._auth.get_token(
                self._post_oauth_form, self._check_policy, force_refresh=attempt > 0
            )
            try:
                response = await self._client.post(
                    self._server_url,
                    content=request_body,
                    headers=self._http_headers(token=token),
                )
            except Exception as exc:
                raise MCPTransportError(f"MCP HTTP transport error to {self._server_url}: {exc}") from exc

            session_id = _header_get(getattr(response, "headers", None), "Mcp-Session-Id")
            if session_id:
                self._session_id = session_id

            status = int(getattr(response, "status_code", 200) or 200)
            if status == 401 and self._auth.enabled and attempt == 0:
                logger.debug("MCP HTTP 401 received; refreshing token and retrying once")
                self._auth.invalidate()
                continue
            if status >= 400:
                raise MCPTransportError(f"MCP HTTP request failed with status {status}")

            content_type = (_header_get(getattr(response, "headers", None), "Content-Type") or "").lower()
            content = getattr(response, "content", b"") or b""
            if is_notification and not content:
                return {"_notification": True}
            if not content:
                return {}
            if "text/event-stream" in content_type:
                return await self._parse_sse_response(response, expected_id=expected_id)
            try:
                parsed = json.loads(content)
            except Exception:
                raise MCPTransportError(
                    f"Unexpected MCP HTTP response (status={status}, content-type={content_type})"
                ) from None
            if isinstance(parsed, dict):
                return parsed
            raise MCPTransportError("MCP HTTP JSON response is not an object")
        raise MCPTransportError("MCP HTTP request failed after retry")

    # ------------------------------------------------------------------
    # SSE stream handling
    # ------------------------------------------------------------------

    async def _parse_sse_response(self, response: Any, expected_id: Any = None) -> dict[str, Any]:
        """Parse SSE body, serving server requests and returning matching response."""
        decoder = MCPSSEDecoder(last_event_id=self._last_event_id)
        last_response: dict[str, Any] | None = None

        async def _consume(payloads: list[str]) -> dict[str, Any] | None:
            nonlocal last_response
            self._last_event_id = decoder.last_event_id
            for payload in payloads:
                found = await self._handle_sse_payload(payload, expected_id)
                if found is not None:
                    last_response = found
                    if expected_id is not None:
                        return found
            return None

        lines = response.aiter_lines() if hasattr(response, "aiter_lines") else _text_lines(response)
        async for raw_line in lines:
            line = raw_line.decode("utf-8", errors="replace") if isinstance(raw_line, bytes) else str(raw_line)
            ready = await _consume(decoder.feed_line(line))
            if ready is not None:
                return ready

        ready = await _consume(decoder.flush())
        if ready is not None:
            return ready
        if last_response is None:
            raise MCPTransportError("SSE stream ended without a valid JSON-RPC response")
        return last_response

    async def _handle_sse_payload(self, payload: str, expected_id: Any) -> dict[str, Any] | None:
        if not payload.strip():
            return None
        try:
            msg = json.loads(payload)
        except json.JSONDecodeError:
            # Fallback for servers splitting a compact JSON string mid-token across data: lines.
            try:
                msg = json.loads(payload.replace("\n", ""))
            except json.JSONDecodeError:
                logger.debug("Skipping non-JSON SSE data chunk")
                return None
        if not isinstance(msg, dict):
            return None
        method = msg.get("method")
        has_id = "id" in msg and msg.get("id") is not None
        if method and has_id:
            await self._reply_server_request(msg)
            return None
        if method:
            logger.debug("SSE server notification: method=%s", method)
            return None
        if "id" in msg or "result" in msg or "error" in msg:
            if expected_id is not None and msg.get("id") != expected_id:
                logger.debug("Ignoring SSE response id=%s (expected %s)", msg.get("id"), expected_id)
                return None
            return msg
        return None

    async def _reply_server_request(self, request_msg: dict[str, Any]) -> None:
        """Handle server request from SSE and POST JSON-RPC response back to endpoint."""
        response_msg = await self._handle_server_request(request_msg)
        try:
            if self._client is None:
                return
            self._check_policy(self._server_url)
            token = await self._auth.get_token(self._post_oauth_form, self._check_policy)
            body = json.dumps(response_msg, ensure_ascii=False).encode("utf-8")
            await self._client.post(
                self._server_url,
                content=body,
                headers=self._http_headers(token=token),
            )
        except Exception as exc:
            logger.warning("Failed to POST response for MCP server request: %s", exc)
