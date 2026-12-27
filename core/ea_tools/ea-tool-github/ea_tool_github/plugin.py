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

"""Plugin manifest and factory for the ``ea-tool-github`` system-default tool.

The package is a CLI-backed tool: it ships the ``github`` skill (a complete
``gh`` command reference) and declares the official GitHub CLI as a required
binary. Activation bootstraps ``gh`` when it is missing, so every GitHub
workflow — repositories, issues, pull requests, Actions, projects, releases,
gists, search and raw API calls — runs through one unified CLI surface.
"""

from __future__ import annotations

from typing import Any

from encre.pluginapi import EncrePlugin, SkillPlugin

__all__ = ["create_plugin"]

#: Platform-specific install steps for the official GitHub CLI. Each step is
#: filtered by host platform and only runs when ``gh`` is not already on PATH.
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:gh",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "--id",
            "GitHub.cli",
            "--exact",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 600,
    },
    {
        "when": "bin_missing:gh",
        "platforms": ["darwin"],
        "command": ["brew", "install", "gh"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:gh",
        "platforms": ["linux"],
        "command": [
            "sh",
            "-c",
            (
                "if command -v apt-get >/dev/null 2>&1; then "
                "sudo apt-get update -y && sudo apt-get install -y gh; "
                "elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y gh; "
                "elif command -v pacman >/dev/null 2>&1; then sudo pacman -S --noconfirm github-cli; "
                "else echo 'no supported package manager for gh' >&2; exit 1; fi"
            ),
        ],
        "timeout": 900,
    },
]


def create_plugin() -> EncrePlugin:
    """Build a fresh :class:`_GitHubPlugin` instance for the harness to register."""
    return _GitHubPlugin()


class _GitHubPlugin(SkillPlugin):
    """SkillPlugin registration for the unified ``ea-tool-github`` CLI tool."""

    name = "ea-tool-github"
    display_name = "GitHub"
    icon = "assets/icon.svg"
    description = (
        "GitHub CLI (gh) — repositories, issues, pull requests, Actions, "
        "projects, releases, gists and API workflows."
    )
    category = "dev"
    version = "0.5.1"
    author = "GitHub"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    tags = ["system-default", "tool", "dev"]
    requires_bins = ["gh"]
    bootstrap = _BOOTSTRAP
    env = {"GH_PROMPT_DISABLED": "1"}
    #: Real capabilities of the GitHub CLI, enforced by the OS sandbox when
    #: the terminal runs ``gh``: GitHub endpoints + loopback OAuth listener,
    #: any repo the user runs gh in plus its config/cache/state files, the
    #: runtime helpers it spawns (gh itself, git, ssh), and the env it reads.
    #: Toggling a row off in plugin settings removes that grant before spawn;
    #: toggling ``process_spawn`` off refuses the ``gh`` command outright.
    resources = {
        "network": [
            "api.github.com",
            "github.com",
            "*.github.com",
            "*.githubusercontent.com",
            "*.githubassets.com",
        ],
        "network_listen": ["127.0.0.1:*"],
        "file_read": [
            "~/.config/gh/**",
            "~/.cache/gh/**",
            "~/Library/Caches/gh/**",
            "~/AppData/Roaming/GitHub CLI/**",
            "~/AppData/Local/GitHub CLI/**",
            "~/.config/git/**",
            "~/.gitconfig",
        ],
        "file_write": [
            "~/.config/gh/**",
            "~/.cache/gh/**",
            "~/Library/Caches/gh/**",
            "~/.local/state/gh/**",
            "~/AppData/Roaming/GitHub CLI/**",
            "~/AppData/Local/GitHub CLI/**",
            "~/.config/git/**",
            "~/.gitconfig",
        ],
        "process_spawn": ["gh", "git", "ssh"],
        "environment": [
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "GH_ENTERPRISE_TOKEN",
            "GH_HOST",
            "GH_REPO",
            "GH_CONFIG_DIR",
            "GH_PROMPT_DISABLED",
            "XDG_CONFIG_HOME",
            "HOME",
            "PATH",
            "SSH_AUTH_SOCK",
        ],
    }
