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

"""Plugin entry point for ``ea-skill-academic-paper-review``.

This module defines the plugin object that the Encre Agent plugin loader
instantiates when the user installs (or Encre Agent ships) this skill.
The loader looks for a :func:`create_plugin` factory function here,
calls it, and receives an :class:`EncrePlugin` subclass instance whose
:attr:`manifest` attribute describes everything the loader needs to know
about the plugin.

The plugin itself is a *system-default* skill: it ships inside the Encre
Agent distribution rather than being downloaded from the plugin market
on first use. The ``source=PluginSource.BUNDLED`` and
``tier="system-default"`` fields on the manifest are what tell the
loader to treat it as built-in rather than user-installed — that means
it appears in the "Bundled" section of the plugin marketplace UI, and
uninstalling it goes through the different "restore defaults" flow
rather than a plain delete.

The skill this plugin provides (``academic-paper-review``, listed in
``provides_skills``) is where the actual review logic lives; the plugin
object itself is just the metadata carrier. When the harness registers
this plugin, it walks ``provides_skills`` and looks up each skill name
in the shared skill registry.
"""

from __future__ import annotations

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Instantiate and return the academic-paper-review plugin.

    This is the factory the plugin loader imports and calls. It returns
    a fresh instance of :class:`_SkillPlugin`; the class is defined at
    module level (rather than inside this function) so its manifest is
    a true class attribute — that lets callers inspect
    ``_SkillPlugin.manifest`` without constructing an instance, which
    is handy for tooling that lists available plugins without loading
    them.

    Returns:
        A new :class:`_SkillPlugin` instance. The manifest is
        constructed at class definition time, not per call, so
        repeated :func:`create_plugin` invocations return plugins that
        share the same ``PluginManifest`` object — that is intentional
        and safe because :class:`PluginManifest` is immutable.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-academic-paper-review."""

    name = 'ea-skill-academic-paper-review'
    display_name = 'Academic Paper Review'
    icon = 'graduation-cap'
    category = 'research'
