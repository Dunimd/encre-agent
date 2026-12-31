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

"""Plugin registration entry point for the ``ea-connector-signal`` package.

The module exposes two public symbols:

* ``SIGNAL_ADAPTER_SPEC`` -- the ``GatewayAdapterSpec`` describing the Signal
  connector, and
* ``create_plugin`` -- the factory the plugin loader invokes to obtain a ready
  ``EncrePlugin`` instance.

The spec is handed to the gateway-adapter surface (``context.gateway_adapters.register``)
during activation, after which the gateway runner adopts it as a first-class
``PlatformEntry`` in the platform registry.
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
    SignalAdapter,
    check_signal_requirements,
)

#: Adapter spec bridged into the platform registry at activation time.
#:
#: ``plugin_name`` tags the entry with the owning package so the runner can
#: display ownership and filter it out during teardown; the runner's
#: ``sync_plugin_adapters`` promotes it to a ``PlatformEntry``. The ``ui``
#: mapping mirrors the desktop renderer's ``ADAPTER_DEFS`` entry for Signal, so
#: the connector card renders identically without the renderer importing this
#: plugin.
SIGNAL_ADAPTER_SPEC = GatewayAdapterSpec(
    name="signal",
    label="Signal",
    platform=Platform.SIGNAL,
    adapter_factory=lambda cfg: SignalAdapter(cfg),
    check_fn=check_signal_requirements,
    required_env=["SIGNAL_HTTP_URL", "SIGNAL_ACCOUNT"],
    max_message_length=MAX_MESSAGE_LENGTH,
    plugin_name="ea-connector-signal",
    ui={
        "name": "Signal",
        "desc": "Connect to Signal through a signal-cli HTTP daemon (JSON-RPC + SSE) to send and receive encrypted messages",
        "docs": "https://github.com/AsamK/signal-cli",
        "qr": False,
        "fields": [
            {
                "key": "account",
                "labelKey": "fieldPhoneNumber",
                "type": "text",
                "placeholderKey": "placeholderPhoneNumber",
            },
            {
                "key": "http_url",
                "labelKey": "fieldApiUrl",
                "type": "text",
                "placeholderKey": "placeholderApiUrl",
            },
        ],
    },
)


def create_plugin() -> EncrePlugin:
    """Build and return the Signal connector plugin.

    This is the entry point the plugin loader imports and calls. Keeping the
    construction behind a factory means the internal
    ``_SignalConnectorPlugin`` class stays import-time inert and the loader
    never has to depend on the private class name.

    Returns:
        A configured ``_SignalConnectorPlugin`` instance, ready to be
        registered with the Encre Agent plugin system.
    """
    return _SignalConnectorPlugin()


class _SignalConnectorPlugin(EncrePlugin):
    """Encre plugin that ships the Signal gateway connector.

    Implementation counterpart to ``create_plugin``. It supplies the two
    things the plugin system needs from a connector package:

    * ``manifest`` -- a class-level ``PluginManifest`` declaring identity,
      capability, dependency, and safety metadata, including
      ``provides_connectors`` and the ``connectors:register`` permission that the
      gateway-adapter surface checks.
    * ``on_activate`` -- the hook that publishes ``SIGNAL_ADAPTER_SPEC`` to
      the host accumulator.

    Attributes:
        manifest: Plugin metadata; consulted by the loader for cataloguing,
            permission gating, and gateway discovery.
    """

    manifest = PluginManifest(
        name="ea-connector-signal",
        display_name="Signal",
        icon="lock",
        version="0.5.1",
        description="EA (Encre Agent) system-default connector: Signal.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "comms", "connector"],
        provides_connectors=[connector_entry(ConnectorKind.IM, "signal")],
        activation_events=[],
        permissions=["connectors:register"],
        resources={"process_spawn": ["ffmpeg"], "network": ["*"]},
    )

    def on_activate(self, context) -> None:
        """Register the Signal adapter spec on the gateway-adapter surface.

        The gateway runner's ``sync_plugin_adapters`` drains the host
        accumulator this method writes to, then promotes each spec to a
        ``PlatformEntry`` carrying ``source="plugin"``.

        Args:
            context: The ``PluginContext`` handed over by the plugin registry.
        """
        context.gateway_adapters.register(SIGNAL_ADAPTER_SPEC)
