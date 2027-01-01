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

__doc__ = """A2A (Agent-to-Agent) subagent provider for the delegation engine.

A ``DelegationKind.PROVIDER`` request with ``provider="a2a"`` is sent to a
remote A2A agent through :class:`encre.a2a.client.A2AClient`, which is imported
lazily so core loops never pay the A2A package import cost.  The provider only
maps transport results onto :class:`DelegationResult`; durable claims,
timeouts, cancellation ownership and handle status remain in
:class:`~encre.delegation.engine.DelegationEngine`.
"""

import asyncio
from collections.abc import Mapping
from typing import Any

from encre.contracts.delegation import (
    DelegationRequest,
    DelegationResult,
    DelegationStatus,
)
from encre.logging_config import get_logger

logger = get_logger(__name__)

_DEFAULT_TIMEOUT_S = 120.0
_CANCEL_TIMEOUT_S = 2.0


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _parts_text(parts: Any) -> str:
    texts: list[str] = []
    if not isinstance(parts, (list, tuple)):
        return ""
    for part in parts:
        if _get(part, "kind", "text") != "text":
            continue
        text = str(_get(part, "text", "") or "")
        if text:
            texts.append(text)
    return "\n".join(texts)


def _task_text(task: Any) -> str:
    artifacts = _get(task, "artifacts", None) or []
    artifact_texts: list[str] = []
    for artifact in artifacts:
        text = _parts_text(_get(artifact, "parts", None))
        if text:
            artifact_texts.append(text)
    if artifact_texts:
        return "\n\n".join(artifact_texts)
    status = _get(task, "status", None)
    message = _get(status, "message", None)
    if message is not None:
        text = _parts_text(_get(message, "parts", None))
        if text:
            return text
    history = _get(task, "history", None) or []
    for message in reversed(history):
        text = _parts_text(_get(message, "parts", None))
        if text:
            return text
    return ""


def _task_state(task: Any) -> str:
    status = _get(task, "status", None)
    if status is None:
        return ""
    state = _get(status, "state", "")
    if state is None:
        return ""
    return str(getattr(state, "value", state) or "").strip().lower()


class A2AProvider:
    """Delegation provider that runs one prompt against a remote A2A agent."""

    name = "a2a"

    def __init__(self, client_factory: Any = None) -> None:
        self._client_factory = client_factory

    def _build_client(
        self,
        base_url: str,
        *,
        timeout: float,
        auth: Any,
        http_client: Any = None,
    ) -> Any:
        if self._client_factory is not None:
            return self._client_factory(base_url, timeout=timeout, auth=auth)
        from encre.a2a.client import A2AClient

        return A2AClient(base_url, http_client=http_client, timeout=timeout, auth=auth)

    @staticmethod
    async def _close_client(client: Any) -> None:
        aclose = getattr(client, "aclose", None)
        if callable(aclose):
            try:
                await aclose()
            except Exception:
                logger.debug("A2A client close failed", exc_info=True)

    @staticmethod
    async def _cancel_remote(client: Any) -> None:
        task_id = getattr(client, "last_task_id", None)
        cancel = getattr(client, "cancel_task", None)
        if not task_id or not callable(cancel):
            return
        try:
            await asyncio.wait_for(asyncio.shield(cancel(str(task_id))), _CANCEL_TIMEOUT_S)
        except Exception:
            logger.debug("A2A remote task cancel failed for %s", task_id, exc_info=True)

    @staticmethod
    def normalize(task: Any) -> DelegationResult:
        """Map an A2A task payload onto the canonical delegation result."""
        if hasattr(task, "to_dict") and callable(task.to_dict):
            task = task.to_dict()
        if not isinstance(task, Mapping):
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=f"Invalid A2A task payload: {type(task).__name__}",
                content="",
            )
        state = _task_state(task)
        text = _task_text(task)
        if state == "completed":
            return DelegationResult(status=DelegationStatus.COMPLETED, content=text)
        if state in {"canceled", "cancelled"}:
            return DelegationResult(
                status=DelegationStatus.CANCELLED,
                content=text,
                error="A2A task cancelled",
                cancelled=True,
            )
        if state in {"failed", "rejected"}:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                content=text,
                error=text or f"A2A task {state}",
            )
        return DelegationResult(
            status=DelegationStatus.FAILED,
            content=text,
            error=f"Unexpected A2A task state: {state or 'missing'}",
        )

    async def run(self, request: DelegationRequest) -> DelegationResult:
        """Submit *request.prompt* to the configured A2A endpoint and wait."""
        options = dict(request.provider_options or {})
        base_url = str(options.get("base_url") or request.base_url or "").strip()
        if not base_url:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error="A2A provider requires base_url (provider_options.base_url or request.base_url)",
                content="",
            )
        try:
            timeout = float(
                request.timeout_s
                if request.timeout_s and request.timeout_s > 0
                else options.get("timeout") or _DEFAULT_TIMEOUT_S
            )
            poll_interval = float(options.get("poll_interval") or 0.05)
        except (TypeError, ValueError) as exc:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=f"Invalid A2A provider option: {exc}",
                content="",
            )
        if timeout <= 0:
            timeout = _DEFAULT_TIMEOUT_S
        poll_interval = max(0.001, poll_interval)
        context_id = options.get("context_id")
        http_client = options.get("http_client")
        client = self._build_client(
            base_url,
            timeout=min(timeout, 30.0),
            auth=options.get("auth"),
            http_client=http_client,
        )
        try:
            task = await client.send_and_wait(
                request.prompt,
                poll_interval=poll_interval,
                timeout=timeout,
                context_id=str(context_id) if context_id else None,
            )
        except asyncio.CancelledError:
            await self._cancel_remote(client)
            raise
        except Exception as exc:
            return DelegationResult(
                status=DelegationStatus.FAILED,
                error=f"A2A delegation failed: {exc}",
                content="",
            )
        finally:
            await self._close_client(client)
        return self.normalize(task)


__all__ = ["A2AProvider"]
