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

__doc__ = """EA mcp-builder skill plugin.

This plugin registers the ``mcp-builder`` skill with the Encre Agent plugin
system. The skill scaffolds and wires Model Context Protocol servers — defining
tools, resources and transports — so the agent can stand up an MCP server and
keep its contract in sync with the tools it exposes.

The workflow builds TypeScript servers and runs the MCP Inspector through
Node.js, so the plugin declares ``npm`` as a required binary. Activation
bootstraps Node.js/npm (which ships ``npm`` and ``npx``) when missing.
"""


from encre.pluginapi import SkillPlugin


def create_plugin() -> SkillPlugin:
    """Build and return the plugin instance.

    This is the entry point the plugin loader calls to instantiate the skill.
    A new ``_SkillPlugin`` is created on every call so the loader can treat the
    result as an isolated, reusable plugin object.

    Returns:
        An ``EncrePlugin`` that exposes the mcp-builder skill.
    """
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-skill-mcp-builder."""

    name = 'ea-skill-mcp-builder'
    display_name = 'MCP Builder'
    icon = 'wrench'
    category = 'dev'
    requires_bins = ['npm']
    bootstrap = [
        {
            'when': 'bin_missing:npm',
            'platforms': ['win32'],
            'command': [
                'winget', 'install',
                '--id', 'OpenJS.NodeJS.LTS',
                '--exact',
                '--silent',
                '--accept-package-agreements',
                '--accept-source-agreements',
            ],
            'timeout': 600,
        },
        {
            'when': 'bin_missing:npm',
            'platforms': ['darwin'],
            'command': ['brew', 'install', 'node'],
            'timeout': 600,
        },
        {
            'when': 'bin_missing:npm',
            'platforms': ['linux'],
            'command': [
                'sh', '-c',
                (
                    'if command -v apt-get >/dev/null 2>&1; then '
                    'sudo apt-get update -y && sudo apt-get install -y nodejs npm; '
                    'elif command -v dnf >/dev/null 2>&1; then '
                    'sudo dnf install -y nodejs npm; '
                    'elif command -v pacman >/dev/null 2>&1; then '
                    'sudo pacman -S --noconfirm nodejs npm; '
                    "else echo 'no supported package manager for nodejs/npm' >&2; exit 1; fi"
                ),
            ],
            'timeout': 900,
        },
    ]
