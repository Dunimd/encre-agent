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

__doc__ = """Plugin entry point for ``ea-tool-bibigpt-skill``.

This module defines the plugin object that the Encre Agent plugin loader
instantiates when the user installs (or Encre Agent ships) this tool.
The loader looks for a :func:`create_plugin` factory function here, calls
it, and receives an :class:`EncrePlugin` subclass instance whose
:attr:`manifest` attribute describes everything the loader needs to know
about the plugin.

The plugin itself is a *system-default* tool: it ships inside the Encre
Agent distribution rather than being downloaded from the plugin market on
first use. The ``source=PluginSource.BUNDLED`` and
``tier="system-default"`` fields on the manifest are what tell the loader
to treat it as built-in rather than user-installed.

The skill this plugin provides (``bibigpt-skill``, listed in
``provides_skills``) is where the actual implementation lives; the plugin
object itself is just the metadata carrier. When the harness registers
this plugin, it walks ``provides_skills`` and looks up each skill name in
the shared skill registry.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

#: Platform-specific install steps for the BibiGPT CLI (``bibi``). Each step is
#: filtered by host platform and only runs when ``bibi`` is not already on PATH.
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:bibi",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "BibiGPT",
            "--source",
            "winget",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 600,
    },
    {
        "when": "bin_missing:bibi",
        "platforms": ["darwin"],
        "command": ["brew", "install", "--cask", "jimmylv/bibigpt/bibigpt"],
        "timeout": 600,
    },
]


def create_plugin() -> SkillPlugin:
    """Instantiate and return the bibigpt-skill plugin.

    This is the factory the plugin loader imports and calls. It returns a
    fresh instance of :class:`_SkillPlugin`; the class is defined at module
    level (rather than inside this function) so its manifest is a true class
    attribute, which lets tooling inspect ``_SkillPlugin.manifest`` without
    constructing an instance.

    Returns:
        A new :class:`_SkillPlugin` instance.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-tool-bibigpt-skill."""

    name = 'ea-tool-bibigpt-skill'
    display_name = 'Bibigpt Skill'
    category = 'research'
    requires_bins = ['bibi']
    bootstrap = _BOOTSTRAP
