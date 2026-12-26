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

"""
Plugin manifest and factory for the byted-ark-trainer skill.

This module declares how the ByteDance Volcano Ark training skill plugs into
Encre Agent. The skill bundles CLI-based tooling for managing training jobs,
foundation models, inference endpoints, and evaluation pipelines on the
Volcengine ARK platform.

``_SkillPlugin`` carries a leading underscore because it is an
implementation detail: callers must obtain instances through
``create_plugin()`` rather than constructing the class themselves.
"""

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """
    Construct the plugin instance handed to the Encre Agent plugin loader.

    This factory is the sole construction path the loader uses: it calls
    ``create_plugin()`` and then registers the returned `EncrePlugin`
    together with the manifest declared on its class.

    Returns:
        A new ``_SkillPlugin`` instance carrying its class-level ``manifest``.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-byted-ark-trainer."""

    name = 'ea-skill-byted-ark-trainer'
    display_name = 'Byted Ark Trainer'
    category = 'ai'
