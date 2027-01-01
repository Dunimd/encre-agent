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

__doc__ = """Plugin manifest and factory for the ``ea-tool-presentation`` tool.

The plugin loader imports this module and calls ``create_plugin()``
once per session. The manifest is the source of truth for what the
desktop market and ``encre-plugin verify`` render to users; the
``get_tools()`` method is what the tool registry iterates to expose
the ``presentation`` tool to the model.

The ``python-pptx`` dependency is intentionally NOT declared in
``dependencies``: the tool is designed to degrade gracefully when the
library is missing, so declaring a hard dependency would overpromise
what the plugin guarantees on a bare installation. ``_ensure_pptx``
in ``tool.py`` raises an ``ImportError`` only when a specific action
is invoked without the library.
"""


from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_presentation.tool import presentation_tool


def create_plugin() -> EncrePlugin:
    """Return a fresh ``EncrePlugin`` instance exposing the presentation tool.

    Uses the factory pattern so each session has its own plugin object.
    The manifest is a shared class attribute; only the returned
    ``_PresentationPlugin`` instance is fresh per call.

    Returns:
        A new ``_PresentationPlugin`` instance.
    """
    return _PresentationPlugin()


class _PresentationPlugin(EncrePlugin):
    """Internal plugin container for the presentation tool.

    The underscore prefix signals that callers should go through
    ``create_plugin()``; the class identity is intentionally an
    implementation detail that can be refactored without changing
    import paths.

    Manifest invariants:
        * ``source=BUNDLED`` -- ships with the Encre Agent distribution
          rather than being user-installed from the market, so the
          desktop does not offer to uninstall it.
        * ``tier="system-default"`` -- visible in the default UI tier
          without extra configuration.
        * ``engines={"encre": ">=0.5"}`` -- advertises the minimum
          Encre Agent version that understands this plugin's API
          surface, so older clients can refuse to load rather than
          half-installing a broken integration.
    """

    manifest = PluginManifest(
        name="ea-tool-presentation",
        display_name="Presentation",
        icon="presentation",
        version="0.5.1",
        description=(
            "Read, create, and edit PowerPoint (.pptx) presentations with "
            "python-pptx: slides, titles, bullet bodies, tables, metadata, "
            "and text extraction for Markdown conversion."
        ),
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=[
            "system-default",
            "tool",
            "office",
            "presentation",
            "powerpoint",
            "pptx",
            "python-pptx",
            "slides",
            "deck",
        ],
        provides_tools=["presentation"],
        provides_skills=["tool-presentation", "pptx"],
        activation_events=[],
        # Surface token: this package contributes tools through ``get_tools()``,
        # which the host gates on ``tools:register``.
        # The deck is built and saved to the caller's output path.
        permissions=["tools:register", "skills:register"],
        # Resource grants enforced by the engine (``context.resources``);
        # anything not listed here is denied for this plugin.
        resources={
            "file_read": ["**"],
            "file_write": ["**"],
        },
    )

    def get_tools(self) -> list:
        """Return the list of tools this plugin contributes to the agent.

        Returning a fresh list each call keeps the contract honest if
        any caller mutates the returned list -- the plugin's state is
        unaffected.

        Returns:
            A one-element list containing the ``presentation_tool``
            instance.
        """
        return [presentation_tool]
