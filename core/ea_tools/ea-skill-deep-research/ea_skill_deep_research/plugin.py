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

__doc__ = """EA deep-research skill plugin.

This plugin registers the ``deep-research`` skill with the Encre Agent plugin
system. The skill coordinates multi-step web research: it decomposes a question
into search queries, gathers and cross-checks sources, then synthesizes a cited
report so conclusions are traceable back to their evidence.
"""


from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Build and return the plugin instance.

    This is the entry point the plugin loader calls to instantiate the skill.
    A new ``_SkillPlugin`` is created on every call so the loader can treat the
    result as an isolated, reusable plugin object.

    Returns:
        An ``EncrePlugin`` that exposes the deep-research skill.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-deep-research."""

    name = 'ea-skill-deep-research'
    display_name = 'Deep Research'
    icon = 'telescope'
    category = 'research'
