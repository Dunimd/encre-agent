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
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from encre.plugins.manifest import is_valid_plugin_name
from encre.plugins.types import (
    PLUGIN_PACKAGE_PREFIXES,
    ConnectorKind,
    PluginKind,
    connector_entry,
    plugin_package_prefix,
)

KIND_CONTRIBUTES_KEY: dict[str, str] = {
    "skill": "skills",
    "rule": "rules",
    "connector": "connectors",
    "agent": "agents",
}


KIND_PROVIDES_FIELD: dict[str, str] = {
    "skill": "provides_skills",
    "rule": "provides_rules",
    "connector": "provides_connectors",
    "agent": "provides_agent",
}


_KIND_ICONS: dict[str, str] = {
    "skill": "sparkles",
    "rule": "list-checks",
    "connector": "plug",
    "agent": "bot",
}


_SAFE_RE = re.compile(r"[^\w.-]+", re.UNICODE)


_SIG_FILENAME = "encre-plugin.sig"


_MAX_ZIP_BYTES = 32 * 1024 * 1024


_MAX_UNPACKED_BYTES = 128 * 1024 * 1024


_EA_PKG_PREFIXES = PLUGIN_PACKAGE_PREFIXES

#: Contribution kind -> plugin kind it is packaged as.  A skill becomes a
#: skill package, connector contributions (every IM/MCP subtype) and
#: sub-agents become connector packages, and rules become core plugins
#: applied to the agent base.
_KIND_TO_PLUGIN_KIND: dict[str, PluginKind] = {
    "skill": PluginKind.SKILL,
    "rule": PluginKind.CORE,
    "connector": PluginKind.CONNECTOR,
    "agent": PluginKind.CONNECTOR,
}


def _safe_pkg_name(name: str) -> str:
    """Normalise an uploaded package name into a safe filesystem suffix."""
    cleaned = "".join(c if c.isalnum() or c in "._-" else "-" for c in name)
    return (cleaned.strip(".-") or "item")[:64]


def package_name(kind: str, name: str, *, connector_kind: str = "") -> str:
    """Return the canonical plugin identity for a converted contribution.

    One naming rule for every install surface: the package prefix follows
    the four plugin kinds (``ea-skill-*`` for skills, ``ea-connector-*`` for
    connectors and sub-agents, ``ea-plugin-*`` for rules/core plugins).
    Connector packages keep their subtype in the suffix
    (``ea-connector-mcp-*`` / ``ea-connector-im-*``) so the distinction
    between MCP and IM connectors stays visible while both remain connector
    kinds.  The name is lowercased; everything outside ``\\w``, ``.`` and
    ``-`` collapses to ``-`` (``\\w`` is Unicode-aware, so CJK names survive
    intact).  The result falls back to ``item`` when nothing usable remains.
    Raises ``ValueError`` when *kind* is unknown or the result is not a valid
    plugin name.
    """
    if kind not in KIND_CONTRIBUTES_KEY:
        raise ValueError(f"unsupported package kind '{kind}'")
    safe = _SAFE_RE.sub("-", str(name).strip()).lower().strip(".-")[:64].strip(".-")
    if not safe:
        safe = "item"
    prefix = plugin_package_prefix(_KIND_TO_PLUGIN_KIND[kind])
    if kind == "connector":
        subtype = str(connector_kind or "").strip().lower()
        if subtype not in ("im", "mcp"):
            raise ValueError(f"unsupported connector kind '{connector_kind}'")
        ident = f"{prefix}{subtype}-{safe}"
    elif kind in ("agent", "rule"):
        ident = f"{prefix}{kind}-{safe}"
    else:
        ident = f"{prefix}{safe}"
    if not is_valid_plugin_name(ident):
        raise ValueError(f"invalid plugin name '{ident}'")
    return ident


@dataclass
class PackageSpec:
    """A contribution converted into a standard EA Python plugin package."""

    kind: str
    name: str
    description: str = ""
    #: Connector subtype when ``kind == "connector"``: ``"im"`` or ``"mcp"``.
    #: Every other contribution kind leaves this empty.
    connector_kind: str = ""
    entries: list[dict[str, Any]] = field(default_factory=list)
    #: Static payload files written inside the package module directory
    #: (relative path -> text).
    files: dict[str, str] = field(default_factory=dict)
    #: Directory tree copied into the package before ``files`` are written.
    source_dir: Path | None = None
    #: Fixed plugin identity; empty means derive it from ``kind`` and ``name``.
    ident: str = ""
    display_name: str = ""
    author: str = "user"
    source: str = "user"
    #: Extra ``provides_*`` manifest fields (legacy multi-contribution packages).
    provides: dict[str, Any] = field(default_factory=dict)
    #: Copy the static payload straight into the package module directory
    #: instead of the per-skill ``skills/<name>/`` subdirectory.
    root_payload: bool = False

    def __post_init__(self) -> None:
        if self.kind not in KIND_CONTRIBUTES_KEY:
            raise ValueError(f"unsupported package kind '{self.kind}'")
        if self.kind == "connector":
            if self.connector_kind not in ("im", "mcp"):
                raise ValueError(
                    f"connector package requires connector_kind 'im' or 'mcp', got '{self.connector_kind}'"
                )
        if self.ident and not is_valid_plugin_name(self.ident):
            raise ValueError(f"invalid plugin name '{self.ident}'")

    @property
    def plugin_name(self) -> str:
        if self.ident:
            return self.ident
        return package_name(self.kind, self.name, connector_kind=self.connector_kind)


def _skill_md(name: str, description: str, body: str) -> tuple[str, str]:
    """Return ``(skill_name, SKILL.md text)`` with valid YAML frontmatter."""
    text = body.lstrip("\ufeff \t\r\n")
    skill_name = name.strip().lower().replace("_", "-")
    if text.startswith("---"):
        fm_end = text.find("\n---", 3)
        front = text[: fm_end if fm_end != -1 else len(text)]
        match = re.search(r"^name:\s*[\"']?([^\"'\n]+)[\"']?\s*$", front, re.MULTILINE)
        if match:
            parsed = match.group(1).strip().lower().replace("_", "-")
            if parsed:
                skill_name = parsed
        return skill_name, body
    summary = " ".join((description or "").split()) or skill_name
    header = (
        "---\n"
        f"name: {json.dumps(skill_name, ensure_ascii=False)}\n"
        f"description: {json.dumps(summary, ensure_ascii=False)}\n"
        "---\n\n"
    )
    return skill_name, header + text


def skill_spec(name: str, description: str, body: str, *, source: str = "user") -> PackageSpec:
    """Convert a skill (SKILL.md text) into a standard package spec."""
    if not str(name).strip():
        raise ValueError("a skill requires a 'name'")
    if not body.strip():
        raise ValueError("skill body is empty")
    skill_name, text = _skill_md(str(name), description, body)
    return PackageSpec(
        kind="skill",
        name=skill_name,
        description=description or f"Skill plugin: {skill_name}",
        entries=[{"name": skill_name, "path": f"skills/{_safe_pkg_name(skill_name)}/SKILL.md"}],
        files={"SKILL.md": text},
        source=source,
    )


def connector_spec(
    kind: ConnectorKind | str,
    name: str,
    payload: dict[str, Any] | None = None,
    *,
    source: str = "user",
) -> PackageSpec:
    """Convert one connector payload into a standard connector package spec.

    Both connector subtypes share this one builder.  ``mcp`` validates the
    Model Context Protocol server config (``command``/``args`` or ``url``) and
    keeps its subtype-specific fields in the descriptor; ``im`` takes the
    platform key as its payload name.  The resulting :class:`PackageSpec` is
    the unified ``kind="connector"`` kind with ``connector_kind`` carrying the
    distinction.

    Args:
        kind: Connector subtype (``ConnectorKind`` or ``"im"``/``"mcp"``).
        name: Connector identity (server name or platform key).
        payload: Subtype-specific config; for MCP the server config dict.
        source: Ownership tag recorded in the generated manifest.

    Returns:
        A :class:`PackageSpec` for a connector package.

    Raises:
        ValueError: Missing/invalid name, unsupported kind, or invalid payload.
    """
    resolved = kind if isinstance(kind, ConnectorKind) else ConnectorKind(str(kind).strip().lower())
    clean_name = str(name or "").strip()
    if not clean_name:
        raise ValueError(f"a {resolved.value} connector requires a 'name'")
    raw_payload = dict(payload) if isinstance(payload, dict) else {}
    if resolved is ConnectorKind.MCP:
        from encre.search.config import is_internal_mcp_server_name

        if is_internal_mcp_server_name(clean_name):
            raise ValueError(
                f"MCP server '{clean_name}' is an internal call of the built-in web search "
                "and cannot be installed as a plugin"
            )
        fields = {k: v for k, v in raw_payload.items() if k not in ("name", "kind")}
        if not fields.get("command") and not fields.get("url"):
            raise ValueError("an MCP server needs 'command' (stdio) or 'url' (HTTP)")
        if fields.get("command") and fields.get("url"):
            raise ValueError("specify either 'command' or 'url', not both")
        fields.setdefault("type", "stdio" if fields.get("command") else "http")
        entry = connector_entry(ConnectorKind.MCP, clean_name, **fields)
        description = f"MCP connector plugin: {clean_name}"
    else:
        fields = {k: v for k, v in raw_payload.items() if k not in ("name", "kind")}
        entry = connector_entry(ConnectorKind.IM, clean_name, **fields)
        description = f"IM connector plugin: {clean_name}"
    return PackageSpec(
        kind="connector",
        connector_kind=resolved.value,
        name=clean_name,
        description=description,
        entries=[entry],
        source=source,
    )


def agent_spec(definition: dict[str, Any], *, source: str = "user") -> PackageSpec:
    """Convert a sub-agent definition into a standard package spec."""
    name = str(definition.get("name", "")).strip()
    if not name:
        raise ValueError("a sub-agent definition requires a 'name'")
    clean = dict(definition)
    clean["name"] = name
    return PackageSpec(
        kind="agent",
        name=name,
        description=str(definition.get("description", "")) or f"Agent plugin: {name}",
        entries=[clean],
        display_name=name,
        source=source,
    )
