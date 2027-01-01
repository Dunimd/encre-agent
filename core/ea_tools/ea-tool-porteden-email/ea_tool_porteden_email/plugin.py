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

__doc__ = """EA PortEden Email CLI plugin.

Registers the ``porteden-email`` skill and drives the official PortEden CLI
(``porteden``) for reading, searching, triaging and sending mail across Gmail,
Outlook and Exchange accounts. Activation bootstraps the ``porteden`` binary
from the official GitHub release (Windows), Homebrew (macOS) or the official
install script (Linux) when missing.

Authentication follows the official PortEden CLI contract: browser device
authorization via ``porteden auth login`` or a PortEden API key via
``porteden auth login --token`` / ``PE_API_KEY``. Credentials are stored by
the CLI in ``~/.config/porteden/credentials.json``; ``porteden auth logout``
revokes and removes them.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

__all__ = ["create_plugin"]

#: Official PortEden Windows release zip installer (the official install.sh
#: explicitly points Windows users at the release .zip, because it ships
#: porteden.exe rather than a Unix binary). Installs per-user and appends the
#: directory to the persisted user PATH so bootstrap's PATH refresh finds it.
_WIN_INSTALL_PS = (
    "$ErrorActionPreference='Stop'; "
    "$arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'amd64' }; "
    "$rel = Invoke-RestMethod -Uri "
    "'https://api.github.com/repos/porteden/cli/releases/latest' "
    "-Headers @{'User-Agent'='Encre-Agent'}; "
    "$asset = $rel.assets | Where-Object { $_.name -like ('*_windows_' + $arch + '.zip') } "
    "| Select-Object -First 1; "
    "if (-not $asset) { throw 'PortEden Windows release asset not found' }; "
    "$base = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } "
    "else { Join-Path $env:USERPROFILE 'AppData\\Local' }; "
    "$dir = Join-Path $base 'Programs\\porteden'; "
    "New-Item -ItemType Directory -Force -Path $dir | Out-Null; "
    "$zip = Join-Path $env:TEMP ('porteden-' + $rel.tag_name + '.zip'); "
    "Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zip -UseBasicParsing; "
    "Expand-Archive -LiteralPath $zip -DestinationPath $dir -Force; "
    "Remove-Item -LiteralPath $zip -Force; "
    "$exe = Join-Path $dir 'porteden.exe'; "
    "if (-not (Test-Path -LiteralPath $exe)) { throw 'porteden.exe missing in archive' }; "
    "$cur = [Environment]::GetEnvironmentVariable('Path', 'User'); "
    "if (-not (($cur -split ';') -contains $dir)) { "
    "$next = if ($cur) { $cur.TrimEnd(';') + ';' + $dir } else { $dir }; "
    "[Environment]::SetEnvironmentVariable('Path', $next, 'User') }"
)

#: Official installation channels per platform:
#: https://porteden.com/docs/cli/ and https://github.com/porteden/cli#installation
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:porteden",
        "platforms": ["win32"],
        "command": [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            _WIN_INSTALL_PS,
        ],
        "timeout": 600,
    },
    {
        "when": "bin_missing:porteden",
        "platforms": ["darwin"],
        "command": ["brew", "install", "porteden/tap/porteden"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:porteden",
        "platforms": ["linux"],
        "command": [
            "sh",
            "-c",
            "curl -fsSL https://raw.githubusercontent.com/porteden/cli/main/install.sh | bash",
        ],
        "timeout": 600,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the PortEden Email plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for the official PortEden CLI (``porteden``)."""

    name = "ea-tool-porteden-email"
    display_name = "PortEden Email"
    icon = "at-sign"
    category = "comms"
    version = "0.5.1"
    author = "PortEden"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    description = (
        "PortEden Email CLI (porteden): securely read, search, triage, send, "
        "reply, forward and organize Gmail, Outlook and Exchange mail; compact "
        "JSON output, filters, threads, labels, profiles and multi-account support."
    )
    homepage = "https://porteden.com/docs/cli/"
    docs = "https://github.com/porteden/cli#readme"
    tags = [
        "system-default",
        "tool",
        "comms",
        "email",
        "mail",
        "porteden",
        "porteden-email",
        "porteden-cli",
        "gmail",
        "outlook",
        "microsoft-365",
        "exchange",
        "cli",
        "inbox",
        "triage",
    ]
    requires_bins = ["porteden"]
    bootstrap = _BOOTSTRAP
    skill_name = "porteden-email"
    provides_skills = ["porteden-email"]
    #: In-Encre login contract shared by every CLI plugin: browser device
    #: authorization or API key login. The CLI writes ``credentials.json`` under
    #: ``~/.config/porteden``; status reads that file first (matching a populated
    #: profile, so an empty post-logout file is not treated as signed in). When
    #: no local credential exists, a read-only authenticated command is probed:
    #: ``porteden auth status`` itself exits 0 even when signed out, so it cannot
    #: prove authentication on its own.
    auth = {
        "kind": "cli",
        "title": "PortEden",
        "description": ("Sign in to PortEden so the porteden CLI can access your connected email accounts."),
        "methods": [
            {
                "id": "browser",
                "kind": "device",
                "label": "Sign in with a browser",
                "label_key": "pluginAuth.browserLogin",
                "command": ["porteden", "auth", "login"],
                "timeout": 300,
                "url_pattern": r"visit:\s*(https://\S+)",
                "code_pattern": r"^\s{4,}([A-Za-z0-9][A-Za-z0-9-]{5,})\s*$",
            },
            {
                "id": "token",
                "kind": "fields",
                "label": "API key",
                "label_key": "pluginAuth.tokenLogin",
                "fields": [
                    {
                        "key": "token",
                        "label": "API key",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "env": "PE_API_KEY",
                        "placeholder": "pe_...",
                    },
                ],
                "apply": [
                    {
                        "command": ["porteden", "auth", "login", "--token", "{token}"],
                        "timeout": 60,
                    },
                ],
            },
        ],
        "env": {"PE_API_KEY": "{token}"},
        "status": {
            "command": ["porteden", "email", "messages", "--limit", "1", "-jc"],
            "timeout": 15,
            "ok_codes": [0],
            "local_files": ["~/.config/porteden/credentials.json"],
            "local_account_pattern": r'"profiles"\s*:\s*\{\s*"([^"]+)"\s*:\s*"[^"]+"',
        },
        "logout": [
            {
                "command": ["porteden", "auth", "logout"],
                "timeout": 60,
            },
        ],
    }
    #: Real capabilities of the PortEden CLI, enforced by the OS sandbox when
    #: the terminal runs ``porteden``: PortEden API hosts, its local credential
    #: file (``~/.config/porteden/credentials.json``), the ``porteden`` binary,
    #: and the documented runtime environment variables.
    resources = {
        "network": ["porteden.com", "*.porteden.com"],
        "network_listen": [],
        "file_read": [
            "~/.config/porteden/**",
            "~/AppData/Roaming/porteden/**",
        ],
        "file_write": [
            "~/.config/porteden/**",
            "~/AppData/Roaming/porteden/**",
        ],
        "process_spawn": ["porteden"],
        "environment": [
            "PE_API_KEY",
            "PE_PROFILE",
            "PE_TIMEZONE",
            "PE_FORMAT",
            "PE_VERBOSE",
            "PE_COLOR",
            "PE_API_URL",
            "NO_COLOR",
            "FORCE_COLOR",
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
