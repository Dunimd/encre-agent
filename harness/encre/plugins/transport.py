"""Distributed plugin transport layer.

Plugins can run in three execution contexts, selected by the manifest's
``transport`` field:

``local`` (default)
    In-process — the plugin's Python module is imported and its
    ``create_plugin()`` factory called directly.  Zero IPC overhead,
    backward compatible with every existing plugin.

``process``
    Subprocess sandbox — the plugin runs in a child Python process,
    communicating via line-delimited JSON-RPC over stdio.  Provides
    process isolation (crash containment, resource limits, no GIL
    contention with the host), at the cost of ~50ms startup and serialised
    per-call IPC.

``remote``
    Network plugin — the plugin is hosted at an HTTP endpoint
    (``endpoint`` manifest field).  The host sends JSON POST requests;
    the remote server executes tools and returns results.  Enables true
    distributed deployment: plugins can live on separate machines, be
    scaled independently, and be shared across multiple agent instances.

Tool calls to non-local plugins are transparently proxied: the
registry wraps every remote/process tool in a :class:`RemoteToolProxy`
that has the same ``name`` / ``description`` / ``input_schema`` /
``execute()`` interface as a regular :class:`~encre.tools.base.EncreTool`,
so the agent loop is unaware of transport details.
"""


from __future__ import annotations


import asyncio as asyncio


import contextlib


import contextvars as contextvars


import inspect as inspect


import json


import os


import signal


import subprocess


import sys


import threading


import time


from dataclasses import dataclass  # noqa: F401
from dataclasses import field  # noqa: F401


from pathlib import Path


from queue import Empty  # noqa: F401
from queue import Queue  # noqa: F401


from typing import Any  # noqa: F401


from encre.capabilities.process import create_popen


from encre.logging_config import get_logger


from encre.plugins.audit import log_tool_call


from ._transport_part import ToolMetadata as ToolMetadata, CallResult as CallResult, _skill_from_meta as _skill_from_meta, _hook_from_meta as _hook_from_meta, PluginTransport as PluginTransport, LocalTransport as LocalTransport, _LineReader as _LineReader, _NativeStdin as _NativeStdin, _plugin_read_paths as _plugin_read_paths, _plugin_write_paths as _plugin_write_paths, PluginIsolationError as PluginIsolationError, _ProcessTransportRpcMixin as _ProcessTransportRpcMixin
from ._transport_part import allow_untrusted_local_plugins as allow_untrusted_local_plugins, effective_allow_local as effective_allow_local, guard_policy_kwargs_for as guard_policy_kwargs_for, is_trusted_manifest as is_trusted_manifest, set_local_plugin_policy as set_local_plugin_policy
from ._transport_part import RemoteToolProxy as RemoteToolProxy  # noqa: F401


logger = get_logger("encre.plugins.transport")


_WORKER_SCRIPT = Path(__file__).parent / "_worker.py"


_WATCHDOG_INTERVAL = 0.5


_CPU_GRACE_S = 10.0


_CPU_OVER_LIMIT_POLLS = 3


_IS_WINDOWS = sys.platform == "win32"


def _prepare_env(
    extra: dict[str, str] | None = None,
    allow: list[str] | None = None,
) -> dict[str, str]:
    """Build the child-process environment via the Rust sandbox policy.

    Sensitive variables (TOKEN/KEY/SECRET/PASSWORD/CREDENTIAL) never cross
    the plugin boundary unless the plugin's effective ``resource/environment``
    grant lists them in *allow* — the filtering itself lives in the native
    core so every platform shares one implementation.
    """
    try:
        from encre import native_api as _native

        return dict(_native.plugin_sandbox_prepare_env(dict(extra or {}), list(allow or [])))
    except Exception as exc:
        # The native core is the authoritative filter; if it is somehow
        # unavailable, fail closed — spawn no child with a dirty environment.
        raise RuntimeError(f"plugin_sandbox_prepare_env unavailable: {exc}") from exc


class _NativeSandboxProcess:
    """Popen-compatible handle over a Rust ``SandboxSession``.

    All spawn-time confinement (Landlock plugin policy / macOS sandbox /
    Windows AppContainer + Job Object), environment filtering and resource
    limits are owned by Rust.  Python only writes/reads the protocol lines.
    """

    def __init__(self, session: Any, isolation: str) -> None:
        self._session = session
        self.isolation = isolation
        self._returncode: int | None = None
        self._stdout = _LineReader(session, "stdout")
        self._stderr = _LineReader(session, "stderr")
        self.stdin = _NativeStdin(session)

    @property
    def pid(self) -> int:
        return int(self._session.pid())

    @property
    def stdout(self) -> _LineReader:
        return self._stdout

    @property
    def stderr(self) -> _LineReader:
        return self._stderr

    def poll(self) -> int | None:
        if self._returncode is not None:
            return self._returncode
        try:
            code = self._session.wait(0)
        except Exception:
            return self._returncode
        if code is not None:
            self._returncode = int(code)
        return self._returncode

    def wait(self, timeout: float | None = None) -> int:
        ms = 0 if timeout is None else max(0, int(timeout * 1000))
        code = self._session.wait(ms)
        if code is None:
            raise subprocess.TimeoutExpired(cmd="plugin-worker", timeout=timeout)
        self._returncode = int(code)
        return self._returncode

    def terminate(self) -> None:
        with contextlib.suppress(Exception):
            self._session.kill()
        self._returncode = -1

    def kill(self) -> None:
        self.terminate()

    def close(self) -> None:
        self.stdin.close()


def _spawn_native_worker(
    argv: list[str],
    cwd: str,
    env: dict[str, str],
    pkg_dir: Path,
    plugin_name: str,
    grants: dict[str, Any] | None,
    timeout: float = 120.0,
    limits_json: str | None = None,
) -> _NativeSandboxProcess | None:
    """Spawn through the native OS sandbox; ``None`` means unavailable/failed.

    Never falls back to an unisolated process itself: the caller decides
    whether isolation is mandatory (default, fail-closed) or explicitly
    allowed to run unisolated (``allow_unisolated=True``).
    """
    try:
        from encre import native_api as _native

        cls = getattr(_native, "SandboxSession", None)
        spawn = getattr(cls, "spawn_confined", None) if cls is not None else None
        if not callable(spawn):
            return None
        result: dict[str, Any] = {}

        def _spawn() -> None:
            try:
                value = spawn(
                    argv,
                    cwd,
                    env,
                    None,
                    _plugin_read_paths(pkg_dir, grants),
                    _plugin_write_paths(plugin_name, grants),
                    json.dumps(grants or {}, ensure_ascii=False),
                    limits_json,
                )
                result["value"] = value
                if result.get("abandoned"):
                    # Caller already timed out: kill the child instead of
                    # leaking a confined process that nobody owns.
                    with contextlib.suppress(Exception):
                        value[0].kill()
            except BaseException as exc:
                result["error"] = exc

        worker = threading.Thread(target=_spawn, name="native-sandbox-spawn", daemon=True)
        worker.start()
        worker.join(timeout=timeout)
        if worker.is_alive():
            result["abandoned"] = True
            logger.warning(
                "Native plugin sandbox spawn timed out for '%s' after %.0fs; "
                "native confinement unavailable for this attempt",
                plugin_name,
                timeout,
            )
            return None
        if "error" in result:
            raise result["error"]
        session, level = result["value"]
        return _NativeSandboxProcess(session, str(level))
    except Exception as exc:
        logger.warning("Native plugin sandbox spawn failed for '%s': %s", plugin_name, exc)
        return None


class ProcessTransport(_ProcessTransportRpcMixin, PluginTransport):
    """Subprocess sandbox transport — plugin runs in a child process.

    Communication is line-delimited JSON-RPC over the child's
    stdin/stdout.  The child process imports the plugin module, calls
    its factory, and dispatches tool calls on request.

    Benefits:
    - Crash containment: a segfault in a native extension kills the
      child, not the host.
    - Resource limits: CPU/memory caps via OS-level controls.
    - Parallel execution: multiple process plugins can execute tools
      concurrently without GIL contention.

    The child runs :mod:`encre.plugins._worker`, which implements the
    JSON-RPC protocol.
    """

    transport_name = "process"

    def __init__(
        self,
        factory_target: str,
        pkg_dir: Path,
        resource_limits: dict[str, Any] | None = None,
        resource_grants: dict[str, Any] | None = None,
        plugin_name: str = "",
        require_isolation: bool = True,
        allow_unisolated: bool = False,
        native_spawn_timeout: float = 120.0,
        module_file: str = "",
    ) -> None:
        self._factory_target = factory_target
        self._module_file = str(module_file or "")
        self._pkg_dir = Path(pkg_dir)
        self._plugin_name = plugin_name
        self._require_isolation = bool(require_isolation)
        self._allow_unisolated = bool(allow_unisolated)
        self._native_spawn_timeout = float(native_spawn_timeout)
        # Exact ``activate`` RPC (context + grants), replayed verbatim on
        # respawn so a restarted worker is never left without its grants.
        self._activate_params: dict[str, Any] | None = None
        self._isolation_level = "none"
        self._limits = resource_limits or {}
        # Engine resource-grant payload (compiled from the manifest by
        # ``PluginManifest.resources_payload``) forwarded to the worker at
        # activate time so the child process runs the same fail-closed
        # arbitration as the host.
        self._resource_grants = resource_grants or {}
        self._proc: Any = None
        self._seq = 0
        self._tool_cache: list[ToolMetadata] | None = None
        self._skill_cache: list[dict[str, Any]] | None = None
        self._hook_cache: list[tuple[str, dict[str, Any]]] | None = None
        # Resource watchdog thread (S1).
        self._watchdog: threading.Thread | None = None
        self._watchdog_stop = threading.Event()
        self._watchdog_killed = False
        # Resolved limits from the Rust sandbox policy, computed lazily
        # (memory_bytes, cpu_rate, cpu_fraction).
        self._resolved: tuple[int, int, float] | None = None
        # Serialises concurrent JSON-RPC calls over the single stdio pipe.
        self._rpc_lock = threading.Lock()
        # Lifecycle bookkeeping for crash recovery: whether the child was
        # activated (so a respawned worker can replay the activate RPC),
        # whether _ensure_process just respawned a fresh child, and when
        # the current child was spawned (CPU-check grace window).
        self._was_activated = False
        self._respawned = False
        self._spawn_time = 0.0

    def _next_id(self) -> int:
        self._seq += 1
        return self._seq

    def _kill_process_tree(self) -> None:
        """Terminate the whole child tree on every platform.

        Windows: closing the Job handle fires ``KILL_ON_JOB_CLOSE`` (covers
        grandchildren).  POSIX: the child runs in its own session (see
        ``start_new_session``), so ``killpg`` reaches the entire group.
        """
        proc = self._proc
        if proc is None:
            return
        if isinstance(proc, _NativeSandboxProcess):
            proc.kill()
            return
        if _IS_WINDOWS:
            with contextlib.suppress(Exception):
                proc.kill()
        else:
            with contextlib.suppress(Exception):
                os.killpg(proc.pid, signal.SIGKILL)

    def _ensure_process(self) -> bool:
        if self._proc is not None and self._proc.poll() is None:
            return True
        # S3: the sensitive-variable filter is Rust policy, shared across
        # all platforms.  Failing closed means we never spawn with secrets.
        env_extra: dict[str, str] = {
            "ENCRE_PLUGIN_FACTORY": self._factory_target,
            "ENCRE_PLUGIN_PKG_DIR": str(self._pkg_dir),
        }
        if self._module_file:
            env_extra["ENCRE_PLUGIN_MODULE_FILE"] = self._module_file
        env_allow = [
            str(name)
            for name in (self._resource_grants.get("environment") or [])
            if str(name).strip()
        ]
        env = _prepare_env(env_extra, env_allow)
        env["ENCRE_PLUGIN_PKG_DIR"] = str(self._pkg_dir)
        if self._module_file:
            env["ENCRE_PLUGIN_MODULE_FILE"] = self._module_file
        if self._plugin_name:
            from encre.plugins.state import plugin_data_dir, state_path

            env["ENCRE_PLUGIN_STATE_PATH"] = str(state_path(self._plugin_name))
            env["ENCRE_PLUGIN_DATA_DIR"] = str(plugin_data_dir(self._plugin_name))
            # Grants travel with the spawn, not just with the later ``activate``
            # RPC: the worker installs its interception layer with these in
            # force, so import-time I/O is arbitrated too.
            env["ENCRE_PLUGIN_NAME"] = self._plugin_name
            env["ENCRE_PLUGIN_RESOURCES"] = json.dumps(self._resource_grants, ensure_ascii=False)
        memory_bytes, cpu_rate, _cpu_fraction = self._resolve_limits()
        limits_json: str | None = None
        if memory_bytes > 0 or cpu_rate > 0:
            limits_json = json.dumps(
                {"memory_bytes": memory_bytes, "cpu_rate": cpu_rate},
                ensure_ascii=False,
            )
        if not _IS_WINDOWS:
            # POSIX sandbox: the worker self-applies RLIMIT_AS before any
            # plugin code runs; the byte cap is resolved by Rust.
            if memory_bytes > 0:
                env["ENCRE_PLUGIN_MEMORY_BYTES"] = str(memory_bytes)
        pkg_dir_str = str(self._pkg_dir)
        pythonpath = env.get("PYTHONPATH", "")
        if pkg_dir_str not in pythonpath:
            env["PYTHONPATH"] = pkg_dir_str + os.pathsep + pythonpath
        native_path_unsafe = _IS_WINDOWS and not (
            str(self._pkg_dir).isascii() and sys.executable.isascii()
        )
        try:
            native = (
                _spawn_native_worker(
                    [sys.executable, str(_WORKER_SCRIPT)],
                    str(self._pkg_dir),
                    env,
                    self._pkg_dir,
                    self._plugin_name,
                    self._resource_grants,
                    timeout=self._native_spawn_timeout,
                    limits_json=limits_json,
                )
                if not native_path_unsafe
                else None
            )
            if native is not None and native.isolation != "none":
                self._proc = native
                self._isolation_level = native.isolation
                logger.info("plugin '%s' worker isolation: %s", self._plugin_name, native.isolation)
            else:
                if native is not None:
                    # Native path produced an unconfined child; never keep it.
                    with contextlib.suppress(Exception):
                        native.kill()
                if self._require_isolation or not self._allow_unisolated:
                    reason = (
                        "non-ASCII confinement path unsupported by native sandbox"
                        if native_path_unsafe
                        else "native OS sandbox unavailable or reported no isolation"
                    )
                    raise PluginIsolationError(
                        f"Refusing to start plugin '{self._plugin_name}' without OS isolation: "
                        f"{reason} (allow_unisolated=False, require_isolation="
                        f"{self._require_isolation})"
                    )
                logger.warning(
                    "Plugin '%s' starting UNISOLATED subprocess because allow_unisolated=True "
                    "(native OS sandbox unavailable)",
                    self._plugin_name,
                )
                self._proc = create_popen(
                    [sys.executable, str(_WORKER_SCRIPT)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=env,
                    text=True,
                    encoding="utf-8",
                    bufsize=1,
                )
                self._isolation_level = "none"
            self._respawned = True
            self._spawn_time = time.monotonic()
        except PluginIsolationError:
            self._proc = None
            raise
        except Exception as exc:
            logger.error("Failed to spawn plugin subprocess: %s", exc)
            self._proc = None
            raise PluginIsolationError(
                f"Failed to spawn sandboxed plugin worker for '{self._plugin_name}': {exc}"
            ) from exc
        # S1: start resource watchdog if limits are configured.
        if self._proc.poll() is None and self._limits:
            self._watchdog_stop.clear()
            self._watchdog_killed = False
            self._watchdog = threading.Thread(
                target=self._watchdog_loop,
                name=f"ea-watchdog-{self._plugin_name or self._factory_target}",
                daemon=True,
            )
            self._watchdog.start()
        return self._proc.poll() is None

    def _rpc_locked(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        timeout_override: float | None = None,
    ) -> Any:
        """RPC implementation; caller must hold :attr:`_rpc_lock`.

        Re-entrant by design (no re-locking): respawn recovery replays the
        ``activate`` RPC through this method while already inside the lock.
        """
        if not self._ensure_process():
            raise RuntimeError("Plugin subprocess not running")
        if self._respawned and self._was_activated:
            # The previous child died (crash / timeout kill).  A fresh
            # worker starts unactivated, so replay the activation RPC;
            # otherwise every subsequent tool call fails with "Tool not
            # found" after the reconnect.
            self._respawned = False
            with contextlib.suppress(Exception):
                # Replay the exact activation RPC so the fresh worker gets the
                # same resource grants as the original one.
                self._rpc_locked("activate", self._activate_params or {"context": {}})
        if timeout_override is not None:
            timeout = float(timeout_override)
        else:
            timeout = float(self._limits.get("timeout_s", 30.0))
        req = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": method,
            "params": params or {},
        }
        line = json.dumps(req, ensure_ascii=False) + "\n"
        assert self._proc is not None and self._proc.stdin is not None
        self._proc.stdin.write(line)
        self._proc.stdin.flush()

        # S2: read stdout in a daemon thread so we can enforce a timeout.
        result_holder: dict[str, str] = {}

        def _reader() -> None:
            assert self._proc is not None and self._proc.stdout is not None
            result_holder["line"] = self._proc.stdout.readline()

        reader = threading.Thread(target=_reader, daemon=True)
        reader.start()
        reader.join(timeout=timeout)
        if reader.is_alive():
            # Timed out — kill the subprocess to unblock the reader.
            self._kill_process(reason=f"RPC '{method}' timed out after {timeout}s")
            raise TimeoutError(f"Plugin RPC '{method}' timed out after {timeout}s")

        resp_line = result_holder.get("line", "")
        if not resp_line:
            err = ""
            if self._proc is not None and self._proc.stderr is not None:
                with contextlib.suppress(Exception):
                    err = self._proc.stderr.readline()
            raise RuntimeError(f"Plugin subprocess closed: {err}")
        resp = json.loads(resp_line)
        if "error" in resp:
            raise RuntimeError(str(resp["error"].get("message", resp["error"])))
        return resp.get("result")

    def _watchdog_loop(self) -> None:
        """S1: monitor subprocess memory/CPU and kill on limit exceed.

        Uses ``psutil`` (a harness dependency) to poll RSS and CPU percent.
        On exceed: logs a warning, sets ``_watchdog_killed``, and kills the
        subprocess so the next ``_rpc()`` call fails fast.
        """
        try:
            import psutil
        except ImportError:
            logger.debug("psutil not available; watchdog disabled")
            return
        memory_limit_mb = self._limits.get("memory_mb")
        cpu_limit = self._limits.get("cpu")  # core fraction, e.g. 1.5
        cpu_limit_percent = None
        if cpu_limit is not None:
            cpu_limit_percent = float(cpu_limit) * 100.0
        consecutive_cpu_over = 0
        while not self._watchdog_stop.wait(_WATCHDOG_INTERVAL):
            if self._proc is None or self._proc.poll() is not None:
                return
            try:
                proc = psutil.Process(self._proc.pid)
                # Memory check
                if memory_limit_mb is not None:
                    rss_mb = proc.memory_info().rss / (1024 * 1024)
                    if rss_mb > float(memory_limit_mb):
                        logger.warning(
                            "Plugin '%s' exceeded memory limit: %.1f MB > %s MB; killing",
                            self._plugin_name, rss_mb, memory_limit_mb,
                        )
                        self._kill_process(reason="memory limit exceeded")
                        return
                # CPU check (averaged over the poll interval).  A short
                # grace window after spawn skips the interpreter's import
                # spike, and only *sustained* overshoot kills — single
                # polls above the rate are scheduling noise, and killing
                # on them made CPU-capped plugins die right after connect.
                if cpu_limit_percent is not None:
                    if time.monotonic() - self._spawn_time < _CPU_GRACE_S:
                        continue
                    cpu_pct = proc.cpu_percent(interval=_WATCHDOG_INTERVAL)
                    if cpu_pct > cpu_limit_percent:
                        consecutive_cpu_over += 1
                        if consecutive_cpu_over < _CPU_OVER_LIMIT_POLLS:
                            continue
                        logger.warning(
                            "Plugin '%s' exceeded CPU limit: %.1f%% > %.1f%%; killing",
                            self._plugin_name, cpu_pct, cpu_limit_percent,
                        )
                        self._kill_process(reason="CPU limit exceeded")
                        return
                    consecutive_cpu_over = 0
            except psutil.NoSuchProcess:
                return
            except Exception:
                logger.debug("Watchdog poll error", exc_info=True)

    def _kill_process(self, reason: str = "") -> None:
        """Force-kill the subprocess and mark it as watchdog-killed."""
        self._watchdog_killed = True
        # Tree-kill first (Windows Job close / POSIX group kill), then the
        # plain kill as belt-and-braces for the direct child.
        self._kill_process_tree()
        if self._proc is not None:
            with contextlib.suppress(Exception):
                self._proc.kill()
                self._proc.wait(timeout=3)
            self._proc = None
        if reason:
            logger.warning("Plugin subprocess killed: %s", reason)

    def _stop_watchdog(self) -> None:
        """Signal the watchdog thread to stop and wait for it."""
        self._watchdog_stop.set()
        if self._watchdog is not None:
            self._watchdog.join(timeout=2.0)
            self._watchdog = None


class RemoteTransport(PluginTransport):
    """Network plugin transport — tools executed at a remote HTTP endpoint.

    The endpoint must implement the Encre Plugin RPC protocol:
    ``POST {endpoint}/{method}`` with JSON body ``{params}``, returning
    a JSON response ``{"result": ...}`` or ``{"error": {...}}``.

    This enables plugins hosted on separate machines, in containers,
    or behind load balancers — the host agent sees them as regular
    tools with transparent network proxying.
    """

    transport_name = "remote"

    def __init__(
        self,
        endpoint: str,
        plugin_name: str = "",
        auth_token: str = "",
        timeout_s: float = 30.0,
    ) -> None:
        self._endpoint = endpoint.rstrip("/")
        self._plugin_name = plugin_name
        self._auth_token = auth_token or os.environ.get("ENCRE_REMOTE_PLUGIN_TOKEN", "")
        self._timeout_s = timeout_s
        self._tool_cache: list[ToolMetadata] | None = None
        self._activated = False

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self._auth_token:
            headers["Authorization"] = f"Bearer {self._auth_token}"
        return headers

    def _post(self, method: str, params: dict[str, Any] | None = None) -> Any:
        import httpx
        url = f"{self._endpoint}/{method}"
        try:
            resp = httpx.post(
                url, json=params or {}, timeout=self._timeout_s, headers=self._headers()
            )
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict) and "error" in data:
                raise RuntimeError(str(data["error"].get("message", data["error"])))
            return data.get("result", data)
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(f"Remote plugin HTTP {exc.response.status_code}: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"Remote plugin call failed: {exc}") from exc

    def activate(self, context_snapshot: dict[str, Any] | None = None) -> bool:
        result = self._post("activate", {"context": context_snapshot or {}})
        self._activated = bool(result)
        return self._activated

    def deactivate(self) -> None:
        with contextlib.suppress(Exception):
            self._post("deactivate")
        self._activated = False

    def get_tool_metas(self) -> list[ToolMetadata]:
        if self._tool_cache is not None:
            return self._tool_cache
        raw = self._post("get_tools") or []
        self._tool_cache = [
            ToolMetadata(
                name=t["name"],
                description=t["description"],
                input_schema=t["input_schema"],
                category=t.get("category", "general"),
                intents=t.get("intents", ["general"]),
            )
            for t in raw
        ]
        return self._tool_cache

    def get_skill_metas(self) -> list[dict[str, Any]]:
        raw = self._post("get_skills") or []
        return [_skill_from_meta(m, self) for m in raw]

    def get_hook_metas(self) -> list[tuple[str, dict[str, Any]]]:
        raw = self._post("get_hooks") or []
        return [(h[0], {"handler": _hook_from_meta(h[0], h[1], self)}) for h in raw]

    def call_rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        return self._post(method, params)

    def execute_tool(self, name: str, args: dict[str, Any]) -> CallResult:
        t0 = time.monotonic()
        try:
            result = self._post("execute_tool", {"name": name, "args": args})
            log_tool_call(
                self._plugin_name, name, "remote",
                ok=True, duration_ms=(time.monotonic() - t0) * 1000, args=args,
            )
            return CallResult(ok=True, data=result)
        except Exception as exc:
            log_tool_call(
                self._plugin_name, name, "remote",
                ok=False, error=str(exc),
                duration_ms=(time.monotonic() - t0) * 1000, args=args,
            )
            return CallResult(ok=False, error=str(exc))

    def health_check(self) -> bool:
        try:
            self._post("ping")
            return True
        except Exception:
            return False


def create_transport(
    manifest: Any,
    plugin: Any = None,
    pkg_dir: Path | None = None,
    mode: str | None = None,
) -> PluginTransport:
    """Select and instantiate the appropriate transport for a plugin.

    *mode* overrides the manifest value.  Fail-closed: an untrusted plugin
    whose local execution is not authorised by BOTH host policy and manifest
    never receives a ``LocalTransport`` here (it resolves to ``process`` or
    raises); ``process`` without a factory, ``remote`` without an endpoint,
    and unknown transport modes all raise rather than falling back to
    in-process execution.
    """
    requested = mode or getattr(manifest, "transport", "local") or "local"
    plugin_name = str(getattr(manifest, "name", "") or "")
    effective_mode = requested
    if effective_mode == "local":
        if is_trusted_manifest(manifest) or effective_allow_local(manifest):
            return LocalTransport(plugin)
        effective_mode = "process"
    if effective_mode == "process":
        factory_target = str(getattr(manifest, "factory", "") or "")
        if not factory_target and plugin is not None and is_trusted_manifest(manifest):
            mod_name = getattr(type(plugin), "__module__", "") or getattr(plugin, "__module__", "")
            mod = sys.modules.get(mod_name) if mod_name else None
            if mod is not None and callable(getattr(mod, "create_plugin", None)):
                factory_target = f"{mod_name}:create_plugin"
        if not factory_target and getattr(manifest, "module_file", ""):
            module_file_stem = str(manifest.module_file).replace("\\", "/")
            if module_file_stem.endswith(".py"):
                module_file_stem = module_file_stem[:-3]
            parts = [p for p in module_file_stem.split("/") if p and p != "__init__"]
            if parts and all(p.isidentifier() for p in parts):
                factory_target = f"{'.'.join(parts)}:create_plugin"
        if not factory_target:
            raise PluginIsolationError(
                f"Plugin '{plugin_name}' requires process transport but declares no factory target; "
                "refusing in-process fallback"
            )
        if pkg_dir is None:
            manifest_pkg = str(getattr(manifest, "pkg_dir", "") or "")
            pkg_dir = Path(manifest_pkg) if manifest_pkg else Path(".")
        from encre.plugins.options import manifest_with_resource_options

        effective_manifest = manifest_with_resource_options(manifest)
        payload_fn = getattr(effective_manifest, "resources_payload", None)
        raw_grants = payload_fn() if callable(payload_fn) else "{}"
        resource_grants = json.loads(raw_grants) if isinstance(raw_grants, str) else dict(raw_grants or {})
        return ProcessTransport(
            factory_target=factory_target,
            pkg_dir=pkg_dir,
            resource_limits=getattr(manifest, "resource_limits", {}),
            resource_grants=resource_grants,
            plugin_name=plugin_name,
            require_isolation=bool(getattr(manifest, "require_isolation", True)),
            allow_unisolated=bool(getattr(manifest, "allow_unisolated", False))
            and (
                is_trusted_manifest(manifest)
                or os.environ.get("ENCRE_ALLOW_UNISOLATED_PLUGINS", "") == "1"
            ),
            module_file=str(getattr(manifest, "module_file", "") or ""),
        )
    if effective_mode == "remote":
        endpoint = getattr(manifest, "endpoint", "")
        if not endpoint:
            raise PluginIsolationError(
                f"Plugin '{plugin_name}' declares transport=remote but has no endpoint"
            )
        return RemoteTransport(endpoint, plugin_name=plugin_name)
    raise ValueError(f"Unknown plugin transport '{requested}' for plugin '{plugin_name}'")
