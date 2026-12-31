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

__doc__ = """Server-side proxy for a platform adapter running in another process.

This module defines :class:`RemotePlatformAdapter`, the object the WS
bridge server creates for every adapter that connects over the bridge.
The adapter's real implementation lives on the remote side of the
socket; this class is what the rest of the gateway sees, so
:class:`encre_agent.gateway.run.GatewayRunner` and the stream consumer can
drive a remote adapter exactly like an in-process one.

Two directions of traffic cross the bridge:

* Inbound: the remote side sends ``SUBMIT`` / ``SUBMIT_STREAM`` frames
  over the socket.  The bridge server converts each into a
  :class:`~encre_agent.gateway.platforms.base.MessageEvent` and dispatches it
  through :meth:`BasePlatformAdapter.handle_message`.
* Outbound: :meth:`RemotePlatformAdapter.send` serializes a
  ``TEXT_DELTA`` frame and writes it back over the same WebSocket, so
  the remote side can hand the assembled reply to its IM platform.

The socket is asynchronous, so this adapter advertises async delivery
support and the runner never has to block a thread waiting on it.
"""

import json
from typing import Any

from encre_agent.gateway.config import Platform, PlatformConfig
from encre_agent.gateway.platforms.base import BasePlatformAdapter, SendResult
from encre_agent.gateway.ws_bridge.protocol import GatewayMessage
from encre.logging_config import get_logger

logger = get_logger("encre_agent.gateway.ws_bridge.remote_adapter")


class RemotePlatformAdapter(BasePlatformAdapter):
    """Proxy that presents one remote WebSocket connection as a local adapter.

    Wraps a socket that the bridge server accepted from a remote adapter.
    Frames arriving from the remote side (``SUBMIT`` / ``SUBMIT_STREAM``)
    are converted into :class:`~encre_agent.gateway.platforms.base.MessageEvent`
    dispatches on this object, while :meth:`send` turns agent replies into
    ``TEXT_DELTA`` frames written back over the same socket.  The gateway
    therefore never needs to know whether an adapter is local or remote.

    Lifecycle: :class:`encre_agent.gateway.ws_bridge.server.WsBridgeServer`
    constructs one of these per accepted socket (already open) and calls
    :meth:`connect` immediately, which is a no-op beyond setting the
    running flag because the transport is owned by the bridge server.
    :meth:`disconnect` runs when the socket closes or the bridge shuts
    down.

    Invariants:

    * This object never opens or re-establishes its own transport; the
      socket is supplied and owned by the bridge server, and reconnect
      responsibility belongs to
      :class:`encre_agent.gateway.ws_bridge.client.GatewayClient` on the remote
      side.
    * :attr:`name` is the remote adapter's declared name rather than a
      config-derived id, so gateway-side session keys (``<adapter>:
      <chat_id>``) stay stable across reconnects of the same adapter.
    * :attr:`_seq` only ever increases within one instance, keeping the
      server->remote frame sequence monotonic per connection.

    Attributes:
        _ws: The live WebSocket to the remote adapter, or ``None`` once
            :meth:`disconnect` has run.
        _remote_name: The adapter name declared in the HELLO handshake.
        _seq: Monotonic counter for the ``seq`` field of frames written
            by :meth:`send`.
    """

    # The socket is asynchronous, so replies can be delivered without
    # blocking a worker thread on a synchronous transport.
    supports_async_delivery: bool = True

    def __init__(
        self,
        config: PlatformConfig,
        platform: Platform,
        ws: Any,
        remote_name: str,
    ) -> None:
        """Build the proxy for one connected remote adapter.

        Args:
            config: The platform configuration section for this adapter,
                handed to the base class for shared settings such as
                reply-delay and typing indicators.
            platform: The platform enum this adapter serves.  A remote
                adapter reuses an existing platform so session keys and
                routing match in-process adapters.
            ws: The connected WebSocket object for this adapter.  It is
                borrowed rather than owned: closing it is the bridge
                server's job, though :meth:`disconnect` also closes it.
            remote_name: The adapter name the remote side declared in
                its HELLO frame.

        Raises:
            Nothing.
        """
        super().__init__(config=config, platform=platform)
        self._ws = ws
        self._remote_name = remote_name
        self._seq = 0

    @property
    def name(self) -> str:  # type: ignore[override]
        """Return the identifier the remote adapter declared for itself.

        The base class derives its name from configuration, but a remote
        adapter has no local config identity, so this returns the name
        the remote side sent during the HELLO handshake.  This is what
        keeps gateway-side session keys stable across remote reconnects.

        Returns:
            The adapter name as declared by the remote adapter.
        """
        return self._remote_name

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Mark the adapter running; the WS link is already established.

        The socket is owned by the bridge server, so "connecting" only
        flips the running flag instead of opening a new transport.
        Returning ``True`` unconditionally is correct because the bridge
        server only constructs this object for a socket that already
        completed its handshake.

        Args:
            is_reconnect: Whether this is a reconnect attempt.  Unused,
                since reconnecting is handled by
                :class:`encre_agent.gateway.ws_bridge.client.GatewayClient`
                on the other side.

        Returns:
            ``True`` to signal the gateway that the adapter is usable.
        """
        self._running = True
        return True

    async def disconnect(self) -> None:
        """Mark the adapter stopped and close the underlying socket.

        Args:
            None.

        Returns:
            ``None``.

        Raises:
            Nothing; socket close errors are swallowed so a connection
            that already died on the remote side can still be torn down
            cleanly.

        Note:
            :attr:`_ws` is set to ``None`` afterwards so a late
            :meth:`send` returns a retryable failure instead of writing
            to a closed transport.
        """
        self._running = False
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SendResult:
        """Send reply content back to the remote adapter over the socket.

        Serializes a ``TEXT_DELTA`` frame keyed to ``chat_id`` (used as
        the wire session id) and writes it to the socket.  The remote
        side collects those deltas and delivers the assembled text to
        its IM platform.

        Args:
            chat_id: The conversation/session id; mapped to the wire
                session id so the remote adapter can route the reply to
                the right chat.
            content: The text to deliver.
            reply_to: Optional id of the message being replied to.  Not
                encoded into the current frame shape; kept in the
                signature for interface parity with local adapters.
            metadata: Optional delivery metadata.  Not encoded into the
                current frame shape for the same reason.

        Returns:
            A :class:`SendResult` indicating success, or a failure with
            ``retryable=True`` when the socket write raised, so the
            gateway can decide whether to retry.

        Raises:
            Nothing; transport errors are converted into a
            :class:`SendResult` rather than propagated, because the
            stream consumer expects a structured answer.
        """
        if not self._ws:
            return SendResult(success=False, error="WS disconnected")
        try:
            self._seq += 1
            msg = GatewayMessage.text_delta(content, session_id=chat_id)
            msg.seq = self._seq
            await self._ws.send(json.dumps(msg.to_dict()))
            return SendResult(success=True)
        except Exception as e:
            logger.error("%s send error: %s", self._remote_name, e)
            return SendResult(success=False, error=str(e), retryable=True)

    async def get_chat_info(self, chat_id: str) -> dict[str, Any]:
        """Return minimal chat-info metadata for a remote conversation.

        Remote adapters expose no richer chat details because they hold
        no IM-side state, so this returns only the identifiers the
        gateway needs to label the conversation in the UI and in session
        keys.

        Args:
            chat_id: The conversation/session id being described.

        Returns:
            A dict with the chat id, a fixed ``"remote"`` type so the UI
            can distinguish remote conversations, and the adapter name.
        """
        return {"id": chat_id, "type": "remote", "adapter": self._remote_name}
