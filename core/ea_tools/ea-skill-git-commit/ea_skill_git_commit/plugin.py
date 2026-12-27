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

"""Plugin definition for the ``ea-skill-git-commit`` skill.

This module provides the plugin manifest and factory function that the Encre
Agent plugin system uses to register the "git-commit" skill. The skill itself is
packaged as data (SKILL.md, helper scripts, etc.) under the ``skills/``
directory and is discovered at runtime by the Encre Agent Harness when a session
activates this plugin. The manifest declared below serves as the contract between
this plugin and the harness: it declares metadata, dependency requirements, and
activation behaviour that the plugin registry uses for discovery, UI rendering,
and policy enforcement.

The skill drives the external ``git`` CLI: activation checks ``requires_bins``
and, when ``git`` is missing, runs the platform install step declared in
``bootstrap``.
"""

from typing import Any

from encre.pluginapi import SkillPlugin

_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:git",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "--id",
            "Git.Git",
            "--exact",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 600,
    },
    {
        "when": "bin_missing:git",
        "platforms": ["darwin"],
        "command": ["brew", "install", "git"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:git",
        "platforms": ["linux"],
        "command": [
            "sh",
            "-c",
            (
                "if command -v apt-get >/dev/null 2>&1; then "
                "sudo apt-get update -y && sudo apt-get install -y git; "
                "elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y git; "
                "elif command -v pacman >/dev/null 2>&1; then sudo pacman -S --noconfirm git; "
                "else echo 'no supported package manager for git' >&2; exit 1; fi"
            ),
        ],
        "timeout": 900,
    },
]


def create_plugin() -> SkillPlugin:
    """Return a new instance of the git-commit skill plugin.

    This factory function is the entry point that the Encre Agent plugin loader
    calls to instantiate the plugin. It creates and returns a
    :class:`_SkillPlugin` object whose ``manifest`` attribute describes the
    skill's identity, version, source tier, and engine compatibility constraints.

    Returns:
        An :class:`EncrePlugin` instance configured with the git-commit manifest.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-git-commit."""

    name = 'ea-skill-git-commit'
    display_name = 'Git Commit'
    description = (
        'Conventional Commits workflow: analyze the diff, stage files and '
        'create standardized git commits with the git CLI.'
    )
    category = 'dev'
    requires_bins = ['git']
    bootstrap = _BOOTSTRAP
