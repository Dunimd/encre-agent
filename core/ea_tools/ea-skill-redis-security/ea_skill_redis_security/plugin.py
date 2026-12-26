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

"""EA redis-security skill plugin.

Registers the bundled redis-security skill. This is a system-default
skill: it ships with the product and is always available, so users can
harden Redis deployments (ACLs, TLS, protection) without an extra
install step.
"""

from __future__ import annotations

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Build and return the redis-security skill plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-redis-security."""

    name = 'ea-skill-redis-security'
    display_name = 'Redis Security'
    category = 'data'
