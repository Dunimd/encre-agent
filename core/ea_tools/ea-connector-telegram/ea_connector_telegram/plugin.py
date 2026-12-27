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

"""Plugin registration for the ea-connector-telegram connector.

This module wires the Telegram platform adapter into Encre's plugin system.
It declares the ``_TelegramConnectorPlugin`` plugin (a subclass of
``EncrePlugin``) whose manifest carries the connector's identity, the
``provides_connectors=[connector_entry(ConnectorKind.IM, "telegram")]`` declaration, and the
``connectors:register`` permission required for activation. On activation the
plugin's ``on_activate`` hook publishes ``TELEGRAM_ADAPTER_SPEC`` through
``context.gateway_adapters.register`` so the gateway runner can bridge it
into the platform registry.

The ``create_plugin`` factory is the entry point the plugin loader calls. It
returns a configured plugin instance without the caller needing to know about
the internal ``_TelegramConnectorPlugin`` class.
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
    check_telegram_requirements,
)

#: Adapter spec published to the platform registry when the plugin activates.
#: ``plugin_name`` drives the ownership display and teardown filtering, and the
#: runner's ``sync_plugin_adapters`` promotes this spec into a first-class
#: ``PlatformEntry``.
TELEGRAM_ADAPTER_SPEC = GatewayAdapterSpec(
    name="telegram",
    label="Telegram",
    platform=Platform.TELEGRAM,
    adapter_factory=_build_adapter,
    check_fn=check_telegram_requirements,
    required_env=["TELEGRAM_BOT_TOKEN"],
    max_message_length=4096,
    emoji="✈️",
    plugin_name="ea-connector-telegram",
    ui={
        "name": "Telegram",
        "desc": "Connect to the Telegram Bot API to automatically handle commands and conversations in channels and direct messages",
        "docs": "https://core.telegram.org/bots#how-do-i-create-a-bot",
        "qr": False,
        "fields": [
            {"key": "token", "labelKey": "fieldBotToken", "type": "password", "placeholderKey": "placeholderBotToken"},
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the Telegram connector plugin.

    Factory used by the plugin loader as the single entry point for this
    connector. Construction stays inside the factory (rather than exposing the
    class directly) so import-time side effects are isolated and every
    connector can be loaded through the same uniform entry point.

    Returns:
        A configured ``_TelegramConnectorPlugin`` instance ready for
        registration with the Encre Agent plugin system.
    """
    return _TelegramConnectorPlugin()


class _TelegramConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the Telegram gateway connector.

    Implementation counterpart to ``create_plugin``. Inherits from
    ``EncrePlugin`` and supplies two pieces of metadata:

    * ``manifest``: a class-level ``PluginManifest`` describing the plugin's
      identity, capabilities, dependency graph, and safety classification,
      including the ``provides_connectors`` declaration and the
      ``connectors:register`` permission the S8 surface gates on.
    * ``on_activate``: registers ``TELEGRAM_ADAPTER_SPEC`` so the gateway
      runner bridges it into the platform registry.

    The version and source fields mirror the plugin package metadata so the
    manifest shown in the market matches the installed distribution.
    """

    manifest = PluginManifest(
        name="ea-connector-telegram",
        display_name="Telegram",
        icon="send",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Telegram.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "telegram")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"process_spawn": ["*"], "network": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the Telegram adapter spec through the S8 gateway-adapter surface.

        Publishes ``TELEGRAM_ADAPTER_SPEC`` into the host accumulator the
        runner's ``sync_plugin_adapters`` reads, so the spec becomes a
        first-class ``PlatformEntry`` (``source="plugin"``) in the platform
        registry.

        Args:
            context: The ``PluginContext`` handed over by the registry, which
                exposes the ``gateway_adapters.register`` sink.
        """
        context.gateway_adapters.register(TELEGRAM_ADAPTER_SPEC)
