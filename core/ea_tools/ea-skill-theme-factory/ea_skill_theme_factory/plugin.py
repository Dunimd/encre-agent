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

"""EA theme-factory skill plugin.

Registers the bundled theme-factory skill. This is a system-default
skill: it ships with the product and is always available, so users can
generate and apply design themes without an extra install step.
"""

from __future__ import annotations

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Build and return the theme-factory skill plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-theme-factory."""

    name = 'ea-skill-theme-factory'
    display_name = 'Theme Factory'
    icon = 'paintbrush'
    category = 'web'
