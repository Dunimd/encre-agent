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

"""Plugin registration for the ea-skill-aws-infra skill.

Defines the ``_SkillPlugin`` class, which extends ``EncrePlugin`` to declare
the skill's manifest metadata (identity, dependencies, capabilities, safety
tier) and the ``provides_skills`` declaration that marks this package as the
provider of the ``aws-infra`` skill surface.

``create_plugin`` is the loader entry point: it returns a fully configured
plugin instance without exposing the internal ``_SkillPlugin`` class.
"""

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    return _SkillPlugin()


class _SkillPlugin(EncrePlugin):
    manifest = PluginManifest(
        name="ea-skill-aws-infra",
        display_name="AWS Infra",
        icon="assets/icon.svg",
        version="0.5.1",
        description="EA (Encre Agent) system-default skill: aws-infra.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "skill", "cloud"],
        provides_skills=["aws-infra"],
        activation_events=[],
        permissions=[],
    )
