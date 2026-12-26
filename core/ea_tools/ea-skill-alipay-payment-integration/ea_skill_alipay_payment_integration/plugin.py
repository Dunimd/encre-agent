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

"""Plugin definition for the *alipay-payment-integration* system-default skill.

The plugin loader probes the distribution for a top-level
:func:`create_plugin` callable. When called, the factory returns a
fresh instance of :class:`_SkillPlugin`, whose ``manifest`` class
attribute declares the plugin's identity and the skills it advertises
to the harness.

The manifest is what the desktop market UI, the CLI, and the runtime
activation engine read. The ``provides_skills`` field registers the
``alipay-payment-integration`` skill name with the harness's skills
registry, which is what makes the skill available to the agent at
runtime.
"""

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Construct a fresh instance of this plugin.

    Called by the plugin loader exactly once per process. Keeping the
    factory as a function rather than exporting a class lets the
    loader control instantiation timing and lets tests inject a
    ``create_plugin`` stub without mutating module-level singletons.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-alipay-payment-integration."""

    name = 'ea-skill-alipay-payment-integration'
    display_name = 'Alipay Payment Integration'
    category = 'finance'
