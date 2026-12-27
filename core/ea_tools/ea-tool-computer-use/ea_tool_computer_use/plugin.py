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

"""Plugin manifest and factory for the ``ea-tool-computer-use`` plugin.

The harness discovers plugins by finding a `create_plugin` callable inside
each packaged plugin directory. This module registers the `computer`
desktop-control tool, which drives the OS accessibility tree through a
vendored ``agent-desktop`` binary resolved by the ``_binary`` module.
"""

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource

from ea_tool_computer_use.tool import computer_tool


def create_plugin() -> EncrePlugin:
    """Build and return a fresh `EncrePlugin` instance.

    A new `_ComputerPlugin` is constructed on each call rather than caching a
    module-level singleton, so concurrent test runs and any harness that
    reloads the plugin package never share mutable state. The manifest is a
    read-only class attribute and is safe to share.
    """
    return _ComputerPlugin()


class _ComputerPlugin(EncrePlugin):
    """Concrete plugin class for the ``computer`` desktop-control tool.

    The `manifest` class attribute is a static `PluginManifest` describing the
    plugin identity, packaging metadata, and the tools/skills this plugin
    contributes. The harness reads it when building the plugin registry and
    does not re-instantiate it. All mutating behaviour lives in the overridden
    `get_tools`, which the runtime consults when a session asks for available
    tools.
    """

    manifest = PluginManifest(
        # Stable plugin id used by the marketplace index and enable/disable toggles.
        name="ea-tool-computer-use",
        # Human-readable name shown in UI plugin pickers.
        display_name="Computer Use",
        # Icon key resolved against the frontend icon font.
        icon="mouse-pointer-click",
        version="0.6.0",
        description=(
            "EA (Encre Agent) system-default tools: computer. Drives desktop "
            "applications on Windows, macOS and Linux through the OS "
            "accessibility tree."
        ),
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        # BUNDLED: this plugin ships inside the runtime distribution rather
        # than being installed by the user, so the market UI hides it from
        # install/uninstall flows while still listing it in the active set.
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "system", "desktop", "automation"],
        provides_tools=["computer"],
        provides_skills=["tool-computer"],
        activation_events=[],
        # The tool controls the OS at runtime. Physical input (pointer moves,
        # focus stealing) is opt-in per call through ``headed``; the sandbox
        # layer still confines paths and commands.
        # Surface token: this package contributes tools through ``get_tools()``,
        # which the host gates on ``tools:register``.
        # The binary installer writes into the data root, screenshots are
        # read back from a temp directory, and both the MCP runner and the
        # sub-command runner spawn the desktop binary (path overridable via
        # ``ENCRE_COMPUTER_BINARY``), so the program list stays open.
        permissions=["tools:register", "skills:register"],
        # Resource grants enforced by the engine (``context.resources``);
        # anything not listed here is denied for this plugin.
        resources={
            "environment": ["ENCRE_COMPUTER_BINARY", "ENCRE_DATA_DIR"],
            "file_read": ["**"],
            "file_write": ["**"],
            "process_spawn": ["*"],
        },
    )

    def get_tools(self) -> list:
        """Return the list of tool objects this plugin contributes.

        The harness merges tools from every loaded plugin into a single
        registry keyed by name. A fresh list is returned on each call (rather
        than a cached tuple) so callers cannot mutate a shared reference and
        accidentally hide the tool from future lookups.
        """
        return [computer_tool]
