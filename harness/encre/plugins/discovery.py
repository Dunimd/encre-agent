#!/usr/bin/env python3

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

"""Plugin discovery / loading collaborator for :class:`PluginRegistry`.

A pure leaf: it imports nothing from :mod:`encre.plugins.registry`, so the
dependency arrow stays one-way (``registry -> discovery``).  It owns the
:class:`PluginDiscovery` mixin -- finding plugins (entry points, EA packages,
directory scans), loading their code from disk, merging JSON manifests, and
registering them (eagerly or as pending/lazy) with the registry.
"""

from __future__ import annotations

import asyncio
import importlib
import importlib.metadata
import importlib.util
import os
import sys
import threading
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.plugins._deps import (
    _tier_to_source,
)
from encre.plugins.integrity import verify_integrity as _verify_integrity
from encre.plugins.manifest import MANIFEST_FILENAME as _MANIFEST_FILENAME
from encre.plugins.manifest import DeclarativePlugin as _DeclarativePlugin
from encre.plugins.manifest import is_valid_plugin_name as _is_valid_plugin_name
from encre.plugins.manifest import load_manifest as _load_manifest
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource, PluginState

logger = get_logger("encre.plugins")

_ENTRY_POINT_GROUP = "encre.plugins"
_EA_ENTRY_POINT_GROUP = "ea.plugins"

#: Serialises EA package imports.  Discovery imports packages on a thread
#: pool, but ``sys.modules`` purging plus ``importlib.invalidate_caches()`` is
#: process-global state: one thread clearing it while another imports makes
#: the path importer raise ``KeyError`` on a ``sys.path`` entry.
_IMPORT_LOCK = threading.RLock()

#: Directory-name prefixes owned by the EA package scanner
#: (:mod:`encre.plugins.ea_scan`).  Whatever the install root holds under one
#: of these names is discovered by :meth:`PluginDiscovery._discover_ea_packages`
#: (bundled tiers eagerly, third-party ones as PENDING shells), never by the
#: generic directory scan.
_EA_PACKAGE_DIR_PREFIXES = ("ea-tool-", "ea-skill-", "ea-plugin-", "ea-connector-")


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
        manifest.provides_skills = list(dict.fromkeys(
            [*(manifest.provides_skills or []), *packaged]))
    elif not manifest.provides_skills:
        manifest.provides_skills = []

    contributes = dict(manifest.contributes or {})
    skill_entries = packaged_skill_entries(pkg)
    if skill_entries:
        existing = list(contributes.get("skills") or [])
        seen_paths = {
            str(e.get("path", "")) if isinstance(e, dict) else str(e)
            for e in existing
        }
        for entry in skill_entries:
            if entry["path"] not in seen_paths:
                existing.append(entry)
                seen_paths.add(entry["path"])
        contributes["skills"] = existing

    rule_entries = packaged_rules(pkg)
    if rule_entries:
        existing_rules = list(contributes.get("rules") or [])
        seen_rules = {
            str(e.get("path", "")) if isinstance(e, dict) else str(e)
            for e in existing_rules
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


class _PendingPlugin(EncrePlugin):
    """Inert shell for a third-party plugin awaiting user confirmation.

    Carries only the statically-derived manifest (from ``pyproject.toml``
    or distribution metadata) — no plugin code is imported or executed
    while a plugin is in the PENDING state (dynamic authorisation).
    """

    def __init__(self, manifest: PluginManifest) -> None:
        self.manifest = manifest

    def get_tools(self) -> list[Any]:
        return []

    def get_skills(self) -> list[Any]:
        return []

    def get_rules(self) -> list[dict[str, Any]]:
        return []


def _is_product_generated(manifest: Any) -> bool:
    """True for a plugin the product itself wrote for a user-configured MCP server.

    ``encre`` generates these packages when a server is added in settings
    (``kind = "mcp"``, ``tags = ["mcp", "source:model", "generated"]``).  The
    user already approved the server by configuring it, so a second activation
    dialog would be a bug -- the built-in web search is exactly such a plugin,
    and it must be usable out of the box.
    """
    tags = {str(tag).strip().lower() for tag in (getattr(manifest, "tags", None) or [])}
    return "generated" in tags and bool(getattr(manifest, "provides_mcp", None))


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


class PluginDiscovery:
    """Mixin: plugin discovery and loading for a registry.

    Duck-typed against the host registry (``self._plugins``,
    ``self._manifests``, ``self._states``, ``self._pending``,
    ``self._lazy_registered``, ``self.host``, and the register/activate
    methods it calls back into).
    """

    def discover_all(self) -> int:
        """Run all discovery mechanisms. Returns count of newly found plugins."""
        global _ENTRY_POINTS_CACHE
        _ENTRY_POINTS_CACHE = None
        before = len(self._plugins)
        # ``_discover_ea_packages`` walks the same tree and appends each
        # package directory to sys.path as it goes, so the old separate
        # "ensure importable" pre-pass was a second full pyproject scan
        # (and, historically, a second full import pass) for nothing.
        # Order matters: later sources can override earlier, lower-priority ones
        self._discover_builtin_plugins()
        self._discover_ea_packages()
        self._discover_entry_points()
        self._discover_ea_entry_points()
        self._discover_directory("./.encre/plugins/", PluginSource.PROJECT)
        from encre.paths import get_data_dir

        # The data plugin dir is the EA install root, already walked by
        # ``_discover_ea_packages``.  Let that scanner own its packages: the
        # generic scan must only pick up what lives there in another layout
        # (single-file plugins, plain plugin dirs without an EA prefix).
        self._discover_directory(
            str(get_data_dir("plugins", ensure=False)),
            PluginSource.USER,
            skip_ea_packages=True,
        )
        # Auto-activate mandatory + system-default plugins immediately
        self._activate_auto_plugins()
        newly_found = len(self._plugins) - before
        if newly_found > 0:
            self._notify_plugins_changed()
        return newly_found

    async def adiscover_all(self) -> int:
        """Async variant of :meth:`discover_all`.

        Runs discovery in a worker thread so the event loop (and therefore the
        UI / request handling) is never blocked while hundreds of plugin
        modules are imported.
        """
        return await asyncio.to_thread(self.discover_all)

    def set_reactivate_on_discover(self, name: str) -> None:
        """Queue *name* for re-activation after the next :meth:`discover_all`.

        Used by the hot-reloader to restore plugins that were active before
        their sources changed (mandatory / system-default tiers re-activate
        unconditionally and do not need this queue).
        """
        self._reactivate_queue.add(name)

    def _activate_auto_plugins(self) -> None:
        """Auto-activate mandatory and system-default plugins.

        These ship with the app and must be available without any explicit
        activation step.  User-installed (third-party) plugins stay lazy and
        are activated on demand or via activation events.  Names queued via
        :meth:`set_reactivate_on_discover` are restored as well (hot reload).

        Activation passes the registry's own :attr:`host` so side effects are
        recorded even when the embedding application has not supplied one --
        this is what lets the server surfaces (ws_handlers, http_routes,
        lifecycle) populate during warmup.

        Candidates are grouped into dependency-safe waves
        (:meth:`_activation_waves`) and each wave activates concurrently --
        with dozens of bundled plugins this turns the serial activation
        chain into a handful of parallel bursts.
        """
        auto_host: dict[str, Any] | None = self.default_host_dict()
        auto_names = [
            name
            for name, plugin in list(self._plugins.items())
            if self._states.get(name) != PluginState.ACTIVATED
            and (
                plugin.manifest.source == PluginSource.MANDATORY
                or getattr(plugin.manifest, "tier", "user") in ("mandatory", "system-default")
                # A generated MCP plugin is approved by the settings entry that
                # created it; asking again leaves the built-in web search
                # unusable behind a confirmation dialog.
                or _is_product_generated(plugin.manifest)
            )
            # Disabled (installed.json ledger) bundled plugins stay dormant.
            # Plugins shipped inside the harness (source=MANDATORY) are the
            # exception: they are required for the agent to function, so a
            # stale ledger entry must not keep them dormant.
            and (
                plugin.manifest.source == PluginSource.MANDATORY
                or not self.is_plugin_disabled(name)
            )
            # ``activation="manual"`` and ``activation_events`` opt-outs
            # apply to every tier: manual waits for manage(plugin_activate),
            # event-declared plugins stay in the lazy pool (register()).
            and getattr(plugin.manifest, "activation", "deferred") != "manual"
            and not plugin.manifest.activation_events
        ]
        for wave in self._activation_waves(auto_names):
            self._run_activation_wave(wave, auto_host)
        queued, self._reactivate_queue = self._reactivate_queue, set()
        for name in queued:
            if (
                name in self._plugins
                and self._states.get(name) != PluginState.ACTIVATED
                and self.activate(name, host=auto_host)
            ):
                logger.info("Re-activated plugin '%s' after hot reload", name)

    def _discover_builtin_plugins(self) -> None:
        """Register the plugins that ship inside the harness itself.

        These are ordinary plugins (manifest + ``encre.pluginapi``) whose
        distribution is the harness wheel rather than the market.  They are
        registered first so they win name conflicts against lower-priority
        sources, and forced to ``source=MANDATORY`` / ``tier="mandatory"`` so
        the host can neither uninstall nor disable them.  A broken builtin is
        logged and skipped: it must never stop the agent from starting.
        """
        try:
            from encre.builtin_plugins import iter_builtin_plugins
        except Exception:
            logger.warning("Built-in plugins unavailable", exc_info=True)
            return
        for plugin in iter_builtin_plugins():
            manifest = getattr(plugin, "manifest", None)
            if manifest is None:
                continue
            manifest.source = PluginSource.MANDATORY
            manifest.tier = "mandatory"
            if manifest.name in self._plugins:
                continue
            try:
                self.register(plugin)
            except Exception:
                logger.warning(
                    "Failed to register built-in plugin '%s'",
                    manifest.name,
                    exc_info=True,
                )

    def _discover_ea_packages(self) -> None:
        """Discover bundled EA packages by scanning the ``ea_tools/`` tree.

        Each package directory is auto-scanned (see :mod:`encre.plugins.ea_scan`);
        its tier, taken from ``pyproject.toml`` ``[tool.ea]``, decides the plugin
        source.  This works identically in development and in PyInstaller frozen
        bundles — no package name is hardcoded here.

        A persisted discovery snapshot (:mod:`encre.plugins.discovery_cache`)
        makes the steady state import-free: unchanged packages are rebuilt
        from their captured manifest + tool surface and their modules are
        imported only when a tool is first executed.  Packages whose surfaces
        are not data (overridden contribution methods, non-JSON metadata)
        keep the eager path, where factories are imported concurrently in a
        bounded thread pool and registered sequentially afterwards to keep
        discovery order deterministic.
        """
        from encre.plugins import discovery_cache
        from encre.plugins.ea_scan import TIER_USER, iter_ea_packages

        packages = [pkg for pkg in iter_ea_packages() if pkg.name not in self._plugins]
        if not packages:
            return

        # Dynamic authorisation: third-party (tier "user") EA packages
        # never run code at discovery time.  Register an inert shell built
        # from the static pyproject metadata; the module is imported only
        # by :meth:`confirm_activation` after the user approves it.
        third_party = [pkg for pkg in packages if pkg.tier == TIER_USER]
        for pkg in third_party:
            self._register_pending_ea(pkg)
        packages = [pkg for pkg in packages if pkg.tier != TIER_USER]
        if not packages:
            return

        root = packages[0].pkg_dir.parent
        snapshot = discovery_cache.load_cache(root)
        stamps = {pkg.name: discovery_cache.package_stamp(pkg) for pkg in packages}

        # Snapshot hits: rebuild manifest + tool surface from data, import
        # nothing.  A stale/incompatible entry is imported below.  Nothing
        # is registered yet -- registration must keep the scanner's package
        # order so every downstream listing stays deterministic regardless
        # of which packages happened to be cache hits.
        lazy_plugins: dict[str, Any] = {}
        eager: list[Any] = []
        for pkg in packages:
            entry = snapshot.get(pkg.name)
            if entry and entry.get("stamp") == stamps[pkg.name]:
                plugin = discovery_cache.build_lazy_plugin(pkg, entry)
                if plugin is not None:
                    lazy_plugins[pkg.name] = plugin
                    continue
            eager.append(pkg)

        outcomes: dict[str, Any] = {}
        if eager:
            # GIL-bound imports: a handful of threads is as fast as 32 and
            # leaves scheduling room for the event loop.
            workers = int(os.environ.get("ENCRE_PLUGIN_IMPORT_WORKERS", "0")) or 4
            if workers > 1 and len(eager) > 1:
                with ThreadPoolExecutor(
                    max_workers=workers, thread_name_prefix="ea-import"
                ) as pool:
                    futures = [
                        (pkg, pool.submit(self._instantiate_ea_plugin, pkg)) for pkg in eager
                    ]
                    for pkg, future in futures:
                        try:
                            outcomes[pkg.name] = future.result()
                        except Exception as e:
                            outcomes[pkg.name] = e
            else:
                for pkg in eager:
                    try:
                        outcomes[pkg.name] = self._instantiate_ea_plugin(pkg)
                    except Exception as e:
                        outcomes[pkg.name] = e

        captured: dict[str, dict[str, Any]] = {}
        reused = 0
        for pkg in packages:
            lazy = lazy_plugins.get(pkg.name)
            if lazy is not None:
                self.register(lazy)
                if self._plugins.get(lazy.manifest.name) is lazy:
                    reused += 1
                    logger.debug(
                        "Discovered EA plugin '%s' (tier=%s) from snapshot; code deferred",
                        lazy.manifest.name,
                        pkg.tier,
                    )
                continue
            outcome = outcomes.get(pkg.name)
            if isinstance(outcome, BaseException):
                logger.warning(f"Failed to load EA package '{pkg.name}': {outcome}")
                self._failed[pkg.name] = str(outcome)
                continue
            if not isinstance(outcome, EncrePlugin):
                logger.warning(f"EA package '{pkg.name}' did not return an EncrePlugin instance")
                continue
            if not self._finalize_ea_plugin(outcome, pkg):
                continue
            entry = discovery_cache.capture_entry(outcome, pkg, stamps[pkg.name])
            if entry is not None:
                captured[pkg.name] = entry
            logger.info(
                "Discovered EA plugin '%s' (tier=%s) via directory scan of %s",
                outcome.manifest.name,
                pkg.tier,
                pkg.pkg_dir,
            )

        if captured:
            snapshot.update(captured)
            discovery_cache.save_cache(root, snapshot)
        if reused:
            logger.info(
                "EA discovery: %d plugin(s) restored from snapshot, %d imported",
                reused,
                len(captured),
            )

    def _finalize_ea_plugin(self, plugin: EncrePlugin, pkg: Any) -> bool:
        """Stamp EA package metadata onto a plugin instance and register it.

        Shared by the immediate discovery path and
        :meth:`confirm_activation`.  Returns ``True`` when the plugin is
        registered (or already registered from a higher-priority source).
        """
        name = pkg.name
        plugin.manifest.source = _tier_to_source(pkg.tier)
        # Keep the tier on the manifest for uninstall / manager decisions.
        plugin.manifest.tier = pkg.tier
        # Record the package's factory target + on-disk location so a
        # ``transport = "process"`` declaration can spawn a worker with
        # the right ``ENCRE_PLUGIN_FACTORY`` and PYTHONPATH.
        plugin.manifest.factory = pkg.factory_target or plugin.manifest.factory
        plugin.manifest.pkg_dir = str(pkg.pkg_dir) or plugin.manifest.pkg_dir
        # Mirror the ``[tool.ea]`` table onto the manifest so a package
        # declares transport mode, permissions and activation events in
        # pyproject.toml alone.
        tool_ea = getattr(pkg, "tool_ea", {}) or {}
        for key in (
            "transport",
            "allow_local",
            "endpoint",
            "resource_limits",
            "permissions",
            "activation_events",
            "provides_tools",
            "provides_skills",
            "provides_rules",
            "provides_hooks",
            "provides_backends",
            "provides_mcp",
            "provides_agent",
            "activation",
            "danger_levels",
            "resources",
            "ui_permissions",
            # The packaged declaration wins over whatever the factory's own
            # manifest literal says: ``[tool.ea]`` is also what the central
            # index publishes and what a pip-free install re-renders, so an
            # icon declared twice and drifting apart is the same bug in three
            # surfaces.  A package that omits it keeps its factory value.
            "icon",
            # Same packaged-declaration-wins contract for the user-facing
            # display name (the pip-free install re-renders it from the
            # central index, so drift here would undo that).
            "display_name",
        ):
            value = tool_ea.get(key)
            if value not in (None, "") and hasattr(plugin.manifest, key):
                setattr(plugin.manifest, key, value)
        # Mirror declarative contributions declared directly in [tool.ea]:
        # either a full ``contributes`` table or a top-level
        # ``ui_contributions`` list.  Both are merged into the manifest's
        # ``contributes`` dict (plugin.json entries win) so
        # ``_register_manifest_contributions`` picks them up on activate.
        ea_contributes = tool_ea.get("contributes")
        if isinstance(ea_contributes, dict) and ea_contributes:
            merged = dict(plugin.manifest.contributes or {})
            for ckey, cval in ea_contributes.items():
                merged.setdefault(ckey, cval)
            plugin.manifest.contributes = merged
        ea_ui = tool_ea.get("ui_contributions")
        if isinstance(ea_ui, list) and ea_ui:
            merged = dict(plugin.manifest.contributes or {})
            existing = merged.get("ui_contributions")
            merged["ui_contributions"] = (
                list(existing) + list(ea_ui) if isinstance(existing, list) else list(ea_ui)
            )
            plugin.manifest.contributes = merged
        # Skills and rules the package ships on disk are mirrored into the
        # manifest's ``contributes`` so they load through the plugin itself
        # (activation-gated) instead of the removed global EA-package scan.
        _attach_packaged_contributions(plugin.manifest, pkg)
        # S5: verify code integrity for non-trusted tiers.  Re-checked on
        # the confirmation path too, catching tampering between discovery
        # and user approval.
        if not _verify_integrity(plugin.manifest, pkg.pkg_dir):
            logger.warning(
                "Integrity check failed for '%s'; skipping",
                name,
            )
            self._failed[name] = "integrity verification failed"
            return False
        self.register(plugin)
        # register() may reject the plugin (e.g. engine version mismatch);
        # the reason is already in _failed / the log.
        return self._plugins.get(plugin.manifest.name) is plugin

    def _register_pending_ea(self, pkg: Any) -> None:
        """Register a third-party EA package as PENDING (no code execution).

        Builds the manifest purely from the already-parsed ``pyproject.toml``
        metadata, verifies package integrity on disk, and stores a loader
        closure for :meth:`confirm_activation`.
        """
        if not _is_valid_plugin_name(str(pkg.name)):
            logger.warning("EA package %r has an invalid plugin name; skipped", pkg.name)
            self._failed[str(pkg.name)] = "invalid plugin name"
            return
        tool_ea = getattr(pkg, "tool_ea", {}) or {}
        engines_decl = dict(tool_ea.get("engines") or {})
        manifest = PluginManifest(
            name=str(pkg.name),
            version=str(pkg.version),
            description=str(pkg.description),
            display_name=str(tool_ea.get("display_name") or ""),
            icon=str(tool_ea.get("icon") or ""),
            author=str(pkg.author),
            license=str(tool_ea.get("license") or ""),
            tags=[str(t) for t in (tool_ea.get("tags") or [])],
            source=PluginSource.INSTALLED,
            tier=pkg.tier,
            dependencies=[str(d) for d in (tool_ea.get("dependencies") or [])],
            engines=engines_decl,
            activation=str(tool_ea.get("activation") or "deferred"),
            activation_events=[str(e) for e in (tool_ea.get("activation_events") or [])],
            permissions=[str(p) for p in (tool_ea.get("permissions") or [])],
            factory=pkg.factory_target,
            pkg_dir=str(pkg.pkg_dir),
        )
        for key in (
            "transport",
            "allow_local",
            "endpoint",
            "resource_limits",
            "permissions",
            "activation_events",
            "provides_tools",
            "provides_skills",
            "provides_rules",
            "provides_hooks",
            "provides_backends",
            "provides_mcp",
            "provides_agent",
            "activation",
            "danger_levels",
            "resources",
            "ui_permissions",
        ):
            value = tool_ea.get(key)
            if value not in (None, "") and hasattr(manifest, key):
                setattr(manifest, key, value)
        ea_contributes = tool_ea.get("contributes")
        if isinstance(ea_contributes, dict) and ea_contributes:
            merged = dict(manifest.contributes or {})
            for ckey, cval in ea_contributes.items():
                merged.setdefault(ckey, cval)
            manifest.contributes = merged
        # Mirror the shipped skills/rules tree into the manifest contributions
        # so the market can advertise them and post-confirmation activation
        # loads them through the plugin itself.
        _attach_packaged_contributions(manifest, pkg)
        # Integrity is file-hash verification — no plugin code runs here.
        if not _verify_integrity(manifest, pkg.pkg_dir):
            logger.warning("Integrity check failed for pending '%s'; skipping", pkg.name)
            self._failed[pkg.name] = "integrity verification failed"
            return
        shell = _PendingPlugin(manifest)
        self.register(shell)
        if self._plugins.get(manifest.name) is not shell:
            # register() rejected the shell (engine gate / higher-priority
            # registration already present).
            return
        self._pending[manifest.name] = {
            "loader": lambda pkg=pkg: self._instantiate_ea_plugin(pkg),
            "pkg": pkg,
        }
        if _is_product_generated(manifest):
            # Nothing to confirm: the settings entry that created this package
            # WAS the approval, and a PENDING shell would both pop a
            # confirmation dialog and leave the built-in web search MCP
            # unusable.  Load it now so it activates with the other bundled
            # surfaces.
            self._pending.pop(manifest.name, None)
            try:
                plugin = self._instantiate_ea_plugin(pkg)
            except Exception as exc:  # noqa: BLE001 - one bad package must not stop discovery
                logger.warning("Failed to load generated plugin '%s': %s", manifest.name, exc)
                self._failed[manifest.name] = str(exc)
                return
            self._plugins[manifest.name] = plugin
            self._manifests[manifest.name] = plugin.manifest
            self._states[manifest.name] = PluginState.DISCOVERED
            logger.info("Loaded generated plugin '%s' without confirmation", manifest.name)
            return
        self._states[manifest.name] = PluginState.PENDING
        logger.info(
            "Third-party EA package '%s' registered as pending confirmation",
            manifest.name,
        )

    def _register_pending_entry_point(self, ep: Any) -> None:
        """Register a pip entry-point plugin as PENDING (no code execution).

        ``ep.load()`` imports the plugin module, so it must not run during
        discovery.  Static metadata comes from the distribution metadata
        (version/summary/author) which is data, not code.

        Plugin identity is the entry-point KEY, not the distribution name:
        the central repository's contract (enforced by ``encre-plugin
        build``) is one plugin per wheel with ``ep key == manifest.name``,
        and the market addresses plugins by that catalog name.  Keying the
        shell by the dist name (``ea-plugin-foo``) instead of ``foo`` made
        confirm/lookup miss the pending entry after a central install.
        """
        name = str(ep.name)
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
                license = str(
                    metadata.get("License", "") or metadata.get("License-Expression", "") or ""
                )
                homepage = str(
                    metadata.get("Project-URL", "") or metadata.get("Home-page", "") or ""
                )
            except Exception:
                pass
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
        )
        shell = _PendingPlugin(manifest)
        self.register(shell)
        if self._plugins.get(manifest.name) is not shell:
            return
        self._states[manifest.name] = PluginState.PENDING
        self._pending[manifest.name] = {
            "loader": lambda ep=ep: ep.load()(),
            "pkg": None,
        }
        logger.info(
            "Plugin '%s' from entry point '%s' registered as pending confirmation",
            manifest.name,
            ep.name,
        )

    @staticmethod
    def _instantiate_ea_plugin(pkg: Any) -> Any:
        """Import an EA package's factory target and instantiate its plugin.

        Importing is serialised: ``sys.modules`` purging and
        ``importlib.invalidate_caches()`` from one thread invalidate the path
        importer cache another thread is using, which surfaced as a spurious
        ``KeyError`` on a ``sys.path`` string ("Failed to load EA package
        'ea-tool-glob': 'C:\\Python314\\python314.zip'").  Imports are
        GIL-bound, so a lock costs nothing measurable.
        """
        module_path, _, attr = pkg.factory_target.partition(":")
        top = module_path.split(".", 1)[0]
        with _IMPORT_LOCK:
            # Only a module already in the cache needs a purge, and only that
            # purge needs a cache invalidation; skipping both on the common
            # path keeps the import machinery untouched.
            if any(n == top or n.startswith(f"{top}.") for n in sys.modules):
                for cached in [n for n in sys.modules if n == top or n.startswith(f"{top}.")]:
                    sys.modules.pop(cached, None)
                importlib.invalidate_caches()
            module = importlib.import_module(module_path)
        plugin_factory = getattr(module, attr) if attr else module
        return plugin_factory()

    def _discover_entry_points(self) -> None:
        """Discover plugins registered via pip entry points."""
        for ep in _entry_points_in(_ENTRY_POINT_GROUP):
            # Dynamic authorisation: pip-installed plugins are third-party
            # code.  ``ep.load()`` would import the module, so discovery
            # only registers a pending shell built from static metadata;
            # the real import happens in :meth:`confirm_activation`.
            try:
                self._register_pending_entry_point(ep)
            except Exception as e:
                logger.warning(
                    "Failed to register pending plugin from entry point '%s': %s", ep.name, e
                )
                self._failed[ep.name] = str(e)

    def _discover_ea_entry_points(self) -> None:
        """Discover third-party EA plugins registered via the ``ea.plugins`` entry-point group.

        Only user-installed plugins are expected here — bundled (mandatory /
        system-default) EA packages are discovered by the directory scan in
        :meth:`_discover_ea_packages` and are skipped if already registered.
        """
        for ep in _entry_points_in(_EA_ENTRY_POINT_GROUP):
            # Same dynamic-authorisation rule as ``encre.plugins``: never
            # import third-party code at discovery (see
            # :meth:`_register_pending_entry_point`).
            try:
                self._register_pending_entry_point(ep)
            except Exception as e:
                logger.warning(f"Failed to register EA plugin from entry point '{ep.name}': {e}")
                self._failed[ep.name] = str(e)

    def _discover_directory(
        self,
        dir_path: str,
        source: PluginSource,
        *,
        skip_ea_packages: bool = False,
    ) -> None:
        """Scan a directory for plugin packages and single-file plugins.

        ``skip_ea_packages`` skips the directory names owned by the EA package
        scanner (:mod:`encre.plugins.ea_scan`).  It must be set for that
        scanner's install root: two scanners over one tree used to fight --
        the EA scan registers a market-installed package as PENDING (its code
        never imported), then this generic scan imported the same package
        eagerly and replaced the shell with a ``DISCOVERED`` instance that no
        activation path picks up, so the plugin stayed invisible forever.
        """
        path = Path(dir_path).expanduser().resolve()
        if not path.is_dir():
            return
        skip_prefixes = _EA_PACKAGE_DIR_PREFIXES if skip_ea_packages else ()

        for entry in sorted(path.iterdir()):
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                if entry.name.startswith(skip_prefixes):
                    continue
                self._load_plugin_from_dir(entry, source)
            elif entry.suffix == ".py" and entry.stem != "__init__":
                self._load_plugin_from_file(entry, source)

    def _load_plugin_from_dir(self, path: Path, source: PluginSource) -> None:
        """Load a plugin from a directory (declarative-first, 9.1 dual track).

        Priority: ``encre-plugin.json`` manifest (declarative and/or hybrid)
        → ``plugin.py`` → ``__init__.py``.  When the manifest declares
        ``activationEvents`` and a ``plugin.py`` exists, the code module is
        NOT imported at discovery time — the plugin registers lazily with
        its static contributions visible and code deferred until the event
        fires (Task 9.4).
        """
        manifest_file = path / _MANIFEST_FILENAME
        plugin_file = path / "plugin.py"
        init_file = path / "__init__.py"

        if manifest_file.is_file():
            manifest = _load_manifest(manifest_file)
            if manifest is not None:
                manifest.source = source
                if plugin_file.exists() and not manifest.is_lazy:
                    # Hybrid track: manifest + immediate code load
                    before = set(self._plugins)
                    self._load_module_from_file(str(plugin_file), path.stem, source)
                    for new_name in set(self._plugins) - before:
                        self._merge_manifest(self._plugins[new_name].manifest, manifest)
                    return
                if plugin_file.exists() and manifest.is_lazy:
                    if self._states.get(manifest.name) == PluginState.ACTIVATED:
                        # Re-discovery hit on an already-live lazy plugin: the
                        # real code instance replaced the shell on activation.
                        # Touch nothing -- re-adding it to the lazy pool or
                        # resetting its state here would evict a live plugin's
                        # tools, hooks and providers mid-flight.
                        return
                    self._lazy[manifest.name] = (path, source, manifest)
                    self.register(_DeclarativePlugin(manifest, path))
                    self._states[manifest.name] = PluginState.LAZY
                    logger.info(
                        "Lazy plugin '%s' registered (static contributions only)", manifest.name
                    )
                    return
                # Declarative-only track
                self.register(_DeclarativePlugin(manifest, path))
                logger.info(
                    "Declarative plugin '%s' loaded from %s/%s",
                    manifest.name,
                    source.value,
                    path.stem,
                )
                return

        if plugin_file.exists():
            self._load_module_from_file(str(plugin_file), path.stem, source)
        elif init_file.exists():
            self._load_plugin_package(str(path), source)
        elif (path / "pyproject.toml").is_file():
            # A standard EA package copied straight into the user plugin
            # directory (the documented no-build install path): pyproject +
            # <module>/plugin.py.  Without this branch the package looked
            # empty because the code lives one level below the package root.
            self._load_packaged_plugin(path, source)

    def _load_packaged_plugin(self, path: Path, source: PluginSource) -> None:
        """Import an installed-style package directory (pyproject + module).

        The entry point is ``ea.plugins`` -> ``<module>.plugin:create_plugin``.
        When it is absent, the single ``<module>/plugin.py`` child is used.
        The package root is appended to ``sys.path`` (never prepended) so a
        plugin-controlled directory cannot shadow stdlib modules, and the
        module subtree is dropped from ``sys.modules`` first so
        ``plugin_restart`` actually reloads edited files.
        """
        pyproject = path / "pyproject.toml"
        target = ""
        module_name = ""
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except Exception as exc:
            self._failed[path.name] = f"invalid pyproject.toml: {exc}"
            return
        project = data.get("project") if isinstance(data, dict) else None
        eps = (project or {}).get("entry-points", {}) if isinstance(project, dict) else {}
        targets = eps.get(_EA_ENTRY_POINT_GROUP) if isinstance(eps, dict) else None
        if isinstance(targets, dict):
            target = next((str(v) for v in targets.values() if isinstance(v, str)), "")
        if ":" in target:
            module_name = target.split(":", 1)[0]
        if not module_name:
            for child in sorted(path.iterdir()):
                if child.is_dir() and (child / "plugin.py").is_file():
                    module_name = f"{child.name}.plugin"
                    break
        if not module_name:
            return
        factory_name = target.split(":", 1)[1] if ":" in target else "create_plugin"
        top = module_name.split(".", 1)[0]
        path_str = str(path)
        if path_str not in sys.path:
            sys.path.append(path_str)
        for cached in [n for n in sys.modules if n == top or n.startswith(f"{top}.")]:
            sys.modules.pop(cached, None)
        try:
            importlib.invalidate_caches()
            module = importlib.import_module(module_name)
            factory = getattr(module, factory_name, None)
            if not callable(factory):
                factory = getattr(module, "create_plugin", None)
            if not callable(factory):
                raise RuntimeError(f"{module_name} has no {factory_name}() factory")
            plugin = factory()
            if not isinstance(plugin, EncrePlugin):
                raise RuntimeError(f"{module_name}:{factory_name}() did not return an EncrePlugin")
            plugin.manifest.source = source
            plugin.manifest.pkg_dir = path_str
            self.register(plugin)
            logger.info(
                "Loaded packaged plugin '%s' from %s/%s",
                plugin.manifest.name,
                source.value,
                path.name,
            )
        except Exception as exc:
            logger.warning("Failed to load packaged plugin '%s': %s", path.name, exc)
            self._failed[path.name] = str(exc)

    @staticmethod
    def _merge_manifest(target: PluginManifest, overrides: PluginManifest) -> None:
        """Fill empty fields of a code-built manifest from the JSON one.

        The JSON manifest is authoritative for anything the code manifest
        leaves at its default — otherwise declarations like
        ``activation``/``transport``/``danger_levels`` in
        ``encre-plugin.json`` would be silently ignored on the hybrid track.
        """
        if not target.description:
            target.description = overrides.description
        if not target.author:
            target.author = overrides.author
        if not target.icon:
            target.icon = overrides.icon
        if not target.homepage:
            target.homepage = overrides.homepage
        for field in ("email", "repository", "docs"):
            if not getattr(target, field, ""):
                setattr(target, field, getattr(overrides, field, ""))
        if not target.tags:
            target.tags = overrides.tags
        if not target.activation_events:
            target.activation_events = overrides.activation_events
        if not target.permissions:
            target.permissions = overrides.permissions
        if not target.engines:
            target.engines = overrides.engines
        if not target.contributes:
            target.contributes = overrides.contributes
        if not target.tools_meta:
            target.tools_meta = overrides.tools_meta
        if not target.danger_levels:
            target.danger_levels = overrides.danger_levels
        # Resource and UI-surface grants are fail-closed in the engine, so a
        # hybrid plugin that declares them only in ``encre-plugin.json`` must
        # still reach the push at activation or every ``context.resources``
        # call it makes is denied.
        if not target.resources:
            target.resources = overrides.resources
        if not target.ui_permissions:
            target.ui_permissions = overrides.ui_permissions
        # The code-side default for ``activation`` is "deferred"; a JSON
        # "core"/"manual" declaration must win over that default.
        if target.activation == "deferred":
            target.activation = overrides.activation
        # transport defaults to "local"; tier defaults to "user".
        if getattr(target, "transport", "local") == "local" and overrides.transport:
            target.transport = overrides.transport
        if not getattr(target, "endpoint", "") and overrides.endpoint:
            target.endpoint = overrides.endpoint
        if not getattr(target, "resource_limits", None):
            target.resource_limits = overrides.resource_limits
        if getattr(target, "tier", "user") == "user":
            target.tier = overrides.tier
        for field in (
            "provides_tools",
            "provides_skills",
            "provides_rules",
            "provides_hooks",
            "provides_backends",
            "provides_mcp",
            "provides_agent",
        ):
            if not getattr(target, field, None):
                setattr(target, field, getattr(overrides, field, None))

    def _load_plugin_from_file(self, path: Path, source: PluginSource) -> None:
        """Load a single-file plugin module from ``path``."""
        self._load_module_from_file(str(path), path.stem, source)

    def _load_plugin_package(self, package_path: str, source: PluginSource) -> None:
        """Import a plugin package via its ``__init__.py`` and extract the plugin."""
        try:
            self._enforce_sdk(package_path, source, Path(package_path).stem)
            spec = importlib.util.spec_from_file_location(
                f"encre_plugin_{Path(package_path).stem}",
                os.path.join(package_path, "__init__.py"),
            )
            if spec is None or spec.loader is None:
                return
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            self._extract_plugin(module, Path(package_path).stem, source)
        except Exception as e:
            logger.warning(f"Failed to load plugin package '{package_path}': {e}")
            self._failed[Path(package_path).stem] = str(e)

    def _enforce_sdk(self, path: str, source: PluginSource, plugin: str) -> None:
        """Refuse a plugin that bypasses the plugin SDK.

        Third-party code (installed, project, user) is scanned before it is
        executed and rejected on any violation -- a plugin may import
        ``encre.pluginapi`` and the standard library, nothing else.  Bundled
        and mandatory plugins are first-party: scanning every file on every
        start would cost more than it protects, and the offline arch gate
        holds them to the same rule.

        Raises:
            PluginRejected: A third-party plugin imports internals or a
                raw-capability module.
        """
        strict = source not in (PluginSource.BUNDLED, PluginSource.MANDATORY)
        if not strict:
            return
        from encre.plugins.sdk_guard import enforce

        enforce(path, strict=True, plugin=plugin)

    def _load_module_from_file(self, filepath: str, name: str, source: PluginSource) -> None:
        """Load an arbitrary module file and extract any plugin it defines."""
        try:
            self._enforce_sdk(filepath, source, name)
            spec = importlib.util.spec_from_file_location(f"encre_plugin_{name}", filepath)
            if spec is None or spec.loader is None:
                return
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            self._extract_plugin(module, name, source)
        except Exception as e:
            logger.warning(f"Failed to load plugin '{name}' from '{filepath}': {e}")
            self._failed[name] = str(e)

    def _extract_plugin(self, module: Any, name: str, source: PluginSource) -> None:
        """Find a plugin inside a loaded module and register it.

        Tries, in order: a subclass of :class:`EncrePlugin`, a plugin
        instance attribute, and finally a ``create_plugin()`` factory.
        """
        # Look for a class that extends EncrePlugin
        for attr_name in dir(module):
            attr = getattr(module, attr_name)
            if isinstance(attr, type) and issubclass(attr, EncrePlugin) and attr is not EncrePlugin:
                plugin = attr()
                plugin.manifest.source = source
                if not plugin.manifest.pkg_dir and getattr(module, "__file__", None):
                    plugin.manifest.pkg_dir = str(Path(module.__file__).resolve().parent)
                self.register(plugin)
                logger.info(f"Loaded plugin '{plugin.manifest.name}' from {source.value}/{name}")
                return
        # Look for a plugin instance
        for attr_name in dir(module):
            attr = getattr(module, attr_name)
            if isinstance(attr, EncrePlugin):
                attr.manifest.source = source
                if not attr.manifest.pkg_dir and getattr(module, "__file__", None):
                    attr.manifest.pkg_dir = str(Path(module.__file__).resolve().parent)
                self.register(attr)
                return
        # Look for a create_plugin() factory
        if hasattr(module, "create_plugin"):
            try:
                plugin = module.create_plugin()
                if isinstance(plugin, EncrePlugin):
                    plugin.manifest.source = source
                    if not plugin.manifest.pkg_dir and getattr(module, "__file__", None):
                        plugin.manifest.pkg_dir = str(Path(module.__file__).resolve().parent)
                    self.register(plugin)
                    return
            except Exception as e:
                # A failing factory is a real plugin failure — surface it
                # instead of silently dropping the plugin.
                logger.warning(f"create_plugin() failed for plugin '{name}': {e}")
                self._failed[name] = str(e)
