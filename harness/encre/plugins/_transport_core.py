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
import asyncio
import contextlib
import inspect
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from queue import Empty, Queue
from typing import Any
from encre.logging_config import get_logger
from encre.plugins.audit import log_tool_call

logger = get_logger("encre.plugins.transport")

_LOCAL_POLICY_ENV = "ENCRE_ALLOW_LOCAL_PLUGINS"
_LOCAL_POLICY_TRUE = frozenset({"1", "true", "yes", "on"})
_LOCAL_POLICY_OVERRIDE: bool | None = None


def set_local_plugin_policy(allow_untrusted_local: bool | None = None) -> None:
    """Set host override for untrusted in-process execution (``None`` = env)."""
    global _LOCAL_POLICY_OVERRIDE
    _LOCAL_POLICY_OVERRIDE = None if allow_untrusted_local is None else bool(allow_untrusted_local)


def allow_untrusted_local_plugins() -> bool:
    """True when the host policy explicitly allows untrusted local plugins."""
    if _LOCAL_POLICY_OVERRIDE is not None:
        return _LOCAL_POLICY_OVERRIDE
    return os.environ.get(_LOCAL_POLICY_ENV, "").strip().lower() in _LOCAL_POLICY_TRUE


def is_trusted_manifest(manifest: Any) -> bool:
    """True only for product-bundled or mandatory plugins (never by self-declared tier)."""
    if manifest is None:
        return False
    source = getattr(manifest, "source", None)
    value = str(getattr(source, "value", source) or "").strip().lower()
    return value in ("bundled", "mandatory")


def effective_allow_local(manifest: Any, explicit_override: bool | None = None) -> bool:
    """True when *manifest* may execute in the host process.

    Bundled/mandatory code may run locally.  Untrusted code requires BOTH its
    own ``allow_local`` declaration (or an explicit host override) AND the
    host's local-plugin policy; ``allow_local`` in a manifest is never
    self-authorising.
    """
    if is_trusted_manifest(manifest):
        return True
    if not allow_untrusted_local_plugins():
        return False
    flag = getattr(manifest, "allow_local", False) if explicit_override is None else explicit_override
    return bool(flag)


def _write_root_from_pattern(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    prefix = text.split("*", 1)[0].rstrip("/\\")
    if not prefix:
        return ""
    candidate = Path(prefix)
    if candidate.parent == candidate:
        # Bare filesystem root or drive root: too broad to mount as a plugin root.
        return ""
    return str(candidate)


def guard_policy_kwargs_for(manifest: Any, plugin_name: str = "") -> dict[str, Any]:
    """Build ``guard.use_policy`` kwargs from manifest permissions/resources.

    ``plugin_root`` stays empty so ``writable_roots`` governs writes.  Only the
    plugin's private ``plugin_data/<safe>`` directory is implicit (package code
    directories and shared ``<data>/plugins`` are never writable); declared
    ``file_write`` roots must pass :func:`fs.is_safe_plugin_write_root`.
    """
    from encre.capabilities.fs import is_safe_plugin_write_root

    name = plugin_name or (str(getattr(manifest, "name", "") or "") if manifest is not None else "")
    if (
        manifest is not None
        and str(getattr(manifest, "tier", "") or "") == "mandatory"
        and is_trusted_manifest(manifest)
    ):
        # Mirror the Rust permission engine's unrestricted grant for built-in
        # mandatory plugins: they ship with the product, so Python guard scopes
        # must not narrow their host filesystem/network/process access.
        from encre.capabilities.fs import writable_roots

        return {
            "writable_roots": list(writable_roots()),
            "plugin_root": "",
            "network_patterns": {"*": "allow"},
            "network_default": "allow",
            "listen_hosts": ("*",),
            "allowed_commands": ("*",),
        }
    patterns: dict[str, str] = {}
    listen_hosts: tuple[str, ...] | None = None
    roots: list[str] = []
    own_data_dir = ""
    plugin_dir = str(getattr(manifest, "pkg_dir", "") or "").strip() if manifest is not None else ""
    if name:
        try:
            from encre.plugins.state import plugin_data_dir

            own_data_dir = str(plugin_data_dir(name))
        except Exception as exc:
            logger.debug("Could not resolve plugin data dir for '%s': %s", name, exc)
    commands: list[str] = []
    if manifest is not None:
        raw_resources = getattr(manifest, "resources", None)
        resources = raw_resources if isinstance(raw_resources, dict) else {}
        network_allowed = True
        if name:
            # Apply the user's live plugin switches at the Python guard layer
            # too, so LocalTransport / worker callbacks never keep a grant that
            # was disabled on the plugin detail page.
            from encre.plugins.options import filter_resource_grants, option_enabled

            resources = filter_resource_grants(name, resources)
            network_allowed = option_enabled(name, "resource", "network")
        if isinstance(resources, dict):
            hosts = resources.get("network")
            network_wildcard = False
            if isinstance(hosts, (list, tuple)):
                for host in hosts:
                    text = str(host).strip()
                    if not text:
                        continue
                    if text == "*":
                        network_wildcard = True
                        break
                    patterns[text] = "allow"
            elif hosts == "*":
                network_wildcard = True
            if network_wildcard:
                patterns = {"*": "allow"}
            listen = resources.get("network_listen")
            if isinstance(listen, (list, tuple)) and listen:
                parsed_hosts: list[str] = []
                for entry in listen:
                    item = str(entry).strip()
                    if item:
                        hpart = item.rsplit(":", 1)[0] if ":" in item else item
                        parsed_hosts.append(hpart.strip("[]") or "127.0.0.1")
                if parsed_hosts:
                    listen_hosts = tuple(dict.fromkeys(parsed_hosts))
            file_write = resources.get("file_write")
            if isinstance(file_write, (list, tuple)):
                for pattern in file_write:
                    raw_pattern = str(pattern).strip()
                    if raw_pattern in ("*", "**") or raw_pattern.startswith("**"):
                        continue
                    root = _write_root_from_pattern(raw_pattern)
                    if (
                        root
                        and is_safe_plugin_write_root(root, own_data_dir=own_data_dir)
                        and root not in roots
                    ):
                        roots.append(root)
            proc = resources.get("process_spawn")
            proc_wildcard = False
            if isinstance(proc, (list, tuple)):
                for cmd in proc:
                    text = str(cmd).strip()
                    if not text:
                        continue
                    if text == "*":
                        proc_wildcard = True
                        break
                    if "*" not in text:
                        commands.append(text)
            if proc_wildcard:
                commands = ["*"]
        perms = getattr(manifest, "permissions", None)
        if network_allowed and isinstance(perms, (list, tuple)):
            for perm in perms:
                text = str(perm).strip()
                host = text.split(":", 1)[1].strip() if text.startswith(("network:", "net:")) else ""
                if not host:
                    continue
                if host == "*":
                    patterns = {"*": "allow"}
                elif patterns.get("*") != "allow":
                    patterns[host] = "allow"
    # Local in-process pkg_dir may be listed in roots for legacy local plugins
    # outside the host install root, but is_safe_plugin_write_root never admits
    # <data>/plugins and protected_plugin_write_reason still hard-blocks all
    # host control-plane/source writes regardless of roots.  Keep roots empty
    # for bare name-only manifests so _make_policy inherits ambient roots.
    if plugin_dir and is_safe_plugin_write_root(plugin_dir, own_data_dir=own_data_dir):
        roots.append(plugin_dir)
    if own_data_dir and (plugin_dir or roots) and own_data_dir not in roots:
        roots.insert(0, own_data_dir)
    kwargs: dict[str, Any] = {
        "writable_roots": roots,
        "plugin_root": "",
        "network_patterns": patterns,
        "network_default": "allow" if patterns.get("*") == "allow" else "deny",
        "allowed_commands": tuple(commands),
    }
    if not roots:
        from encre.sandbox import guard

        active = guard.guard.policy if guard.guard.active else None
        if active is not None and active.plugin_root:
            kwargs["plugin_root"] = active.plugin_root
    if listen_hosts is not None:
        kwargs["listen_hosts"] = listen_hosts
    return kwargs


def _is_async_callable(fn: Any) -> bool:
    """True for async functions/methods, partials, or instances with async ``__call__``."""
    return inspect.iscoroutinefunction(fn) or inspect.iscoroutinefunction(getattr(fn, "__call__", None))


def _has_running_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _await_on_current_loop(coro: Any, scope_factory: Any) -> Any:
    """Await on the current loop when one runs here (returns coroutine), else ``asyncio.run``."""
    async def _finish() -> Any:
        with scope_factory():
            return await coro

    if not _has_running_loop():
        return asyncio.run(_finish())
    return _finish()

@dataclass
class ToolMetadata:
    """Serialisable description of a tool (no execute reference)."""
    name: str
    description: str
    input_schema: dict[str, Any]
    category: str = "general"
    intents: list[str] = field(default_factory=lambda: ["general"])


@dataclass
class CallResult:
    """Result of a remote tool execution."""
    ok: bool
    data: Any = None
    error: str = ""


def _skill_from_meta(meta: dict[str, Any], transport: PluginTransport) -> Any:
    """Rebuild a ``BundledSkillDefinition`` whose prompt proxy calls back over RPC."""
    from encre.skills.types import BundledSkillDefinition, SkillContext, SkillSource

    name = meta.get("name", "")

    async def _get_prompt(args: Any = None, ctx: Any = None) -> str:
        return transport.call_rpc("get_skill_prompt", {"name": name, "args": args, "context": ctx})

    def _enum(enum_cls: Any, value: Any, default: Any) -> Any:
        try:
            return enum_cls(value)
        except Exception:
            return default

    return BundledSkillDefinition(
        name=name, description=meta.get("description", ""), get_prompt_for_command=_get_prompt,
        aliases=list(meta.get("aliases") or []), when_to_use=meta.get("when_to_use", ""),
        argument_hint=meta.get("argument_hint", ""), allowed_tools=meta.get("allowed_tools"),
        model=meta.get("model"), disable_model_invocation=bool(meta.get("disable_model_invocation", False)),
        user_invocable=bool(meta.get("user_invocable", True)),
        context=_enum(SkillContext, meta.get("context"), SkillContext.INLINE),
        source=_enum(SkillSource, meta.get("source"), SkillSource.BUNDLED),
        file_path=meta.get("file_path") or "", body=meta.get("body", ""),
        hidden=bool(meta.get("hidden", False)), auto_activate=bool(meta.get("auto_activate", False)),
    )


def _hook_from_meta(event_type: str, meta: dict[str, Any], transport: PluginTransport) -> Any:
    """Build a proxy callable for a hook handler living in a plugin process."""
    handler_ref = meta.get("handler_ref", "")

    def _handler(*args: Any, **kwargs: Any) -> Any:
        return transport.call_rpc("execute_hook", {"event_type": event_type, "args": list(args), "kwargs": kwargs})

    _handler.__name__ = f"plugin_hook_{event_type}"
    _handler.__qualname__ = handler_ref or _handler.__name__
    return _handler


class PluginTransport:
    """Abstract transport for plugin execution.

    Concrete subclasses implement the lifecycle methods.  ``a*`` methods are
    the async entry points; base defaults offload sync RPC to a worker thread.
    """

    transport_name: str = "abstract"

    def activate(self, context_snapshot: dict[str, Any] | None = None) -> bool:
        raise NotImplementedError

    def deactivate(self) -> None:
        raise NotImplementedError

    def get_tool_metas(self) -> list[ToolMetadata]:
        raise NotImplementedError

    def get_skill_metas(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_hook_metas(self) -> list[tuple[str, dict[str, Any]]]:
        raise NotImplementedError

    def call_rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        """Invoke a method on the plugin (used by skill/hook proxies)."""
        raise NotImplementedError

    def execute_tool(self, name: str, args: dict[str, Any]) -> CallResult:
        raise NotImplementedError

    async def aactivate(self, context_snapshot: Any = None) -> Any:
        return await asyncio.to_thread(self.activate, context_snapshot)

    async def adeactivate(self) -> Any:
        return await asyncio.to_thread(self.deactivate)

    async def aexecute_tool(self, name: str, args: dict[str, Any]) -> CallResult:
        return await asyncio.to_thread(self.execute_tool, name, args)

    def health_check(self) -> bool:
        return True

    def close(self) -> None:
        pass


class LocalTransport(PluginTransport):
    """In-process transport — the plugin runs in the host process.

    Plugin callbacks run inside a context-local ``sandbox.guard.use_policy``
    scope computed from the plugin manifest's permissions/network grants and
    package directory so they never inherit host net/exec permissions or
    write outside the plugin's mounted roots.

    Sync entry points (``activate``/``deactivate``/``execute_tool``) execute
    ``asyncio.run`` on the current thread and return real results when no loop
    is running.  On an already-running loop thread they return a coroutine to
    ``await`` on that same loop (never a side thread).  Prefer ``aactivate`` /
    ``adeactivate`` / ``aexecute_tool`` in async code.
    """

    transport_name = "local"

    def __init__(self, plugin: Any) -> None:
        self._plugin = plugin
        self._activated = False

    def _guard_policy_kwargs(self) -> dict[str, Any]:
        """Build ``guard.use_policy`` arguments from this plugin's manifest."""
        manifest = getattr(self._plugin, "manifest", None)
        plugin_name = str(getattr(manifest, "name", "") or "") if manifest is not None else ""
        return guard_policy_kwargs_for(manifest, plugin_name)

    @contextlib.contextmanager
    def _guard_scope(self):
        from encre.sandbox import guard

        with guard.use_policy(**self._guard_policy_kwargs()):
            yield

    async def aactivate(self, context_snapshot: Any = None) -> bool:
        """Run ``on_activate`` on the current loop and thread inside guard scope."""
        __encre_sandbox_boundary__ = True
        _ = __encre_sandbox_boundary__
        callback = getattr(self._plugin, "on_activate", None)
        if callable(callback):
            with self._guard_scope():
                raw = callback(context_snapshot)
                if inspect.isawaitable(raw):
                    await raw
        self._activated = True
        return True

    def activate(self, context_snapshot: Any = None) -> Any:
        """Sync entry: ``bool`` without a running loop, else coroutine for ``await``."""
        if _has_running_loop():
            return self.aactivate(context_snapshot)
        return asyncio.run(self.aactivate(context_snapshot))

    async def adeactivate(self) -> None:
        """Run ``on_deactivate`` on the current loop and thread inside guard scope."""
        __encre_sandbox_boundary__ = True
        _ = __encre_sandbox_boundary__
        try:
            if self._activated:
                callback = getattr(self._plugin, "on_deactivate", None)
                if callable(callback):
                    with self._guard_scope():
                        raw = callback()
                        if inspect.isawaitable(raw):
                            await raw
        finally:
            self._activated = False

    def deactivate(self) -> Any:
        """Sync entry: ``None`` without a running loop, else coroutine for ``await``."""
        if _has_running_loop():
            return self.adeactivate()
        return asyncio.run(self.adeactivate())

    def get_tool_metas(self) -> list[ToolMetadata]:
        if not self._activated:
            return []
        with self._guard_scope():
            tools = self._plugin.get_tools()
            return [
                ToolMetadata(
                    name=getattr(t, "name", ""),
                    description=getattr(t, "description", ""),
                    input_schema=getattr(t, "input_schema", {}),
                    category=getattr(t, "category", "general"),
                    intents=getattr(t, "intents", ["general"]),
                )
                for t in tools
            ]

    def get_skill_metas(self) -> list[dict[str, Any]]:
        if not self._activated:
            return []
        with self._guard_scope():
            return [
                {"name": getattr(s, "name", ""), "data": s}
                for s in self._plugin.get_skills()
            ]

    def get_hook_metas(self) -> list[tuple[str, dict[str, Any]]]:
        if not self._activated:
            return []
        from encre.sandbox.guard import wrap_scoped_callback

        with self._guard_scope():
            out: list[tuple[str, dict[str, Any]]] = []
            for item in self._plugin.get_hooks():
                if isinstance(item, (tuple, list)) and len(item) == 2:
                    event_type, payload = item
                else:
                    continue
                meta = dict(payload) if isinstance(payload, dict) else {"handler": payload}
                raw_handler = meta.get("handler")
                meta["handler"] = wrap_scoped_callback(raw_handler, self._guard_scope)
                out.append((event_type, meta))
            return out

    def _find_tool(self, name: str) -> Any:
        for tool in self._plugin.get_tools():
            if getattr(tool, "name", None) == name:
                return tool
        return None

    def _finish_tool_call(
        self, name: str, args: dict[str, Any], t0: float, ok: bool,
        result_data: Any = None, error_text: str = "",
    ) -> CallResult:
        duration_ms = (time.monotonic() - t0) * 1000
        plugin_label = getattr(getattr(self._plugin, "manifest", None), "name", "local")
        if ok:
            log_tool_call(plugin_label, name, "local", ok=True, duration_ms=duration_ms, args=args)
            return CallResult(ok=True, data=result_data)
        log_tool_call(plugin_label, name, "local", ok=False, error=error_text, duration_ms=duration_ms, args=args)
        return CallResult(ok=False, error=error_text)

    def _call_sync_tool(self, tool: Any, args: dict[str, Any]) -> Any:
        """Run a synchronous local tool off the event loop inside guard scope."""
        with self._guard_scope():
            raw = tool.execute(**args)
            if inspect.isawaitable(raw):
                async def _drain(value: Any) -> Any:
                    return await value
                return asyncio.run(_drain(raw))
            return raw

    async def aexecute_tool(self, name: str, args: dict[str, Any]) -> CallResult:
        """Execute a tool on the current loop, run guard-scoped.

        Async tools are awaited directly so task cancellation propagates into
        their own cleanup.  Synchronous tools run in a worker thread so a slow
        plugin cannot freeze the host event loop or make Stop unresponsive.
        """
        __encre_sandbox_boundary__ = True
        _ = __encre_sandbox_boundary__
        t0 = time.monotonic()
        ok = False
        result_data: Any = None
        error_text = ""
        tool = None
        with self._guard_scope():
            tool = self._find_tool(name)
        if tool is None:
            error_text = f"Tool '{name}' not found"
        else:
            try:
                if _is_async_callable(getattr(tool, "execute", None)):
                    with self._guard_scope():
                        raw = tool.execute(**args)
                        result_data = await raw if inspect.isawaitable(raw) else raw
                else:
                    result_data = await asyncio.to_thread(self._call_sync_tool, tool, args)
                ok = True
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                error_text = str(exc)
        return self._finish_tool_call(name, args, t0, ok, result_data, error_text)

    def execute_tool(self, name: str, args: dict[str, Any]) -> Any:
        """Sync entry: ``CallResult`` without a running loop, else coroutine for ``await``."""
        if _has_running_loop():
            return self.aexecute_tool(name, args)
        return asyncio.run(self.aexecute_tool(name, args))

    @property
    def plugin(self) -> Any:
        return self._plugin


class _LineReader:
    """Line reader over a Rust ``SandboxSession`` byte pipe."""

    def __init__(self, session: Any, stream: str) -> None:
        self._session = session
        self._stream = stream
        self._queue: Queue[str | None] = Queue()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _drain(self) -> bytes:
        if self._stream == "stdout":
            return self._session.drain_stdout(65536, 100)
        return self._session.drain_stderr(65536, 100)

    def _pump(self) -> None:
        pending = b""
        while not self._stop.is_set():
            try:
                chunk = self._drain()
            except Exception:
                break
            if chunk:
                pending += chunk
                while b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    self._queue.put(line.decode("utf-8", "replace") + "\n")
                continue
            try:
                running = self._session.is_running()
            except Exception:
                running = False
            if not running:
                break
        if pending:
            self._queue.put(pending.decode("utf-8", "replace") + "\n")
        self._queue.put(None)

    def readline(self) -> str:
        try:
            value = self._queue.get()
        except Empty:
            return ""
        return value or ""

    def close(self) -> None:
        self._stop.set()


class _NativeStdin:
    def __init__(self, session: Any) -> None:
        self._session = session
        self._closed = False

    def write(self, data: str) -> int:
        if self._closed:
            raise ValueError("stdin closed")
        return int(self._session.write_stdin(data.encode("utf-8")))

    def flush(self) -> None:
        return None

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        with contextlib.suppress(Exception):
            self._session.close_stdin()


def _grant_dirs(patterns: Any) -> list[str]:
    roots: list[str] = []
    for pattern in patterns or []:
        candidate = Path(str(pattern).split("*", 1)[0].rstrip("/\\"))
        if candidate.parent != candidate and candidate.is_dir() and str(candidate) not in roots:
            roots.append(str(candidate))
    return roots


def _plugin_read_paths(pkg_dir: Path, grants: dict[str, Any] | None) -> list[str]:
    """Read-only roots a plugin worker legitimately needs."""
    import sysconfig

    paths = [
        sys.prefix, sys.base_prefix, os.path.dirname(sys.executable),
        sysconfig.get_path("stdlib") or "", sysconfig.get_path("platstdlib") or "", str(pkg_dir),
        *(p for p in sys.path if p and os.path.isdir(p)),
        *_grant_dirs((grants or {}).get("file_read")),
    ]
    return list(dict.fromkeys(p for p in paths if p and os.path.exists(p)))


def _plugin_write_paths(plugin_name: str, grants: dict[str, Any] | None) -> list[str]:
    """Read-write OS sandbox roots: only the plugin's private data dir + safe grants."""
    from encre.capabilities.fs import is_safe_plugin_write_root

    paths: list[str] = []
    own_data_dir = ""
    if plugin_name:
        from encre.plugins.state import plugin_data_dir

        state_dir = plugin_data_dir(plugin_name)
        own_data_dir = str(state_dir)
        paths.append(own_data_dir)
    for root in _grant_dirs((grants or {}).get("file_write")):
        if is_safe_plugin_write_root(root, own_data_dir=own_data_dir) and root not in paths:
            paths.append(root)
    return list(dict.fromkeys(p for p in paths if p))


class PluginIsolationError(RuntimeError):
    """Raised when a plugin worker cannot start with its required OS isolation."""


class PluginToolCancelled(RuntimeError):
    """Raised inside a transport RPC worker when the user cancelled the call."""


class _ProcessTransportRpcMixin:
    def _resolve_limits(self) -> tuple[int, int, float]:
        """Resolve manifest ``(memory_bytes, cpu_rate, cpu_fraction)`` limits via Rust (cached)."""
        if self._resolved is None:
            memory_mb = self._limits.get("memory_mb")
            cpu = self._limits.get("cpu")
            try:
                from encre import native_api as _native

                self._resolved = tuple(
                    _native.plugin_sandbox_resolve_limits(
                        float(memory_mb) if memory_mb is not None else None,
                        float(cpu) if cpu is not None else None,
                    )
                )
            except Exception as exc:
                raise RuntimeError(f"plugin_sandbox_resolve_limits unavailable for '{self._plugin_name}': {exc}") from exc
        return self._resolved

    def _rpc(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout_override: float | None = None,
        cancel_event: threading.Event | None = None,
    ) -> Any:
        """Send a JSON-RPC request under lock; ``timeout_override`` bounds lifecycle RPCs."""
        with self._rpc_lock:
            return self._rpc_locked(method, params, timeout_override, cancel_event=cancel_event)

    def set_fetch_domain_policy(self, policy: Any) -> None:
        """Push the host fetch domain policy into the running worker."""
        self._rpc("set_fetch_domain_policy", {"policy": policy}, timeout_override=5.0)

    def _config_snapshots(self) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        """Return ``(plugin_config, config, fetch_domain_policy)`` for the worker.

        The plugin only ever receives its own ``plugin_config/<name>/…``
        namespace plus the host config keys it holds a ``config_read`` grant
        for, so the sandboxed process never sees another plugin's settings or
        un-granted host keys.  The fetch domain policy is a host-enforced
        security floor and is always deployed so the worker's own SSRF guard
        applies the same rules as the host.
        """
        from encre import config_store

        try:
            stored = config_store.load_config()
        except Exception:
            stored = {}
        if not isinstance(stored, dict):
            stored = {}
        prefix = f"plugin_config/{self._plugin_name}/"
        plugin_config = {
            str(key)[len(prefix):]: value
            for key, value in stored.items()
            if str(key).startswith(prefix)
        }
        allowed: dict[str, Any] = {}
        if self._plugin_name:
            try:
                from encre import native_api as _native

                for key, value in stored.items():
                    name = str(key)
                    if _native.permission_check_plugin_resource(
                        self._plugin_name, "config_read", name
                    ) == "allow":
                        allowed[name] = value
            except Exception:
                allowed = {}
        raw_policy = stored.get("fetch_domain_policy")
        fetch_policy = raw_policy if isinstance(raw_policy, dict) else {}
        return plugin_config, allowed, fetch_policy

    def activate(self, context_snapshot: dict[str, Any] | None = None) -> bool:
        plugin_config, config, fetch_domain_policy = self._config_snapshots()
        params: dict[str, Any] = {
            "context": context_snapshot or {},
            # Deploy grants into the child's own permission engine.
            "plugin": self._plugin_name,
            "resources": self._resource_grants,
            # Read-only config snapshots for ``plugin_config_get`` /
            # ``config_get`` inside the sandboxed worker.
            "plugin_config": plugin_config,
            "config": config,
            # Process-wide fetch domain policy enforced by the worker's guard.
            "fetch_domain_policy": fetch_domain_policy,
        }
        self._activate_params = params
        if not self._ensure_process():
            return False
        result = self._rpc("activate", params)
        if isinstance(result, dict):
            if result.get("ok") is False:
                return False
            unsupported = result.get("unsupported") or []
            if unsupported:
                raise RuntimeError("plugin used surfaces that cannot cross the process boundary: " + ", ".join(str(s) for s in unsupported))
        if bool(result):
            # Remember activation so a respawned worker can replay it.
            self._was_activated = True
            self._respawned = False
        return bool(result)

    def deactivate(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            # Short timeout: close() kills the child right after anyway.
            with contextlib.suppress(Exception):
                self._rpc("deactivate", timeout_override=min(float(self._limits.get("timeout_s", 30.0)), 5.0))
        self._was_activated = False
        self._respawned = False
        self.close()

    def get_tool_metas(self) -> list[ToolMetadata]:
        if self._tool_cache is not None:
            return self._tool_cache
        raw = self._rpc("get_tools")
        self._tool_cache = [
            ToolMetadata(
                name=t["name"], description=t["description"], input_schema=t["input_schema"],
                category=t.get("category", "general"), intents=t.get("intents", ["general"]),
            )
            for t in raw
        ]
        return self._tool_cache

    def get_skill_metas(self) -> list[dict[str, Any]]:
        if self._skill_cache is not None:
            return self._skill_cache
        raw = self._rpc("get_skills") or []
        self._skill_cache = [_skill_from_meta(m, self) for m in raw]
        return self._skill_cache

    def get_hook_metas(self) -> list[tuple[str, dict[str, Any]]]:
        if self._hook_cache is not None:
            return self._hook_cache
        raw = self._rpc("get_hooks") or []
        self._hook_cache = [(h[0], {"handler": _hook_from_meta(h[0], h[1], self)}) for h in raw]
        return self._hook_cache

    def call_rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        return self._rpc(method, params)

    def _execute_tool_rpc(
        self,
        name: str,
        args: dict[str, Any],
        cancel_event: threading.Event | None = None,
    ) -> CallResult:
        t0 = time.monotonic()
        try:
            result = self._rpc("execute_tool", {"name": name, "args": args}, cancel_event=cancel_event)
            log_tool_call(self._plugin_name, name, "process", ok=True, duration_ms=(time.monotonic() - t0) * 1000, args=args)
            return CallResult(ok=True, data=result)
        except PluginToolCancelled:
            err = "Tool cancelled by user"
            log_tool_call(self._plugin_name, name, "process", ok=False, error=err, duration_ms=(time.monotonic() - t0) * 1000, args=args)
            return CallResult(ok=False, error=err)
        except Exception as exc:
            log_tool_call(self._plugin_name, name, "process", ok=False, error=str(exc), duration_ms=(time.monotonic() - t0) * 1000, args=args)
            return CallResult(ok=False, error=str(exc))

    def execute_tool(self, name: str, args: dict[str, Any]) -> CallResult:
        return self._execute_tool_rpc(name, args)

    async def aexecute_tool(self, name: str, args: dict[str, Any]) -> CallResult:
        """Run a process-plugin tool; cancellation kills the stuck worker.

        The JSON-RPC call blocks in a worker thread while the plugin executes.
        Awaiting that thread directly would swallow Task cancellation and leave
        the plugin running after the user pressed Stop.  The shielded inner
        task observes a cancel event; the RPC wait loop sees it within ~0.1s,
        kills the plugin worker tree (so its child processes die too) and
        releases the RPC lock so the next call can respawn a clean worker.
        """
        cancel_event = threading.Event()
        inner = asyncio.ensure_future(
            asyncio.to_thread(self._execute_tool_rpc, name, args, cancel_event)
        )

        def _consume(task: asyncio.Future[Any]) -> None:
            with contextlib.suppress(BaseException):
                task.exception()

        inner.add_done_callback(_consume)
        try:
            return await asyncio.shield(inner)
        except asyncio.CancelledError:
            cancel_event.set()
            raise

    def health_check(self) -> bool:
        if self._proc is None or self._proc.poll() is not None:
            return False
        try:
            self._rpc("ping")
            return True
        except Exception:
            return False

    def close(self) -> None:
        self._stop_watchdog()
        # Tree-kill reaches grandchildren on every platform.
        self._kill_process_tree()
        if self._proc is not None:
            with contextlib.suppress(Exception):
                self._proc.stdin.close()
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:
                with contextlib.suppress(Exception):
                    self._proc.kill()
            self._proc = None
        self._respawned = False
