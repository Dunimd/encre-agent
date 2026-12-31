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


__doc__ = """Product-layer persona wiring.

The harness only owns the persona injection seams
(:func:`encre.kernel.services.set_persona_provider`,
:func:`encre.kernel.services.set_profile_provider`).  This module supplies the
concrete encrypted implementations plugged into those seams: the agent
identity files (:class:`encre.soul.system.EncreSoulSystem`) and the user
profile (:class:`encre.profile.system.EncreProfileSystem`).

Product entry points call :func:`install_persona_provider` once, before any
agent is constructed, so the harness default remains "no persona, nothing
written to disk".
"""
from typing import Any

from encre import set_persona_provider, set_profile_provider
from encre_agent.profile.system import EncreProfileSystem
from encre_agent.soul.system import EncreSoulSystem


def _build_persona(memory_dir: str | None = None) -> tuple[Any, Any]:
    """Build a loaded profile system and soul system pair for one agent.

    Args:
        memory_dir: Directory holding the user profile documents.  When
            omitted, ``<data_dir>/memory`` is used.

    Returns:
        ``(profile, soul)`` where the profile is loaded from *memory_dir* and
        the soul has its default identity files created and loaded.
    """
    if memory_dir is None:
        memory_dir = "memory"
    profile = EncreProfileSystem(memory_dir)
    profile.load()
    soul = EncreSoulSystem()
    soul.ensure_defaults()
    soul.load()
    return profile, soul


def install_persona_provider() -> None:
    """Register the product persona/profile factories with the harness.

    The persona factory builds both systems for an agent, while the profile
    factory constructs a standalone
    :class:`EncreProfileSystem` rooted at a given directory.

    Idempotent: the product entry points may import each other, so calling
    this more than once simply re-registers the same factories.
    """
    set_persona_provider(_build_persona)
    set_profile_provider(lambda memory_dir: EncreProfileSystem(memory_dir))
