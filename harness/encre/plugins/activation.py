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

__doc__ = """Activation lifecycle collaborator for :class:`PluginRegistry`.

A pure leaf: it imports nothing from :mod:`encre.plugins.registry`, so the
dependency arrow stays one-way (``registry -> activation``).  It owns the
:class:`PluginActivation` mixin -- the activation state machine: the
pending-confirmation gate, ``activate``/``deactivate`` and their locked
cores, dependency resolution, activation waves (``activate_all`` and the
async variant), activation-event emission, and the UI/resource push and
tear-down hooks that surround a plugin coming alive.

A few symbols still live in the registry module (``_HybridPlugin``, the
dependency-parser helpers) because the discovery half shares them; those
are imported lazily inside the methods that need them so this module
stays import-light and cycle-free.
"""


import asyncio
import contextlib
import importlib
import inspect
import json
import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from encre.logging_config import get_logger
from encre.plugins.context import surface_permitted
from encre.plugins.context import build_context as _build_context
from encre.plugins.guard import is_fatal, plugin_operation_timeout
from encre.plugins.transport import (
    LocalTransport,
    create_transport,
    effective_allow_local,
    is_trusted_manifest,
)
from encre.plugins.types import EncrePlugin, PluginSource, PluginState

logger = get_logger("encre.plugins")

#: Tiers that ship inside the product.  Their code is never user-supplied and
#: the product depends on it working (web search, terminal, file access,
#: memory), so the permission system must not narrow them: no resource gate, no
#: out-of-process sandbox, no approval prompt.
_UNRESTRICTED_TIERS = frozenset({"mandatory"})

#: Grant set handed to an unrestricted tier.  Every key is spelled out instead
#: of skipping the push, because the engine is fail-closed: a plugin with no
#: grants is denied every resource, which would break built-in tools.
_UNRESTRICTED_RESOURCES: dict[str, Any] = {
    "network": ["*"],
    "network_listen": ["*"],
    "file_read": ["**"],
    "file_write": ["**"],
    "process_spawn": ["*"],
    "environment": ["*"],
    "clipboard": "both",
    "screen": True,
    "memory_read": True,
    "memory_write": True,
    "session_read": True,
    "llm_call": True,
    "config_read": ["*"],
    "config_write": True,
    "system_info": True,
}


def _event_matches(event: str, activation_events: list[str]) -> bool:
    """Return ``True`` when *event* satisfies any of ``activation_events``.

    Supported patterns: ``*`` (everything), exact names, and trailing
    wildcards — both ``category:*`` (colon form) and ``prefix.*`` (dot
    form, e.g. ``onCommand:demo.*`` matching ``onCommand:demo.run``).
    """
    for pattern in activation_events:
        if pattern == "*" or pattern == event:
            return True
        if pattern.endswith("*") and event.startswith(pattern[:-1]):
            return True
    return False


def _memo_wrap(fn: Any, local_transport: LocalTransport, memo: dict[int, tuple[Any, Any]]) -> Any:
    """Memoized guard-scope wrapper for a plugin callable (stable for ``off``).

    Preserves async ``def`` identity for coroutine functions so host loop
    scheduling and event-loop-bound resources keep running on the caller's loop.
    """
    key = id(fn)
    existing = memo.get(key)
    if existing is not None and existing[0] is fn:
        return existing[1]
    if getattr(fn, "_encre_guard_local_transport", None) is local_transport:
        memo[key] = (fn, fn)
        return fn

    from encre.plugins._transport_core import _await_on_current_loop, _is_async_callable

    if _is_async_callable(fn):

        async def _wrapped(*args: Any, **kwargs: Any) -> Any:
            __encre_sandbox_boundary__ = True
            _ = __encre_sandbox_boundary__
            with local_transport._guard_scope():
                result = fn(*args, **kwargs)
                if inspect.isawaitable(result):
                    return await result
                return result
    else:

        def _wrapped(*args: Any, **kwargs: Any) -> Any:
            __encre_sandbox_boundary__ = True
            _ = __encre_sandbox_boundary__
            with local_transport._guard_scope():
                result = fn(*args, **kwargs)
                if inspect.isawaitable(result):
                    return _await_on_current_loop(result, local_transport._guard_scope)
                return result

    _wrapped.__name__ = getattr(fn, "__name__", "_wrapped")
    _wrapped.__qualname__ = getattr(fn, "__qualname__", _wrapped.__name__)
    if hasattr(_wrapped, "__dict__"):
        setattr(_wrapped, "_encre_guard_local_transport", local_transport)
    memo[key] = (fn, _wrapped)
    return _wrapped


class _GuardedMethodProxy:
    """Non-mutating proxy guarding callables on plugin tool/provider objects.

    State (target, local transport, memo) lives only in the closure of a
    per-target subclass instance; the proxy exposes no ``_target``-style
    attribute and every callable attribute is guard-scope wrapped (not just
    ``execute`` / ``provide``).
    """

    __slots__ = ()


def _make_guarded_method_proxy(
    target: Any,
    local_transport: LocalTransport,
    memo: dict[int, tuple[Any, Any]],
) -> _GuardedMethodProxy:
    """Create a closure-backed :class:`_GuardedMethodProxy` for *target*."""
    exec_fn = getattr(target, "execute", None)
    exec_wrapped = _memo_wrap(exec_fn, local_transport, memo) if callable(exec_fn) else None
    provide_fn = getattr(target, "provide", None)
    provide_wrapped = _memo_wrap(provide_fn, local_transport, memo) if callable(provide_fn) else None
    attr_cache: dict[str, Any] = {}

    def _resolve(name: str) -> Any:
        if name == "execute" and exec_wrapped is not None:
            return exec_wrapped
        if name == "provide" and provide_wrapped is not None:
            return provide_wrapped
        if name in attr_cache:
            return attr_cache[name]
        attr = getattr(target, name)
        if callable(attr):
            attr = _memo_wrap(attr, local_transport, memo)
            attr_cache[name] = attr
        return attr

    class _GuardedMethodProxyInstance(_GuardedMethodProxy):
        __slots__ = ()

        @property
        def __class__(self) -> type[Any]:
            return type(target)

        @property
        def __doc__(self) -> Any:
            return getattr(target, "__doc__", None)

        def __getattribute__(self, name: str) -> Any:
            if name == "__class__":
                return type(target)
            if name == "__doc__":
                return getattr(target, "__doc__", None)
            if name.startswith("__") and name.endswith("__"):
                return object.__getattribute__(self, name)
            return _resolve(name)

        def __repr__(self) -> str:
            return repr(target)

        def __eq__(self, other: Any) -> bool:
            return self is other

        def __hash__(self) -> int:
            return object.__hash__(self)

    proxy = _GuardedMethodProxyInstance()
    memo[id(proxy)] = (proxy, proxy)
    return proxy


def _wrap_callback_value(value: Any, local_transport: LocalTransport, memo: dict[int, tuple[Any, Any]], depth: int = 0) -> Any:
    """Wrap plugin callbacks (and tool ``execute`` / provider ``provide``) crossing into host surfaces."""
    if depth > 4 or value is None or isinstance(value, (type, str, bytes, int, float, bool)):
        return value
    if isinstance(value, dict):
        out = dict(value)
        for key in ("handler", "callback", "execute", "run", "fn", "handler_fn", "provide"):
            if key in out and callable(out[key]):
                out[key] = _memo_wrap(out[key], local_transport, memo)
        return out
    if getattr(value, "_encre_guard_local_transport", None) is local_transport:
        return value
    if callable(getattr(value, "execute", None)) or callable(getattr(value, "provide", None)):
        key = id(value)
        existing = memo.get(key)
        if existing is not None and existing[0] is value:
            return existing[1]
        proxy = _make_guarded_method_proxy(value, local_transport, memo)
        memo[key] = (value, proxy)
        return proxy
    if not callable(value):
        return value
    return _memo_wrap(value, local_transport, memo)


class _GuardedHostSurface:
    """Proxy over a host capability object that sandboxes plugin callbacks.

    Host methods run normally; callable arguments (hooks, command handlers,
    tools) are wrapped to execute inside ``local_transport._guard_scope`` when
    the host later invokes them.  Removal methods (``off``/``unregister``...)
    map original callables back to their registered wrappers.  The wrapped
    target and transport live only in the per-instance closure -- no
    ``_target``/``_lt``/``_memo`` attributes exist on the proxy.
    """

    __slots__ = ()


def _make_guarded_host_surface(
    target: Any,
    local_transport: LocalTransport,
    memo: dict[int, tuple[Any, Any]],
) -> _GuardedHostSurface:
    """Create a closure-backed :class:`_GuardedHostSurface` for *target*."""
    method_cache: dict[str, Any] = {}

    def _map_existing(value: Any) -> Any:
        if callable(value):
            entry = memo.get(id(value))
            if entry is not None and entry[0] is value:
                return entry[1]
        return value

    def _resolve(attr: str) -> Any:
        if attr in method_cache:
            return method_cache[attr]
        target_attr = getattr(target, attr)
        if not callable(target_attr):
            return target_attr
        is_removal = attr.startswith(("off", "unregister", "unsubscribe", "remove"))

        def _method(*args: Any, **kwargs: Any) -> Any:
            if is_removal:
                new_args = tuple(_map_existing(a) for a in args)
                new_kwargs = {k: _map_existing(v) for k, v in kwargs.items()}
            else:
                new_args = tuple(_wrap_callback_value(a, local_transport, memo) for a in args)
                new_kwargs = {k: _wrap_callback_value(v, local_transport, memo) for k, v in kwargs.items()}
            return target_attr(*new_args, **new_kwargs)

        _method.__name__ = attr
        method_cache[attr] = _method
        return _method

    class _GuardedHostSurfaceInstance(_GuardedHostSurface):
        __slots__ = ()

        @property
        def __class__(self) -> type[Any]:
            return type(target)

        @property
        def __doc__(self) -> Any:
            return getattr(target, "__doc__", None)

        def __getattribute__(self, name: str) -> Any:
            if name == "__class__":
                return type(target)
            if name == "__doc__":
                return getattr(target, "__doc__", None)
            if name.startswith("__") and name.endswith("__"):
                return object.__getattribute__(self, name)
            return _resolve(name)

        def __repr__(self) -> str:
            return repr(target)

        def __eq__(self, other: Any) -> bool:
            return self is other

        def __hash__(self) -> int:
            return object.__hash__(self)

    return _GuardedHostSurfaceInstance()


def _wrap_host_for_plugin(
    host: dict[str, Any] | None,
    local_transport: LocalTransport,
    memo: dict[int, tuple[Any, Any]] | None = None,
) -> dict[str, Any] | None:
    if not isinstance(host, dict):
        return host
    if memo is None:
        memo = {}
    out: dict[str, Any] = {}
    for key, value in host.items():
        if value is None:
            out[key] = None
        elif isinstance(value, type):
            out[key] = value
        elif inspect.isfunction(value) or inspect.ismethod(value):
            out[key] = _memo_wrap(value, local_transport, memo)
        else:
            out[key] = _make_guarded_host_surface(value, local_transport, memo)
    return out


def _wrap_local_plugin_methods(
    plugin: Any, local_transport: LocalTransport, memo: dict[int, tuple[Any, Any]]
) -> dict[str, tuple[bool, Any, Any]]:
    """Wrap instance ``get_tools``/``get_skills``/``get_hooks`` with guard scope."""
    saved: dict[str, tuple[bool, Any, Any]] = {}
    inst_dict = getattr(plugin, "__dict__", {})
    for attr in ("get_tools", "get_context_providers", "get_skills", "get_hooks"):
        orig = getattr(plugin, attr, None)
        if not callable(orig):
            continue
        had_own = attr in inst_dict
        own_val = inst_dict.get(attr)
        if attr in ("get_tools", "get_context_providers"):

            def _call(*a: Any, _orig: Any = orig, **kw: Any) -> Any:
                __encre_sandbox_boundary__ = True
                _ = __encre_sandbox_boundary__
                with local_transport._guard_scope():
                    items = _orig(*a, **kw)
                return [_wrap_callback_value(item, local_transport, memo) for item in (items or [])]
        elif attr == "get_hooks":

            def _call(*a: Any, _orig: Any = orig, **kw: Any) -> Any:
                __encre_sandbox_boundary__ = True
                _ = __encre_sandbox_boundary__
                with local_transport._guard_scope():
                    items = _orig(*a, **kw)
                out: list[Any] = []
                for entry in items or []:
                    if isinstance(entry, (tuple, list)) and len(entry) == 2:
                        et, handler = entry
                        out.append((et, _wrap_callback_value(handler, local_transport, memo)))
                    else:
                        out.append(entry)
                return out
        else:

            def _call(*a: Any, _orig: Any = orig, **kw: Any) -> Any:
                __encre_sandbox_boundary__ = True
                _ = __encre_sandbox_boundary__
                with local_transport._guard_scope():
                    return _orig(*a, **kw)

        _call.__name__ = attr
        try:
            setattr(plugin, attr, _call)
        except (AttributeError, TypeError) as exc:
            logger.debug("Could not wrap %s on local plugin: %s", attr, exc)
            continue
        saved[attr] = (had_own, own_val, getattr(plugin, attr))
    return saved


def _factory_module_available(manifest: Any) -> bool:
    """Pure filesystem check that a process factory module exists on disk.

    Never imports or runs ``find_spec`` on plugin packages: checks candidate
    ``.py`` / ``__init__.py`` locations under ``pkg_dir`` (and ``sys.path``
    roots) so bogus targets fail fast instead of spawning a worker.
    """
    module_file = str(getattr(manifest, "module_file", "") or "").strip()
    pkg_dir_str = str(getattr(manifest, "pkg_dir", "") or "").strip()
    factory = str(getattr(manifest, "factory", "") or "").strip()
    module_path = factory.partition(":")[0].strip()
    if module_file and pkg_dir_str:
        candidate = (Path(pkg_dir_str) / module_file).resolve()
        pkg_root = Path(pkg_dir_str).resolve()
        if (candidate == pkg_root or pkg_root in candidate.parents) and candidate.is_file():
            return True
    if module_path and all(p.isidentifier() for p in module_path.split(".")):
        rel = Path(*module_path.split("."))
        roots = [Path(pkg_dir_str)] if pkg_dir_str else []
        import sys as _sys

        for entry in _sys.path:
            if entry and isinstance(entry, str) and Path(entry) not in roots:
                roots.append(Path(entry))
        for root in roots:
            try:
                if (root / rel.with_suffix(".py")).is_file():
                    return True
                if (root / rel / "__init__.py").is_file():
                    return True
            except OSError:
                continue
    return False


def _restore_local_plugin_methods(plugin: Any, saved: dict[str, tuple[bool, Any, Any]]) -> None:
    for attr, (had_own, own_val, wrapper) in saved.items():
        try:
            if getattr(plugin, attr, None) is not wrapper:
                continue
            if had_own:
                setattr(plugin, attr, own_val)
            else:
                delattr(plugin, attr)
        except (AttributeError, TypeError) as exc:
            logger.debug("Could not restore %s on plugin: %s", attr, exc)


class PluginActivation:
    """Mixin: the plugin activation lifecycle for a registry.

    Duck-typed against the host registry (``self._plugins``, ``self._states``,
    ``self._manifests``, ``self._pending``, ``self._undo_stack``, the
    resource caches, ``self.host``, ...).
    """

    def pending_plugins(self) -> list[dict[str, Any]]:
        """Return third-party plugins awaiting user confirmation (PENDING).

        Each entry carries name/version/description/tier/source/permissions/
        transport — the payload the frontend renders in the
        activation-confirmation popup (dynamic authorisation).
        """
        out: list[dict[str, Any]] = []
        for name, manifest in self._manifests.items():
            if self._states.get(name) is not PluginState.PENDING:
                continue
            out.append(
                {
                    "name": name,
                    "version": manifest.version,
                    "description": manifest.description,
                    "author": manifest.author,
                    "co_authors": list(getattr(manifest, "co_authors", None) or []),
                    "tier": getattr(manifest, "tier", "user"),
                    "source": manifest.source.value,
                    "permissions": list(manifest.permissions),
                    "transport": getattr(manifest, "transport", "local"),
                    "state": PluginState.PENDING.value,
                }
            )
        return out

    def confirm_activation(self, name: str, host: dict[str, Any] | None = None) -> bool:
        """Activate an approved third-party plugin without importing it in host.

        Discovery registers inert PENDING shells.  By default confirmation
        keeps execution out of process: the shell is swapped for an
        out-of-process lazy shell and activated through ``ProcessTransport``
        so module import, ``create_plugin()`` and ``on_activate`` all run in
        the sandboxed worker.  Only when host policy explicitly allows local
        untrusted plugins AND the manifest declares ``allow_local`` (or
        bundled/mandatory source) does the original in-process loader run.
        """
        pending = self._pending.get(name)
        if pending is None:
            return self.activate(name, host=host)
        shell = self._plugins.get(name)
        manifest = self._manifests.get(name) or (getattr(shell, "manifest", None) if shell is not None else None)
        if manifest is None:
            self._pending.pop(name, None)
            self._failed[name] = "pending plugin has no manifest"
            self._states[name] = PluginState.FAILED
            return False
        pkg = pending.get("pkg")
        if pkg is not None:
            from encre.plugins.integrity import verify_integrity as _verify_integrity

            if not _verify_integrity(manifest, pkg.pkg_dir):
                logger.warning("Integrity check failed for '%s' at confirmation; skipping", name)
                self._failed[name] = "integrity verification failed"
                self._states[name] = PluginState.FAILED
                return False

        local_allowed = is_trusted_manifest(manifest) or effective_allow_local(manifest)
        self._pending.pop(name, None)
        if local_allowed:
            self._plugins.pop(name, None)
            self._manifests.pop(name, None)
            try:
                plugin = pending["loader"]()
            except BaseException as exc:
                if is_fatal(exc):
                    raise
                logger.error("Failed to import pending plugin '%s': %s", name, exc)
                self._failed[name] = str(exc)
                self._states[name] = PluginState.FAILED
                return False
            if not isinstance(plugin, EncrePlugin):
                logger.warning("Pending plugin '%s' did not return an EncrePlugin instance", name)
                self._failed[name] = "factory did not return an EncrePlugin"
                self._states[name] = PluginState.FAILED
                return False
            if pkg is not None:
                plugin.manifest.transport = "local"
                plugin.manifest.allow_local = True
                self._finalize_ea_plugin(plugin, pkg)
                plugin.manifest.transport = "local"
                plugin.manifest.allow_local = True
            else:
                plugin.manifest.source = plugin.manifest.source or PluginSource.INSTALLED
                plugin.manifest.transport = "local"
                plugin.manifest.allow_local = True
                if not plugin.manifest.pkg_dir and pending.get("pkg_dir"):
                    plugin.manifest.pkg_dir = str(pending["pkg_dir"])
                self.register(plugin)
            if self._plugins.get(name) is None:
                return False
            logger.info("Pending plugin '%s' confirmed; activating locally per host policy", name)
            return self.activate(name, host=host)

        from encre.plugins._discovery_common import _ProcessLazyPlugin
        from encre.plugins.sdk_guard import PluginRejected

        factory = str(getattr(manifest, "factory", "") or pending.get("factory") or "")
        if pkg is not None and not factory:
            factory = str(getattr(pkg, "factory_target", "") or "")
        if not factory and getattr(manifest, "module_file", ""):
            stem = Path(str(manifest.module_file)).stem
            factory = f"{stem}:create_plugin" if stem.isidentifier() else ":create_plugin"
        if not factory:
            self._failed[name] = "plugin declares no process factory target; refusing host import"
            self._states[name] = PluginState.FAILED
            logger.warning("Pending plugin '%s' rejected: no process factory target", name)
            return False
        manifest.factory = factory
        if not manifest.pkg_dir and pending.get("pkg_dir"):
            manifest.pkg_dir = str(pending["pkg_dir"])
        try:
            scan_files = list(pending.get("scan_files") or [])
            if scan_files:
                from encre.plugins.sdk_guard import enforce as _sdk_enforce

                for file_path in scan_files:
                    _sdk_enforce(file_path, strict=True, plugin=name)
            elif manifest.pkg_dir:
                self._enforce_sdk(manifest.pkg_dir, manifest.source, name)
        except PluginRejected as exc:
            logger.warning("Pending plugin '%s' rejected by SDK guard: %s", name, exc)
            self._failed[name] = str(exc)
            self._states[name] = PluginState.FAILED
            return False

        manifest.transport = "process"
        process_shell = _ProcessLazyPlugin(manifest)
        self._plugins[name] = process_shell
        self._manifests[name] = manifest
        self._states[name] = PluginState.DISCOVERED
        self._lazy_registered.discard(name)
        self._invalidate_cache()
        logger.info("Pending plugin '%s' confirmed by user; activating out of process", name)
        return self.activate(name, host=host)

    def deny_activation(self, name: str) -> bool:
        """Drop a pending third-party plugin without ever importing its code.

        The inert shell is removed from every registry structure; the
        plugin can re-appear (PENDING again) after a later re-discovery.
        """
        if self._pending.pop(name, None) is None:
            return False
        self._plugins.pop(name, None)
        self._manifests.pop(name, None)
        self._states.pop(name, None)
        self._failed.pop(name, None)
        self._lazy_registered.discard(name)
        self._invalidate_cache()
        logger.info("Pending plugin '%s' denied by user (code never imported)", name)
        return True

    def _push_tool_danger_levels(self, manifest: Any) -> None:
        """Push the plugin's declared per-tool danger levels into the Rust
        permission engine.

        The engine's decision pipeline consults this dynamic table for the
        unconfigured default of plugin tools.  Direct native call: the
        compiled extension is a mandatory runtime component and the policy
        table lives inside the engine, not in Python.
        """
        levels = getattr(manifest, "danger_levels", None)
        if not levels:
            return
        # A manifest may only raise danger levels; self-declared "safe" is
        # dropped so plugin code cannot bypass approval on its own word.
        filtered = {str(tool): str(level).lower() for tool, level in dict(levels).items() if str(level).lower() in ("high", "critical")}
        if not filtered:
            return
        from encre import native_api as _native

        _native.permission_set_tool_danger_levels(filtered)

    def _push_plugin_resources(self, manifest: Any) -> None:
        """Push the plugin's manifest-declared resource grants into the Rust
        permission engine and record the undo.

        Fail-closed for third-party and bundled packages: only what
        ``[tool.ea.resources]`` declares (plus the plugin's package directory
        for read and its private ``plugin_data`` directory for read/write)
        is allowed for this plugin.  The plugin's controlled ``net`` / ``fs`` / ``system`` context
        APIs consult the engine before every operation, so the grants cannot be
        bypassed via Python state.

        Built-in plugins (``tier="mandatory"``) are exempt: they ship inside
        the product, their code is never user-supplied, and the product relies
        on them working (web search, terminal, file access, memory).  Narrowing
        them would break features rather than contain risk, so they get an
        explicit unrestricted grant instead of the fail-closed default.
        """
        name = str(getattr(manifest, "name", "") or "")
        if not name:
            return
        tier = str(getattr(manifest, "tier", "") or "")
        # The engine takes a JSON string, which is exactly what
        # ``resources_payload()`` already returns; the unrestricted set is
        # serialised here into the same shape.
        if tier in _UNRESTRICTED_TIERS and is_trusted_manifest(manifest):
            payload = json.dumps(_UNRESTRICTED_RESOURCES, ensure_ascii=False)
        else:
            from encre.plugins.options import manifest_with_resource_options

            effective_manifest = manifest_with_resource_options(manifest)
            payload = effective_manifest.resources_payload()
        if not isinstance(payload, str):
            payload = json.dumps(payload, ensure_ascii=False)
        from encre import native_api as _native

        _native.permission_set_plugin_resources(name, payload)
        self._record_undo(name, lambda: self._remove_plugin_resources(name))

    def _push_plugin_ui(self, manifest: Any) -> None:
        """Push the plugin's frontend surface grants into the engine.

        Trusted tiers (bundled / mandatory, i.e. shipped with the package)
        default to allow-everything; every third-party tier defaults to
        deny-everything and must declare ``[tool.ea.ui_permissions]``.  The
        WS layer consults the engine before sending any plugin UI data, so
        ungranted surfaces never reach the renderer.
        """
        name = str(getattr(manifest, "name", "") or "")
        if not name:
            return
        source = getattr(manifest, "source", None)
        trusted = str(getattr(source, "value", source)) in ("bundled", "mandatory")
        from encre import native_api as _native

        _native.permission_set_plugin_ui(name, manifest.ui_permissions_payload(), trusted)
        self._record_undo(name, lambda: self._remove_plugin_ui(name))

    def _remove_plugin_ui(self, name: str) -> None:
        from encre import native_api as _native

        _native.permission_remove_plugin_ui(name)

    def _remove_plugin_resources(self, name: str) -> None:
        from encre import native_api as _native

        _native.permission_remove_plugin_resources(name)

    def _dependency_problem(self, manifest: Any) -> str:
        """Return a blocking reason for an unsatisfied hard dependency.

        Dependencies are now a contract, not a hint: missing/inactive
        plugins, version mismatches and malformed constraints reject
        activation.  Set ``ENCRE_PLUGIN_ALLOW_BROKEN_DEPS=1`` only for
        development recovery.
        """
        from encre.plugins.registry import _dependency_satisfied, _parse_dependency

        if os.environ.get("ENCRE_PLUGIN_ALLOW_BROKEN_DEPS", "0") == "1":
            return ""
        for raw in getattr(manifest, "dependencies", None) or []:
            parsed = _parse_dependency(raw)
            if parsed is None:
                return f"malformed dependency requirement: {raw!r}"
            dep_name, op, wanted = parsed
            dep = self._manifests.get(dep_name)
            if dep is None:
                return f"requires missing plugin '{dep_name}'"
            if self._states.get(dep_name) != PluginState.ACTIVATED:
                return f"requires plugin '{dep_name}', which is not activated"
            if op and not _dependency_satisfied(op, wanted, dep.version):
                return f"requires '{dep_name}{op}{wanted}', running {dep.version}"
        return ""

    def _active_dependents(self, name: str) -> list[str]:
        """Active plugins whose hard dependency is *name*."""
        from encre.plugins.registry import _parse_dependency

        out: list[str] = []
        for other, manifest in self._manifests.items():
            if other == name or self._states.get(other) != PluginState.ACTIVATED:
                continue
            for raw in getattr(manifest, "dependencies", None) or []:
                parsed = _parse_dependency(raw)
                if parsed and parsed[0] == name:
                    out.append(other)
                    break
        return sorted(out)

    def sync_fetch_domain_policy(self, policy: Any) -> None:
        """Push a changed fetch domain policy to every running plugin worker.

        In-process plugins share the host's ``encre.ssrf`` global policy; only
        process transports need the table shipped across the boundary.
        """
        for transport in list(getattr(self, "_transports", {}).values()):
            sync = getattr(transport, "set_fetch_domain_policy", None)
            if not callable(sync):
                continue
            try:
                sync(policy)
            except Exception as exc:  # noqa: BLE001 - never break configure
                logger.debug("fetch domain policy sync failed for transport: %s", exc)

    def activate(self, name: str, host: dict[str, Any] | None = None) -> bool:
        """Activate a registered plugin, invoking its ``on_activate`` hook.

        ``host`` optionally maps capability keys (``tools``/``backends``/
        ``loop``/``events``/``permissions``/``commands``/``sub_agents``/
        ``templates``) to the embedding application's registry objects; a
        :class:`~encre.plugins.context.PluginContext` is built from it and
        passed to ``on_activate``.  All side effects the plugin performs
        through the context are recorded as an undo stack (Task 9.2).

        Distributed plugins (``manifest.transport`` = ``process`` or
        ``remote``) are activated through a :class:`PluginTransport`:
        the plugin code runs in a subprocess or at a remote endpoint,
        and tool calls are transparently proxied.
        """
        # Serialise concurrent activations of the same plugin (see
        # ``_activation_locks``); the body runs under the per-name lock.
        with self._activation_lock(name):
            was_active = self._states.get(name) == PluginState.ACTIVATED
            activated = self._activate_locked(name, host)
        # A real state flip (not the already-activated fast path) is a plugin
        # set change; listeners resync live contributions from it.  Failures
        # notify too: "failed" is a lifecycle state the UI must see, otherwise
        # an agent-driven install that came back ``activation failed`` leaves
        # every surface showing the previous state.
        if not was_active:
            self._notify_plugins_changed()
        return activated

    def _schedule_requirement_bootstrap(self, name: str, manifest: Any) -> None:
        """Resolve declared external requirements off the activation path.

        Covers both the legacy CLI/bootstrap declarations and the package's
        own third-party dependency manifests (Python/Node/Rust).  The latter
        is what provisions already-deployed packages (including bundled ones)
        that predate the install-time dependency pass.
        """
        pkg_dir = str(getattr(manifest, "pkg_dir", "") or "")
        has_package_deps = False
        if pkg_dir:
            try:
                from encre.plugins.package_deps import scan_package_dependencies

                has_package_deps = not scan_package_dependencies(pkg_dir).is_empty()
            except Exception:
                has_package_deps = False
        if not (
            has_package_deps
            or getattr(manifest, "requires_bins", None)
            or getattr(manifest, "binaries", None)
            or getattr(manifest, "bootstrap", None)
            or getattr(manifest, "auth", None)
        ):
            return

        def _run() -> None:
            try:
                from encre.plugins.auth import materialize_stored_auth
                from encre.plugins.bootstrap import (
                    clear_bin_status_cache,
                    ensure_plugin_requirements,
                )

                report = ensure_plugin_requirements(manifest)
                dep_report = None
                if pkg_dir:
                    from encre.plugins.package_deps import install_package_dependencies

                    dep_report = install_package_dependencies(pkg_dir, name)
                auth_errors = materialize_stored_auth(manifest)
            except Exception as exc:  # noqa: BLE001 - never break activation
                logger.warning("Requirement bootstrap failed for '%s': %s", name, exc)
                return
            if auth_errors:
                with contextlib.suppress(Exception):
                    self._notify_plugins_changed()
            if report.installed or report.ran or (dep_report is not None and (dep_report.python or dep_report.node or dep_report.rust)):
                clear_bin_status_cache()
                logger.info(
                    "Plugin '%s' requirement bootstrap: installed=%s ran=%s package_deps=%s",
                    name,
                    report.installed,
                    report.ran,
                    dep_report,
                )
                with contextlib.suppress(Exception):
                    self._notify_plugins_changed()

        threading.Thread(
            target=_run,
            name=f"plugin-bootstrap-{name}",
            daemon=True,
        ).start()

    @staticmethod
    def _drive_local_result(value: Any) -> Any:
        """Resolve a local-transport sync entry that returned a coroutine on a loop thread."""
        if not inspect.isawaitable(value):
            return value
        box: dict[str, Any] = {}

        def _run() -> None:
            try:
                box["value"] = asyncio.run(value)
            except BaseException as exc:
                box["error"] = exc

        worker = threading.Thread(target=_run, name="local-lifecycle-sync", daemon=True)
        worker.start()
        worker.join()
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def _activate_locked(self, name: str, host: dict[str, Any] | None) -> bool:
        """Activation body, serialised per plugin by :meth:`activate`."""
        plugin = self._plugins.get(name)
        if plugin is None:
            self._failed[name] = f"plugin '{name}' is not registered; no discovered package carries this manifest name"
            return False
        if name in self._pending:
            # Dynamic authorisation: third-party plugins must be confirmed
            # by the user (confirm_activation) before their code runs.
            logger.warning(
                "Plugin '%s' is pending user confirmation; activation refused (use confirm_activation)",
                name,
            )
            self._failed[name] = "plugin is pending user confirmation; call plugin_install to approve it"
            return False
        if self.is_plugin_disabled(name):
            logger.warning(
                "Plugin '%s' is disabled in the installed ledger; activation refused until it is enabled",
                name,
            )
            self._failed[name] = "plugin is disabled; enable it before activating"
            return False
        if self._states.get(name) == PluginState.ACTIVATED:
            return True
        # Activation requires both the plugin to be enabled (user-facing
        # on/off switch) and not opted out of auto-activation for automatic
        # passes.  Explicit activate() calls still respect enabled, so a
        # disabled plugin never runs in the background after a restart.
        manifest = plugin.manifest
        # Hard dependency contract: no silent half-working plugins.
        dep_problem = self._dependency_problem(manifest)
        if dep_problem:
            logger.error("Plugin '%s' rejected: %s", name, dep_problem)
            self._failed[name] = dep_problem
            self._states[name] = PluginState.FAILED
            return False
        from encre.plugins.manifest import DeclarativePlugin as _DeclarativePlugin
        from encre.plugins._discovery_common import _ProcessLazyPlugin

        trusted = is_trusted_manifest(manifest)
        local_allowed = trusted or effective_allow_local(manifest)
        transport_mode = getattr(manifest, "transport", "local") or "local"
        is_declarative_only = isinstance(plugin, _DeclarativePlugin)
        if is_declarative_only:
            transport_mode = "local"
        has_code_target = (not is_declarative_only) and (
            bool(getattr(manifest, "pkg_dir", "") or getattr(manifest, "factory", "") or getattr(manifest, "module_file", ""))
            or isinstance(plugin, _ProcessLazyPlugin)
        )
        # Untrusted code with an on-disk/factory target never runs in host
        # unless host policy AND manifest both allow local execution.
        if transport_mode == "local" and not local_allowed and has_code_target:
            transport_mode = "process"
        elif transport_mode == "local" and not local_allowed and not has_code_target:
            logger.debug(
                "Plugin '%s' is declarative-only or in-memory without package code; running local callbacks under guard scope",
                name,
            )
        if transport_mode != "local":
            if transport_mode == "process" and not _factory_module_available(manifest):
                logger.warning(
                    "Plugin '%s' process factory %r not found on disk; refusing spawn",
                    name,
                    getattr(manifest, "factory", ""),
                )
                self._failed[name] = f"process factory module not found on disk: {getattr(manifest, 'factory', '')}"
                self._states[name] = PluginState.FAILED
                return False
            pkg_dir_str = getattr(manifest, "pkg_dir", "") or ""
            pkg_dir = Path(pkg_dir_str) if pkg_dir_str else Path(".")
            try:
                transport = create_transport(
                    manifest,
                    plugin=plugin,
                    pkg_dir=pkg_dir,
                    mode=transport_mode,
                )
            except BaseException as exc:
                if is_fatal(exc):
                    raise
                logger.error("Transport creation failed for '%s': %s", name, exc)
                self._failed[name] = str(exc)
                self._states[name] = PluginState.FAILED
                return False
            try:
                if not transport.activate():
                    logger.error("Transport activation failed for '%s'", name)
                    self._failed[name] = "transport activation failed"
                    self._states[name] = PluginState.FAILED
                    with contextlib.suppress(Exception):
                        transport.close()
                    return False
                self._transports[name] = transport
                # Declarative manifest entries are host-side data and remain
                # available to process plugins; code-only surfaces cannot
                # cross the boundary and are rejected inside activate().
                self._register_manifest_contributions(name, manifest, host)
                self._states[name] = PluginState.ACTIVATED
                self._lazy_registered.discard(name)
                self._invalidate_cache()
                self._push_tool_danger_levels(manifest)
                self._push_plugin_resources(manifest)
                self._push_plugin_ui(manifest)
                self._schedule_requirement_bootstrap(name, manifest)
                return True
            except BaseException as exc:
                if is_fatal(exc):
                    raise
                logger.error("Transport activation error for '%s': %s", name, exc)
                self._failed[name] = str(exc)
                self._states[name] = PluginState.FAILED
                self._transports.pop(name, None)
                with contextlib.suppress(Exception):
                    transport.close()
                return False
        local_transport = LocalTransport(plugin)
        memo: dict[int, tuple[Any, Any]] = {}
        guarded_host = _wrap_host_for_plugin(host, local_transport, memo)
        saved_methods = _wrap_local_plugin_methods(plugin, local_transport, memo)
        context = _build_context(name, guarded_host, undo_sink=self._record_undo, manifest=plugin.manifest)
        context._guard_wrap = lambda value: _wrap_callback_value(value, local_transport, memo)  # type: ignore[attr-defined]
        try:
            self._drive_local_result(local_transport.activate(context))
            self.__dict__.setdefault("_local_runtime", {})[name] = (local_transport, saved_methods, memo)
            with local_transport._guard_scope():
                self._register_manifest_contributions(name, manifest, guarded_host)
            self._states[name] = PluginState.ACTIVATED
            self._lazy_registered.discard(name)
            self._invalidate_cache()
            self._push_tool_danger_levels(manifest)
            self._push_plugin_resources(manifest)
            self._push_plugin_ui(manifest)
            self._schedule_requirement_bootstrap(name, manifest)
            return True
        except BaseException as e:
            if is_fatal(e):
                raise
            _restore_local_plugin_methods(plugin, saved_methods)
            try:
                self._drive_local_result(local_transport.deactivate())
            except Exception as close_exc:
                logger.debug("Local transport cleanup after failed activation of '%s': %s", name, close_exc)
            logger.error("Failed to activate plugin '%s': %s", name, e)
            self._failed[name] = str(e)
            self._states[name] = PluginState.FAILED
            return False

    _UI_INLINE_MAX = 512 * 1024

    def _materialize_ui_spec(self, manifest: Any, kind: str, spec: dict[str, Any], name: str) -> dict[str, Any] | None:
        """Resolve file-backed UI specs into the inline shape the wire uses.

        The CLI compiles a plugin's frontend to ``ui/plugin.js`` and a manifest
        declares it as ``{"kind": "js_module", "spec": {"path": "ui/plugin.js"}}``.
        Reading the file here keeps the renderer wire format unchanged while
        letting plugins ship compiled assets instead of embedding source in
        JSON.  Paths are confined to the plugin package directory.
        """
        base_raw = str(getattr(manifest, "pkg_dir", "") or "")
        if not base_raw:
            return spec
        base = Path(base_raw).resolve()

        def read_asset(rel: Any) -> str | None:
            if not isinstance(rel, str) or not rel.strip():
                return None
            target = (base / rel).resolve()
            if target != base and base not in target.parents:
                logger.warning("Plugin '%s' UI asset escapes its package: %s", name, rel)
                return None
            try:
                if not target.is_file() or target.stat().st_size > self._UI_INLINE_MAX:
                    logger.warning("Plugin '%s' UI asset missing or too large: %s", name, rel)
                    return None
                return target.read_text(encoding="utf-8")
            except OSError as exc:
                logger.warning("Plugin '%s' UI asset unreadable (%s): %s", name, rel, exc)
                return None

        if kind == "js_module" and not spec.get("code"):
            code = read_asset(spec.get("path"))
            if code is None:
                return None
            return {**spec, "code": code}
        if kind == "ui_override" and not spec.get("template"):
            template = read_asset(spec.get("template_path"))
            if template is None:
                return None
            return {**spec, "template": template}
        return spec

    def _register_manifest_contributions(self, name: str, manifest: Any, host: dict[str, Any] | None) -> None:
        """Register declarative ``contributes`` entries from a manifest.

        Declaration format (plugin.json, mirrored into ``[tool.ea]``):

            "contributes": {
                "ui_contributions": [
                    {"kind": "theme", "spec": {"css": ":root{--bg:#000}"}},
                    {"kind": "settings", "spec": {"page": "general", "rows": [...]}}
                ],
                "commands": [{"name": "hello", "description": "..."}],
                "templates": [{"name": "greet", "template": "Hi {name}"}]
            }

        Each entry goes through the same host surface as the Python API, so
        undo on deactivate and hot reload behave identically.  Commands and
        templates previously had no registration path at all (declared
        entries were silently dropped); they now go through the
        ``commands`` / ``templates`` host surfaces, gated by the same
        permission tokens the Python API enforces.
        """
        if not isinstance(host, dict):
            return
        contributes = getattr(manifest, "contributes", None)
        if not isinstance(contributes, dict):
            return
        trusted = getattr(manifest, "tier", "user") in ("mandatory", "system-default")
        declarative_static = bool(getattr(self._plugins.get(name), "_declarative_static", False))

        contrib_host = host.get("ui_contributions")
        entries = contributes.get("ui_contributions")
        if entries and not surface_permitted(manifest, "ui_contributions"):
            logger.warning(
                "Plugin '%s' declares ui_contributions without the 'ui:register' permission; skipped",
                name,
            )
            entries = None
        if contrib_host is not None and isinstance(entries, list):
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                kind = str(entry.get("kind", "")).strip()
                spec = entry.get("spec")
                if not kind or not isinstance(spec, dict):
                    logger.warning("Plugin '%s' shipped a malformed ui_contributions entry", name)
                    continue
                try:
                    spec = self._materialize_ui_spec(manifest, kind, spec, name)
                    if spec is None:
                        continue
                    undo = contrib_host.plugin_register_contribution(kind, spec, source=name)
                    self._record_undo(name, undo)
                except Exception as exc:
                    logger.warning("Contribution registration failed for '%s': %s", name, exc)

        # Declarative iframe providers (``contributes.ui_providers``).  The
        # provider object only crosses as data; the renderer mounts it in an
        # isolated sandbox frame.
        provider_host = host.get("ui_providers")
        provider_entries = contributes.get("ui_providers")
        if provider_entries and not surface_permitted(manifest, "ui_providers"):
            logger.warning(
                "Plugin '%s' declares ui_providers without the 'ui:register' permission; skipped",
                name,
            )
            provider_entries = None
        if provider_host is not None and isinstance(provider_entries, list):
            for entry in provider_entries:
                if not isinstance(entry, dict):
                    continue
                provider = SimpleNamespace(
                    name=str(entry.get("name", "") or ""),
                    title=str(entry.get("title", "") or entry.get("name", "") or ""),
                    description=str(entry.get("description", "") or ""),
                    entry_point=str(entry.get("entry_point", "") or ""),
                    mount_point=str(entry.get("mount_point", "panel") or "panel"),
                )
                if not provider.name or not provider.entry_point:
                    logger.warning("Plugin '%s' shipped a malformed ui_providers entry", name)
                    continue
                try:
                    undo = provider_host.plugin_register_ui_provider(provider, source=name)
                    self._record_undo(name, undo)
                except Exception as exc:
                    logger.warning("UI provider registration failed for '%s': %s", name, exc)

        cmd_host = host.get("commands")
        entries = contributes.get("commands")
        if cmd_host is not None and isinstance(entries, list):
            if not surface_permitted(manifest, "commands", allow_static=declarative_static):
                logger.warning(
                    "Plugin '%s' declares commands without the 'commands:register' permission; skipped",
                    name,
                )
            else:
                for cmd in entries:
                    if not isinstance(cmd, dict) or not str(cmd.get("name", "")).strip():
                        logger.warning("Plugin '%s' shipped a malformed command entry", name)
                        continue
                    try:
                        undo = cmd_host.plugin_register_command(dict(cmd), source=name)
                        self._record_undo(name, undo)
                    except Exception as exc:
                        logger.warning("Command registration failed for '%s': %s", name, exc)

        tpl_host = host.get("templates")
        entries = contributes.get("templates")
        if tpl_host is not None and isinstance(entries, list):
            if not surface_permitted(manifest, "templates", allow_static=declarative_static):
                logger.warning(
                    "Plugin '%s' declares templates without the 'templates:register' permission; skipped",
                    name,
                )
            else:
                for tpl in entries:
                    if not isinstance(tpl, dict) or not str(tpl.get("name", "")).strip():
                        logger.warning("Plugin '%s' shipped a malformed template entry", name)
                        continue
                    try:
                        undo = tpl_host.plugin_register_template(str(tpl["name"]), tpl.get("template", ""), source=name)
                        self._record_undo(name, undo)
                    except Exception as exc:
                        logger.warning("Template registration failed for '%s': %s", name, exc)

        # Declarative hook registrations (``contributes.hooks`` mirrored
        # onto ``provides_hooks``).  The handler reference is a
        # ``"module:func"`` string imported at activation; the resolved
        # descriptors live in ``_decl_hooks`` and are consumed by
        # ``get_all_hooks()`` when the agent wires the arbitration chain.
        transported_untrusted = not trusted and (name in self._transports or not effective_allow_local(manifest))
        entries = list(getattr(manifest, "provides_hooks", None) or [])
        if transported_untrusted and entries:
            logger.warning(
                "Plugin '%s' is not authorised for host code import; declarative hook handlers were skipped",
                name,
            )
            entries = []
        if entries:
            if not surface_permitted(manifest, "loop"):
                logger.warning(
                    "Plugin '%s' declares hooks without the 'loop:intercept' permission; skipped",
                    name,
                )
            else:
                resolved: list[dict[str, Any]] = []
                for hook in entries:
                    if not isinstance(hook, dict):
                        continue
                    handler_ref = str(hook.get("handler", "")).strip()
                    event = str(hook.get("event", "")).strip()
                    if not handler_ref or ":" not in handler_ref:
                        logger.warning("Plugin '%s' shipped a malformed hook handler ref %r", name, handler_ref)
                        continue
                    try:
                        module_name, _, attr_path = handler_ref.partition(":")
                        obj: Any = importlib.import_module(module_name)
                        for part in attr_path.split("."):
                            obj = getattr(obj, part)
                        handler = obj
                    except Exception as exc:
                        logger.warning("Hook handler import failed for '%s' (%s): %s", name, handler_ref, exc)
                        continue
                    resolved.append(
                        {
                            "event": event,
                            "handler": handler,
                            "handler_ref": handler_ref,
                            "priority": hook.get("priority", 100),
                            "timeout": hook.get("timeout", 5),
                            "source": name,
                        }
                    )
                if resolved:
                    self._decl_hooks[name] = resolved
                    self._invalidate_cache()

        # Declarative backend classes (``contributes.backends`` is a
        # ``{name: "module:Class"}`` mapping).  Resolved classes are
        # surfaced through ``get_all_backends()`` so the agent's
        # ``register_backend`` pass picks them up like method-provided ones.
        backends_map = contributes.get("backends")
        if transported_untrusted and isinstance(backends_map, dict) and backends_map:
            logger.warning(
                "Plugin '%s' is not authorised for host code import; declarative backends were skipped",
                name,
            )
            backends_map = {}
        if isinstance(backends_map, dict) and backends_map:
            if not surface_permitted(manifest, "backends"):
                logger.warning(
                    "Plugin '%s' declares backends without the 'backends:register' permission; skipped",
                    name,
                )
            else:
                resolved_backends: dict[str, type[Any]] = {}
                for backend_name, class_ref in backends_map.items():
                    class_ref_str = str(class_ref)
                    if not class_ref_str or ":" not in class_ref_str:
                        logger.warning("Plugin '%s' shipped a malformed backend class ref %r", name, class_ref_str)
                        continue
                    try:
                        module_name, _, attr_path = class_ref_str.partition(":")
                        obj: Any = importlib.import_module(module_name)
                        for part in attr_path.split("."):
                            obj = getattr(obj, part)
                        backend_cls = obj
                        if not isinstance(backend_cls, type):
                            raise TypeError("not a class")
                        resolved_backends[str(backend_name)] = backend_cls
                    except Exception as exc:
                        logger.warning("Backend class import failed for '%s' (%s): %s", name, class_ref_str, exc)
                if resolved_backends:
                    self._decl_backends[name] = resolved_backends
                    self._invalidate_cache()

    def _invalidate_cache(self) -> None:
        """Clear aggregated caches so the next call rebuilds them."""
        self._tool_cache = None
        self._core_tool_cache = None
        self._deferred_tool_cache = None
        self._resolved_tools = None
        self._skill_cache = None
        self._rule_cache = None
        self._hook_cache = None
        self._backend_cache = None
        self._context_cache = None
        self._ui_cache = None
        self._gateway_cache = None
        self._memory_cache = None
        self._tool_meta_cache = None
        self._owner_map = None

    def _record_undo(self, plugin_name: str, undo: Any) -> None:
        """Push a plugin side-effect undo onto its LIFO rollback stack."""
        self._undo_stack.setdefault(plugin_name, []).append(undo)

    def deactivate(self, name: str) -> bool:
        """Deactivate a plugin: LIFO-undo side effects, then its hook.

        Every tier deactivates the same way — the historical ``mandatory``
        un-deactivatable privilege is retired (``tier`` grants no special
        treatment anymore).
        """
        plugin = self._plugins.get(name)
        if plugin is None:
            return False
        if self._states.get(name) != PluginState.ACTIVATED:
            return True
        # Engine-side first: flip the plugin's tool ownership to inactive
        # so its tools are denied immediately (zero window), before the
        # slower LIFO undo removes them from the registries.
        try:
            from encre import native_api as _native

            _native.permission_set_plugin_tools_active(name, False)
        except Exception as exc:
            if is_fatal(exc):
                raise
            logger.warning("Engine tool-ownership flip failed for '%s'", name, exc_info=True)
        # Close transport for distributed plugins
        transport = self._transports.pop(name, None)
        if transport is not None:
            try:
                transport.deactivate()
                transport.close()
            except BaseException as exc:
                if is_fatal(exc):
                    raise
                logger.warning("Transport close failed for '%s'", name, exc_info=True)
        self.__dict__.get("_resource_guard_fallback", {}).pop(name, None)
        local_rt = self.__dict__.get("_local_runtime", {}).pop(name, None)
        if local_rt is not None:
            local_transport, saved_methods, _memo = local_rt
            try:
                self._drive_local_result(local_transport.deactivate())
            except BaseException as exc:
                if is_fatal(exc):
                    raise
                logger.warning("Local transport deactivation failed for '%s'", name, exc_info=True)
            finally:
                _restore_local_plugin_methods(plugin, saved_methods)
        try:
            for undo in reversed(self._undo_stack.pop(name, [])):
                try:
                    undo()
                except BaseException as exc:
                    if is_fatal(exc):
                        raise
                    logger.warning("Undo failed while deactivating '%s'", name, exc_info=True)
            if local_rt is None and transport is None:
                guard_transport = LocalTransport(plugin)
                with guard_transport._guard_scope():
                    plugin.on_deactivate()
            if plugin.manifest.activation_events:
                # Event-declared plugins return to the lazy pool so a later
                # event can re-activate them.  Without this they would sit
                # in limbo after a deactivate: excluded from every
                # auto-activation path AND absent from the pool the event
                # dispatcher consults — "uninstalled" but never restorable.
                self._lazy_registered.add(name)
                self._states[name] = PluginState.LAZY
            else:
                self._states[name] = PluginState.DISCOVERED
            self._invalidate_cache()
            # Hard dependencies cascade: leaving a dependent active would
            # guarantee a broken runtime, so deactivate it as well.
            for child in self._active_dependents(name):
                logger.warning(
                    "Deactivating '%s' because its dependency '%s' was deactivated",
                    child,
                    name,
                )
                try:
                    self.deactivate(child)
                except Exception as exc:
                    logger.error("Cascade deactivation of '%s' failed: %s", child, exc)
            self._notify_plugins_changed()
            return True
        except Exception as e:
            logger.error("Error deactivating plugin '%s': %s", name, e)
            # Partial rollback: the plugin must not be trusted as active or
            # cleanly deactivated — mark it FAILED so the state is visible.
            self._states[name] = PluginState.FAILED
            self._failed[name] = f"deactivation error: {e}"
            return False

    def _auto_activate_forced_off(self, name: str) -> bool:
        """True when global auto-activation is switched off (built-ins excepted)."""
        if self.is_builtin(name):
            return False
        return not self.plugin_system_auto_activate()

    def emit_activation_event(self, event: str, host: dict[str, Any] | None = None) -> list[str]:
        """Fire an activation event; lazily load+activate matching plugins.

        Matching supports ``*`` (any event), exact names, and trailing
        wildcards (``category:*`` / ``prefix.*``).  ``host`` is the
        capability mapping forwarded to :meth:`activate`.  Returns the
        names of plugins activated by this event.
        """
        from encre.plugins.manifest import DeclarativePlugin as _DeclarativePlugin
        from encre.plugins.registry import _HybridPlugin

        activated_now: list[str] = []
        # Already-instantiated dormant plugins (EA packages, hybrid plugins
        # whose declarative shell was replaced by real code, etc.): the
        # instance is registered, only activation was deferred.
        for name in list(self._lazy_registered):
            manifest = self._manifests.get(name)
            if manifest is None or not _event_matches(event, manifest.activation_events):
                continue
            if self.is_plugin_disabled(name) or self._auto_activate_forced_off(name):
                logger.debug("Skipping lazy plugin '%s' disabled or opted out of automatic activation", name)
                continue
            if name in self._lazy:
                # Directory lazy plugins live in BOTH pools (the shell is a
                # registered instance AND holds deferred code).  The
                # directory loop below must own them, otherwise the plugin
                # activates twice and every manifest contribution (theme,
                # commands, ...) is registered in duplicate.
                continue
            self._lazy_registered.discard(name)
            if self.activate(name, host=host):
                activated_now.append(name)
                logger.info("Lazy plugin '{}' activated on event '{}'", name, event)
        from encre.plugins.sdk_guard import PluginRejected

        for name, (plugin_dir, source, manifest) in list(self._lazy.items()):
            if not _event_matches(event, manifest.activation_events):
                continue
            if self.is_plugin_disabled(name) or self._auto_activate_forced_off(name):
                logger.debug("Skipping lazy plugin '%s' disabled or opted out of automatic activation", name)
                continue
            self._lazy.pop(name, None)
            self._states.pop(name, None)
            plugin_file = plugin_dir / "plugin.py"
            if not is_trusted_manifest(manifest):
                # Untrusted lazy code must NEVER be imported into the host on
                # an activation event: replace the declarative shell with an
                # out-of-process lazy shell and activate via ProcessTransport.
                self._lazy_registered.discard(name)
                self._plugins.pop(name, None)
                self._manifests.pop(name, None)
                if not plugin_file.exists():
                    declarative = _DeclarativePlugin(manifest, plugin_dir)
                    self.register(declarative)
                else:
                    from encre.plugins._discovery_common import (
                        _ProcessLazyPlugin,
                        _static_plugin_meta,
                    )

                    json_name = manifest.name
                    self._apply_static_meta(manifest, _static_plugin_meta(plugin_file))
                    manifest.name = json_name
                    manifest.source = source
                    manifest.pkg_dir = str(plugin_dir)
                    manifest.module_file = "plugin.py"
                    if not manifest.factory:
                        manifest.factory = "plugin:create_plugin"
                    manifest.transport = "process"
                    try:
                        self._enforce_sdk(str(plugin_file), source, name)
                    except PluginRejected as exc:
                        logger.warning("Lazy plugin '%s' rejected by SDK guard: %s", name, exc)
                        self._failed[name] = str(exc)
                        self._states[name] = PluginState.FAILED
                        self._invalidate_cache()
                        continue
                    process_shell = _ProcessLazyPlugin(manifest)
                    self._plugins[name] = process_shell
                    self._manifests[name] = manifest
                    self._states[name] = PluginState.DISCOVERED
                    self._invalidate_cache()
                if self.activate(name, host=host):
                    activated_now.append(name)
                    logger.info("Lazy plugin '{}' activated out of process on event '{}'", name, event)
                continue
            # Trusted bundled/mandatory code keeps host lazy import + merge.
            self._plugins.pop(name, None)
            self._manifests.pop(name, None)
            if plugin_file.exists():
                before = set(self._plugins)
                self._load_module_from_file(str(plugin_file), plugin_dir.stem, source)
                for new_name in set(self._plugins) - before:
                    merged = self._plugins[new_name]
                    self._merge_manifest(merged.manifest, manifest)
                    if isinstance(merged, _DeclarativePlugin):
                        continue
                    # Wrap the code plugin with its JSON declarations so
                    # manifest-only contributions (skills above all — they
                    # have no code-side registration path) survive the
                    # shell replacement.
                    self._plugins[new_name] = _HybridPlugin(merged, manifest, plugin_dir)
            if name not in self._plugins:
                # Code extraction failed (no create_plugin()/subclass found,
                # import error, wrong factory name — e.g. a typo like
                # ``get_plugin_class``).  Re-register the declarative shell
                # instead of letting the plugin silently evaporate: without
                # this, the shell was popped first and a code-loading
                # failure left the plugin absent from every list with no
                # FAILED state and no way to recover short of a restart.
                logger.warning(
                    "Lazy code load failed for plugin '{}'; falling back to its declarative shell",
                    name,
                )
                self.register(_DeclarativePlugin(manifest, plugin_dir))
            if self.activate(name, host=host):
                activated_now.append(name)
                logger.info("Lazy plugin '{}' activated on event '{}'", name, event)
        return activated_now

    def activate_all(self, host: dict[str, Any] | None = None) -> dict[str, bool]:
        """Activate every registered plugin; return per-name success flags."""
        if getattr(self._activation_tls, "is_wave_worker", False):
            # A plugin's on_activate re-entered activate_all from a wave
            # worker.  The owning caller already holds ``_activate_all_lock``
            # and is waiting for this worker, so blocking would deadlock until
            # the activation deadline; the batch in progress covers this work.
            logger.debug("activate_all called from an activation wave worker; already covered by the running batch")
            return {}
        dirty = False
        try:
            with self._activate_all_lock:
                self._begin_change_batch()
                try:
                    return self._activate_all_locked(host)
                finally:
                    dirty = self._end_change_batch()
        finally:
            # Emitted only after the lock is released: a listener may call
            # back into activate_all (reload_plugins), which re-acquires it.
            if dirty:
                self._notify_plugins_changed()

    def _snapshot_plugin_names(self) -> list[str]:
        """Snapshot registered plugin names even if another thread mutates the map."""
        for _ in range(16):
            try:
                return list(self._plugins)
            except RuntimeError:
                # Concurrent registration/resize during iteration; retry.
                continue
        return list(self._plugins)

    def _activate_all_locked(self, host: dict[str, Any] | None = None) -> dict[str, bool]:
        """Serialized activation body; the process-wide first import storm."""
        results: dict[str, bool] = {}
        # Default policy: every enabled plugin activates automatically at
        # startup.  Disabled plugins stay dormant (and are deactivated when
        # toggled off); explicit auto_activate=False or manifest manual /
        # event-driven declarations also remove a plugin from this pass.
        snapshot = self._snapshot_plugin_names()
        candidates = [
            name
            for name in snapshot
            if name in self._manifests
            and (self.is_builtin(name) or (self.plugin_auto_activate_enabled(name) and not self.is_plugin_disabled(name)))
        ]
        # Already-active plugins need no worker thread: report them as
        # successful immediately so repeated activate_all calls (warmup
        # backstop, manage reload) are O(1) for the steady state.
        active_results = {name: True for name in candidates if self._states.get(name) == PluginState.ACTIVATED}
        pending_candidates = [name for name in candidates if self._states.get(name) != PluginState.ACTIVATED]
        results.update(active_results)
        for wave in self._activation_waves(pending_candidates):
            results.update(self._run_activation_wave(wave, host))
        return results

    def _activation_waves(self, names: list[str]) -> list[list[str]]:
        """Group candidate plugin *names* into dependency-safe waves.

        Level-BFS over ``manifest.dependencies``: wave 0 holds every
        candidate whose dependencies are absent, already activated, or
        outside the candidate set; wave N holds candidates whose
        dependencies all sit in earlier waves.  Plugins within one wave can
        be activated in parallel.  Cycles fall back to a final wave in
        registration order (with a warning) so nothing is silently skipped.
        """
        from encre.plugins.registry import _parse_dependency

        # Drop names unregistered between the snapshot and this wave.
        names = [name for name in names if name in self._manifests]
        name_set = set(names)
        indegree: dict[str, int] = {}
        dependents: dict[str, list[str]] = {name: [] for name in names}
        for name in names:
            satisfied = 0
            manifest = self._manifests.get(name)
            for raw in getattr(manifest, "dependencies", None) or []:
                parsed = _parse_dependency(raw)
                if parsed is None:
                    continue
                dep = parsed[0]
                if dep == name or dep not in self._manifests:
                    continue  # unknown dependency names are rejected at activate()
                if self._states.get(dep) == PluginState.ACTIVATED:
                    continue  # already running: no need to wait for it
                if dep in name_set:
                    satisfied += 1
                    dependents[dep].append(name)
            indegree[name] = satisfied
        current = [name for name in names if indegree[name] == 0]
        waves: list[list[str]] = []
        placed: set[str] = set()
        while current:
            waves.append(current)
            placed.update(current)
            nxt: list[str] = []
            for name in current:
                for dependent in dependents[name]:
                    indegree[dependent] -= 1
                    if indegree[dependent] == 0:
                        nxt.append(dependent)
            current = nxt
        if len(placed) < len(names):
            cyclic = sorted(name for name in names if name not in placed)
            logger.warning(
                "Dependency cycle detected between plugins: %s; falling back to registration order for them",
                ", ".join(cyclic),
            )
            waves.append([name for name in names if name not in placed])
        return waves

    def _run_activation_wave(self, wave: list[str], host: dict[str, Any] | None) -> dict[str, bool]:
        """Activate every plugin in *wave*, each bounded by a hard deadline.

        Activation runs in daemon threads so a wave stays concurrent (subprocess
        spawns and blocking ``on_activate`` work release the GIL), while every
        plugin is capped by ``plugin_operation_timeout()``.  The cap is the
        isolation boundary: ``activate_all`` holds the process-wide activation
        lock, so one plugin that never returns used to freeze every later
        ``load_plugins`` call — and, because those calls run in the asyncio
        default executor, eventually every ``asyncio.to_thread`` in the process.
        On timeout the plugin is marked FAILED and abandoned; the rest of the
        wave proceeds.  Shared-state mutations inside :meth:`activate` are dict
        writes / list appends (GIL-atomic).
        """
        results: dict[str, bool] = {}
        if not wave:
            return results
        timeout_s = plugin_operation_timeout()
        pending: list[tuple[str, threading.Event, dict[str, Any]]] = []
        for name in wave:
            box: dict[str, Any] = {"cancelled": False}
            done = threading.Event()

            def _activate(
                plugin_name: str = name,
                result_box: dict[str, Any] = box,
                finished: threading.Event = done,
            ) -> None:
                self._activation_tls.is_wave_worker = True
                try:
                    value = bool(self.activate(plugin_name, host=host))
                    if result_box.get("cancelled"):
                        # The wave already timed out and reported FAILED; undo
                        # the late activation so it cannot flip state back.
                        self._rollback_timed_out_activation(plugin_name)
                        return
                    result_box["value"] = value
                except BaseException as exc:
                    if not result_box.get("cancelled"):
                        result_box["error"] = exc
                finally:
                    finished.set()

            threading.Thread(
                target=_activate,
                name=f"ea-activate-{name}",
                daemon=True,
            ).start()
            pending.append((name, done, box))
        deadline = time.monotonic() + timeout_s
        for name, done, box in pending:
            if not done.wait(timeout=max(0.0, deadline - time.monotonic())):
                box["cancelled"] = True
                logger.error(
                    "Activation of plugin '%s' timed out after %.0fs; marking it FAILED and continuing",
                    name,
                    timeout_s,
                )
                self._failed[name] = "activation timed out"
                self._states[name] = PluginState.FAILED
                results[name] = False
                continue
            error = box.get("error")
            if error is not None:
                logger.error("Activation of plugin '%s' crashed: %s", name, error)
                results[name] = False
                continue
            results[name] = bool(box.get("value"))
        return results

    def _rollback_timed_out_activation(self, name: str) -> None:
        """Undo a wave worker's late activation after its wave timed it out."""
        try:
            with self._activation_lock(name):
                if self._states.get(name) == PluginState.ACTIVATED:
                    self.deactivate(name)
        except Exception as exc:
            logger.warning("Rolling back timed-out activation of '%s' failed: %s", name, exc)
        self._states[name] = PluginState.FAILED
        self._failed[name] = "activation timed out"
        self._invalidate_cache()

    def deactivate_all(self) -> None:
        """Deactivate all currently active plugins with one coalesced notify."""
        dirty = False
        self._begin_change_batch()
        try:
            for name in list(self.list_activated()):
                self.deactivate(name)
        finally:
            dirty = self._end_change_batch()
        if dirty:
            self._notify_plugins_changed()

    def _forget_plugin(self, name: str, *, invalidate_discovery: bool) -> bool:
        """Drop a registration without touching any other plugin."""
        existed = self._plugins.pop(name, None) is not None
        self._manifests.pop(name, None)
        self._states.pop(name, None)
        self._failed.pop(name, None)
        self._undo_stack.pop(name, None)
        self._lazy_registered.discard(name)
        self._decl_hooks.pop(name, None)
        self._decl_backends.pop(name, None)
        if invalidate_discovery:
            # A forced reload must re-import even when the on-disk stamp did
            # not change (e.g. a code change the cheap stamp cannot see);
            # dropping the snapshot entry makes the next discovery eager.
            with contextlib.suppress(Exception):
                from encre.plugins.discovery_cache import invalidate as _invalidate_discovery

                _invalidate_discovery(name)
        self._invalidate_cache()
        return existed

    def reload_plugin(self, name: str) -> bool:
        """Tear a plugin down so a later re-discovery can pick up new code.

        Deactivates the plugin if active, then drops its registration,
        manifest and undo stack.  Intended for the hot-reload path: the
        caller re-runs ``discover_all`` afterwards, which re-registers and
        re-activates the plugin from its updated sources.
        """
        was_active = self._states.get(name) == PluginState.ACTIVATED
        if was_active:
            self.deactivate(name)
        existed = self._forget_plugin(name, invalidate_discovery=True)
        return existed or was_active

    def restart_plugins(self, host: dict[str, Any] | None = None) -> dict[str, Any]:
        """Rebuild the live plugin set from disk in one coalesced pass.

        Deactivates every active plugin, drops non-builtin registrations so
        discovery re-reads changed packages (the discovery snapshot still
        avoids re-importing byte-unchanged packages), re-discovers and
        auto-activates, then restores previously active manual plugins that
        are still enabled.  Only one change notification is emitted.
        """
        active_before = list(self.list_activated())
        restored = 0
        found = 0
        dirty = False
        self._begin_change_batch()
        try:
            self.deactivate_all()
            for name in list(self._plugins):
                if not self.is_builtin(name):
                    self._forget_plugin(name, invalidate_discovery=False)
            self._failed.clear()
            found = self.discover_all(wait=True)
            restore_host = host if host is not None else self.default_host_dict()
            for name in active_before:
                manifest = self.get_manifest(name)
                if manifest is None or self.is_plugin_disabled(name):
                    continue
                if self._states.get(name) == PluginState.ACTIVATED:
                    continue
                if self.activate(name, host=restore_host):
                    restored += 1
        finally:
            dirty = self._end_change_batch()
        if dirty:
            self._notify_plugins_changed()
        return {
            "rediscovered": found,
            "active_total": len(self.list_activated()),
            "restored_manual": restored,
            "failed": self.list_failed(),
        }
