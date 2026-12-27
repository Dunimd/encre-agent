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

"""WebSocket transport mixin for ``WeComAdapter``."""

import asyncio


import json

import logging


import uuid


from typing import Any, Dict, Optional


import aiohttp

import httpx


from encre_agent.gateway.platforms.connector_common import table_backoff


from .common import (
    APP_CMD_SUBSCRIBE,
    APP_CMD_EVENT_CALLBACK,
    APP_CMD_RESPONSE,
    APP_CMD_PING,
    CALLBACK_COMMANDS,
    NON_RESPONSE_COMMANDS,
    CONNECT_TIMEOUT_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    HEARTBEAT_INTERVAL_SECONDS,
    RECONNECT_BACKOFF,
)

logger = logging.getLogger(__name__)


class _WeComConnectionMixin:
    """WebSocket transport mixin for ``WeComAdapter``."""

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Open the WebSocket, authenticate, and start the background loops.

        Missing dependencies or credentials are reported as retryable fatal
        errors so the gateway can surface the reason instead of looping on a
        configuration problem that will never heal on its own.

        Args:
            is_reconnect: Part of the ``BasePlatformAdapter`` contract and set
                by ``GatewayRunner`` on every retry. This adapter ignores it
                because authentication is performed fresh on each call, but the
                keyword must stay in the signature or callers fail with
                ``TypeError``.

        Returns:
            bool: ``True`` when the socket is open, authenticated, and both
            the listen and heartbeat loops are running.
        """
        if not self._bot_id or not self._secret:
            message = "WeCom startup failed: WECOM_BOT_ID and WECOM_SECRET are required"
            self._set_fatal_error("wecom_missing_credentials", message, retryable=True)
            logger.warning("[%s] %s", self.name, message)
            return False

        try:
            # Tighter keepalive lets idle CLOSE_WAIT connections drain promptly
            # instead of pinning file descriptors for the whole default
            # lifetime.
            from encre.pluginapi.gateway import platform_httpx_limits

            self._http_client = httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                limits=platform_httpx_limits(),
            )
            await self._open_connection()
            self._last_pong_at = asyncio.get_running_loop().time()
            self._mark_connected()
            self._listen_task = asyncio.create_task(self._listen_loop())
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            logger.info("[%s] Connected to %s", self.name, self._ws_url)
            return True
        except Exception as exc:
            message = f"WeCom startup failed: {exc}"
            self._set_fatal_error("wecom_connect_error", message, retryable=True)
            logger.error("[%s] Failed to connect: %s", self.name, exc, exc_info=True)
            await self._cleanup_ws()
            if self._http_client:
                await self._http_client.aclose()
                self._http_client = None
            return False

    async def disconnect(self) -> None:
        """Tear down the connection and every background task.

        Cancels the listen and heartbeat loops, fails all outstanding request
        futures so their callers see an error instead of hanging, closes both
        the socket/session pair and the httpx client, and clears the
        deduplication cache.

        Returns:
            None
        """
        self._running = False
        self._mark_disconnected()

        for task in list(self._pending_text_batch_tasks.values()):
            if not task.done():
                task.cancel()
        self._pending_text_batches.clear()
        self._pending_text_batch_tasks.clear()

        await self._cancel_background_tasks()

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

        self._fail_pending_responses(RuntimeError("WeCom adapter disconnected"))
        await self._cleanup_ws()

        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

        self._dedup.clear()
        logger.info("[%s] Disconnected", self.name)

    async def _cleanup_ws(self) -> None:
        """Close the live WebSocket and its parent client session.

        Both references are cleared whether or not they were open, so repeated
        calls are safe and a stale reference can never be reused by a later
        ``_open_connection``.

        Returns:
            None
        """
        if self._ws and not self._ws.closed:
            await self._ws.close()
        self._ws = None

        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None

    async def _open_connection(self) -> None:
        """Open a new WebSocket and authenticate over it.

        Replaces any existing connection first, then sends ``aibot_subscribe``
        with the bot credentials and a per-process device id and waits for the
        handshake acknowledgement. The shared ``req_id`` in the frame headers
        is what ties the subscription request to its reply.

        Returns:
            None

        Raises:
            RuntimeError: The subscription acknowledgement reported a non-zero
                ``errcode``.
            TimeoutError: No acknowledgement arrived within the connect
                timeout.
        """
        await self._cleanup_ws()
        self._session = aiohttp.ClientSession(trust_env=True)
        self._ws = await self._session.ws_connect(
            self._ws_url,
            heartbeat=HEARTBEAT_INTERVAL_SECONDS * 2,
            timeout=CONNECT_TIMEOUT_SECONDS,
        )

        req_id = self._new_req_id("subscribe")
        await self._send_json(
            {
                "cmd": APP_CMD_SUBSCRIBE,
                "headers": {"req_id": req_id},
                "body": {
                    "bot_id": self._bot_id,
                    "secret": self._secret,
                    "device_id": self._device_id,
                },
            }
        )

        auth_payload = await self._wait_for_handshake(req_id)
        errcode = auth_payload.get("errcode", 0)
        if errcode not in {0, None}:
            errmsg = auth_payload.get("errmsg", "authentication failed")
            raise RuntimeError(f"{errmsg} (errcode={errcode})")

    async def _wait_for_handshake(self, req_id: str) -> Dict[str, Any]:
        """Wait for the ``aibot_subscribe`` acknowledgement.

        Frames that arrive before the acknowledgement are discarded: the
        gateway may already stream pings, and any payload whose ``req_id`` does
        not match is either unrelated or pre-authentication traffic. The
        remaining budget is recomputed on every iteration so a single receive
        can never run past the overall connect deadline.

        Args:
            req_id: The request id sent in the subscribe frame.

        Returns:
            Dict[str, Any]: The acknowledgement payload.

        Raises:
            RuntimeError: The WebSocket is absent, or closes during auth.
            TimeoutError: No matching acknowledgement arrived in time.
        """
        if not self._ws:
            raise RuntimeError("WebSocket not initialized")

        deadline = asyncio.get_running_loop().time() + CONNECT_TIMEOUT_SECONDS
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise TimeoutError("Timed out waiting for WeCom subscribe acknowledgement")

            msg = await asyncio.wait_for(self._ws.receive(), timeout=remaining)
            if msg.type == aiohttp.WSMsgType.TEXT:
                payload = self._parse_json(msg.data)
                if not payload:
                    continue
                if payload.get("cmd") == APP_CMD_PING:
                    continue
                if self._payload_req_id(payload) == req_id:
                    return payload
                logger.debug("[%s] Ignoring pre-auth payload: %s", self.name, payload.get("cmd"))
            elif msg.type in {aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.ERROR}:
                raise RuntimeError("WeCom websocket closed during authentication")

    async def _listen_loop(self) -> None:
        """Read WebSocket events forever, reconnecting on errors.

        Owns the reconnect policy. Any exception from ``_read_events`` is
        treated as a link failure: outstanding request futures are failed, the
        adapter sleeps for the current backoff step, then retries
        ``_open_connection`` until it succeeds. A clean cancellation returns
        without retrying.

        Returns:
            None
        """
        backoff_idx = 0
        while self._running:
            try:
                await self._read_events()
                backoff_idx = 0
            except asyncio.CancelledError:
                return
            except Exception as exc:
                if not self._running:
                    return
                logger.warning("[%s] WebSocket error: %s", self.name, exc)
                self._fail_pending_responses(RuntimeError("WeCom connection interrupted"))

                # Clamp the index into the backoff table so a prolonged outage
                # cannot run past the end of the list; a successful reconnect
                # resets it.
                delay = table_backoff(RECONNECT_BACKOFF, backoff_idx)
                backoff_idx += 1
                await asyncio.sleep(delay)

                try:
                    await self._open_connection()
                    self._last_pong_at = asyncio.get_running_loop().time()
                    backoff_idx = 0
                    self._mark_connected()
                    logger.info("[%s] Reconnected", self.name)
                except Exception as reconnect_exc:
                    logger.warning("[%s] Reconnect failed: %s", self.name, reconnect_exc)

    async def _read_events(self) -> None:
        """Read WebSocket frames until the connection closes.

        Returns rather than raising when the socket closes, so the reconnect
        decision stays with ``_listen_loop``. Only TEXT frames are
        interpreted; control frames such as pongs are ignored.

        Returns:
            None

        Raises:
            RuntimeError: The socket is not connected, or a close or error
                frame was received.
        """
        if not self._ws:
            raise RuntimeError("WebSocket not connected")

        while self._running and self._ws and not self._ws.closed:
            msg = await self._ws.receive()
            if msg.type == aiohttp.WSMsgType.TEXT:
                payload = self._parse_json(msg.data)
                if payload:
                    await self._dispatch_payload(payload)
            elif msg.type in {aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSING}:
                raise RuntimeError("WeCom websocket closed")

    async def _heartbeat_loop(self) -> None:
        """Send application-level pings on an interval.

        The vendor closes idle connections server side, so an application-level
        ping is required in addition to the TCP keepalive configured at connect
        time. A failed send never propagates: it only indicates the link is
        already broken, which ``_listen_loop`` detects and acts on.

        Returns:
            None
        """
        try:
            while self._running:
                await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)
                if not self._ws or self._ws.closed:
                    continue
                now = asyncio.get_running_loop().time()
                if self._last_pong_at and now - self._last_pong_at > HEARTBEAT_INTERVAL_SECONDS * 2.5:
                    logger.warning(
                        "[%s] Heartbeat acknowledgement missing for %.0fs; reconnecting",
                        self.name,
                        now - self._last_pong_at,
                    )
                    await self._ws.close()
                    continue
                try:
                    await self._send_json(
                        {
                            "cmd": APP_CMD_PING,
                            "headers": {"req_id": self._new_req_id("ping")},
                            "body": {},
                        }
                    )
                except Exception as exc:
                    logger.debug("[%s] Heartbeat send failed: %s", self.name, exc)
        except asyncio.CancelledError:
            pass

    async def _dispatch_payload(self, payload: Dict[str, Any]) -> None:
        """Route one inbound WebSocket payload.

        The resolution order is deliberate. A frame whose ``req_id`` matches an
        outstanding request resolves it, but only when its command is not in
        ``NON_RESPONSE_COMMANDS``, so a callback can never be mistaken for the
        answer to an earlier request. Callbacks are then handed to the message
        pipeline, and pings and lifecycle events are dropped.

        Args:
            payload: A parsed JSON frame.

        Returns:
            None
        """
        req_id = self._payload_req_id(payload)
        cmd = str(payload.get("cmd") or "")

        if req_id and req_id in self._pending_responses and cmd not in NON_RESPONSE_COMMANDS:
            future = self._pending_responses.get(req_id)
            if future and not future.done():
                future.set_result(payload)
            return

        if cmd in CALLBACK_COMMANDS:
            self._spawn_task(self._on_message(payload), name="wecom-inbound")
            return
        if cmd in {APP_CMD_PING, APP_CMD_EVENT_CALLBACK}:
            return
        if not cmd and req_id.startswith("ping-"):
            self._last_pong_at = asyncio.get_running_loop().time()
            return

        logger.debug("[%s] Ignoring websocket payload: %s", self.name, cmd or payload)

    def _fail_pending_responses(self, exc: Exception) -> None:
        """Fail every outstanding request future.

        Called when the link drops so that callers awaiting a request receive
        an exception instead of hanging for the full request timeout. The map
        is iterated over a copy because it is emptied while looping.

        Args:
            exc: The exception to set on each pending future.

        Returns:
            None
        """
        for req_id, future in list(self._pending_responses.items()):
            if not future.done():
                future.set_exception(exc)
            self._pending_responses.pop(req_id, None)

    async def _send_json(self, payload: Dict[str, Any]) -> None:
        """Transmit a single raw JSON frame on the live WebSocket.

        Args:
            payload: The frame to transmit.

        Returns:
            None

        Raises:
            RuntimeError: The WebSocket is absent or closed.
        """
        if not self._ws or self._ws.closed:
            raise RuntimeError("WeCom websocket is not connected")
        await self._ws.send_json(payload)

    async def _send_request(self, cmd: str, body: Dict[str, Any], timeout: float = REQUEST_TIMEOUT_SECONDS) -> Dict[str, Any]:
        """Send a request frame and await the correlated response.

        A fresh ``req_id`` is generated and registered in
        ``_pending_responses`` before the frame leaves, then removed in a
        ``finally`` clause, so a timeout can never leave a stale future behind
        for a later frame to resolve.

        Args:
            cmd: The application command name.
            body: The frame body.
            timeout: Per-request timeout in seconds.

        Returns:
            Dict[str, Any]: The correlated response payload.

        Raises:
            RuntimeError: The WebSocket is absent or closed.
            asyncio.TimeoutError: No correlated response arrived in time.
        """
        if not self._ws or self._ws.closed:
            raise RuntimeError("WeCom websocket is not connected")

        req_id = self._new_req_id(cmd)
        future = asyncio.get_running_loop().create_future()
        self._pending_responses[req_id] = future
        try:
            await self._send_json({"cmd": cmd, "headers": {"req_id": req_id}, "body": body})
            response = await asyncio.wait_for(future, timeout=timeout)
            return response
        finally:
            self._pending_responses.pop(req_id, None)

    async def _send_reply_request(
        self,
        reply_req_id: str,
        body: Dict[str, Any],
        cmd: str = APP_CMD_RESPONSE,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> Dict[str, Any]:
        """Send a reply frame correlated to an inbound callback ``req_id``.

        A reply reuses the ``req_id`` of the callback it answers rather than a
        freshly generated one. This is the only way to post into a group chat,
        because AI Bots cannot initiate ``APP_CMD_SEND`` in a group.

        Args:
            reply_req_id: The inbound request id the reply is bound to.
            body: The frame body.
            cmd: The reply command, ``APP_CMD_RESPONSE`` by default.
            timeout: Per-request timeout in seconds.

        Returns:
            Dict[str, Any]: The correlated response payload.

        Raises:
            ValueError: ``reply_req_id`` is empty.
            RuntimeError: The WebSocket is absent or closed.
            asyncio.TimeoutError: No correlated response arrived in time.
        """
        if not self._ws or self._ws.closed:
            raise RuntimeError("WeCom websocket is not connected")

        normalized_req_id = str(reply_req_id or "").strip()
        if not normalized_req_id:
            raise ValueError("reply_req_id is required")

        future = asyncio.get_running_loop().create_future()
        self._pending_responses[normalized_req_id] = future
        try:
            await self._send_json({"cmd": cmd, "headers": {"req_id": normalized_req_id}, "body": body})
            response = await asyncio.wait_for(future, timeout=timeout)
            return response
        finally:
            self._pending_responses.pop(normalized_req_id, None)

    @staticmethod
    def _new_req_id(prefix: str) -> str:
        """Build a unique request id for a new outbound frame.

        Uuid4 keeps ids unique per process without any coordination, while the
        human-readable prefix makes an in-flight frame identifiable in logs
        without dumping its whole payload.

        Args:
            prefix: A short label naming the operation.

        Returns:
            str: ``"{prefix}-{uuid4 hex}"``.
        """
        return f"{prefix}-{uuid.uuid4().hex}"

    @staticmethod
    def _payload_req_id(payload: Dict[str, Any]) -> str:
        """Read the ``req_id`` out of a frame's headers.

        Missing headers and non-dict headers are treated as "no id" rather than
        an error, since frames such as pings omit them altogether.

        Args:
            payload: A parsed JSON frame.

        Returns:
            str: The request id, or an empty string when the headers are
            missing or do not carry one.
        """
        headers = payload.get("headers")
        if isinstance(headers, dict):
            return str(headers.get("req_id") or "")
        return ""

    @staticmethod
    def _parse_json(raw: Any) -> Optional[Dict[str, Any]]:
        """Parse one inbound frame body as JSON.

        Never raises. A malformed frame, or a frame whose top level is not an
        object, is logged at debug level and dropped so a single bad frame
        cannot take the connection down.

        Args:
            raw: The raw frame text.

        Returns:
            Optional[Dict[str, Any]]: The parsed object, or ``None`` when the
            frame is malformed or not a top-level object.
        """
        try:
            payload = json.loads(raw)
        except Exception:
            logger.debug("Failed to parse WeCom payload: %r", raw)
            return None
        return payload if isinstance(payload, dict) else None
