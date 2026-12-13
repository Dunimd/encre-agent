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

"""Plugin entry point for ``ea-skill-byted-seedream-image-generate``.

This module defines the plugin object that the Encre Agent plugin loader
instantiates when the user installs (or Encre Agent ships) this skill.
The loader looks for a :func:`create_plugin` factory function here, calls
it, and receives an :class:`EncrePlugin` subclass instance whose
:attr:`manifest` attribute describes everything the loader needs to know
about the plugin.

The plugin itself is a *system-default* skill: it ships inside the Encre
Agent distribution rather than being downloaded from the plugin market on
first use. The ``source=PluginSource.BUNDLED`` and
``tier="system-default"`` fields on the manifest are what tell the loader
to treat it as built-in rather than user-installed.

The skill this plugin provides (``byted-seedream-image-generate``, listed
in ``provides_skills``) is where the actual implementation lives; the
plugin object itself is just the metadata carrier. When the harness
registers this plugin, it walks ``provides_skills`` and looks up each
skill name in the shared skill registry.
"""

from __future__ import annotations

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    """Instantiate and return the byted-seedream-image-generate plugin.

    This is the factory the plugin loader imports and calls. It returns a
    fresh instance of :class:`_SkillPlugin`; the class is defined at module
    level (rather than inside this function) so its manifest is a true class
    attribute, which lets tooling inspect ``_SkillPlugin.manifest`` without
    constructing an instance.

    Returns:
        A new :class:`_SkillPlugin` instance.
    """
    return _SkillPlugin()


class _SkillPlugin(EncrePlugin):
    """Concrete :class:`EncrePlugin` for the byted-seedream-image-generate skill.

    This class is a data-only carrier: it holds the plugin's
    :attr:`manifest` and inherits the loader-facing interface from
    :class:`EncrePlugin`. Subclassing is the extension point the loader
    uses to attach lifecycle behaviour later; the current implementation
    does not override any hooks because the skill registers itself through
    the shared skill registry at import time.

    Attributes:
        manifest: The plugin's metadata descriptor. The important fields
            for the loader are ``name`` (unique plugin identifier),
            ``provides_skills`` (skill names to register), ``source``
            (bundled vs. installed), and ``tier`` (system-default vs.
            user vs. system).
    """

    manifest = PluginManifest(
        # Unique plugin identifier. Must match the PyPI distribution name
        # so the market index can correlate an installed plugin with its
        # catalog entry.
        name="ea-skill-byted-seedream-image-generate",
        display_name="Byted Seedream Image Generate",
        icon="assets/icon.svg",
        version="0.5.1",
        description="EA (Encre Agent) system-default skill: byted-seedream-image-generate.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "skill", "media"],
        provides_skills=["byted-seedream-image-generate"],
        activation_events=[],
        permissions=[],
    )
