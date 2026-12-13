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

"""Plugin manifest and factory for the ``ea-skill-xlsx`` system-default skill.

This module registers the ``xlsx`` skill, a system-default office capability
shipped with Encre Agent that teaches the model how to read, write, and shape
Excel workbooks (worksheets, cell ranges, formatting, and formulas). Skill
plugins do not contribute executable tool code; they bundle a Markdown
instruction set under ``skills/`` that the runtime injects into the model's
context once the ``xlsx`` skill becomes relevant to a turn. Listing the skill in
``provides_skills`` is what publishes its name to the registry, while
``source=PluginSource.BUNDLED`` marks the plugin as part of the runtime
distribution so the offline plugin market neither installs nor uninstalls it.
"""

from __future__ import annotations

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    """Build a fresh :class:`_SkillPlugin` instance for the harness to register.

    The harness calls this factory once per loaded plugin and treats the
    returned object as an opaque handle. A new instance is constructed on
    every call rather than caching a module-level singleton so concurrent
    sessions and plugin reloads never share mutable plugin state.
    """
    return _SkillPlugin()


class _SkillPlugin(EncrePlugin):
    """Plugin carrier for the ``xlsx`` system-default skill.

    The static :attr:`manifest` class attribute describes identity, packaging
    metadata, and the skill this plugin contributes. The harness reads the
    manifest when building the plugin registry, so the class intentionally adds
    no behaviour beyond what :class:`EncrePlugin` already provides.
    """

    manifest = PluginManifest(
        name="ea-skill-xlsx",
        display_name="Xlsx",
        icon="assets/icon.svg",
        version="0.5.1",
        description="EA (Encre Agent) system-default skill: xlsx.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "skill", "office"],
        provides_skills=["xlsx"],
        activation_events=[],
        permissions=[],
    )
