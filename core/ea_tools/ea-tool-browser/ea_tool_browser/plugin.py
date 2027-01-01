#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

__doc__ = """Plugin manifest and factory for the ``ea-tool-browser`` system-default tool.

This module registers the ``browser`` tool, a bundled system-default capability
shipped with Encre Agent that drives the embedded Chromium browser inside Encre
Agent Desktop through its CDP WebSocket relay. Unlike skill plugins, tool
plugins provide executable code: the :meth:`_BrowserPlugin.get_tools` method
hands the registered tool object to the harness so the model can invoke it
during a turn. Declaring ``provides_tools=['browser']`` publishes the tool name
to the registry, and ``source=PluginSource.BUNDLED`` marks the plugin as part of
the runtime distribution so the offline plugin market leaves it untouched while
still listing it as active.
"""


from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_browser.tool import browser_tool


def create_plugin() -> EncrePlugin:
    """Build a fresh :class:`_BrowserPlugin` instance for the harness to register.

    The harness calls this factory once per loaded plugin and treats the
    returned object as an opaque handle. A new instance is constructed on every
    call rather than caching a module-level singleton so concurrent sessions and
    plugin reloads never share mutable plugin state.
    """
    return _BrowserPlugin()


class _BrowserPlugin(EncrePlugin):
    """Plugin carrier for the ``browser`` tool.

    The static :attr:`manifest` class attribute describes identity, packaging
    metadata, and the tools this plugin contributes. :meth:`get_tools` returns
    the executable tool objects the harness should register for this plugin.
    """

    manifest = PluginManifest(
        name="ea-tool-browser",
        display_name="Browser",
        icon="assets/icon.svg",
        version="0.5.1",
        description=(
            "Drive the embedded Chromium browser inside Encre Agent Desktop "
            "over CDP to navigate pages, inspect the DOM/accessibility tree, "
            "click/type/fill forms, manage tabs, run JavaScript, take "
            "screenshots, and hand control to the user for login, CAPTCHA, "
            "2FA, or payment."
        ),
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=[
            "system-default",
            "tool",
            "web",
            "browser",
            "chromium",
            "cdp",
            "automation",
            "scraping",
            "forms",
            "screenshot",
        ],
        provides_tools=["browser"],
        provides_skills=["tool-browser"],
        activation_events=[],
        # Surface token: this package contributes tools through ``get_tools()``,
        # which the host gates on ``tools:register``.
        permissions=["tools:register", "skills:register"],
        # Resource grants enforced by the engine (``context.resources``);
        # anything not listed here is denied for this plugin. The browser can
        # navigate to arbitrary user-selected URLs and talks CDP over a local
        # WebSocket relay, so outbound hosts cannot be narrowed to a fixed
        # allow-list.
        resources={
            "network": ["*"],
        },
    )

    def get_tools(self) -> list:
        """Return the tool objects contributed by this plugin.

        The harness calls this once during registry construction and treats the
        returned list as the authoritative set of tools this plugin exposes.
        """
        return [browser_tool]
