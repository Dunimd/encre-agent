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

__doc__ = """Built-in web-search plugin."""


from encre.builtin_plugins.web_search.tool import web_search_tool
from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    return _WebSearchPlugin()


class _WebSearchPlugin(EncrePlugin):
    manifest = PluginManifest(
        name="ea-tool-web-search",
        display_name="Web Search",
        icon="search",
        hidden=True,
        version="0.5.1",
        description="Built-in web search tool backed by Exa.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.MANDATORY,
        tier="mandatory",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["builtin", "web"],
        provides_tools=["web_search"],
        activation_events=[],
        # The tool talks to Exa's hosted MCP endpoint (configurable through
        # ENCRE_EXA_BASE_URL); without a declared network grant the builtin
        # plugin guard scope denies egress to mcp.exa.ai.
        resources={"network": ["*"]},
        permissions=["tools:register"],
    )

    def get_tools(self) -> list:
        return [web_search_tool]
