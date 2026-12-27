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

"""Gateway transport, token and REST request mixin for ``QQAdapter``."""

import asyncio


import json

import logging


import os


import time


from typing import Any, Dict, Optional


import aiohttp

import httpx


from encre_agent.gateway.platforms.connector_common import (
    table_backoff,
)


from .constants import (
    CONNECT_TIMEOUT_SECONDS,
    MAX_QUICK_DISCONNECT_COUNT,
    MAX_RECONNECT_ATTEMPTS,
    QUICK_DISCONNECT_THRESHOLD,
    RATE_LIMIT_DELAY,
    RECONNECT_BACKOFF,
)


from .utils import (
    build_user_agent,
)

from .common import (
    QQCloseError,
)
from .transport import _QQTransportMixin

logger = logging.getLogger(__name__)


class _QQConnectionMixin(_QQTransportMixin):
    """Gateway transport, token and REST request mixin for ``QQAdapter``."""

    @property
    def is_connected(self) -> bool:
        """Return True only when the QQ WebSocket transport is usable.

        True when the adapter is running, the socket object exists, and it is
        not closed -- i.e. a frame can actually be written.
        """
        return bool(self._running and self._ws and not self._ws.closed)

    @property
    def name(self) -> str:
        """Adapter name used as the registry key for this platform.

        ``GatewayRunner`` uses this string to look up credentials and
        config.extra sections, so it must match the platform key in config.yaml
        exactly.
        """
        return "QQBot"

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Authenticate, obtain the gateway URL, and open the WebSocket.

        Four-step connection sequence:
            1. Validate dependencies (aiohttp, httpx) and credentials.
            2. Acquire OAuth2 access token via ``_ensure_token()``.
            3. Fetch WebSocket gateway URL via ``_get_gateway_url()``.
            4. Open WS connection via ``_open_ws()`` and start background tasks.

        Args:
            is_reconnect: False on cold boot; True when the reconnect watcher
                re-establishes this platform after an outage. QQBot has no
                server-side update queue so this flag is accepted for interface
                conformance only.

        Returns:
            True if connected successfully, False otherwise (fatal error set).
        """
        # Step 0: Fail fast when credentials are absent.
        # aiohttp/httpx are imported at module level -- ImportError on startup if missing.
        if not self._app_id or not self._client_secret:
            message = "QQ startup failed: QQ_APP_ID and QQ_CLIENT_SECRET are required"
            self._set_fatal_error("qq_missing_credentials", message, retryable=True)
            logger.warning("[%s] %s", self._log_tag, message)
            return False

        try:
            # Build the HTTP client used for token fetch and gateway lookup.
            self._http_client = httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
            )

            # Step 1: Obtain the OAuth2 access token (cached, refreshed if expired).
            await self._ensure_token()

            # Step 2: Resolve the WebSocket gateway URL from the REST API.
            gateway_url = await self._get_gateway_url()
            logger.info("[%s] Gateway URL: %s", self._log_tag, gateway_url)

            # Step 3: Open the persistent WebSocket connection.
            await self._open_ws(gateway_url)

            # Step 4: Spawn the listen and heartbeat background tasks. Cancel
            # any stale pair first so a second connect() cannot leave two
            # listeners racing on the same adapter.
            stale = [task for task in (self._listen_task, self._heartbeat_task) if task and not task.done()]
            for task in stale:
                task.cancel()
            if stale:
                await asyncio.gather(*stale, return_exceptions=True)
            self._listen_task = asyncio.create_task(self._listen_loop())
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            self._mark_connected()
            logger.info("[%s] Connected", self._log_tag)
            return True
        except Exception as exc:
            message = f"QQ startup failed: {exc}"
            self._set_fatal_error("qq_connect_error", message, retryable=True)
            logger.error("[%s] %s", self._log_tag, message, exc_info=True)
            await self._cleanup()
            return False

    async def disconnect(self) -> None:
        """Close all connections and stop listeners.

        Cancels the listen and heartbeat tasks, then releases every transport
        resource (WebSocket, HTTP session, HTTP client).
        """
        self._running = False
        self._mark_disconnected()

        if self._listen_task:
            self._listen_task.cancel()
            try:
                await self._listen_task
            except asyncio.CancelledError:
                pass
            self._listen_task = None

        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
            self._heartbeat_task = None

        await self._cleanup()
        logger.info("[%s] Disconnected", self._log_tag)

    async def _cleanup(self) -> None:
        """Close the WebSocket, HTTP session, and HTTP client.

        Idempotent: a closed or ``None`` resource is skipped. Also fails any
        futures still waiting on a response so they don't hang after teardown.
        """
        await self._cancel_background_tasks()

        if self._ws and not self._ws.closed:
            await self._ws.close()
        self._ws = None

        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None

        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

        # Fail any request still awaiting a WS reply.
        for fut in self._pending_responses.values():
            if not fut.done():
                fut.set_exception(RuntimeError("Disconnected"))
        self._pending_responses.clear()

    async def _open_ws(self, gateway_url: str) -> None:
        """Open a WebSocket connection to the QQ Bot gateway.

        Cleans up any existing WS/session resources before opening a new
        connection. Respects WSS_PROXY / HTTPS_PROXY environment variables for
        environments behind a corporate proxy.

        Args:
            gateway_url: WebSocket URL from the REST API.

        Raises:
            aiohttp.ClientConnectorError: If the connection cannot be
                established.
        """
        # Close existing WebSocket and session resources first.
        if self._ws and not self._ws.closed:
            await self._ws.close()
        self._ws = None
        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None

        # Honor WSL proxy env for QQ WebSocket.
        self._session = aiohttp.ClientSession(trust_env=True)
        ws_proxy = (
            os.getenv("WSS_PROXY")
            or os.getenv("wss_proxy")
            or os.getenv("HTTPS_PROXY")
            or os.getenv("https_proxy")
            or os.getenv("ALL_PROXY")
            or os.getenv("all_proxy")
        )
        self._ws = await self._session.ws_connect(
            gateway_url,
            headers={
                "User-Agent": build_user_agent(),
            },
            timeout=CONNECT_TIMEOUT_SECONDS,
            proxy=ws_proxy,
        )
        logger.info("[%s] WebSocket connected to %s", self._log_tag, gateway_url)

    async def _listen_loop(self) -> None:
        """Read WebSocket events and reconnect on errors.

        This is the main event loop -- runs until ``_running`` is False or a
        fatal error occurs. Handles all QQ Bot close codes according to the
        platform specification:

        Fatal codes (stop reconnecting):
            4001: Invalid opcode
            4002: Invalid payload
            4010: Invalid shard configuration
            4011: Sharding required but not configured
            4012: Invalid API version
            4013: Invalid intent specified
            4014: Intent not authorized for this bot
            4914: Bot offline / sandbox-only mode
            4915: Bot has been banned

        Recoverable codes:
            4004: Invalid token -> clear cached token, refresh, reconnect
            4006/4007/4900-4913: Session invalid -> clear session, re-identify
            4008: Rate limited -> back off 60s, then reconnect
            Other exceptions -> exponential backoff reconnect

        Quick disconnect detection:
            If the connection drops within QUICK_DISCONNECT_THRESHOLD seconds
            more than MAX_QUICK_DISCONNECT_COUNT times in a row, it likely
            indicates a misconfiguration (wrong credentials, missing
            permissions).
        """
        backoff_idx = 0
        connect_time = 0.0
        quick_disconnect_count = 0

        while self._running:
            try:
                connect_time = time.monotonic()
                await self._read_events()
                # Reset backoff on successful read cycle completion.
                backoff_idx = 0
                quick_disconnect_count = 0
            except asyncio.CancelledError:
                return
            except QQCloseError as exc:
                if not self._running:
                    return

                code = exc.code
                logger.warning(
                    "[%s] WebSocket closed: code=%s reason=%s",
                    self._log_tag,
                    code,
                    exc.reason,
                )

                # Quick disconnect detection (permission issues, misconfiguration).
                duration = time.monotonic() - connect_time
                if duration < QUICK_DISCONNECT_THRESHOLD and connect_time > 0:
                    quick_disconnect_count += 1
                    logger.info(
                        "[%s] Quick disconnect (%.1fs), count: %d",
                        self._log_tag,
                        duration,
                        quick_disconnect_count,
                    )
                    if quick_disconnect_count >= MAX_QUICK_DISCONNECT_COUNT:
                        logger.error(
                            "[%s] Too many quick disconnects. Check: 1) AppID/Secret correct 2) Bot permissions on QQ Open Platform",
                            self._log_tag,
                        )
                        self._set_fatal_error(
                            "qq_quick_disconnect",
                            "Too many quick disconnects —check bot permissions",
                            retryable=True,
                        )
                        return
                else:
                    quick_disconnect_count = 0

                self._mark_transport_disconnected()
                self._fail_pending("Connection closed")

                # Stop reconnecting for fatal codes (unrecoverable errors).
                if code in {
                    4001,  # Invalid opcode
                    4002,  # Invalid payload
                    4010,  # Invalid shard
                    4011,  # Sharding required
                    4012,  # Invalid API version
                    4013,  # Invalid intent
                    4014,  # Intent not authorized
                    4914,  # Offline/sandbox-only
                    4915,  # Banned
                }:
                    fatal_descriptions = {
                        4001: "invalid opcode",
                        4002: "invalid payload",
                        4010: "invalid shard",
                        4011: "sharding required",
                        4012: "invalid API version",
                        4013: "invalid intent",
                        4014: "intent not authorized",
                        4914: "offline/sandbox-only",
                        4915: "banned",
                    }
                    desc = fatal_descriptions.get(code, f"fatal error (code={code})")
                    logger.error("[%s] Bot is %s. Check QQ Open Platform.", self._log_tag, desc)
                    self._set_fatal_error(f"qq_{desc}", f"Bot is {desc}", retryable=False)
                    return

                # Rate limited -- wait and attempt reconnect with backoff.
                if code == 4008:
                    logger.info(
                        "[%s] Rate limited (4008), waiting %ds",
                        self._log_tag,
                        RATE_LIMIT_DELAY,
                    )
                    if backoff_idx >= MAX_RECONNECT_ATTEMPTS:
                        self._set_fatal_error(
                            "qq_reconnect_exhausted",
                            "QQ Bot reconnect attempts exhausted after rate limiting",
                            retryable=True,
                        )
                        return
                    await asyncio.sleep(RATE_LIMIT_DELAY)
                    if await self._reconnect(backoff_idx):
                        backoff_idx = 0
                        quick_disconnect_count = 0
                    else:
                        backoff_idx += 1
                    continue

                # Token invalid -> clear cached token so _ensure_token() refreshes.
                if code == 4004:
                    logger.info(
                        "[%s] Invalid token (4004), will refresh and reconnect",
                        self._log_tag,
                    )
                    self._access_token = None
                    self._token_expires_at = 0.0

                # Session invalid -> clear session, will re-identify on next Hello.
                # Note: 4009 (connection timeout) is NOT included here -- it is
                # resumable per the QQ protocol and should preserve session state.
                if code in {
                    4006,
                    4007,
                    4900,
                    4901,
                    4902,
                    4903,
                    4904,
                    4905,
                    4906,
                    4907,
                    4908,
                    4909,
                    4910,
                    4911,
                    4912,
                    4913,
                }:
                    logger.info(
                        "[%s] Session error (%d), clearing session for re-identify",
                        self._log_tag,
                        code,
                    )
                    self._session_id = None
                    self._last_seq = None

                if await self._reconnect(backoff_idx):
                    backoff_idx = 0
                    quick_disconnect_count = 0
                else:
                    backoff_idx += 1
                    if backoff_idx >= MAX_RECONNECT_ATTEMPTS:
                        logger.error("[%s] Max reconnect attempts reached (QQCloseError)", self._log_tag)
                        self._set_fatal_error(
                            "qq_reconnect_exhausted",
                            "QQ Bot reconnect attempts exhausted",
                            retryable=True,
                        )
                        return

            except Exception as exc:
                if not self._running:
                    return
                logger.warning("[%s] WebSocket error: %s", self._log_tag, exc)
                self._mark_transport_disconnected()
                self._fail_pending("Connection interrupted")

                if backoff_idx >= MAX_RECONNECT_ATTEMPTS:
                    logger.error("[%s] Max reconnect attempts reached", self._log_tag)
                    self._set_fatal_error(
                        "qq_reconnect_exhausted",
                        "QQ Bot reconnect attempts exhausted",
                        retryable=True,
                    )
                    return

                if await self._reconnect(backoff_idx):
                    backoff_idx = 0
                    quick_disconnect_count = 0
                else:
                    backoff_idx += 1

    async def _reconnect(self, backoff_idx: int) -> bool:
        """Attempt to reconnect the WebSocket. Returns True on success."""
        delay = table_backoff(RECONNECT_BACKOFF, backoff_idx)
        logger.info(
            "[%s] Reconnecting in %ds (attempt %d)...",
            self._log_tag,
            delay,
            backoff_idx + 1,
        )
        await asyncio.sleep(delay)

        self._heartbeat_interval = 30.0  # reset until Hello
        try:
            await self._ensure_token()
            gateway_url = await self._get_gateway_url()
            await self._open_ws(gateway_url)
            self._mark_connected()
            logger.info("[%s] Reconnected", self._log_tag)
            return True
        except Exception as exc:
            logger.warning("[%s] Reconnect failed: %s", self._log_tag, exc)
            return False

    async def _read_events(self) -> None:
        """Read WebSocket frames until connection closes.

        Processes incoming frames by type:
            TEXT -> parse JSON -> dispatch via ``_dispatch_payload``
            PING -> aiohttp auto-replies with PONG (no action needed)
            CLOSE -> raise ``QQCloseError`` with code/reason for reconnect
            CLOSED/ERROR -> raise ``RuntimeError`` to trigger reconnect

        Raises:
            RuntimeError: If the WebSocket is not connected or already closed.
                This prevents a 100% CPU spin loop when the WS is closed but
                non-None (the while-condition would be false on entry).
            QQCloseError: On CLOSE frame -- handled by ``_listen_loop``.
        """
        if not self._ws:
            raise RuntimeError("WebSocket not connected")
        if self._ws.closed:
            # A closed-but-non-None ws makes the while-condition false on entry,
            # so this would return normally -- which _listen_loop treats as a
            # clean read and immediately retries with backoff reset to 0,
            # producing a 100% CPU spin. Raise so the reconnect/backoff path runs.
            raise RuntimeError("WebSocket closed")

        while self._running and self._ws and not self._ws.closed:
            msg = await self._ws.receive()
            if msg.type == aiohttp.WSMsgType.TEXT:
                payload = self._parse_json(msg.data)
                if payload:
                    self._dispatch_payload(payload)
            elif msg.type in {
                aiohttp.WSMsgType.PING,
            }:
                # aiohttp auto-replies with PONG
                pass
            elif msg.type == aiohttp.WSMsgType.CLOSE:
                raise QQCloseError(msg.data, msg.extra)
            elif msg.type in {aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR}:
                raise RuntimeError("WebSocket closed")

    async def _heartbeat_loop(self) -> None:
        """Send periodic heartbeats (QQ Gateway expects op 1 heartbeat with latest seq).

        The interval is set from the Hello (op 10) event's heartbeat_interval.
        QQ's default is ~41s; we send at 80% of the interval to stay safe.
        Heartbeats include the last known sequence number (``_last_seq``) or
        null if no messages have been received yet.

        This loop runs until ``_running`` is False or the task is cancelled.
        Connection errors are silently caught -- the reconnect loop handles
        recovery.
        """
        try:
            while self._running:
                await asyncio.sleep(self._heartbeat_interval)
                if not self._ws or self._ws.closed:
                    continue
                try:
                    # d should be the latest sequence number received, or null
                    await self._ws.send_json({"op": 1, "d": self._last_seq})
                except Exception as exc:
                    logger.debug("[%s] Heartbeat failed: %s", self._log_tag, exc)
        except asyncio.CancelledError:
            pass

    async def _send_identify(self) -> None:
        """Send op 2 Identify to authenticate the WebSocket connection.

        After receiving op 10 Hello, the client must send op 2 Identify with
        the bot token and intents. On success the server replies with a READY
        dispatch event.

        Reference: https://bot.qq.com/wiki/develop/api-v2/dev-prepare/interface-framework/reference.html
        """
        token = await self._ensure_token()
        identify_payload = {
            "op": 2,
            "d": {
                "token": f"QQBot {token}",
                "intents": (1 << 25)
                | (1 << 30)
                | (1 << 12)
                | (1 << 26),  # C2C_GROUP_AT_MESSAGES + PUBLIC_GUILD_MESSAGES + DIRECT_MESSAGE + INTERACTION
                "shard": [0, 1],
                "properties": {
                    "$os": "macOS",
                    "$browser": "QQBotAdapter",
                    "$device": "QQBotAdapter",
                },
            },
        }
        try:
            if self._ws and not self._ws.closed:
                await self._ws.send_json(identify_payload)
                logger.info("[%s] Identify sent", self._log_tag)
            else:
                logger.warning("[%s] Cannot send Identify: WebSocket not connected", self._log_tag)
        except Exception as exc:
            logger.error("[%s] Failed to send Identify: %s", self._log_tag, exc)

    async def _send_resume(self) -> None:
        """Send op 6 Resume to re-authenticate after a reconnection.

        Reference: https://bot.qq.com/wiki/develop/api-v2/dev-prepare/interface-framework/reference.html
        """
        token = await self._ensure_token()
        resume_payload = {
            "op": 6,
            "d": {
                "token": f"QQBot {token}",
                "session_id": self._session_id,
                "seq": self._last_seq,
            },
        }
        try:
            if self._ws and not self._ws.closed:
                await self._ws.send_json(resume_payload)
                logger.info(
                    "[%s] Resume sent (session_id=%s, seq=%s)",
                    self._log_tag,
                    self._session_id,
                    self._last_seq,
                )
            else:
                logger.warning("[%s] Cannot send Resume: WebSocket not connected", self._log_tag)
        except Exception as exc:
            logger.error("[%s] Failed to send Resume: %s", self._log_tag, exc)
            # If resume fails, clear session and fall back to identify on next Hello
            self._session_id = None
            self._last_seq = None

    def _dispatch_payload(self, payload: Dict[str, Any]) -> None:
        """Route inbound WebSocket payloads (dispatch synchronously, spawn async handlers).

        QQ Bot WebSocket uses an op/code-based protocol similar to Discord:

        Operations:
            0 = Dispatch (inbound event) -- ``t`` field indicates event type.
            1 = Heartbeat (outbound) -- sent by ``_heartbeat_loop``.
            2 = Identify (outbound) -- authenticate new connection (``_send_identify``).
            6 = Resume (outbound) -- re-authenticate after reconnect (``_send_resume``).
            7 = Server Reconnect (outbound) -- close WS, reconnect with resume.
            9 = Invalid Session (outbound) -- session is invalid (True=resumable).
            10 = Hello (inbound) -- server heartbeat interval; triggers Identify/Resume.
            11 = Heartbeat ACK (inbound) -- server confirms heartbeat received.

        Sequence numbers (``s`` field):
            Monotonically increasing per gateway session. Used for resume after
            reconnect -- the client sends the last known seq in the Resume
            payload.

        Args:
            payload: Parsed JSON dict from a TEXT WebSocket frame.
        """
        op = payload.get("op")
        t = payload.get("t")
        s = payload.get("s")
        d = payload.get("d")
        # Track sequence number -- used for resume after reconnect.
        if isinstance(s, int) and (self._last_seq is None or s > self._last_seq):
            self._last_seq = s

        # op 10 = Hello (heartbeat interval) -- must reply with Identify/Resume.
        if op == 10:
            d_data = d if isinstance(d, dict) else {}
            interval_ms = d_data.get("heartbeat_interval", 30000)
            # Send heartbeats at 80% of the server interval to stay safe.
            self._heartbeat_interval = interval_ms / 1000.0 * 0.8
            logger.debug(
                "[%s] Hello received, heartbeat_interval=%dms (sending every %.1fs)",
                self._log_tag,
                interval_ms,
                self._heartbeat_interval,
            )
            # Authenticate: send Resume if we have a session, else Identify.
            # _spawn_task is safe when no event loop is running (tests).
            if self._session_id and self._last_seq is not None:
                self._spawn_task(self._send_resume(), name="qqbot-resume")
            else:
                self._spawn_task(self._send_identify(), name="qqbot-identify")
            return

        # op 0 = Dispatch -- route by event type (``t`` field).
        if op == 0 and t:
            if t == "READY":
                self._handle_ready(d)
            elif t == "RESUMED":
                logger.info("[%s] Session resumed", self._log_tag)
            elif t in {
                "C2C_MESSAGE_CREATE",
                "GROUP_AT_MESSAGE_CREATE",
                "DIRECT_MESSAGE_CREATE",
                "GUILD_MESSAGE_CREATE",
                "GUILD_AT_MESSAGE_CREATE",
            }:
                # Message events are handled asynchronously to avoid blocking the WS read loop.
                self._spawn_task(self._on_message(t, d), name="qqbot-message")
            elif t == "INTERACTION_CREATE":
                # Interaction events (button clicks) are handled asynchronously.
                self._spawn_task(self._on_interaction(d), name="qqbot-interaction")
            else:
                logger.debug("[%s] Unhandled dispatch: %s", self._log_tag, t)
            return

        # op 11 = Heartbeat ACK -- server confirms our heartbeat was received.
        if op == 11:
            return

        # op 7 = Server Reconnect -- server asks client to reconnect (e.g.
        # load-balancing, maintenance). Close the WS so _read_events raises
        # and the outer loop triggers a reconnect with Resume.
        if op == 7:
            logger.info("[%s] Server requested reconnect (op 7)", self._log_tag)
            if self._ws and not self._ws.closed:
                self._spawn_task(self._ws.close(), name="qqbot-ws-close")
            return

        # op 9 = Invalid Session -- d=True means session is resumable,
        # d=False means we must re-identify from scratch.
        if op == 9:
            resumable = bool(d) if d is not None else False
            if not resumable:
                logger.info(
                    "[%s] Invalid session (op 9, not resumable), clearing session",
                    self._log_tag,
                )
                self._session_id = None
                self._last_seq = None
            else:
                logger.info("[%s] Invalid session (op 9, resumable)", self._log_tag)
            if self._ws and not self._ws.closed:
                self._spawn_task(self._ws.close(), name="qqbot-ws-close")
            return

        logger.debug("[%s] Unknown op: %s", self._log_tag, op)

    def _handle_ready(self, d: Any) -> None:
        """Handle the READY event -- store session_id for resume."""
        if isinstance(d, dict):
            self._session_id = d.get("session_id")
            logger.info("[%s] Ready, session_id=%s", self._log_tag, self._session_id)

    @staticmethod
    def _parse_json(raw: Any) -> Optional[Dict[str, Any]]:
        """Decode a raw QQ gateway frame into a dict, tolerating bad frames.

        Frames arriving from the WS are already JSON text, but a truncated or
        garbage frame must not take down the listener loop -- returning None
        lets the caller drop the frame silently after a warning.

        Args:
            raw: Frame payload as received from the socket.

        Returns:
            Parsed dict, or None when the payload is not valid JSON.
        """
        try:
            payload = json.loads(raw)
        except Exception:
            logger.warning("[QQBot] Failed to parse JSON: %r", raw)
            return None
        return payload if isinstance(payload, dict) else None
