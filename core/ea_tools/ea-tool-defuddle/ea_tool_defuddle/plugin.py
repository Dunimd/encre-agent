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

__doc__ = """EA defuddle skill plugin.

This plugin registers the ``defuddle`` skill with the Encre Agent plugin system.
The skill drives the Defuddle CLI, which extracts the readable main content and
structured metadata from web pages, stripping navigation and boilerplate so the
agent can quote or summarize an article without dragging along irrelevant chrome.

Activation checks ``requires_bins`` for the ``defuddle`` binary and runs the
``bootstrap`` step (``npm install -g defuddle``) when it is missing.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:defuddle",
        "command": ["npm", "install", "-g", "defuddle"],
        "timeout": 600,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the plugin instance.

    This is the entry point the plugin loader calls to instantiate the tool.
    A new ``_SkillPlugin`` is created on every call so the loader can treat the
    result as an isolated, reusable plugin object.

    Returns:
        An ``EncrePlugin`` that exposes the defuddle skill.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-tool-defuddle."""

    name = 'ea-tool-defuddle'
    display_name = 'Defuddle'
    icon = 'filter'
    category = 'web'
    requires_bins = ['defuddle']
    bootstrap = _BOOTSTRAP
