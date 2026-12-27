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

"""Plugin registration for the ea-connector-irc connector.

This module defines the ``_IRCConnectorPlugin`` class, which extends
``EncrePlugin`` to declare its manifest metadata and register the IRC
adapter spec through the S8 gateway-adapter surface
(``context.gateway_adapters.register``) at activation time.

The ``create_plugin`` factory is the entry point called by the plugin
loader. It returns a fully configured plugin instance without requiring
the caller to know about the internal ``_IRCConnectorPlugin`` class.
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

from .adapter import (
    _build_adapter,
    _check_requirements,
    validate_config,
)

#: Declarative connector-card definition consumed by the desktop renderer.
#: ``labelKey``/``placeholderKey`` stay renderer-side locale keys so
#: translations remain centralized; ``name``/``desc`` are fallbacks used
#: when no locale entry exists. Mirrors the ``irc`` entry of the
#: renderer's ``ADAPTER_DEFS`` table.
IRC_UI = {
    "name": "IRC",
    "desc": ("Connect to an IRC server to join channels and auto-respond to messages"),
    "docs": "",
    "qr": False,
    "fields": [
        {
            "key": "server",
            "labelKey": "fieldServer",
            "type": "text",
            "placeholderKey": "placeholderServer",
        },
        {
            "key": "port",
            "labelKey": "fieldPort",
            "type": "number",
            "placeholderKey": "placeholderPort",
        },
        {
            "key": "nickname",
            "labelKey": "fieldNickname",
            "type": "text",
            "placeholderKey": "placeholderNickname",
        },
        {
            "key": "channel",
            "labelKey": "fieldChannel",
            "type": "text",
            "placeholderKey": "placeholderChannel",
        },
        {
            "key": "server_password",
            "labelKey": "fieldPassword",
            "type": "password",
            "placeholderKey": "placeholderPassword",
        },
    ],
}

#: Adapter spec bridged into the platform registry at activation.  Carries
#: ``plugin_name`` for ownership display and teardown filtering; the runner's
#: ``sync_plugin_adapters`` turns it into a first-class ``PlatformEntry``.
IRC_ADAPTER_SPEC = GatewayAdapterSpec(
    name="irc",
    label="IRC",
    platform=Platform.IRC,
    adapter_factory=_build_adapter,
    check_fn=_check_requirements,
    validate_config=validate_config,
    emoji="💬",
    plugin_name="ea-connector-irc",
    ui=IRC_UI,
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the IRC connector plugin.

    The plugin loader calls this factory to obtain a configured
    ``EncrePlugin`` instance. Wrapping the class in a factory isolates
    the constructor from import-time side effects and gives the loader
    a single, stable entry point regardless of how the internal class
    is structured.

    Returns:
        A configured ``_IRCConnectorPlugin`` instance ready for registration
        with the Encre Agent plugin system.
    """
    return _IRCConnectorPlugin()


class _IRCConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the IRC gateway connector.

    This class is the implementation counterpart to ``create_plugin``.
    It inherits from ``EncrePlugin`` and supplies:

    * A ``manifest`` (class-level ``PluginManifest``) that describes the
      plugin's identity, capabilities, dependency graph, and safety
      classification, including the ``provides_connectors`` declaration and
      the ``connectors:register`` permission the S8 surface gates on.
    * An ``on_activate`` hook that registers :data:`IRC_ADAPTER_SPEC` so
      the gateway runner bridges it into the platform registry.

    The IRC protocol needs no third-party package (standard-library
    asyncio sockets only), so no optional dependency extras are required
    and no ``required_env`` list is advertised: configuration is accepted
    from either environment variables or ``config.yaml``, and
    :func:`~.adapter.validate_config` decides readiness.
    """

    manifest = PluginManifest(
        name="ea-connector-irc",
        display_name="IRC",
        icon="terminal",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: IRC.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "irc")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"network": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the adapter spec through the S8 gateway-adapter surface.

        The gateway runner's ``sync_plugin_adapters`` reads the host
        accumulator this populates and bridges the spec into the platform
        registry as a first-class ``PlatformEntry`` (``source="plugin"``).

        Args:
            context: The ``PluginContext`` handed over by the registry.
        """
        context.gateway_adapters.register(IRC_ADAPTER_SPEC)
