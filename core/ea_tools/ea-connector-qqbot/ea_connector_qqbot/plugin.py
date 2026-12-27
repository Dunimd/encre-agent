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

"""Plugin entry point for the ea-connector-qqbot connector.

This module declares the ``_QQConnectorPlugin`` subclass of ``EncrePlugin``.
The class supplies the manifest metadata the plugin loader uses to describe
the connector and, at activation time, registers the QQ Bot adapter spec on
the gateway-adapter surface via ``context.gateway_adapters.register``.

The ``create_plugin`` factory is the symbol the plugin loader invokes to get
a configured instance. Returning a concrete ``_QQConnectorPlugin`` hides the
internal class from callers, so the loader only ever needs the factory.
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
    MAX_MESSAGE_LENGTH,
    QQAdapter,
    _validate_qq_config,
    check_qq_requirements,
)

#: Spec handed to the gateway adapter surface during activation. It carries
#: the adapter factory, requirement/validation callbacks, the environment
#: variables the connector needs, and the metadata the runner uses for
#: ownership display and teardown filtering.
QQ_ADAPTER_SPEC = GatewayAdapterSpec(
    name="qqbot",
    label="QQ Bot",
    platform=Platform.QQ,
    adapter_factory=lambda cfg: QQAdapter(cfg),
    check_fn=check_qq_requirements,
    validate_config=_validate_qq_config,
    required_env=["QQ_APP_ID", "QQ_CLIENT_SECRET"],
    max_message_length=MAX_MESSAGE_LENGTH,
    emoji="💬",
    plugin_name="ea-connector-qqbot",
    ui={
        "name": "QQ",
        "desc": "Connect to the QQ platform to receive and reply to group and private chat messages in real time",
        "docs": "https://bot.q.qq.com/wiki/agent-qqbot/",
        "qr": True,
        "fields": [
            {"key": "app_id", "labelKey": "fieldAppId", "type": "text", "placeholderKey": "placeholderAppId"},
            {"key": "client_secret", "labelKey": "fieldClientSecret", "type": "password", "placeholderKey": "placeholderClientSecret"},
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the QQ Bot connector plugin.

    The plugin loader calls this factory to obtain a configured
    ``EncrePlugin`` instance. Wrapping the class in a factory isolates
    the constructor from import-time side effects and gives the loader
    a single, stable entry point regardless of how the internal class
    is structured.

    Returns:
        A configured ``_QQConnectorPlugin`` instance ready for registration
        with the Encre Agent plugin system.
    """
    return _QQConnectorPlugin()


class _QQConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the QQ Bot gateway connector.

    This class is the implementation counterpart to ``create_plugin``.
    It inherits from ``EncrePlugin`` and supplies:

    * A ``manifest`` (class-level ``PluginManifest``) that describes the
      plugin's identity, capabilities, dependency graph, and safety
      classification, including the ``provides_connectors`` declaration and
      the ``connectors:register`` permission the S8 surface gates on.
    * An ``on_activate`` hook that registers :data:`QQ_ADAPTER_SPEC` so the
      gateway runner bridges it into the platform registry.
    """

    manifest = PluginManifest(
        name="ea-connector-qqbot",
        display_name="QQ Bot",
        icon="bot",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: QQ Bot.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "qqbot")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"process_spawn": ["ffmpeg"], "network": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the adapter spec through the S8 gateway-adapter surface.

        The gateway runner's ``sync_plugin_adapters`` reads the host
        accumulator this populates and bridges the spec into the platform
        registry as a first-class ``PlatformEntry`` (``source="plugin"``).

        Args:
            context: The ``PluginContext`` handed over by the registry.
        """
        context.gateway_adapters.register(QQ_ADAPTER_SPEC)
