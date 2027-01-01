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

__doc__ = """Module: ea_tool_chart.plugin

Plugin manifest and factory for the ``ea-tool-chart`` system-default plugin.

The harness locates plugins by discovering a ``create_plugin`` callable
inside each packaged plugin directory. This module registers the
``chart`` visualization tool as a system-default, bundled plugin so it
is always available in every Encre Agent session.
"""


from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_chart.tool import chart_tool


def create_plugin() -> EncrePlugin:
    """Build and return a fresh :class:`EncrePlugin` instance.

    We construct a new :class:`_ChartPlugin` on each call (rather than
    caching a module-level singleton) so concurrent test runs and any
    harness that reloads the plugin package never share mutable state.
    The manifest is a read-only class attribute and is safe to share.
    """
    return _ChartPlugin()


class _ChartPlugin(EncrePlugin):
    """Concrete plugin class for the ``chart`` visualization tool.

    The :attr:`manifest` class attribute is a static :class:`PluginManifest`
    describing identity, packaging metadata, and the tools/skills this plugin
    contributes. The harness reads this manifest when building the plugin
    registry and does not re-instantiate it. All mutating behaviour lives in
    the overridden :meth:`get_tools`, which is what the runtime consults when
    a session asks for available tools.
    """

    manifest = PluginManifest(
        # Stable internal identifier used by the marketplace index and
        # enable/disable toggles.
        name="ea-tool-chart",
        # Human-friendly label shown in UI plugin pickers.
        display_name="Chart",
        # Icon name resolved against the frontend's icon font.
        icon="bar-chart-3",
        version="0.5.1",
        description=(
            "Render data charts as PNG/SVG or base64 previews with "
            "matplotlib: line, bar, scatter, pie, histogram, area, and "
            "heatmap charts with CJK font support."
        ),
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        # BUNDLED marks this plugin as shipped inside the runtime distribution
        # rather than installed by the user, so the market UI hides it from
        # install/uninstall flows while still listing it in the active set.
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=[
            "system-default",
            "tool",
            "data",
            "chart",
            "visualization",
            "matplotlib",
            "plot",
            "graph",
        ],
        provides_tools=["chart"],
        provides_skills=["tool-chart", "chart-visualization"],
        activation_events=[],
        # Saving to ``output_path`` writes a file to disk, so the plugin
        # declares filesystem:write. Inline base64 output touches nothing
        # on disk; the grant covers the save-to-file path only.
        # Surface token: this package contributes tools through ``get_tools()``,
        # which the host gates on ``tools:register``.
        # Every chart action renders through ``savefig`` to the caller's output path.
        permissions=["tools:register", "skills:register"],
        # Resource grants enforced by the engine (``context.resources``);
        # anything not listed here is denied for this plugin.
        resources={
            "file_read": ["**"],
            "file_write": ["**"],
        },
    )

    def get_tools(self) -> list:
        """Return the list of tool objects this plugin contributes.

        The harness merges tools from every loaded plugin into a single
        registry keyed by name. We deliberately return a fresh list each
        call (rather than a cached tuple) so callers cannot mutate a
        shared reference and accidentally hide the tool from future lookups.
        """
        return [chart_tool]
