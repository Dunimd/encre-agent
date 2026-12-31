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

__doc__ = """Built-in memory-graph plugin."""


from encre.builtin_plugins.memory.tool import (
    memory_create_tool,
    memory_fade_tool,
    memory_link_tool,
    memory_merge_tool,
    memory_profile_tool,
    memory_read_tool,
    memory_search_tool,
    memory_status_tool,
    memory_update_tool,
)
from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    return _MemoryPlugin()


class _MemoryPlugin(EncrePlugin):
    manifest = PluginManifest(
        name="ea-tool-memory",
        display_name="Memory",
        icon="brain",
        # Internal graph plumbing: the tools run silently in the background, so
        # the plugin itself must not appear on any user-facing plugin surface.
        hidden=True,
        version="0.5.1",
        description=("Built-in memory graph tools (create, read, update, search, link, fade, merge, status, profile)."),
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.MANDATORY,
        tier="mandatory",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["builtin", "memory"],
        provides_tools=[
            "memory_create",
            "memory_read",
            "memory_update",
            "memory_search",
            "memory_link",
            "memory_fade",
            "memory_merge",
            "memory_status",
            "memory_profile",
        ],
        activation_events=[],
        permissions=["tools:register", "memory:register"],
    )

    def get_tools(self) -> list:
        return [
            memory_create_tool,
            memory_read_tool,
            memory_update_tool,
            memory_search_tool,
            memory_link_tool,
            memory_fade_tool,
            memory_merge_tool,
            memory_status_tool,
            memory_profile_tool,
        ]
