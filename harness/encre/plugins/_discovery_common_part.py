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
import ast
import threading
from pathlib import Path
from typing import Any
from encre.logging_config import get_logger
from encre.plugins.types import EncrePlugin, PluginManifest, PLUGIN_PACKAGE_PREFIXES, connector_is

logger = get_logger("encre.plugins")

_ENTRY_POINT_GROUP = "encre.plugins"


_EA_ENTRY_POINT_GROUP = "ea.plugins"


_IMPORT_LOCK = threading.RLock()


_EA_PACKAGE_DIR_PREFIXES = PLUGIN_PACKAGE_PREFIXES


def _attach_packaged_contributions(manifest: PluginManifest, pkg: Any) -> None:
    """Mirror packaged ``skills/`` and ``rules/`` trees into *manifest*.

    Discovery is the only place that knows the package layout; recording the
    relative file paths in ``contributes`` lets the plugin itself load its
    skills/rules through ``get_skills()`` / ``get_rules()`` when activated.
    ``provides_skills`` / ``provides_rules`` are kept as the flat capability
    name lists the lifecycle snapshot and the market display advertise.
    """
    from encre.plugins.ea_scan import packaged_rules, packaged_skill_entries, packaged_skills

    packaged = packaged_skills(pkg)
    if packaged:
        manifest.provides_skills = list(
            dict.fromkeys([*(manifest.provides_skills or []), *packaged])
        )
    elif not manifest.provides_skills:
        manifest.provides_skills = []

    contributes = dict(manifest.contributes or {})
    skill_entries = packaged_skill_entries(pkg)
    if skill_entries:
        existing = list(contributes.get("skills") or [])
        seen_paths = {str(e.get("path", "")) if isinstance(e, dict) else str(e) for e in existing}
        for entry in skill_entries:
            if entry["path"] not in seen_paths:
                existing.append(entry)
                seen_paths.add(entry["path"])
        contributes["skills"] = existing

    rule_entries = packaged_rules(pkg)
    if rule_entries:
        existing_rules = list(contributes.get("rules") or [])
        seen_rules = {
            str(e.get("path", "")) if isinstance(e, dict) else str(e) for e in existing_rules
        }
        for entry in rule_entries:
            if entry["path"] not in seen_rules:
                existing_rules.append(entry)
                seen_rules.add(entry["path"])
        contributes["rules"] = existing_rules
    manifest.contributes = contributes

    declared_rule_names = [
        (e.get("name") or Path(str(e.get("path", ""))).stem)
        if isinstance(e, dict)
        else Path(str(e)).stem
        for e in (contributes.get("rules") or [])
        if isinstance(e, dict) or isinstance(e, str)
    ]
    all_rule_names = [*(manifest.provides_rules or []), *declared_rule_names]
    if all_rule_names:
        manifest.provides_rules = list(dict.fromkeys(n for n in all_rule_names if n))


class _StaticToolDescriptor:
    """Inert tool metadata for an out-of-process shell (never executes in host)."""

    def __init__(
        self, name: str, description: str = "", input_schema: dict[str, Any] | None = None
    ) -> None:
        self.name = name
        self.description = description
        self.input_schema = (
            input_schema if isinstance(input_schema, dict) else {"type": "object", "properties": {}}
        )
        self.category = "general"
        self.intents = ["general"]

    def execute(self, **kwargs: Any) -> Any:
        raise RuntimeError(
            f"Tool '{self.name}' belongs to an out-of-process plugin; activate it first"
        )


class _ProcessLazyPlugin(EncrePlugin):
    """Out-of-process shell for untrusted plugin code.

    Holds static manifest metadata only — never imports ``plugin.py`` or
    calls ``create_plugin()`` in the host.  Activation runs through the
    registry's process transport in an isolated worker.
    """

    def __init__(self, manifest: PluginManifest) -> None:
        self.manifest = manifest

    def get_tools(self) -> list[Any]:
        descriptions: dict[str, dict[str, Any]] = {}
        for entry in (self.manifest.contributes or {}).get("tools", []) or []:
            if isinstance(entry, dict) and entry.get("name"):
                descriptions[str(entry["name"])] = entry
        names: list[str] = []
        for name in self.manifest.provides_tools or []:
            text = str(name)
            if text and text not in names:
                names.append(text)
        for name in descriptions:
            if name not in names:
                names.append(name)
        return [
            _StaticToolDescriptor(
                name,
                str(
                    descriptions.get(name, {}).get("description", "")
                    or self.manifest.description
                    or name
                ),
                descriptions.get(name, {}).get("input_schema"),
            )
            for name in names
        ]


_STATIC_LITERAL_FIELDS = frozenset(
    {
        "name",
        "version",
        "description",
        "display_name",
        "icon",
        "author",
        "co_authors",
        "license",
        "provides_tools",
        "provides_skills",
        "provides_hooks",
        "provides_backends",
        "provides_connectors",
        "provides_agent",
        "permissions",
        "tags",
        "activation",
        "activation_events",
        "engines",
        "contributes",
        "danger_levels",
    }
)


def _static_plugin_meta(py_file: Path) -> dict[str, Any]:
    """Extract literal ``PluginManifest(...)`` keyword arguments via AST only.

    Uses ``ast.literal_eval`` exclusively: module code is never imported,
    compiled to bytecode, or executed.
    """
    try:
        text = py_file.read_text(encoding="utf-8-sig")
    except OSError as exc:
        logger.debug("Cannot read plugin source %s: %s", py_file, exc)
        return {}
    try:
        tree = ast.parse(text, filename=str(py_file))
    except SyntaxError as exc:
        logger.debug("Cannot parse plugin source %s: %s", py_file, exc)
        return {}
    out: dict[str, Any] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_manifest_call = (isinstance(func, ast.Name) and func.id == "PluginManifest") or (
            isinstance(func, ast.Attribute) and func.attr == "PluginManifest"
        )
        if not is_manifest_call:
            continue
        for kw in node.keywords:
            if kw.arg in _STATIC_LITERAL_FIELDS and kw.arg not in out:
                try:
                    out[kw.arg] = ast.literal_eval(kw.value)
                except (ValueError, TypeError, SyntaxError):
                    continue
    return out


def _is_product_generated(manifest: Any) -> bool:
    """True for a standalone connector package written for a configured connector.

    ``encre`` generates these packages when an IM or MCP connector is added
    through the unified connector pipeline (for example
    ``tags = ["connector", "mcp", "source:user", "generated"]`` and one
    ``provides_connectors`` descriptor with its ``kind``).  The user already
    approved the connector by configuring it, so a second activation dialog
    would be a bug.  Connectors embedded in a normal plugin stay part of that
    plugin package: the built-in web search talks to Exa inside
    :class:`encre.search.manager.EncreSearchManager` and is not a plugin.
    """
    tags = {str(tag).strip().lower() for tag in (getattr(manifest, "tags", None) or [])}
    connectors = getattr(manifest, "provides_connectors", None) or []
    return "generated" in tags and any(connector_is(entry) for entry in connectors)
