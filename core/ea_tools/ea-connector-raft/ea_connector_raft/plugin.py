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

"""Plugin registration for the ea-connector-raft connector.

This module defines the ``_RaftConnectorPlugin`` class, which extends
``EncrePlugin`` to declare its manifest metadata and register the Raft
adapter spec through the S8 gateway-adapter surface
(``context.gateway_adapters.register``) at activation time.

The ``create_plugin`` factory is the entry point called by the plugin
loader. It returns a fully configured plugin instance without requiring
the caller to know about the internal ``_RaftConnectorPlugin`` class.
"""

from __future__ import annotations

from encre.pluginapi import (
    ConnectorKind,
    EncrePlugin,
    GatewayAdapterSpec,
    Platform,
    PluginManifest,
    PluginSource,
    connector_entry,
)

from .adapter import _build_adapter, check_raft_requirements

#: Adapter spec bridged into the platform registry at activation.  Carries
#: ``plugin_name`` for ownership display and teardown filtering; the runner's
#: ``sync_plugin_adapters`` turns it into a first-class ``PlatformEntry``.
#: Raft is an external agent configured through ``RAFT_PROFILE`` and
#: ``platforms.raft.extra`` (host, port, path, expected_agent, bridge_token).
RAFT_ADAPTER_SPEC = GatewayAdapterSpec(
    name="raft",
    label="Raft",
    platform=Platform.RAFT,
    adapter_factory=_build_adapter,
    check_fn=check_raft_requirements,
    required_env=["RAFT_PROFILE"],
    install_hint="Install the Raft CLI and run `raft agent login` to create a profile.",
    emoji="🛶",
    plugin_name="ea-connector-raft",
    ui={
        "name": "Raft",
        "desc": "Connect Encre Agent to Raft as an external agent through the local wake-channel bridge",
        "docs": "https://docs.raft.build/developers/sdk/external-agents/",
        "qr": False,
        "fields": [
            {
                "key": "profile",
                "labelKey": "fieldProfile",
                "type": "text",
                "placeholderKey": "placeholderProfile",
            },
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the Raft connector plugin.

    The plugin loader calls this factory to obtain a configured
    ``EncrePlugin`` instance. Wrapping the class in a factory isolates
    the constructor from import-time side effects and gives the loader
    a single, stable entry point regardless of how the internal class
    is structured.

    Returns:
        A configured ``_RaftConnectorPlugin`` instance ready for
        registration with the Encre Agent plugin system.
    """
    return _RaftConnectorPlugin()


class _RaftConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the Raft gateway connector.

    This class is the implementation counterpart to ``create_plugin``.
    It inherits from ``EncrePlugin`` and supplies:

    * A ``manifest`` (class-level ``PluginManifest``) that describes the
      plugin's identity, capabilities, dependency graph, and safety
      classification, including the ``provides_connectors`` declaration and
      the ``connectors:register`` permission the S8 surface gates on.
    * An ``on_activate`` hook that registers :data:`RAFT_ADAPTER_SPEC`
      so the gateway runner bridges it into the platform registry.
    """

    manifest = PluginManifest(
        name="ea-connector-raft",
        display_name="Raft",
        icon="network",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Raft.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "raft")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"process_spawn": ["raft"], "network_listen": ["*"], "network": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the adapter spec through the S8 gateway-adapter surface.

        The gateway runner's ``sync_plugin_adapters`` reads the host
        accumulator this populates and bridges the spec into the platform
        registry as a first-class ``PlatformEntry`` (``source="plugin"``).

        Args:
            context: The ``PluginContext`` handed over by the registry.
        """
        context.gateway_adapters.register(RAFT_ADAPTER_SPEC)
