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

"""EA hyperframes-creative skill plugin.

This plugin registers the ``hyperframes-creative`` skill with the Encre Agent
plugin system. The skill assembles creative hyperframe compositions — choosing
visuals, timing and transitions — and exports the assets the animation skills
consume, so creative intent stays separate from rendering mechanics.
"""

from __future__ import annotations

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    """Build and return the plugin instance.

    This is the entry point the plugin loader calls to instantiate the skill.
    A new ``_SkillPlugin`` is created on every call so the loader can treat the
    result as an isolated, reusable plugin object.

    Returns:
        An ``EncrePlugin`` that exposes the hyperframes-creative skill.
    """
    return _SkillPlugin()


class _SkillPlugin(EncrePlugin):
    """Plugin descriptor for the hyperframes-creative skill.

    The manifest declares the plugin identity (name, display name, version)
    plus the metadata the loader uses for dependency resolution, capability
    matching and skill discovery. The manifest is intentionally declarative:
    no logic is attached here so the descriptor stays trivially inspectable.
    """

    manifest = PluginManifest(
        name="ea-skill-hyperframes-creative",
        display_name="Hyperframes Creative",
        icon="palette",
        version="0.5.1",
        description="EA (Encre Agent) system-default skill: hyperframes-creative.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "skill", "web"],
        provides_skills=["hyperframes-creative"],
        activation_events=[],
        permissions=[],
    )
