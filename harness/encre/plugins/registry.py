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

import contextlib
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from encre.kernel.services import (
    get_store,
    set_plugin_registry_factory,
    shared_plugin_registry,
    shared_plugin_registry_raw,
)
from encre.logging_config import get_logger
from encre.plugins._deps import (
    _dependency_satisfied,  # noqa: F401  (re-exported for `from encre.plugins.registry import ...`)
    _engine_satisfied,
    _parse_dependency,  # noqa: F401  (re-exported for `from encre.plugins.registry import ...`)
    _version_tuple,  # noqa: F401  (re-exported for `from encre.plugins.registry import ...`)
)
from encre.plugins.activation import PluginActivation
from encre.plugins.auth import auth_status as _auth_status
from encre.plugins.bootstrap import bin_status_map, installable_bins
from encre.plugins.discovery import PluginDiscovery
from encre.plugins.host import PluginHost
from encre.plugins.resources import PluginResources, _source_priority
from encre.plugins.transport import (
    PluginTransport,
)
from encre.plugins.types import (
    ConnectorKind,
    EncrePlugin,
    PluginManifest,
    PluginSource,
    PluginState,
    connector_is,
)
from encre.storage.io import read_json, write_json

logger = get_logger("encre.plugins")

#: Upper bound on consecutive trailing listener rounds caused by changes
#: raised while listeners are running.  Prevents an ill-behaved listener that
#: always mutates the registry from spinning forever.
_MAX_CHANGE_NOTIFY_ROUNDS = 8


from encre.plugins.registry_support import (  # noqa: F401  (re-exported API)
    _ENTRY_POINT_GROUP,
    _EA_ENTRY_POINT_GROUP,
    _HybridPlugin,
    _harness_version,
    _resolve_harness_version,
    manifest_is_builtin,
)


def _plugin_options_snapshot(name: str) -> dict[str, dict[str, bool]]:
    """Persisted capability switches for *name* (empty when none disabled)."""
    if not name:
        return {}
    try:
        from encre.plugins.options import plugin_options

        return plugin_options(name)
    except Exception:
        return {}


class PluginRegistry(PluginResources, PluginActivation, PluginDiscovery):
    """Discovers, loads, and manages lifecycle of encre plugins.

    Discovery order (later overrides earlier):
    1. Bundled plugins (encre/plugins/bundled/)
    2. pip-installed plugins (entry point: encre.plugins)
    3. EA extension packages (entry point: ea.plugins)
    4. Project-local plugins (./.encre/plugins/)
    5. User-local plugins (<data_root>/plugins/)
    """

    def __init__(self) -> None:
        self._plugins: dict[str, EncrePlugin] = {}
        self._manifests: dict[str, PluginManifest] = {}
        # Explicit lifecycle state per plugin (see PluginState).  ``_failed``
        # holds the error text for plugins whose state is FAILED.
        self._states: dict[str, PluginState] = {}
        self._failed: dict[str, str] = {}
        # The registry's own PluginHost: a single capability object that
        # captures every plugin side-effect registered through its
        # context during auto-activation.  The embedding server reads
        # ws_handlers, http_routes and lifecycle hooks from here.
        self._host: PluginHost | None = None
        # Reversible side-effect undo stacks (LIFO rollback on deactivate)
        self._undo_stack: dict[str, list] = {}
        # Lazy plugins: name -> (plugin_dir, source, manifest); code is
        # only imported when an activation event fires (Task 9.4)
        self._lazy: dict[str, tuple[Path, PluginSource, PluginManifest]] = {}
        # Already-instantiated plugins held dormant for event activation:
        # EA packages import their code at discovery, so their
        # ``activation_events`` can only defer *activation*, not import.
        # Cleared per-name when activate() runs.
        self._lazy_registered: set[str] = set()
        # Third-party plugins awaiting user confirmation: name ->
        # {"loader": callable, "pkg": EaPackageInfo | None}.  Their code is
        # NOT imported at discovery time (dynamic authorisation): an inert
        # shell built from static metadata is registered instead, and the
        # real module is only imported by :meth:`confirm_activation`.
        self._pending: dict[str, dict[str, Any]] = {}
        # Names queued by the hot-reloader to re-activate after the next
        # discover_all() (non-mandatory plugins that were active before).
        self._reactivate_queue: set[str] = set()
        # Distributed plugin transports (name -> PluginTransport).
        # Populated during activate() when manifest.transport != "local".
        self._transports: dict[str, PluginTransport] = {}
        # Tool metadata cache: avoids re-calling get_tools() / RPC on
        # every get_all_tools() invocation.
        self._tool_cache: list[Any] | None = None
        self._core_tool_cache: list[Any] | None = None
        self._deferred_tool_cache: list[Any] | None = None
        #: Collision-resolved ``(manifest, owner, tool)`` triples, built once
        #: per cache epoch by :meth:`_resolve_tools`.
        self._resolved_tools: list[tuple[PluginManifest, str, Any]] | None = None
        self._skill_cache: list[Any] | None = None
        self._rule_cache: list[dict[str, Any]] | None = None
        self._hook_cache: dict[str, list[Any]] | None = None
        self._backend_cache: dict[str, type[Any]] | None = None
        # Declarative contributions parsed from the manifest at activation:
        # plugin name -> [{event, handler, handler_ref, priority, timeout}]
        # and plugin name -> {backend_name: class}.
        self._decl_hooks: dict[str, list[dict[str, Any]]] = {}
        self._decl_backends: dict[str, dict[str, type[Any]]] = {}
        # S6-S9: extension surface caches
        self._context_cache: list[Any] | None = None
        self._ui_cache: list[Any] | None = None
        self._gateway_cache: list[Any] | None = None
        self._memory_cache: list[Any] | None = None
        self._tool_meta_cache: list[Any] | None = None
        # Installed-ledger memo: ``installed.json`` was re-read from disk on
        # every snapshot_states()/is_plugin_disabled() call.  Validated by
        # the file's ``st_mtime_ns`` so external edits are still picked up;
        # invalidated (mtime reset) by every local write.
        self._ledger_mtime: int | None = None
        self._ledger_cache: dict[str, dict[str, Any]] = {}
        # Package presence is stable until its parent directory changes.  A
        # snapshot stats each shared parent once instead of every plugin.
        self._presence_cache: dict[str, tuple[tuple[int, int, int], bool]] = {}
        # tool_owner memo: the permission hot path used to re-scan every
        # activated plugin's tool list on each lookup.  Rebuilt on
        # :meth:`_invalidate_cache` (activate/deactivate/register).
        self._owner_map: dict[str, str] | None = None
        # Per-plugin activation mutexes: the ACTIVATED check inside
        # :meth:`activate` and the state flip at its end are not atomic,
        # so two racing callers (auto wave + manual) could both run
        # ``on_activate`` and double-register every contribution.
        self._activation_locks: dict[str, threading.RLock] = {}
        self._activation_locks_guard = threading.Lock()
        # Change listeners (agent reload hooks).  Notified only on real
        # registration / activation changes -- never on ledger writes, which
        # fire repeatedly during an install.
        self._change_listeners: list[Callable[[], None]] = []
        self._change_listeners_lock = threading.Lock()
        # Re-entrancy guard: a listener reload may re-activate plugins and
        # fire another notification; a same-thread nested notification is
        # coalesced into the outer dispatch.  Concurrent threads that ask for
        # a notification while one is in flight set ``_notify_pending`` and
        # are answered by a trailing round of the owning dispatcher, so no
        # change notification is lost and listeners never run concurrently.
        self._notifying_change = False
        self._notifying_owner: int | None = None
        self._notify_pending = False
        self._notify_generation = 0
        self._notify_state_lock = threading.Lock()
        self._notify_cond = threading.Condition(self._notify_state_lock)
        # Coalescing for batch activation: activate_all runs each wave in
        # worker threads while the calling thread waits on completion holding
        # ``_activate_all_lock``.  A worker that synchronously notified
        # listeners would deadlock as soon as a listener re-enters
        # activate_all (same lock, owned by the waiting thread).  Notifications
        # raised while a batch is in flight are folded into one emission that
        # activate_all performs after it has released the lock.  The batch
        # counter/dirty flag are guarded by ``_batch_state_lock`` because wave
        # workers mutate them concurrently with the calling thread entering
        # and leaving the batch.
        self._activation_batch_depth = 0
        self._activation_batch_dirty = False
        self._batch_state_lock = threading.Lock()
        # Process-wide activation serialisation lock (created eagerly so
        # concurrent first callers cannot race on lazy initialisation).
        self._activate_all_lock = threading.RLock()
        # Per-registry TLS marker set on activation wave worker threads so a
        # plugin's ``on_activate`` that calls ``activate_all`` again does not
        # deadlock waiting on the lock its caller already holds.
        self._activation_tls = threading.local()
        # Streaming discovery → immediate parallel activation.  While enabled,
        # every auto-eligible plugin is submitted to a bounded pool the moment
        # register() lands (dependents wait in ``_stream_activation_pending``
        # until their dependencies report ACTIVATED), instead of waiting for
        # the whole discovery scan to finish.
        self._stream_activation = False
        self._stream_activation_host: dict[str, Any] | None = None
        self._stream_activation_pool: ThreadPoolExecutor | None = None
        self._stream_activation_futures: list[Any] = []
        self._stream_activation_pending: set[str] = set()
        self._stream_activation_lock = threading.Lock()
        # Discovery is a single-flight operation: a concurrent ensure_loaded /
        # hot-reload call must wait for the running scan instead of starting a
        # second parallel import sweep (duplicated work, signature races and
        # duplicate activation churn).
        self._discover_state_lock = threading.Lock()
        self._discover_in_progress = False
        self._discover_owner: int | None = None
        self._discover_done_event: threading.Event | None = None

    def _activation_lock(self, name: str) -> threading.RLock:
        """Return the per-plugin activation mutex (created on first use)."""
        lock = self._activation_locks.get(name)
        if lock is None:
            with self._activation_locks_guard:
                lock = self._activation_locks.get(name)
                if lock is None:
                    lock = threading.RLock()
                    self._activation_locks[name] = lock
        return lock

    def add_change_listener(self, listener: Callable[[], None]) -> None:
        """Register a callback fired after the plugin set changes.

        Listeners are invoked with no arguments after a plugin is registered,
        activated, deactivated or removed, so an embedding agent can resync
        its live contributions (tools, MCP servers, ...) in the same turn.
        Duplicate registrations are ignored.
        """
        with self._change_listeners_lock:
            if listener not in self._change_listeners:
                self._change_listeners.append(listener)

    def remove_change_listener(self, listener: Callable[[], None]) -> None:
        """Unregister a callback previously added with :meth:`add_change_listener`."""
        with self._change_listeners_lock:
            try:
                self._change_listeners.remove(listener)
            except ValueError:
                logger.debug("plugin change listener was already removed")

    def _notify_plugins_changed(self) -> None:
        """Notify listeners that the plugin set changed.

        The listener list is copied before dispatch so a listener may add or
        remove listeners safely.  A failing listener is logged and never
        propagates into the lifecycle method that triggered the notification.
        Same-thread re-entrant notifications (a listener reload re-activating
        plugins) are coalesced into the outer dispatch so one outer change
        produces exactly one notification per listener.  A notification asked
        for by *another* thread while a dispatch is in flight is not lost: the
        caller waits and the owning dispatcher performs one trailing round
        (listeners still never run concurrently).  Notifications raised while
        ``activate_all`` is running its wave workers are deferred until the
        batch finishes and the activation lock has been released (see
        :meth:`activate_all`).
        """
        me = threading.get_ident()
        with self._notify_state_lock:
            while True:
                with self._batch_state_lock:
                    if self._activation_batch_depth > 0:
                        self._activation_batch_dirty = True
                        return
                if not self._notifying_change:
                    self._notifying_change = True
                    self._notifying_owner = me
                    break
                if self._notifying_owner == me:
                    # Re-entrant call from a listener on the owning thread:
                    # coalesced into the outer dispatch.
                    return
                # Another thread owns the current dispatch.  Wait until it
                # finishes; a trailing round covers our change or we retry.
                observed_generation = self._notify_generation
                self._notify_pending = True
                self._notify_cond.wait()
                if self._notify_generation != observed_generation:
                    return
        rounds = 0
        try:
            while True:
                with self._change_listeners_lock:
                    listeners = list(self._change_listeners)
                for listener in listeners:
                    try:
                        listener()
                    except Exception as exc:
                        logger.warning("Plugin change listener failed: %s", exc, exc_info=True)
                rounds += 1
                with self._notify_state_lock:
                    if self._notify_pending and rounds < _MAX_CHANGE_NOTIFY_ROUNDS:
                        self._notify_pending = False
                        self._notify_generation += 1
                        continue
                    self._notify_pending = False
                    self._notify_generation += 1
                    self._notifying_change = False
                    self._notifying_owner = None
                    self._notify_cond.notify_all()
                    return
        except BaseException:
            with self._notify_state_lock:
                self._notifying_change = False
                self._notifying_owner = None
                self._notify_pending = False
                self._notify_generation += 1
                self._notify_cond.notify_all()
            raise

    @property
    def count(self) -> int:
        return len(self._plugins)

    @property
    def active_count(self) -> int:
        return sum(1 for s in self._states.values() if s == PluginState.ACTIVATED)

    def plugin_state(self, name: str) -> PluginState | None:
        """Return the explicit lifecycle state of a plugin, or ``None``."""
        return self._states.get(name)

    @property
    def host(self) -> PluginHost:
        """The registry-owned plugin host.

        All plugins auto-activated by this registry register their side
        effects (tools, ws_handlers, http_routes, lifecycle hooks, ...)
        into this host, so an embedding server can read them back after
        :meth:`discover_all` / warmup without re-activating anything.
        """
        if self._host is None:
            self._host = PluginHost()
        return self._host

    def attach_host(self, host: PluginHost) -> None:
        """Attach an application-owned PluginHost (e.g. the server's).

        Must be called *before* :meth:`discover_all` so auto-activation
        registers plugin side effects into the embedding application's
        host rather than a private one.  This is how the server surfaces
        (ws_handlers / http_routes / lifecycle / gateway adapters ...)
        become populated.
        """
        self._host = host

    #: Host of the most recently loaded agent (set by ``Agent``).  The
    #: prompt phase reads context providers from here *and* from the
    #: shared host, because plugins activated on either path register
    #: into their respective host.
    agent_host: PluginHost | None = None

    def default_host_dict(self) -> dict[str, Any]:
        """Build the surface→host mapping for the registry's own host."""
        return self.host.build_host_dict()

    def pending_lazy(self) -> list[str]:
        """Return names of plugins waiting for an activation event."""
        return sorted(set(self._lazy) | self._lazy_registered)

    def register(self, plugin: EncrePlugin) -> None:
        """Register a plugin instance directly.

        The manifest's engine requirement (``engines["encre"]``) is validated
        against the running harness version
        *before* registration: an incompatible plugin is recorded as FAILED
        and never becomes activatable.
        """
        name = plugin.manifest.name
        if not _engine_satisfied(plugin.manifest.encre_engine, _harness_version()):
            reason = (
                f"requires harness {plugin.manifest.encre_engine}, running {_harness_version()}"
            )
            logger.warning("Plugin {!r} rejected: {}", name, reason)
            self._failed[name] = reason
            self._states[name] = PluginState.FAILED
            return
        existing = self._plugins.get(name)
        if existing is not None:
            # Respect discovery priority: keep the higher-priority source.
            # Equal priority keeps the existing registration — discovery
            # order (directory scan before entry points) wins.
            existing_source_priority = _source_priority(existing.manifest.source)
            new_source_priority = _source_priority(plugin.manifest.source)
            if new_source_priority <= existing_source_priority:
                # New source is not higher priority — skip
                return
        self._plugins[name] = plugin
        self._manifests[name] = plugin.manifest
        # A (re-)registered instance is not activated yet, even if a plugin
        # with the same name was active before — activation is explicit.
        # Plugins declaring ``activation_events`` stay dormant (LAZY) until
        # a matching event fires via emit_activation_event(); auto-activation
        # paths skip them.
        if plugin.manifest.activation_events:
            self._states[name] = PluginState.LAZY
            self._lazy_registered.add(name)
        else:
            self._states[name] = PluginState.DISCOVERED
        self._failed.pop(name, None)
        self._notify_plugins_changed()
        self._stream_activation_on_register(name)

    # ── Streaming discovery activation ────────────────────────────────

    def begin_stream_activation(self, host: dict[str, Any] | None = None) -> None:
        """Start activating each plugin in parallel as soon as it registers."""
        with self._stream_activation_lock:
            if self._stream_activation:
                return
            self._stream_activation = True
            self._stream_activation_host = host if host is not None else self.default_host_dict()
            self._stream_activation_pool = ThreadPoolExecutor(
                max_workers=max(2, min(8, (os.cpu_count() or 4) * 2)),
                thread_name_prefix="ea-stream-activate",
            )
            self._stream_activation_futures = []
            self._stream_activation_pending = set()

    def _stream_activation_eligible(self, name: str) -> bool:
        if name not in self._manifests:
            return False
        if self._states.get(name) == PluginState.ACTIVATED:
            return False
        try:
            if self.is_builtin(name):
                return True
            return bool(self.plugin_auto_activate_enabled(name)) and not bool(
                self.is_plugin_disabled(name)
            )
        except Exception:
            return False

    def _stream_activation_deps_ready(self, name: str) -> bool:
        manifest = self._manifests.get(name)
        if manifest is None:
            return False
        for raw in getattr(manifest, "dependencies", None) or []:
            parsed = _parse_dependency(raw)
            if parsed is None or parsed[0] == name:
                continue
            dep = parsed[0]
            if self._states.get(dep) == PluginState.ACTIVATED:
                continue
            return False
        return True

    def _stream_activation_on_register(self, name: str) -> None:
        with self._stream_activation_lock:
            if not self._stream_activation:
                return
            if not self._stream_activation_eligible(name):
                return
            self._stream_activation_pending.add(name)
        self._drain_stream_activation()

    def _drain_stream_activation(self) -> None:
        """Submit every pending plugin whose dependencies are satisfied."""
        while True:
            ready: list[str] = []
            with self._stream_activation_lock:
                if not self._stream_activation or self._stream_activation_pool is None:
                    return
                for name in list(self._stream_activation_pending):
                    if not self._stream_activation_eligible(name):
                        self._stream_activation_pending.discard(name)
                        continue
                    if self._stream_activation_deps_ready(name):
                        self._stream_activation_pending.discard(name)
                        ready.append(name)
            if not ready:
                return
            for name in ready:
                with self._stream_activation_lock:
                    pool = self._stream_activation_pool
                    host = self._stream_activation_host
                    if pool is None or not self._stream_activation:
                        return
                    future = pool.submit(self._stream_activate_one, name, host)
                    self._stream_activation_futures.append(future)

    def _stream_activate_one(self, name: str, host: dict[str, Any] | None) -> None:
        try:
            self._activation_tls.is_wave_worker = True
            try:
                self.activate(name, host=host)
            finally:
                self._activation_tls.is_wave_worker = False
        except Exception:
            logger.warning("Streaming activation failed for '%s'", name, exc_info=True)
        finally:
            # Dependents waiting on this plugin can now start.
            self._drain_stream_activation()

    def finish_stream_activation(self) -> None:
        """Wait for streamed activations; flush dependency-blocked plugins."""
        with self._stream_activation_lock:
            pool = self._stream_activation_pool
            if not self._stream_activation or pool is None:
                return
            pending = list(self._stream_activation_pending)
            self._stream_activation_pending.clear()
            self._stream_activation_futures.extend(
                pool.submit(self._stream_activate_one, name, self._stream_activation_host)
                for name in pending
            )
        # Wait for every submitted activation (including dependents chained
        # while waiting) before closing the pool.
        while True:
            with self._stream_activation_lock:
                futures = list(self._stream_activation_futures)
                pool = self._stream_activation_pool
            if not futures or pool is None:
                break
            pending_futures = [f for f in futures if not f.done()]
            if not pending_futures:
                break
            for future in pending_futures:
                with contextlib.suppress(BaseException):
                    future.result()
            self._drain_stream_activation()
        with self._stream_activation_lock:
            pool = self._stream_activation_pool
            self._stream_activation = False
            self._stream_activation_pool = None
            self._stream_activation_host = None
            self._stream_activation_futures = []
            self._stream_activation_pending.clear()
        if pool is not None:
            pool.shutdown(wait=False)

    def unregister(self, name: str) -> bool:
        """Remove a plugin from the registry and deactivate it if needed."""
        if self.is_builtin(name):
            logger.warning("Refusing to unregister built-in plugin '%s'", name)
            return False
        if self._states.get(name) == PluginState.ACTIVATED:
            self.deactivate(name)
        self._pending.pop(name, None)
        removed = self._plugins.pop(name, None) is not None
        self._manifests.pop(name, None)
        self._failed.pop(name, None)
        self._states.pop(name, None)
        self._lazy_registered.discard(name)
        if self._decl_hooks.pop(name, None) or self._decl_backends.pop(name, None):
            self._invalidate_cache()
        if removed:
            self._notify_plugins_changed()
        return removed

    def get(self, name: str) -> EncrePlugin | None:
        """Return the registered plugin with the given name, or None."""
        return self._plugins.get(name)

    def get_manifest(self, name: str) -> PluginManifest | None:
        """Return the manifest for a registered plugin, or None."""
        return self._manifests.get(name)

    def is_builtin(self, name: str) -> bool:
        """True when *name* identifies a non-removable built-in plugin."""
        return manifest_is_builtin(self.get_manifest(name))

    def connector_provider_plugin(
        self, kind: ConnectorKind | str, connector_name: str
    ) -> str | None:
        """Name of the registered plugin whose manifest provides *connector_name*.

        Both connector subtypes share this lookup: ``kind`` selects ``im`` or
        ``mcp`` while the descriptor lookup itself is identical.
        """
        target = str(connector_name or "")
        if not target:
            return None
        for name, manifest in self._manifests.items():
            for entry in getattr(manifest, "provides_connectors", None) or []:
                if connector_is(entry, kind) and str(entry.get("name", "")) == target:
                    return name
        return None

    def connector_owner_plugin(self, kind: ConnectorKind | str, connector_name: str) -> str | None:
        """Owner plugin when a connector of *kind* is embedded in a standard plugin.

        A standalone MCP connector installed through the connector settings
        pipeline is itself a product-generated ``ea-connector-mcp-*`` package
        (tags ``connector``/``mcp`` + ``generated``): that row may be updated
        by re-running the install pipeline.  Any other plugin package
        declaring the connector in ``provides_connectors`` — today's built-in
        web search is NOT one (it calls Exa inside ``encre.search``); a user
        plugin with connector content is — owns it as part of its own
        capability surface, so it must never be turned into a second
        standalone connector package.

        Args:
            kind: Connector subtype to look up (``im`` or ``mcp``).
            connector_name: Connector name to look up.

        Returns:
            The owning plugin's manifest name, or ``None`` when no plugin
            declares it or the only provider is a generated connector package.
        """
        owner = self.connector_provider_plugin(kind, connector_name)
        if owner is None:
            return None
        manifest = self._manifests.get(owner)
        tags = {str(tag).strip().lower() for tag in (getattr(manifest, "tags", None) or [])}
        connectors = getattr(manifest, "provides_connectors", None) or []
        if "generated" in tags and any(connector_is(entry, kind) for entry in connectors):
            return None
        return owner

    def list_all(self) -> list[PluginManifest]:
        """Return manifests for every registered plugin."""
        return list(self._manifests.values())

    def list_activated(self) -> list[str]:
        """Return the sorted names of currently activated plugins."""
        return sorted(
            name for name, state in self._states.items() if state == PluginState.ACTIVATED
        )

    def list_failed(self) -> dict[str, str]:
        """Return a mapping of plugin name to the error that caused load failure."""
        return dict(self._failed)

    def _present_on_disk(
        self,
        manifest: PluginManifest,
        parent_stamps: dict[str, tuple[int, int, int]] | None = None,
    ) -> bool:
        """True when *manifest* describes a package that is really on disk.

        The ledger only records what the market installed, so it can never
        answer "is this plugin present on this machine": the 247 vendor
        packages and every entry-point/pip install live on disk WITHOUT a
        record, and a record can outlive its directory.  Presence is
        therefore read from the package itself — the scanned ``pkg_dir``
        when discovery found one, else the source that produced the
        manifest (bundled / installed / project / user are all disk- or
        distribution-backed; only the hardcoded ``mandatory`` core has no
        package of its own).
        """
        pkg_dir = str(getattr(manifest, "pkg_dir", "") or "")
        if pkg_dir:
            path = Path(pkg_dir)
            if parent_stamps is None:
                return path.is_dir()
            parent = str(path.parent)
            stamp = parent_stamps.get(parent)
            if stamp is None:
                try:
                    info = path.parent.stat()
                    stamp = (info.st_mtime_ns, info.st_size, info.st_ino)
                except OSError:
                    stamp = (0, 0, 0)
                parent_stamps[parent] = stamp
            cached = self._presence_cache.get(pkg_dir)
            if cached is not None and cached[0] == stamp:
                return cached[1]
            present = path.is_dir()
            self._presence_cache[pkg_dir] = (stamp, present)
            return present
        return manifest.source is not PluginSource.MANDATORY

    def snapshot_states(self) -> list[dict[str, Any]]:
        """Return a JSON-friendly lifecycle snapshot of every registered plugin.

        Each entry carries ``name``, ``version``, ``tier``, ``source``,
        ``state``, ``installed`` and ``enabled`` — this is the payload
        broadcast to the frontend as the ``plugin_changed`` frame after a hot
        reload or lifecycle change.

        ``installed`` is presence, not bookkeeping: the plugin has a package
        on this machine (see :meth:`_present_on_disk`) and is not a PENDING
        shell awaiting the user's authorisation.  ``enabled`` is the ledger's
        switch — an absent record means "nobody ever disabled it", so
        everything on disk reads as enabled until the user says otherwise.
        Ledger membership alone no longer decides ``installed``: it used to,
        which made the market's "Installed" tab empty on a machine holding
        hundreds of working plugins, because only market/zip installs are
        recorded.

        The author contact block (``author``/``email``/``homepage``/
        ``repository``/``docs``) rides along so the desktop fault card can
        point the user at the plugin's own support channel without a second
        round-trip.  Empty strings are dropped, so an undeclared contact
        simply does not appear on the wire.
        """
        ledger = self._load_installed_ledger()
        snapshot: list[dict[str, Any]] = []
        parent_stamps: dict[str, tuple[int, int, int]] = {}
        for name, manifest in self._manifests.items():
            rec = ledger.get(name)
            is_builtin = manifest_is_builtin(manifest)
            state = self._states.get(name, PluginState.DISCOVERED)
            # Presence on this machine — what the market's "Installed" tab
            # and the fault card mean by "installed".  A PENDING shell is not
            # installed yet: its code was never imported and the user may
            # still deny it.
            present = state is not PluginState.PENDING and self._present_on_disk(
                manifest, parent_stamps
            )
            entry: dict[str, Any] = {
                "name": name,
                "version": manifest.version,
                "description": getattr(manifest, "description", ""),
                "tier": getattr(manifest, "tier", "user"),
                "source": manifest.source.value,
                "state": state.value,
                "installed": rec is not None or present,
                # Built-in plugins are never governed by the enable/disable
                # ledger: they ship with the harness and are always active.
                "enabled": True
                if is_builtin
                else not (rec is not None and rec.get("enabled") is False),
            }
            contact = {
                "author": getattr(manifest, "author", ""),
                "co_authors": list(getattr(manifest, "co_authors", None) or []),
                # Short human-friendly name for user-facing surfaces; blank
                # stays off the wire and the UI falls back to ``name``.
                "display_name": getattr(manifest, "display_name", ""),
                "email": getattr(manifest, "email", ""),
                "homepage": getattr(manifest, "homepage", ""),
                "repository": getattr(manifest, "repository", ""),
                "docs": getattr(manifest, "docs", ""),
                # The plugin's own glyph, so every surface that names this
                # plugin (cards, lists, the fault header) shows its icon
                # rather than a generic one.
                "icon": getattr(manifest, "icon", ""),
            }
            entry.update({k: v for k, v in contact.items() if v})
            # Internal plugins stay registered/active but must never be listed
            # by a user-facing surface (market, installed list, search).
            # Every harness built-in is internal by definition.
            if is_builtin or getattr(manifest, "hidden", False):
                entry["hidden"] = True
            extra = {
                "license": getattr(manifest, "license", ""),
                "tags": list(getattr(manifest, "tags", None) or []),
                # Declared permission strings — the market detail view lists
                # them before install so the user sees the grant surface.
                "permissions": list(getattr(manifest, "permissions", None) or []),
                # The two other layers of the grant model travel with the
                # entry so a detail page can state what the plugin may
                # actually touch: `resources` is the fail-closed engine
                # vocabulary (file_read/file_write/network/process_spawn/…)
                # and `ui_permissions` the renderer surfaces it may reach.
                "resources": dict(getattr(manifest, "resources", None) or {}),
                "ui_permissions": dict(getattr(manifest, "ui_permissions", None) or {}),
                "activation": getattr(manifest, "activation", "deferred"),
                "transport": getattr(manifest, "transport", "local"),
                # External CLIs the plugin drives and the subset it installs
                # itself on activation (download or bootstrap).  A CLI-driven
                # tool package has no callable tool functions, so the detail
                # page lists these executables as its tools.
                "requires_bins": list(getattr(manifest, "requires_bins", None) or []),
                "auto_install_bins": installable_bins(manifest),
                # Live installation status + version per required CLI, resolved
                # the same way requirement bootstrap looks for binaries.  The
                # desktop CLI rows render version + green/red indicator from it.
                "bin_status": bin_status_map(manifest),
                # Explicitly-disabled capability switches from plugin settings
                # (``plugin_configure``): {kind: {key: bool}}.  Absent rows
                # are allowed (manifest default).
                "options": _plugin_options_snapshot(str(getattr(manifest, "name", "") or "")),
                # Declarative login contract + masked live status.  Only
                # plugins that actually declare ``auth`` carry these keys, so
                # unrelated entries stay unchanged on the wire.
                "auth": dict(getattr(manifest, "auth", None) or {}),
                "auth_status": _auth_status(manifest) if getattr(manifest, "auth", None) else {},
                # Declarative capability listings — let consumers (plugin
                # market detail views, fault cards) show what the plugin
                # provides without probing its code.  Empty lists are
                # dropped so undeclared surfaces do not appear on the wire.
                "provides": {
                    key: values
                    for key, values in {
                        "tools": list(getattr(manifest, "provides_tools", None) or []),
                        "skills": list(getattr(manifest, "provides_skills", None) or []),
                        "hooks": list(getattr(manifest, "provides_hooks", None) or []),
                        "backends": list(getattr(manifest, "provides_backends", None) or []),
                        "context": list(getattr(manifest, "provides_context", None) or []),
                        "ui": list(getattr(manifest, "provides_ui", None) or []),
                        "memory": list(getattr(manifest, "provides_memory", None) or []),
                        "connectors": [
                            dict(entry)
                            for entry in (getattr(manifest, "provides_connectors", None) or [])
                            if connector_is(entry)
                        ],
                        "agents": list(getattr(manifest, "provides_agent", None) or []),
                        "rules": list(getattr(manifest, "provides_rules", None) or []),
                    }.items()
                    if values
                },
            }
            entry.update({k: v for k, v in extra.items() if v})
            snapshot.append(entry)
        return snapshot

    def tool_owner(self, tool_name: str) -> str | None:
        """Name of the activated plugin that provides ``tool_name``.

        Served from a memoised ``tool -> owner`` map (rebuilt when the
        activation set changes via :meth:`_invalidate_cache`); the permission
        hot path used to re-scan every activated plugin on each lookup.
        Returns ``None`` for core tools and for names no active plugin claims.
        """
        if not tool_name:
            return None
        if self._owner_map is None:
            self._owner_map = self._build_owner_map()
        return self._owner_map.get(tool_name)

    def _build_owner_map(self) -> dict[str, str]:
        """Build ``tool_name -> owner`` across all activated plugins.

        Ownership is read from :meth:`_resolve_tools`, the exact list the
        agent injects, so the permission engine can never audit one plugin for
        a call the model routed to another.  Declared ``provides_tools`` then
        fills names no activated plugin live-provides (an activated shell whose
        code has not been imported yet); it never overrides a real provider.
        """
        owners: dict[str, str] = {}
        for _manifest, owner, tool in self._resolve_tools():
            owners[tool.name] = owner
        for name in self.list_activated():
            manifest = self._manifests.get(name)
            if manifest is None:
                continue
            for tool_name in manifest.provides_tools or ():
                owners.setdefault(str(tool_name), name)
        return owners

    def contact(self, name: str) -> dict[str, Any]:
        """The plugin's declared support channels, empty strings omitted."""
        manifest = self._manifests.get(name)
        if manifest is None:
            return {}
        out: dict[str, Any] = {
            "author": getattr(manifest, "author", ""),
            "co_authors": list(getattr(manifest, "co_authors", None) or []),
            "email": getattr(manifest, "email", ""),
            "homepage": getattr(manifest, "homepage", ""),
            "repository": getattr(manifest, "repository", ""),
            "docs": getattr(manifest, "docs", ""),
        }
        return {k: v for k, v in out.items() if v}

    # ── Installed-plugin ledger (installed.json) ─────────────────

    @staticmethod
    def _installed_ledger_path() -> Path:
        """Path of the authoritative installed-plugin ledger."""
        from encre.paths import get_data_dir

        return get_data_dir("plugins", "installed.json", ensure=False)

    def _load_installed_ledger(self) -> dict[str, dict[str, Any]]:
        """Load ``{name: record}`` from ``installed.json`` (missing -> empty).

        Memoised per process against the file's ``st_mtime_ns``: the
        snapshot broadcast and the per-plugin disabled checks used to
        re-read the JSON on every call.  Returns a copy so callers that
        mutate the result (``record_installed`` / ``record_uninstalled``)
        never poison the memo.
        """
        path = self._installed_ledger_path()
        info = get_store().object_info(str(path))
        if info is None:
            self._ledger_mtime = None
            self._ledger_cache = {}
            return {}
        mtime = int(info.mtime * 1_000_000_000)
        if self._ledger_mtime == mtime:
            return dict(self._ledger_cache)
        try:
            raw = read_json(path, default=None)
            if not isinstance(raw, dict):
                raise ValueError("ledger is not a JSON object")
        except Exception:
            self._ledger_mtime = mtime
            self._ledger_cache = {}
            return {}
        plugins = raw.get("plugins") if isinstance(raw, dict) else None
        self._ledger_cache = plugins if isinstance(plugins, dict) else {}
        self._ledger_mtime = mtime
        return dict(self._ledger_cache)

    def _save_installed_ledger(self, records: dict[str, dict[str, Any]]) -> None:
        """Persist the installed-plugin ledger through the active store."""
        path = self._installed_ledger_path()
        write_json(path, {"version": 1, "plugins": records})
        # Drop the memo so the next read sees the freshly written content
        # even when the write lands within the same mtime tick.
        self._ledger_mtime = None

    def record_installed(
        self,
        name: str,
        version: str,
        *,
        source: str = "user",
        pkg_dir: str = "",
        sha256: str = "",
    ) -> None:
        """Add (or refresh) a plugin's entry in the installed ledger.

        An existing record's ``enabled`` flag is preserved so reinstalling
        a disabled plugin does not silently re-enable it.
        """
        records = self._load_installed_ledger()
        prev = records.get(name)
        merged: dict[str, Any] = {
            "version": version,
            "source": source,
            "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "enabled": True if prev is None else prev.get("enabled", True),
            "pkg_dir": pkg_dir,
            "sha256": sha256,
        }
        records[name] = merged
        self._save_installed_ledger(records)

    def record_uninstalled(self, name: str) -> None:
        """Drop a plugin's entry from the installed ledger (no-op if absent).

        Its persistent state file is deleted too: an uninstalled plugin must
        not keep data on the user's machine.
        """
        records = self._load_installed_ledger()
        if name in records:
            records.pop(name)
            self._save_installed_ledger(records)
        try:
            from encre.plugins.state import state_path

            # Plugin state is a cross-process contract (workers read the same
            # path directly), so it stays a plain file, not a store document.
            from encre.capabilities.fs import remove

            remove(state_path(name))
        except OSError as exc:
            logger.warning("Could not remove plugin state for '%s': %s", name, exc)

    def installed_records(self) -> dict[str, dict[str, Any]]:
        """Return the raw ``{name: record}`` installed ledger."""
        return self._load_installed_ledger()

    def is_plugin_disabled(self, name: str) -> bool:
        """True when the installed ledger marks *name* as disabled."""
        if self.is_builtin(name):
            return False
        rec = self._load_installed_ledger().get(name)
        return rec is not None and rec.get("enabled") is False

    # ── Plugin-system settings (global, not per-plugin) ──────────────
    def _plugin_system_settings_path(self) -> Path:
        """Path of the global plugin-system settings document."""
        from encre.paths import get_data_dir

        return get_data_dir("plugins", "state", ensure=True) / "system.json"

    def plugin_system_auto_activate(self) -> bool:
        """Global auto-activation switch (default ``True``)."""
        data = read_json(self._plugin_system_settings_path(), default={})
        if isinstance(data, dict):
            return data.get("auto_activate", True) is not False
        return True

    def plugin_auto_activate_enabled(self, name: str) -> bool:
        """Whether *name* participates in automatic activation.

        Controlled globally by :meth:`plugin_system_auto_activate` (the
        plugin-system settings page toggle); built-ins always auto-activate,
        while manifest ``activation="manual"`` / declared
        ``activation_events`` keep their opt-out.  Disabled plugins are
        filtered by the callers.
        """
        if self.is_builtin(name):
            return True
        if not self.plugin_system_auto_activate():
            return False
        manifest = self._manifests.get(name)
        if manifest is None:
            return False
        if getattr(manifest, "activation", "deferred") == "manual":
            return False
        return not bool(getattr(manifest, "activation_events", None))

    def set_plugin_system_auto_activate(self, auto: bool) -> bool:
        """Persist the global auto-activation switch and apply it live.

        Arguments:
            auto: ``True`` activates every enabled non-built-in plugin that
                was auto-activation eligible; ``False`` deactivates every
                active non-built-in plugin (built-ins stay mandatory).
        """
        write_json(
            self._plugin_system_settings_path(),
            {"auto_activate": bool(auto)},
        )
        if auto:
            for name in list(self._plugins):
                if self.is_builtin(name) or self.is_plugin_disabled(name):
                    continue
                if self._states.get(name) == PluginState.ACTIVATED:
                    continue
                if self.plugin_auto_activate_enabled(name):
                    self.activate(name, host=self.default_host_dict())
        else:
            for name in self.list_activated():
                if not self.is_builtin(name):
                    self.deactivate(name)
        self._invalidate_cache()
        self._notify_plugins_changed()
        return True

    def set_plugin_enabled(self, name: str, enabled: bool) -> bool:
        """Turn an installed plugin on or off (persisted in the ledger).

        Disabling deactivates the runtime immediately so none of the plugin's
        tools/skills/UI keep running, and keeps it out of automatic
        activation after a restart.  Enabling persists the flag and activates
        the plugin (if needed) so its features really become available.
        Activation itself still has its own preference
        (:meth:`plugin_auto_activate_enabled` / :meth:`plugin_system_auto_activate`
        / :meth:`set_plugin_system_auto_activate`).
        """
        if self.is_builtin(name):
            logger.warning("Refusing to toggle built-in plugin '%s'", name)
            return False
        records = self._load_installed_ledger()
        rec = records.get(name)
        if rec is None:
            manifest = self._manifests.get(name)
            if manifest is None or not self._present_on_disk(manifest):
                return False
            self.record_installed(
                name,
                manifest.version,
                source=manifest.source.value,
                pkg_dir=str(getattr(manifest, "pkg_dir", "") or ""),
            )
            records = self._load_installed_ledger()
            rec = records.get(name)
            if rec is None:  # ledger write failed — nothing to persist into
                return False
        previous = rec.get("enabled", True) is not False
        rec["enabled"] = bool(enabled)
        self._save_installed_ledger(records)
        if enabled:
            if self._states.get(name) != PluginState.ACTIVATED and not self.activate(
                name, host=self.default_host_dict()
            ):
                # Activation failed (e.g. the plugin code crashed on import):
                # roll the switch back so the UI cannot claim "enabled" while
                # the plugin's features are dead.
                records = self._load_installed_ledger()
                rec = records.get(name)
                if rec is not None:
                    rec["enabled"] = previous
                    self._save_installed_ledger(records)
                self._invalidate_cache()
                self._notify_plugins_changed()
                return False
        elif self._states.get(name) == PluginState.ACTIVATED:
            self.deactivate(name)
        self._invalidate_cache()
        self._notify_plugins_changed()
        return True

    # ── Discovery ───────────────────────────────────────────────────

    # ── Lifecycle ────────────────────────────────────────────────────

    # ── Tool/Skill/Hook aggregation ───────────────────────────────

    def close_all_transports(self) -> None:
        """Close every active distributed plugin transport."""
        for name, transport in list(self._transports.items()):
            try:
                transport.deactivate()
                transport.close()
            except Exception:
                logger.warning("Failed to close transport '%s'", name, exc_info=True)
        self._transports.clear()

    def reset(self) -> None:
        """Deactivate everything and clear all registry state."""
        self.deactivate_all()
        self.close_all_transports()
        self._plugins.clear()
        self._manifests.clear()
        self._states.clear()
        self._failed.clear()
        self._undo_stack.clear()
        self._lazy.clear()
        self._lazy_registered.clear()
        self._pending.clear()
        self._transports.clear()
        self._invalidate_cache()


def get_shared_plugin_registry_raw() -> PluginRegistry:
    """Return the shared plugin registry without triggering discovery."""
    return shared_plugin_registry_raw()


def get_shared_plugin_registry() -> PluginRegistry:
    """Return the shared plugin registry, running discovery exactly once."""
    return shared_plugin_registry()


# Self-register the default constructor with the kernel service locator so
# the kernel itself never needs to import the plugins layer.
set_plugin_registry_factory(PluginRegistry)
