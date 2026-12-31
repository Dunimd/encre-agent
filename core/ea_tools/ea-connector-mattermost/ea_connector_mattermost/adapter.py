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

"""
Mattermost gateway adapter.

Connects to a self-hosted (or cloud) Mattermost instance via its REST API
(v4) and WebSocket for real-time events.  ``aiohttp`` is a declared runtime
dependency imported at module load.

Environment variables:

    MATTERMOST_URL                     Server URL (e.g. https://mm.example.com)
    MATTERMOST_TOKEN                   Bot token or personal-access token
    MATTERMOST_ALLOWED_USERS           Comma-separated user IDs
    MATTERMOST_ALLOW_ALL_USERS         "true" bypasses the user allowlist
    MATTERMOST_HOME_CHANNEL            Channel ID for cron/notification delivery
    MATTERMOST_REPLY_MODE              "thread" or "off" (default: "off")
    MATTERMOST_REQUIRE_MENTION         Require @mention in channels (default: true)
    MATTERMOST_FREE_RESPONSE_CHANNELS  Comma-separated channel IDs without mention gate
    MATTERMOST_ALLOWED_CHANNELS        Comma-separated channel whitelist
"""

import asyncio
import json
import mimetypes
import os
import random
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse

import aiohttp

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.fs import read_bytes
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageDeduplicator,
    MessageEvent,
    MessageType,
    SendResult,
    cache_audio_from_bytes,
    cache_document_from_bytes,
    cache_image_from_bytes,
    cache_video_from_bytes,
    classify_send_error,
    proxy_kwargs_for_aiohttp,
    resolve_channel_prompt,
    resolve_proxy_url,
)
from encre.pluginapi.system import (
    get_env_value,
    print_header,
    print_info,
    print_success,
    prompt,
    prompt_yes_no,
    save_env_value,
)
from encre.pluginapi.web import is_safe_url
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

# Mattermost post size limit (server default is 16383, but 4000 is the
# practical limit for readable messages -- matching OpenClaw's choice).
MAX_POST_LENGTH = 4000

# Channel type codes returned by the Mattermost API.
_CHANNEL_TYPE_MAP = {
    "D": "dm",
    "G": "group",
    "P": "group",  # private channel -> treat as group
    "O": "channel",
}

# Reconnect parameters (exponential backoff).
_RECONNECT_BASE_DELAY = 2.0
_RECONNECT_MAX_DELAY = 60.0
_RECONNECT_JITTER = 0.2

# HTTP retry / timeout parameters.
_API_MAX_ATTEMPTS = 3
_API_DEFAULT_RETRY_DELAY = 0.5
_API_MAX_RETRY_DELAY = 30.0
_API_TIMEOUT_SECONDS = 30.0
_UPLOAD_TIMEOUT_SECONDS = 60.0
_MAX_MEDIA_DOWNLOAD_BYTES = 128 * 1024 * 1024
WS_AUTH_TIMEOUT = 15.0
_MAX_FILE_IDS_PER_POST = 5


class _MattermostApiError(Exception):
    """Structured error raised by the Mattermost REST client."""

    def __init__(
        self,
        message: str,
        *,
        status: int = 0,
        error_kind: str = "unknown",
        retryable: bool = False,
        retry_after: Optional[float] = None,
        raw: str = "",
    ):
        super().__init__(message)
        self.status = status
        self.error_kind = error_kind
        self.retryable = retryable
        self.retry_after = retry_after
        self.raw = raw


class _MattermostWsAuthError(Exception):
    """Permanent WebSocket authentication failure."""


def _extract_mattermost_error(body: str) -> str:
    """Extract a human-readable message from a Mattermost error payload."""
    text = (body or "").strip()
    if not text:
        return ""
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError):
        return text[:400]
    if isinstance(parsed, dict):
        for key in ("message", "error", "id"):
            value = parsed.get(key)
            if isinstance(value, str) and value.strip():
                message = value.strip()
                detail = parsed.get("detailed_error")
                if isinstance(detail, str) and detail.strip():
                    return f"{message}: {detail.strip()}"[:400]
                return message[:400]
    return text[:400]


def _classify_http_status(status: int, body: str = "") -> str:
    """Map a Mattermost HTTP status to a SendResult error_kind."""
    if status == 429:
        return "rate_limited"
    if status in {401, 403}:
        return "forbidden"
    if status == 404:
        return "not_found"
    if status in {400, 409, 413, 422}:
        return "bad_format"
    if status >= 500:
        return "transient"
    return classify_send_error(error_text=body)


def _header_float(headers: Any, name: str) -> Optional[float]:
    """Parse a numeric response header, returning None when invalid."""
    raw = headers.get(name) if headers is not None else None
    if raw is None:
        return None
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        return None
    return value


def _parse_retry_after_headers(headers: Any) -> Optional[float]:
    """Resolve a server-requested backoff from Mattermost rate-limit headers.

    Mattermost sends ``X-Ratelimit-Reset`` as either a relative number of
    seconds or a UTC epoch timestamp depending on server version, so both
    shapes are handled.  ``Retry-After`` takes precedence when present.
    """
    retry_after = _header_float(headers, "Retry-After")
    if retry_after is not None and retry_after >= 0:
        return retry_after
    reset = _header_float(headers, "X-Ratelimit-Reset")
    if reset is None:
        return None
    if reset > 1_000_000_000:
        reset = max(0.0, reset - time.time())
    return reset if reset >= 0 else None


def _api_error_from_response(status: int, body: str, retry_after: Optional[float]) -> _MattermostApiError:
    """Build a structured API error from an HTTP error response."""
    error_kind = _classify_http_status(status, body)
    message = _extract_mattermost_error(body)
    detail = f": {message}" if message else ""
    return _MattermostApiError(
        f"Mattermost API error ({status}){detail}",
        status=status,
        error_kind=error_kind,
        retryable=status == 429 or status >= 500 or error_kind == "transient",
        retry_after=retry_after,
        raw=(body or "")[:400],
    )


def _send_result_from_error(exc: _MattermostApiError) -> SendResult:
    """Convert a structured API error into a failed SendResult."""
    return SendResult(
        success=False,
        error=str(exc),
        retryable=exc.retryable,
        retry_after=exc.retry_after,
        error_kind=exc.error_kind,
        raw=exc.raw,
    )


def check_mattermost_requirements() -> bool:
    """Return True when the Mattermost adapter dependencies are importable.

    ``aiohttp`` is a declared dependency imported at module load, so reaching
    this function already guarantees the runtime requirement is present.
    """
    return True


def validate_mattermost_config(config: PlatformConfig) -> bool:
    """Return True when Mattermost has enough config to connect."""
    extra = getattr(config, "extra", {}) or {}
    token = (getattr(config, "token", None) or get_env_value("MATTERMOST_TOKEN") or "").strip()
    url = (extra.get("url", "") or get_env_value("MATTERMOST_URL") or "").strip()
    if not token:
        logger.debug("Mattermost: MATTERMOST_TOKEN not set")
        return False
    if not url:
        logger.warning("Mattermost: MATTERMOST_URL not set")
        return False
    return True


class MattermostAdapter(BasePlatformAdapter):
    """Gateway adapter for Mattermost (self-hosted or cloud)."""

    splits_long_messages = True  # send() chunks via truncate_message(MAX_POST_LENGTH)

    def __init__(self, config: PlatformConfig):
        """Initialize the Mattermost adapter from its platform configuration.

        Resolves the server URL and bearer token from ``config.extra`` or the
        ``MATTERMOST_URL``/``MATTERMOST_TOKEN`` environment fallbacks, so an
        adapter constructed from ``config.yaml`` and one constructed from env
        behave identically.  No HTTP client, websocket or background tasks are
        started here -- those are created lazily by :meth:`connect` so an
        adapter that is never enabled does not consume a session pool.

        Args:
            config: The per-platform config block; ``config.extra`` may carry
                ``url`` and ``reply_mode``, while ``config.token`` supplies the
                credential when the env var is absent.
        """
        super().__init__(config, Platform.MATTERMOST)

        extra = getattr(config, "extra", {}) or {}
        self._base_url: str = (extra.get("url", "") or get_env_value("MATTERMOST_URL") or "").rstrip("/")
        self._token: str = config.token or get_env_value("MATTERMOST_TOKEN") or ""
        self._bot_user_id: str = ""
        self._bot_username: str = ""

        # aiohttp session + websocket handle.
        self._session: Optional[aiohttp.ClientSession] = None
        self._ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self._ws_task: Optional[asyncio.Task] = None
        self._closing = False

        # Reply mode: "thread" to nest replies, "off" for flat messages.
        reply_mode = extra.get("reply_mode") or get_env_value("MATTERMOST_REPLY_MODE") or "off"
        self._reply_mode: str = str(reply_mode).strip().lower()

        # Dedup cache: large enough to survive WebSocket reconnect storms.
        self._dedup = MessageDeduplicator(max_size=5000, ttl_seconds=3600.0)

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------

    def _headers(self) -> Dict[str, str]:
        """Build the shared HTTP headers for every Mattermost REST call.

        Mattermost authenticates with a bearer token issued to the bot
        account, so this mapping is passed to every ``aiohttp`` request the
        adapter makes.  Materialized on every call (rather than cached) so a
        token refresh via config reload takes effect on the next request
        without rebuilding the session.

        Returns:
            The header mapping with the bearer token and a JSON content type.
        """
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def _require_session(self) -> aiohttp.ClientSession:
        """Return the active HTTP session or raise a retryable error."""
        if self._session is None or self._session.closed:
            raise _MattermostApiError(
                "Mattermost adapter is not connected",
                error_kind="transient",
                retryable=True,
            )
        return self._session

    async def _api_request(
        self,
        method: str,
        path: str,
        *,
        json_body: Optional[Dict[str, Any]] = None,
        timeout: float = _API_TIMEOUT_SECONDS,
        retry_transient: bool = False,
    ) -> Dict[str, Any]:
        """Perform a Mattermost REST call with error classification and retries.

        HTTP 429 responses are always retried using the server-provided
        ``Retry-After`` / ``X-Ratelimit-Reset`` headers because the request
        was rejected before side effects occurred.  Transient failures
        (5xx/network) are only retried when ``retry_transient`` is true,
        which callers set for idempotent reads and updates -- never for post
        creation where a retry could duplicate a message.
        """
        session = self._require_session()
        if ".." in path.split("/"):
            raise _MattermostApiError(
                "Mattermost API path traversal blocked",
                error_kind="bad_format",
                retryable=False,
            )
        url = f"{self._base_url}/api/v4/{path.lstrip('/')}"
        attempt = 0
        while True:
            try:
                async with session.request(
                    method,
                    url,
                    headers=self._headers(),
                    json=json_body,
                    timeout=aiohttp.ClientTimeout(total=timeout),
                ) as resp:
                    if resp.status < 400:
                        if resp.status == 204:
                            return {}
                        try:
                            data = await resp.json(content_type=None)
                        except (aiohttp.ContentTypeError, ValueError):
                            return {}
                        return data if isinstance(data, dict) else {"data": data}

                    body = await resp.text()
                    retry_after = _parse_retry_after_headers(resp.headers)
                    error = _api_error_from_response(resp.status, body, retry_after)

                    if resp.status == 429 and attempt < _API_MAX_ATTEMPTS - 1:
                        delay = retry_after if retry_after is not None else _API_DEFAULT_RETRY_DELAY * (2**attempt)
                        await asyncio.sleep(min(delay, _API_MAX_RETRY_DELAY))
                        attempt += 1
                        continue

                    if resp.status >= 500 and retry_transient and attempt < _API_MAX_ATTEMPTS - 1:
                        delay = _API_DEFAULT_RETRY_DELAY * (2**attempt) + random.random() * 0.1
                        await asyncio.sleep(delay)
                        attempt += 1
                        continue

                    raise error
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if retry_transient and attempt < _API_MAX_ATTEMPTS - 1:
                    delay = _API_DEFAULT_RETRY_DELAY * (2**attempt) + random.random() * 0.1
                    await asyncio.sleep(delay)
                    attempt += 1
                    continue
                raise _MattermostApiError(
                    f"Mattermost API {method} {path} network error: {exc}",
                    error_kind="transient",
                    retryable=True,
                ) from exc

    async def _api_get(self, path: str, *, retry_transient: bool = True) -> Dict[str, Any]:
        """GET /api/v4/{path}."""
        return await self._api_request("GET", path, retry_transient=retry_transient)

    async def _api_post(self, path: str, payload: Dict[str, Any], *, retry_transient: bool = False) -> Dict[str, Any]:
        """POST /api/v4/{path} with a JSON body."""
        return await self._api_request("POST", path, json_body=payload, retry_transient=retry_transient)

    async def _api_put(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """PUT /api/v4/{path} with a JSON body."""
        return await self._api_request("PUT", path, json_body=payload, retry_transient=True)

    async def _thread_root_for_send(
        self,
        reply_to: Optional[str],
        metadata: Optional[Dict[str, Any]],
    ) -> Optional[str]:
        """Resolve the Mattermost root_id from reply_to or metadata."""
        if self._reply_mode != "thread":
            return None
        candidate = reply_to
        if not candidate and isinstance(metadata, dict):
            candidate = metadata.get("thread_id") or metadata.get("root_id")
        if not candidate:
            return None
        return await self._resolve_root_id(str(candidate))

    async def _resolve_root_id(self, post_id: str) -> Optional[str]:
        """Resolve a post_id to the thread root_id for Mattermost.

        Mattermost requires root_id to be the *root* post of a thread.  If
        the post is a reply (has its own root_id), we must use that root_id
        instead.  Using a reply's own ID as root_id causes "Invalid RootId
        parameter" errors.  When the lookup fails, ``None`` is returned so
        the caller posts flat instead of failing with an invalid root.
        """
        if not post_id:
            return None
        try:
            data = await self._api_get(f"posts/{post_id}")
        except _MattermostApiError as exc:
            logger.warning("Mattermost: failed to resolve thread root for %s: %s", post_id, exc)
            return None
        if isinstance(data, dict) and data.get("root_id"):
            return str(data["root_id"])
        return post_id

    async def _post_preserving_thread(
        self,
        chat_id: str,
        payload: Dict[str, Any],
        metadata: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Post once, falling back flat for notify-worthy content on a bad root."""
        try:
            return await self._api_post("posts", payload)
        except _MattermostApiError as exc:
            if "root_id" not in payload or not (isinstance(metadata, dict) and metadata.get("notify")):
                raise
            if exc.status not in {400, 404} or not self._is_broken_thread_root_error(str(exc)):
                raise
            flat_payload = dict(payload)
            flat_payload.pop("root_id", None)
            original = str(flat_payload.get("message") or "")
            flat_payload["message"] = ("⚠️ Mattermost thread delivery failed; posting final reply in channel.\n\n" + original).strip()
            logger.warning(
                "Mattermost: falling back to flat channel delivery for notify-worthy post in %s",
                chat_id,
            )
            return await self._api_post("posts", flat_payload)

    @staticmethod
    def _is_broken_thread_root_error(error_text: str) -> bool:
        """Return True only for clear invalid/missing Mattermost thread roots."""
        body = (error_text or "").lower()
        if not body:
            return False
        rootish = any(marker in body for marker in ("root_id", "rootid", "root id", "thread", "post"))
        broken = any(marker in body for marker in ("invalid", "not found", "does not exist", "missing"))
        return rootish and broken

    async def _upload_file(
        self,
        channel_id: str,
        file_data: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload a file and return its server file ID.

        Raises:
            _MattermostApiError: On network, rate-limit or API failure.
        """
        session = self._require_session()
        url = f"{self._base_url}/api/v4/files"
        headers = {"Authorization": f"Bearer {self._token}"}
        attempt = 0
        while True:
            form = aiohttp.FormData()
            form.add_field("channel_id", channel_id)
            form.add_field("files", file_data, filename=filename, content_type=content_type)
            try:
                async with session.post(
                    url,
                    headers=headers,
                    data=form,
                    timeout=aiohttp.ClientTimeout(total=_UPLOAD_TIMEOUT_SECONDS),
                ) as resp:
                    if resp.status < 400:
                        try:
                            data = await resp.json(content_type=None)
                        except (aiohttp.ContentTypeError, ValueError) as exc:
                            raise _MattermostApiError(
                                "Invalid JSON in Mattermost file upload response",
                                status=resp.status,
                                error_kind="unknown",
                                retryable=False,
                            ) from exc
                        infos = data.get("file_infos", []) if isinstance(data, dict) else []
                        if infos and isinstance(infos[0], dict) and infos[0].get("id"):
                            return str(infos[0]["id"])
                        raise _MattermostApiError(
                            "Mattermost file upload response did not include a file id",
                            status=resp.status,
                            error_kind="unknown",
                            retryable=False,
                        )
                    body = await resp.text()
                    retry_after = _parse_retry_after_headers(resp.headers)
                    if resp.status == 429 and attempt < _API_MAX_ATTEMPTS - 1:
                        delay = retry_after if retry_after is not None else _API_DEFAULT_RETRY_DELAY * (2**attempt)
                        await asyncio.sleep(min(delay, _API_MAX_RETRY_DELAY))
                        attempt += 1
                        continue
                    raise _api_error_from_response(resp.status, body, retry_after)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                raise _MattermostApiError(
                    f"Mattermost file upload failed (network): {exc}",
                    error_kind="transient",
                    retryable=True,
                ) from exc

    # ------------------------------------------------------------------
    # Required overrides
    # ------------------------------------------------------------------

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Connect to Mattermost, verify credentials and start the WebSocket listener."""
        if not self._base_url or not self._token:
            logger.error("Mattermost: URL or token not configured")
            self._set_fatal_error(
                "config_error",
                "Mattermost URL or token is not configured",
                retryable=False,
            )
            return False

        if self.running and self._ws_task is not None and not self._ws_task.done():
            return True

        await self._close_runtime()
        self._closing = False
        # REST requests pass explicit timeouts; leave the session-level total
        # open so long-lived WebSocket reads are not aborted after 30s.
        self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, sock_connect=_API_TIMEOUT_SECONDS, sock_read=None))

        try:
            me = await self._api_get("users/me")
        except _MattermostApiError as exc:
            await self._close_runtime()
            if exc.status in {401, 403}:
                logger.error("Mattermost: authentication failed — check MATTERMOST_TOKEN and MATTERMOST_URL")
                self._set_fatal_error(
                    "auth_failed",
                    "Mattermost authentication failed; check MATTERMOST_TOKEN and MATTERMOST_URL",
                    retryable=False,
                )
            else:
                logger.error("Mattermost: failed to verify credentials: %s", exc)
            return False
        except Exception as exc:  # pragma: no cover - defensive boundary
            await self._close_runtime()
            logger.error("Mattermost: unexpected connect failure: %s", exc)
            return False

        if not isinstance(me, dict) or not me.get("id"):
            await self._close_runtime()
            self._set_fatal_error(
                "auth_failed",
                "Mattermost authentication returned no user identity",
                retryable=False,
            )
            return False

        self._bot_user_id = str(me["id"])
        self._bot_username = str(me.get("username") or "")
        logger.info(
            "Mattermost: authenticated as @%s (%s) on %s",
            self._bot_username or "bot",
            self._bot_user_id,
            self._base_url,
        )

        self._ws_task = self._spawn_task(self._ws_loop(), name="mattermost-ws")
        self._mark_connected()
        return True

    async def disconnect(self) -> None:
        """Disconnect from Mattermost and release every owned resource."""
        self._closing = True
        ws = self._ws
        self._ws = None
        if ws is not None and not ws.closed:
            try:
                await ws.close()
            except Exception as exc:
                logger.debug("Mattermost: WebSocket close error: %s", exc)
        await self._cancel_background_tasks()
        self._ws_task = None
        session = self._session
        self._session = None
        if session is not None and not session.closed:
            await session.close()
        self._mark_disconnected()
        logger.info("Mattermost: disconnected")

    async def _close_runtime(self) -> None:
        """Tear down any active WebSocket, background tasks and HTTP session."""
        ws = self._ws
        self._ws = None
        if ws is not None and not ws.closed:
            try:
                await ws.close()
            except Exception:
                pass
        await self._cancel_background_tasks()
        self._ws_task = None
        session = self._session
        self._session = None
        if session is not None and not session.closed:
            await session.close()

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a message (or multiple chunks) to a channel."""
        if not content:
            return SendResult(success=True)

        formatted = self.format_message(content)
        chunks = [chunk for chunk in self.truncate_message(formatted, MAX_POST_LENGTH) if chunk]
        if not chunks:
            return SendResult(success=True)

        # Resolve the thread root once for all chunks instead of querying the
        # root post before every chunk.
        resolved_root = await self._thread_root_for_send(reply_to, metadata)
        last_id: Optional[str] = None
        for chunk in chunks:
            payload: Dict[str, Any] = {
                "channel_id": chat_id,
                "message": chunk,
            }
            if resolved_root:
                payload["root_id"] = resolved_root
            try:
                data = await self._post_preserving_thread(chat_id, payload, metadata)
            except _MattermostApiError as exc:
                return _send_result_from_error(exc)
            if not data or "id" not in data:
                return SendResult(success=False, error="Failed to create post", error_kind="unknown")
            last_id = str(data["id"])

        return SendResult(success=True, message_id=last_id)

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Return channel name and type."""
        try:
            data = await self._api_get(f"channels/{chat_id}")
        except _MattermostApiError as exc:
            logger.debug("Mattermost: get_chat_info(%s) failed: %s", chat_id, exc)
            return {"name": chat_id, "type": "channel"}
        if not data:
            return {"name": chat_id, "type": "channel"}
        ch_type = _CHANNEL_TYPE_MAP.get(str(data.get("type", "O")), "channel")
        display_name = data.get("display_name") or data.get("name") or chat_id
        return {"name": str(display_name), "type": ch_type}

    # ------------------------------------------------------------------
    # Optional overrides
    # ------------------------------------------------------------------

    async def send_typing(self, chat_id: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Send a typing indicator."""
        if not self._bot_user_id:
            return
        payload: Dict[str, Any] = {"channel_id": chat_id}
        if isinstance(metadata, dict):
            parent_id = metadata.get("thread_id") or metadata.get("root_id")
            if parent_id:
                payload["parent_id"] = str(parent_id)
        try:
            await self._api_post(f"users/{self._bot_user_id}/typing", payload)
        except _MattermostApiError as exc:
            logger.debug("Mattermost: typing indicator failed: %s", exc)

    async def edit_message(self, chat_id: str, message_id: str, content: str, *, finalize: bool = False) -> SendResult:
        """Edit an existing post via ``PUT /api/v4/posts/{post_id}/patch``."""
        if not message_id:
            return SendResult(
                success=False,
                error="Mattermost edit_message requires a post id",
                error_kind="bad_format",
            )
        formatted = self.format_message(content)
        try:
            data = await self._api_put(f"posts/{message_id}/patch", {"message": formatted})
        except _MattermostApiError as exc:
            return _send_result_from_error(exc)
        if not data or "id" not in data:
            return SendResult(success=False, error="Failed to edit post", error_kind="unknown")
        return SendResult(success=True, message_id=str(data["id"]))

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Download an image and upload it as a file attachment."""
        return await self._send_url_as_file(chat_id, image_url, caption, reply_to, "image", metadata)

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a local image file."""
        return await self._send_local_file(chat_id, image_path, caption, reply_to, metadata=metadata)

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a local file as a document."""
        return await self._send_local_file(chat_id, file_path, caption, reply_to, file_name, metadata)

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload an audio file."""
        return await self._send_local_file(chat_id, audio_path, caption, reply_to, metadata=metadata)

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a video file."""
        return await self._send_local_file(chat_id, video_path, caption, reply_to, metadata=metadata)

    def format_message(self, content: str) -> str:
        """Mattermost uses standard Markdown -- mostly pass through.

        Strip image markdown into plain links (files are uploaded separately).
        Mattermost renders image URLs as inline previews automatically.
        """
        return re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r"\2", content)

    # ------------------------------------------------------------------
    # File helpers
    # ------------------------------------------------------------------

    async def _post_attachments(
        self,
        chat_id: str,
        file_ids: List[str],
        caption: Optional[str],
        reply_to: Optional[str],
        metadata: Optional[Dict[str, Any]],
    ) -> SendResult:
        """Create a post carrying uploaded files and return a SendResult."""
        payload: Dict[str, Any] = {
            "channel_id": chat_id,
            "message": self.format_message(caption or ""),
            "file_ids": file_ids,
        }
        resolved_root = await self._thread_root_for_send(reply_to, metadata)
        if resolved_root:
            payload["root_id"] = resolved_root
        try:
            data = await self._post_preserving_thread(chat_id, payload, metadata)
        except _MattermostApiError as exc:
            return _send_result_from_error(exc)
        if not data or "id" not in data:
            return SendResult(success=False, error="Failed to post with file", error_kind="unknown")
        return SendResult(success=True, message_id=str(data["id"]))

    async def _download_url(self, url: str, max_attempts: int = 3) -> Optional[Tuple[bytes, str]]:
        """Download an arbitrary URL with retries on transient failures."""
        session = self._session
        if session is None or session.closed:
            return None
        for attempt in range(max_attempts):
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=_API_TIMEOUT_SECONDS)) as resp:
                    if resp.status == 429 or resp.status >= 500:
                        if attempt < max_attempts - 1:
                            retry_after = _parse_retry_after_headers(resp.headers)
                            delay = retry_after if retry_after is not None else 1.5 * (attempt + 1)
                            logger.debug(
                                "Mattermost download retry %d/%d for %s (status %d)",
                                attempt + 1,
                                max_attempts - 1,
                                url[:80],
                                resp.status,
                            )
                            await asyncio.sleep(min(delay, _API_MAX_RETRY_DELAY))
                            continue
                    if resp.status >= 400:
                        logger.warning("Mattermost: download failed (HTTP %d): %s", resp.status, url[:80])
                        return None
                    content_length = resp.content_length
                    if content_length is not None and content_length > _MAX_MEDIA_DOWNLOAD_BYTES:
                        logger.warning("Mattermost: download exceeds size limit: %s", url[:80])
                        return None
                    data = await resp.read()
                    if len(data) > _MAX_MEDIA_DOWNLOAD_BYTES:
                        logger.warning("Mattermost: download exceeds size limit: %s", url[:80])
                        return None
                    return data, (resp.content_type or "application/octet-stream")
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if attempt < max_attempts - 1:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                logger.warning(
                    "Mattermost: failed to download %s after %d attempts: %s",
                    url[:80],
                    max_attempts,
                    exc,
                )
        return None

    async def _send_url_as_file(
        self,
        chat_id: str,
        url: str,
        caption: Optional[str],
        reply_to: Optional[str],
        kind: str = "file",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Download a URL and upload it as a file attachment."""
        fallback_text = f"{caption or ''}\n{url}".strip()
        if not is_safe_url(url):
            logger.warning("Mattermost: blocked unsafe URL (SSRF protection)")
            return await self.send(chat_id, fallback_text, reply_to, metadata=metadata)

        fname = url.rsplit("/", 1)[-1].split("?")[0] or f"{kind}.png"
        downloaded = await self._download_url(url)
        if downloaded is None:
            logger.warning("Mattermost: download returned no data for %s", url[:80])
            return await self.send(chat_id, fallback_text, reply_to, metadata=metadata)

        file_data, ct = downloaded
        try:
            file_id = await self._upload_file(chat_id, file_data, fname, ct)
        except _MattermostApiError as exc:
            logger.warning("Mattermost: upload failed for %s: %s", url[:80], exc)
            return await self.send(chat_id, fallback_text, reply_to, metadata=metadata)
        return await self._post_attachments(chat_id, [file_id], caption, reply_to, metadata)

    async def _send_local_file(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str],
        reply_to: Optional[str],
        file_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a local file and attach it to a post."""
        p = Path(file_path)
        if not p.is_file():
            logger.warning("Mattermost: local file not found: %s", file_path)
            return SendResult(
                success=False,
                error=f"Local file not found: {file_name or p.name}",
                error_kind="not_found",
                retryable=False,
            )
        fname = file_name or p.name
        ct = mimetypes.guess_type(fname)[0] or "application/octet-stream"
        try:
            file_data = read_bytes(p)
        except OSError as exc:
            logger.warning("Mattermost: failed to read local file %s: %s", file_path, exc)
            return SendResult(
                success=False,
                error=f"Failed to read local file: {exc}",
                error_kind="bad_format",
                retryable=False,
            )
        try:
            file_id = await self._upload_file(chat_id, file_data, fname, ct)
        except _MattermostApiError as exc:
            return _send_result_from_error(exc)
        return await self._post_attachments(chat_id, [file_id], caption, reply_to, metadata)

    async def _send_single_image_fallback(
        self,
        chat_id: str,
        image_url: str,
        alt_text: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Fallback used when a batched multi-image post cannot be built."""
        if image_url.startswith("file://"):
            local_path = unquote(image_url[7:])
            return await self._send_local_file(chat_id, local_path, alt_text or None, None, metadata=metadata)
        return await self.send_image(chat_id, image_url, alt_text or None, metadata=metadata)

    async def send_multiple_images(
        self,
        chat_id: str,
        images: List[Tuple[str, str]],
        metadata: Optional[Dict[str, Any]] = None,
        human_delay: float = 0.0,
    ) -> None:
        """Send images in posts carrying up to five attachments each.

        Mattermost limits ``file_ids`` to five per post, so larger batches are
        chunked.  Each image is uploaded individually, then a single post is
        created referencing the uploaded file IDs.  A failed chunk falls back
        to per-image delivery.
        """
        if not images:
            return

        chunks = [images[i : i + _MAX_FILE_IDS_PER_POST] for i in range(0, len(images), _MAX_FILE_IDS_PER_POST)]
        for chunk_idx, chunk in enumerate(chunks):
            if human_delay > 0 and chunk_idx > 0:
                await asyncio.sleep(human_delay)

            uploaded_any = False
            try:
                file_ids: List[str] = []
                caption_parts: List[str] = []
                for image_url, alt_text in chunk:
                    if alt_text:
                        caption_parts.append(alt_text)
                    if image_url.startswith("file://"):
                        local_path = unquote(image_url[7:])
                        p = Path(local_path)
                        if not p.is_file():
                            logger.warning("Mattermost: skipping missing image %s", local_path)
                            continue
                        fname = p.name
                        ct = mimetypes.guess_type(fname)[0] or "image/png"
                        try:
                            file_data = read_bytes(p)
                        except OSError as exc:
                            logger.warning("Mattermost: failed to read image %s: %s", local_path, exc)
                            continue
                    else:
                        if not is_safe_url(image_url):
                            logger.warning("Mattermost: blocked unsafe image URL in batch")
                            continue
                        downloaded = await self._download_url(image_url)
                        if downloaded is None:
                            continue
                        file_data, ct = downloaded
                        fname = image_url.rsplit("/", 1)[-1].split("?")[0] or f"image_{len(file_ids)}.png"

                    try:
                        fid = await self._upload_file(chat_id, file_data, fname, ct)
                    except _MattermostApiError as exc:
                        logger.warning("Mattermost: batch image upload failed: %s", exc)
                        continue
                    file_ids.append(fid)

                if not file_ids:
                    logger.warning(
                        "Mattermost: no images uploaded for chunk %d/%d; falling back per image",
                        chunk_idx + 1,
                        len(chunks),
                    )
                    for image_url, alt_text in chunk:
                        await self._send_single_image_fallback(chat_id, image_url, alt_text, metadata)
                    continue

                logger.info(
                    "Mattermost: sending %d image(s) as single post (chunk %d/%d)",
                    len(file_ids),
                    chunk_idx + 1,
                    len(chunks),
                )
                result = await self._post_attachments(chat_id, file_ids, "\n".join(caption_parts), None, metadata)
                uploaded_any = True
                if not result.success:
                    logger.warning("Mattermost: multi-image post failed (%s); falling back", result.error)
                    for image_url, alt_text in chunk:
                        await self._send_single_image_fallback(chat_id, image_url, alt_text, metadata)
            except Exception as exc:  # pragma: no cover - defensive boundary
                logger.warning(
                    "Mattermost: multi-image send failed (chunk %d/%d), falling back: %s",
                    chunk_idx + 1,
                    len(chunks),
                    exc,
                    exc_info=True,
                )
                if not uploaded_any:
                    for image_url, alt_text in chunk:
                        await self._send_single_image_fallback(chat_id, image_url, alt_text, metadata)

    # ------------------------------------------------------------------
    # WebSocket
    # ------------------------------------------------------------------

    def _build_ws_url(self) -> str:
        """Build the WebSocket URL from the configured server base URL."""
        parsed = urlparse(self._base_url)
        scheme = "wss" if parsed.scheme.lower() == "https" else "ws"
        base_path = parsed.path.rstrip("/")
        return f"{scheme}://{parsed.netloc}{base_path}/api/v4/websocket"

    async def _ws_loop(self) -> None:
        """Connect to the WebSocket and listen for events, reconnecting on failure."""
        delay = _RECONNECT_BASE_DELAY
        while not self._closing:
            try:
                await self._ws_connect_and_listen()
                # Clean disconnect -- reset backoff.
                delay = _RECONNECT_BASE_DELAY
            except asyncio.CancelledError:
                return
            except _MattermostWsAuthError as exc:
                if self._closing:
                    return
                logger.error("Mattermost WS authentication failed — stopping reconnect: %s", exc)
                self._set_fatal_error(
                    "auth_failed",
                    f"Mattermost WebSocket authentication failed: {exc}",
                    retryable=False,
                )
                return
            except Exception as exc:
                if self._closing:
                    return
                logger.warning("Mattermost WS error: %s — reconnecting in %.0fs", exc, delay)

            if self._closing:
                return
            jitter = delay * _RECONNECT_JITTER * random.random()
            try:
                await asyncio.sleep(delay + jitter)
            except asyncio.CancelledError:
                return
            delay = min(delay * 2, _RECONNECT_MAX_DELAY)

    async def _ws_connect_and_listen(self) -> None:
        """Single WebSocket session: connect, authenticate, process events."""
        session = self._require_session()
        ws_url = self._build_ws_url()
        logger.info("Mattermost: connecting to %s", ws_url)
        try:
            ws = await session.ws_connect(ws_url, heartbeat=30.0)
        except aiohttp.WSServerHandshakeError as exc:
            if exc.status in {401, 403}:
                raise _MattermostWsAuthError(f"WebSocket handshake rejected (HTTP {exc.status})") from exc
            raise

        self._ws = ws
        try:
            auth_msg = {
                "seq": 1,
                "action": "authentication_challenge",
                "data": {"token": self._token},
            }
            await ws.send_json(auth_msg)

            # Wait for the explicit authentication reply instead of assuming
            # success.  The initial "hello" event is not proof of auth.
            deadline = time.monotonic() + WS_AUTH_TIMEOUT
            authenticated = False
            while not authenticated:
                if self._closing:
                    return
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Mattermost WebSocket authentication timed out")
                try:
                    raw_msg = await ws.receive(timeout=remaining)
                except asyncio.TimeoutError as exc:
                    raise TimeoutError("Mattermost WebSocket authentication timed out") from exc
                if raw_msg.type in {aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY}:
                    try:
                        payload = json.loads(raw_msg.data)
                    except (json.JSONDecodeError, TypeError, ValueError):
                        continue
                    if not isinstance(payload, dict):
                        continue
                    if str(payload.get("seq_reply")) == "1":
                        status = str(payload.get("status", "")).upper()
                        if status == "OK":
                            authenticated = True
                            break
                        detail = payload.get("error") or payload.get("message") or status or "unknown error"
                        raise _MattermostWsAuthError(f"authentication rejected: {detail}")
                    if payload.get("event") == "posted":
                        self._spawn_task(self._handle_ws_event(payload), name="mattermost-post")
                elif raw_msg.type in {
                    aiohttp.WSMsgType.ERROR,
                    aiohttp.WSMsgType.CLOSE,
                    aiohttp.WSMsgType.CLOSING,
                    aiohttp.WSMsgType.CLOSED,
                }:
                    raise ConnectionError(f"Mattermost WebSocket closed during authentication ({raw_msg.type})")

            logger.info("Mattermost: WebSocket connected and authenticated")

            async for raw_msg in ws:
                if self._closing:
                    return
                if raw_msg.type in {aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY}:
                    try:
                        event = json.loads(raw_msg.data)
                    except (json.JSONDecodeError, TypeError, ValueError):
                        continue
                    if isinstance(event, dict) and event.get("event") == "posted":
                        # Dispatch off the receive loop so media downloads and
                        # the agent turn never stall heartbeats or later events.
                        self._spawn_task(self._handle_ws_event(event), name="mattermost-post")
                elif raw_msg.type in {
                    aiohttp.WSMsgType.ERROR,
                    aiohttp.WSMsgType.CLOSE,
                    aiohttp.WSMsgType.CLOSING,
                    aiohttp.WSMsgType.CLOSED,
                }:
                    logger.info("Mattermost: WebSocket closed (%s)", raw_msg.type)
                    break
        finally:
            if self._ws is ws:
                self._ws = None
            if not ws.closed:
                try:
                    await ws.close()
                except Exception as exc:
                    logger.debug("Mattermost: WebSocket close error: %s", exc)

    # ------------------------------------------------------------------
    # Inbound config helpers
    # ------------------------------------------------------------------

    def _config_flag(self, extra_key: str, env_name: str, default: bool) -> bool:
        """Read a boolean setting from config.extra first, then env."""
        raw: Any = None
        if isinstance(self.config.extra, dict) and extra_key in self.config.extra:
            raw = self.config.extra.get(extra_key)
        if raw is None:
            raw = os.getenv(env_name)
        if raw is None:
            return default
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in {"true", "1", "yes", "on"}:
            return True
        if text in {"false", "0", "no", "off"}:
            return False
        return default

    def _config_list(self, extra_key: str, env_name: str) -> set[str]:
        """Read a comma-separated/list setting from config.extra, then env."""
        raw: Any = None
        if isinstance(self.config.extra, dict) and extra_key in self.config.extra:
            raw = self.config.extra.get(extra_key)
        if raw is None:
            raw = os.getenv(env_name, "")
        if isinstance(raw, (list, tuple, set)):
            return {str(item).strip() for item in raw if str(item).strip()}
        return {part.strip() for part in str(raw).split(",") if part.strip()}

    async def _handle_ws_event(self, event: Dict[str, Any]) -> None:
        """Process a single posted WebSocket event."""
        if event.get("event") != "posted":
            return
        data = event.get("data", {})
        if not isinstance(data, dict):
            return
        raw_post = data.get("post")
        if isinstance(raw_post, str):
            try:
                post = json.loads(raw_post)
            except (json.JSONDecodeError, TypeError, ValueError):
                return
        elif isinstance(raw_post, dict):
            post = raw_post
        else:
            return
        if not isinstance(post, dict):
            return

        # Ignore own messages and system posts.
        user_id = str(post.get("user_id") or "")
        if not user_id or user_id == self._bot_user_id:
            return
        if post.get("type"):
            return

        channel_id = str(post.get("channel_id") or data.get("channel_id") or "")
        post_id = str(post.get("id") or "")
        if not channel_id or not post_id:
            return

        # Deduplicate before any await so concurrent events cannot race.
        raw_message_text = post.get("message")
        message_text = raw_message_text if isinstance(raw_message_text, str) else str(raw_message_text or "")
        if self._dedup.is_duplicate(channel_id, post_id, message_text):
            return

        # User allowlist.
        if not self._config_flag("allow_all_users", "MATTERMOST_ALLOW_ALL_USERS", False):
            allowed_users = {uid.lower() for uid in self._config_list("allowed_users", "MATTERMOST_ALLOWED_USERS")}
            if allowed_users and user_id.lower() not in allowed_users:
                logger.debug("Mattermost: ignoring message from non-allowed user: %s", user_id)
                return

        channel_type_raw = str(data.get("channel_type") or post.get("channel_type") or "O")
        chat_type = _CHANNEL_TYPE_MAP.get(channel_type_raw, "channel")

        file_ids_raw = post.get("file_ids") or []
        if isinstance(file_ids_raw, str):
            try:
                file_ids_raw = json.loads(file_ids_raw)
            except (json.JSONDecodeError, TypeError, ValueError):
                file_ids_raw = []
        file_ids = [str(fid) for fid in file_ids_raw if fid] if isinstance(file_ids_raw, list) else []

        # Mention-gating for non-DM channels:
        #   require_mention: require @mention in channels (default: true)
        #   free_response_channels: channels where the bot responds without mention
        #   allowed_channels: if set, bot only responds in these channels
        if channel_type_raw != "D":
            allowed_channels = self._config_list("allowed_channels", "MATTERMOST_ALLOWED_CHANNELS")
            if allowed_channels and channel_id not in allowed_channels:
                logger.debug("Mattermost: ignoring message in non-allowed channel: %s", channel_id)
                return

            require_mention = self._config_flag("require_mention", "MATTERMOST_REQUIRE_MENTION", True)
            free_channels = self._config_list("free_response_channels", "MATTERMOST_FREE_RESPONSE_CHANNELS")
            is_free_channel = channel_id in free_channels
            has_mention = self._message_mentions_bot(post, message_text)
            if require_mention and not is_free_channel and not has_mention:
                logger.debug("Mattermost: skipping non-DM message without @mention (channel=%s)", channel_id)
                return
            if has_mention:
                message_text = self._strip_bot_mentions(message_text)

        if message_text[:1].isspace() and message_text.lstrip().startswith("/"):
            message_text = message_text.lstrip()

        if not message_text.strip() and not file_ids:
            return

        sender_name = str(data.get("sender_name") or "").lstrip("@") or user_id

        # Thread support: reply within a thread uses root_id; in thread mode
        # top-level channel posts become valid roots for progress updates.
        thread_id = str(post.get("root_id") or "") or None
        if not thread_id and self._reply_mode == "thread" and channel_type_raw != "D":
            thread_id = post_id

        msg_type = MessageType.COMMAND if message_text.startswith("/") else MessageType.TEXT

        # Download attachments immediately: API downloads require auth headers
        # that downstream tools will not have.
        media_urls: List[str] = []
        media_types: List[str] = []
        for fid in file_ids:
            cached = await self._download_attachment(fid)
            if cached is not None:
                media_urls.append(cached[0])
                media_types.append(cached[1])

        if media_types and msg_type == MessageType.TEXT:
            if any(m.startswith("image/") for m in media_types):
                msg_type = MessageType.PHOTO
            elif any(m.startswith("audio/") for m in media_types):
                msg_type = MessageType.VOICE
            elif any(m.startswith("video/") for m in media_types):
                msg_type = MessageType.VIDEO
            else:
                msg_type = MessageType.DOCUMENT

        if not message_text.strip() and not media_urls:
            logger.debug("Mattermost: skipping empty post %s after attachment handling", post_id)
            return

        source = self.build_source(
            chat_id=channel_id,
            chat_type=chat_type,
            user_id=user_id,
            user_name=sender_name,
            thread_id=thread_id,
        )
        channel_prompt = resolve_channel_prompt(self.config.extra or {}, "mattermost", channel_id)
        msg_event = MessageEvent(
            text=message_text,
            message_type=msg_type,
            source=source,
            raw_message=post,
            message_id=post_id,
            media_urls=media_urls,
            media_types=media_types,
            channel_prompt=channel_prompt,
        )
        await self.handle_message(msg_event)

    def _mention_names(self) -> List[str]:
        """Return candidate mention names for the bot."""
        names: List[str] = []
        if self._bot_username:
            names.append(self._bot_username.lstrip("@"))
        if self._bot_user_id:
            names.append(self._bot_user_id)
        return [name for name in names if name]

    def _message_mentions_bot(self, post: Dict[str, Any], text: str) -> bool:
        """Check whether a message mentions the bot by post metadata or text."""
        raw_mentions = post.get("mentions")
        if isinstance(raw_mentions, str):
            try:
                raw_mentions = json.loads(raw_mentions)
            except (json.JSONDecodeError, TypeError, ValueError):
                raw_mentions = []
        if isinstance(raw_mentions, list) and self._bot_user_id and self._bot_user_id in {str(m) for m in raw_mentions}:
            return True
        for name in self._mention_names():
            pattern = rf"(?<![\w@])@{re.escape(name)}\b"
            if re.search(pattern, text, flags=re.IGNORECASE):
                return True
        return False

    def _strip_bot_mentions(self, text: str) -> str:
        """Remove @bot mention tokens so the agent sees clean input."""
        cleaned = text
        for name in self._mention_names():
            pattern = rf"(?<![\w@])@{re.escape(name)}\b[,:]?"
            cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
        return cleaned.strip()

    async def _download_attachment(self, file_id: str) -> Optional[Tuple[str, str]]:
        """Download a Mattermost file and cache it locally by MIME type."""
        try:
            info = await self._api_get(f"files/{file_id}/info")
        except _MattermostApiError as exc:
            logger.warning("Mattermost: failed to fetch info for file %s: %s", file_id, exc)
            return None
        if not isinstance(info, dict):
            return None
        fname = str(info.get("name") or f"file_{file_id}")
        mime = str(info.get("mime_type") or "")
        ext = Path(fname).suffix
        session = self._session
        if session is None or session.closed:
            return None
        dl_url = f"{self._base_url}/api/v4/files/{file_id}"
        try:
            async with session.get(
                dl_url,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=aiohttp.ClientTimeout(total=_UPLOAD_TIMEOUT_SECONDS),
            ) as resp:
                if resp.status >= 400:
                    logger.warning("Mattermost: failed to download file %s: HTTP %s", file_id, resp.status)
                    return None
                content_length = resp.content_length
                if content_length is not None and content_length > _MAX_MEDIA_DOWNLOAD_BYTES:
                    logger.warning("Mattermost: file %s exceeds inbound media size limit", file_id)
                    return None
                file_data = await resp.read()
                if not mime:
                    mime = resp.content_type or "application/octet-stream"
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            logger.warning("Mattermost: error downloading file %s: %s", file_id, exc)
            return None
        if len(file_data) > _MAX_MEDIA_DOWNLOAD_BYTES:
            logger.warning("Mattermost: file %s exceeds inbound media size limit", file_id)
            return None
        if not ext:
            ext = mimetypes.guess_extension(mime) or ""
        lower = mime.lower()
        try:
            if lower.startswith("image/"):
                local_path = cache_image_from_bytes(file_data, ext or ".png")
                mime = mime or "image/png"
            elif lower.startswith("audio/"):
                local_path = cache_audio_from_bytes(file_data, ext or ".ogg")
                mime = mime or "audio/ogg"
            elif lower.startswith("video/"):
                local_path = cache_video_from_bytes(file_data, ext or ".mp4")
                mime = mime or "video/mp4"
            else:
                local_path = cache_document_from_bytes(file_data, fname)
                mime = mime or "application/octet-stream"
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.warning("Mattermost: failed to cache file %s: %s", file_id, exc)
            return None
        return local_path, mime


# ---------------------------------------------------------------------------
# Plugin standalone-send (out-of-process cron delivery via Mattermost REST)
# ---------------------------------------------------------------------------


async def _standalone_send(
    pconfig,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,
    media_files: Optional[list] = None,
    force_document: bool = False,
) -> Dict[str, Any]:
    """Send via the Mattermost v4 REST API without a live gateway adapter.

    Used by ``tools/send_message_tool._send_via_adapter`` when the gateway
    runner is not in this process (typical for cron jobs running
    out-of-process).  Reads ``MATTERMOST_TOKEN`` from ``pconfig.token`` (set
    by the gateway config loader from env) and falls back to the
    ``MATTERMOST_TOKEN`` env var.  Server URL comes from
    ``pconfig.extra["url"]`` (set by the YAML bridge / env loader) or the
    ``MATTERMOST_URL`` env var.

    Thread replies (Mattermost CRT) are supported via the ``root_id`` field
    on the ``POST /posts`` payload -- pass ``thread_id`` when threading is
    desired.  ``media_files`` are uploaded via ``POST /files``
    (multipart/form-data), then their returned ``file_id`` values are
    attached to the post (at most five per post).

    ``force_document`` is accepted for signature parity with other
    standalone senders but unused -- Mattermost stores every uploaded file
    as a generic attachment regardless.
    """
    base_url = ((getattr(pconfig, "extra", None) or {}).get("url") or get_env_value("MATTERMOST_URL") or "").rstrip("/")
    token = (getattr(pconfig, "token", None) or get_env_value("MATTERMOST_TOKEN") or "").strip()
    if not base_url or not token:
        return {"error": "Mattermost standalone send: MATTERMOST_URL and MATTERMOST_TOKEN must both be set"}

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    upload_headers = {"Authorization": f"Bearer {token}"}
    media_files = media_files or []
    if len(media_files) > _MAX_FILE_IDS_PER_POST:
        return {"error": f"Mattermost supports at most {_MAX_FILE_IDS_PER_POST} attachments per post"}

    try:
        proxy_url = resolve_proxy_url(platform_env_var="MATTERMOST_PROXY")
        request_kwargs = proxy_kwargs_for_aiohttp(proxy_url)
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=_UPLOAD_TIMEOUT_SECONDS),
        ) as session:
            file_ids: List[str] = []
            for media in media_files:
                file_path = media.get("path") if isinstance(media, dict) else media
                if not file_path or not os.path.exists(file_path):
                    return {"error": f"Mattermost standalone send: media file not found: {file_path}"}
                upload_name = os.path.basename(str(file_path))
                upload_mime = mimetypes.guess_type(upload_name)[0] or "application/octet-stream"
                upload_data = read_bytes(file_path)
                upload_attempt = 0
                while True:
                    form = aiohttp.FormData()
                    form.add_field("channel_id", chat_id)
                    form.add_field("files", upload_data, filename=upload_name, content_type=upload_mime)
                    async with session.post(
                        f"{base_url}/api/v4/files",
                        data=form,
                        headers=upload_headers,
                        **request_kwargs,
                    ) as upload_resp:
                        if upload_resp.status == 429 and upload_attempt < _API_MAX_ATTEMPTS - 1:
                            retry_after = _parse_retry_after_headers(upload_resp.headers)
                            delay = retry_after if retry_after is not None else _API_DEFAULT_RETRY_DELAY * (2**upload_attempt)
                            await asyncio.sleep(min(delay, _API_MAX_RETRY_DELAY))
                            upload_attempt += 1
                            continue
                        if upload_resp.status not in {200, 201}:
                            body = await upload_resp.text()
                            return {"error": f"Mattermost file upload failed ({upload_resp.status}): {body[:400]}"}
                        upload_data_json = await upload_resp.json(content_type=None)
                        infos = upload_data_json.get("file_infos", []) if isinstance(upload_data_json, dict) else []
                        if not infos or not infos[0].get("id"):
                            return {"error": "Mattermost file upload response did not include a file id"}
                        file_ids.append(str(infos[0]["id"]))
                        break

            payload: Dict[str, Any] = {
                "channel_id": chat_id,
                "message": message,
            }
            if thread_id:
                payload["root_id"] = thread_id
            if file_ids:
                payload["file_ids"] = file_ids

            post_attempt = 0
            while True:
                async with session.post(
                    f"{base_url}/api/v4/posts",
                    headers=headers,
                    json=payload,
                    **request_kwargs,
                ) as resp:
                    if resp.status == 429 and post_attempt < _API_MAX_ATTEMPTS - 1:
                        retry_after = _parse_retry_after_headers(resp.headers)
                        delay = retry_after if retry_after is not None else _API_DEFAULT_RETRY_DELAY * (2**post_attempt)
                        await asyncio.sleep(min(delay, _API_MAX_RETRY_DELAY))
                        post_attempt += 1
                        continue
                    if resp.status not in {200, 201}:
                        body = await resp.text()
                        return {"error": f"Mattermost API error ({resp.status}): {body[:400]}"}
                    data = await resp.json(content_type=None)
                    break

            return {
                "success": True,
                "platform": "mattermost",
                "chat_id": chat_id,
                "message_id": data.get("id") if isinstance(data, dict) else None,
            }
    except aiohttp.ClientError as exc:
        return {"error": f"Mattermost send failed (network): {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"Mattermost send failed: {exc}"}


# ---------------------------------------------------------------------------
# Interactive setup wizard
# ---------------------------------------------------------------------------


def interactive_setup() -> None:
    """Guide the user through Mattermost bot setup.

    Mirrors Discord/Teams' ``interactive_setup`` shape: prompts for the
    server URL + bot token, captures an allowlist, and offers to set a home
    channel.
    """
    print_header("Mattermost")
    existing = get_env_value("MATTERMOST_TOKEN")
    if existing:
        print_info("Mattermost: already configured")
        if not prompt_yes_no("Reconfigure Mattermost?", False):
            return
    print_info("Works with any self-hosted Mattermost instance.")
    print_info("   1. In Mattermost: Integrations → Bot Accounts → Add Bot Account")
    print_info("   2. Copy the bot token")
    print()
    mm_url = prompt("Mattermost server URL (e.g. https://mm.example.com)")
    if mm_url:
        save_env_value("MATTERMOST_URL", mm_url.rstrip("/"))
    token = prompt("Bot token", password=True)
    if not token:
        return
    save_env_value("MATTERMOST_TOKEN", token)
    print_success("Mattermost token saved")
    print()
    print_info("🔒 Security: Restrict who can use your bot")
    print_info("   To find your user ID: click your avatar → Profile")
    print_info("   or use the API: GET /api/v4/users/me")
    print()
    allowed_users = prompt("Allowed user IDs (comma-separated, leave empty for open access)")
    if allowed_users:
        save_env_value("MATTERMOST_ALLOWED_USERS", allowed_users.replace(" ", ""))
        print_success("Mattermost allowlist configured")
    else:
        print_info("⚠️  No allowlist set - anyone who can message the bot can use it!")
    print()
    print_info("📬 Home Channel: where Encre delivers cron job results and notifications.")
    print_info("   To get a channel ID: click channel name → View Info → copy the ID")
    print_info("   You can also set this later by typing /set-home in a Mattermost channel.")
    home_channel = prompt("Home channel ID (leave empty to set later with /set-home)")
    if home_channel:
        save_env_value("MATTERMOST_HOME_CHANNEL", home_channel)
    print_info("   Open config in your editor:  encre config edit")


# ---------------------------------------------------------------------------
# YAML -> env config bridge (apply_yaml_config_fn, #25443)
# ---------------------------------------------------------------------------


def _apply_yaml_config(yaml_cfg: dict, mattermost_cfg: dict) -> dict | None:
    """Translate ``config.yaml`` ``mattermost:`` keys into env vars.

    Implements the ``apply_yaml_config_fn`` contract (#24836 / #25443).
    The adapter reads ``PlatformConfig.extra`` first with environment
    fallbacks for ``MATTERMOST_REQUIRE_MENTION``,
    ``MATTERMOST_FREE_RESPONSE_CHANNELS`` and
    ``MATTERMOST_ALLOWED_CHANNELS``.  This hook translates legacy
    ``config.yaml`` keys into env vars only when the env var is unset, so
    explicit environment configuration always wins.
    """
    if "require_mention" in mattermost_cfg and not os.getenv("MATTERMOST_REQUIRE_MENTION"):
        os.environ["MATTERMOST_REQUIRE_MENTION"] = str(mattermost_cfg["require_mention"]).lower()

    frc = mattermost_cfg.get("free_response_channels")
    if frc is not None and not os.getenv("MATTERMOST_FREE_RESPONSE_CHANNELS"):
        if isinstance(frc, list):
            frc = ",".join(str(v) for v in frc)
        os.environ["MATTERMOST_FREE_RESPONSE_CHANNELS"] = str(frc)

    ac = mattermost_cfg.get("allowed_channels")
    if ac is not None and not os.getenv("MATTERMOST_ALLOWED_CHANNELS"):
        if isinstance(ac, list):
            ac = ",".join(str(v) for v in ac)
        os.environ["MATTERMOST_ALLOWED_CHANNELS"] = str(ac)

    return None


# ---------------------------------------------------------------------------
# is_connected probe
# ---------------------------------------------------------------------------


def _is_connected(config) -> bool:
    """Mattermost is considered connected when BOTH token and URL are set.

    Reads via ``get_env_value`` at call time so ambient environment and the
    persisted env store are both honored.
    """
    return bool((get_env_value("MATTERMOST_TOKEN") or "").strip() and (get_env_value("MATTERMOST_URL") or "").strip())


# ---------------------------------------------------------------------------
# Plugin registration entry point
# ---------------------------------------------------------------------------


def _build_adapter(config):
    """Registry factory that constructs :class:`MattermostAdapter`.

    Wired into the platform registry as the adapter factory, so the runner
    calls this with the resolved ``PlatformConfig`` at plugin enable time.
    Kept as a thin wrapper so the registry entry does not need to name the
    concrete class directly.

    Args:
        config: The platform config object supplied by the registry.
    """
    return MattermostAdapter(config)
