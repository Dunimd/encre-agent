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

"""Plugin registration for the ea-connector-google_chat connector.

This module declares how the Google Chat connector plugs into the Encre
plugin system. ``_GoogleChatConnectorPlugin`` subclasses ``EncrePlugin`` to
supply the manifest metadata and, on activation, to register the Google Chat
adapter spec through the S8 gateway-adapter surface
(``context.gateway_adapters.register``).

``create_plugin`` is the entry point the plugin loader invokes: it returns a
fully configured plugin instance so callers never have to know about the
private ``_GoogleChatConnectorPlugin`` class.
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
    _check_requirements,
    _validate_config,
)

#: Declarative connector card consumed by the desktop renderer. Locale keys
#: (``labelKey``/``placeholderKey``) stay renderer-side so translations remain
#: centralized, while ``name`` and ``desc`` are English fallbacks used when no
#: locale entry exists. The values mirror the ``google_chat`` entry of the
#: renderer's ``ADAPTER_DEFS`` table.
GOOGLE_CHAT_UI = {
    "name": "Google Chat",
    "desc": ("Connect to Google Chat spaces to send and receive messages via Webhook"),
    "docs": "https://developers.google.com/chat",
    "qr": False,
    "fields": [
        {
            "key": "project_id",
            "labelKey": "fieldProjectId",
            "type": "text",
            "placeholderKey": "placeholderProjectId",
        },
        {
            "key": "subscription_name",
            "labelKey": "fieldSubscriptionName",
            "type": "text",
            "placeholderKey": "placeholderSubscriptionName",
        },
        {
            "key": "service_account_json",
            "labelKey": "fieldServiceAccount",
            "type": "textarea",
            "placeholderKey": "placeholderServiceAccount",
        },
        {
            "key": "http_events_url",
            "labelKey": "fieldHttpEventsUrl",
            "type": "text",
            "placeholderKey": "placeholderHttpEventsUrl",
        },
    ],
}

#: Adapter spec bridged into the platform registry at activation time.
#: ``plugin_name`` carries the owning package for ownership display and teardown
#: filtering; the runner's ``sync_plugin_adapters`` promotes the spec into a
#: first-class ``PlatformEntry``.
GOOGLE_CHAT_ADAPTER_SPEC = GatewayAdapterSpec(
    name="google_chat",
    label="Google Chat",
    platform=Platform.GOOGLE_CHAT,
    adapter_factory=_build_adapter,
    check_fn=_check_requirements,
    validate_config=_validate_config,
    required_env=[
        "GOOGLE_CHAT_PROJECT_ID",
        "GOOGLE_CHAT_SUBSCRIPTION_NAME",
        "GOOGLE_CHAT_SERVICE_ACCOUNT_JSON",
    ],
    emoji="💬",
    plugin_name="ea-connector-google_chat",
    ui=GOOGLE_CHAT_UI,
)


def create_plugin() -> EncrePlugin:
    """Instantiate and return the Google Chat connector plugin.

    Wrapping the class in a factory isolates the constructor from
    import-time side effects and gives the plugin loader one stable entry
    point regardless of how the internal class is structured.

    Returns:
        A configured ``_GoogleChatConnectorPlugin`` instance ready for
        registration with the Encre Agent plugin system.
    """
    return _GoogleChatConnectorPlugin()


class _GoogleChatConnectorPlugin(EncrePlugin):
    """Encre plugin that provides the Google Chat gateway connector.

    Implementation counterpart to ``create_plugin``. Inherits from
    ``EncrePlugin`` and supplies:

    * A class-level ``manifest`` (``PluginManifest``) describing the plugin's
      identity, capabilities, dependency graph, and safety classification,
      including the ``provides_connectors`` declaration and the
      ``connectors:register`` permission the S8 surface gates on.
    * An ``on_activate`` hook that registers
      ``GOOGLE_CHAT_ADAPTER_SPEC`` so the gateway runner bridges it into the
      platform registry.

    The google-cloud plus googleapiclient stack is declared in the package's
    ``all`` extra and imported eagerly by the adapter mixin modules. The real
    gates are ``check_google_chat_requirements`` and the adapter's own
    configuration checks. The trivial ``_check_requirements`` keeps
    ``gateway status`` from hiding the platform for users who configure it
    through config.yaml only.

    Attributes:
        manifest: The plugin manifest; a class-level ``PluginManifest``.
    """

    manifest = PluginManifest(
        name="ea-connector-google_chat",
        display_name="Google Chat",
        icon="messages-square",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Google Chat.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "google_chat")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"network": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the adapter spec through the S8 gateway-adapter surface.

        The gateway runner's ``sync_plugin_adapters`` reads the host
        accumulator populated here and bridges the spec into the platform
        registry as a first-class ``PlatformEntry`` (``source="plugin"``).

        Args:
            context: The ``PluginContext`` handed over by the registry.
        """
        context.gateway_adapters.register(GOOGLE_CHAT_ADAPTER_SPEC)
