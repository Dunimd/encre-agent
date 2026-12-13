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

"""EA vercel-cli-with-tokens skill plugin.

Registers the bundled vercel-cli-with-tokens skill. This is a
system-default skill: it ships with the product and is always available,
so users can deploy through the Vercel CLI with token auth without an
extra install step.
"""

from __future__ import annotations

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    """Build and return the vercel-cli-with-tokens skill plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(EncrePlugin):
    """EncrePlugin implementation carrying the skill manifest."""

    manifest = PluginManifest(
        name="ea-skill-vercel-cli-with-tokens",
        display_name="Vercel CLI With Tokens",
        icon="assets/icon.svg",
        version="0.5.1",
        description="EA (Encre Agent) system-default skill: vercel-cli-with-tokens.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "skill", "cloud"],
        provides_skills=["vercel-cli-with-tokens"],
        activation_events=[],
        permissions=[],
    )
