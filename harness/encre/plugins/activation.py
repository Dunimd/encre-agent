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

"""Activation lifecycle collaborator for :class:`PluginRegistry`.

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

from __future__ import annotations

import asyncio
import contextlib
import importlib
import json
import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from encre.logging_config import get_logger
from encre.plugins.context import _permission_granted
from encre.plugins.context import build_context as _build_context
from encre.plugins.guard import is_fatal
from encre.plugins.transport import create_transport
from encre.plugins.types import EncrePlugin, PluginSource, PluginState

logger = get_logger("encre.plugins")

#: Hard ceiling for one plugin's activation.  Activation runs while the
#: process-wide ``_activate_all_lock`` is held, so an unbounded plugin would
#: freeze every later ``load_plugins`` (and the asyncio default executor with
#: it).  The value covers the worst legitimate path — plugin sandbox spawn
#: (15s) plus one worker lifecycle RPC (30s) — with headroom.
_ACTIVATION_TIMEOUT_SECONDS = 60.0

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
                    "tier": getattr(manifest, "tier", "user"),
                    "source": manifest.source.value,
                    "permissions": list(manifest.permissions),
                    "transport": getattr(manifest, "transport", "local"),
                    "state": PluginState.PENDING.value,
                }
            )
        return out

    def confirm_activation(self, name: str, host: dict[str, Any] | None = None) -> bool:
        """Import and activate a pending third-party plugin after approval.

        This is the *only* path that executes a third-party plugin's code:
        discovery registers inert shells (PENDING) and leaves the module
        unimported.  For EA packages the integrity hash is re-verified
        here, so tampering between discovery and user approval is caught.

        Returns the :meth:`activate` result (``False`` when the import or
        activation failed — the error is recorded in :attr:`_failed`).
        """
        pending = self._pending.pop(name, None)
        if pending is None:
            # Not pending (or already confirmed) — plain activation.
            return self.activate(name, host=host)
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
        pkg = pending.get("pkg")
        if pkg is not None:
            self._finalize_ea_plugin(plugin, pkg)
        else:
            plugin.manifest.source = PluginSource.INSTALLED
            self.register(plugin)
        if self._plugins.get(name) is None:
            return False
        logger.info("Pending plugin '%s' confirmed by user; activating", name)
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
        filtered = {
            str(tool): str(level).lower()
            for tool, level in dict(levels).items()
            if str(level).lower() in ("high", "critical")
        }
        if not filtered:
            return
        from encre import native as _native

        _native.permission_set_tool_danger_levels(filtered)

    def _push_plugin_resources(self, manifest: Any) -> None:
        """Push the plugin's manifest-declared resource grants into the Rust
        permission engine and record the undo.

        Fail-closed for third-party and bundled packages: only what
        ``[tool.ea.resources]`` declares (plus the plugin's own package
        directory, implicitly granted for read and write) is allowed for this
        plugin.  The plugin's controlled ``net`` / ``fs`` / ``system`` context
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
        payload = (
            json.dumps(_UNRESTRICTED_RESOURCES, ensure_ascii=False)
            if tier in _UNRESTRICTED_TIERS
            else manifest.resources_payload()
        )
        if not isinstance(payload, str):
            payload = json.dumps(payload, ensure_ascii=False)
        from encre import native as _native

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
        from encre import native as _native

        _native.permission_set_plugin_ui(name, manifest.ui_permissions_payload(), trusted)
        self._record_undo(name, lambda: self._remove_plugin_ui(name))

    def _remove_plugin_ui(self, name: str) -> None:
        from encre import native as _native

        _native.permission_remove_plugin_ui(name)

    def _remove_plugin_resources(self, name: str) -> None:
        from encre import native as _native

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

    def _activate_locked(self, name: str, host: dict[str, Any] | None) -> bool:
        """Activation body, serialised per plugin by :meth:`activate`."""
        plugin = self._plugins.get(name)
        if plugin is None:
            self._failed[name] = (
                f"plugin '{name}' is not registered; no discovered package carries "
                "this manifest name"
            )
            return False
        if name in self._pending:
            # Dynamic authorisation: third-party plugins must be confirmed
            # by the user (confirm_activation) before their code runs.
            logger.warning(
                "Plugin '%s' is pending user confirmation; activation refused (use confirm_activation)",
                name,
            )
            self._failed[name] = (
                "plugin is pending user confirmation; call plugin_install to approve it"
            )
            return False
        if self.is_plugin_disabled(name):
            # The installed.json ledger is authoritative: a disabled plugin
            # must not come alive through the manual / event-driven paths
            # either (only set_plugin_enabled flips it back).
            logger.warning("Plugin '%s' is disabled; activation refused", name)
            self._failed[name] = (
                "plugin is disabled in the installed ledger; enable it first"
            )
            return False
        if self._states.get(name) == PluginState.ACTIVATED:
            return True
        manifest = plugin.manifest
        # Hard dependency contract: no silent half-working plugins.
        dep_problem = self._dependency_problem(manifest)
        if dep_problem:
            logger.error("Plugin '%s' rejected: %s", name, dep_problem)
            self._failed[name] = dep_problem
            self._states[name] = PluginState.FAILED
            return False
        tier = str(getattr(manifest, "tier", "user") or "user")
        trusted = tier in ("mandatory", "system-default")
        transport_mode = getattr(manifest, "transport", "local")
        # Strong-isolation default: third-party plugins run out of process
        # unless they explicitly opt into in-process execution.  Trusted
        # tiers ship with the application and keep the fast local path.
        if transport_mode == "local" and not trusted:
            if getattr(manifest, "allow_local", False):
                logger.warning(
                    "Plugin '%s' opted into in-process execution (allow_local=True); "
                    "it is not isolated from the host process",
                    name,
                )
            elif getattr(manifest, "pkg_dir", "") or getattr(manifest, "factory", ""):
                transport_mode = "process"
            else:
                # Registry-only manifest without a package on disk: there is
                # no worker to spawn, so keep local and say so.  Real
                # installed plugins always carry pkg_dir.
                logger.warning(
                    "Plugin '%s' has no package directory; running in-process without isolation",
                    name,
                )
        if transport_mode != "local":
            pkg_dir_str = getattr(manifest, "pkg_dir", "") or ""
            pkg_dir = Path(pkg_dir_str) if pkg_dir_str else Path(".")
            transport = create_transport(
                manifest,
                plugin=plugin,
                pkg_dir=pkg_dir,
                mode=transport_mode,
            )
            try:
                if not transport.activate():
                    logger.error("Transport activation failed for '%s'", name)
                    self._failed[name] = "transport activation failed"
                    self._states[name] = PluginState.FAILED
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
                return True
            except BaseException as exc:
                if is_fatal(exc):
                    raise
                logger.error("Transport activation error for '%s': %s", name, exc)
                self._failed[name] = str(exc)
                self._states[name] = PluginState.FAILED
                return False
        context = _build_context(name, host, undo_sink=self._record_undo, manifest=plugin.manifest)
        try:
            plugin.on_activate(context)
            self._register_manifest_contributions(name, manifest, host)
            self._states[name] = PluginState.ACTIVATED
            self._lazy_registered.discard(name)
            self._invalidate_cache()
            self._push_tool_danger_levels(manifest)
            self._push_plugin_resources(manifest)
            self._push_plugin_ui(manifest)
            return True
        except BaseException as e:
            if is_fatal(e):
                raise
            logger.error(f"Failed to activate plugin '{name}': {e}")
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
        permissions = list(getattr(manifest, "permissions", None) or [])

        contrib_host = host.get("ui_contributions")
        entries = contributes.get("ui_contributions")
        if entries and not trusted and not _permission_granted("ui_contributions", permissions):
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
        if provider_entries and not trusted and not _permission_granted("ui_providers", permissions):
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
            if not trusted and not _permission_granted("commands", permissions):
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
            if not trusted and not _permission_granted("templates", permissions):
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
        transported_untrusted = not trusted and name in self._transports
        entries = list(getattr(manifest, "provides_hooks", None) or [])
        if transported_untrusted and entries:
            logger.warning(
                "Plugin '%s' runs out of process; declarative hooks require in-process code and were skipped",
                name,
            )
            entries = []
        if entries:
            if not trusted and not _permission_granted("loop", permissions):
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
                "Plugin '%s' runs out of process; declarative backends require in-process imports and were skipped",
                name,
            )
            backends_map = {}
        if isinstance(backends_map, dict) and backends_map:
            if not trusted and not _permission_granted("backends", permissions):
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
            from encre import native as _native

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
        try:
            for undo in reversed(self._undo_stack.pop(name, [])):
                try:
                    undo()
                except BaseException as exc:
                    if is_fatal(exc):
                        raise
                    logger.warning("Undo failed while deactivating '%s'", name, exc_info=True)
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
            logger.error(f"Error deactivating plugin '{name}': {e}")
            # Partial rollback: the plugin must not be trusted as active or
            # cleanly deactivated — mark it FAILED so the state is visible.
            self._states[name] = PluginState.FAILED
            self._failed[name] = f"deactivation error: {e}"
            return False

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
            if name in self._lazy:
                # Directory lazy plugins live in BOTH pools (the shell is a
                # registered instance AND holds deferred code).  The
                # directory loop below must own them, otherwise the plugin
                # activates twice and every manifest contribution (theme,
                # commands, ...) is registered in duplicate.
                continue
            if self.is_plugin_disabled(name):
                continue
            self._lazy_registered.discard(name)
            if self.activate(name, host=host):
                activated_now.append(name)
                logger.info("Lazy plugin '{}' activated on event '{}'", name, event)
        for name, (plugin_dir, source, manifest) in list(self._lazy.items()):
            if not _event_matches(event, manifest.activation_events):
                continue
            self._lazy.pop(name, None)
            self._states.pop(name, None)
            # Import the deferred code module, then merge its contributions.
            # Drop the declarative shell first so the real plugin instance
            # can replace it regardless of source priority.
            self._plugins.pop(name, None)
            self._manifests.pop(name, None)
            plugin_file = plugin_dir / "plugin.py"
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
        lock = getattr(self, "_activate_all_lock", None)
        if lock is None:
            lock = threading.RLock()
            self._activate_all_lock = lock
        with lock:
            return self._activate_all_locked(host)

    def _activate_all_locked(self, host: dict[str, Any] | None = None) -> dict[str, bool]:
        """Serialized activation body; the process-wide first import storm."""
        results: dict[str, bool] = {}
        # Uniform rule: an installed plugin activates at startup unless the
        # installed.json ledger marks it disabled or its manifest opts out
        # via ``activation="manual"`` (explicit manage(plugin_activate) only).
        # The historical ``mandatory`` exemption is retired — the tier grants
        # no special treatment.
        # Plugins declaring ``activation_events`` never reach this path:
        # they are held in the LAZY pool at discovery time and activate on
        # their matching event instead.
        candidates = [
            name
            for name in self._plugins
            if getattr(self._manifests.get(name), "activation", "deferred") != "manual"
            and not (self._manifests.get(name) and self._manifests[name].activation_events)
            and not self.is_plugin_disabled(name)
        ]
        for wave in self._activation_waves(candidates):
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
        name_set = set(names)
        indegree: dict[str, int] = {}
        dependents: dict[str, list[str]] = {name: [] for name in names}
        for name in names:
            satisfied = 0
            for raw in self._manifests[name].dependencies or []:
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
        plugin is capped by :data:`_ACTIVATION_TIMEOUT_SECONDS`.  The cap is the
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
        pending: list[tuple[str, threading.Event, dict[str, Any]]] = []
        for name in wave:
            box: dict[str, Any] = {}
            done = threading.Event()

            def _activate(
                plugin_name: str = name,
                result_box: dict[str, Any] = box,
                finished: threading.Event = done,
            ) -> None:
                try:
                    result_box["value"] = bool(self.activate(plugin_name, host=host))
                except BaseException as exc:
                    result_box["error"] = exc
                finally:
                    finished.set()

            threading.Thread(
                target=_activate,
                name=f"ea-activate-{name}",
                daemon=True,
            ).start()
            pending.append((name, done, box))
        deadline = time.monotonic() + _ACTIVATION_TIMEOUT_SECONDS
        for name, done, box in pending:
            if not done.wait(timeout=max(0.0, deadline - time.monotonic())):
                logger.error(
                    "Activation of plugin '%s' timed out after %.0fs; marking it FAILED "
                    "and continuing",
                    name,
                    _ACTIVATION_TIMEOUT_SECONDS,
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

    async def aactivate_all(self) -> dict[str, bool]:
        """Async variant of :meth:`activate_all` (runs in a worker thread)."""
        return await asyncio.to_thread(self.activate_all)

    def deactivate_all(self) -> None:
        """Deactivate all currently active plugins."""
        for name in list(self.list_activated()):
            self.deactivate(name)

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
        existed = self._plugins.pop(name, None) is not None
        self._manifests.pop(name, None)
        self._states.pop(name, None)
        self._failed.pop(name, None)
        self._undo_stack.pop(name, None)
        self._lazy_registered.discard(name)
        # A forced reload must re-import even when the on-disk stamp did not
        # change (e.g. a code change the cheap stamp cannot see); dropping the
        # snapshot entry makes the next discovery take the eager path.
        with contextlib.suppress(Exception):
            from encre.plugins.discovery_cache import invalidate as _invalidate_discovery

            _invalidate_discovery(name)
        self._invalidate_cache()
        return existed or was_active
