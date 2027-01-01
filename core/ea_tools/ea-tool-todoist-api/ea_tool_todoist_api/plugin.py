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

__doc__ = """EA Todoist CLI tool plugin.

Registers the ``todoist-api`` skill and drives the official Todoist CLI
(``td``) for tasks, projects, sections, labels, comments, reminders, filters and
completed history. Activation bootstraps ``@todoist/cli`` from npm when ``td``
is missing.

Authentication follows the official Todoist CLI contract: browser OAuth via
``td auth login`` or a personal API token through ``td auth token`` /
``TODOIST_API_TOKEN``. The legacy npm package ``@doist/todoist-cli`` is
deprecated by Todoist; the manifest installs the current ``@todoist/cli``
package that provides the same ``td`` binary.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

__all__ = ["create_plugin"]

#: Official Todoist CLI installation: https://www.todoist.com/cli and
#: https://github.com/todoist/todoist-cli#installation
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:td",
        "command": ["npm", "install", "-g", "@todoist/cli"],
        "timeout": 600,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the Todoist plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for the Todoist CLI (``td``)."""

    name = "ea-tool-todoist-api"
    display_name = "Todoist"
    icon = "assets/icon.svg"
    category = "office"
    version = "0.5.1"
    author = "Todoist"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    description = (
        "Todoist CLI (td): create and manage tasks, projects, sections, labels, "
        "comments, reminders, filters and completed history. Supports JSON and "
        "NDJSON output for agent workflows."
    )
    homepage = "https://www.todoist.com/cli"
    docs = "https://github.com/todoist/todoist-cli#readme"
    tags = [
        "system-default",
        "tool",
        "office",
        "todoist",
        "todoist-api",
        "todoist-cli",
        "td",
        "cli",
        "tasks",
        "projects",
        "productivity",
        "task-management",
        "gtd",
    ]
    requires_bins = ["td"]
    bootstrap = _BOOTSTRAP
    skill_name = "todoist-api"
    provides_skills = ["todoist-api"]
    #: In-Encre login contract shared by every CLI plugin: either finish the
    #: official ``td auth login`` browser OAuth flow, or paste a Todoist API
    #: token (Settings > Integrations > Developer) stored through
    #: ``td auth token`` and injected as ``TODOIST_API_TOKEN`` for sandboxed
    #: CLI runs. ``td auth status`` reports authenticated + read-only mode;
    #: ``td auth logout`` removes the saved token and auth metadata.
    auth = {
        "kind": "cli",
        "title": "Todoist",
        "description": "Sign in so the td CLI can read and manage your Todoist tasks and projects.",
        "methods": [
            {
                "id": "browser",
                "kind": "device",
                "label": "Sign in with a browser",
                "label_key": "pluginAuth.browserLogin",
                "command": ["td", "auth", "login"],
                "timeout": 300,
            },
            {
                "id": "token",
                "kind": "fields",
                "label": "Paste an API token",
                "label_key": "pluginAuth.tokenLogin",
                "fields": [
                    {
                        "key": "token",
                        "label": "API Token",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "env": "TODOIST_API_TOKEN",
                        "placeholder": "Todoist API token",
                    },
                ],
                "apply": [
                    {
                        "command": ["td", "auth", "token", "{token}"],
                        "timeout": 60,
                    },
                ],
            },
        ],
        "env": {"TODOIST_API_TOKEN": "{token}"},
        "status": {
            "command": ["td", "auth", "status"],
            "timeout": 10,
            "ok_codes": [0],
        },
        "logout": [
            {
                "command": ["td", "auth", "logout"],
                "timeout": 60,
            },
        ],
    }
    #: Real capabilities of the Todoist CLI, enforced by the OS sandbox when
    #: the terminal runs ``td``: Todoist/Doist API + OAuth hosts, the loopback
    #: OAuth callback listener, the CLI config/cache directories, ``td`` and
    #: its ``td-*`` extensions plus the Node runtime, and the environment it
    #: reads. Auth values are filtered through this allow-list before spawn.
    resources = {
        "network": [
            "todoist.com",
            "*.todoist.com",
            "*.doist.com",
        ],
        "network_listen": ["127.0.0.1:*"],
        "file_read": [
            "~/.config/todoist-cli/**",
            "~/Library/Application Support/todoist-cli/**",
            "~/AppData/Roaming/todoist-cli/**",
            "~/AppData/Local/todoist-cli/**",
        ],
        "file_write": [
            "~/.config/todoist-cli/**",
            "~/Library/Application Support/todoist-cli/**",
            "~/AppData/Roaming/todoist-cli/**",
            "~/AppData/Local/todoist-cli/**",
        ],
        "process_spawn": ["td", "td-*", "node"],
        "environment": [
            "TODOIST_API_TOKEN",
            "TD_ACCESSIBLE",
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
            "NODE_EXTRA_CA_CERTS",
            "SSL_CERT_FILE",
        ],
    }
