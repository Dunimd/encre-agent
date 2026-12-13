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

"""EA systematic-literature-review skill plugin.

Registers the bundled systematic-literature-review skill. This is a
system-default skill: it ships with the product and is always available,
so users can conduct structured literature reviews without an extra
install step.
"""

from __future__ import annotations

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    """Build and return the systematic-literature-review skill plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(EncrePlugin):
    """EncrePlugin implementation carrying the skill manifest."""

    manifest = PluginManifest(
        name="ea-skill-systematic-literature-review",
        display_name="Systematic Literature Review",
        icon="book-marked",
        version="0.5.1",
        description="EA (Encre Agent) system-default skill: systematic-literature-review.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "skill", "research"],
        provides_skills=["systematic-literature-review"],
        activation_events=[],
        permissions=[],
    )
