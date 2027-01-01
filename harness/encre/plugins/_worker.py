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

__doc__ = """Subprocess worker for :class:`~encre.plugins.transport.ProcessTransport`.

Implements the JSON-RPC protocol over stdio:

    Request  (stdin):  {"jsonrpc":"2.0","id":1,"method":"activate","params":{...}}
    Response (stdout): {"jsonrpc":"2.0","id":1,"result":true}

Supported methods:
    ping         — health check, returns True
    activate     — call plugin.on_activate(context_snapshot)
    deactivate   — call plugin.on_deactivate()
    get_tools    — return serialisable tool metadata list
    get_skills   — return serialisable skill metadata list
    get_hooks    — return (event_type, handler_info) pairs
    execute_tool — execute a tool by name with kwargs

The worker reads the plugin factory target from the
``ENCRE_PLUGIN_FACTORY`` environment variable (``module:attr`` format).
"""


import asyncio
import contextlib
import inspect
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)


def _log_stderr(msg: str) -> None:
    sys.stderr.write(f"[ea-worker] {msg}\n")
    sys.stderr.flush()


# Original stdout, reserved exclusively for the JSON-RPC protocol.  Set by
# :func:`_redirect_stdout` before any plugin code runs.
_PROTOCOL_OUT: Any = None


def _redirect_stdout() -> None:
    """Keep stdout reserved for the JSON-RPC protocol stream.

    Any ``print()`` or stdout logging from plugin code (or its libraries)
    would corrupt the RPC stream: the parent either fails to parse the
    polluted line or, worse, desynchronises from the real responses so
    every subsequent call fails — surfacing as an "abnormal disconnect"
    during execution.  ``sys.stdout`` is redirected to stderr and the
    original stream is kept for protocol replies only.
    """
    global _PROTOCOL_OUT
    _PROTOCOL_OUT = sys.stdout
    sys.stdout = sys.stderr


def _apply_posix_rlimits() -> None:
    """Self-apply resource limits handed over by the host (POSIX only).

    ``ENCRE_PLUGIN_MEMORY_BYTES`` caps the address space (``RLIMIT_AS``) so
    a runaway plugin fails its own allocations instead of exhausting the
    host.  The byte value is computed by the Rust sandbox policy.  Must run
    before any plugin code is imported.  Best-effort: an unsupported or
    malformed limit is logged and skipped, never fatal.
    """
    if sys.platform == "win32":
        return
    memory_bytes = os.environ.get("ENCRE_PLUGIN_MEMORY_BYTES", "")
    if not memory_bytes:
        return
    try:
        import resource

        limit = int(memory_bytes)
        if limit > 0:
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    except Exception as exc:
        _log_stderr(f"rlimit application skipped: {exc}")


def _encre_paths() -> list[str]:
    """Real directories that provide the ``encre`` namespace plus the plugin."""
    found: list[str] = []
    try:
        import encre as _encre

        for entry in getattr(_encre, "__path__", []):
            # ``__path__`` may contain finder placeholders such as
            # ``__editable__.x.finder.__path_hook__`` that are not real
            # directories; an empty root would make every ``startswith`` check
            # pass.
            text = str(entry or "")
            if text and os.path.isdir(text):
                found.append(text)
    except Exception as exc:  # noqa: BLE001 - never fail the worker over this
        logger.debug("worker initial sys.path scan skipped entry: %s", exc)
    for entry in (os.environ.get("PYTHONPATH") or "").split(os.pathsep):
        if entry and os.path.isdir(entry):
            found.append(entry)
    return found


def _static_read_roots() -> list[str]:
    """Roots a plugin worker must read to run at all (interpreter + API packages).

    Only the interpreter and the directories that provide ``encre.pluginapi``
    belong here.  Anything broader turns the audit hook into a no-op: the
    editable install puts the repository root on ``sys.path``, and keeping it
    would let every path under the checkout pass the "static root" shortcut.
    """
    import sysconfig

    here = os.path.dirname(os.path.abspath(__file__))
    import encre as _encre

    encre_pkg_dirs = [str(p) for p in getattr(_encre, "__path__", []) if str(p) and os.path.isdir(str(p))]
    interpreter: list[str] = []
    for value in (
        sys.prefix,
        sys.base_prefix,
        os.path.dirname(sys.executable),
        sysconfig.get_path("stdlib") or "",
        sysconfig.get_path("platstdlib") or "",
        here,
        # ``encre`` is a namespace package split over ``core/`` and
        # ``harness/``; both halves must stay readable for ``import
        # encre.pluginapi`` to resolve inside the worker.
        os.path.dirname(here),
        *encre_pkg_dirs,
    ):
        if value:
            interpreter.append(value)

    search: set[str] = {p for p in sys.path if p and os.path.isdir(p)}
    search.update(_encre_paths())

    # Keep only the specific roots: the editable install puts the repository
    # root and each component root on ``sys.path``, and those are ancestors of
    # the namespace package / the plugin itself.  They add no importability
    # (their descendants do) but would whitelist the whole checkout.
    def _norm(value: str) -> str:
        return os.path.normcase(os.path.abspath(value)).rstrip("\\/") + os.sep

    protected = {_norm(p) for p in _encre_paths()}
    kept = [
        p
        for p in search
        if not any(other.startswith(_norm(p)) and other != _norm(p) for other in protected)
    ]

    roots = list(dict.fromkeys([*interpreter, *sorted(kept)]))
    return sorted(r for r in roots if r and os.path.isdir(r))


#: Plugin whose grants this worker enforces.  Set from ``ENCRE_PLUGIN_NAME``
#: before any plugin code is imported, so even import-time I/O is arbitrated.
_ACTIVE_PLUGIN = ""
_AUDIT_INSTALLED = False


def _install_resource_audit() -> None:
    """Make the manifest grants binding for direct I/O, not just ``resources``.

    The engine already arbitrates every ``context.resources`` call, but a
    plugin could otherwise reach the filesystem, the network or a child
    process directly and bypass its declaration.  This hook routes those
    primitives through the same engine decision, so what the manifest
    declares is exactly what the plugin can do.
    """
    global _AUDIT_INSTALLED
    if _AUDIT_INSTALLED:
        return
    _AUDIT_INSTALLED = True

    import socket as _socket

    from encre import native_api as _native
    from encre.plugins import _worker_io_policy as _io_policy
    from encre.sandbox import guard as _guard

    static_roots = tuple(os.path.normcase(p).rstrip("\\/") + os.sep for p in _static_read_roots())

    def _allowed(kind: str, target: str) -> bool:
        try:
            return _native.permission_check_plugin_resource(_ACTIVE_PLUGIN, kind, target) == "allow"
        except Exception:  # noqa: BLE001 - fail closed on any engine problem
            return False

    def _enforce(kind: str, target: str) -> None:
        if not _allowed(kind, target):
            raise PermissionError(
                f"plugin {_ACTIVE_PLUGIN or '?'} is not granted {kind} for {target!r}"
            )

    def _check_file(path: str, write: bool) -> None:
        _io_policy.check_file(
            path,
            write,
            static_roots=static_roots,
            enforce=_enforce,
            guard=_guard,
        )

    def _is_socket(obj: Any) -> bool:
        return isinstance(obj, _socket.socket)

    def _hook_body(event: str, args: tuple) -> None:
        if _io_policy.handle_worker_event(
            event,
            args,
            check_file=_check_file,
            enforce=_enforce,
            guard=_guard,
        ):
            return
        if event in ("socket.connect", "socket.bind"):
            sock, address = args[0], args[1]
            if not _is_socket(sock) or sock.family not in (_socket.AF_INET, _socket.AF_INET6):
                return
            if not isinstance(address, tuple) or len(address) < 2:
                return
            endpoint = f"{address[0]}:{address[1]}"
            _enforce("network" if event == "socket.connect" else "network_listen", endpoint)

    def _hook(event: str, args: tuple) -> None:
        if not _io_policy.hook_enter():
            return
        try:
            _hook_body(event, args)
        finally:
            _io_policy.hook_exit()

    sys.addaudithook(_hook)


def _effective_engine_grants(grants: dict[str, Any]) -> dict[str, Any]:
    """Augment engine file grants with pkg (read) and private data dir (read/write)."""
    from encre.capabilities.fs import is_safe_plugin_write_root

    merged = dict(grants or {})
    pkg_dir = os.environ.get("ENCRE_PLUGIN_PKG_DIR", "").strip() or os.getcwd()
    plugin_name = _ACTIVE_PLUGIN or os.environ.get("ENCRE_PLUGIN_NAME", "").strip()
    data_dir = os.environ.get("ENCRE_PLUGIN_DATA_DIR", "").strip()
    if not data_dir and plugin_name:
        from encre.plugins.state import plugin_data_dir

        data_dir = str(plugin_data_dir(plugin_name))
    read_extra = [d for d in (pkg_dir, data_dir) if d]
    write_extra = [d for d in (data_dir,) if d]
    for key in ("file_read", "file_write"):
        values = [str(v) for v in (merged.get(key) or []) if str(v).strip()]
        if key == "file_write":
            values = [
                v for v in values
                if is_safe_plugin_write_root(v.split("*", 1)[0].rstrip("/\\") or v, own_data_dir=data_dir)
                or v.split("*", 1)[0].rstrip("/\\") == data_dir
            ]
        for directory in (read_extra if key == "file_read" else write_extra):
            for entry in (directory, f"{directory}/**"):
                if entry not in values:
                    values.append(entry)
        merged[key] = values
    return merged


def _bootstrap_storage() -> None:
    """Install the host handoff filesystem root before any policy is built.

    The parent process passes the local store root through a generic base
    contract variable; the worker consumes and removes it immediately so
    plugin code never inherits it.  This keeps the host control-plane write
    guard and host-local path resolution active in the worker process without
    baking any product data directory into the harness.
    """
    root = os.environ.pop("ENCRE_STORAGE_ROOT", "").strip()
    if not root:
        return
    from encre.storage.file_store import install_storage

    install_storage(root=root)


def _deploy_startup_grants() -> None:
    """Apply the grants handed over through the environment, before import.

    ``ENCRE_PLUGIN_NAME`` / ``ENCRE_PLUGIN_RESOURCES`` let the worker arbitrate
    import-time I/O too: the audit hook is installed with the grants already in
    the engine, so a plugin cannot run code before its declaration is in force.
    """
    global _ACTIVE_PLUGIN
    _bootstrap_storage()
    name = os.environ.get("ENCRE_PLUGIN_NAME", "").strip()
    if name:
        _ACTIVE_PLUGIN = name
    raw = os.environ.get("ENCRE_PLUGIN_RESOURCES", "")
    grants: dict[str, Any] = {}
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                grants = parsed
        except (TypeError, ValueError) as exc:
            _log_stderr(f"invalid ENCRE_PLUGIN_RESOURCES at startup: {exc}")
    effective = _effective_engine_grants(grants)
    if name:
        from encre import native_api as _native

        _native.permission_set_plugin_resources(
            name, json.dumps(effective, ensure_ascii=False)
        )
        _install_resource_audit()


def _guard_policy_kwargs() -> dict[str, Any]:
    """Build ``guard.use_policy`` kwargs for this worker's plugin from env/grants."""
    from types import SimpleNamespace

    from encre.plugins._transport_core import guard_policy_kwargs_for

    plugin_name = _ACTIVE_PLUGIN or os.environ.get("ENCRE_PLUGIN_NAME", "").strip()
    pkg_dir = os.environ.get("ENCRE_PLUGIN_PKG_DIR", "").strip() or os.getcwd()
    grants_raw: Any = {}
    raw = os.environ.get("ENCRE_PLUGIN_RESOURCES", "")
    if raw:
        try:
            grants_raw = json.loads(raw)
        except (TypeError, ValueError) as exc:
            _log_stderr(f"invalid ENCRE_PLUGIN_RESOURCES ignored: {exc}")
            grants_raw = {}
    if not isinstance(grants_raw, dict):
        grants_raw = {}
    state_dir = os.environ.get("ENCRE_PLUGIN_DATA_DIR", "").strip()
    if not state_dir and plugin_name:
        from encre.plugins.state import plugin_data_dir

        state_dir = str(plugin_data_dir(plugin_name))
    merged_resources = dict(grants_raw)
    write_list = list(merged_resources.get("file_write") or [])
    if state_dir and state_dir not in write_list:
        write_list.append(state_dir)
    merged_resources["file_write"] = write_list
    pseudo_manifest = SimpleNamespace(
        name=plugin_name,
        pkg_dir=pkg_dir,
        permissions=[],
        resources=merged_resources,
    )
    kwargs = guard_policy_kwargs_for(pseudo_manifest, plugin_name)
    if state_dir and state_dir not in kwargs["writable_roots"]:
        kwargs["writable_roots"] = [state_dir, *kwargs["writable_roots"]]
    return kwargs


@contextlib.contextmanager
def _plugin_guard_scope():
    from encre.sandbox import guard

    with guard.use_policy(**_guard_policy_kwargs()):
        yield


def _resolve_plugin_module(module_path: str, module_file: str, pkg_root: Path) -> Any:
    import importlib
    import importlib.util

    pkg_str = str(pkg_root)
    if pkg_str not in sys.path:
        sys.path.insert(0, pkg_str)
    elif sys.path[0] != pkg_str:
        sys.path.remove(pkg_str)
        sys.path.insert(0, pkg_str)
    if module_path and all(part.isidentifier() for part in module_path.split(".")):
        return importlib.import_module(module_path)
    if not module_file:
        raise RuntimeError(f"cannot import module {module_path!r} without module_file")
    candidate = (pkg_root / module_file).resolve()
    if candidate != pkg_root and pkg_root not in candidate.parents:
        raise RuntimeError(f"module_file escapes package directory: {module_file!r}")
    if not candidate.is_file():
        raise RuntimeError(f"plugin module file not found: {candidate}")
    if candidate.name == "__init__.py":
        pkg_name = candidate.parent.name
        if not pkg_name.isidentifier():
            pkg_name = "encre_worker_plugin_pkg"
        parent_dir = str(candidate.parent.parent)
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        spec = importlib.util.spec_from_file_location(
            pkg_name, str(candidate), submodule_search_locations=[str(candidate.parent)]
        )
    else:
        rel_parts = list(candidate.relative_to(pkg_root).parts)
        rel_parts[-1] = Path(rel_parts[-1]).stem
        if all(part.isidentifier() for part in rel_parts):
            return importlib.import_module(".".join(rel_parts))
        spec = importlib.util.spec_from_file_location("encre_worker_plugin", str(candidate))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot build module spec for {candidate}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    # Mirror CPython's import-completion marker for guard frame attribution.
    spec._initializing = False
    return module


def _instantiate_from_module(module: Any, attr: str) -> Any:
    from encre.plugins.types import EncrePlugin

    if attr:
        explicit = getattr(module, attr, None)
        if explicit is not None:
            return explicit() if callable(explicit) else explicit
        _log_stderr(f"declared factory attribute {attr!r} missing; trying plugin auto-discovery")
    factory = getattr(module, "create_plugin", None)
    if callable(factory):
        return factory()
    for name in dir(module):
        value = getattr(module, name)
        if isinstance(value, type) and issubclass(value, EncrePlugin) and value is not EncrePlugin:
            return value()
    for name in dir(module):
        value = getattr(module, name)
        if isinstance(value, EncrePlugin):
            return value
    raise RuntimeError("module defines no create_plugin(), EncrePlugin subclass, or instance")


def _load_plugin() -> Any:
    """Import and instantiate the plugin inside the worker guard scope."""
    target = os.environ.get("ENCRE_PLUGIN_FACTORY", "")
    if not target and not os.environ.get("ENCRE_PLUGIN_MODULE_FILE", ""):
        raise RuntimeError("ENCRE_PLUGIN_FACTORY env var not set")
    module_path, _, attr = target.partition(":")
    if module_path and not all(part.isidentifier() for part in module_path.split(".")):
        raise RuntimeError(f"invalid ENCRE_PLUGIN_FACTORY target: {target!r}")
    pkg_root = Path(os.environ.get("ENCRE_PLUGIN_PKG_DIR", "") or os.getcwd()).resolve()
    module_file = os.environ.get("ENCRE_PLUGIN_MODULE_FILE", "").strip()
    with _plugin_guard_scope():
        module = _resolve_plugin_module(module_path, module_file, pkg_root)
        plugin = _instantiate_from_module(module, attr)
        if getattr(plugin, "manifest", None) is not None and not getattr(plugin.manifest, "pkg_dir", ""):
            plugin.manifest.pkg_dir = str(pkg_root)
        return plugin


def _serialise_tool(tool: Any) -> dict[str, Any]:
    return {
        "name": getattr(tool, "name", ""),
        "description": getattr(tool, "description", ""),
        "input_schema": getattr(tool, "input_schema", {}),
        "category": getattr(tool, "category", "general"),
        "intents": getattr(tool, "intents", ["general"]),
    }


def _serialise_skill(skill: Any) -> dict[str, Any]:
    if isinstance(skill, dict):
        return skill
    return {
        "name": getattr(skill, "name", ""),
        "description": getattr(skill, "description", ""),
        "aliases": list(getattr(skill, "aliases", []) or []),
        "when_to_use": getattr(skill, "when_to_use", ""),
        "argument_hint": getattr(skill, "argument_hint", ""),
        "allowed_tools": getattr(skill, "allowed_tools", None),
        "model": getattr(skill, "model", None),
        "disable_model_invocation": bool(
            getattr(skill, "disable_model_invocation", False)
        ),
        "user_invocable": bool(getattr(skill, "user_invocable", True)),
        "context": str(getattr(getattr(skill, "context", ""), "value", getattr(skill, "context", ""))),
        "source": str(getattr(getattr(skill, "source", ""), "value", getattr(skill, "source", ""))),
        "file_path": getattr(skill, "file_path", None),
        "body": getattr(skill, "body", "") or getattr(skill, "data", ""),
        "hidden": bool(getattr(skill, "hidden", False)),
        "auto_activate": bool(getattr(skill, "auto_activate", False)),
        "has_prompt": callable(getattr(skill, "get_prompt_for_command", None)),
    }


def _serialise_hook(event_type: str, handler: Any) -> list[Any]:
    # Preserve a resolvable reference so the parent can build a proxy that
    # calls back into this subprocess (``execute_hook``), rather than
    # dropping the handler entirely.
    ref = f"{getattr(handler, '__module__', '')}:{getattr(handler, '__qualname__', type(handler).__name__)}"
    return [event_type, {"handler_ref": ref}]


class _WorkerContext:
    """Minimal ``on_activate`` context for subprocess plugins.

    The rich :class:`~encre.plugins.context.PluginContext` is unavailable
    across the process boundary, so this collector captures tool
    registrations and exposes them alongside the plugin's own ``get_tools``
    output.  Surfaces that cannot cross the boundary are no-op collectors
    that return an undo closure, so plugin code written against the full
    API does not crash when running sandboxed.
    """

    def __init__(self, plugin_name: str = "") -> None:
        self._tools: list[Any] = []
        # Plugin whose own ``plugin_config/<name>/…`` namespace this context
        # exposes.  Empty for legacy workers without an activation payload.
        self._plugin_name = plugin_name
        # Snapshots handed over by the host at activate time: the plugin's own
        # config namespace (``plugin_config/<name>/<field>`` flattened) and the
        # host config keys the plugin holds a ``config_read`` grant for.
        self._plugin_config: dict[str, Any] = {}
        self._config_snapshot: dict[str, Any] = {}
        # Controlled resource API (set in _build_worker_context when the
        # plugin name is known).  None for legacy workers.
        self.resources: Any = None
        # Per-plugin persistent state (same file the host uses).
        self.state: Any = None
        # Surfaces whose registrations cannot cross the process boundary.
        # Activation fails closed when a plugin actually uses one instead of
        # silently accepting a no-op registration.
        self._unsupported: list[str] = []

    def plugin_config_get(self, key: str) -> Any:
        """Read a value from this plugin's own config namespace."""
        return self._plugin_config.get(str(key).lstrip("/"))

    def plugin_config_set(self, key: str, value: Any) -> None:
        """Write a value into this plugin's own config namespace.

        The shared config store is persisted directly (the worker runs under
        the host storage root).  When the sandbox policy forbids that write,
        the value still lands in this worker's snapshot so reads stay
        consistent for the current activation instead of failing the call.
        """
        norm = str(key).lstrip("/")
        self._plugin_config[norm] = value
        if not self._plugin_name:
            return
        try:
            from encre import config_store

            config_store.set_plugin_config(
                f"plugin_config/{self._plugin_name}/{norm}", value
            )
        except PermissionError as exc:
            _log_stderr(f"plugin_config_set not persisted for {self._plugin_name}/{norm}: {exc}")

    def _check_grant(self, kind: str, target: str) -> None:
        from encre import native_api as _native

        if _native.permission_check_plugin_resource(self._plugin_name, kind, target) != "allow":
            raise PermissionError(
                f"plugin '{self._plugin_name}' has no {kind} grant for '{target}' "
                "(declare it under [tool.ea.resources])"
            )

    def config_get(self, key: str) -> Any:
        """Engine-gated host configuration read (``config_read`` key glob)."""
        self._check_grant("config_read", str(key))
        return self._config_snapshot.get(str(key))

    def config_set(self, key: str, value: Any) -> None:
        """Engine-gated host configuration write (``config_write = true``)."""
        self._check_grant("config_write", str(key))
        from encre.config_store import load_config, save_config

        data = load_config()
        data[str(key)] = value
        save_config(data)

    def _collector(self, bucket: list[Any] | None = None, unsupported: str = ""):
        target = bucket if bucket is not None else []

        class _Api:
            def register(self, *args: Any) -> Any:
                item: Any = args[0] if len(args) == 1 else (args[-1] if args else None)
                if unsupported:
                    if unsupported not in owner._unsupported:
                        owner._unsupported.append(unsupported)
                    return lambda: None
                target.append(item)

                def _undo() -> None:
                    with contextlib.suppress(ValueError):
                        target.remove(item)

                return _undo

            def __getattr__(self, _name: str) -> Any:  # pragma: no cover - passthrough
                def _noop(*_a: Any, **_kw: Any) -> Any:
                    return lambda: None

                return _noop

        owner = self
        return _Api()

    def _init_surfaces(self) -> None:
        self.tools = self._collector(self._tools)
        for surface in (
            "backends", "loop", "events", "permissions", "commands",
            "sub_agents", "templates", "context_providers", "ui_providers",
            "gateway_adapters", "memory_stores", "ws_handlers",
            "http_routes", "lifecycle",
        ):
            setattr(self, surface, self._collector(unsupported=surface))

    @property
    def collected_tools(self) -> list[Any]:
        return list(self._tools)


def _build_worker_context(
    plugin_name: str = "",
    *,
    plugin_config: dict[str, Any] | None = None,
    config: dict[str, Any] | None = None,
) -> _WorkerContext:
    ctx = _WorkerContext(plugin_name)
    ctx._plugin_config = dict(plugin_config or {})
    ctx._config_snapshot = dict(config or {})
    ctx._init_surfaces()
    if plugin_name:
        # Controlled resource access, arbitrated by THIS process's engine
        # instance (grants deployed in the activate RPC).  Reuses the exact
        # same class as the host-side PluginContext — no second
        # implementation to diverge.
        from encre.plugins.context import _ResourceApi
        from encre.plugins.state import PluginStateStore

        ctx.resources = _ResourceApi(plugin_name)
        # Same file the host would use, so state survives worker respawn and
        # is identical whether the plugin runs local or process-transported.
        state_file = os.environ.get("ENCRE_PLUGIN_STATE_PATH", "")
        ctx.state = PluginStateStore(plugin_name, path=Path(state_file) if state_file else None)
    return ctx


def _send_response(req_id: int, result: Any = None, error: dict[str, Any] | None = None) -> None:
    resp: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id}
    if error is not None:
        resp["error"] = error
    else:
        resp["result"] = result
    out = _PROTOCOL_OUT if _PROTOCOL_OUT is not None else sys.stderr
    out.write(json.dumps(resp, ensure_ascii=False, default=str) + "\n")
    out.flush()


async def _handle_method(
    plugin: Any,
    method: str,
    params: dict[str, Any],
    state: dict[str, Any],
) -> Any:
    if method == "ping":
        return True

    if method == "activate":
        global _ACTIVE_PLUGIN
        plugin_name = str(params.get("plugin", "") or "")
        if plugin_name:
            _ACTIVE_PLUGIN = plugin_name
        # Deploy the manifest resource grants into this process's own
        # permission-engine instance BEFORE the plugin can run any code, so
        # the controlled ``resources`` API arbitrates identically to a
        # local plugin.  Fail-closed: an unusable native core aborts
        # activation.
        grants = params.get("resources")
        if plugin_name:
            from encre import native_api as _native

            effective_grants = _effective_engine_grants(grants if isinstance(grants, dict) else {})
            _native.permission_set_plugin_resources(
                plugin_name, json.dumps(effective_grants, ensure_ascii=False)
            )
        _install_resource_audit()
        # Deploy the host fetch domain policy before the plugin can run any
        # code so every SSRF guard inside this worker enforces the same rules.
        from encre.ssrf import set_fetch_domain_policy

        set_fetch_domain_policy(params.get("fetch_domain_policy") or {})
        context = _build_worker_context(
            plugin_name,
            plugin_config=params.get("plugin_config") if isinstance(params.get("plugin_config"), dict) else None,
            config=params.get("config") if isinstance(params.get("config"), dict) else None,
        )
        with _plugin_guard_scope():
            cb_result = plugin.on_activate(context)
            if inspect.isawaitable(cb_result):
                await cb_result
        state["context"] = context
        state["activated"] = True
        return {"ok": True, "unsupported": list(context._unsupported)}

    if method == "set_fetch_domain_policy":
        from encre.ssrf import set_fetch_domain_policy

        set_fetch_domain_policy(params.get("policy") or {})
        return True

    if method == "deactivate":
        with _plugin_guard_scope():
            cb_result = plugin.on_deactivate()
            if inspect.isawaitable(cb_result):
                await cb_result
        state["activated"] = False
        return True

    if method == "get_tools":
        with _plugin_guard_scope():
            tools = list(plugin.get_tools())
        context = state.get("context")
        if context is not None:
            known = {getattr(t, "name", None) for t in tools}
            for tool in context.collected_tools:
                if getattr(tool, "name", None) not in known:
                    tools.append(tool)
        return [_serialise_tool(t) for t in tools]

    if method == "get_skills":
        with _plugin_guard_scope():
            skills = list(plugin.get_skills())
        return [_serialise_skill(s) for s in skills]

    if method == "get_hooks":
        with _plugin_guard_scope():
            hooks = list(plugin.get_hooks())
        return [_serialise_hook(et, h) for et, h in hooks]

    if method == "get_skill_prompt":
        name = params.get("name", "")
        args = params.get("args")
        ctx = params.get("context") or {}
        with _plugin_guard_scope():
            for skill in plugin.get_skills():
                if getattr(skill, "name", None) == name:
                    fn = getattr(skill, "get_prompt_for_command", None)
                    if not callable(fn):
                        raise RuntimeError(f"Skill '{name}' has no prompt renderer")
                    result = fn(args, ctx)
                    if inspect.isawaitable(result):
                        result = await result
                    return result
        raise RuntimeError(f"Skill '{name}' not found in subprocess plugin")

    if method == "execute_hook":
        event_type = params.get("event_type", "")
        args = params.get("args", [])
        kwargs = params.get("kwargs", {})
        with _plugin_guard_scope():
            for et, handler in plugin.get_hooks():
                if et == event_type:
                    result = handler(*args, **kwargs)
                    if inspect.isawaitable(result):
                        result = await result
                    return result
        raise RuntimeError(f"Hook '{event_type}' not found in subprocess plugin")

    if method == "execute_tool":
        name = params.get("name", "")
        args = params.get("args", {})
        with _plugin_guard_scope():
            for tool in plugin.get_tools():
                if getattr(tool, "name", None) == name:
                    result = tool.execute(**args)
                    # Tool ``execute`` callables are async; drive the coroutine
                    # to completion, otherwise the awaiting object itself gets
                    # serialised as a "<coroutine object ...>" string.
                    if inspect.isawaitable(result):
                        result = await result
                    return result
        raise RuntimeError(f"Tool '{name}' not found in subprocess plugin")

    raise RuntimeError(f"Unknown method: {method}")


async def main() -> None:
    # Sandbox first: the plugin must never run with unrestricted resources.
    _apply_posix_rlimits()
    # Redirect sys.stdout to stderr so plugin print()/logging can never
    # corrupt the JSON-RPC protocol stream (see _redirect_stdout).
    _redirect_stdout()
    # Grants and interception before the plugin is imported: what the manifest
    # declares is enforced from the very first line of plugin code.
    _deploy_startup_grants()
    try:
        plugin = _load_plugin()
    except Exception:
        _log_stderr(f"Failed to load plugin:\n{traceback.format_exc()}")
        sys.exit(1)

    state: dict[str, Any] = {"activated": False}

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req_id: Any = 0
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("request must be a JSON object")
            req_id = req.get("id", 0)
            method = req.get("method", "")
            params = req.get("params", {})
            result = await _handle_method(
                plugin, method, params if isinstance(params, dict) else {}, state
            )
            _send_response(req_id, result=result)
        except BaseException as exc:
            # BaseException, not just Exception: a plugin raising
            # SystemExit / KeyboardInterrupt / anything unusual must not
            # tear the worker down — the parent would see an abrupt
            # process disconnect mid-execution instead of a clean error
            # response.  There is no external canceller in the child, so
            # CancelledError is converted too.
            tb = traceback.format_exc()
            _log_stderr(tb)
            _send_response(req_id, error={"message": str(exc), "code": -32603})

    if state.get("activated"):
        with contextlib.suppress(Exception):
            with _plugin_guard_scope():
                plugin.on_deactivate()


if __name__ == "__main__":
    asyncio.run(main())
