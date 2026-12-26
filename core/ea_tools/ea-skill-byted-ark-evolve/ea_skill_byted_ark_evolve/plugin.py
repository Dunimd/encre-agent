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

"""Plugin definition for the *byted-ark-evolve* EA skill.

The Encre Agent plugin loader discovers this skill by importing this module and
calling :func:`create_plugin`. The factory returns a configured
:class:`_SkillPlugin`, whose behaviour is carried entirely by the class-level
``manifest`` attribute: it advertises the skill identity, packaging metadata,
the runtime skill identifiers it provides, and the activation/permission
settings the host applies on load.

``manifest`` is a class attribute rather than a value built in ``__init__`` so
the plugin market can inspect it (and build its offline index) without
instantiating the plugin.
"""

from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Instantiate the byted-ark-evolve skill plugin.

    This is the single public entry point the host plugin loader calls. It is
    stateless: all behavioural detail lives in the ``_SkillPlugin.manifest``
    class attribute, so every call returns a fresh, identically configured
    instance.

    Returns:
        A configured :class:`EncrePlugin` instance ready for registration.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-byted-ark-evolve."""

    name = 'ea-skill-byted-ark-evolve'
    display_name = 'Byted Ark Evolve'
    category = 'ai'
