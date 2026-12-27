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
Plugin registration for the ea-connector-matrix connector.

Defines :class:`_MatrixConnectorPlugin`, which extends ``EncrePlugin`` to
declare the plugin manifest and to register the Matrix adapter spec through the
gateway-adapter surface (``context.gateway_adapters.register``) when the plugin
is activated.

The :func:`create_plugin` factory is the entry point invoked by the plugin
loader: it returns a configured plugin instance without exposing the internal
``_MatrixConnectorPlugin`` class name to the loader.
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
    DEFAULT_MAX_MESSAGE_LENGTH,
    _build_adapter,
    _check_requirements,
)

#: Adapter spec bridged into the platform registry at activation. Carries
#: ``plugin_name`` for ownership display and teardown filtering; the runner's
#: ``sync_plugin_adapters`` turns it into a first-class ``PlatformEntry``.
MATRIX_ADAPTER_SPEC = GatewayAdapterSpec(
    name="matrix",
    label="Matrix",
    platform=Platform.MATRIX,
    adapter_factory=_build_adapter,
    check_fn=_check_requirements,
    required_env=["MATRIX_HOMESERVER", "MATRIX_ACCESS_TOKEN"],
    max_message_length=DEFAULT_MAX_MESSAGE_LENGTH,
    emoji="🔌",
    plugin_name="ea-connector-matrix",
    ui={
        "name": "Matrix",
        "desc": "Connect to the Matrix decentralized communication network to join rooms and auto-respond to messages",
        "docs": "https://matrix.org/docs/guides/",
        "qr": False,
        "fields": [
            {"key": "homeserver", "labelKey": "fieldHomeserverUrl", "type": "text", "placeholderKey": "placeholderHomeserverUrl"},
            {"key": "token", "labelKey": "fieldAccessToken", "type": "password", "placeholderKey": "placeholderAccessToken"},
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the Matrix connector plugin.

    The plugin loader calls this factory to obtain a configured ``EncrePlugin``
    instance. Keeping the class behind a factory isolates construction from
    import-time side effects and gives the loader one stable entry point
    regardless of how the internal class is structured.

    Returns:
        A configured ``_MatrixConnectorPlugin`` instance ready for registration
        with the Encre Agent plugin system.
    """
    return _MatrixConnectorPlugin()


class _MatrixConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the Matrix gateway connector.

    Implementation counterpart of :func:`create_plugin`. It subclasses
    ``EncrePlugin`` and supplies:

    * A ``manifest`` (class-level ``PluginManifest``) describing the plugin's
      identity, capabilities, dependency graph, and safety classification,
      including the ``provides_connectors`` declaration and the
      ``connectors:register`` permission the S8 surface gates on.
    * An :meth:`on_activate` hook that registers :data:`MATRIX_ADAPTER_SPEC` so
      the gateway runner bridges it into the platform registry.
    """

    manifest = PluginManifest(
        name="ea-connector-matrix",
        display_name="Matrix",
        icon="message-square",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Matrix.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "matrix")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"network": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the adapter spec through the S8 gateway-adapter surface.

        The gateway runner's ``sync_plugin_adapters`` reads the host accumulator
        this populates and bridges the spec into the platform registry as a
        first-class ``PlatformEntry`` (``source="plugin"``).

        Args:
            context: The ``PluginContext`` handed over by the registry.
        """
        context.gateway_adapters.register(MATRIX_ADAPTER_SPEC)
