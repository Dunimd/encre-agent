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

__doc__ = """EA IGA Pages CLI plugin.

Registers the ``iga-pages`` skill and drives the official Volcengine IGA CLI
(``iga``) for Pages and Agents projects: init, link, dev, build, deploy,
preview, inspect, logs, environment variables and integrations. Activation
bootstraps ``@iga-pages/cli`` from npm when ``iga`` is missing.

Authentication follows the official IGA CLI contract: browser OAuth via
``iga login``, device authorization via ``iga login --remote``, or a Volcengine
IAM Access Key pair via ``iga login --accessKey --secretKey``. Credentials are
stored by the CLI in ``~/.iga/auth.json``; ``iga whoami`` reports the current
account and ``iga logout`` removes the saved credentials.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

__all__ = ["create_plugin"]

#: Official IGA Pages CLI installation:
#: https://docs.volcengine.com/docs/station-wide-acceleration/iga-pages-cli-guide?lang=zh
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:iga",
        "command": ["npm", "install", "-g", "@iga-pages/cli"],
        "timeout": 600,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the IGA Pages plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for the Volcengine IGA Pages CLI (``iga``)."""

    name = "ea-tool-iga-pages"
    display_name = "IGA Pages"
    icon = "assets/icon.svg"
    category = "cloud"
    version = "0.5.1"
    author = "Volcengine"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    description = (
        "IGA Pages CLI (iga): deploy and manage websites, full-stack web apps, "
        "APIs and AI agents on Volcengine IGA Pages; pages/agents init, link, "
        "dev, build, deploy, preview, inspect, logs, env and integrations."
    )
    homepage = "https://docs.volcengine.com/docs/station-wide-acceleration/iga-pages-cli-guide?lang=zh"
    docs = "https://docs.volcengine.com/docs/station-wide-acceleration/iga-pages-cli-guide?lang=zh"
    tags = [
        "system-default",
        "tool",
        "cloud",
        "iga",
        "iga-pages",
        "iga-pages-cli",
        "iga-cli",
        "volcengine",
        "volcengine-iga",
        "dcdn",
        "pages",
        "agents",
        "cli",
        "deploy",
        "deployment",
        "hosting",
        "frontend",
        "full-stack",
        "web",
        "static-site",
    ]
    requires_bins = ["iga"]
    bootstrap = _BOOTSTRAP
    skill_name = "iga-pages"
    provides_skills = ["iga-pages"]
    #: In-Encre login contract shared by every CLI plugin: browser OAuth
    #: (``iga login``), remote device-code authorization (``iga login
    #: --remote``) or an IAM Access Key pair (``iga login --accessKey --secretKey``).
    #: The CLI saves credentials in ``~/.iga/auth.json``; status reads that local
    #: file first so a signed-in host is recognized even when the network is
    #: unavailable, then falls back to ``iga whoami``. ``iga logout`` removes
    #: the stored credentials.
    auth = {
        "kind": "cli",
        "title": "IGA Pages",
        "description": ("Sign in to Volcengine IGA Pages so the iga CLI can deploy and manage your Pages and Agents projects."),
        "methods": [
            {
                "id": "browser",
                "kind": "device",
                "label": "Sign in with a browser",
                "label_key": "pluginAuth.browserLogin",
                "command": ["iga", "login"],
                "timeout": 300,
                "url_pattern": r"visit:\s*(https://\S+)",
            },
            {
                "id": "device",
                "kind": "device",
                "label": "Use a device code",
                "command": ["iga", "login", "--remote"],
                "timeout": 360,
                "code_pattern": r"Code:\s*(\S+)",
                "url_pattern": r"URL:\s*(https://\S+)",
            },
            {
                "id": "access_key",
                "kind": "fields",
                "label": "Access Key / Secret Key",
                "description": ("Use a Volcengine IAM Access Key pair for unattended or CI authentication."),
                "fields": [
                    {
                        "key": "access_key",
                        "label": "Access Key ID",
                        "type": "text",
                        "required": True,
                        "secret": False,
                        "placeholder": "Volcengine Access Key ID",
                    },
                    {
                        "key": "secret_key",
                        "label": "Secret Access Key",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "placeholder": "Volcengine Secret Access Key",
                    },
                ],
                "apply": [
                    {
                        "command": [
                            "iga",
                            "login",
                            "--accessKey",
                            "{access_key}",
                            "--secretKey",
                            "{secret_key}",
                        ],
                        "timeout": 60,
                    },
                ],
            },
        ],
        "status": {
            "command": ["iga", "whoami"],
            "timeout": 10,
            "ok_codes": [0],
            "account_pattern": r"Account Name:\s*(\S+)",
            # iga whoami calls STS GetCallerIdentity, which fails on an
            # offline/VPN-less host even when the local login is valid.  The
            # CLI's own auth file is the primary evidence; iga logout removes it.
            "local_files": ["~/.iga/auth.json"],
        },
        "logout": [
            {
                "command": ["iga", "logout"],
                "timeout": 30,
            },
        ],
    }
    #: Real capabilities of the IGA CLI, enforced by the OS sandbox when the
    #: terminal runs ``iga``: Volcengine IAM/STS/OpenAPI/OAuth endpoints, local
    #: dev and OAuth listeners, the CLI auth file and Node package-manager
    #: caches, ``iga`` and the runtime helpers it spawns, and the environment
    #: it reads.
    resources = {
        "network": [
            "console.volcengine.com",
            "signin.volcengine.com",
            "open.volcengineapi.com",
            "iam.volcengineapi.com",
            "sts.volcengineapi.com",
        ],
        "network_listen": ["127.0.0.1:*"],
        "file_read": [
            "~/.iga/**",
            "~/.npm/**",
            "~/.cache/**",
            "~/.local/share/pnpm/**",
            "~/.yarn/**",
            "~/AppData/Local/npm-cache/**",
            "~/AppData/Local/pnpm/**",
            "~/AppData/Local/Yarn/**",
        ],
        "file_write": [
            "~/.iga/**",
            "~/.npm/**",
            "~/.cache/**",
            "~/.local/share/pnpm/**",
            "~/.yarn/**",
            "~/AppData/Local/npm-cache/**",
            "~/AppData/Local/pnpm/**",
            "~/AppData/Local/Yarn/**",
        ],
        "process_spawn": ["iga", "node", "npm", "npx", "pnpm", "yarn", "git"],
        "environment": [
            "IGA_PAGES_TELEMETRY_DISABLED",
            "IGA_AUTH_KEY",
            "CI",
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
            "NO_COLOR",
            "TERM",
        ],
    }
