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

__doc__ = """Async A2A JSON-RPC client with SSE streaming, resubscribe, push config and auth."""


import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from encre.capabilities import net as _net
from encre.logging_config import get_logger

from .auth import A2AClientAuth
from .models import TERMINAL_STATES, new_id

logger = get_logger(__name__)


class A2AError(RuntimeError):
    """Base error raised by the A2A client."""


class A2ARPCError(A2AError):
    """Raised when the server returns a JSON-RPC error object."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(f"A2A JSON-RPC error {code}: {message}")
        self.code = code
        self.message = message
        self.data = data


class _SSEDecoder:
    """Incremental Server-Sent Events frame decoder."""

    def __init__(self) -> None:
        self._data_lines: list[str] = []
        self._event_id: str | None = None

    def feed_line(self, raw_line: str) -> list[dict[str, Any]]:
        line = raw_line.rstrip("\r\n")
        if line == "":
            return self._drain()
        if line.startswith("id:"):
            self._event_id = line[3:].strip() or None
        elif line.startswith("data:"):
            self._data_lines.append(line[5:].lstrip(" "))
        return []

    def flush(self) -> list[dict[str, Any]]:
        return self._drain()

    def _drain(self) -> list[dict[str, Any]]:
        if not self._data_lines:
            return []
        chunk = "\n".join(self._data_lines)
        self._data_lines = []
        event_id, self._event_id = self._event_id, None
        if not chunk.strip() or chunk.strip() == "[DONE]":
            return []
        event = json.loads(chunk)
        if isinstance(event, dict) and event.get("error") and "jsonrpc" in event:
            err = event["error"] or {}
            raise A2ARPCError(
                int(err.get("code", 0)),
                str(err.get("message", "Unknown JSON-RPC error")),
                err.get("data"),
            )
        if (
            isinstance(event, dict)
            and "kind" not in event
            and "result" in event
            and "jsonrpc" in event
        ):
            event = event["result"]
        if isinstance(event, dict):
            if event_id is not None:
                event.setdefault("eventId", event_id)
            return [event]
        return []


class A2AClient:
    """Async client for an A2A server.

    By default requests go through the :mod:`encre.capabilities.net` network
    seam.  Tests or embedders may pass an injected async HTTP client via
    ``http_client``; injected clients are never closed by :meth:`aclose`.
    ``auth`` accepts the same bearer/OAuth2 client_credentials shapes as MCP;
    secrets are read only from environment variables.
    """

    def __init__(
        self,
        base_url: str,
        *,
        http_client: Any = None,
        timeout: float = 30.0,
        auth: Any = None,
    ) -> None:
        self.base_url = str(base_url).rstrip("/")
        if self.base_url.endswith("/rpc"):
            self.rpc_url = self.base_url
            self.well_known_base = self.base_url[: -len("/rpc")]
        else:
            self.rpc_url = self.base_url + "/"
            self.well_known_base = self.base_url
        self._client = http_client
        self.timeout = float(timeout)
        self._auth = A2AClientAuth(auth, http_client=http_client, timeout=timeout)
        self.last_context_id: str | None = None
        self.last_task_id: str | None = None
        self.last_event_id: str | None = None

    async def __aenter__(self) -> A2AClient:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close hook kept for context-manager symmetry (owns no client)."""
        return None

    async def _headers(
        self,
        extra: dict[str, str] | None = None,
        *,
        force_refresh: bool = False,
    ) -> dict[str, str]:
        try:
            return await self._auth.headers(extra, force_refresh=force_refresh)
        except Exception as exc:
            raise A2AError(f"A2A authentication failed: {exc}") from exc

    @staticmethod
    def _status(response: Any) -> int:
        return int(getattr(response, "status_code", getattr(response, "status", 200)) or 200)

    @staticmethod
    def _raise_for_net_status(status: int, url: str, text: str) -> None:
        if status >= 400:
            raise A2AError(f"A2A HTTP error {status} from {url}: {text[:200]}")

    async def _request_json(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        extra = {"Accept": "application/json"}
        for attempt in (0, 1):
            headers = await self._headers(extra, force_refresh=attempt > 0)
            if self._client is not None:
                if method == "GET":
                    response = await self._client.get(url, headers=headers)
                else:
                    response = await self._client.post(url, json=json_body, headers=headers)
                status = self._status(response)
                if status == 401 and self._auth.auth_enabled and attempt == 0:
                    self._auth.invalidate()
                    continue
                if status >= 400:
                    raise A2AError(
                        f"A2A HTTP error {status} from {url}: {getattr(response, 'text', '')[:200]}"
                    )
                return response.json()
            response = await _net.request(
                method,
                url,
                json_body=json_body,
                headers=headers,
                timeout=self.timeout,
            )
            if response.status == 401 and self._auth.auth_enabled and attempt == 0:
                self._auth.invalidate()
                continue
            self._raise_for_net_status(response.status, url, response.text)
            return response.json()
        raise A2AError(f"A2A HTTP 401 from {url} after token refresh")

    async def _rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "id": new_id(),
            "method": method,
            "params": params,
        }
        data = await self._request_json("POST", self.rpc_url, json_body=payload)
        if isinstance(data, dict) and data.get("error"):
            err = data["error"]
            raise A2ARPCError(
                int(err.get("code", 0)),
                str(err.get("message", "Unknown JSON-RPC error")),
                err.get("data"),
            )
        result = data.get("result") if isinstance(data, dict) else None
        return result if isinstance(result, dict) else {"value": result}

    def _record_event_ids(self, event: dict[str, Any]) -> None:
        if event.get("contextId"):
            self.last_context_id = event["contextId"]
        if event.get("taskId"):
            self.last_task_id = event["taskId"]
        if event.get("eventId"):
            self.last_event_id = str(event["eventId"])

    def _build_params(
        self,
        text: str,
        context_id: str | None,
        task_id: str | None,
        metadata: dict[str, Any] | None = None,
        parts: list[Any] | None = None,
    ) -> dict[str, Any]:
        raw_parts = parts if parts is not None else [{"kind": "text", "text": text}]
        message: dict[str, Any] = {
            "kind": "message",
            "role": "user",
            "messageId": new_id(),
            "parts": raw_parts,
        }
        if context_id is not None:
            message["contextId"] = context_id
        if task_id is not None:
            message["taskId"] = task_id
        if metadata is not None:
            message["metadata"] = metadata
        params: dict[str, Any] = {"message": message}
        if context_id is not None:
            params["contextId"] = context_id
        return params

    async def get_agent_card(self) -> dict[str, Any]:
        """Fetch the public remote ``AgentCard`` JSON."""
        url = self.well_known_base + "/.well-known/agent-card.json"
        return await self._request_json("GET", url)

    async def get_authenticated_extended_card(self) -> dict[str, Any]:
        """Fetch the authenticated extended Agent Card via JSON-RPC."""
        return await self._rpc("agent/getAuthenticatedExtendedCard", {})

    async def send_message(
        self,
        text: str = "",
        *,
        context_id: str | None = None,
        task_id: str | None = None,
        blocking: bool = True,
        metadata: dict[str, Any] | None = None,
        parts: list[Any] | None = None,
        push_notification_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send ``message/send`` and return the resulting ``Task`` dict."""
        params = self._build_params(text, context_id, task_id, metadata, parts)
        configuration: dict[str, Any] = {"blocking": bool(blocking)}
        if push_notification_config is not None:
            configuration["pushNotificationConfig"] = push_notification_config
        params["configuration"] = configuration
        task = await self._rpc("message/send", params)
        self.last_task_id = task.get("id", task_id)
        self.last_context_id = task.get("contextId", context_id)
        return task

    async def _stream_rpc(
        self,
        method: str,
        params: dict[str, Any],
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        payload = {
            "jsonrpc": "2.0",
            "id": new_id(),
            "method": method,
            "params": params,
        }
        base_headers = {"Accept": "text/event-stream", **(extra_headers or {})}
        for attempt in (0, 1):
            headers = await self._headers(base_headers, force_refresh=attempt > 0)
            decoder = _SSEDecoder()
            if self._client is not None:
                async with self._client.stream(
                    "POST", self.rpc_url, json=payload, headers=headers
                ) as response:
                    status = self._status(response)
                    if status == 401 and self._auth.auth_enabled and attempt == 0:
                        self._auth.invalidate()
                        continue
                    if status >= 400:
                        raise A2AError(
                            f"A2A HTTP error {status} from {self.rpc_url}"
                        )
                    async for raw_line in response.aiter_lines():
                        for event in decoder.feed_line(raw_line):
                            self._record_event_ids(event)
                            yield event
                    for event in decoder.flush():
                        self._record_event_ids(event)
                        yield event
                return
            response = await _net.request(
                "POST",
                self.rpc_url,
                json_body=payload,
                headers=headers,
                timeout=self.timeout,
            )
            if response.status == 401 and self._auth.auth_enabled and attempt == 0:
                self._auth.invalidate()
                continue
            self._raise_for_net_status(response.status, self.rpc_url, response.text)
            for line in response.text.splitlines():
                for event in decoder.feed_line(line):
                    self._record_event_ids(event)
                    yield event
            for event in decoder.flush():
                self._record_event_ids(event)
                yield event
            return
        raise A2AError(f"A2A HTTP 401 from {self.rpc_url} after token refresh")

    async def stream_message(
        self,
        text: str = "",
        *,
        context_id: str | None = None,
        task_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        parts: list[Any] | None = None,
        push_notification_config: dict[str, Any] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream ``message/stream`` SSE events, yielding decoded JSON dicts."""
        params = self._build_params(text, context_id, task_id, metadata, parts)
        configuration: dict[str, Any] = {"streaming": True, "blocking": False}
        if push_notification_config is not None:
            configuration["pushNotificationConfig"] = push_notification_config
        params["configuration"] = configuration
        async for event in self._stream_rpc("message/stream", params):
            yield event

    async def resubscribe(
        self,
        task_id: str,
        *,
        last_event_id: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Resubscribe to an existing task's SSE event stream."""
        params: dict[str, Any] = {"id": task_id}
        headers: dict[str, str] = {}
        resolved_last = last_event_id or self.last_event_id
        if resolved_last is not None:
            params["lastEventId"] = resolved_last
            headers["Last-Event-ID"] = str(resolved_last)
        async for event in self._stream_rpc("tasks/resubscribe", params, extra_headers=headers):
            yield event

    async def get_task(self, task_id: str) -> dict[str, Any]:
        """Fetch a task by id (``tasks/get``)."""
        return await self._rpc("tasks/get", {"id": task_id})

    async def cancel_task(self, task_id: str) -> dict[str, Any]:
        """Cancel a running task (``tasks/cancel``)."""
        return await self._rpc("tasks/cancel", {"taskId": task_id})

    async def set_push_notification_config(
        self,
        task_id: str,
        url: str,
        *,
        token: str | None = None,
        authentication: dict[str, Any] | None = None,
        config_id: str | None = None,
    ) -> dict[str, Any]:
        """Register a push-notification webhook for one task."""
        config: dict[str, Any] = {"url": url}
        if token is not None:
            config["token"] = token
        if authentication is not None:
            config["authentication"] = authentication
        if config_id is not None:
            config["id"] = config_id
        return await self._rpc(
            "tasks/pushNotificationConfig/set",
            {"taskId": task_id, "pushNotificationConfig": config},
        )

    async def get_push_notification_config(
        self,
        task_id: str,
        config_id: str | None = None,
    ) -> dict[str, Any]:
        """Fetch one push-notification config (or the first registered one)."""
        params: dict[str, Any] = {"taskId": task_id}
        if config_id is not None:
            params["pushNotificationConfigId"] = config_id
        return await self._rpc("tasks/pushNotificationConfig/get", params)

    async def list_push_notification_configs(self, task_id: str) -> list[dict[str, Any]]:
        """List all push-notification configs registered for a task."""
        result = await self._rpc("tasks/pushNotificationConfig/list", {"taskId": task_id})
        configs = result.get("configs")
        return configs if isinstance(configs, list) else []

    async def delete_push_notification_config(
        self,
        task_id: str,
        config_id: str,
    ) -> dict[str, Any]:
        """Delete one push-notification config from a task."""
        return await self._rpc(
            "tasks/pushNotificationConfig/delete",
            {"taskId": task_id, "pushNotificationConfigId": config_id},
        )

    async def send_and_wait(
        self,
        text: str,
        *,
        poll_interval: float = 0.05,
        timeout: float = 30.0,
        context_id: str | None = None,
    ) -> dict[str, Any]:
        """Submit a message non-blockingly and poll ``tasks/get`` to completion."""
        deadline = time.monotonic() + float(timeout)
        task = await asyncio.wait_for(
            self.send_message(text, context_id=context_id, blocking=False),
            timeout=max(0.001, deadline - time.monotonic()),
        )
        task_id = task.get("id")
        resolved_context = task.get("contextId") or context_id

        while task.get("status", {}).get("state") not in TERMINAL_STATES:
            if not task_id:
                logger.debug("A2A task has no id to poll; returning current state")
                return task
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                state = task.get("status", {}).get("state")
                raise TimeoutError(
                    f"A2A task {task_id} timed out after {timeout}s "
                    f"(last state: {state!r}, contextId={resolved_context!r})"
                )
            await asyncio.sleep(max(0.0, min(float(poll_interval), remaining)))
            try:
                task = await asyncio.wait_for(
                    self.get_task(task_id),
                    timeout=max(0.001, deadline - time.monotonic()),
                )
            except TimeoutError as exc:
                logger.debug("A2A tasks/get timed out for %s: %s", task_id, exc)
                raise TimeoutError(
                    f"A2A task {task_id} timed out after {timeout}s during tasks/get"
                ) from exc

        if resolved_context and not task.get("contextId"):
            task["contextId"] = resolved_context
        self.last_task_id = task.get("id")
        self.last_context_id = task.get("contextId")
        return task


__all__ = ["A2AClient", "A2AError", "A2ARPCError"]