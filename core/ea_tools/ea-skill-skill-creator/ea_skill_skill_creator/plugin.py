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

"""EA skill-creator skill plugin."""

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Instantiate and return the skill-creator plugin.

    The plugin loader calls this factory to obtain a configured
    `encre.pluginapi.EncrePlugin` instance.

    Returns:
        A configured `_SkillPlugin` instance ready for registration with the
        Encre Agent plugin system.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-skill-creator."""

    name = 'ea-skill-skill-creator'
    display_name = 'Skill Creator'
    icon = 'package-plus'
    category = 'dev'
