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

__doc__ = """ntfy platform adapter for Encre Agent's gateway layer.

The adapter maps one ntfy topic onto a bidirectional channel using the
official ntfy HTTP API (https://docs.ntfy.sh/):

* inbound: a long-lived ``GET {server}/{topic}/json`` stream
  (https://docs.ntfy.sh/subscribe/api/#subscribe-as-json-stream) that emits
  one JSON object per line, including ``open`` and ``keepalive`` frames.
* outbound: ``POST {server}/{publish_topic}`` with a UTF-8 text body and
  ``X-Tags`` / ``X-Markdown`` headers
  (https://docs.ntfy.sh/publish/).

Messages longer than ntfy's 4096-byte body limit
(https://docs.ntfy.sh/publish/#limitations) are split into several publishes
so content is never truncated away. ntfy cannot edit a published notification,
so ``SUPPORTS_MESSAGE_EDITING`` is ``False`` and the gateway buffers a turn
before publishing it once.

Inbound messages carrying an ``attachment`` object
(https://docs.ntfy.sh/subscribe/api/#json-message-format) expose the
attachment URL and MIME type through ``media_urls`` / ``media_types`` so
attachments are not silently dropped when the body is empty.

Configuration comes from ``platforms.ntfy.extra`` in ``config.yaml`` (or the
``adapter_ntfy_*`` settings exported by the desktop) with ``NTFY_*``
environment fallback: ``topic`` (required), ``server`` (default
``https://ntfy.sh``), ``publish_topic`` (defaults to ``topic``), ``token`` and
``markdown``.

Public API
----------
``NtfyAdapter``            adapter driven by ``GatewayRunner``
``MAX_MESSAGE_LENGTH``     ntfy body byte limit (4096)
``check_requirements``     minimal-config probe used by the registry
``validate_config``        config-shape probe
``is_connected``           connected-platforms probe
``_build_adapter``         registry factory
"""


import asyncio
import base64
import json
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    SendResult,
)

from encre_agent.gateway.platforms.connector_common import BasePlatformConnector
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


class _FatalStreamError(Exception):
    """Terminal stream failure that cannot be fixed by reconnecting."""


class _TransientStreamError(Exception):
    """Recoverable stream failure (rate limit or 5xx) with optional Retry-After."""

    def __init__(self, message: str, *, retry_after: Optional[float] = None):
        super().__init__(message)
        self.retry_after = retry_after


DEFAULT_SERVER = "https://ntfy.sh"

#: ntfy rejects published bodies longer than 4,096 bytes
#: (https://docs.ntfy.sh/publish/#limitations).
MAX_MESSAGE_LENGTH = 4096

DEDUP_WINDOW_SECONDS = 300

DEDUP_MAX_SIZE = 1000

RECONNECT_BACKOFF = (2, 5, 10, 30, 60)

#: ntfy sends a keepalive JSON frame about every 45-55 seconds; a read timeout
#: comfortably above that detects a dead stream without cutting live ones.
STREAM_TIMEOUT_SECONDS = 90

PUBLISH_TIMEOUT_SECONDS = 15.0

MAX_PUBLISH_ATTEMPTS = 3

#: Tag stamped on outbound messages for echo suppression.
_ECHO_TAG = "encre-agent"


def _as_bool(value: Any, default: bool = False) -> bool:
    """Coerce a config or env value to bool without treating ``"false"`` as true."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _build_auth_header(token: str) -> Dict[str, str]:
    """Build the ntfy ``Authorization`` header from a raw token.

    A token containing ``:`` is a Basic ``user:password`` credential; any
    other token is treated as a Bearer access token, as documented at
    https://docs.ntfy.sh/publish/#authentication.
    """
    if not token:
        return {}
    token = token.strip()
    if not token:
        return {}
    if ":" in token:
        encoded = base64.b64encode(token.encode()).decode()
        return {"Authorization": f"Basic {encoded}"}
    return {"Authorization": f"Bearer {token}"}


def _split_utf8(text: str, max_bytes: int) -> List[str]:
    """Split *text* into chunks whose UTF-8 encoding is at most *max_bytes*."""
    if not text:
        return [""]
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return [text]

    chunks: List[str] = []
    current: List[str] = []
    current_bytes = 0
    for char in text:
        char_bytes = len(char.encode("utf-8"))
        if current and current_bytes + char_bytes > max_bytes:
            chunks.append("".join(current))
            current = []
            current_bytes = 0
        current.append(char)
        current_bytes += char_bytes
    if current:
        chunks.append("".join(current))
    return chunks


def _retry_after_seconds(response: httpx.Response) -> Optional[float]:
    """Parse an integer ``Retry-After`` header, clamped to a sane delay."""
    raw = response.headers.get("Retry-After", "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    if value <= 0:
        return None
    return min(value, 60.0)


def check_requirements() -> bool:
    """Return whether an ntfy subscribe topic is configured."""
    return bool(os.getenv("NTFY_TOPIC", "").strip())


def _resolve_topic(config: PlatformConfig) -> str:
    """Return the configured subscribe topic, with env fallback."""
    extra = getattr(config, "extra", {}) or {}
    return str(extra.get("topic") or os.getenv("NTFY_TOPIC", "") or "").strip()


def validate_config(config) -> bool:
    """Validate that a ``PlatformConfig`` names an ntfy topic."""
    return bool(_resolve_topic(config))


def is_connected(config) -> bool:
    """Report whether ntfy is configured, without opening a socket."""
    return validate_config(config)


class NtfyAdapter(BasePlatformConnector, BasePlatformAdapter):
    """Bridge an ntfy topic into Encre's gateway session pipeline."""

    SUPPORTS_MESSAGE_EDITING = False

    splits_long_messages = True

    MAX_MESSAGE_LENGTH = MAX_MESSAGE_LENGTH

    max_message_length = MAX_MESSAGE_LENGTH

    @property
    def authorization_is_upstream(self) -> bool:
        """ntfy has no user identity; the topic name and token are the gate."""
        return True

    def __init__(self, config: PlatformConfig):
        """Bind the adapter to its config without opening any connection."""
        super().__init__(config=config, platform=Platform.NTFY)

        extra = config.extra or {}

        self._server: str = str(extra.get("server") or os.getenv("NTFY_SERVER_URL", DEFAULT_SERVER) or DEFAULT_SERVER).rstrip("/")

        self._topic: str = str(extra.get("topic") or os.getenv("NTFY_TOPIC", "") or "").strip()

        self._publish_topic: str = str(extra.get("publish_topic") or os.getenv("NTFY_PUBLISH_TOPIC", "") or self._topic).strip()

        self._token: str = str(extra.get("token") or getattr(config, "token", "") or os.getenv("NTFY_TOKEN", "") or "")

        markdown_env = os.getenv("NTFY_MARKDOWN")
        self._markdown: bool = _as_bool(extra.get("markdown"), _as_bool(markdown_env, False))

        self._stream_task: Optional[asyncio.Task] = None

        self._http_client: Optional[httpx.AsyncClient] = None

        self._seen_messages: Dict[str, float] = {}

    # -- Connection lifecycle -----------------------------------------------

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Start the ntfy JSON subscription stream."""
        if not self._topic:
            logger.warning("NTFY_TOPIC not configured", self.name)
            return False

        if self._stream_task is not None and not self._stream_task.done():
            return True

        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None

        self._running = True
        self._http_client = httpx.AsyncClient(timeout=None)
        self._stream_task = self._spawn_task(self._run_stream(), name="ntfy-stream")
        if self._stream_task is None:
            await self._http_client.aclose()
            self._http_client = None
            self._running = False
            return False

        self._mark_connected()
        logger.info('%s Connected - subscribing to %s/%s', self.name, self._server, self._topic)
        return True

    async def _run_stream(self) -> None:
        """Keep the ntfy subscription alive, reconnecting with backoff."""
        backoff_idx = 0
        stream_start = 0.0
        url = f"{self._server}/{self._topic}/json"
        headers = self._auth_headers()

        while self._running:
            retry_after: Optional[float] = None
            try:
                stream_start = time.monotonic()
                await self._consume_stream(url, headers)
            except asyncio.CancelledError:
                return
            except _FatalStreamError:
                self._running = False
                self._mark_disconnected()
                return
            except _TransientStreamError as exc:
                if not self._running:
                    return
                retry_after = exc.retry_after
                logger.warning('%s Stream error: %s', self.name, exc)
            except Exception as exc:
                if not self._running:
                    return
                logger.warning('%s Stream error: %s', self.name, exc)

            if not self._running:
                return

            if time.monotonic() - stream_start >= 60.0:
                backoff_idx = 0

            delay = RECONNECT_BACKOFF[min(backoff_idx, len(RECONNECT_BACKOFF) - 1)]
            if retry_after is not None:
                delay = max(delay, retry_after)
            logger.info('%s Reconnecting in %.0fs...', self.name, delay)
            await asyncio.sleep(delay)
            backoff_idx += 1

    def _set_stream_fatal(self, code: str, message: str) -> None:
        """Record a fatal subscription error and stop reconnecting."""
        logger.error('%s %s', self.name, message)
        self._set_fatal_error(code, message, retryable=False)
        self._mark_disconnected()

    async def _consume_stream(self, url: str, headers: Dict[str, str]) -> None:
        """Hold one streaming subscription and dispatch decoded messages."""
        assert self._http_client is not None
        timeout = httpx.Timeout(connect=15.0, read=STREAM_TIMEOUT_SECONDS, write=15.0, pool=15.0)
        async with self._http_client.stream("GET", url, headers=headers, timeout=timeout) as response:
            status = response.status_code
            if status in (401, 403):
                self._set_stream_fatal(
                    "ntfy_unauthorized",
                    f"ntfy server rejected authentication/authorization ({status}). Check NTFY_TOKEN.",
                )
                raise _FatalStreamError(f"{status} Unauthorized")
            if status == 404:
                self._set_stream_fatal(
                    "ntfy_topic_not_found",
                    f"ntfy topic '{self._topic}' returned 404. Check NTFY_TOPIC.",
                )
                raise _FatalStreamError("404 Not Found")
            if status == 400:
                self._set_stream_fatal(
                    "ntfy_bad_request",
                    f"ntfy rejected the subscription for topic '{self._topic}' (400). Check NTFY_TOPIC.",
                )
                raise _FatalStreamError("400 Bad Request")
            if status == 429 or status >= 500:
                await response.aread()
                raise _TransientStreamError(
                    f"HTTP {status} on subscription",
                    retry_after=_retry_after_seconds(response),
                )
            if status >= 400:
                await response.aread()
                raise httpx.HTTPStatusError(
                    f"HTTP {status} on subscription",
                    request=response.request,
                    response=response,
                )

            async for line in response.aiter_lines():
                if not self._running:
                    return
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue
                frame_type = event.get("event")
                if frame_type == "message":
                    await self._on_message(event)
                elif frame_type == "open":
                    logger.debug("ntfy stream opened", self.name)

    async def disconnect(self) -> None:
        """Tear down the subscription and release the shared HTTP client."""
        self._running = False
        self._mark_disconnected()

        if self._stream_task is not None:
            self._stream_task.cancel()
            try:
                await self._stream_task
            except asyncio.CancelledError:
                pass
            self._stream_task = None

        await self._cancel_background_tasks()

        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None

        self._seen_messages.clear()
        logger.info("Disconnected", self.name)

    # -- Inbound message processing -----------------------------------------

    async def _on_message(self, event: Dict[str, Any]) -> None:
        """Turn one ntfy ``message`` frame into a gateway ``MessageEvent``."""
        tags = event.get("tags") or []
        if isinstance(tags, list) and _ECHO_TAG in tags:
            logger.debug("Skipping own message (echo tag)", self.name)
            return

        msg_id = str(event.get("id") or uuid.uuid4().hex)
        if self._is_duplicate(msg_id):
            logger.debug('%s Duplicate message %s, skipping', self.name, msg_id)
            return

        text = str(event.get("message") or "").strip()
        media_urls: List[str] = []
        media_types: List[str] = []

        attachment = event.get("attachment")
        if isinstance(attachment, dict):
            url = str(attachment.get("url") or "").strip()
            if url.startswith(("http://", "https://")):
                name = str(attachment.get("name") or "attachment")
                media_urls.append(url)
                media_types.append(str(attachment.get("type") or "application/octet-stream"))
                if not text:
                    text = f"[Attachment: {name}]"

        if not text and not media_urls:
            logger.debug("Empty message body, skipping", self.name)
            return

        topic = str(event.get("topic") or self._topic)

        # ntfy has no authenticated user identity and ``title`` is
        # publisher-controlled, so a topic is treated as one trusted channel.
        source = self.build_source(
            chat_id=topic,
            chat_name=topic,
            chat_type="dm",
            user_id=topic,
            user_name=topic,
        )

        unix_ts = event.get("time")
        try:
            timestamp = datetime.fromtimestamp(float(unix_ts), tz=timezone.utc) if unix_ts is not None else datetime.now(tz=timezone.utc)
        except (ValueError, OSError, TypeError):
            timestamp = datetime.now(tz=timezone.utc)

        message_event = MessageEvent(
            text=text,
            message_type=MessageType.TEXT,
            source=source,
            message_id=msg_id,
            raw_message=event,
            timestamp=timestamp,
            media_urls=media_urls,
            media_types=media_types,
        )

        logger.debug('%s Message on topic %s: %s', self.name, topic, text[:80])
        await self.handle_message(message_event)

    def _is_duplicate(self, msg_id: str) -> bool:
        """Record a message id and report whether it had already been seen."""
        now = time.time()
        if len(self._seen_messages) > DEDUP_MAX_SIZE:
            cutoff = now - DEDUP_WINDOW_SECONDS
            self._seen_messages = {k: v for k, v in self._seen_messages.items() if v > cutoff}
        if msg_id in self._seen_messages:
            return True
        self._seen_messages[msg_id] = now
        return False

    # -- Outbound messaging -------------------------------------------------

    async def _publish_chunk(self, client: httpx.AsyncClient, url: str, headers: Dict[str, str], payload: bytes) -> tuple[bool, str, str]:
        """Publish one body chunk, retrying rate limits and transient server errors."""
        last_error = ""
        for attempt in range(1, MAX_PUBLISH_ATTEMPTS + 1):
            try:
                resp = await client.post(url, content=payload, headers=headers, timeout=PUBLISH_TIMEOUT_SECONDS)
            except httpx.TimeoutException:
                last_error = "Timeout publishing to ntfy"
                if attempt < MAX_PUBLISH_ATTEMPTS:
                    await asyncio.sleep(float(attempt))
                    continue
                return False, "", last_error
            except httpx.HTTPError as exc:
                last_error = str(exc)
                if attempt < MAX_PUBLISH_ATTEMPTS:
                    await asyncio.sleep(float(attempt))
                    continue
                return False, "", last_error

            if resp.status_code < 300:
                try:
                    data = resp.json()
                    returned_id = str(data.get("id")) if isinstance(data, dict) and data.get("id") else ""
                except ValueError:
                    returned_id = ""
                return True, returned_id or uuid.uuid4().hex[:12], ""

            body_text = resp.text[:200]
            last_error = f"HTTP {resp.status_code}: {body_text}"
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < MAX_PUBLISH_ATTEMPTS:
                    delay = _retry_after_seconds(resp) or float(attempt)
                    logger.warning(
                        '%s Publish failed (%s), retrying in %.1fs',
                        self.name,
                        last_error,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
            logger.warning('%s Send failed %s', self.name, last_error)
            return False, "", last_error
        return False, "", last_error

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Publish ``content`` to the ntfy publish topic, splitting over 4096 bytes."""
        metadata = metadata or {}
        publish_topic = str(metadata.get("publish_topic") or self._publish_topic or chat_id).strip()
        if not publish_topic:
            return SendResult(success=False, error="No ntfy publish topic configured")
        if not content:
            return SendResult(success=True)

        url = f"{self._server}/{publish_topic}"
        headers = {
            **self._auth_headers(),
            "Content-Type": "text/plain; charset=utf-8",
            "X-Tags": _ECHO_TAG,
        }
        if self._markdown:
            # https://docs.ntfy.sh/publish/#markdown
            headers["X-Markdown"] = "yes"

        chunks = _split_utf8(content, MAX_MESSAGE_LENGTH)
        last_id = ""
        client = self._http_client
        owns_client = client is None
        if owns_client:
            client = httpx.AsyncClient(timeout=PUBLISH_TIMEOUT_SECONDS)
        try:
            assert client is not None
            for index, chunk in enumerate(chunks):
                ok, message_id, error = await self._publish_chunk(
                    client,
                    url,
                    headers,
                    chunk.encode("utf-8"),
                )
                if not ok:
                    suffix = f" (chunk {index + 1}/{len(chunks)})" if len(chunks) > 1 else ""
                    return SendResult(success=False, error=f"{error}{suffix}")
                last_id = message_id
        finally:
            if owns_client and client is not None:
                await client.aclose()

        return SendResult(success=True, message_id=last_id)

    # -- Helpers ------------------------------------------------------------

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Describe a chat id; ntfy exposes no chat metadata endpoint."""
        return {"name": chat_id, "type": "dm"}

    def _auth_headers(self) -> Dict[str, str]:
        """Return request headers, adding ``Authorization`` when a token is set."""
        return _build_auth_header(self._token)


def _build_adapter(config):
    """Registry factory for :class:`NtfyAdapter`."""
    return NtfyAdapter(config)
