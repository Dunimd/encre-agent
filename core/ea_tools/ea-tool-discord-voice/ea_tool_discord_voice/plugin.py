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

__doc__ = """EA discord-voice skill plugin.

This plugin registers the ``discord-voice`` skill with the Encre Agent plugin
system. Discord voice channel support itself is implemented by the
``ea-connector-discord`` connector; the skill documents that surface — joining
and leaving channels via ``/voice``, voice reply modes, the ambient/speech
mixer settings and the audio stack requirements.

Activation checks ``requires_bins`` for the ``ffmpeg`` binary (used to decode
replies and resample inbound audio) and runs the platform ``bootstrap`` step
when it is missing.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:ffmpeg",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "--id",
            "Gyan.FFmpeg",
            "--exact",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 600,
    },
    {
        "when": "bin_missing:ffmpeg",
        "platforms": ["darwin"],
        "command": ["brew", "install", "ffmpeg"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:ffmpeg",
        "platforms": ["linux"],
        "command": [
            "sh",
            "-c",
            (
                "if command -v apt-get >/dev/null 2>&1; then "
                "sudo apt-get update -y && sudo apt-get install -y ffmpeg; "
                "elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y ffmpeg; "
                "elif command -v pacman >/dev/null 2>&1; then sudo pacman -S --noconfirm ffmpeg; "
                "else echo 'no supported package manager for ffmpeg' >&2; exit 1; fi"
            ),
        ],
        "timeout": 900,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the plugin instance.

    This is the entry point the plugin loader calls to instantiate the tool.
    A new ``_SkillPlugin`` is created on every call so the loader can treat the
    result as an isolated, reusable plugin object.

    Returns:
        An ``EncrePlugin`` that exposes the discord-voice skill.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-tool-discord-voice."""

    name = 'ea-tool-discord-voice'
    display_name = 'Discord Voice'
    category = 'comms'
    requires_bins = ['ffmpeg']
    bootstrap = _BOOTSTRAP
