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
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from encre.logging_config import get_logger
from encre.plugins._deps import _tier_to_source

#: [tool.ea] manifest projection keys shared by EA discovery paths.  Isolation
#: flags are host-controlled for untrusted (``tier="user"``) packages: a
#: third-party package can never opt itself out of process isolation.
_EA_TOOL_MANIFEST_KEYS: tuple[str, ...] = (
    "transport",
    "allow_local",
    "require_isolation",
    "allow_unisolated",
    "endpoint",
    "resource_limits",
    "permissions",
    "activation_events",
    "provides_tools",
    "provides_skills",
    "provides_rules",
    "provides_hooks",
    "provides_backends",
    "provides_connectors",
    "provides_agent",
    "co_authors",
    "requires_bins",
    "binaries",
    "bootstrap",
    "bin_probes",
    "env",
    "auth",
    "activation",
    "danger_levels",
    "resources",
    "ui_permissions",
)


def _apply_ea_tool_manifest(
    manifest: Any,
    tool_ea: dict[str, Any],
    *,
    extra_keys: tuple[str, ...] = (),
) -> None:
    """Project ``[tool.ea]`` onto *manifest* with untrusted isolation forced on."""
    trusted = str(getattr(manifest, "tier", "user") or "user") != "user"
    for key in (*_EA_TOOL_MANIFEST_KEYS, *extra_keys):
        if key in ("require_isolation", "allow_unisolated") and not trusted:
            setattr(manifest, key, key == "require_isolation")
            continue
        value = tool_ea.get(key)
        if value not in (None, "") and hasattr(manifest, key):
            setattr(manifest, key, value)


from encre.plugins.integrity import verify_integrity as _verify_integrity
from encre.plugins.manifest import is_valid_plugin_name as _is_valid_plugin_name
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource, PluginState
from ._discovery_common_part import (
    _ProcessLazyPlugin,
    _attach_packaged_contributions,
)

logger = get_logger("encre.plugins")


class _PluginDiscoveryEaMixin:
    def discover_all(self, wait: bool = True) -> int:
        """Run all discovery mechanisms. Returns count of newly found plugins.

        Single-flight: if another thread is already scanning, wait for that
        scan to finish and report 0 newly found here instead of starting a
        duplicate import/activation pass.
        """
        with self._discover_state_lock:
            if self._discover_in_progress and self._discover_done_event is not None:
                if self._discover_owner == threading.get_ident():
                    return 0
                wait_event = self._discover_done_event
                owner = False
            else:
                wait_event = threading.Event()
                self._discover_done_event = wait_event
                self._discover_owner = threading.get_ident()
                self._discover_in_progress = True
                owner = True
        if not owner:
            wait_event.wait()
            return 0
        try:
            return self._discover_all_once(wait=wait)
        finally:
            with self._discover_state_lock:
                self._discover_in_progress = False
                self._discover_owner = None
                done = self._discover_done_event
                self._discover_done_event = None
            if done is not None:
                done.set()

    def _discover_all_once(self, wait: bool = True) -> int:
        """Discovery body; callers must go through the single-flight wrapper.

        ``wait=False`` activates built-ins synchronously and hands the
        remaining auto-activation to one background worker running the same
        wave scheduler as :meth:`activate_all`, so agent construction never
        blocks on slow plugin activation.
        """
        from encre.plugins import discovery as _discovery_mod

        _discovery_mod._ENTRY_POINTS_CACHE = None
        before = len(self._plugins)
        dirty = False
        self._begin_change_batch()
        try:
            # Order matters: later sources can override earlier, lower-priority ones
            self._discover_builtin_plugins()
            self._discover_ea_packages()
            # Single converged entry-point pass (canonical ea.plugins + legacy
            # encre.plugins deduplicated by name and factory target).
            self._discover_entry_points()
            self._discover_directory("./.encre/plugins/", PluginSource.PROJECT)
            # The data plugin dir is the EA install root, already walked by
            # ``_discover_ea_packages``.  Let that scanner own its packages: the
            # generic scan must only pick up what lives there in another layout
            # (single-file plugins, plain plugin dirs without an EA prefix).
            from encre.storage.io import local_path
            from encre.storage.keys import storage_key

            user_root = local_path(storage_key("plugins"))
            if user_root is not None:
                self._discover_directory(
                    str(user_root),
                    PluginSource.USER,
                    skip_ea_packages=True,
                )
            if wait:
                self._activate_auto_plugins()
            else:
                # Built-ins are in-process and provide core tools immediately;
                # non-builtins activate on the background worker.
                self._activate_auto_plugins(builtins_only=True)
        finally:
            dirty = self._end_change_batch()
        if dirty:
            self._notify_plugins_changed()
        if not wait:
            self._start_background_auto_activation()
        return len(self._plugins) - before

    def _start_background_auto_activation(self) -> None:
        """Start the single background auto-activation worker if idle."""
        with self._background_activation_lock:
            current = self._background_activation_thread
            if current is not None and current.is_alive():
                return

            def _run() -> None:
                try:
                    self._activate_auto_plugins(skip_builtins=True)
                except Exception:
                    logger.warning("Background plugin activation failed", exc_info=True)
                finally:
                    with self._background_activation_lock:
                        if self._background_activation_thread is threading.current_thread():
                            self._background_activation_thread = None

            thread = threading.Thread(
                target=_run,
                name="ea-auto-activate",
                daemon=True,
            )
            self._background_activation_thread = thread
            thread.start()

    def set_reactivate_on_discover(self, name: str) -> None:
        """Queue *name* for re-activation after the next :meth:`discover_all`.

        Used by the hot-reloader to restore plugins that were active before
        their sources changed (mandatory / system-default tiers re-activate
        unconditionally and do not need this queue).
        """
        self._reactivate_queue.add(name)

    def _activate_auto_plugins(
        self,
        *,
        builtins_only: bool = False,
        skip_builtins: bool = False,
    ) -> None:
        """Auto-activate discovered plugins through the canonical wave path.

        Default policy: all plugins activate automatically — built-ins and
        third-party packages alike — with no user confirmation prompt.  A
        plugin is skipped only when the user explicitly turned its
        ``auto_activate`` preference off, or its manifest declares
        ``activation="manual"`` / ``activation_events``.  The enabled flag is
        independent (contribution exposure only) and never blocks activation.
        Names queued via :meth:`set_reactivate_on_discover` are restored as
        well (hot reload).

        ``builtins_only`` / ``skip_builtins`` let ``discover_all(wait=False)``
        activate built-ins synchronously and defer the rest to the background
        worker without duplicating the scheduler.  All notifications raised
        during the sweep are coalesced into one emit.
        """
        dirty = False
        with self._activate_all_lock:
            self._begin_change_batch()
            try:
                auto_host: dict[str, Any] | None = self.default_host_dict()
                auto_names: list[str] = []
                for name in list(self._plugins):
                    if self._states.get(name) == PluginState.ACTIVATED:
                        continue
                    is_builtin = self.is_builtin(name)
                    if builtins_only and not is_builtin:
                        continue
                    if skip_builtins and is_builtin:
                        continue
                    if not is_builtin and not (self.plugin_auto_activate_enabled(name) and not self.is_plugin_disabled(name)):
                        continue
                    auto_names.append(name)
                for wave in self._activation_waves(auto_names):
                    self._run_activation_wave(wave, auto_host)
                if not builtins_only:
                    queued, self._reactivate_queue = self._reactivate_queue, set()
                    for name in queued:
                        if (
                            name in self._plugins
                            and self._states.get(name) != PluginState.ACTIVATED
                            and self.activate(name, host=auto_host)
                        ):
                            logger.info("Re-activated plugin '%s' after hot reload", name)
            finally:
                dirty = self._end_change_batch()
        if dirty:
            self._notify_plugins_changed()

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
        its ledger-normalised tier decides the plugin source (pyproject ``[tool.ea]``
        ``tier`` only applies to directories verified via ``is_trusted_ea_package``).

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
            self._register_ea_user_package(pkg)
        packages = [pkg for pkg in packages if pkg.tier != TIER_USER]
        if not packages:
            return

        root = packages[0].pkg_dir.parent
        snapshot = discovery_cache.load_cache(root)
        stamps = {pkg.name: discovery_cache.package_stamp(pkg) for pkg in packages}
        captured: dict[str, dict[str, Any]] = {}

        # Snapshot hits: rebuild manifest + tool surface from data, import
        # nothing — register immediately so they show up and activate while
        # the remaining packages are still importing in parallel.
        eager: list[Any] = []
        reused = 0
        for pkg in packages:
            if self._register_ea_snapshot(pkg, snapshot, stamps[pkg.name]):
                reused += 1
            else:
                eager.append(pkg)

        def _consume_eager(pkg: Any, outcome: Any) -> None:
            if self._register_ea_outcome(pkg, outcome, captured):
                logger.info(
                    "Discovered EA plugin '%s' (tier=%s) via directory scan of %s",
                    pkg.name,
                    pkg.tier,
                    pkg.pkg_dir,
                )

        if eager:
            # GIL-bound imports: a handful of threads is as fast as 32 and
            # leaves scheduling room for the event loop.  Each completed
            # future is finalized/registered immediately.
            workers = int(os.environ.get("ENCRE_PLUGIN_IMPORT_WORKERS", "0")) or 4
            if workers > 1 and len(eager) > 1:
                from concurrent.futures import as_completed

                with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ea-import") as pool:
                    futures = {pool.submit(self._instantiate_ea_plugin, pkg): pkg for pkg in eager}
                    for future in as_completed(futures):
                        pkg = futures[future]
                        try:
                            outcome = future.result()
                        except Exception as e:
                            outcome = e
                        _consume_eager(pkg, outcome)
            else:
                for pkg in eager:
                    try:
                        outcome = self._instantiate_ea_plugin(pkg)
                    except Exception as e:
                        outcome = e
                    _consume_eager(pkg, outcome)

        if captured:
            snapshot.update(captured)
            discovery_cache.save_cache(root, snapshot)
        if reused:
            logger.info(
                "EA discovery: %d plugin(s) restored from snapshot, %d imported",
                reused,
                len(captured),
            )

    def _register_ea_snapshot(self, pkg: Any, snapshot: dict[str, Any], stamp: str) -> bool:
        """Register one package from its cached snapshot; False means import it."""
        from encre.plugins import discovery_cache

        entry = snapshot.get(pkg.name)
        if not entry or entry.get("stamp") != stamp:
            return False
        plugin = discovery_cache.build_lazy_plugin(pkg, entry)
        if plugin is None:
            return False
        self.register(plugin)
        if self._plugins.get(plugin.manifest.name) is plugin:
            logger.debug(
                "Discovered EA plugin '%s' (tier=%s) from snapshot; code deferred",
                plugin.manifest.name,
                pkg.tier,
            )
            return True
        return False

    def _register_ea_outcome(
        self,
        pkg: Any,
        outcome: Any,
        captured: dict[str, dict[str, Any]],
    ) -> bool:
        """Finalize one freshly instantiated package and collect its snapshot."""
        from encre.plugins import discovery_cache

        if isinstance(outcome, BaseException):
            logger.warning("Failed to load EA package '%s': %s", pkg.name, outcome)
            self._failed[pkg.name] = str(outcome)
            return False
        if not isinstance(outcome, EncrePlugin):
            logger.warning("EA package '%s' did not return an EncrePlugin instance", pkg.name)
            return False
        if not self._finalize_ea_plugin(outcome, pkg):
            return False
        stamp = discovery_cache.package_stamp(pkg)
        entry = discovery_cache.capture_entry(outcome, pkg, stamp)
        if entry is not None:
            captured[pkg.name] = entry
        return True

    def discover_package(self, pkg_dir: str | Path) -> bool:
        """Discover/register a single EA package directory.

        Install and hot-reload paths use this instead of rescanning the whole
        plugin root, while sharing the same scan, snapshot and registration
        helpers as full discovery.
        """
        from encre.plugins import discovery_cache
        from encre.plugins.ea_scan import TIER_USER, scan_ea_package

        pkg = scan_ea_package(Path(pkg_dir))
        if pkg is None:
            return False
        if pkg.name in self._plugins:
            return True
        if pkg.tier == TIER_USER:
            self._register_ea_user_package(pkg)
            return pkg.name in self._plugins
        root = pkg.pkg_dir.parent
        snapshot = discovery_cache.load_cache(root)
        stamp = discovery_cache.package_stamp(pkg)
        if self._register_ea_snapshot(pkg, snapshot, stamp):
            return True
        try:
            outcome = self._instantiate_ea_plugin(pkg)
        except Exception as exc:
            logger.warning("Failed to load EA package '%s': %s", pkg.name, exc)
            self._failed[pkg.name] = str(exc)
            return False
        captured: dict[str, dict[str, Any]] = {}
        if not self._register_ea_outcome(pkg, outcome, captured):
            return False
        if captured:
            snapshot.update(captured)
            discovery_cache.save_cache(root, snapshot)
        logger.info(
            "Discovered EA plugin '%s' (tier=%s) via directory scan of %s",
            pkg.name,
            pkg.tier,
            pkg.pkg_dir,
        )
        return True

    def _finalize_ea_plugin(self, plugin: EncrePlugin, pkg: Any) -> bool:
        """Stamp EA package metadata onto a plugin instance and register it.

        Shared by the immediate discovery path and
        :meth:`confirm_activation`.  Returns ``True`` when the plugin is
        registered (or already registered from a higher-priority source).
        """
        name = pkg.name
        from encre.plugins.ea_scan import TIER_USER, is_trusted_ea_package

        pkg_dir = Path(pkg.pkg_dir)
        trusted_ea = is_trusted_ea_package(pkg_dir, str(pkg.tier or ""))
        plugin.manifest.source = _tier_to_source(pkg.tier) if trusted_ea else PluginSource.INSTALLED
        # Keep the tier on the manifest for uninstall / manager decisions.
        plugin.manifest.tier = pkg.tier if trusted_ea else TIER_USER
        # Record the package's factory target + on-disk location so a
        # ``transport = "process"`` declaration can spawn a worker with
        # the right ``ENCRE_PLUGIN_FACTORY`` and PYTHONPATH.
        plugin.manifest.factory = pkg.factory_target or plugin.manifest.factory
        plugin.manifest.pkg_dir = str(pkg.pkg_dir) or plugin.manifest.pkg_dir
        # Mirror the ``[tool.ea]`` table onto the manifest so a package
        # declares transport mode, permissions and activation events in
        # pyproject.toml alone.
        tool_ea = getattr(pkg, "tool_ea", {}) or {}
        _apply_ea_tool_manifest(plugin.manifest, tool_ea, extra_keys=("icon", "display_name"))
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
            merged["ui_contributions"] = list(existing) + list(ea_ui) if isinstance(existing, list) else list(ea_ui)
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

    def _register_ea_user_package(self, pkg: Any) -> None:
        """Register a third-party EA package for default auto-activation.

        The package code is never imported in the host process: registration
        builds an inert manifest, validates integrity and SDK usage
        statically, then installs a process-backed lazy shell.  The normal
        auto-activation pass activates that shell out of process; there is no
        confirmation prompt.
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
            co_authors=list(getattr(pkg, "co_authors", None) or []),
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
        _apply_ea_tool_manifest(manifest, tool_ea)
        manifest.transport = "process"
        ea_contributes = tool_ea.get("contributes")
        if isinstance(ea_contributes, dict) and ea_contributes:
            merged = dict(manifest.contributes or {})
            for ckey, cval in ea_contributes.items():
                merged.setdefault(ckey, cval)
            manifest.contributes = merged
        # Mirror the shipped skills/rules tree into the manifest contributions
        # so the market can advertise them and activation loads them through
        # the plugin itself.
        _attach_packaged_contributions(manifest, pkg)
        # Integrity is file-hash verification -- no plugin code runs here.
        if not _verify_integrity(manifest, pkg.pkg_dir):
            logger.warning("Integrity check failed for '%s'; skipping", pkg.name)
            self._failed[pkg.name] = "integrity verification failed"
            return
        from encre.plugins.sdk_guard import PluginRejected

        try:
            self._enforce_sdk(str(manifest.pkg_dir), manifest.source, manifest.name)
        except PluginRejected as exc:
            logger.warning("Plugin '%s' rejected by SDK guard: %s", manifest.name, exc)
            self._failed[manifest.name] = str(exc)
            self._states[manifest.name] = PluginState.FAILED
            return
        shell = _ProcessLazyPlugin(manifest)
        self.register(shell)
        if self._plugins.get(manifest.name) is not shell:
            # register() rejected the shell (engine gate / higher-priority
            # registration already present).
            return
        logger.info(
            "Registered third-party EA package '%s' for auto-activation (transport=process)",
            manifest.name,
        )
