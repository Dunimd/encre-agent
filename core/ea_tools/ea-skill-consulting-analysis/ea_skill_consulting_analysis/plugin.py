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

__doc__ = """EA consulting-analysis skill plugin.

This plugin registers the ``consulting-analysis`` skill with the Encre Agent
plugin system. The skill helps a user structure and carry out management /
strategy consulting engagements by breaking a client problem into analytical
workstreams and synthesis steps.
"""


from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Build and return the plugin instance.

    This is the entry point the plugin loader calls to instantiate the skill.
    A new ``_SkillPlugin`` is created on every call so the loader can treat the
    result as an isolated, reusable plugin object.

    Returns:
        An ``EncrePlugin`` that exposes the consulting-analysis skill.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-consulting-analysis."""

    name = 'ea-skill-consulting-analysis'
    display_name = 'Consulting Analysis'
    icon = 'briefcase'
    category = 'research'
