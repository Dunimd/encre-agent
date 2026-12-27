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

"""Plugin registration for the ea-tool-aws-infra tool.

Defines the ``_SkillPlugin`` class, which extends ``SkillPlugin`` to declare
the skill's manifest metadata (identity, dependencies, capabilities, safety
tier) and the ``provides_skills`` declaration that marks this package as the
provider of the ``aws-infra`` skill surface.

The skill drives the official AWS CLI, so the manifest declares ``aws`` in
``requires_bins`` and ships platform bootstrap steps that install it when the
binary is missing on first activation.

``create_plugin`` is the loader entry point: it returns a fully configured
plugin instance without exposing the internal ``_SkillPlugin`` class.
"""

from typing import Any

from encre.pluginapi import SkillPlugin

#: Platform-specific install steps for the official AWS CLI (v2). Each step is
#: filtered by host platform and only runs when ``aws`` is not already on PATH.
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:aws",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "--id",
            "Amazon.AWSCLI",
            "--exact",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 900,
    },
    {
        "when": "bin_missing:aws",
        "platforms": ["darwin"],
        "command": ["brew", "install", "awscli"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:aws",
        "platforms": ["linux"],
        "command": [
            "sh",
            "-c",
            (
                "if command -v apt-get >/dev/null 2>&1; then "
                "sudo apt-get update -y && sudo apt-get install -y awscli; "
                "elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y awscli; "
                "elif command -v pacman >/dev/null 2>&1; then sudo pacman -S --noconfirm aws-cli; "
                "else echo 'no supported package manager for awscli' >&2; exit 1; fi"
            ),
        ],
        "timeout": 900,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the skill plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-tool-aws-infra."""

    name = 'ea-tool-aws-infra'
    author = "Amazon Web Services"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    display_name = 'AWS Infra'
    category = 'cloud'
    requires_bins = ['aws']
    bootstrap = _BOOTSTRAP
