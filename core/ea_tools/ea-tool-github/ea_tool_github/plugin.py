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

This module registers the ``github`` tool, a bundled system-default capability
shipped with Encre Agent that interacts with GitHub repositories, issues and
pull requests. Unlike skill plugins, tool plugins provide executable code: the
:meth:`_GithubPlugin.get_tools` method hands the registered tool object to the
harness so the model can invoke it during a turn. Declaring
``provides_tools=['github']`` publishes the tool name to the registry, and
``source=PluginSource.BUNDLED`` marks the plugin as part of the runtime
distribution so the offline plugin market leaves it untouched while still
listing it as active.
"""

from __future__ import annotations

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_github.tool import git_hub_tool


def create_plugin() -> EncrePlugin:
    """Build a fresh :class:`_GithubPlugin` instance for the harness to register.

    The harness calls this factory once per loaded plugin and treats the
    returned object as an opaque handle. A new instance is constructed on every
    call rather than caching a module-level singleton so concurrent sessions and
    plugin reloads never share mutable plugin state.
    """
    return _GithubPlugin()


class _GithubPlugin(EncrePlugin):
    """Plugin carrier for the ``github`` tool.

    The static :attr:`manifest` class attribute describes identity, packaging
    metadata, and the tools this plugin contributes. :meth:`get_tools` returns
    the executable tool objects the harness should register for this plugin.
    """

    manifest = PluginManifest(
        name="ea-tool-github",
        display_name="Github",
        icon="assets/icon.svg",
        version="0.5.1",
        description="EA (Encre Agent) system-default tools: github.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "dev"],
        provides_tools=['github'],
        provides_skills=["tool-github"],
        activation_events=[],
        # Surface token: this package contributes tools through ``get_tools()``,
        # which the host gates on ``tools:register``.
        # Tokens are read from the environment and the REST calls go to the
        # GitHub and GitLab API hosts.
        permissions=["tools:register"],
        # Resource grants enforced by the engine (``context.resources``);
        # anything not listed here is denied for this plugin.
        resources={
            "network": ["api.github.com", "gitlab.com"],
            "environment": ["GITHUB_TOKEN", "GH_TOKEN", "GITLAB_TOKEN", "GITLAB_PRIVATE_TOKEN"],
        },
    )

    def get_tools(self) -> list:
        """Return the tool objects contributed by this plugin.

        The harness calls this once during registry construction and treats the
        returned list as the authoritative set of tools this plugin exposes.
        """
        return [git_hub_tool]
