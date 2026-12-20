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

"""Built-in plugins shipped with the harness.

These eight capability families (file read/write/edit, terminal, web search,
plugin management, plugin API discovery, memory) are plugins like any other:
each has a manifest, depends only on :mod:`encre.pluginapi`, and is loaded
through the normal discovery/activation pipeline.  They differ only in
distribution: they ship inside ``encre-harness``, are marked ``tier="mandatory"`` (cannot be
uninstalled or modified by the host) and can be updated by reloading after a
harness upgrade.

The loop's own control tools (``goal_complete`` / ``submit_review``) are NOT
plugins and stay in :mod:`encre.tools.builtin`.
"""

from __future__ import annotations

import importlib
import logging
from typing import Any

logger = logging.getLogger("encre.builtin_plugins")

_PLUGIN_MODULES: tuple[str, ...] = (
    "file_read",
    "file_write",
    "file_edit",
    "terminal",
    "web_search",
    "manage",
    "plugin_api",
    "memory",
)


def iter_builtin_plugins() -> list[Any]:
    """Instantiate the built-in plugins (lazy imports keep this cheap).

    Each package is loaded independently: one broken built-in logs a warning
    and is skipped instead of taking the whole tool surface down.
    """
    plugins: list[Any] = []
    for module_name in _PLUGIN_MODULES:
        try:
            module = importlib.import_module(
                f"encre.builtin_plugins.{module_name}"
            )
            plugins.append(module.create_plugin())
        except Exception:
            logger.warning(
                "Built-in plugin '%s' failed to load",
                module_name,
                exc_info=True,
            )
    return plugins


__all__ = ["iter_builtin_plugins"]
