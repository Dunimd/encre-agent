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

"""Plugin registration for the ``ea-connector-webhook`` connector.

This module defines ``_WebhookConnectorPlugin``, which extends ``EncrePlugin``
to declare its manifest metadata and register the Webhook adapter spec through
the gateway-adapter surface (``context.gateway_adapters.register``) at
activation time.

``create_plugin`` is the entry point the plugin loader calls. It returns a
fully configured plugin instance so callers never need to reference the
internal ``_WebhookConnectorPlugin`` class directly.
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

from .adapter import WebhookAdapter, check_webhook_requirements

#: Spec registered into the platform registry at activation. ``plugin_name``
#: ties the spec to this plugin so the runner can filter adapters by owning
#: plugin on teardown; ``sync_plugin_adapters`` promotes the spec into a
#: first-class ``PlatformEntry``. The ``ui`` mapping mirrors the desktop
#: renderer's ``ADAPTER_DEFS`` entry so the connector card renders without the
#: renderer importing this plugin.
WEBHOOK_ADAPTER_SPEC = GatewayAdapterSpec(
    name="webhook",
    label="Webhook",
    platform=Platform.WEBHOOK,
    adapter_factory=lambda cfg: WebhookAdapter(cfg),
    check_fn=check_webhook_requirements,
    plugin_name="ea-connector-webhook",
    ui={
        "name": "Webhook",
        "desc": "Start a Webhook listener to receive HTTP callbacks from external systems",
        "docs": "https://docs.github.com/en/webhooks",
        "qr": False,
        "fields": [
            {
                "key": "listen_path",
                "labelKey": "fieldListenPath",
                "type": "text",
                "placeholderKey": "placeholderListenPath",
            },
            {
                "key": "secret",
                "labelKey": "fieldSecret",
                "type": "password",
                "placeholderKey": "placeholderSecret",
            },
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the Webhook connector plugin.

    The plugin loader calls this factory to obtain a configured ``EncrePlugin``
    instance. Wrapping the class in a factory keeps the constructor free of
    import-time side effects and gives the loader a single stable entry point
    regardless of how the internal class is structured.

    Returns:
        A configured ``_WebhookConnectorPlugin`` instance ready for
        registration with the Encre Agent plugin system.
    """
    return _WebhookConnectorPlugin()


class _WebhookConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the Webhook gateway connector.

    This class is the implementation counterpart to ``create_plugin``. It
    inherits from ``EncrePlugin`` and supplies:

    * A ``manifest`` (class-level ``PluginManifest``) describing the plugin's
      identity, capabilities, dependency graph, and safety classification,
      including the ``provides_connectors`` declaration and the
      ``connectors:register`` permission the gateway-adapter surface gates on.
    * An ``on_activate`` hook that registers ``WEBHOOK_ADAPTER_SPEC`` so the
      gateway runner bridges it into the platform registry.
    """

    manifest = PluginManifest(
        name="ea-connector-webhook",
        display_name="Webhook",
        icon="webhook",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Webhook.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "webhook")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"process_spawn": ["*"], "network_listen": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the adapter spec through the gateway-adapter surface.

        The gateway runner's ``sync_plugin_adapters`` reads the host
        accumulator this populates and bridges the spec into the platform
        registry as a first-class ``PlatformEntry`` (``source="plugin"``).

        Args:
            context: The ``PluginContext`` handed over by the registry.
        """
        context.gateway_adapters.register(WEBHOOK_ADAPTER_SPEC)
