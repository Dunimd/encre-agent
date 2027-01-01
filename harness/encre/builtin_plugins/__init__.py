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

__doc__ = """Built-in plugins shipped with the harness.

These nine capability families (file read/write/edit, terminal, web
search, plugin management, plugin API discovery, memory, content watch) are
plugins like any other:
each has a manifest, depends only on :mod:`encre.pluginapi`, and is loaded
through the normal discovery/activation pipeline.  They differ only in
distribution: they ship inside ``encre-harness``, are marked ``tier="mandatory"`` (cannot be
uninstalled, disabled or modified by the host), are hidden from every
user-facing plugin surface and are never scanned as EA packages.  They can be
updated by reloading after a harness upgrade.

The built-in web search speaks to Exa's MCP endpoint inside
:class:`encre.search.manager.EncreSearchManager`; that call is an internal
implementation detail and is deliberately NOT a plugin (no MCP
``provides_connectors`` entry, no generated connector package).

The loop's own completion control tool (``goal_complete``) is NOT a plugin
and stays in :mod:`encre.tools.builtin`.  The review submission tool
(``submit_review``) is the installable ``ea-tool-submit-review`` plugin; the
review workflow and mode management stay in the harness loop.
"""


import importlib
from typing import Any
from encre.pluginapi.system import get_logger

logger = get_logger("encre.builtin_plugins")

_PLUGIN_MODULES: tuple[str, ...] = (
    "file_read",
    "file_write",
    "file_edit",
    "terminal",
    "web_search",
    "manage",
    "plugin_api",
    "memory",
    "content_watch",
)

#: Plugin names owned by the harness.  These ship inside the wheel / frozen
#: bundle and register in-process; the EA package scanner must never pick up
#: a same-named directory under the data root as a user/third-party package.
BUILTIN_PLUGIN_NAMES: tuple[str, ...] = (
    "ea-tool-file-read",
    "ea-tool-file-write",
    "ea-tool-file-edit",
    "ea-tool-terminal",
    "ea-tool-web-search",
    "ea-tool-manage",
    "ea-tool-plugin-api",
    "ea-tool-memory",
    "ea-tool-content-watch",
)


def is_builtin_plugin_name(name: str) -> bool:
    """True when *name* is reserved for a harness-shipped built-in plugin."""
    return str(name or "") in BUILTIN_PLUGIN_NAMES


def iter_builtin_plugins() -> list[Any]:
    """Instantiate the built-in plugins (lazy imports keep this cheap).

    Each package is loaded independently: one broken built-in logs a warning
    and is skipped instead of taking the whole tool surface down.
    """
    plugins: list[Any] = []
    for module_name in _PLUGIN_MODULES:
        try:
            module = importlib.import_module(f"encre.builtin_plugins.{module_name}")
            plugins.append(module.create_plugin())
        except Exception:
            logger.warning(
                "Built-in plugin '%s' failed to load",
                module_name,
                exc_info=True,
            )
    return plugins


__all__ = [
    "BUILTIN_PLUGIN_NAMES",
    "is_builtin_plugin_name",
    "iter_builtin_plugins",
]
