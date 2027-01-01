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

__doc__ = """EA FlyAI CLI plugin.

Registers the ``flyai`` skill and drives the official ``flyai`` CLI from
``@fly-ai/flyai-cli`` for FlyAI (Fliggy / 飞猪旅行) travel search: keyword and
AI travel discovery, flights, trains, hotels, attractions/POIs, Marriott
hotels and Marriott packages. Activation bootstraps the official npm package
when ``flyai`` is missing.

The official CLI sends MCP requests to ``https://flyai.open.fliggy.com/mcp``
and reads ``FLYAI_API_KEY`` from the environment before ``~/.flyai/config.json``.
The manifest stores the FlyAI API key as an encrypted auth field and injects
it as ``FLYAI_API_KEY`` for sandboxed runs; it also grants ``~/.flyai/**`` for
the CLI's local config and device identifier. The CLI performs read-only
travel search and returns booking links rather than making bookings.
"""

from typing import Any

from encre.pluginapi import SkillPlugin

__all__ = ["create_plugin"]

_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:flyai",
        "command": ["npm", "install", "-g", "@fly-ai/flyai-cli"],
        "timeout": 600,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the FlyAI plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for the official flyai CLI."""

    name = "ea-tool-flyai"
    display_name = "FlyAI"
    icon = "plane"
    category = "travel"
    version = "0.5.1"
    author = "Alibaba FlyAI"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    description = (
        "FlyAI (飞猪旅行 / Fliggy travel) CLI: real-time flight, train, hotel "
        "and attraction/POI search, Marriott hotel and package search, plus "
        "keyword and AI travel discovery with booking links. Use for trip "
        "planning, itineraries, fare and hotel comparison, and travel research."
    )
    homepage = "https://open.fly.ai/"
    docs = "https://flyai.open.fliggy.com/docs/quickstart"
    tags = [
        "system-default",
        "tool",
        "travel",
        "flyai",
        "flyai-cli",
        "fliggy",
        "feizhu",
        "flights",
        "flight-search",
        "hotels",
        "hotel-search",
        "trains",
        "train-tickets",
        "attractions",
        "poi",
        "marriott",
        "trip-planning",
        "itinerary",
        "travel-search",
        "booking",
        "cli",
    ]
    requires_bins = ["flyai"]
    bootstrap = _BOOTSTRAP
    skill_name = "flyai"
    provides_skills = ["flyai"]
    #: Official CLI auth contract: flyai reads FLYAI_API_KEY from the process
    #: environment (preferred over ~/.flyai/config.json) and has no login or
    #: logout command. The API key is stored as an encrypted auth field and
    #: injected into sandboxed runs; the host reports authenticated from it.
    auth = {
        "kind": "cli",
        "title": "FlyAI",
        "description": (
            "Paste a FlyAI API key from https://open.fly.ai/console so the flyai CLI uses your own quota and enhanced travel results."
        ),
        "methods": [
            {
                "id": "api_key",
                "kind": "fields",
                "label": "API key",
                "fields": [
                    {
                        "key": "api_key",
                        "label": "FlyAI API key",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "env": "FLYAI_API_KEY",
                        "placeholder": "sk-...",
                    },
                ],
            },
        ],
        "env": {"FLYAI_API_KEY": "{api_key}"},
    }
    #: Real capabilities of the flyai CLI, enforced by the OS sandbox when the
    #: terminal runs it: the official MCP endpoint, the flyai/npm node process,
    #: the CLI's ~/.flyai config and device-id storage, and its environment
    #: allow-list. The CLI opens no listening socket.
    resources = {
        "network": ["flyai.open.fliggy.com"],
        "network_listen": [],
        "process_spawn": ["flyai", "node"],
        "file_read": ["~/.flyai/**"],
        "file_write": ["~/.flyai/**"],
        "environment": [
            "FLYAI_API_KEY",
            "PATH",
            "HOME",
            "USERPROFILE",
            "HOMEDRIVE",
            "HOMEPATH",
            "APPDATA",
            "LOCALAPPDATA",
            "TEMP",
            "TMP",
            "SYSTEMROOT",
            "WINDIR",
            "COMSPEC",
            "PATHEXT",
            "XDG_CONFIG_HOME",
            "XDG_CACHE_HOME",
            "LANG",
            "LC_ALL",
            "TZ",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "NO_PROXY",
            "SSL_CERT_FILE",
            "SSL_CERT_DIR",
            "NODE_EXTRA_CA_CERTS",
        ],
    }
