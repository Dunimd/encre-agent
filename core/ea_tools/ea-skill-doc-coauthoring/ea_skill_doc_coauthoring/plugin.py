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

"""Doc Coauthoring skill plugin for Encre Agent.

This module declares a *system-default* Encre plugin that advertises the
``doc-coauthoring`` skill. The host does not import skill implementations
dynamically here; instead it reads the :class:`PluginManifest` embedded on
the plugin class and uses the ``provides_skills`` list to route incoming
requests to the skill payloads that live under this package's ``skills/``
directory.

Kept deliberately free of I/O at import time: the manifest is a static
data structure so that scanning the plugin catalog is a pure attribute
read, not a filesystem traversal.
"""

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Instantiate the doc-coauthoring plugin.

    Returns a fresh :class:`_SkillPlugin` instance each call so that the
    host can register the plugin per-session without sharing mutable state
    between independent Encre Agent processes.

    :returns: A configured :class:`EncrePlugin` carrying this package's
        manifest.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-doc-coauthoring."""

    name = 'ea-skill-doc-coauthoring'
    display_name = 'Doc Coauthoring'
    icon = 'users'
    category = 'writing'
