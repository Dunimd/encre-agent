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

__doc__ = """Encre gateway package: the IM-platform bridge layer.

This is the Python layer that binds third-party messaging vendors to the
Encre agent runtime. Each vendor has an adapter under
:mod:`encre_agent.gateway.platforms` that normalises inbound events into
:class:`encre_agent.gateway.platforms.base.MessageEvent` and exposes a
:meth:`BasePlatformAdapter.send` method for outbound delivery. Inbound events
are funnelled by :class:`encre_agent.gateway.run.GatewayRunner`, which authorises
the sender, resolves a durable session key, invokes the Rust agent core, and
pushes result deltas back through
:class:`encre_agent.gateway.stream_consumer.GatewayStreamConsumer`.

Two execution topologies are supported:

* In-process -- the adapter lives in this process next to the runner. This is
  the default and the fast path, because a platform message and the agent call
  never cross a process boundary.
* Remote -- adapters run in a separate host and speak the
  :mod:`encre_agent.gateway.ws_bridge` protocol over WebSocket.
  :class:`GatewayMessage` and :class:`GatewayOp` are the wire frames for that
  protocol; they are re-exported here so callers only import the package root.

Data flow (inbound): adapter event -> runner -> authorizer/session resolver ->
Encre Agent Core -> stream consumer -> adapter ``send()``. Desktop UI clients
bypass this package entirely and reach the same Encre Agent Core through
:mod:`encre.server` and :mod:`encre.protocol`.

This module is intentionally a shallow re-export surface. It imports nothing
heavy at package-import time beyond the registry, the base adapter, the runner
entry point, and the bridge wire types, so that ``import encre.gateway`` is
cheap and side-effect free (no adapters are instantiated, no sockets are
opened).

Public API:
    * :class:`GatewayRunner` -- unified lifecycle manager for adapters.
    * :class:`PlatformRegistry` / :func:`platform_registry` -- adapter registry.
    * :class:`BasePlatformAdapter` -- abstract base for all adapters.
    * :class:`GatewayMessage` / :class:`GatewayOp` -- WS bridge wire protocol.
    * :class:`GatewayConfig` / :class:`Platform` / :class:`PlatformConfig` -- typed config.
    * :class:`MessageEvent` / :class:`SendResult` / :class:`PlatformEntry`.
"""

from encre.contracts.host_extensions import (
    register_host_namespaces,
    register_host_sources,
)
from encre.plugins.sdk_guard import register_internal_packages

# Product-owned backing modules for the optional plugin facades.  The base
# contracts own the registry and plugin SDK reads it lazily, so the product
# layer never imports ``encre.pluginapi``.
register_host_namespaces(("encre_agent",))
register_internal_packages(("encre_agent",))
register_host_sources(
    "gateway",
    (
        "encre.config",
        "encre_agent.gateway.config",
        "encre_agent.gateway.platforms.base",
        "encre_agent.gateway.platforms.helpers",
        "encre_agent.gateway.platforms._http_client_limits",
        "encre_agent.gateway.platform_registry",
        "encre_agent.gateway.status",
        "encre_agent.gateway.session",
        "encre_agent.gateway.pairing",
        "encre_agent.gateway.slash_access",
        "encre_agent.gateway.channel_directory",
        "encre_agent.gateway.delivery",
        "encre_agent.gateway.sticker_cache",
        "encre_agent.gateway.whatsapp_identity",
        "encre_agent.host_tools.slash_confirm",
        "encre_agent.host_tools.approval",
        "encre_agent.host_tools.microsoft_graph_auth",
        "encre_agent.host_tools.microsoft_graph_client",
    ),
)
register_host_sources(
    "system",
    (
        "encre_agent.paths",
        "encre_agent.secure_io",
        "encre_agent.crypto",
        "encre_agent.secret_prompt",
        "encre_agent.setup",
        "encre_agent.provider_catalog",
        "encre_agent.commands",
        "encre_agent.slack_cli",
    ),
)
register_host_sources(
    "runtime",
    (
        "encre_agent.host_tools.lazy_deps",
        "encre_agent.host_tools.env_passthrough",
    ),
)

from encre_agent.gateway.config import GatewayConfig, Platform, PlatformConfig  # noqa: E402
from encre_agent.gateway.platform_registry import PlatformEntry, PlatformRegistry, platform_registry  # noqa: E402
from encre_agent.gateway.platforms.base import BasePlatformAdapter, MessageEvent, SendResult  # noqa: E402
from encre_agent.gateway.run import GatewayRunner  # noqa: E402
from encre_agent.gateway.ws_bridge.protocol import GatewayMessage, GatewayOp  # noqa: E402

__all__ = [
    "BasePlatformAdapter",
    "GatewayConfig",
    "GatewayMessage",
    "GatewayOp",
    "GatewayRunner",
    "MessageEvent",
    "Platform",
    "PlatformConfig",
    "PlatformEntry",
    "PlatformRegistry",
    "SendResult",
    "platform_registry",
]
