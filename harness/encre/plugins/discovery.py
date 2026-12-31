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

__doc__ = """Plugin discovery / loading collaborator for :class:`PluginRegistry`.

A pure leaf: it imports nothing from :mod:`encre.plugins.registry`, so the
dependency arrow stays one-way (``registry -> discovery``).  It owns the
:class:`PluginDiscovery` mixin -- finding plugins (entry points, EA packages,
directory scans), loading their code from disk, merging JSON manifests, and
registering them (eagerly or as pending/lazy) with the registry.
"""


import asyncio as asyncio


import importlib


import importlib.metadata


import importlib.util


import os as os


import sys


import threading as threading


import tomllib as tomllib


from pathlib import Path


from typing import Any  # noqa: F401


from encre.logging_config import get_logger


from encre.plugins._deps import _tier_to_source  # noqa: F401


from encre.plugins.integrity import verify_integrity as _verify_integrity  # noqa: F401


from encre.plugins.manifest import MANIFEST_FILENAME as _MANIFEST_FILENAME  # noqa: F401


from encre.plugins.manifest import DeclarativePlugin as _DeclarativePlugin  # noqa: F401


from encre.plugins.manifest import is_valid_plugin_name as _is_valid_plugin_name


from encre.plugins.manifest import load_manifest as _load_manifest  # noqa: F401


from encre.plugins.types import PluginManifest, PluginSource, PluginState
from encre.plugins.types import EncrePlugin  # noqa: F401


from ._discovery_common_part import (
    _ENTRY_POINT_GROUP as _ENTRY_POINT_GROUP,
    _EA_ENTRY_POINT_GROUP as _EA_ENTRY_POINT_GROUP,
    _ProcessLazyPlugin as _ProcessLazyPlugin,
)
from ._discovery_common_part import _IMPORT_LOCK as _IMPORT_LOCK  # noqa: F401
from ._discovery_common_part import _EA_PACKAGE_DIR_PREFIXES as _EA_PACKAGE_DIR_PREFIXES  # noqa: F401
from ._discovery_common_part import _attach_packaged_contributions as _attach_packaged_contributions  # noqa: F401
from ._discovery_common_part import _is_product_generated as _is_product_generated  # noqa: F401

from ._discovery_ea_part import _PluginDiscoveryEaMixin as _PluginDiscoveryEaMixin

from ._discovery_loader_part import _PluginDiscoveryLoaderMixin as _PluginDiscoveryLoaderMixin


logger = get_logger("encre.plugins")


_HOST_DIST_NAMES = frozenset({"encre", "encre-agent", "encre-harness", "encre-cli", "encre-agent-cli"})


def _is_host_distribution(ep: Any) -> bool:
    """True when an entry point belongs to Encre's own distribution."""
    dist = getattr(ep, "dist", None)
    meta = getattr(dist, "metadata", None)
    try:
        dist_name = str(meta.get("Name") or "").strip().lower() if meta is not None else ""
    except Exception:
        dist_name = ""
    return dist_name in _HOST_DIST_NAMES


def _entry_point_module_name(ep: Any) -> str:
    mod = str(getattr(ep, "module_name", "") or "").strip()
    if not mod:
        mod = str(getattr(ep, "value", "") or "").split(":", 1)[0].strip()
    return mod


def _candidate_site_roots(ep: Any) -> list[Path]:
    """Existing candidate roots where module files live (pure path checks, no imports)."""
    roots: list[Path] = []
    for entry in sys.path:
        if entry and isinstance(entry, str):
            p = Path(entry)
            if p.is_dir() and p not in roots:
                roots.append(p)
    dist = getattr(ep, "dist", None)
    if dist is not None:
        try:
            loc = Path(str(dist.locate_file("")))
            if loc.is_dir() and loc not in roots:
                roots.append(loc)
        except Exception as exc:
            logger.debug("entry-point locate_file probe failed: %s", exc)
        try:
            import json

            direct = dist.read_text("direct_url.json")
            if direct:
                url = str(json.loads(direct).get("url") or "")
                if url.startswith("file:///"):
                    path_part = url[8:]
                    cand = Path(path_part) if (len(path_part) >= 3 and path_part[2] == ":") else Path("/" + path_part)
                    if cand.is_dir() and cand not in roots:
                        roots.append(cand)
        except Exception as exc:
            logger.debug("entry-point direct_url.json probe failed: %s", exc)
    return roots


def _entry_point_source_files(ep: Any) -> list[Path]:
    """Locate plugin ``.py`` files on disk without executing any plugin code."""
    module_name = _entry_point_module_name(ep)
    parts = module_name.split(".") if module_name else []
    if not parts or not all(p.isidentifier() for p in parts):
        return []
    rel_mod = Path(*parts)
    for base in _candidate_site_roots(ep):
        for candidate in (base / rel_mod.with_suffix(".py"), base / rel_mod / "__init__.py"):
            if not candidate.is_file():
                continue
            scan_set: set[Path] = {candidate.resolve()}
            top_dir = base / parts[0]
            try:
                # Only descend into a genuine package subdirectory, never a site-packages root.
                if (len(parts) > 1 or candidate.name == "__init__.py") and top_dir.is_dir() and top_dir.resolve().parent == base.resolve():
                    for py in top_dir.rglob("*.py"):
                        if "__pycache__" not in py.parts:
                            scan_set.add(py.resolve())
            except OSError as exc:
                logger.debug("entry-point package walk failed under %s: %s", top_dir, exc)
            return sorted(scan_set)
    return []


def _entry_point_loader(ep: Any, name: str) -> Any:
    """Build a PENDING loader that gates on ``sdk_guard`` before importing."""

    def _load() -> Any:
        from encre.plugins.sdk_guard import enforce as sdk_enforce

        if not _is_host_distribution(ep):
            for file in _entry_point_source_files(ep):
                sdk_enforce(file, strict=True, plugin=name)
        loaded = ep.load()
        plugin = loaded() if callable(loaded) else loaded
        manifest = getattr(plugin, "manifest", None)
        if manifest is not None:
            ep_value = str(getattr(ep, "value", "") or "")
            if not getattr(manifest, "factory", "") and ":" in ep_value:
                try:
                    manifest.factory = ep_value
                except Exception as exc:
                    logger.debug("entry-point manifest.factory assignment skipped for %s: %s", name, exc)
            if not getattr(manifest, "pkg_dir", ""):
                files = _entry_point_source_files(ep)
                if files:
                    first = files[0]
                    top_name = _entry_point_module_name(ep).split(".", 1)[0]
                    pkg_root = first.parent
                    for parent in first.parents:
                        if parent.name == top_name:
                            pkg_root = parent
                            break
                    try:
                        manifest.pkg_dir = str(pkg_root)
                    except Exception as exc:
                        logger.debug("entry-point manifest.pkg_dir assignment skipped for %s: %s", name, exc)
        return plugin

    return _load


#: Per-discovery-pass entry point cache (owned by this module namespace so
#: ``discover_all`` reset and ``_entry_points_in`` lookup share one global).
_ENTRY_POINTS_CACHE: list[Any] | None = None


def _entry_points_in(group: str) -> list[Any]:
    """Entry points of *group* from the per-discovery-pass scan."""
    global _ENTRY_POINTS_CACHE
    if _ENTRY_POINTS_CACHE is None:
        try:
            eps = importlib.metadata.entry_points()
            _ENTRY_POINTS_CACHE = (
                [ep for items in eps.values() for ep in items]
                if isinstance(eps, dict)  # Python < 3.12 SelectableGroups
                else list(eps)
            )
        except Exception:
            _ENTRY_POINTS_CACHE = []
    return [ep for ep in _ENTRY_POINTS_CACHE if getattr(ep, "group", "") == group]


class PluginDiscovery(_PluginDiscoveryEaMixin, _PluginDiscoveryLoaderMixin):
    """Mixin: plugin discovery and loading for a registry.

    Duck-typed against the host registry (``self._plugins``,
    ``self._manifests``, ``self._states``, ``self._pending``,
    ``self._lazy_registered``, ``self.host``, and the register/activate
    methods it calls back into).
    """

    def _register_entry_point_shell(self, ep: Any) -> None:
        """Register a pip entry-point plugin for default auto-activation.

        ``ep.load()`` imports the plugin module, so it must not run during
        discovery.  Static metadata comes from the distribution metadata
        (version/summary/author) which is data, not code; activation goes
        through the process transport without any confirmation prompt.

        Plugin identity is the entry-point KEY, not the distribution name:
        the central repository's contract (enforced by ``encre-plugin
        build``) is one plugin per wheel with ``ep key == manifest.name``,
        and the market addresses plugins by that catalog name.  Keying the
        shell by the dist name (``ea-plugin-foo``) instead of ``foo`` made
        confirm/lookup miss the entry after a central install.
        """
        name = str(ep.name)
        if not _is_valid_plugin_name(name):
            logger.warning("Skipping entry point with invalid plugin name: %r", name)
            return False
        if name in self._plugins or name in self._pending:
            return False
        version = "0.0.0"
        description = ""
        author = ""
        license = ""
        homepage = ""
        dist = getattr(ep, "dist", None)
        if dist is not None:
            try:
                metadata = dist.metadata
                version = str(metadata.get("Version", "") or version)
                description = str(metadata.get("Summary", "") or "")
                author = str(metadata.get("Author", "") or metadata.get("Author-email", "") or "")
                license = str(metadata.get("License", "") or metadata.get("License-Expression", "") or "")
                homepage = str(metadata.get("Project-URL", "") or metadata.get("Home-page", "") or "")
            except Exception as exc:
                logger.debug("Plugin metadata homepage lookup failed for %s: %s", name, exc)
        manifest = PluginManifest(
            name=name,
            version=version,
            description=description,
            icon="",
            author=author,
            license=license,
            tags=[],
            source=PluginSource.INSTALLED,
            tier="user",
            dependencies=[],
            engines={},
            activation="deferred",
            activation_events=[],
            permissions=[],
            homepage=homepage,
            transport="process",
        )
        ep_value = str(getattr(ep, "value", "") or "")
        factory_target = ep_value if ep_value else f"{_entry_point_module_name(ep)}:create_plugin"
        pkg_root = ""
        files = _entry_point_source_files(ep)
        if files:
            first = files[0]
            top_name = _entry_point_module_name(ep).split(".", 1)[0]
            pkg_root = str(first.parent.parent) if first.parent.name == top_name else str(first.parent)
        elif dist is not None:
            try:
                pkg_root = str(dist.locate_file(""))
            except Exception as exc:
                logger.debug("entry-point pkg_dir locate failed for %s: %s", name, exc)
        manifest.factory = factory_target
        manifest.pkg_dir = pkg_root
        from encre.plugins.sdk_guard import PluginRejected, enforce as _sdk_enforce

        try:
            for file_path in files:
                _sdk_enforce(str(file_path), strict=True, plugin=name)
        except PluginRejected as exc:
            logger.warning("Plugin '%s' rejected by SDK guard: %s", name, exc)
            self._failed[name] = str(exc)
            self._states[name] = PluginState.FAILED
            return False
        shell = _ProcessLazyPlugin(manifest)
        self.register(shell)
        if self._plugins.get(manifest.name) is not shell:
            return False
        logger.info(
            "Plugin '%s' from entry point '%s' registered for auto-activation (transport=process)",
            manifest.name,
            ep.name,
        )
        return True

    def _discover_entry_points(self) -> None:
        """Discover entry points from canonical ``ea.plugins`` and legacy ``encre.plugins``.

        ``ea.plugins`` is canonical; legacy ``encre.plugins`` entries are still
        honoured for compatibility but deduplicated by plugin name and factory
        target (and against already-registered packages) so one plugin is never
        registered twice across groups or discovery mechanisms.  Every entry
        is registered as an out-of-process shell and auto-activated by default.
        """
        canonical_eps = _entry_points_in(_EA_ENTRY_POINT_GROUP)
        legacy_eps = _entry_points_in(_ENTRY_POINT_GROUP)
        canonical_names = {str(getattr(ep, "name", "") or "") for ep in canonical_eps}
        seen_targets = {str(getattr(ep, "value", "") or "") for ep in canonical_eps if getattr(ep, "value", "")}
        ordered: list[Any] = list(canonical_eps)
        for ep in legacy_eps:
            name = str(getattr(ep, "name", "") or "")
            target = str(getattr(ep, "value", "") or "")
            if name in canonical_names or (target and target in seen_targets):
                continue
            if target:
                seen_targets.add(target)
            ordered.append(ep)
        for ep in ordered:
            try:
                self._register_entry_point_shell(ep)
            except Exception as e:
                logger.warning(
                    "Failed to register plugin from entry point '%s': %s",
                    getattr(ep, "name", "?"),
                    e,
                )
                self._failed[str(getattr(ep, "name", ""))] = str(e)
