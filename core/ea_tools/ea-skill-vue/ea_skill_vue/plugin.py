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

"""Plugin manifest and factory for the ``ea-skill-vue`` system-default skill.

This module registers the ``vue`` skill, a system-default front-end capability
shipped with Encre Agent that teaches the model how to scaffold and author
Vue applications (components, reactivity, routing, and build tooling). Skill
plugins do not contribute executable tool code; they package a Markdown
instruction set under ``skills/`` that the runtime injects into the model's
context once the ``vue`` skill becomes relevant to a turn. Listing the skill in
``provides_skills`` is what publishes its name to the registry, while
``source=PluginSource.BUNDLED`` marks the plugin as part of the runtime
distribution so the offline plugin market neither installs nor uninstalls it.
"""

from __future__ import annotations

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Build a fresh :class:`_SkillPlugin` instance for the harness to register.

    The harness calls this factory once per loaded plugin and treats the
    returned object as an opaque handle. A new instance is constructed on
    every call rather than caching a module-level singleton so concurrent
    sessions and plugin reloads never share mutable plugin state.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-vue."""

    name = 'ea-skill-vue'
    display_name = 'Vue'
    category = 'web'
