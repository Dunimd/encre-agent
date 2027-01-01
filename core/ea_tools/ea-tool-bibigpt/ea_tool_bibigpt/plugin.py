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

__doc__ = """Plugin manifest and factory for the ``ea-tool-bibigpt`` CLI tool.

The package is a CLI-backed skill plugin: it ships the ``bibigpt`` skill and
drives the official BibiGPT CLI (``bibi``) to summarize videos, audio, and
podcasts, extract timestamped transcripts/subtitles, produce chapter
summaries, and inspect account quota. Activation bootstraps BibiGPT Desktop
(which ships ``bibi``) when the binary is missing, and the declarative ``auth``
contract handles browser OAuth login or API-token login through the shared
plugin configuration card.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

__all__ = ["create_plugin"]

#: Platform-specific install steps for BibiGPT Desktop, which ships ``bibi``.
#: Each step is filtered by host platform and only runs when ``bibi`` is
#: missing from PATH. Commands follow the official download page
#: https://bibigpt.co/en/apps/desktop and https://bibigpt.co/download/desktop.
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:bibi",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "BibiGPT",
            "--source",
            "winget",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 600,
    },
    {
        "when": "bin_missing:bibi",
        "platforms": ["darwin"],
        "command": ["brew", "install", "--cask", "bibigpt"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:bibi",
        "platforms": ["linux"],
        "command": ["sh", "-c", "curl -fsSL https://bibigpt.co/install.sh | bash"],
        "timeout": 900,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the BibiGPT plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for the BibiGPT CLI (``bibi``)."""

    name = "ea-tool-bibigpt"
    display_name = "BibiGPT"
    icon = "assets/icon.svg"
    category = "research"
    version = "0.5.1"
    description = (
        "BibiGPT CLI (bibi): summarize videos, audio, podcasts and local media "
        "from YouTube, Bilibili, Xiaohongshu, Douyin, TikTok, podcasts and 30+ "
        "platforms; extract timestamped transcripts/subtitles, chapter-by-chapter "
        "summaries, JSON output and account quota through the terminal."
    )
    author = "BibiGPT"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    homepage = "https://bibigpt.co/"
    docs = "https://bibigpt.co/en/agent"
    tags = [
        "system-default",
        "tool",
        "research",
        "bibigpt",
        "bibi",
        "bibi-cli",
        "cli",
        "video",
        "audio",
        "podcast",
        "summarizer",
        "summary",
        "transcript",
        "subtitle",
        "chapters",
        "youtube",
        "bilibili",
        "xiaohongshu",
        "douyin",
        "tiktok",
    ]
    requires_bins = ["bibi"]
    bootstrap = _BOOTSTRAP
    skill_name = "bibigpt"
    provides_skills = ["bibigpt"]
    #: In-Encre login contract shared by every CLI plugin: browser OAuth
    #: (``bibi auth login``) or an API token from
    #: https://bibigpt.co/user/integration stored through
    #: ``bibi auth set-token <TOKEN>`` and injected as ``BIBI_API_TOKEN`` for
    #: sandboxed CLI runs.
    auth = {
        "kind": "cli",
        "title": "BibiGPT",
        "description": "Sign in so the bibi CLI can summarize videos, audio, and podcasts.",
        "methods": [
            {
                "id": "browser",
                "kind": "device",
                "label": "Sign in with a browser",
                "label_key": "pluginAuth.browserLogin",
                "command": ["bibi", "auth", "login"],
                "timeout": 300,
            },
            {
                "id": "token",
                "kind": "fields",
                "label": "Paste an access token",
                "label_key": "pluginAuth.tokenLogin",
                "fields": [
                    {
                        "key": "token",
                        "label": "API Token",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "env": "BIBI_API_TOKEN",
                        "placeholder": "BibiGPT API token",
                    },
                ],
                "apply": [
                    {
                        "command": ["bibi", "auth", "set-token", "{token}"],
                        "timeout": 60,
                    },
                ],
            },
        ],
        "env": {"BIBI_API_TOKEN": "{token}"},
        "status": {
            "command": ["bibi", "auth", "check"],
            "timeout": 10,
            "ok_codes": [0],
        },
    }
    #: Real capabilities of the BibiGPT CLI, enforced by the OS sandbox when
    #: the terminal runs ``bibi``: BibiGPT endpoints and mirror hosts, a local
    #: OAuth callback listener, the CLI/desktop config directories on every
    #: platform, the ``bibi`` executable, and the environment it reads. Auth
    #: values are filtered through this allow-list before spawn.
    resources = {
        "network": [
            "bibigpt.co",
            "*.bibigpt.co",
            "*.chatvid.ai",
        ],
        "network_listen": ["127.0.0.1:*"],
        "file_read": [
            "~/.bibigpt/**",
            "~/.bibi/**",
            "~/.config/bibigpt/**",
            "~/.config/bibi/**",
            "~/.config/BibiGPT/**",
            "~/Library/Application Support/BibiGPT/**",
            "~/Library/Application Support/co.bibigpt.desktop/**",
            "~/AppData/Roaming/BibiGPT/**",
            "~/AppData/Local/BibiGPT/**",
            "~/AppData/Local/co.bibigpt.desktop/**",
        ],
        "file_write": [
            "~/.bibigpt/**",
            "~/.bibi/**",
            "~/.config/bibigpt/**",
            "~/.config/bibi/**",
            "~/.config/BibiGPT/**",
            "~/Library/Application Support/BibiGPT/**",
            "~/Library/Application Support/co.bibigpt.desktop/**",
            "~/AppData/Roaming/BibiGPT/**",
            "~/AppData/Local/BibiGPT/**",
            "~/AppData/Local/co.bibigpt.desktop/**",
        ],
        "process_spawn": ["bibi"],
        "environment": [
            "BIBI_API_TOKEN",
            "PATH",
            "HOME",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "TEMP",
            "TMP",
            "SYSTEMROOT",
            "COMSPEC",
            "XDG_CONFIG_HOME",
            "XDG_DATA_HOME",
            "XDG_CACHE_HOME",
            "LANG",
            "LC_ALL",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "NO_PROXY",
            "SSL_CERT_FILE",
        ],
    }
