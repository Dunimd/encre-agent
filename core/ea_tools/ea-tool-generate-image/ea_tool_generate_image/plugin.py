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

__doc__ = """Plugin manifest and factory for the ``ea-tool-generate-image`` system-default tool.

This module registers the ``edit_image``, ``generate_image`` and
``image_variation`` tools, a bundled system-default capability shipped with
Encre Agent that creates and edits images through a provider. Unlike skill
plugins, tool plugins provide executable code: the
:meth:`_GenerateImagePlugin.get_tools` method hands the registered tool objects
to the harness so the model can invoke them during a turn. Declaring
``provides_tools`` publishes the tool names to the registry, and
``source=PluginSource.BUNDLED`` marks the plugin as part of the runtime
distribution so the offline plugin market leaves it untouched while still
listing it as active.
"""


from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_generate_image.tool import edit_image_tool, generate_image_tool, image_variation_tool


def create_plugin() -> EncrePlugin:
    """Build a fresh :class:`_GenerateImagePlugin` instance for the harness to register.

    The harness calls this factory once per loaded plugin and treats the
    returned object as an opaque handle. A new instance is constructed on every
    call rather than caching a module-level singleton so concurrent sessions and
    plugin reloads never share mutable plugin state.
    """
    return _GenerateImagePlugin()


class _GenerateImagePlugin(EncrePlugin):
    """Plugin carrier for the image generation tools.

    The static :attr:`manifest` class attribute describes identity, packaging
    metadata, and the tools this plugin contributes. :meth:`get_tools` returns
    the executable tool objects the harness should register for this plugin.
    """

    manifest = PluginManifest(
        name="ea-tool-generate-image",
        display_name="Generate Image",
        icon="image-plus",
        version="0.5.1",
        description=(
            "Generate, edit, and vary images through the active model "
            "backend, including optional local scripts for OpenAI GPT Image "
            "and Volcengine Seedream."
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
            "tools",
            "media",
            "image",
            "generate",
            "edit",
            "variation",
            "gpt-image",
            "seedream",
        ],
        provides_tools=["edit_image", "generate_image", "image_variation"],
        provides_skills=[
            "tool-edit-image",
            "tool-generate-image",
            "tool-image-variation",
            "gpt-image-1-5",
            "byted-seedream-image-generate",
        ],
        activation_events=[],
        permissions=["tools:register", "skills:register"],
        resources={
            "network": ["*"],
            "file_read": ["**"],
        },
    )

    def get_tools(self) -> list:
        """Return the tool objects contributed by this plugin.

        The harness calls this once during registry construction and treats the
        returned list as the authoritative set of tools this plugin exposes.
        """
        return [edit_image_tool, generate_image_tool, image_variation_tool]
