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

from __future__ import annotations

__doc__ = """Unified base class for declarative skill plugins."""


import copy
import inspect
from pathlib import Path
from typing import Any

from encre.plugins.manifest import load_manifest_skills
from encre.plugins.types import (
    EncrePlugin,
    PLUGIN_PACKAGE_PREFIXES,
    PluginManifest,
    PluginSource,
    plugin_kind_for_name,
)
from encre.skills.registry import (
    load_skill_definition,
    parse_yaml_frontmatter,
    read_skill_source,
)
from encre.skills.types import SkillSource
from encre.logging_config import get_logger

logger = get_logger(__name__)

SKILL_FILE_NAME = "SKILL.md"


class SkillPlugin(EncrePlugin):
    """Base class for plugins that contribute bundled agent skills.

    Subclasses declare only their differing class attributes (``name``,
    ``display_name``, ``icon``, ``category``, or an explicit ``manifest``).
    :meth:`build_manifest` combines them with the shared system-skill defaults
    into a fresh :class:`PluginManifest` on subclass creation, so every subclass
    still exposes a concrete ``manifest`` class attribute just like hand-written
    ``EncrePlugin`` subclasses.

    ``get_skills``, ``on_activate`` and ``on_deactivate`` are intentionally left
    inherited from :class:`EncrePlugin`: lazy discovery snapshots only treat
    declarative plugins as lazy-loadable when those hooks are not overridden.
    Explicit registry lifecycle is provided by :meth:`activate_skills` and
    :meth:`deactivate_skills` (and :meth:`register_skills` for one-shot
    registration) for callers that manage an :class:`EncreSkillRegistry`.
    """

    #: Plugin manifest metadata defaults shared by bundled system skills.
    name: str = ""
    display_name: str = ""
    icon: str = "assets/icon.svg"
    description: str = ""
    category: str = ""
    version: str = "0.5.1"
    author: str = "Dunimd Team <dunimd@outlook.com>"
    co_authors: list[str] = []
    license: str = "Apache-2.0"
    homepage: str = "https://github.com/mf2023/Encre"
    docs: str = ""
    source: PluginSource = PluginSource.BUNDLED
    tier: str = "system-default"
    dependencies: list[str] = []
    engines: dict[str, str] = {"encre": ">=0.5"}
    activation_events: list[str] = []
    #: Skill packages contribute through the ``skills`` surface, which the
    #: host gates on ``skills:register`` like every other contribution.
    permissions: list[str] = ["skills:register"]
    #: Environment provisioning (see :mod:`encre.plugins.bootstrap`):
    #: required executables, downloadable artifacts, environment-init steps,
    #: custom CLI version probes and child-process environment variables.
    requires_bins: list[str] = []
    binaries: list[dict[str, Any]] = []
    bootstrap: list[dict[str, Any]] = []
    bin_probes: dict[str, Any] = {}
    env: dict[str, str] = {}
    #: Declarative login/credential contract (see :mod:`encre.plugins.auth`).
    auth: dict[str, Any] = {}
    #: Declarative resource grants declared by the package (engine payload,
    #: see :class:`PluginManifest.resources`). A CLI-backed tool declares the
    #: real capabilities of its external binary here.
    resources: dict[str, Any] = {}

    #: Explicit overrides; ``None`` means derive from ``name``/``category``.
    skill_name: str = ""
    provides_skills: list[str] | None = None
    tags: list[str] | None = None

    #: Source attribution used when parsing SKILL.md files outside a manifest.
    skill_source: SkillSource = SkillSource.MANAGED

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "manifest" not in cls.__dict__:
            cls.manifest = cls.build_manifest()

    @classmethod
    def build_manifest(cls) -> PluginManifest:
        """Build a :class:`PluginManifest` from declarative class attributes.

        The kind encoded by the package prefix (``ea-skill-*``, ``ea-tool-*``
        or any other canonical prefix) drives the default tag and the
        description, so a skill-carrying tool package never advertises itself
        as a pure skill.
        """
        bare_name = next(
            (cls.name[len(prefix):] for prefix in PLUGIN_PACKAGE_PREFIXES if cls.name.startswith(prefix)),
            cls.name,
        )
        kind = plugin_kind_for_name(cls.name)
        kind_label = kind.value if kind is not None else "skill"
        skill_name = cls.skill_name or bare_name
        tags = list(
            dict.fromkeys(
                ["system-default", kind_label]
                + ([cls.category] if cls.category else [])
                + (list(cls.tags) if cls.tags is not None else [])
            )
        )
        provides = list(cls.provides_skills) if cls.provides_skills is not None else [skill_name]
        return PluginManifest(
            name=cls.name,
            display_name=cls.display_name,
            icon=cls.icon,
            version=cls.version,
            description=cls.description or f"EA (Encre Agent) system-default {kind_label}: {skill_name}.",
            author=cls.author,
            co_authors=list(cls.co_authors),
            license=cls.license,
            homepage=cls.homepage,
            docs=cls.docs,
            source=cls.source,
            tier=cls.tier,
            dependencies=list(cls.dependencies),
            engines=dict(cls.engines),
            tags=tags,
            provides_skills=provides,
            activation_events=list(cls.activation_events),
            permissions=list(cls.permissions),
            requires_bins=list(cls.requires_bins),
            binaries=[dict(item) for item in cls.binaries],
            bootstrap=[dict(item) for item in cls.bootstrap],
            bin_probes=dict(cls.bin_probes),
            env=dict(cls.env),
            auth=dict(cls.auth),
            resources=dict(cls.resources),
        )

    def __init__(self, manifest: PluginManifest | None = None) -> None:
        base_manifest = manifest if manifest is not None else type(self).manifest
        self.manifest = copy.deepcopy(base_manifest)
        self._active_skill_definitions: dict[str, Any] = {}
        self._active_skill_registry: Any | None = None

    def skill_package_dir(self) -> Path:
        """Return the plugin package directory on disk."""
        pkg_dir = getattr(self.manifest, "pkg_dir", "") or ""
        if pkg_dir:
            return Path(pkg_dir).resolve()
        return Path(inspect.getfile(type(self))).resolve().parent

    def manifest_skill_metadata(self) -> dict[str, Any]:
        """Return manifest-declared skill metadata without touching disk."""
        contributes = getattr(self.manifest, "contributes", None) or {}
        raw_skills = contributes.get("skills", []) if isinstance(contributes, dict) else []
        entries: list[dict[str, str]] = []
        if isinstance(raw_skills, list):
            for item in raw_skills:
                if isinstance(item, dict):
                    entries.append(
                        {
                            "name": str(item.get("name") or ""),
                            "path": str(item.get("path") or ""),
                        }
                    )
                elif isinstance(item, str) and item:
                    entries.append({"name": "", "path": item})
        return {
            "name": self.manifest.name,
            "provides_skills": list(self.manifest.provides_skills or []),
            "contributes_skills": entries,
        }

    def iter_skill_files(self) -> list[Path]:
        """Locate SKILL.md files contributed by the plugin package.

        Manifest ``contributes.skills`` entries take precedence; any remaining
        ``SKILL.md`` files under the package ``skills/`` directory are appended
        (deduplicated) so standalone instances find their skills before
        discovery enrichment runs.
        """
        root = self.skill_package_dir()
        found: list[Path] = []
        seen: set[Path] = set()

        for entry in self.manifest_skill_metadata()["contributes_skills"]:
            rel_path = entry["path"]
            if not rel_path or "\x00" in rel_path:
                continue
            candidate = (root / rel_path).resolve()
            if not candidate.is_relative_to(root):
                continue
            if candidate.is_file() and candidate not in seen:
                seen.add(candidate)
                found.append(candidate)

        skills_dir = root / "skills"
        if skills_dir.is_dir():
            for candidate in sorted(skills_dir.rglob(SKILL_FILE_NAME)):
                resolved = candidate.resolve()
                if resolved.is_file() and resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
        return found

    def read_skill_frontmatter(self, path: str | Path) -> dict[str, Any]:
        """Read and parse YAML frontmatter metadata from one SKILL.md file."""
        target = Path(path)
        if not target.is_absolute():
            target = self.skill_package_dir() / target
        try:
            content = read_skill_source(str(target))
            if not content and target.is_file():
                content = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            logger.debug("Skill frontmatter read failed for %s: %s", target, exc)
            return {}
        metadata, _body = parse_yaml_frontmatter(content)
        return metadata

    def skill_frontmatters(self) -> list[dict[str, Any]]:
        """Parse frontmatter metadata for all contributed SKILL.md files."""
        return [self.read_skill_frontmatter(p) for p in self.iter_skill_files()]

    def _load_contributed_skills(self) -> list[Any]:
        """Load bundled skill definitions from manifest contributions or disk."""
        skills = list(self.get_skills() or [])
        if not skills:
            manifest_skills = load_manifest_skills(self.manifest) if self.manifest.pkg_dir else []
            skills = list(manifest_skills or [])
        if not skills:
            fallback_default = next(
                (
                    self.manifest.name[len(prefix):]
                    for prefix in PLUGIN_PACKAGE_PREFIXES
                    if self.manifest.name.startswith(prefix)
                ),
                self.manifest.name,
            )
            for path in self.iter_skill_files():
                rel_fallback = (
                    path.parent.name if path.parent.name != "skills" else fallback_default
                )
                skill = load_skill_definition(
                    str(path),
                    source=self.skill_source,
                    fallback_name=rel_fallback or fallback_default,
                    fallback_description=str(self.manifest.description or ""),
                )
                if skill is not None:
                    skills.append(skill)
        return skills

    def register_skills(self, registry: Any) -> list[str]:
        """Register the plugin's skill contributions into a skill registry.

        Idempotent per instance: skills already activated by this instance are
        not re-registered. Returns the names newly registered by this call.
        """
        names: list[str] = []
        for skill in self._load_contributed_skills():
            name = getattr(skill, "name", "") or ""
            if not name or name in self._active_skill_definitions:
                continue
            registry.register(skill)
            self._active_skill_definitions[name] = skill
            names.append(name)
        self._active_skill_registry = registry
        return names

    def activate_skills(self, registry: Any) -> list[str]:
        """Activate (register) this plugin's skill contributions in ``registry``."""
        return self.register_skills(registry)

    def deactivate_skills(self, registry: Any | None = None) -> list[str]:
        """Deactivate (unregister) skills previously activated by this instance.

        A skill is only unregistered from ``registry`` when it still maps to the
        exact definition this instance registered, so higher-priority overrides
        supplied by another source are never removed by mistake.
        """
        target = registry if registry is not None else self._active_skill_registry
        removed: list[str] = []
        if target is not None:
            for name, skill in list(self._active_skill_definitions.items()):
                lookup = getattr(target, "lookup", None)
                unregister = getattr(target, "unregister", None)
                if callable(unregister):
                    if not callable(lookup) or lookup(name) is skill:
                        target.unregister(name)
                self._active_skill_definitions.pop(name, None)
                removed.append(name)
            if registry is None or not self._active_skill_definitions:
                self._active_skill_registry = None
        return removed


__all__ = ["SkillPlugin"]
