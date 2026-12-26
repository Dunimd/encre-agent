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

"""Plugin definition for the ``ea-skill-gsap-scrolltrigger`` skill.

This module provides the plugin manifest and factory function that the Encre
Agent plugin system uses to register the "gsap-scrolltrigger" skill. The skill
itself is packaged as data (SKILL.md, helper scripts, etc.) under the
``skills/`` directory and is discovered at runtime by the Encre Agent Harness
when a session activates this plugin. The manifest declared below serves as the
contract between this plugin and the harness: it declares metadata, dependency
requirements, and activation behaviour that the plugin registry uses for
discovery, UI rendering, and policy enforcement.
"""

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Return a new instance of the gsap-scrolltrigger skill plugin.

    This factory function is the entry point that the Encre Agent plugin loader
    calls to instantiate the plugin. It creates and returns a
    :class:`_SkillPlugin` object whose ``manifest`` attribute describes the
    skill's identity, version, source tier, and engine compatibility constraints.

    Returns:
        An :class:`EncrePlugin` instance configured with the gsap-scrolltrigger
        manifest.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-gsap-scrolltrigger."""

    name = 'ea-skill-gsap-scrolltrigger'
    display_name = 'Gsap Scrolltrigger'
    category = 'web'
