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

"""Plugin manifest for the ``ea-tool-video-generation`` tool bundle."""

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_video_generation.tool import generate_video_tool, retrieve_video_tool


def create_plugin() -> EncrePlugin:
    return _VideoGenerationPlugin()


class _VideoGenerationPlugin(EncrePlugin):
    manifest = PluginManifest(
        name="ea-tool-video-generation",
        display_name="Video Generation",
        icon="square-play",
        version="0.5.1",
        description=(
            "Generate and retrieve videos through the active model backend, including optional local scripts for ByteDance Seedance jobs."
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
            "video",
            "generate",
            "retrieve",
            "seedance",
            "sora",
        ],
        provides_tools=["generate_video", "retrieve_video"],
        provides_skills=[
            "tool-generate-video",
            "tool-retrieve-video",
            "byted-seedance-video-generate",
        ],
        activation_events=[],
        permissions=["tools:register", "skills:register"],
        resources={
            "network": ["*"],
            "file_read": ["**"],
            "file_write": ["**"],
        },
    )

    def get_tools(self) -> list:
        return [generate_video_tool, retrieve_video_tool]
