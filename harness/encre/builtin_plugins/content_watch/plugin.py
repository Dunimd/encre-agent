#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

__doc__ = """Builtin content-watch plugin (mandatory tier).

Provides the ``content_watch`` tool: external content subscriptions
(webpage diff, RSS/Atom) that publish ``content_changed`` events through
the unified trigger registry.  This is the base-mechanism counterpart of
Muse's "watch the school emails" scenario — any embedder gets it, not
just the agent.
"""


from encre.builtin_plugins.content_watch.tool import content_watch_tool
from encre.pluginapi import (
    EncrePlugin,
    PluginManifest,
    PluginSource,
)


class _ContentWatchPlugin(EncrePlugin):
    manifest = PluginManifest(
        name="ea-tool-content-watch",
        display_name="Content Watch",
        icon="eye",
        hidden=True,
        version="0.5.1",
        description="Subscribe to webpage diffs and RSS feeds; fire content_changed on real change.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.MANDATORY,
        tier="mandatory",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["builtin", "web", "automation"],
        provides_tools=["content_watch"],
        activation_events=[],
        permissions=["tools:register"],
    )

    def get_tools(self) -> list:
        return [content_watch_tool]


def create_plugin() -> EncrePlugin:
    return _ContentWatchPlugin()


__all__ = ["create_plugin", "content_watch_tool"]
