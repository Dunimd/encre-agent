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

"""_QQTransportMixin extracted from connection.py."""

import asyncio




import time

from typing import Any, Dict, Optional


import httpx


from .constants import (
    API_BASE,
    DEFAULT_API_TIMEOUT,
    FILE_UPLOAD_TIMEOUT,
    GATEWAY_URL_PATH,
    MEDIA_TYPE_FILE,
    TOKEN_URL,
)

from encre.pluginapi.system import get_logger
from .utils import (
    build_user_agent,
)


logger = get_logger(__name__)


class _QQTransportMixin:
    """Gateway transport, token and REST request mixin for ``QQAdapter``."""

    @property
    def _log_tag(self) -> str:
        """Log prefix including app_id for multi-instance disambiguation.

        Returns ``QQBot:<app_id>`` when the app id is known, ``QQBot`` otherwise,
        so logs from several bot instances can be told apart.
        """
        app_id = getattr(self, "_app_id", None)
        if app_id:
            return f"QQBot:{app_id}"
        return "QQBot"

    def _fail_pending(self, reason: str) -> None:
        """Fail all pending response futures.

        Sets a ``RuntimeError`` on every future still waiting in
        ``_pending_responses`` and clears the dict so no caller hangs forever
        after a transport drop.
        """
        for fut in self._pending_responses.values():
            if not fut.done():
                fut.set_exception(RuntimeError(reason))
        self._pending_responses.clear()

    def _mark_transport_disconnected(self) -> None:
        """Record that the QQ WebSocket is down while leaving the reconnect loop alive.

        BasePlatformAdapter uses _running for both process lifecycle and
        connection status. QQBot needs to keep the listener task alive across
        transient transport drops so it can continue reconnect attempts after a
        short-lived gateway or network failure.
        """
        if self.has_fatal_error:
            return
        self._write_runtime_status_safe(
            "disconnected",
            platform_state="disconnected",
            error_code=None,
            error_message=None,
        )

    async def _ensure_token(self) -> str:
        """Return a valid access token, refreshing if needed (with singleflight).

        Uses double-checked locking: checks cache before acquiring the lock,
        then re-checks after acquiring to avoid race conditions during
        concurrent refresh attempts. Token is refreshed 60 seconds before actual
        expiry to prevent edge-case failures.

        Returns:
            Valid access token string.

        Raises:
            RuntimeError: If the OAuth2 token endpoint returns an error.
        """
        # Fast path: return cached token if still valid (with 60s safety margin).
        if self._access_token and time.time() < self._token_expires_at - 60:
            return self._access_token

        # Acquire lock to prevent concurrent token refreshes (singleflight).
        async with self._token_lock:
            # Double-check after acquiring lock -- another coroutine may have refreshed.
            if self._access_token and time.time() < self._token_expires_at - 60:
                return self._access_token

            # POST to QQ OAuth2 token endpoint with app credentials.
            try:
                resp = await self._http_client.post(
                    TOKEN_URL,
                    json={"appId": self._app_id, "clientSecret": self._client_secret},
                    timeout=DEFAULT_API_TIMEOUT,
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                raise RuntimeError(f"Failed to get QQ Bot access token: {exc}") from exc

            token = data.get("access_token")
            if not token:
                raise RuntimeError(f"QQ Bot token response missing access_token: {data}")

            # Cache the token with its expiry time.
            expires_in = int(data.get("expires_in", 7200))
            self._access_token = token
            self._token_expires_at = time.time() + expires_in
            logger.info('%s Access token refreshed, expires in %ds', self._log_tag, expires_in)
            return self._access_token

    async def _get_gateway_url(self) -> str:
        """Fetch the WebSocket gateway URL from the REST API.

        Requires a valid access token (obtained via ``_ensure_token()``). The
        gateway URL is long-lived but may change across sessions.

        Returns:
            WebSocket gateway URL string.

        Raises:
            RuntimeError: If the API call fails or response is missing url.
        """
        token = await self._ensure_token()
        try:
            resp = await self._http_client.get(
                f"{API_BASE}{GATEWAY_URL_PATH}",
                headers={
                    "Authorization": f"QQBot {token}",
                    "User-Agent": build_user_agent(),
                },
                timeout=DEFAULT_API_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            raise RuntimeError(f"Failed to get QQ Bot gateway URL: {exc}") from exc

        url = data.get("url")
        if not url:
            raise RuntimeError(f"QQ Bot gateway response missing url: {data}")
        return url

    def _next_msg_seq(self, key: str) -> int:
        """Return the next monotonic ``msg_seq`` for one passive-reply target.

        QQ deduplicates passive replies by ``msg_id + msg_seq`` and requires
        the sequence to increase for every additional message sent against the
        same ``msg_id`` (starting at 1). A random sequence can collide with an
        earlier reply and make QQ silently drop the message.
        """
        if len(self._msg_seq) > 1024 and key not in self._msg_seq:
            self._msg_seq.clear()
        seq = self._msg_seq.get(key, 0) + 1
        self._msg_seq[key] = seq
        return seq

    async def _api_request(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        timeout: float = DEFAULT_API_TIMEOUT,
    ) -> Dict[str, Any]:
        """Make an authenticated REST API request to QQ Bot API.

        Automatically includes the access token in the Authorization header and
        retries timeout errors. All paths are relative to API_BASE.

        Args:
            method: HTTP method ("GET", "POST", "PUT", "DELETE").
            path: API endpoint path (e.g., "/v2/users/{id}/messages").
            body: Optional JSON request body.
            timeout: Request timeout in seconds.

        Returns:
            Parsed JSON response dict.

        Raises:
            RuntimeError: If the API returns a non-2xx status or times out.
        """
        if not self._http_client:
            raise RuntimeError("HTTP client not initialized —not connected?")

        # Ensure we have a valid token before making the request.
        token = await self._ensure_token()
        for attempt in range(2):
            headers = {
                "Authorization": f"QQBot {token}",
                "Content-Type": "application/json",
                "User-Agent": build_user_agent(),
            }
            try:
                resp = await self._http_client.request(
                    method,
                    f"{API_BASE}{path}",
                    headers=headers,
                    json=body,
                    timeout=timeout,
                )
            except httpx.TimeoutException as exc:
                raise RuntimeError(f"QQ Bot API timeout [{path}]: {exc}") from exc

            try:
                data = resp.json()
            except Exception:
                data = {}
            err_code = data.get("err_code") if isinstance(data, dict) else None

            # Official error code 40011027 (and HTTP 401) means the cached
            # access token was invalidated early; refresh once and retry.
            if (resp.status_code == 401 or err_code == 40011027) and attempt == 0:
                logger.warning(
                    '%s Access token rejected (HTTP %s, err_code=%s); refreshing',
                    self._log_tag,
                    resp.status_code,
                    err_code,
                )
                self._access_token = None
                self._token_expires_at = 0.0
                token = await self._ensure_token()
                continue

            if resp.status_code >= 400 or (isinstance(err_code, int) and err_code != 0):
                detail = data.get("message", data) if isinstance(data, dict) else resp.text[:200]
                raise RuntimeError(f"QQ Bot API error [{resp.status_code}] err_code={err_code} {path}: {detail}")
            return data

        raise RuntimeError(f"QQ Bot API error {path}: access token rejected after refresh")

    async def _upload_media(
        self,
        target_type: str,
        target_id: str,
        file_type: int,
        url: Optional[str] = None,
        file_data: Optional[str] = None,
        srv_send_msg: bool = False,
        file_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Upload media via the QQ Bot REST API and return file_info.

        Supports two upload modes:
            - URL-based: platform fetches from ``url`` (requires accessible HTTP endpoint).
            - Data-based: inline base64 data in ``file_data`` (capped at ~10 MB).

        Retries transient failures (non-4xx/5xx errors) up to 3 times with
        exponential backoff. Permanent errors (4xx, timeout) are raised
        immediately.

        Args:
            target_type: "c2c" for private chat, "group" for group chat.
            target_id: User openid or group_openid.
            file_type: Media type constant (MEDIA_TYPE_IMAGE, VIDEO, VOICE, FILE).
            url: HTTP(S) URL of the media file.
            file_data: Base64-encoded media data (alternative to url).
            srv_send_msg: Whether to send as a server message.
            file_name: Display name for file uploads (MEDIA_TYPE_FILE only).

        Returns:
            API response dict containing ``file_info`` token.

        Raises:
            RuntimeError: On permanent API errors or all retries exhausted.
        """
        path = f"/v2/users/{target_id}/files" if target_type == "c2c" else f"/v2/groups/{target_id}/files"

        body: Dict[str, Any] = {
            "file_type": file_type,
            "srv_send_msg": srv_send_msg,
        }
        if url:
            body["url"] = url
        elif file_data:
            body["file_data"] = file_data
        if file_type == MEDIA_TYPE_FILE and file_name:
            body["file_name"] = file_name

        # Retry transient upload failures (up to 3 attempts).
        for attempt in range(3):
            try:
                return await self._api_request("POST", path, body, timeout=FILE_UPLOAD_TIMEOUT)
            except RuntimeError as exc:
                err_msg = str(exc)
                # Permanent errors -- don't retry (4xx, auth, invalid, timeout).
                if any(kw in err_msg for kw in ("400", "401", "Invalid", "timeout", "Timeout")):
                    raise
                if attempt < 2:
                    await asyncio.sleep(1.5 * (attempt + 1))
                else:
                    raise

    async def _wait_for_reconnection(self) -> bool:
        """Wait for the WebSocket listener to reconnect.

        The listener loop (_listen_loop) auto-reconnects on disconnect, but
        there is a race window where send() is called right after a disconnect
        and before the reconnect completes.  This method polls is_connected for
        up to _RECONNECT_WAIT_SECONDS (15s) with _RECONNECT_POLL_INTERVAL (0.5s)
        steps.

        Returns:
            True if reconnected within the timeout, False otherwise.
        """
        logger.info('%s Not connected —waiting for reconnection (up to %.0fs)', self._log_tag, self._RECONNECT_WAIT_SECONDS)
        reconnected = await self.wait_for_reconnection(
            self._RECONNECT_WAIT_SECONDS,
            self._RECONNECT_POLL_INTERVAL,
            on_reconnected=lambda w: logger.info('%s Reconnected after %.1fs', self._log_tag, w),
        )
        if not reconnected:
            logger.warning('%s Still not connected after %.0fs', self._log_tag, self._RECONNECT_WAIT_SECONDS)
        return reconnected
