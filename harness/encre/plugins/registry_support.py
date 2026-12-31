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

__doc__ = """Registry support types: version resolution, builtin check, hybrid plugin.

Split out of :mod:`encre.plugins.registry` (which re-exports every name here).
"""


import importlib.metadata
from pathlib import Path
from typing import Any

from encre.plugins.guard import absorb
from encre.plugins.manifest import DeclarativePlugin as _DeclarativePlugin
from encre.plugins.types import PluginSource

from encre.logging_config import get_logger

logger = get_logger(__name__)

_ENTRY_POINT_GROUP = "encre.plugins"
_EA_ENTRY_POINT_GROUP = "ea.plugins"


def manifest_is_builtin(manifest: Any) -> bool:
    """True when *manifest* belongs to a plugin shipped inside the harness.

    Built-in plugins are distributed with ``encre-harness`` and marked
    ``source=MANDATORY`` / ``tier="mandatory"``: the host may reload them
    after an upgrade but must never uninstall, disable or modify them.
    """
    if manifest is None:
        return False
    return (
        getattr(manifest, "source", None) is PluginSource.MANDATORY
        or getattr(manifest, "tier", "user") == "mandatory"
    )


#: Resolved once per process: ``register()`` consulted this for every
#: discovered plugin, and each call re-read + re-parsed ``pyproject.toml``
#: (hundreds of redundant disk reads on a single startup).
_HARNESS_VERSION_CACHE: str | None = None




def _harness_version() -> str:
    """Return the running harness version (resolved once per process)."""
    global _HARNESS_VERSION_CACHE
    if _HARNESS_VERSION_CACHE is None:
        _HARNESS_VERSION_CACHE = _resolve_harness_version()
    return _HARNESS_VERSION_CACHE


def _resolve_harness_version() -> str:
    """Resolve the running harness version.

    Source checkouts are authoritative: their ``pyproject.toml`` always
    matches the running code, while pip metadata (``encre-harness``) can go
    stale after code updates without a reinstall -- a stale version made the
    plugin engine gate reject every plugin, silently dropping tools like
    ``memory_*`` from sessions.  Resolution order: source ``pyproject.toml``
    -> installed ``encre-harness`` distribution -> ``"0.0.0"``.
    """
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    try:
        import tomllib

        with open(pyproject, "rb") as f:
            data = tomllib.load(f)
        version = str(data.get("project", {}).get("version", "")).strip()
        if version:
            return version
    except Exception as exc:
        logger.debug("registry version probe skipped: %s", exc)
    try:
        return importlib.metadata.version("encre-harness")
    except Exception:
        return "0.0.0"







class _HybridPlugin:
    """Code plugin layered with the declarative views of its JSON manifest.

    When real code replaces a declarative shell on the lazy-activation
    path, JSON-only declarations would be lost: ``contributes.skills`` in
    particular has no code-side equivalent (``get_skills()`` on a plain
    code class returns nothing, while the shell read the SKILL.md files
    from disk).  The wrapper forwards the lifecycle and capability hooks
    to the code plugin and serves commands/templates/skills from the JSON
    manifest.
    """

    def __init__(self, code: Any, json_manifest: Any, plugin_dir: Path) -> None:
        self._code = code
        self._declarative = _DeclarativePlugin(json_manifest, plugin_dir)

    @property
    def manifest(self) -> Any:
        return self._code.manifest

    # Declarative views (JSON manifest is authoritative here)
    def get_skills(self) -> list[Any]:
        return absorb(self._declarative.get_skills, default=[], context="hybrid get_skills")

    def get_commands(self) -> list[Any]:
        return absorb(self._declarative.get_commands, default=[], context="hybrid get_commands")

    def get_templates(self) -> list[Any]:
        return absorb(self._declarative.get_templates, default=[], context="hybrid get_templates")

    # Code views
    def get_tools(self) -> list[Any]:
        return absorb(self._code.get_tools, default=[], context="hybrid get_tools")

    def get_hooks(self) -> list[Any]:
        return absorb(self._code.get_hooks, default=[], context="hybrid get_hooks")

    def get_backends(self) -> list[Any]:
        return absorb(self._code.get_backends, default=[], context="hybrid get_backends")

    def get_context_providers(self) -> list[Any]:
        return absorb(
            self._code.get_context_providers,
            default=[],
            context="hybrid get_context_providers",
        )

    def get_ui_providers(self) -> list[Any]:
        return absorb(self._code.get_ui_providers, default=[], context="hybrid get_ui_providers")

    def get_gateway_adapters(self) -> list[Any]:
        return absorb(
            self._code.get_gateway_adapters,
            default=[],
            context="hybrid get_gateway_adapters",
        )

    def get_memory_stores(self) -> list[Any]:
        return absorb(self._code.get_memory_stores, default=[], context="hybrid get_memory_stores")

    def get_tool_meta(self) -> list[dict[str, Any]]:
        return absorb(self._code.get_tool_meta, default=[], context="hybrid get_tool_meta")

    def on_activate(self, context: Any) -> None:
        return self._code.on_activate(context)

    def on_deactivate(self) -> None:
        return self._code.on_deactivate()

