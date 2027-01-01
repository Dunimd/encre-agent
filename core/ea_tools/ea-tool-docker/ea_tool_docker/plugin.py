#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

"""Plugin registration for the ea-tool-docker tool.

This module defines the ``_DockerPlugin`` class, which extends
``EncrePlugin`` to declare its manifest metadata and expose the
``docker`` tool to the Encre Agent runtime.

The ``create_plugin`` factory is the entry point called by the plugin
loader. It returns a fully configured plugin instance without requiring
the caller to know about the internal ``_DockerPlugin`` class.

The tool spawns the external ``docker`` CLI, so the manifest declares it in
``requires_bins``.  Installation is deliberately not automated: Docker Desktop
is an interactive, optionally licensed installer and Docker Engine requires
privileged repository setup, so the readiness gate reports ``docker`` as
missing and the user installs it from Docker's official instructions.
"""

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_docker.tool import docker_tool

#: Official Docker CLI environment variables (interface + Compose configuration)
#: plus the process basics needed to locate binaries and per-user config.
_DOCKER_ENV = [
    "DOCKER_API_VERSION",
    "DOCKER_CERT_PATH",
    "DOCKER_CONFIG",
    "DOCKER_CONTEXT",
    "DOCKER_CUSTOM_HEADERS",
    "DOCKER_DEFAULT_PLATFORM",
    "DOCKER_HIDE_LEGACY_COMMANDS",
    "DOCKER_HOST",
    "DOCKER_TLS",
    "DOCKER_TLS_VERIFY",
    "DOCKER_BUILDKIT",
    "BUILDKIT_PROGRESS",
    "NO_COLOR",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "COMPOSE_PROJECT_NAME",
    "COMPOSE_FILE",
    "COMPOSE_PROFILES",
    "COMPOSE_CONVERT_WINDOWS_PATHS",
    "COMPOSE_PATH_SEPARATOR",
    "COMPOSE_IGNORE_ORPHANS",
    "COMPOSE_REMOVE_ORPHANS",
    "COMPOSE_PARALLEL_LIMIT",
    "COMPOSE_ANSI",
    "COMPOSE_STATUS_STDOUT",
    "COMPOSE_ENV_FILES",
    "COMPOSE_DISABLE_ENV_FILE",
    "COMPOSE_MENU",
    "COMPOSE_EXPERIMENTAL",
    "COMPOSE_PROGRESS",
    "PATH",
    "HOME",
    "USERPROFILE",
]


def create_plugin() -> EncrePlugin:
    """Instantiate and return the docker plugin.

    The plugin loader calls this factory to obtain a configured
    ``EncrePlugin`` instance. Wrapping the class in a factory isolates
    the constructor from import-time side effects and gives the loader
    a single, stable entry point regardless of how the internal class
    is structured.

    Returns:
        A configured ``_DockerPlugin`` instance ready for registration
        with the Encre Agent plugin system.
    """
    return _DockerPlugin()


class _DockerPlugin(EncrePlugin):
    """Encre plugin that provides the ``docker`` tool.

    This class is the implementation counterpart to ``create_plugin``.
    It inherits from ``EncrePlugin`` and supplies:

    * A ``manifest`` (class-level ``PluginManifest``) that describes the
      plugin's identity, capabilities, dependency graph, and safety
      classification.
    * A ``get_tools`` method that returns the list of tool objects this
      plugin contributes to the agent runtime.

    The leading underscore signals that this class is an internal
    implementation detail; consumers should use ``create_plugin``
    instead of constructing ``_DockerPlugin`` directly.
    """

    manifest = PluginManifest(
        name="ea-tool-docker",
        display_name="Docker",
        icon="assets/icon.svg",
        version="0.5.1",
        description=(
            "Docker CLI (docker): build images, run and manage containers, Compose "
            "stacks, networks, volumes, logs, debugging, and production hardening "
            "through the docker tool or terminal."
        ),
        author="Docker",
        co_authors=["Dunimd Team <dunimd@outlook.com>"],
        license="Apache-2.0",
        homepage="https://www.docker.com/",
        docs="https://docs.docker.com/get-started/get-docker/",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=[
            "system-default",
            "tool",
            "cloud",
            "docker",
            "docker-cli",
            "cli",
            "containers",
            "images",
            "compose",
            "devops",
            "infrastructure",
        ],
        provides_tools=["docker"],
        provides_skills=["docker"],
        activation_events=[],
        # Surface token: this package contributes tools through ``get_tools()``,
        # which the host gates on ``tools:register``.
        permissions=["tools:register", "skills:register"],
        # Resource grants enforced by the engine (``context.resources``);
        # anything not listed here is denied for this plugin.
        resources={
            # Docker CLI talks to the local daemon over the default socket or
            # named pipe (or any user-selected DOCKER_HOST/context) and
            # validates registry logins against user-selected registries, so
            # outbound hosts cannot be narrowed to fixed vendor domains.
            "network": ["*"],
            # Official config directory: config.json (registry auth/configs),
            # contexts/, cli-plugins/ and buildx state.
            "file_read": ["~/.docker/**"],
            "file_write": ["~/.docker/**"],
            # CLI plugins and credential helpers follow Docker's official
            # ``docker-*`` executable naming (compose, buildx, helpers).
            "process_spawn": ["docker", "docker-*"],
            "environment": _DOCKER_ENV,
        },
        requires_bins=["docker"],
    )

    def get_tools(self) -> list:
        """Return the tool objects provided by this plugin.

        The Encre Agent plugin system calls this method during plugin
        initialization to register the tools with the agent's tool
        registry. The returned ``docker_tool`` is the fully configured
        tool definition (name, schema, executor) created in
        ``tool.py``.

        Returns:
            A list containing the single ``docker_tool`` tool instance.
        """
        return [docker_tool]
