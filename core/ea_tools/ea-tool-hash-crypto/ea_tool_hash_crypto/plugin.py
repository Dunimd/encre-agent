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

"""Plugin manifest and factory for the ``ea-tool-hash-crypto`` system-default tool.

This module registers the ``hash_crypto`` tool, a bundled system-default
capability shipped with Encre Agent that computes hashes and performs crypto
operations. Unlike skill plugins, tool plugins provide executable code: the
:meth:`_HashCryptoPlugin.get_tools` method hands the registered tool object to
the harness so the model can invoke it during a turn. Declaring
``provides_tools=['hash_crypto']`` publishes the tool name to the registry, and
``source=PluginSource.BUNDLED`` marks the plugin as part of the runtime
distribution so the offline plugin market leaves it untouched while still
listing it as active.
"""

from __future__ import annotations

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_hash_crypto.tool import hash_crypto_tool


def create_plugin() -> EncrePlugin:
    """Build a fresh :class:`_HashCryptoPlugin` instance for the harness to register.

    The harness calls this factory once per loaded plugin and treats the
    returned object as an opaque handle. A new instance is constructed on every
    call rather than caching a module-level singleton so concurrent sessions and
    plugin reloads never share mutable plugin state.
    """
    return _HashCryptoPlugin()


class _HashCryptoPlugin(EncrePlugin):
    """Plugin carrier for the ``hash_crypto`` tool.

    The static :attr:`manifest` class attribute describes identity, packaging
    metadata, and the tools this plugin contributes. :meth:`get_tools` returns
    the executable tool objects the harness should register for this plugin.
    """

    manifest = PluginManifest(
        name="ea-tool-hash-crypto",
        display_name="Hash Crypto",
        icon="hash",
        version="0.5.1",
        description="EA (Encre Agent) system-default tools: hash_crypto.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "dev"],
        provides_tools=['hash_crypto'],
        provides_skills=["tool-hash_crypto"],
        activation_events=[],
        # Surface token: this package contributes tools through ``get_tools()``,
        # which the host gates on ``tools:register``.
        # Digests read the target file; the decrypt path writes the plaintext back.
        permissions=["tools:register", "skills:register"],
        # Resource grants enforced by the engine (``context.resources``);
        # anything not listed here is denied for this plugin.
        resources={
            "file_read": ["**"],
            "file_write": ["**"],
        },
    )

    def get_tools(self) -> list:
        """Return the tool objects contributed by this plugin.

        The harness calls this once during registry construction and treats the
        returned list as the authoritative set of tools this plugin exposes.
        """
        return [hash_crypto_tool]
