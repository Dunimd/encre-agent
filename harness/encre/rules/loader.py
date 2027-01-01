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

__doc__ = """Plugin-contributed rules loader.

Rules are plugin contributions only.  Activated plugins expose their rules
through ``PluginRegistry.get_all_rules()`` (manifest ``contributes.rules`` /
``provides_rules`` or a plugin's ``get_rules`` override).  The previous file
system scans -- global ``config/rules/*.md``, workspace convention files and
the Codex / ``AGENTS.md`` instruction chains -- are no longer supported.
"""

from dataclasses import dataclass
from typing import Any, Callable

from encre.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class RuleFile:
    """A single loaded rule document with its source label and priority."""

    source: str
    content: str
    priority: int = 0


class RulesLoader:
    """Builds the rules prompt from rules contributed by activated plugins."""

    def __init__(self) -> None:
        """Initialise the loader bound to the shared plugin registry."""
        self._plugin_registry_getter: Callable[[], Any] | None = None

    def set_plugin_registry(self, registry: Any) -> None:
        """Bind the plugin registry rules are read from."""
        if registry is None:
            self._plugin_registry_getter = None
            return
        self._plugin_registry_getter = lambda _registry=registry: _registry

    def clear_cache(self) -> None:
        """Invalidate the plugin registry's rule cache for the next prompt build.

        Rules are cached on the bound/shared plugin registry rather than on
        this loader; clearing ``_rule_cache`` forces ``get_all_rules()`` to
        re-query activated plugins on the next prompt build.
        """
        registry = self._plugin_registry()
        if registry is not None and hasattr(registry, "_rule_cache"):
            registry._rule_cache = None

    def _plugin_registry(self) -> Any:
        if self._plugin_registry_getter is not None:
            try:
                return self._plugin_registry_getter()
            except Exception:
                logger.debug("Failed to resolve bound plugin registry", exc_info=True)
        try:
            from encre.kernel.services import shared_plugin_registry_raw

            return shared_plugin_registry_raw()
        except Exception:
            logger.debug("Shared plugin registry unavailable", exc_info=True)
            return None

    def load_plugin_rules(self) -> list[RuleFile]:
        """Return the rules of every activated plugin as rule documents."""
        registry = self._plugin_registry()
        if registry is None:
            return []
        try:
            raw_rules = registry.get_all_rules()
        except Exception:
            logger.debug("Failed to read plugin rules", exc_info=True)
            return []
        rules: list[RuleFile] = []
        for entry in raw_rules or []:
            if not isinstance(entry, dict):
                continue
            content = str(entry.get("content", "") or "").strip()
            if not content:
                continue
            plugin = str(entry.get("plugin", "") or "").strip()
            name = str(entry.get("name", "") or "").strip() or "rule"
            label = f"{plugin}:{name}" if plugin else name
            rules.append(RuleFile(source=f"plugin:{label}", content=content, priority=50))
        return rules

    def build_rules_prompt(
        self,
        workspace_path: str = "",
        enable_project: bool = True,
        enable_global: bool = True,
    ) -> str:
        """Assemble plugin-contributed rules into one prompt string.

        Args:
            workspace_path: Unused; kept for signature compatibility.  Plugin
                rules are session-global and never read from the workspace.
            enable_project: Legacy flag, ignored when no rule source is gated
                by it; kept for compatibility.
            enable_global: When both flags are false no rules are emitted.

        Returns:
            The assembled rules prompt, or ``""`` when no plugin contributes rules.
        """
        if not enable_global and not enable_project:
            return ""
        rules = self.load_plugin_rules()
        if not rules:
            return ""
        blocks: list[str] = []
        for rule in rules:
            label = rule.source.replace("plugin:", "", 1)
            blocks.append(f"[Plugin Rule: {label}]\n{rule.content}")
        return "\n\n---\n\n".join(blocks)