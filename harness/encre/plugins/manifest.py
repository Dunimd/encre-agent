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

__doc__ = """``encre-plugin.json`` declarative manifest support.

VSCode-style plugins ship a JSON manifest describing their static
contributions (skills, slash commands, templates) and their activation
events.  Two tracks are supported:

- **Declarative track**: a directory with only ``encre-plugin.json`` —
  static contributions (skill files, command definitions, templates)
  become visible at startup without executing any plugin code.
- **Hybrid track**: ``encre-plugin.json`` + ``plugin.py`` — the manifest
  drives metadata, permissions, engines, and lazy activation; the Python
  module provides the imperative :class:`EncrePlugin` implementation.

Both tracks share the same registry, so hand-built ``EncrePlugin``
subclasses keep working unchanged (9.1 dual track).
"""

import json
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource, connector_entry

logger = get_logger("encre.plugins")

MANIFEST_FILENAME = "encre-plugin.json"

_SUPPORTED_ENGINES = {"python", "typescript", "rust"}

#: ``engines`` also carries the harness compatibility range under ``encre``
#: (VSCode-style).  It is a version constraint, not a language runtime, so it
#: is kept alongside :data:`_SUPPORTED_ENGINES` -- ``PluginManifest.encre_engine``
#: documents ``engines = {"encre": ">=0.5"}`` as the form new manifests
#: should declare, and dropping it here made that advice a no-op.
_ENGINE_KEYS = _SUPPORTED_ENGINES | {"encre"}

#: Upper bound for a plugin name — engine permission keys, composite
#: handler ids and log lines all embed it verbatim.
_NAME_MAX_LEN = 128


def is_valid_plugin_name(name: Any) -> bool:
    """True when *name* is safe to use as a plugin identity.

    The name keys the permission engine (resource / UI / tool ownership),
    composite handler ids (``plugin:source:event:ref``) and every log
    line, so it must not carry path separators, ``:`` (which would forge
    composite-key structure), control characters or whitespace padding.
    Length is capped to keep engine keys and log lines bounded.
    """
    if not isinstance(name, str):
        return False
    if not name or len(name) > _NAME_MAX_LEN:
        return False
    if name != name.strip():
        return False
    if name in (".", "..") or name.startswith(".") or name.endswith("."):
        return False
    stem = name.split(".", 1)[0].upper()
    if stem in ("CON", "PRN", "AUX", "NUL") or (
        len(stem) == 4 and stem[:3] in ("COM", "LPT") and stem[3] in "123456789"
    ):
        return False
    return not any(ch in (":", "\\", "/") or ord(ch) < 0x20 or ch == "\x7f" for ch in name)


def load_manifest(path: Path) -> PluginManifest | None:
    """Parse an ``encre-plugin.json`` file into a :class:`PluginManifest`.

    Returns ``None`` when the file is missing or invalid.  Unknown keys
    are ignored; required fields are ``name`` and ``version``.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except Exception as e:
        logger.warning("Invalid manifest %s: %s", path, e)
        return None
    if not isinstance(raw, dict):
        logger.warning("Manifest %s must be a JSON object", path)
        return None
    name = raw.get("name")
    version = raw.get("version")
    if not name or not version:
        logger.warning("Manifest %s missing 'name' or 'version'", path)
        return None
    if not is_valid_plugin_name(name):
        logger.warning("Manifest %s has an invalid plugin name; rejected", path)
        return None
    # Required-field gate: identity, provenance and activation semantics
    # must all be stated explicitly — an empty-ish manifest is rejected so
    # the plugin market never shows half-baked entries.
    required = (
        "description",
        "icon",
        "author",
        "license",
        "tags",
        "tier",
        "engines",
        "activation",
        "permissions",
    )
    missing = [k for k in required if k not in raw]
    if missing:
        logger.warning("Manifest %s missing required field(s): %s", path, ", ".join(missing))
        return None

    contributes = raw.get("contributes") or {}
    provides_skills = [
        s.get("name", Path(str(s.get("path", ""))).stem)
        if isinstance(s, dict)
        else Path(str(s)).stem
        for s in contributes.get("skills", [])
    ]
    provides_tools = [
        t.get("name", "?") if isinstance(t, dict) else str(t) for t in contributes.get("tools", [])
    ]
    provides_backends = list((contributes.get("backends") or {}).keys())

    tools_meta = [
        entry
        for entry in (contributes.get("tools_meta") or [])
        if isinstance(entry, dict) and entry.get("name")
    ]

    # Connector / agent contributions.  ``contributes.connectors`` is the one
    # declarative list for every connector subtype: each entry carries
    # ``kind`` (``"im"`` or ``"mcp"``) and ``name`` (for MCP the remaining
    # fields are the server config).  ``contributes.agents`` entries are
    # sub-agent definitions (``SubAgentConfig`` dict shape).  Both are
    # declarative — no plugin code is required.
    provides_connectors: list[dict[str, Any]] = []
    for raw_entry in contributes.get("connectors") or []:
        if not isinstance(raw_entry, dict):
            continue
        try:
            provides_connectors.append(
                connector_entry(
                    raw_entry.get("kind", ""),
                    raw_entry.get("name", ""),
                    **{k: v for k, v in raw_entry.items() if k not in ("kind", "name")},
                )
            )
        except ValueError as exc:
            logger.warning("Manifest %s has invalid connector entry: %s", path, exc)
    provides_agent = [dict(e) for e in (contributes.get("agents") or []) if isinstance(e, dict)]
    # ``contributes.rules`` entries are either ``{name, path}`` (markdown file
    # relative to the package) or ``{name, content}`` inline rule documents.
    # Every rule is owned by the plugin that declares it; the legacy global /
    # project rule scanning is gone.
    provides_rules = [
        r.get("name", Path(str(r.get("path", ""))).stem)
        if isinstance(r, dict)
        else Path(str(r)).stem
        for r in contributes.get("rules", []) or []
    ]

    # Declarative hook registrations: ``contributes.hooks`` entries are
    # ``{"event": ..., "handler": "module:func", "priority"?: ..., "timeout"?: ...}``.
    # Handlers are imported and registered onto the arbitration chain at
    # activation (see ``_register_manifest_contributions``).
    provides_hooks = [
        {
            "event": str(e.get("event", "")),
            "handler": str(e.get("handler", "")),
            "priority": e.get("priority", 100),
            "timeout": e.get("timeout", 5),
        }
        for e in (contributes.get("hooks") or [])
        if isinstance(e, dict)
        and str(e.get("event", "")).strip()
        and str(e.get("handler", "")).strip()
    ]

    # Per-tool danger levels (``tool_name`` -> safe|high|critical) and the
    # fail-closed resource grants.  Without these being read, a JSON-only
    # plugin would have no way to reach ``context.resources`` at all: the
    # engine denies everything it has not been granted.
    danger_levels = {
        str(k): str(v) for k, v in (raw.get("danger_levels") or {}).items() if isinstance(v, str)
    }
    resources = raw.get("resources") if isinstance(raw.get("resources"), dict) else {}
    ui_permissions = (
        raw.get("ui_permissions") if isinstance(raw.get("ui_permissions"), dict) else {}
    )
    resource_limits = (
        raw.get("resource_limits") if isinstance(raw.get("resource_limits"), dict) else {}
    )
    transport = str(raw.get("transport") or "local")
    factory = str(raw.get("factory", "") or "")
    pkg_dir = str(raw.get("pkg_dir", "") or path.resolve().parent)

    manifest = PluginManifest(
        name=str(name),
        version=str(version),
        description=str(raw.get("description", "")),
        icon=str(raw.get("icon", "")),
        hidden=bool(raw.get("hidden", False)),
        author=str(raw.get("author", "")),
        co_authors=[str(a).strip() for a in (raw.get("co_authors") or []) if str(a).strip()],
        license=str(raw.get("license", "")),
        homepage=str(raw.get("homepage", "")),
        email=str(raw.get("email", "")),
        repository=str(raw.get("repository", "")),
        docs=str(raw.get("docs", "")),
        source=PluginSource.PROJECT,
        tier=str(raw.get("tier", "user")),
        dependencies=list(raw.get("dependencies", [])),
        tags=list(raw.get("tags", [])),
        provides_tools=provides_tools,
        provides_skills=provides_skills,
        provides_backends=provides_backends,
        activation=str(raw.get("activation", "") or "") or "deferred",
        activation_events=list(raw.get("activationEvents") or raw.get("activation_events") or []),
        permissions=list(raw.get("permissions", [])),
        engines={k: str(v) for k, v in (raw.get("engines") or {}).items() if k in _ENGINE_KEYS},
        contributes=contributes,
        tools_meta=tools_meta,
        provides_connectors=provides_connectors,
        provides_agent=provides_agent,
        provides_rules=provides_rules,
        provides_hooks=provides_hooks,
        transport=transport,
        allow_local=bool(raw.get("allow_local", False)),
        factory=factory,
        pkg_dir=pkg_dir,
        require_isolation=bool(raw.get("require_isolation", True)),
        allow_unisolated=bool(raw.get("allow_unisolated", False)),
        module_file=str(raw.get("module_file", "") or ""),
        endpoint=str(raw.get("endpoint", "")),
        resource_limits=resource_limits,
        danger_levels=danger_levels,
        resources=resources,
        ui_permissions=ui_permissions,
        requires_bins=[str(b).strip() for b in (raw.get("requires_bins") or []) if str(b).strip()],
        binaries=[dict(item) for item in (raw.get("binaries") or []) if isinstance(item, dict)],
        bootstrap=[dict(item) for item in (raw.get("bootstrap") or []) if isinstance(item, dict)],
        bin_probes={
            str(k).strip(): v
            for k, v in (raw.get("bin_probes") or {}).items()
            if str(k).strip() and isinstance(v, (str, list, dict))
        },
        env={str(k): str(v) for k, v in (raw.get("env") or {}).items() if str(k).strip()},
        auth=dict(raw.get("auth") or {}) if isinstance(raw.get("auth"), dict) else {},
    )
    return manifest


def _resolve_package_file(pkg_dir: str, rel: str) -> Path | None:
    """Resolve *rel* inside *pkg_dir*, rejecting paths that escape the package."""
    root_s = str(pkg_dir or "").strip()
    rel_s = str(rel or "").strip()
    if not root_s or not rel_s:
        return None
    root = Path(root_s).resolve()
    candidate = (root / rel_s).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def load_manifest_skills(manifest: PluginManifest) -> list[Any]:
    """Load skills declared in ``contributes.skills`` of *manifest*.

    Each entry is ``{name?, path}`` (path relative to the plugin package) or
    a bare relative path string.  Files are parsed with the canonical skill
    parser so frontmatter fields (description, hidden, aliases, resources,
    …) behave exactly like every other skill.  Ownership stays with the
    plugin: only activated plugins' skills enter the registry.
    """
    from encre.skills.registry import load_skill_definition
    from encre.skills.types import SkillSource

    skills: list[Any] = []
    for entry in manifest.contributes.get("skills", []) or []:
        try:
            if isinstance(entry, dict):
                name = str(entry.get("name", "") or "")
                rel = str(entry.get("path", "") or "")
            else:
                name, rel = "", str(entry or "")
            skill_path = _resolve_package_file(manifest.pkg_dir, rel)
            if skill_path is None:
                continue
            skill = load_skill_definition(
                str(skill_path),
                source=SkillSource.MANAGED,
                fallback_name=name or skill_path.parent.name,
            )
            if skill is not None:
                skills.append(skill)
        except Exception as e:
            logger.warning("Plugin '%s' skill load failed: %s", manifest.name, e)
    return skills


def load_manifest_rules(manifest: PluginManifest) -> list[dict[str, Any]]:
    """Load rules declared in ``contributes.rules`` of *manifest*.

    Entries are ``{name?, path}`` (markdown file relative to the package) or
    ``{name, content}`` inline rule documents.  Returns JSON-friendly dicts
    carrying ``name``, ``title``, ``description``, ``content``, ``path``,
    ``plugin``, ``modified`` and ``size`` — the same shape the desktop rules
    list renders.
    """
    rules: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in manifest.contributes.get("rules", []) or []:
        try:
            if isinstance(entry, str):
                entry = {"path": entry}
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name", "") or "").strip()
            rel = str(entry.get("path", "") or "").strip()
            content = str(entry.get("content", "") or "")
            file_path = ""
            modified = 0.0
            if rel:
                resolved = _resolve_package_file(manifest.pkg_dir, rel)
                if resolved is None:
                    continue
                file_path = str(resolved)
                if not content:
                    content = resolved.read_text(encoding="utf-8-sig", errors="ignore")
                if not name:
                    name = resolved.stem
                try:
                    modified = resolved.stat().st_mtime
                except OSError:
                    modified = 0.0
            if not name or not content.strip() or name in seen:
                continue
            seen.add(name)
            rules.append(
                {
                    "name": name,
                    "title": str(entry.get("title") or name),
                    "description": str(entry.get("description") or ""),
                    "content": content,
                    "path": file_path or f"plugin://{manifest.name}/rules/{name}.md",
                    "plugin": manifest.name,
                    "modified": modified,
                    "size": len(content.encode("utf-8")),
                }
            )
        except Exception as e:
            logger.warning("Plugin '%s' rule load failed: %s", manifest.name, e)
    return rules


class DeclarativePlugin(EncrePlugin):
    """A plugin defined purely by ``encre-plugin.json`` (no Python code).

    Static contributions are served straight from the manifest:
    - ``contributes.skills``: list of ``{name, path}`` relative SKILL.md paths
    - ``contributes.rules``: list of ``{name, path}`` or ``{name, content}`` rules
    - ``contributes.commands``: list of slash-command definitions
    - ``contributes.templates``: list of template definitions

    No side effects occur at load time; the instance is inert until the
    host activates it, and its code (if any) is only imported when an
    activation event fires (lazy activation, 9.4).
    """

    _declarative_static = True

    def __init__(self, manifest: PluginManifest, plugin_dir: Path) -> None:
        self.manifest = manifest
        self._dir = plugin_dir
        # Manifest UI entries may reference compiled files (`ui/plugin.js`);
        # the registry resolves those against the package directory.
        if not manifest.pkg_dir:
            manifest.pkg_dir = str(plugin_dir)

    def get_skills(self) -> list[Any]:
        """Load skill files declared in ``contributes.skills``."""
        return load_manifest_skills(self.manifest)

    def get_commands(self) -> list[dict[str, Any]]:
        """Return slash-command definitions from ``contributes.commands``."""
        return list(self.manifest.contributes.get("commands", []))

    def get_templates(self) -> list[dict[str, Any]]:
        """Return template definitions from ``contributes.templates``."""
        return list(self.manifest.contributes.get("templates", []))

    def get_tool_meta(self) -> list[dict[str, Any]]:
        """Return tool presentation overrides from ``contributes.tools_meta``."""
        return list(self.manifest.contributes.get("tools_meta", []))
