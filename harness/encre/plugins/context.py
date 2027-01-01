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

__doc__ = """The ``encre.*`` plugin API context.

Every registration made through a :class:`PluginContext` is a *reversible
side effect*: the method returns an ``undo`` callable, and the registry
records it on a per-plugin LIFO stack so deactivation or uninstall rolls
the plugin back exactly (Task 9.2).

Surfaces (Task 9.3):
- ``tools``      register additional tools
- ``backends``   register model backend classes
- ``loop``       intercept loop phases via the event backbone
- ``events``     subscribe/emit typed plugin events
- ``permissions``register permission policies
- ``commands``   register slash commands
- ``sub_agents`` register sub-agent definitions
- ``templates``  register prompt templates

Permission enforcement (fail-closed, Task P0.2):
Plugins whose manifest does not declare the capability required by a
surface have that surface *blocked*: registration attempts log a warning
and become no-ops instead of silently succeeding.  Only the ``mandatory``
tier (hardcoded runtime built-ins) is exempt.  Every packaged plugin,
including bundled ``system-default`` packages, must declare e.g.
``"tools:register"`` before its tools are aggregated.
"""

from collections.abc import Callable


from typing import Any


from encre.logging_config import get_logger


from ._context_api import (
    _UNDO as _UNDO,
    _noop_undo as _noop_undo,
    _ToolsApi as _ToolsApi,
    _BackendsApi as _BackendsApi,
    _LoopApi as _LoopApi,
    _EventsApi as _EventsApi,
    _PermissionsApi as _PermissionsApi,
    _CommandsApi as _CommandsApi,
    _SubAgentsApi as _SubAgentsApi,
    _TemplatesApi as _TemplatesApi,
    _ContextProvidersApi as _ContextProvidersApi,
    _UIProvidersApi as _UIProvidersApi,
    _UIContributionsApi as _UIContributionsApi,
    _GatewayAdaptersApi as _GatewayAdaptersApi,
    _MemoryStoresApi as _MemoryStoresApi,
    _WSHandlersApi as _WSHandlersApi,
    _HTTPRoutesApi as _HTTPRoutesApi,
    _LifecycleApi as _LifecycleApi,
    _BroadcastApi as _BroadcastApi,
    _ServicesApi as _ServicesApi,
    _WatchProvidersApi as _WatchProvidersApi,
)
from ._context_api import _ApiBase as _ApiBase  # noqa: F401
from ._context_api import _adapt_ws_handler as _adapt_ws_handler  # noqa: F401


logger = get_logger("encre.plugins")


SURFACE_PERMISSIONS: dict[str, str] = {
    "tools": "tools:register",
    "skills": "skills:register",
    "backends": "backends:register",
    "loop": "loop:intercept",
    "permissions": "permissions:register",
    "commands": "commands:register",
    "sub_agents": "sub_agents:register",
    "templates": "templates:register",
    # S6-S9: extension surfaces (v0.5+)
    "context_providers": "context:register",
    "connectors": "connectors:register",
    "rules": "rules:register",
    "ui_providers": "ui:register",
    "ui_contributions": "ui:register",
    "gateway_adapters": "connectors:register",
    "memory_stores": "memory:register",
    # Server integration surfaces (v0.5+)
    "ws_handlers": "ws:register",
    "http_routes": "http:register",
    "lifecycle": "lifecycle:register",
    # Server-initiated push to every connected client (v0.5+)
    "broadcast": "ws:register",
    # Capability seams: replace a core provider (compaction, compiler, ...).
    "services": "loop:intercept",
    # External-source watch providers consumed by the content-watch engine.
    "watch_providers": "watch:register",
}


_PERMISSION_EXEMPT_TIERS = frozenset({"mandatory"})

#: Surfaces whose entries in a pure declarative manifest are static data (no
#: plugin code runs): skills, commands, templates and rules.  A declarative-only
#: plugin has no code path that can call the Python registration API, so these
#: manifest-owned surfaces are not withheld behind runtime permission tokens;
#: the engine's user-managed capability deny policy still applies.
_STATIC_DECLARATIVE_SURFACES = frozenset({"skills", "commands", "templates", "rules"})


def _permission_granted(
    surface: str,
    permissions: list[str],
    *,
    allow_static: bool = False,
) -> bool:
    """Return True when *permissions* authorises *surface*.

    Two layers, both mandatory:

    1. The Rust permission engine's user-managed capability table.  A
       ``deny`` entry for the surface capability (e.g. ``tools:register``)
       blocks registration outright -- the policy lives inside the engine,
       so Python-side state cannot bypass it.  Direct native call: the
       compiled extension is a mandatory runtime component.
    2. The manifest token match below: the exact token (``tools:register``)
       or the surface wildcard (``tools:*``).  The universal wildcard ``*``
       is also honoured so a plugin can explicitly opt into full power.
    """
    from encre import native_api as _native

    required = SURFACE_PERMISSIONS.get(surface)
    if required is not None and _native.permission_capability_policy(required) == "deny":
        return False
    if required is None or allow_static:
        return True
    wildcard = f"{surface}:*"
    return "*" in permissions or required in permissions or wildcard in permissions


def surface_permitted(
    manifest: Any,
    surface: str,
    *,
    allow_static: bool = False,
) -> bool:
    """Return True when *manifest* may contribute *surface*.

    Only ``mandatory`` plugins (hardcoded runtime built-ins) are exempt.
    Every packaged plugin — bundled ``system-default`` included — must
    declare the surface's token and pass the engine's capability policy,
    so a denied or undeclared surface is never aggregated.  A pure
    declarative plugin's static manifest surfaces (skills/commands/templates/
    rules) pass *allow_static* because there is no code path to gate.
    """
    tier = str(getattr(manifest, "tier", "user") or "user")
    if tier in _PERMISSION_EXEMPT_TIERS:
        return True
    permissions = [str(item) for item in (getattr(manifest, "permissions", None) or [])]
    static_ok = allow_static and surface in _STATIC_DECLARATIVE_SURFACES
    if not _permission_granted(surface, permissions, allow_static=static_ok):
        return False
    required = SURFACE_PERMISSIONS.get(surface)
    if required is not None:
        from encre.plugins.options import option_enabled

        plugin_name = str(getattr(manifest, "name", "") or "")
        if plugin_name and not option_enabled(plugin_name, "surface", required):
            return False
    return True


class PermissionError(Exception):
    """Raised (and logged) when a plugin uses a surface it did not declare."""


class PluginContext:
    """Per-plugin API surface handed to ``on_activate(context)``.

    The context is deliberately thin: every ``register_*`` forwards to a
    *host capability object* supplied by the embedding application (the
    loop, the tool registry, ...), records the returned undo closure on
    the context's LIFO undo list, and returns the undo to the plugin.  When a
    capability is absent (harness-only embedding), registration becomes a
    no-op that logs at debug level, so plugins degrade gracefully instead
    of crashing lightweight hosts.

    ``manifest`` (optional) enables the permission gate: when supplied and
    the plugin's tier is not trusted, each surface checks the manifest's
    declared ``permissions`` first.  The gate is intentionally fail-closed
    for third-party code.
    """

    def __init__(
        self,
        plugin_name: str,
        *,
        undo_sink: Callable[[str, _UNDO], None] | None = None,
        tool_registry: Any = None,
        backend_registry: Any = None,
        loop_bus: Any = None,
        event_bus: Any = None,
        permission_registry: Any = None,
        command_registry: Any = None,
        sub_agent_registry: Any = None,
        template_registry: Any = None,
        # S6-S9: extension surface host registries (all optional)
        context_registry: Any = None,
        ui_registry: Any = None,
        contribution_registry: Any = None,
        gateway_registry: Any = None,
        memory_registry: Any = None,
        # Server integration surface host registries (v0.5+)
        ws_handler_registry: Any = None,
        http_route_registry: Any = None,
        lifecycle_registry: Any = None,
        broadcast_host: Any = None,
        service_registry: Any = None,
        watch_provider_registry: Any = None,
        llm_host: Any = None,
        memory_host: Any = None,
        manifest: Any = None,
    ) -> None:
        self.plugin_name = plugin_name
        self._undos: list[_UNDO] = []
        self._undo_sink = undo_sink
        # Permission gate: trusted tiers skip checks entirely.
        self._permissions: list[str] | None = None
        if manifest is not None:
            tier = getattr(manifest, "tier", "user")
            if tier not in _PERMISSION_EXEMPT_TIERS:
                self._permissions = list(getattr(manifest, "permissions", None) or [])
        _mk = _make_api
        self.tools = _mk(_ToolsApi, tool_registry, plugin_name, self)
        self.backends = _mk(_BackendsApi, backend_registry, plugin_name, self)
        self.loop = _mk(_LoopApi, loop_bus, plugin_name, self)
        self.events = _mk(_EventsApi, event_bus, plugin_name, self)
        self.permissions = _mk(_PermissionsApi, permission_registry, plugin_name, self)
        self.commands = _mk(_CommandsApi, command_registry, plugin_name, self)
        self.sub_agents = _mk(_SubAgentsApi, sub_agent_registry, plugin_name, self)
        self.templates = _mk(_TemplatesApi, template_registry, plugin_name, self)
        # S6-S9: extension surfaces
        self.context_providers = _mk(_ContextProvidersApi, context_registry, plugin_name, self)
        self.ui_providers = _mk(_UIProvidersApi, ui_registry, plugin_name, self)
        self.ui_contributions = _mk(_UIContributionsApi, contribution_registry, plugin_name, self)
        self.gateway_adapters = _mk(_GatewayAdaptersApi, gateway_registry, plugin_name, self)
        self.memory_stores = _mk(_MemoryStoresApi, memory_registry, plugin_name, self)
        self.watch_providers = _mk(_WatchProvidersApi, watch_provider_registry, plugin_name, self)
        # Server integration surfaces
        self.ws_handlers = _mk(_WSHandlersApi, ws_handler_registry, plugin_name, self)
        self.http_routes = _mk(_HTTPRoutesApi, http_route_registry, plugin_name, self)
        self.lifecycle = _mk(_LifecycleApi, lifecycle_registry, plugin_name, self)
        # Server-initiated push: every connected client receives the frame.
        self.broadcast = _mk(_BroadcastApi, broadcast_host, plugin_name, self)
        # Capability seams: replace core providers such as the compaction
        # engine or the context compiler for this loop.
        self.services = _mk(_ServicesApi, service_registry, plugin_name, self)
        # Ambient per-plugin services that need no host capability.
        self.logger = get_logger(f"encre.plugin.{plugin_name}")

        self._plugin_name = plugin_name
        self._data_dir: Any = None
        # Controlled resource access (network / files / system info): every
        # call is arbitrated by the Rust permission engine against the
        # manifest-declared grants.
        self.resources = _ResourceApi(plugin_name, llm_host, memory_host)
        # Per-plugin persistent state; isolated by plugin name and shared
        # with a process worker through the same on-disk file.
        self.state = _StateApi(plugin_name)

    @property
    def data_dir(self) -> Any:
        """Per-plugin host-local data directory, resolved on first use.

        Resolution is lazy so constructing or activating a context against a
        non-local store (in-memory harness, tests) never requires a filesystem;
        a plugin that actually accesses its private directory gets the store's
        host-local path or the explicit non-local-store RuntimeError.
        """
        if self._data_dir is None:
            from encre.plugins.state import plugin_data_dir

            self._data_dir = plugin_data_dir(self._plugin_name)
        return self._data_dir

    def _gate(self, surface: str) -> bool:
        """Return True when the plugin may use *surface*.

        Always True when no permission list is attached (trusted tier or a
        hand-built context without a manifest).  Otherwise the manifest
        must declare the surface token.
        """
        if self._permissions is None:
            return True
        if _permission_granted(surface, self._permissions):
            return True
        required = SURFACE_PERMISSIONS.get(surface, "<unknown>")
        logger.warning(
            "Plugin '%s' used context.%s without declaring '%s'; blocked (add it to manifest permissions)",
            self.plugin_name,
            surface,
            required,
        )
        return False

    def record_undo(self, undo: _UNDO) -> _UNDO:
        """Record *undo* on the plugin's rollback stack and return it.

        With a sink (the live registry), the undo lands on the plugin's
        stack immediately — so registrations made after ``on_activate``
        returns (async handlers, event callbacks) are still rolled back.
        """
        if undo is _noop_undo:
            return undo
        if self._undo_sink is not None:
            self._undo_sink(self.plugin_name, undo)
        else:
            self._undos.append(undo)
        return undo

    def drain_undos(self) -> list[_UNDO]:
        """Return and clear locally-buffered undos (used when no sink)."""
        undos, self._undos = self._undos, []
        return undos


def build_context(
    plugin_name: str,
    host: dict[str, Any] | None = None,
    undo_sink: Callable[[str, _UNDO], None] | None = None,
    manifest: Any = None,
) -> PluginContext:
    """Build a :class:`PluginContext` from a host capability mapping.

    ``host`` keys (all optional): ``tools``/``backends``/``loop``/
    ``events``/``permissions``/``commands``/``sub_agents``/``templates``/
    ``context_providers``/``ui_providers``/``gateway_adapters``/
    ``memory_stores``/``memory``/``ws_handlers``/``http_routes``/
    ``lifecycle``/``broadcast``/``services``.  Missing capabilities degrade to
    no-op registration.  ``memory`` is the host user-memory implementation
    backing ``context.resources.memory_read`` / ``memory_write``.
    ``undo_sink`` receives every recorded ``(plugin_name, undo)`` pair.

    ``manifest`` (optional) enables the permission gate — when supplied,
    non-trusted tiers must have declared a surface's permission token in
    the manifest before the matching context API will register anything.
    """
    host = host or {}
    return PluginContext(
        plugin_name,
        undo_sink=undo_sink,
        tool_registry=host.get("tools"),
        backend_registry=host.get("backends"),
        loop_bus=host.get("loop"),
        event_bus=host.get("events"),
        permission_registry=host.get("permissions"),
        command_registry=host.get("commands"),
        sub_agent_registry=host.get("sub_agents"),
        template_registry=host.get("templates"),
        context_registry=host.get("context_providers"),
        ui_registry=host.get("ui_providers"),
        contribution_registry=host.get("ui_contributions"),
        gateway_registry=host.get("gateway_adapters"),
        memory_registry=host.get("memory_stores"),
        ws_handler_registry=host.get("ws_handlers"),
        http_route_registry=host.get("http_routes"),
        lifecycle_registry=host.get("lifecycle"),
        broadcast_host=host.get("broadcast"),
        service_registry=host.get("services"),
        watch_provider_registry=host.get("watch_providers"),
        llm_host=host.get("llm"),
        memory_host=host.get("memory"),
        manifest=manifest,
    )


def _make_api(cls: type, host: Any, plugin_name: str, ctx: PluginContext) -> Any:
    """Instantiate an API object wired to the context's undo recorder."""
    api = cls(host, plugin_name)
    api._ctx = ctx
    return api


class _StateApi:
    """Per-plugin persistent JSON state (``encre.plugins.state``).

    The store is bound to the plugin name and cannot address another
    plugin's keys.  Values must be JSON-serialisable; the store caps total
    size so one plugin cannot grow the state tree without bound.
    """

    def __init__(self, plugin_name: str) -> None:
        from encre.plugins.state import PluginStateStore

        self._store = PluginStateStore(plugin_name)

    def get(self, key: str, default: Any = None) -> Any:
        return self._store.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._store.set(key, value)

    def delete(self, key: str) -> None:
        self._store.delete(key)

    def clear(self) -> None:
        self._store.clear()

    def keys(self) -> list[str]:
        return self._store.keys()

    def snapshot(self) -> dict[str, Any]:
        return self._store.snapshot()


class _ResourceApi:
    """Controlled network / filesystem / system-info access for one plugin.
    Every operation asks the Rust permission engine first
    (``permission_check_plugin_resource``); a missing or non-matching
    manifest grant raises :class:`PermissionError`.  Plugins should route
    all resource access through these APIs so the declarative
    ``[tool.ea.resources]`` grants are actually enforced -- raw sockets and
    direct file I/O bypass this layer and are covered by the process
    sandbox instead.
    """

    #: Hard whitelist of basic system-info keys (anything else is rejected
    #: before the grant check; extend deliberately, never dynamically).
    SYSTEM_INFO_KEYS = frozenset({"platform", "machine", "python", "os", "hostname"})

    def __init__(self, plugin_name: str, llm_host: Any = None, memory_host: Any = None) -> None:
        self._plugin = plugin_name
        self._llm_host = llm_host
        self._memory_host = memory_host

    def _check(self, kind: str, target: str) -> None:
        from encre import native_api as _native

        if _native.permission_check_plugin_resource(self._plugin, kind, target) != "allow":
            raise PermissionError(
                f"plugin '{self._plugin}' has no {kind} grant for '{target}' "
                "(declare it under [tool.ea.resources])"
            )

    def _device_allowed(self, category: str) -> None:
        """Refuse a hardware-facing resource when the app-wide permission is off."""
        from encre.device.permissions import device_denial_message, is_device_permission_allowed

        if not is_device_permission_allowed(category):
            raise PermissionError(device_denial_message(category))

    async def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        json: Any = None,
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        """Engine-gated HTTP request; returns ``{"status", "headers", "text"}``.

        Redirects are not followed automatically -- each redirect target is
        a new host and must pass the grant check on its own.
        """
        self._check("network", str(url))
        from encre.capabilities import net as _net

        resp = await _net.request(
            method.upper(),
            str(url),
            headers=headers,
            json_body=json,
            timeout=timeout,
            follow_redirects=False,
        )
        return {
            "status": resp.status,
            "headers": dict(resp.headers),
            "text": resp.text,
        }

    def read_text(self, path: str, *, encoding: str = "utf-8") -> str:
        """Engine-gated file read; the path must match a ``file_read`` glob."""
        self._check("file_read", str(path))
        from encre.capabilities import fs as _fs

        return _fs.read_text(path, encoding=encoding)

    def write_text(self, path: str, text: str, *, encoding: str = "utf-8") -> None:
        """Engine-gated file write; the path must match a ``file_write`` glob."""
        from encre.capabilities import fs as _fs

        reason = _fs.protected_plugin_write_reason(path)
        if reason:
            raise PermissionError(f"plugin '{self._plugin}' write denied: {reason}")
        self._check("file_write", str(path))
        _fs.write_text(path, text, encoding=encoding)

    def info(self, key: str) -> str:
        """Engine-gated basic system info for a whitelisted *key*."""
        if str(key) not in self.SYSTEM_INFO_KEYS:
            raise PermissionError(f"unknown system-info key '{key}'")
        self._device_allowed("system")
        self._check("system_info", str(key))
        import platform
        import sys

        from encre.capabilities import host as _host

        key = str(key)
        if key == "platform":
            return platform.platform()
        if key == "machine":
            return platform.machine()
        if key == "python":
            return platform.python_version()
        if key == "os":
            return sys.platform
        if key == "hostname":
            return _host.hostname()
        return ""

    def check(self, kind: str, target: str) -> bool:
        """Ask the engine directly whether *kind* access to *target* is granted.

        Useful for plugins that need to branch on permissions instead of
        catching :class:`PermissionError`.
        """
        from encre import native_api as _native

        return _native.permission_check_plugin_resource(self._plugin, kind, str(target)) == "allow"

    def env(self, name: str) -> str:
        """Engine-gated environment variable read.

        Secret-shaped variable names (TOKEN / SECRET / PASSWORD / ...) are
        denied inside the engine even when explicitly whitelisted.
        """
        self._check("environment", str(name))
        import os

        return os.environ.get(str(name), "")

    def spawn(
        self,
        program: str,
        *args: str,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Engine-gated subprocess execution against the program whitelist.

        Returns ``{"code", "stdout", "stderr", "timed_out"}``.  Arguments
        are passed through exec-style (no shell interpolation).
        """
        self._check("process_spawn", str(program))
        from encre.capabilities.process import run_oneshot_text

        return run_oneshot_text(
            [str(program), *[str(a) for a in args]],
            timeout=timeout,
        )

    async def listen(self, host: str, port: int, handler: Any) -> Any:
        """Engine-gated TCP listener against the ``network_listen`` grants.

        Returns the running ``asyncio.Server``; stop it with ``server.close()``.
        The plugin must declare the endpoint (``"host:port"`` / ``":port"``).
        """
        target = f"{host}:{int(port)}"
        self._check("network_listen", target)
        from encre.capabilities import net as _net

        return await _net.listen(handler, host or "127.0.0.1", int(port))

    def clipboard_read(self) -> str:
        """Engine-gated clipboard read (requires ``clipboard: read|both``)."""
        self._device_allowed("input")
        self._check("clipboard_read", "")
        import pyperclip

        return pyperclip.paste() or ""

    def clipboard_write(self, text: str) -> None:
        """Engine-gated clipboard write (requires ``clipboard: write|both``)."""
        self._device_allowed("input")
        self._check("clipboard_write", "")
        import pyperclip

        pyperclip.copy(str(text))

    def screenshot(self, monitor: int = 0) -> bytes:
        """Engine-gated screen capture (requires ``screen = true``).

        Returns PNG-encoded bytes of *monitor* (0 = all monitors, mss
        indexing applies).
        """
        self._device_allowed("display")
        self._check("screen", "")
        import io

        import mss
        from PIL import Image

        with mss.mss() as sct:
            region = sct.monitors[int(monitor)] if monitor < len(sct.monitors) else sct.monitors[0]
            shot = sct.grab(region)
        png = io.BytesIO()
        Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX").save(png, format="PNG")
        return png.getvalue()

    #: Valid sections of the host user-memory (soul files).
    MEMORY_SECTIONS = ("soul", "identity", "user")

    def _memory(self) -> Any:
        """Resolve the host user-memory implementation, lazily.

        The embedding host may inject one directly.  When it did not (the
        shared registry's default host is built before any agent exists),
        ask the kernel persona provider once; a bare harness gets ``None``.
        """
        if self._memory_host is None:
            from encre.kernel.services import create_persona

            _profile, soul = create_persona()
            self._memory_host = soul
        return self._memory_host

    def memory_read(self, section: str = "user") -> str:
        """Engine-gated host user-memory read (``memory_read = true``).

        *section* is ``"soul"`` | ``"identity"`` | ``"user"``.  The host
        user-memory implementation is injected by the embedding application
        (the product layer owns persona persistence); a bare harness host
        raises :class:`RuntimeError` instead of silently reading nothing.
        """
        section = str(section)
        if section not in self.MEMORY_SECTIONS:
            raise ValueError(f"unknown memory section '{section}'")
        self._check("memory_read", section)
        memory = self._memory()
        if memory is None:
            raise RuntimeError(
                "host user-memory is not available: the embedding application "
                "did not provide a memory implementation"
            )
        files = memory.load()
        return getattr(files, section) or ""

    def memory_write(self, section: str, content: str) -> None:
        """Engine-gated host user-memory write (``memory_write = true``)."""
        section = str(section)
        if section not in self.MEMORY_SECTIONS:
            raise ValueError(f"unknown memory section '{section}'")
        self._check("memory_write", section)
        memory = self._memory()
        if memory is None:
            raise RuntimeError(
                "host user-memory is not available: the embedding application "
                "did not provide a memory implementation"
            )
        updater = {
            "soul": memory.update_soul,
            "identity": memory.update_identity,
            "user": memory.update_user,
        }[section]
        updater(str(content))

    def session_history(self) -> list[dict[str, Any]]:
        """Engine-gated host session metadata read (``session_read = true``).

        Returns the parsed ``meta.json`` of every session directory.
        """
        self._check("session_read", "")
        from encre.storage.io import read_json
        from encre.storage.keys import storage_key
        from encre.storage.session_store import iter_session_store_roots
        from encre.kernel.services import get_store

        out: list[dict[str, Any]] = []
        store = get_store()
        for root in iter_session_store_roots():
            for entry in store.list(root):
                if not entry.is_dir:
                    continue
                key = storage_key(entry.key, "meta.json")
                loaded = read_json(key, default=None)
                if isinstance(loaded, dict):
                    out.append(loaded)
        return out

    def config_get(self, key: str) -> Any:
        """Engine-gated host configuration read (``config_read`` key glob).

        Secret-shaped keys (tokens / passwords / ...) are denied inside the
        engine even when whitelisted.  Reuses the host config store.
        """
        self._check("config_read", str(key))
        from encre.config_store import load_config

        return load_config().get(str(key))

    def config_set(self, key: str, value: Any) -> None:
        """Engine-gated host configuration write (``config_write = true``)."""
        self._check("config_write", str(key))
        from encre.config_store import load_config, save_config

        data = load_config()
        data[str(key)] = value
        save_config(data)

    def device_permission_allowed(self, category: str) -> bool:
        """Return whether a device permission category is enabled app-wide.

        Categories: ``system``, ``hardware``, ``gpu``, ``display``,
        ``network``, ``location``, ``sensors``, ``battery``, ``input``.
        Providers obtained through ``encre.pluginapi.device`` are already
        guarded; plugins with their own collectors should consult this
        before touching hardware/OS APIs.
        """
        from encre.device.permissions import is_device_permission_allowed

        return is_device_permission_allowed(str(category))

    def device_permission_snapshot(self) -> dict[str, Any]:
        """Return the effective master switch and per-category map."""
        from encre.device.permissions import device_permission_snapshot

        return device_permission_snapshot()

    # -- plugin-config (own namespace) -------------------------------------
    #: Keys under ``plugin_config/<this plugin>/…`` are the plugin's private
    #: settings.  They live in the same encrypted store the desktop settings
    #: surface writes through the ``plugin_config_get/set`` WebSocket
    #: messages, so a key entered at install time is readable here at
    #: runtime.  The namespace is implicitly granted (mirrors pkg_dir): no
    #: ``_check`` round-trip and no manifest declaration needed.
    _PLUGIN_CONFIG_NS = "plugin_config/"

    def plugin_config_get(self, key: str) -> Any:
        """Read a value from this plugin's own config namespace."""
        from encre.config_store import load_config

        full = f"{self._PLUGIN_CONFIG_NS}{self._plugin}/{str(key).lstrip('/')}"
        return load_config().get(full)

    def plugin_config_set(self, key: str, value: Any) -> None:
        """Write a value into this plugin's own config namespace."""
        from encre import config_store

        full = f"{self._PLUGIN_CONFIG_NS}{self._plugin}/{str(key).lstrip('/')}"
        config_store.set_plugin_config(full, value)

    async def llm_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int | None = None,
        system: str | None = None,
    ) -> str:
        """Engine-gated LLM call through the host backend (``llm_call = true``).

        Returns the collected assistant text (non-streaming).  The call goes
        through the loop-injected gateway, so it uses the live backend and
        honours fallback swaps.  Messages use OpenAI format.
        """
        self._check("llm_call", "")
        gateway = (
            getattr(self._llm_host, "llm_gateway", None) if self._llm_host is not None else None
        )
        if gateway is None:
            raise RuntimeError("host LLM gateway is not available (no active loop yet)")
        return await gateway(list(messages), max_tokens=max_tokens, system=system)
