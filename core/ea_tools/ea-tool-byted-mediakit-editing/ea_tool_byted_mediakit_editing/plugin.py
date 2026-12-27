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

"""Manifest and factory for the ea-tool-byted-mediakit-editing system-default tool.

The plugin loader calls ``create_plugin()`` at import time to obtain an
``EncrePlugin`` instance whose ``manifest`` describes what the skill
provides (name, tags, provided skills, dependencies, engine constraints).
Keeping the manifest next to the factory keeps each skill self-contained
and lets CI validate the plugin catalog without loading the skill's
runtime code.

The ``tier="system-default"`` tag marks this skill as one of the base
capabilities shipped with the Encre Agent distribution; ``source=BUNDLED``
means the payload is included in the wheel rather than fetched from the
remote plugin registry at runtime.
"""

from __future__ import annotations

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Instantiate and return the skill's plugin object.

    The factory shape (function returning an ``EncrePlugin``) is what the
    loader expects; every ``create_plugin`` symbol across the tree
    follows this contract so the loader can iterate uniformly without
    reflection.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-tool-byted-mediakit-editing."""

    name = 'ea-tool-byted-mediakit-editing'
    display_name = 'Byted Mediakit Editing'
    category = 'media'
    requires_bins = ['mediakit-cli']
    bootstrap = [
        {
            'when': 'bin_missing:mediakit-cli',
            'command': ['npm', 'install', '-g', '@volcengine/mediakit-cli'],
            'timeout': 600,
        },
    ]
