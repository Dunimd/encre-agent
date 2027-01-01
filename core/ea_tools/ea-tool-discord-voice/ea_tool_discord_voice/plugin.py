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
replies and resample inbound audio).  FFmpeg itself only distributes source
code, so no automatic installer is attempted; users install a build from the
official download page (platform builds linked there).
"""


from encre.pluginapi import SkillPlugin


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
    author = 'Discord'
    co_authors = ['Dunimd Team <dunimd@outlook.com>']
    display_name = 'Discord Voice'
    category = 'comms'
    version = '0.5.1'
    description = (
        'Discord voice channels with Encre Agent: join or leave a channel, switch '
        'voice reply modes (voice messages, TTS all, off), tune the ambient/speech '
        'mixer, and troubleshoot the ffmpeg, Opus and DAVE audio path.'
    )
    homepage = 'https://discord.com'
    docs = 'https://discord.dev/topics/voice-connections'
    tags = [
        'system-default',
        'tool',
        'comms',
        'discord',
        'discord-voice',
        'voice',
        'tts',
        'ffmpeg',
        'audio',
        'mixer',
        'voice-chat',
    ]
    requires_bins = ['ffmpeg']
    #: FFmpeg is a local audio CLI: the Discord connector decodes and resamples
    #: audio in the session workspace (implicit in the terminal sandbox); it
    #: needs the binary plus standard runtime temp/PATH environment variables.
    resources = {
        'process_spawn': ['ffmpeg'],
        'environment': [
            'PATH',
            'HOME',
            'USERPROFILE',
            'TEMP',
            'TMP',
            'SYSTEMROOT',
            'COMSPEC',
        ],
    }
