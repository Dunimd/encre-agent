#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Async A2A JSON-RPC client with SSE streaming and task polling."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from encre.capabilities import net as _net
from encre.logging_config import get_logger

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
    """Incremental Server-Sent Events ``data:`` frame decoder."""

    def __init__(self) -> None:
        self._data_lines: list[str] = []

    def feed_line(self, raw_line: str) -> list[dict[str, Any]]:
        line = raw_line.rstrip("\r\n")
        if line == "":
            return self._drain()
        if line.startswith("data:"):
            self._data_lines.append(line[5:].lstrip(" "))
        return []

    def flush(self) -> list[dict[str, Any]]:
        return self._drain()

    def _drain(self) -> list[dict[str, Any]]:
        if not self._data_lines:
            return []
        chunk = "\n".join(self._data_lines)
        self._data_lines = []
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
        return [event] if isinstance(event, dict) else []


class A2AClient:
    """Async client for an A2A server.

    By default requests go through the :mod:`encre.capabilities.net` network
    seam (egress policy, redirect re-validation, response size cap).  Tests or
    embedders may pass an injected async HTTP client (duck-typed ``Any`` with
    ``get`` / ``post`` / ``stream`` methods, e.g. bound to an in-process ASGI
    transport) via ``http_client``; injected clients are never closed by
    :meth:`aclose`.
    """

    def __init__(
        self,
        base_url: str,
        *,
        http_client: Any = None,
        timeout: float = 30.0,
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
        self.last_context_id: str | None = None
        self.last_task_id: str | None = None

    async def __aenter__(self) -> A2AClient:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close hook kept for context-manager symmetry (owns no client)."""
        return None

    @staticmethod
    def _raise_for_net_status(status: int, url: str, text: str) -> None:
        if status >= 400:
            raise A2AError(f"A2A HTTP error {status} from {url}: {text[:200]}")

    async def _post_json(
        self,
        url: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
    ) -> Any:
        if self._client is not None:
            kwargs: dict[str, Any] = {"json": payload}
            if headers is not None:
                kwargs["headers"] = headers
            response = await self._client.post(url, **kwargs)
            response.raise_for_status()
            return response.json()
        merged = {"Accept": "application/json", **(headers or {})}
        response = await _net.request(
            "POST",
            url,
            json_body=payload,
            headers=merged,
            timeout=self.timeout,
        )
        self._raise_for_net_status(response.status, url, response.text)
        return response.json()

    async def _rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "id": new_id(),
            "method": method,
            "params": params,
        }
        data = await self._post_json(self.rpc_url, payload)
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

    def _build_params(
        self,
        text: str,
        context_id: str | None,
        task_id: str | None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        message: dict[str, Any] = {
            "kind": "message",
            "role": "user",
            "messageId": new_id(),
            "parts": [{"kind": "text", "text": text}],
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
        """Fetch the remote ``AgentCard`` JSON."""
        url = self.well_known_base + "/.well-known/agent-card.json"
        if self._client is not None:
            response = await self._client.get(url)
            response.raise_for_status()
            return response.json()
        response = await _net.request(
            "GET",
            url,
            headers={"Accept": "application/json"},
            timeout=self.timeout,
        )
        self._raise_for_net_status(response.status, url, response.text)
        return response.json()

    async def send_message(
        self,
        text: str,
        *,
        context_id: str | None = None,
        task_id: str | None = None,
        blocking: bool = True,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send ``message/send`` and return the resulting ``Task`` dict."""
        params = self._build_params(text, context_id, task_id, metadata)
        params["configuration"] = {"blocking": bool(blocking)}
        task = await self._rpc("message/send", params)
        self.last_task_id = task.get("id", task_id)
        self.last_context_id = task.get("contextId", context_id)
        return task

    async def stream_message(
        self,
        text: str,
        *,
        context_id: str | None = None,
        task_id: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream ``message/stream`` SSE events, yielding decoded JSON dicts."""
        params = self._build_params(text, context_id, task_id)
        params["configuration"] = {"streaming": True, "blocking": False}
        payload = {
            "jsonrpc": "2.0",
            "id": new_id(),
            "method": "message/stream",
            "params": params,
        }
        decoder = _SSEDecoder()

        if self._client is not None:
            async with self._client.stream(
                "POST",
                self.rpc_url,
                json=payload,
                headers={"Accept": "text/event-stream"},
            ) as response:
                response.raise_for_status()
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
            headers={"Accept": "text/event-stream"},
            timeout=self.timeout,
        )
        self._raise_for_net_status(response.status, self.rpc_url, response.text)
        for line in response.text.splitlines():
            for event in decoder.feed_line(line):
                self._record_event_ids(event)
                yield event
        for event in decoder.flush():
            self._record_event_ids(event)
            yield event

    async def get_task(self, task_id: str) -> dict[str, Any]:
        """Fetch a task by id (``tasks/get``)."""
        return await self._rpc("tasks/get", {"id": task_id})

    async def cancel_task(self, task_id: str) -> dict[str, Any]:
        """Cancel a running task (``tasks/cancel``)."""
        return await self._rpc("tasks/cancel", {"id": task_id})

    async def send_and_wait(
        self,
        text: str,
        *,
        poll_interval: float = 0.05,
        timeout: float = 30.0,
        context_id: str | None = None,
    ) -> dict[str, Any]:
        """Submit a message non-blockingly and poll ``tasks/get`` to completion.

        Non-terminal states (``submitted``, ``working``, ``input-required``)
        continue polling using the returned ``task.id`` continuation token on
        the same ``contextId``; terminal states (``completed``, ``failed``,
        ``canceled``, ...) return the task.  Raises :class:`TimeoutError` when
        *timeout* seconds elapse without reaching a terminal state.
        """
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
