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
Plugin registration for the ea-connector-line connector.

This module wires the LINE connector into the Encre Agent plugin system. The
`_LineConnectorPlugin` class extends `encre.pluginapi.EncrePlugin` and carries
the plugin manifest (identity, version, dependency graph, permissions) plus an
`on_activate` hook that registers `LINE_ADAPTER_SPEC` through the
gateway-adapter surface (`context.gateway_adapters.register`).

`create_plugin` is the single entry point the plugin loader calls. It returns
a configured plugin instance, so loaders never need to construct
`_LineConnectorPlugin` directly and the class can stay private.
"""

from encre.pluginapi import EncrePlugin, GatewayAdapterSpec, Platform, PluginManifest, PluginSource

from .adapter import (
    LINE_SAFE_BUBBLE_CHARS,
    _build_adapter,
    check_requirements,
    validate_config,
)

# Adapter spec bridged into the platform registry at activation. It carries
# `plugin_name` for ownership display and teardown filtering; the gateway
# runner's `sync_plugin_adapters` turns it into a first-class `PlatformEntry`.
# `ui` is the declarative connector-card definition consumed by the Encre
# Agent Desktop settings panel (label/placeholder keys are locale keys).

LINE_ADAPTER_SPEC = GatewayAdapterSpec(
    name="line",
    label="Line",
    platform=Platform.LINE,
    adapter_factory=_build_adapter,
    check_fn=check_requirements,
    validate_config=validate_config,
    required_env=["LINE_CHANNEL_ACCESS_TOKEN", "LINE_CHANNEL_SECRET"],
    max_message_length=LINE_SAFE_BUBBLE_CHARS,
    emoji="💬",
    plugin_name="ea-connector-line",
    ui={
        "name": "LINE",
        "desc": "Connect to the LINE Messaging API to handle friend and group chat messages",
        "docs": "https://developers.line.biz/en/services/messaging-api/",
        "qr": False,
        "auth": {
            "permissions": [
                {
                    "icon": "message-circle",
                    "labelKey": "connector.permMsg",
                    "descKey": "connector.permMsgDesc",
                },
                {
                    "icon": "key-round",
                    "labelKey": "connector.permCfg",
                    "descKey": "connector.permCfgDesc",
                },
            ],
        },
        "fields": [
            {
                "key": "channel_access_token",
                "labelKey": "fieldChannelAccessToken",
                "type": "password",
                "placeholderKey": "placeholderChannelAccessToken",
            },
            {
                "key": "channel_secret",
                "labelKey": "fieldChannelSecret",
                "type": "password",
                "placeholderKey": "placeholderChannelSecret",
            },
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the LINE connector plugin.

    The plugin loader calls this factory to obtain a configured
    `encre.pluginapi.EncrePlugin` instance. Wrapping the class in a factory
    isolates the constructor from import-time side effects and gives the
    loader a single, stable entry point regardless of how the internal class
    is structured.

    Returns:
        A configured `_LineConnectorPlugin` instance ready for registration
        with the Encre Agent plugin system.
    """
    return _LineConnectorPlugin()


class _LineConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the LINE gateway connector.

    This class is the implementation counterpart to `create_plugin`. It
    inherits from `encre.pluginapi.EncrePlugin` and supplies:

    * A `manifest` (class-level `PluginManifest`) that describes the plugin's
      identity, capabilities, dependency graph, and safety classification,
      including the `provides_gateways` declaration and the
      `gateways:register` permission the gateway-adapter surface gates on.
    * An `on_activate` hook that registers `LINE_ADAPTER_SPEC` so the gateway
      runner bridges it into the platform registry.
    """

    manifest = PluginManifest(
        name="ea-connector-line",
        display_name="Line",
        icon="message-circle",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Line.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_gateways=["line"],
        activation_events=[],
        permissions=["gateways:register"],
    )

    def on_activate(self, context) -> None:
        """Register the adapter spec through the gateway-adapter surface.

        The gateway runner's `sync_plugin_adapters` reads the host
        accumulator this populates and bridges the spec into the platform
        registry as a first-class `PlatformEntry` (`source="plugin"`).

        Args:
            context: The plugin context handed over by the registry.
        """
        context.gateway_adapters.register(LINE_ADAPTER_SPEC)
