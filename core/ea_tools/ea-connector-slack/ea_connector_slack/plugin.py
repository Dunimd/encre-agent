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

from encre.pluginapi import EncrePlugin, GatewayAdapterSpec, Platform, PluginManifest, PluginSource

from .adapter import (
    SlackAdapter,
    check_slack_requirements,
)

#: Gateway adapter spec registered at activation. Carries ``plugin_name`` so
#: the gateway runner can attribute ownership and filter teardown;
#: ``sync_plugin_adapters`` bridges the spec into a first-class ``PlatformEntry``.
SLACK_ADAPTER_SPEC = GatewayAdapterSpec(
    name="slack",
    label="Slack",
    platform=Platform.SLACK,
    adapter_factory=lambda cfg: SlackAdapter(cfg),
    check_fn=check_slack_requirements,
    required_env=["SLACK_BOT_TOKEN", "SLACK_APP_TOKEN"],
    max_message_length=39000,
    emoji="🔌",
    plugin_name="ea-connector-slack",
    ui={
        "name": "Slack",
        "desc": "Integrate a Slack workspace to listen on and send channel messages via Bot Token",
        "docs": "https://api.slack.com/apps",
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
            {"key": "token", "labelKey": "fieldBotToken", "type": "password", "placeholderKey": "placeholderBotToken"},
            {"key": "signing_secret", "labelKey": "fieldSigningSecret", "type": "password", "placeholderKey": "placeholderSigningSecret"},
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Build the Slack connector plugin for registration.

    The plugin loader invokes this factory at activation time to obtain the
    connector implementation. Construction is isolated behind the factory so
    importing this module has no side effects and the loader always has one
    stable entry point regardless of the internal class layout.

    Returns:
        A fully configured ``_SlackConnectorPlugin`` instance ready to be
        registered with the Encre Agent plugin system.
    """
    return _SlackConnectorPlugin()


class _SlackConnectorPlugin(EncrePlugin):
    """Plugin implementation behind ``create_plugin`` for the Slack connector.

    Subclasses ``EncrePlugin`` and supplies two things:

    * A class-level ``manifest`` declaring identity, capabilities, dependency
      graph, and safety classification, including the ``provides_gateways``
      list and the ``gateways:register`` permission the gateway surface gates on.
    * An ``on_activate`` hook that publishes :data:`SLACK_ADAPTER_SPEC` into the
      host adapter accumulator for the gateway runner.
    """

    manifest = PluginManifest(
        name="ea-connector-slack",
        display_name="Slack",
        icon="hash",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Slack.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_gateways=["slack"],
        activation_events=[],
        permissions=["gateways:register"],
    )

    def on_activate(self, context) -> None:
        """Publish the Slack adapter spec into the gateway adapter accumulator.

        The gateway runner later reads that accumulator and bridges the spec into
        the platform registry as a first-class ``PlatformEntry`` with
        ``source="plugin"``.

        Args:
            context: The ``PluginContext`` provided by the plugin registry;
                its ``gateway_adapters`` namespace exposes ``register``.
        """
        context.gateway_adapters.register(SLACK_ADAPTER_SPEC)
