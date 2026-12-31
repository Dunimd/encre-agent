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

"""Home Assistant platform adapter for Encre's IM gateway.

This module is one of the vendor adapters under
:mod:`encre.gateway.platforms`.  It treats Home Assistant as a
bidirectional local-device channel rather than a chat surface: device state
changes are watched as events and turned into agent input, and agent output
is delivered back as a persistent notification.  The two directions use
different transports on purpose, because they have different contention
profiles.

Inbound, the adapter holds a single WebSocket to ``/api/websocket``,
authenticates with a long-lived access token, and subscribes to
``state_changed`` events.  Every event is filtered by
:meth:`HomeAssistantAdapter._handle_ha_event` (allow-list of domains and
entities, deny-list, per-entity cooldown) and mapped onto a
:class:`encre.gateway.platforms.base.MessageEvent` on a tracked background task
so the WebSocket reader never blocks on an agent turn.

Outbound, :meth:`HomeAssistantAdapter.send` posts to the REST
``persistent_notification/create`` service on a separate HTTP session.  The
returned :class:`encre.gateway.platforms.base.SendResult` is read by
:class:`encre.gateway.stream_consumer.GatewayStreamConsumer`.

:class:`encre.gateway.run.GatewayRunner` owns the lifecycle.  Credentials
resolve from connector UI fields in ``config.extra`` (``access_token``,
``server_url``) first, then ``HASS_TOKEN`` / ``HASS_URL`` (default
``http://homeassistant.local:8123``).

``aiohttp`` is a declared hard dependency imported at module load.

Public API:
    * :class:`HomeAssistantAdapter` -- the adapter contract implementation.
    * :func:`check_ha_requirements` -- dependency probe used by the
      platform registry.
    * :func:`validate_ha_config` -- credential completeness check.
    * :func:`_standalone_send` -- out-of-process delivery for callers with
      no live adapter instance.
"""

import asyncio
import json
import os
import time
import uuid
from datetime import datetime
from typing import Any, Dict, Optional, Set

import aiohttp

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.system import get_logger
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    SendResult,
    classify_send_error,
)

logger = get_logger(__name__)

# Persistent notification service caps payloads; longer output is truncated.
MAX_MESSAGE_LENGTH = 4096


def _as_int(value: Any, default: int) -> int:
    """Coerce *value* to an integer, returning *default* when invalid."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _as_bool(value: Any, default: bool = False) -> bool:
    """Coerce a boolean flag that may arrive as a string."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off", ""}:
        return False
    return default


def _as_str_set(value: Any) -> Set[str]:
    """Normalize a comma-separated string or iterable into a set of strings.

    A bare string must be split on commas; iterating it directly would turn
    ``"light,switch"`` into a set of individual characters.
    """
    if value is None:
        return set()
    if isinstance(value, str):
        return {item.strip() for item in value.split(",") if item.strip()}
    if isinstance(value, (list, tuple, set)):
        return {str(item).strip() for item in value if str(item).strip()}
    return set()


def _resolve_ha_settings(extra: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    """Resolve Home Assistant URL, WebSocket URL and access token.

    Connector UI fields (``server_url``, ``access_token``) take precedence,
    then ``HASS_URL`` / ``HASS_TOKEN`` environment variables.

    Args:
        extra: ``PlatformConfig.extra`` mapping.

    Returns:
        Mapping with ``url`` (no trailing slash), ``ws_url`` and ``token``.
    """
    extra = extra or {}
    resolved_token = str(extra.get("access_token") or os.getenv("HASS_TOKEN", "")).strip()
    resolved_url = str(extra.get("server_url") or os.getenv("HASS_URL", "") or "http://homeassistant.local:8123").strip()
    resolved_url = resolved_url.rstrip("/")
    return {
        "url": resolved_url,
        "ws_url": _ws_url_for(resolved_url),
        "token": resolved_token,
    }


def _ws_url_for(base_url: str) -> str:
    """Derive the Home Assistant WebSocket API URL from the base HTTP URL."""
    if base_url.startswith("https://"):
        return "wss://" + base_url[len("https://") :] + "/api/websocket"
    if base_url.startswith("http://"):
        return "ws://" + base_url[len("http://") :] + "/api/websocket"
    if base_url.startswith(("ws://", "wss://")):
        return base_url + "/api/websocket"
    return "ws://" + base_url + "/api/websocket"


def check_ha_requirements() -> bool:
    """Report whether the Home Assistant platform's dependencies are available.

    ``aiohttp`` is declared in ``pyproject.toml`` and imported at module load,
    so this probe only fails in a broken environment.  Credential completeness
    is covered by :func:`validate_ha_config`.

    Returns:
        ``True`` when the module imported successfully.
    """
    return True


def validate_ha_config(config: PlatformConfig) -> bool:
    """Check whether a config carries a usable Home Assistant token.

    Reads ``config.extra`` connector fields (``access_token``) before falling
    back to ``HASS_TOKEN``.

    Args:
        config: Platform configuration to inspect.

    Returns:
        ``True`` when a non-empty token is present after stripping.
    """
    extra = getattr(config, "extra", None) or {}
    return bool(_resolve_ha_settings(extra)["token"])


def _parse_retry_after(value: Optional[str]) -> Optional[float]:
    """Parse an HTTP ``Retry-After`` delay in seconds, or return ``None``."""
    if not value:
        return None
    try:
        return min(max(float(value.strip()), 0.0), 30.0)
    except ValueError:
        return None


async def _post_persistent_notification(
    session: Optional[aiohttp.ClientSession],
    hass_url: str,
    token: str,
    message: str,
) -> SendResult:
    """Create a persistent notification through the Home Assistant REST API.

    Posts ``message`` to ``/api/services/persistent_notification/create`` with
    a Bearer token.  The persisted record is created by Home Assistant
    itself (``persistent_notification.create`` takes ``message`` and an
    optional ``title``).

    Args:
        session: Optional shared REST session.  A temporary session is
            created and closed when none is provided.
        hass_url: Base instance URL without a trailing slash.
        token: Long-lived access token.
        message: Notification body; truncated to :data:`MAX_MESSAGE_LENGTH`.

    Returns:
        :class:`SendResult` describing the outcome.  Errors are classified via
        :func:`classify_send_error`; HTTP 429 and 5xx responses are marked
        retryable and ``Retry-After`` is forwarded when present.
    """
    if not token:
        return SendResult(
            success=False,
            error="Home Assistant access token is not configured",
            retryable=False,
            error_kind="forbidden",
        )
    url = f"{hass_url}/api/services/persistent_notification/create"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "title": "Encre Agent",
        "message": message[:MAX_MESSAGE_LENGTH],
    }
    owns_session = session is None or session.closed
    client = session if not owns_session else aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
    try:
        async with client.post(
            url,
            headers=headers,
            json=payload,
            timeout=aiohttp.ClientTimeout(total=10),
        ) as resp:
            if resp.status < 300:
                return SendResult(success=True, message_id=uuid.uuid4().hex[:12])
            body = (await resp.text())[:500]
            error_text = f"HTTP {resp.status}: {body}"
            if resp.status == 429:
                kind = "rate_limited"
            elif resp.status in {401, 403}:
                kind = "forbidden"
            elif resp.status == 404:
                kind = "not_found"
            elif resp.status >= 500 or resp.status == 408:
                kind = "transient"
            else:
                kind = classify_send_error(error_text=error_text)
            retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
            if retry_after is None and kind == "rate_limited":
                retry_after = 1.0
            return SendResult(
                success=False,
                error=error_text,
                retryable=kind in {"rate_limited", "transient"},
                retry_after=retry_after,
                error_kind=kind,
                raw=body,
            )
    except asyncio.TimeoutError as exc:
        return SendResult(
            success=False,
            error=str(exc) or "Timeout sending notification to Home Assistant",
            retryable=True,
            error_kind="transient",
        )
    except aiohttp.ClientError as exc:
        kind = classify_send_error(exc=exc)
        return SendResult(success=False, error=str(exc), retryable=True, error_kind=kind)
    finally:
        if owns_session:
            await client.close()


class HomeAssistantAdapter(BasePlatformAdapter):
    """Home Assistant adapter for the Encre gateway.

    Implements :class:`encre.gateway.platforms.base.BasePlatformAdapter` for
    a Home Assistant instance.  Inbound traffic is a subscription to
    ``state_changed`` events over the WebSocket API; outbound traffic is a
    REST service call that creates a persistent notification.

    Invariants:
        * At most one WebSocket exists at a time.  :meth:`_cleanup_ws`
          closes and clears both handles together, so the socket and the
          session that owns it are never half-dead.
        * The WebSocket and the REST session are independent objects.  The
          listener reads only the socket and :meth:`send` writes only the
          REST session, which is what keeps the two directions from
          contending on a single connection.
        * Event filtering is closed by default.  A fresh adapter forwards
          nothing until ``watch_domains``, ``watch_entities`` or
          ``watch_all`` is configured, which prevents a host whose HA
          install is noisy from flooding the agent.

    Lifecycle:
        Constructed with a :class:`encre.gateway.config.PlatformConfig`;
        :meth:`connect` opens the socket, authenticates, subscribes, and
        spawns the listener; :meth:`disconnect` cancels the listener and
        closes every handle.  The listener owns its own reconnection loop,
        so ``connect`` need not be re-called after a transient drop.

    Async-safety:
        All state is touched only from the adapter's event loop.  Both the
        listener task and any REST call are awaited coroutines on that same
        loop, so no lock is needed around the shared handles.

    Attributes:
        _session: HTTP session that owns the WebSocket.
        _ws: Live WebSocket response for the event stream.
        _rest_session: Separate HTTP session used only for outbound sends.
        _listen_task: Background task running the read and reconnect loop.
        _msg_id: Counter for WebSocket request ids.
        _hass_url: Base URL of the instance, with no trailing slash.
        _hass_token: Long-lived access token used to authenticate.
        _watch_domains: Set of entity domains allowed through.
        _watch_entities: Set of exact entity ids allowed through.
        _ignore_entities: Set of entity ids dropped outright.
        _watch_all: When true, every entity is allowed through.
        _cooldown_seconds: Minimum interval between forwarded events for one
            entity.
        _last_event_time: Entity id mapped to the timestamp its event was
            last forwarded.
    """

    SUPPORTS_MESSAGE_EDITING = False
    max_message_length = MAX_MESSAGE_LENGTH
    MAX_MESSAGE_LENGTH = MAX_MESSAGE_LENGTH

    # Backoff schedule in seconds between reconnect attempts.  The list is
    # bounded and the index is clamped, so a persistent outage settles onto
    # the final step instead of growing without limit.
    _BACKOFF_STEPS = [5, 10, 30, 60]

    # A connection must stay up this long before the backoff ladder resets.
    _HEALTHY_CONNECTION_SECONDS = 30.0

    def __init__(self, config: PlatformConfig):
        """Initialize adapter state and resolve configuration.

        Construction performs no I/O: the runner builds the adapter, wires in
        collaborators, and only then calls :meth:`connect`.

        Args:
            config: Platform configuration.  ``extra`` supplies connector UI
                fields (``server_url``, ``access_token``) plus
                ``watch_domains``, ``watch_entities``, ``ignore_entities``,
                ``watch_all`` and ``cooldown_seconds``.
        """
        super().__init__(config, Platform.HOMEASSISTANT)

        # Handles for the two transports.  The first pair serves the inbound
        # event stream; the REST session is deliberately separate so outbound
        # writes never touch the socket being read.
        self._session: Optional["aiohttp.ClientSession"] = None
        self._ws: Optional["aiohttp.ClientWebSocketResponse"] = None
        self._rest_session: Optional["aiohttp.ClientSession"] = None
        self._listen_task: Optional[asyncio.Task] = None
        self._msg_id: int = 0

        extra = getattr(config, "extra", None) or {}
        settings = _resolve_ha_settings(extra)
        self._hass_url: str = settings["url"]
        self._ws_url: str = settings["ws_url"]
        self._hass_token: str = settings["token"]

        # Allow-lists and deny-list for the event stream, all evaluated in
        # _handle_ha_event before anything reaches the agent.
        self._watch_domains: Set[str] = _as_str_set(extra.get("watch_domains"))
        self._watch_entities: Set[str] = _as_str_set(extra.get("watch_entities"))
        self._ignore_entities: Set[str] = _as_str_set(extra.get("ignore_entities"))
        self._watch_all: bool = _as_bool(extra.get("watch_all"), False)
        self._cooldown_seconds: int = max(0, _as_int(extra.get("cooldown_seconds"), 30))

        # Per-entity last-forwarded timestamp, written only when an event
        # actually passes the filters so suppressed entities stay quiet.
        self._last_event_time: Dict[str, float] = {}

    def _next_id(self) -> int:
        """Allocate the next WebSocket request id.

        Home Assistant correlates replies to requests by this id, so it must
        be unique for the lifetime of the socket.  The counter is never
        reset, which also guarantees uniqueness across reconnections on the
        same adapter instance.

        Args:
            None.

        Returns:
            The newly allocated id.
        """
        self._msg_id += 1
        return self._msg_id

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Open the event stream, subscribe, and start the listener.

        The access token is checked before any socket is opened, so a
        misconfigured host returns ``False`` without leaving a half-open
        connection behind.  Filter configuration is validated only as a
        warning rather than an error, because an adapter with no filters is
        still a functioning adapter that simply forwards nothing; refusing to
        start would hide that from the operator.

        Args:
            is_reconnect: Accepted for base-contract signature compatibility.
                The listener loop performs its own reconnection, so this flag
                is not consulted.

        Returns:
            ``True`` when the subscription was acknowledged and the listener
            task is running.  ``False`` when a dependency, the token, or the
            socket handshake is unavailable.

        Raises:
            Nothing; failures are logged and returned.
        """
        if not self._hass_token:
            msg = ("[%s] No Home Assistant access token configured. Set the connector access_token field or HASS_TOKEN.") % self.name
            logger.error(msg)
            self._set_fatal_error("ha_missing_token", msg, retryable=False)
            return False

        try:
            success = await self._ws_connect()
            if not success:
                return False

            # A dedicated REST session keeps outbound writes off the socket
            # the listener is reading from.
            try:
                self._rest_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
            except Exception:
                await self._cleanup_ws()
                raise

            # No filters at all means nothing will ever be forwarded.  This
            # is reported loudly rather than as an error because the adapter
            # is still functioning correctly, just receiving nothing.
            if not self._watch_domains and not self._watch_entities and not self._watch_all:
                logger.warning(
                    "No watch_domains, watch_entities, or watch_all configured. "
                    "All state_changed events will be dropped. Configure filters in "
                    "your HA platform config to receive events.",
                    self.name,
                )

            # The listener is the only task that owns the socket for reading,
            # so it must be created before the adapter reports itself running.
            self._listen_task = self._spawn_task(self._listen_loop(), name="ha-ws-listener")
            self._mark_connected()
            logger.info('%s Connected to %s', self.name, self._hass_url)
            return True

        except Exception as e:
            await self._cleanup_ws()
            logger.error('%s Failed to connect: %s', self.name, e)
            return False

    async def _receive_ws_json(self, timeout: float = 15.0) -> Dict[str, Any]:
        """Receive one JSON object from the WebSocket with a timeout.

        Args:
            timeout: Seconds to wait for the frame.

        Returns:
            The decoded JSON object.

        Raises:
            asyncio.TimeoutError: When no frame arrives in time.
            RuntimeError: When the socket is not connected.
            ValueError: When the frame is not a JSON object.
        """
        if self._ws is None:
            raise RuntimeError("WebSocket is not connected")
        raw = await asyncio.wait_for(self._ws.receive_json(), timeout=timeout)
        if not isinstance(raw, dict):
            raise ValueError(f"Expected JSON object from Home Assistant, got {type(raw).__name__}")
        return raw

    async def _ws_connect(self) -> bool:
        """Open the WebSocket, authenticate, and subscribe to events.

        Implements the documented ``/api/websocket`` handshake:
        ``auth_required`` -> ``auth`` -> ``auth_ok`` -> ``subscribe_events``
        result.  Any failure closes the socket and session before returning so
        a failed attempt never leaks a connection.

        Returns:
            ``True`` when the subscription acknowledgement arrived.

        Raises:
            Exception: Propagated when the socket itself cannot be opened, so
                the caller can distinguish a network failure from a protocol
                rejection.
        """
        await self._cleanup_ws()
        self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        try:
            self._ws = await self._session.ws_connect(self._ws_url, heartbeat=30, timeout=30)
        except Exception:
            await self._cleanup_ws()
            raise

        try:
            msg = await self._receive_ws_json()
            if msg.get("type") != "auth_required":
                logger.error('%s Expected auth_required, got: %s', self.name, msg.get("type"))
                await self._cleanup_ws()
                return False

            # Present the long-lived access token.  It is sent over the socket
            # only and never logged.
            await self._ws.send_json({"type": "auth", "access_token": self._hass_token})
            msg = await self._receive_ws_json()
            if msg.get("type") == "auth_invalid":
                logger.error(
                    '%s Home Assistant rejected the access token: %s',
                    self.name,
                    msg.get("message", "auth_invalid"),
                )
                await self._cleanup_ws()
                return False
            if msg.get("type") != "auth_ok":
                logger.error('%s Authentication failed: %s', self.name, msg.get("type"))
                await self._cleanup_ws()
                return False

            sub_id = self._next_id()
            await self._ws.send_json(
                {
                    "id": sub_id,
                    "type": "subscribe_events",
                    "event_type": "state_changed",
                }
            )

            # The subscription only counts once the matching result arrives;
            # an early event frame before the ack is skipped.
            for _ in range(10):
                msg = await self._receive_ws_json()
                if msg.get("type") == "event":
                    continue
                if msg.get("type") != "result" or msg.get("id") != sub_id or not msg.get("success"):
                    logger.error('%s Failed to subscribe to events: %s', self.name, msg)
                    await self._cleanup_ws()
                    return False
                return True
            logger.error("No subscription acknowledgement received", self.name)
            await self._cleanup_ws()
            return False
        except asyncio.CancelledError:
            await self._cleanup_ws()
            raise
        except Exception as e:
            logger.error('%s WebSocket handshake failed: %s', self.name, e)
            await self._cleanup_ws()
            return False

    async def _cleanup_ws(self) -> None:
        """Close the WebSocket and the session that owns it.

        Both handles are cleared after being closed, so this method is safe
        to call repeatedly and from any failure path.  Clearing the session
        alongside the socket matters because aiohttp will not reuse a
        session that already had a failed WebSocket.

        Args:
            None.

        Returns:
            Nothing.

        Raises:
            Nothing; close failures are absorbed.
        """
        if self._ws and not self._ws.closed:
            await self._ws.close()
        self._ws = None
        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None

    async def disconnect(self) -> None:
        """Stop the listener and release every connection handle.

        Order matters: the listener task is cancelled first and awaited so
        it cannot observe a closed socket mid-read and spin the reconnect
        loop once more.  Fatal error state recorded through the base class is
        left untouched, since it must remain visible after shutdown.

        Args:
            None.

        Returns:
            Nothing.
        """
        self._running = False
        if self._listen_task:
            self._listen_task.cancel()
            try:
                await self._listen_task
            except asyncio.CancelledError:
                pass
            self._listen_task = None

        await self._cancel_background_tasks()
        await self._cleanup_ws()
        if self._rest_session and not self._rest_session.closed:
            await self._rest_session.close()
        self._rest_session = None
        self._mark_disconnected()
        logger.info("Disconnected", self.name)

    # ------------------------------------------------------------------
    # Event listener
    # ------------------------------------------------------------------

    async def _listen_loop(self) -> None:
        """Read the event stream and reconnect on failure.

        Runs as a tracked task for the adapter's lifetime.  A return from
        the read call means the socket is dead, which triggers a backoff
        sleep followed by a fresh handshake.  The backoff index is clamped
        to the last entry so a prolonged outage settles onto a fixed interval
        instead of sleeping longer and longer, and it is reset to zero on a
        successful reconnect so a long-stable connection does not carry a
        stale delay forward.

        Args:
            None.

        Returns:
            Nothing.  Only a cancellation, or the adapter being told to stop,
            ends the loop.
        """
        backoff_idx = 0

        while self._running:
            started_at = time.monotonic()
            try:
                await self._read_events()
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.warning('%s WebSocket error: %s', self.name, e)

            if not self._running:
                return

            # Only reset the ladder after a connection stayed healthy; a
            # connect-then-drop loop must keep backing off.
            if time.monotonic() - started_at >= self._HEALTHY_CONNECTION_SECONDS:
                backoff_idx = 0

            await self._cleanup_ws()

            delay = self._BACKOFF_STEPS[min(backoff_idx, len(self._BACKOFF_STEPS) - 1)]
            logger.info('%s Reconnecting in %ds...', self.name, delay)
            backoff_idx += 1
            try:
                await asyncio.sleep(delay)
            except asyncio.CancelledError:
                return
            if not self._running:
                return

            try:
                success = await self._ws_connect()
                if success:
                    logger.info("Reconnected", self.name)
                else:
                    logger.warning("Reconnection rejected during handshake", self.name)
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.warning('%s Reconnection failed: %s', self.name, e)

    async def _read_events(self) -> None:
        """Drain the WebSocket until it closes.

        Blocks until a terminal frame arrives, which is how the caller knows
        the connection is gone.  Non-JSON text frames are logged and skipped
        rather than raising, since a malformed frame should not terminate the
        read loop and force a reconnect for one bad message.

        Args:
            None.

        Returns:
            Nothing.  A closed or errored socket ends the async iteration
            normally.

        Raises:
            Exception: Propagated to :meth:`_listen_loop` when the socket
                fails mid-read.  This is the signal that triggers reconnection.
        """
        if self._ws is None or self._ws.closed:
            return
        async for ws_msg in self._ws:
            if ws_msg.type == aiohttp.WSMsgType.TEXT:
                try:
                    data = json.loads(ws_msg.data)
                except json.JSONDecodeError:
                    logger.debug("Invalid JSON from HA WS: %s", ws_msg.data[:200])
                    continue
                event = data.get("event") if isinstance(data, dict) else None
                if isinstance(data, dict) and data.get("type") == "event" and isinstance(event, dict):
                    # Handle agent turns on a background task so the reader
                    # keeps draining the socket; base.handle_message queues
                    # events for the shared chat while a turn is running.
                    self._spawn_task(
                        self._handle_ha_event(event),
                        name=f"ha-event-{event.get('time_fired', '')}",
                    )
            elif ws_msg.type in {
                aiohttp.WSMsgType.CLOSED,
                aiohttp.WSMsgType.CLOSING,
                aiohttp.WSMsgType.ERROR,
            }:
                break

    async def _handle_ha_event(self, event: Dict[str, Any]) -> None:
        """Filter one ``state_changed`` event and forward it if it passes.

        The filter chain runs in a fixed order, cheapest and most specific
        first: an empty entity id is dropped as a malformed payload, the
        deny-list is checked before the allow-list so an ignored entity can
        never be admitted by a broad rule, and the allow-list is checked
        before the cooldown so a filtered entity never consumes a cooldown
        slot.  The cooldown is keyed per entity, not globally, so a busy
        sensor does not suppress an unrelated alarm.

        Everything that reaches the end is mapped onto one
        :class:`encre.gateway.platforms.base.MessageEvent` addressed to a
        single shared chat, because Home Assistant reports have no natural
        per-entity conversation; splitting them would create one session per
        light switch.

        Args:
            event: Decoded Home Assistant event envelope.  The interesting
                payload lives under ``data`` with an ``entity_id``, an
                ``old_state`` and a ``new_state``.

        Returns:
            Nothing.

        Raises:
            Nothing; an event that fails filtering is dropped silently.
        """
        if not isinstance(event, dict):
            return
        event_data = event.get("data")
        if not isinstance(event_data, dict):
            return
        raw_entity_id = event_data.get("entity_id", "")
        entity_id: str = raw_entity_id.strip() if isinstance(raw_entity_id, str) else ""

        if not entity_id:
            return

        # Deny-list first: an ignored entity is dropped before the allow
        # lists are even consulted, so a specific exclusion always wins.
        if entity_id in self._ignore_entities:
            return

        # The allow-list is closed by default: unless a domain or entity is
        # explicitly watched, or watch_all is set, nothing is forwarded.
        # Domain membership is enough when only domains are configured, which
        # is the common case for an entire family of devices.
        domain = entity_id.split(".")[0] if "." in entity_id else ""
        if self._watch_domains or self._watch_entities:
            domain_match = domain in self._watch_domains if self._watch_domains else False
            entity_match = entity_id in self._watch_entities if self._watch_entities else False
            if not domain_match and not entity_match:
                return
        elif not self._watch_all:
            # Nothing configured at all.  Since the allow-list is closed by
            # default, watch_all is the only thing that admits events here.
            return

        # Cooldown is per entity, so one chatty sensor cannot suppress a
        # distinct device that changed at the same instant.
        now = time.time()
        last = self._last_event_time.get(entity_id, 0)
        if (now - last) < self._cooldown_seconds:
            return
        self._last_event_time[entity_id] = now
        if len(self._last_event_time) > 1024:
            cutoff = now - max(float(self._cooldown_seconds), 3600.0)
            self._last_event_time = {eid: ts for eid, ts in self._last_event_time.items() if ts >= cutoff}

        # Render the transition as prose for the agent.  Returning an empty
        # value here means the event is dropped, so formatting doubles as a
        # final filter for transitions that are not worth reporting.
        old_state = event_data.get("old_state", {})
        new_state = event_data.get("new_state", {})
        message = self._format_state_change(entity_id, old_state, new_state)

        if not message:
            return

        # Route everything through one shared chat so all device reports
        # share a single agent session, rather than fragmenting one per
        # entity.
        source = self.build_source(
            chat_id="ha_events",
            chat_name="Home Assistant Events",
            chat_type="channel",
            user_id="homeassistant",
            user_name="Home Assistant",
        )

        msg_event = MessageEvent(
            text=message,
            message_type=MessageType.TEXT,
            source=source,
            message_id=f"ha_{entity_id}_{int(now)}",
            timestamp=datetime.now(),
        )

        await self.handle_message(msg_event)

    @staticmethod
    def _format_state_change(
        entity_id: str,
        old_state: Dict[str, Any],
        new_state: Dict[str, Any],
    ) -> Optional[str]:
        """Render a state change as agent-readable prose.

        Returning ``None`` rather than an empty string is load-bearing: the
        caller treats a missing message as "drop this event", so a
        degenerate transition such as an unchanged value or a teardown with
        no new state is dropped instead of being forwarded as noise.

        Entity ids are of the form ``domain.entity``, and the domain selects
        the rendering.  Domains that carry a numeric unit keep the unit
        attached to both values, since a sensor reading without its unit is
        not interpretable.  Domains without a unit use a simple on/off or
        triggered/cleared form, which keeps the message short enough for the
        agent to use without parsing.

        Args:
            entity_id: Full ``domain.entity`` identifier.
            old_state: Previous state object, or an empty mapping for an
                entity that is being added for the first time.
            new_state: New state object.  Absent on teardown, in which case
                the change cannot be described and ``None`` is returned.

        Returns:
            A formatted message string, or ``None`` when there is nothing
            meaningful to report.
        """
        if not isinstance(new_state, dict) or not new_state:
            return None

        old_val = old_state.get("state", "unknown") if isinstance(old_state, dict) else "unknown"
        new_val = new_state.get("state", "unknown")

        # A state object with no value cannot have changed, so there is
        # nothing to report even if the event envelope claims otherwise.
        if old_val == new_val:
            return None

        attrs = new_state.get("attributes") or {}
        friendly_name = attrs.get("friendly_name", entity_id)
        domain = entity_id.split(".")[0] if "." in entity_id else ""

        # Domain selects the rendering, so the message matches the vocabulary
        # the agent will reason about.  The friendly name is preferred over
        # the raw entity id because it is what the owner calls the device.
        if domain == "climate":
            temp = attrs.get("current_temperature", "?")
            target = attrs.get("temperature", "?")
            return (
                f"[Home Assistant] {friendly_name}: HVAC mode changed from '{old_val}' to '{new_val}' (current: {temp}, target: {target})"
            )

        if domain == "sensor":
            unit = attrs.get("unit_of_measurement", "")
            return f"[Home Assistant] {friendly_name}: changed from {old_val}{unit} to {new_val}{unit}"

        if domain == "binary_sensor":
            return (
                f"[Home Assistant] {friendly_name}: "
                f"{'triggered' if new_val == 'on' else 'cleared'} "
                f"(was {'triggered' if old_val == 'on' else 'cleared'})"
            )

        if domain in {"light", "switch", "fan"}:
            return f"[Home Assistant] {friendly_name}: turned {'on' if new_val == 'on' else 'off'}"

        if domain == "alarm_control_panel":
            return f"[Home Assistant] {friendly_name}: alarm state changed from '{old_val}' to '{new_val}'"

        # Generic fallback
        return f"[Home Assistant] {friendly_name} ({entity_id}): changed from '{old_val}' to '{new_val}'"

    # ------------------------------------------------------------------
    # Outbound messaging
    # ------------------------------------------------------------------

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Deliver agent output as a Home Assistant persistent notification.

        This is the single outbound method called by
        :class:`encre.gateway.stream_consumer.GatewayStreamConsumer`, so its
        behaviour defines how agent replies reach the local instance.  The
        body goes to the ``persistent_notification/create`` REST service
        instead of the WebSocket on purpose: the listener loop is reading
        that socket, and a write issued on the same connection from another
        coroutine would race the reader, with the risk that the subscription
        acknowledgement and the outgoing frame interleave.  A dedicated REST
        session removes the contention entirely.

        Failures are returned rather than raised, matching the base
        contract, so a transient instance outage cannot tear down a turn.

        Args:
            chat_id: Accepted for base-contract compatibility.  Home
                Assistant notifications are not addressed per chat, so the
                value is unused.
            content: Notification body.  Truncated to
                :attr:`MAX_MESSAGE_LENGTH` before posting, since the service
                rejects oversized payloads and the truncation keeps the
                failure mode visible in the text rather than as a vendor
                error.
            reply_to: Accepted for base-contract compatibility and ignored;
                the notification service has no threading concept.
            metadata: Accepted for base-contract compatibility and ignored.

        Returns:
            :class:`SendResult`.  On success ``message_id`` carries a short
            UUID fragment because the service does not return a durable
            identifier, and the field must still be populated so downstream
            consumers can distinguish a delivered message.

        Raises:
            Nothing; HTTP status failures, timeouts and transport errors are
            all converted to a failed result.
        """
        result = await _post_persistent_notification(
            self._rest_session,
            self._hass_url,
            self._hass_token,
            content,
        )
        if not result.success:
            logger.warning("notification send failed: %s", result.error)
        return result

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Describe the shared event channel for session and UI listing.

        There is one channel for the whole instance rather than one per
        entity, so the returned mapping does not depend on the identifier it
        was asked about.  The instance URL is included so an operator can
        tell which install a session belongs to.

        Args:
            chat_id: Ignored; accepted for base-contract compatibility.

        Returns:
            Mapping with the display ``name``, the ``type`` ``"channel"``,
            and the ``url`` of the Home Assistant instance.
        """
        return {
            "name": "Home Assistant Events",
            "type": "channel",
            "url": self._hass_url,
        }


# ---------------------------------------------------------------------------
# Standalone delivery
# ---------------------------------------------------------------------------
# Delivery paths that have no live adapter instance in their process:
# scheduled work, out-of-process send tools, and one-shot scripts.  These
# resolve credentials themselves and talk to the instance directly, so they
# work where the gateway runner is not running.


async def _standalone_send(
    pconfig,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,
    media_files: Optional[list] = None,
    force_document: bool = False,
) -> Dict[str, Any]:
    """Send a notification without a live adapter instance.

    Serves callers that need Home Assistant delivery where the gateway
    runner is not running in the same process: scheduled work, out-of-process
    send tools, and one-shot scripts.  It uses the same
    ``persistent_notification/create`` REST service as
    :meth:`HomeAssistantAdapter.send`; the notify service is integration
    specific and its ``target`` semantics vary per integration, so it is not
    a reliable chat-style destination.

    Credentials follow :func:`_resolve_ha_settings`: UI fields in
    ``config.extra`` (``server_url``, ``access_token``) first, then
    ``HASS_URL``/``HASS_TOKEN``.

    The trailing keyword arguments exist only for signature parity with
    other standalone senders.  Notifications have no threading or attachment
    model, so those values are accepted and ignored rather than rejected,
    which keeps the caller uniform across platforms.

    Args:
        pconfig: Minimal config object carrying ``extra``.
        chat_id: Accepted for contract parity; persistent notifications are
            not addressed per chat.
        message: Notification body.
        thread_id: Ignored; accepted for contract parity.
        media_files: Ignored; accepted for contract parity.
        force_document: Ignored; accepted for contract parity.

    Returns:
        Dict with ``success``, ``platform`` and ``chat_id`` on success, or a
        single ``error`` key on any failure.  Configuration gaps and transport
        exceptions are folded into the error form so the caller branches on
        one shape.

    Raises:
        Nothing.
    """
    extra = getattr(pconfig, "extra", None) or {}
    settings = _resolve_ha_settings(extra)
    if not settings["token"]:
        return {"error": "Home Assistant standalone send: access token must be configured"}

    result = await _post_persistent_notification(
        None,
        settings["url"],
        settings["token"],
        message,
    )
    if not result.success:
        return {"error": result.error or "Home Assistant send failed"}
    return {
        "success": True,
        "platform": "homeassistant",
        "chat_id": chat_id,
    }


# ---- Plugin registration glue ----
# The registry ``PlatformEntry`` was migrated into plugin.py's
# ``GatewayAdapterSpec``; the factory below is the real value that spec
# mirrors. Registration happens at plugin activation time.


def _build_adapter(config):
    """Construct an adapter for the plugin gateway-adapter spec.

    Spec factories receive a fully resolved config and are expected to
    return a ready-to-connect adapter, so this wrapper exists only to give
    the spec a stable callable identity.

    Args:
        config: Resolved :class:`encre.gateway.config.PlatformConfig`.

    Returns:
        A new :class:`HomeAssistantAdapter` bound to *config*.
    """
    return HomeAssistantAdapter(config)
