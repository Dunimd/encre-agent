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
Plugin registration for the ea-connector-discord connector.

Defines the ``_DiscordConnectorPlugin`` class, which extends ``EncrePlugin`` to
declare the connector's manifest metadata (identity, dependencies, capabilities,
safety tier) and to register the Discord gateway adapter spec at activation time
via ``context.gateway_adapters.register``.

``create_plugin`` is the loader entry point: it returns a fully configured
plugin instance without exposing the internal ``_DiscordConnectorPlugin`` class.
"""

from encre.pluginapi import (
    ConnectorKind,
    EncrePlugin,
    GatewayAdapterSpec,
    Platform,
    PluginManifest,
    PluginSource,
    connector_entry,
)

from .adapter import (
    _build_adapter,
    check_discord_requirements,
)

#: Adapter spec bridged into the platform registry at activation time.
#: Carries ``plugin_name`` so the runner can attribute ownership and filter the
#: adapter during teardown; ``sync_plugin_adapters`` promotes it to a
#: first-class ``PlatformEntry``.
DISCORD_ADAPTER_SPEC = GatewayAdapterSpec(
    name="discord",
    label="Discord",
    platform=Platform.DISCORD,
    adapter_factory=_build_adapter,
    check_fn=check_discord_requirements,
    required_env=["DISCORD_BOT_TOKEN"],
    plugin_name="ea-connector-discord",
    ui={
        "name": "Discord",
        "desc": "Integrate Discord bots to manage server channel messages and interactions",
        "docs": "https://discord.com/developers/applications",
        "qr": False,
        "fields": [
            {"key": "token", "labelKey": "fieldBotToken", "type": "password", "placeholderKey": "placeholderBotToken"},
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the Discord connector plugin.

    This is the factory entry point the plugin loader calls to obtain a
    configured ``EncrePlugin`` instance. Wrapping the constructor in a factory
    keeps import-time side effects out of module load and gives the loader one
    stable entry point regardless of the internal class structure.

    Returns:
        A configured ``_DiscordConnectorPlugin`` instance ready for
        registration with the Encre Agent plugin system.
    """
    return _DiscordConnectorPlugin()


class _DiscordConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the Discord gateway connector.

    Inherits from ``EncrePlugin`` and supplies two pieces:

    * A class-level ``manifest`` (``PluginManifest``) describing the plugin's
      identity, capabilities, dependency graph and safety classification,
      including the ``provides_connectors`` declaration and the
      ``connectors:register`` permission the S8 surface gates on.
    * An ``on_activate`` hook that registers :data:`DISCORD_ADAPTER_SPEC` so
      the gateway runner bridges it into the platform registry as a live
      ``PlatformEntry``.
    """

    manifest = PluginManifest(
        name="ea-connector-discord",
        display_name="Discord",
        icon="gamepad-2",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Discord.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "discord")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"process_spawn": ["ffmpeg"], "network": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the adapter spec through the S8 gateway-adapter surface.

        Populates the host accumulator that the gateway runner's
        ``sync_plugin_adapters`` reads, which bridges the spec into the platform
        registry as a first-class ``PlatformEntry`` (``source="plugin"``).

        Args:
            context: The ``PluginContext`` handed over by the registry.
        """
        context.gateway_adapters.register(DISCORD_ADAPTER_SPEC)
