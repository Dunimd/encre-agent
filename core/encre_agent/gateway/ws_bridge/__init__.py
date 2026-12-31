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

__doc__ = """WebSocket bridge that runs platform adapters in a separate process.

This subpackage is the process-boundary half of :mod:`encre.gateway`.
Built-in adapters (:mod:`encre_agent.gateway.platforms`) live in-process and talk to
:class:`encre_agent.gateway.run.GatewayRunner` directly, so they never touch this
package.  It exists only to extend the gateway beyond the local process: a
deployment places an adapter in a plugin host, a sandboxed container, or a
different machine, dials in over WebSocket, and the gateway treats the remote
side exactly like a local adapter.

Topology::

    remote adapter (plugin) <--WebSocket--> WsBridgeServer <--in-process--> GatewayRunner
              |                                      |
      GatewayClient (SDK)             RemotePlatformAdapter (server-side proxy)

Inbound direction: the remote adapter sends an agent turn request over the
socket, the bridge resolves a session in the runner, and the runner streams the
reply back as gateway wire messages.  Outbound direction: the bridge wraps each
live socket in a
:class:`~encre_agent.gateway.ws_bridge.remote_adapter.RemotePlatformAdapter` so
:class:`encre_agent.gateway.stream_consumer.GatewayStreamConsumer` can deliver an
agent reply to the remote side through the same ``send()`` contract used for
local adapters.

Modules:

* :mod:`encre_agent.gateway.ws_bridge.protocol` -- the bridge's own message
  vocabulary: :class:`~encre_agent.gateway.ws_bridge.protocol.GatewayOp` opcodes and
  the :class:`~encre_agent.gateway.ws_bridge.protocol.GatewayMessage` envelope.  This
  is distinct from :mod:`encre_agent.server.protocol`, which defines the desktop
  client protocol; the two are unrelated wire formats that happen to share a
  "protocol" name.
* :mod:`encre_agent.gateway.ws_bridge.server` --
  :class:`~encre_agent.gateway.ws_bridge.server.WsBridgeServer`, the agent side.  It
  owns the listening socket, the HELLO handshake, the connection cap, heartbeat
  acknowledgements, and request dispatch into the runner.
* :mod:`encre_agent.gateway.ws_bridge.client` --
  :class:`~encre_agent.gateway.ws_bridge.client.GatewayClient`, the adapter-side
  dialer with reconnect/backoff, heartbeats, and request/response correlation.
* :mod:`encre_agent.gateway.ws_bridge.remote_adapter` --
  :class:`~encre_agent.gateway.ws_bridge.remote_adapter.RemotePlatformAdapter`, the
  server-side proxy presenting one socket as a local
  :class:`encre_agent.gateway.platforms.base.BasePlatformAdapter`.

The wire format is defined exactly once in
:mod:`encre_agent.gateway.ws_bridge.protocol` and imported by both ends, so client
and server cannot drift apart.

Public API: :class:`GatewayMessage`, :class:`GatewayOp`,
:class:`WsBridgeServer`.  :class:`~encre_agent.gateway.ws_bridge.client.GatewayClient`
and :class:`~encre_agent.gateway.ws_bridge.remote_adapter.RemotePlatformAdapter` are
exported by their own modules; they are consumed by plugin hosts (adapter side)
and by the bridge server (proxy side) respectively, not by the package root.
"""

from encre_agent.gateway.ws_bridge.protocol import GatewayMessage, GatewayOp
from encre_agent.gateway.ws_bridge.server import WsBridgeServer

__all__ = [
    "GatewayMessage",
    "GatewayOp",
    "WsBridgeServer",
]
