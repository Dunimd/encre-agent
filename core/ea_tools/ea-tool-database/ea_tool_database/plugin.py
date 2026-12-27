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

"""Plugin manifest and factory for the ``ea-tool-database`` plugin.

The harness discovers plugins by finding a `create_plugin` callable inside
each packaged plugin directory. This module registers the `database` tool,
which runs SQL and NoSQL operations against connected databases.
"""

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_database.tool import database_tool


def create_plugin() -> EncrePlugin:
    """Build and return a fresh `EncrePlugin` instance."""
    return _DatabasePlugin()


class _DatabasePlugin(EncrePlugin):
    manifest = PluginManifest(
        name="ea-tool-database",
        display_name="Database",
        icon="database",
        version="0.5.1",
        description="EA (Encre Agent) system-default tools: database.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "data"],
        provides_tools=['database'],
        provides_skills=["tool-database"],
        activation_events=[],
        permissions=["tools:register", "skills:register"],
    )

    def get_tools(self) -> list:
        """Return the list of tool objects this plugin contributes."""
        return [database_tool]
