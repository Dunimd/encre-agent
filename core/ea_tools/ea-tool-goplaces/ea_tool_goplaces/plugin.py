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

__doc__ = """EA Goplaces CLI plugin.

Registers the ``goplaces`` skill and drives the official ``goplaces`` CLI
(openclaw/goplaces) for Google Places API (New) and Routes: text search,
nearby discovery, autocomplete, place details, photos, free-form location
resolution, route-aware place search and directions. Activation bootstraps
the official prebuilt release when ``goplaces`` is missing.

Authentication follows the official contract: the CLI reads
``GOOGLE_PLACES_API_KEY`` (or ``--api-key-file`` on POSIX). The manifest stores
the Google Maps Platform API key as an encrypted auth field and injects it as
``GOOGLE_PLACES_API_KEY`` for sandboxed runs; ``goplaces`` has no login or
logout command and does not persist its own credential store.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

__all__ = ["create_plugin"]

#: Official Windows release zip installer. Homebrew covers macOS/Linux and Go
#: install exists, but a clean Windows host has neither; the official GitHub
#: release ships ``goplaces_<version>_windows_<arch>.zip`` with a root
#: ``goplaces.exe``. The script verifies the official SHA-256 checksum, installs
#: per-user and appends the directory to the persisted user PATH so bootstrap's
#: PATH refresh finds the binary.
_WIN_INSTALL_PS = r"""
$ErrorActionPreference = 'Stop'
$arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'amd64' }
$headers = @{ 'User-Agent' = 'Encre-Agent' }
$rel = Invoke-RestMethod -Uri 'https://api.github.com/repos/openclaw/goplaces/releases/latest' -Headers $headers
$asset = $rel.assets | Where-Object { $_.name -like ('*_windows_' + $arch + '.zip') } | Select-Object -First 1
if (-not $asset) { throw 'goplaces Windows release asset not found' }
$base = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $env:USERPROFILE 'AppData\Local' }
$dir = Join-Path $base 'Programs\goplaces'
$zip = Join-Path $env:TEMP ('goplaces-' + $rel.tag_name + '.zip')
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zip -UseBasicParsing
$sumsUrl = 'https://github.com/openclaw/goplaces/releases/download/' + $rel.tag_name + '/goplaces_checksums.txt'
$sums = (Invoke-WebRequest -Uri $sumsUrl -UseBasicParsing).Content
$line = ($sums -split "`n") | Where-Object { $_ -match ('\s+' + [regex]::Escape($asset.name) + '\s*$') } | Select-Object -First 1
if (-not $line) { Remove-Item -LiteralPath $zip -Force; throw 'goplaces checksum entry not found' }
$expected = (($line.Trim() -split '\s+')[0]).ToLowerInvariant()
$actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $expected) { Remove-Item -LiteralPath $zip -Force; throw 'goplaces checksum mismatch' }
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$tmp = Join-Path $env:TEMP ('goplaces-' + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force
Remove-Item -LiteralPath $zip -Force
$exe = Get-ChildItem -LiteralPath $tmp -Recurse -Filter 'goplaces.exe' | Select-Object -First 1
if (-not $exe) { Remove-Item -LiteralPath $tmp -Recurse -Force; throw 'goplaces.exe missing in archive' }
Copy-Item -LiteralPath $exe.FullName -Destination (Join-Path $dir 'goplaces.exe') -Force
Remove-Item -LiteralPath $tmp -Recurse -Force
$cur = [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not (($cur -split ';') -contains $dir)) {
  $next = if ($cur) { $cur.TrimEnd(';') + ';' + $dir } else { $dir }
  [Environment]::SetEnvironmentVariable('Path', $next, 'User')
}
""".strip()

#: Official prebuilt release archive installer for Linux. Homebrew is the
#: documented macOS/Linux path, but a clean Linux host often has no Homebrew;
#: the official GitHub release ships ``goplaces_<version>_linux_<arch>.tar.gz``
#: plus SHA-256 checksums. Installs to ``~/.local/bin`` (standard per-user PATH).
_LINUX_INSTALL_SH = r"""
set -eu
arch=$(uname -m)
case "$arch" in
  x86_64|amd64) arch=amd64 ;;
  aarch64|arm64) arch=arm64 ;;
  *) echo "unsupported architecture: $arch" >&2; exit 1 ;;
esac
api=$(curl -fsSL -H 'User-Agent: Encre-Agent' https://api.github.com/repos/openclaw/goplaces/releases/latest)
tag=$(printf '%s\n' "$api" | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)
if [ -z "$tag" ]; then echo 'goplaces release tag not found' >&2; exit 1; fi
version=${tag#v}
asset="goplaces_${version}_linux_${arch}.tar.gz"
url="https://github.com/openclaw/goplaces/releases/download/${tag}/${asset}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL -H 'User-Agent: Encre-Agent' "$url" -o "$tmp/$asset"
sums=$(curl -fsSL -H 'User-Agent: Encre-Agent' "https://github.com/openclaw/goplaces/releases/download/${tag}/goplaces_checksums.txt")
expected=$(printf '%s\n' "$sums" | awk -v f="$asset" '$2 == f { print $1 }' | head -n 1)
if [ -z "$expected" ]; then echo 'goplaces checksum entry not found' >&2; exit 1; fi
actual=$(sha256sum "$tmp/$asset" | awk '{ print $1 }')
if [ "$actual" != "$expected" ]; then echo 'goplaces checksum mismatch' >&2; exit 1; fi
tar -xzf "$tmp/$asset" -C "$tmp"
bin=$(find "$tmp" -type f -name goplaces | head -n 1)
if [ -z "$bin" ]; then echo 'goplaces binary missing in archive' >&2; exit 1; fi
mkdir -p "$HOME/.local/bin"
install -m 0755 "$bin" "$HOME/.local/bin/goplaces"
""".strip()

_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:goplaces",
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
        "when": "bin_missing:goplaces",
        "platforms": ["darwin"],
        "command": ["brew", "install", "openclaw/tap/goplaces"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:goplaces",
        "platforms": ["linux"],
        "command": ["sh", "-c", _LINUX_INSTALL_SH],
        "timeout": 600,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the Goplaces plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for the official goplaces CLI."""

    name = "ea-tool-goplaces"
    display_name = "Goplaces"
    icon = "assets/icon.svg"
    category = "travel"
    version = "0.5.1"
    author = "OpenClaw"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    description = (
        "goplaces CLI: Google Places API (New) and Routes from the terminal. "
        "Search places by text, find nearby restaurants/cafes/shops/hotels, "
        "autocomplete, resolve names to coordinates and place IDs, fetch place "
        "details, hours, reviews and photos, search along a route and get "
        "directions, as readable text or JSON."
    )
    homepage = "https://goplaces.sh/"
    docs = "https://goplaces.sh/"
    tags = [
        "system-default",
        "tool",
        "travel",
        "maps",
        "places",
        "goplaces",
        "google-places",
        "google-maps",
        "nearby",
        "local-search",
        "directions",
        "routes",
        "geocoding",
        "poi",
        "restaurant",
        "cafe",
        "hotel",
        "cli",
    ]
    requires_bins = ["goplaces"]
    bootstrap = _BOOTSTRAP
    skill_name = "goplaces"
    provides_skills = ["goplaces"]
    #: In-Encre auth contract shared by every CLI plugin: the official
    #: goplaces CLI has no login/logout command or credential store; it reads a
    #: Google Maps Platform API key from GOOGLE_PLACES_API_KEY. The API key is
    #: stored as an encrypted auth field and injected into sandboxed runs.
    auth = {
        "kind": "cli",
        "title": "Google Maps Platform",
        "description": (
            "Paste a Google Maps Platform API key so goplaces can call the Places API (New) and, for route/directions, the Routes API."
        ),
        "methods": [
            {
                "id": "api_key",
                "kind": "fields",
                "label": "API key",
                "fields": [
                    {
                        "key": "api_key",
                        "label": "Google Maps API key",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "env": "GOOGLE_PLACES_API_KEY",
                        "placeholder": "AIza...",
                    },
                ],
            },
        ],
        "env": {"GOOGLE_PLACES_API_KEY": "{api_key}"},
    }
    #: Real capabilities of the goplaces CLI, enforced by the OS sandbox when
    #: the terminal runs it: Google Places (New) and Routes endpoints, the
    #: ``goplaces`` binary, and the documented environment variables. The CLI
    #: keeps no local config or credential files and opens no listening socket.
    resources = {
        "network": ["places.googleapis.com", "routes.googleapis.com"],
        "network_listen": [],
        "process_spawn": ["goplaces"],
        "environment": [
            "GOOGLE_PLACES_API_KEY",
            "GOOGLE_PLACES_BASE_URL",
            "GOOGLE_ROUTES_BASE_URL",
            "GOOGLE_DIRECTIONS_BASE_URL",
            "NO_COLOR",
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
            "SSL_CERT_DIR",
            "GODEBUG",
        ],
    }
