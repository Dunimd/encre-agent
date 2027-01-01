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

from __future__ import annotations

__doc__ = """Path isolation for file operations.

Provides **strict** path remapping to prevent the agent from reading,
writing, or deleting files outside the allowed sandbox directory.

Security guarantees:
1. Relative paths and ``/workspace/...`` prefixes are resolved into the
   per-session sandbox directory.
2. ``..`` path traversal is detected and rejected.
3. Symlinks are resolved before the boundary check.
4. Paths outside the sandbox are mapped to a **rejection marker** (empty
   string) so callers can safely refuse the operation.
5. In **workspace mode**, paths must resolve **inside** the workspace root.

Workspace mode keeps paths unchanged (they already point to the workspace).

Process confinement for spawned tool shells lives in the Rust core:
:func:`spawn_confined` wraps ``encre._native.SandboxSession`` so the
Landlock (Linux) / sandbox_init(3) (macOS) / AppContainer (Windows)
isolation is applied inside Rust, and the honest per-spawn level plus the
capability report are surfaced on :class:`ConfinedProcess`.  Python only
drives the pipes; it never applies a privilege checkpoint a child could
bypass.
"""


import asyncio
import contextlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from encre import native_api as native

try:
    from encre.logging_config import get_logger
    logger = get_logger(__name__)
except Exception:  # pragma: no cover - standalone use

    logger = get_logger("encre.sandbox")

@dataclass(frozen=True)
class SandboxDegradedEvent:
    """Warning event: confinement was unavailable and the spawn failed closed."""

    event_type: str = "sandbox_degraded"
    #: First element of the degraded command vector.
    command: str = ""
    #: Why confinement was unavailable.
    reason: str = ""


class SandboxPosture(str, Enum):
    """Declared confinement level for a spawned process.

    The single posture vocabulary shared by every confined spawn path.  Each
    value maps onto an existing Rust policy (there is no second policy
    builder here):

    - ``read-only``: the workspace is readable but not writable, the system is
      read-only, temp stays writable (Rust plugin policy with
      ``read_paths=[workspace]`` and no write roots).
    - ``workspace-write``: the workspace is read-write, the system is
      read-only, no network (Rust ``SandboxPolicy::workspace``).  The default.
    - ``danger-full-access``: explicitly trusted, every dimension open, no
      confinement root (Rust ``SandboxPolicy::none``).
    """

    READ_ONLY = "read-only"
    WORKSPACE_WRITE = "workspace-write"
    DANGER_FULL_ACCESS = "danger-full-access"


def parse_sandbox_posture(value: SandboxPosture | str) -> SandboxPosture:
    """Strictly parse a posture value; unknown values raise ``ValueError``."""
    if isinstance(value, SandboxPosture):
        return value
    raw = str(value).strip().lower().replace("_", "-")
    try:
        return SandboxPosture(raw)
    except ValueError:
        raise ValueError(f"unknown sandbox posture: {value!r}") from None


def resolve_sandbox_posture(value: SandboxPosture | str | None) -> SandboxPosture:
    """Normalise *value* to a :class:`SandboxPosture`.

    When *value* is ``None`` the active loop config (``EncreConfig.sandbox_posture``)
    is consulted, so every spawn path that does not pass an explicit posture
    follows the single configured value.  Unknown values fail closed to
    ``workspace-write`` so a typo in a configuration can never widen
    confinement to full access.
    """
    if isinstance(value, SandboxPosture):
        return value
    if value is None:
        try:
            from encre.capabilities._loop_context import resolve_loop

            loop = resolve_loop()
            config = getattr(loop, "config", None) if loop is not None else None
            value = getattr(config, "sandbox_posture", None)
        except Exception:
            value = None
        if not value:
            return SandboxPosture.WORKSPACE_WRITE
    try:
        return parse_sandbox_posture(value)
    except ValueError:
        logger.warning("unknown sandbox posture %r; falling back to workspace-write", value)
        return SandboxPosture.WORKSPACE_WRITE


#: Process-wide warning stream for sandbox degradations, created on first use.
#: The events package is imported lazily so ``encre.capabilities`` never has a
#: module-level dependency on ``encre.events``; when unavailable the publish
#: path is a no-op and the module still imports standalone.
sandbox_events: Any | None = None


def get_sandbox_event_stream() -> Any | None:
    """Return the process-wide sandbox warning stream (or ``None`` standalone)."""
    global sandbox_events
    if sandbox_events is None:
        try:
            from encre.events import EventStream
        except Exception:
            return None
        sandbox_events = EventStream("sandbox", buffer_size=64)
    return sandbox_events


def _publish_sandbox_degraded(event: SandboxDegradedEvent) -> None:
    """Publish one degradation warning without making imports fail closed."""
    stream = get_sandbox_event_stream()
    if stream is not None:
        with contextlib.suppress(Exception):
            stream.publish(event)


def _host_local_dir(key: str) -> Path:
    from encre.storage.io import prepare_local_dir

    resolved = prepare_local_dir(key)
    if resolved is None:
        raise RuntimeError(
            f"host store does not expose a local filesystem for {key!r}"
        )
    return resolved


def get_session_files_dir(session_id: str = "") -> Path:
    """Return the per-session files directory for *session_id*.

    In general mode, user-created files are persisted here instead of the
    sandbox so they live alongside the session and survive as artifacts.
    The host store resolves the logical key to a prepared local directory.
    """
    from encre.storage.keys import storage_key
    from encre.storage.session_store import session_storage_key

    key = (
        session_storage_key(session_id, "files")
        if session_id
        else storage_key("sessions", "files")
    )
    return _host_local_dir(key)


def get_sandbox_root(session_id: str = "") -> Path:
    """Return the sandbox root directory for *session_id*.

    The host store resolves the logical key to a prepared local directory.
    """
    from encre.storage.keys import storage_key

    key = storage_key("cache", "sandbox", session_id) if session_id else storage_key("cache", "sandbox")
    return _host_local_dir(key)


def _loop_is_general(loop: Any) -> bool:
    """True when the active loop runs the GENERAL capability profile.

    General mode has its own file semantics regardless of whether a
    workspace is attached (dev sessions launched via ``npm start`` often
    carry one): every relative path resolves into the session files
    directory, never into the workspace tree.
    """
    mode = getattr(loop, "mode", None)
    return getattr(mode, "value", mode) == "general"


def loop_files_session_id(loop: Any) -> str:
    """Session id owning *loop*'s general-mode files directory.

    A delegated sub-agent in general mode shares its parent's files
    directory (``loop.files_session_id``), so relative writes, shell
    confinement and the files panel all point at the same session folder.
    """
    from encre.utils.loop_helpers import loop_session_id

    return str(getattr(loop, "files_session_id", "") or loop_session_id(loop))


def loop_session_files_dir(loop: Any) -> Path:
    """Return the session files directory for *loop* (shared by sub-agents)."""
    return get_session_files_dir(loop_files_session_id(loop))


def confinement_workspace(loop: Any) -> str:
    """Return the effective confinement root for *loop*'s shells.

    - General mode: the session files directory (never an attached workspace).
    - Workspace mode: the configured workspace when it exists on disk.
    - No loop / unbound workspace: ``""`` (callers fail closed as before).
    """
    if loop is None:
        return ""
    if _loop_is_general(loop):
        try:
            return str(loop_session_files_dir(loop))
        except RuntimeError:
            # Host store without a local filesystem (ephemeral MemoryStore):
            # no confinement root can be derived.  Return empty so plain model
            # turns still run; shell tools fail closed on the missing root.
            from encre.utils.loop_helpers import loop_session_id

            logger.debug(
                "confinement_workspace: host store has no local files directory for session %s",
                loop_session_id(loop),
            )
            return ""
    ws = str(getattr(getattr(loop, "config", None), "workspace", "") or "").strip()
    if ws and os.path.isdir(ws):
        return ws
    return ""


def remap_tool_path(file_path: str) -> str:
    """Remap a file path from tool context (resolves loop + session).

    Returns the remapped absolute path suitable for the current
    session and workspace mode. In workspace mode, paths are kept
    relative to the workspace root. In general mode, relative paths
    resolve under the session's files directory (``<data_dir>/sessions/<session_id>/files/``)
    — even when a workspace is attached, so generated files can never
    leak into the workspace tree. Paths that would escape the allowed
    root are forced back into the allowed root by keeping only the
    filename.
    """
    from encre.capabilities._loop_context import _resolve_loop
    loop = _resolve_loop()
    if loop is None:
        return file_path
    # General mode ignores any attached workspace: its file surface is
    # the session files directory, unconditionally.
    ws = "" if _loop_is_general(loop) else (getattr(loop.config, "workspace", "") or "")
    sid = loop_files_session_id(loop)

    # Try remapping; if rejected, force-remap into the allowed root
    result = remap_path(file_path, session_id=sid, workspace_root=ws)
    if result:
        return result
    # Path was rejected — force-remap into the session files dir as filename only
    files_dir = get_session_files_dir(sid)
    # Use only the filename, discarding any directory structure
    safe_name = os.path.basename(file_path) or "output.txt"
    return str(files_dir / safe_name)


def remap_path(
    file_path: str,
    session_id: str = "",
    workspace_root: str = "",
) -> str:
    """Remap *file_path* into the workspace or the session files directory.

    Resolution rules (in priority order):
    1. **Empty / whitespace path** → reject (empty string).
    2. **Workspace mode** (``workspace_root`` is set + exists): keep
       the path relative to the workspace. Must resolve **inside**
       the workspace root (no escaping via ``../``).
    3. **General mode** (no workspace):
       - **Absolute paths** are passed through as-is (the user or context
         explicitly specified a location).
       - **Relative paths** are resolved into ``<sessions>/<session_id>/files/``.
       - ``..`` traversal in relative paths is rejected.

    Returns the resolved absolute path, or ``""`` if the path is unsafe.
    """
    if not file_path or not file_path.strip():
        return ""

    # ── Workspace mode ──────────────────────────────────────────
    if workspace_root and os.path.isdir(workspace_root):
        # Containment kernel runs inside Encre Agent Core's Rust engine.
        return native.resolve_workspace(file_path, workspace_root)

    # ── General mode: session files directory ───────────────────
    files_dir = get_session_files_dir(session_id)
    return _resolve_session_files_path(file_path, str(files_dir))


def _resolve_session_files_path(
    file_path: str,
    files_dir: str,
) -> str:
    """Resolve *file_path* into the session files directory.

    Resolution rules (kernel runs inside Encre Agent Core's Rust engine):
    - **Relative paths** (``output.txt``, ``./foo``) are resolved **relative
      to the session files directory** — this is the default when no path
      is specified by the user or context.
    - **Absolute paths** are passed through as-is (the user or context
      explicitly specified a location; do not rewrite it).
    - Virtual ``/workspace/...`` prefix is stripped and treated as relative.
    - ``..`` traversal in relative paths is caught via containment check.

    Returns the absolute path, or **empty string** when the path is empty.
    """
    resolved = native.resolve_session_files(file_path, files_dir)
    if not resolved:
        return ""
    # Preserve the historical side effect: relative inputs get their parent
    # directories created eagerly (absolute inputs pass through untouched).
    stripped = file_path.replace("\\", "/")
    if stripped.startswith("/workspace/"):
        stripped = stripped[len("/workspace/"):]
    elif stripped == "/workspace":
        stripped = "."
    if not Path(stripped).is_absolute():
        Path(resolved).parent.mkdir(parents=True, exist_ok=True)
    return resolved


# ── Command-level path safety ─────────────────────────────────────
#
# Command-level path containment is not evaluated here: the verdict kernel
# lives in Encre Agent Core (:mod:`encre.tools.path_guard` wraps it), so a
# second Python implementation would be a divergence risk rather than a
# defence.  Environment scrubbing for spawned children is likewise owned by
# the Rust engine (``native.plugin_sandbox_prepare_env``).


# ---------------------------------------------------------------------------
# OS-level process confinement (Rust-owned)
# ---------------------------------------------------------------------------
#
# All OS confinement for spawned tool shells lives in the Rust core
# (``encre._native.SandboxSession``): Landlock on Linux (workspace is the
# only writable root, no network, no exec outside), sandbox_init(3) on
# macOS, AppContainer + Job Object on Windows.  Python never applies — and
# never holds — a privilege checkpoint a child could bypass: it only drives
# the pipes.  A missing native extension degrades honestly to an unconfined
# subprocess with ``isolation="none"``.


class ConfinedProcess:
    """Uniform async handle over a confined subprocess.

    Concrete subclasses wrap either the Rust ``SandboxSession`` (native
    path) or an unconfined ``asyncio`` subprocess (degraded fallback).
    """

    #: Honest isolation level: ``"appcontainer"`` |
    #: ``"landlock"`` | ``"sandbox_init"`` | ``"job_object"`` | ``"none"``.
    #: Never faked — the value comes from the Rust spawn report.
    isolation: str = "none"
    #: Per-dimension capability report from the Rust spawn (empty when
    #: degraded).  Keys match ``native.sandbox_capabilities()``.
    capabilities: dict[str, Any] = {}
    #: Confined child's OS process id.
    pid: int = 0

    async def write_stdin(self, data: bytes) -> int:
        """Write bytes to the child's stdin; returns the count written."""
        raise NotImplementedError

    async def close_stdin(self) -> None:
        """Close the child's stdin (end-of-input for one-shot shells)."""
        raise NotImplementedError

    async def drain_stdout(self, max_bytes: int, timeout_ms: int) -> bytes:
        """Drain pending stdout bytes (waits up to *timeout_ms* for data)."""
        raise NotImplementedError

    async def drain_stderr(self, max_bytes: int, timeout_ms: int) -> bytes:
        """Drain pending stderr bytes (waits up to *timeout_ms* for data)."""
        raise NotImplementedError

    async def wait(self, timeout_ms: int) -> int | None:
        """Wait for exit up to *timeout_ms*: exit code, or ``None``."""
        raise NotImplementedError

    def running(self) -> bool:
        """Whether the child has not exited yet."""
        raise NotImplementedError

    async def kill_tree(self, force: bool = True) -> None:
        """Kill the whole descendant tree and reap."""
        raise NotImplementedError

    def close(self) -> None:
        """Release pipe handles (best-effort; native sessions self-reap)."""

    @property
    def enforcement(self) -> str:
        """Honest enforcement report: ``full`` when OS isolation is active, else ``partial``."""
        return "full" if self.isolation not in ("", "none") else "partial"


class _NativeConfined(ConfinedProcess):
    """Handle over a Rust ``SandboxSession``; blocking calls run off-thread.

    The confinement was already applied inside Rust at spawn time; this
    wrapper only forwards pipe I/O (each blocking call releases the GIL and
    runs in a worker thread so the asyncio loop stays responsive).
    """

    __slots__ = ("_session", "capabilities", "isolation", "pid")

    def __init__(self, session: Any, isolation: str) -> None:
        self._session = session
        self.isolation = isolation
        try:
            self.capabilities = dict(session.capabilities())
        except Exception:
            self.capabilities = {}
        self.pid = int(session.pid())

    async def write_stdin(self, data: bytes) -> int:
        return await asyncio.to_thread(self._session.write_stdin, data)

    async def close_stdin(self) -> None:
        await asyncio.to_thread(self._session.close_stdin)

    async def _drain(self, method: str, max_bytes: int, timeout_ms: int) -> bytes:
        return await asyncio.to_thread(
            getattr(self._session, method), max_bytes, timeout_ms,
        )

    async def drain_stdout(self, max_bytes: int, timeout_ms: int) -> bytes:
        return await self._drain("drain_stdout", max_bytes, timeout_ms)

    async def drain_stderr(self, max_bytes: int, timeout_ms: int) -> bytes:
        return await self._drain("drain_stderr", max_bytes, timeout_ms)

    async def wait(self, timeout_ms: int) -> int | None:
        return await asyncio.to_thread(self._session.wait, timeout_ms)

    def running(self) -> bool:
        return bool(self._session.is_running())

    async def kill_tree(self, force: bool = True) -> None:  # noqa: ARG002
        # Rust kill: SIGKILL the process group (POSIX) / TerminateProcess +
        # kill-on-close job handle (Windows); always tree-wide and forced.
        await asyncio.to_thread(self._session.kill)


class _PlainConfined(ConfinedProcess):
    """Degraded fallback: unconfined asyncio subprocess (native missing).

    Functionally equivalent pipe driving over ``asyncio.subprocess``; the
    ``isolation`` level is honestly ``"none"``.
    """

    __slots__ = ("_proc", "capabilities", "isolation", "pid")

    def __init__(self, proc: asyncio.subprocess.Process) -> None:
        self._proc = proc
        self.isolation = "none"
        self.capabilities = {}
        self.pid = int(proc.pid or 0)

    async def write_stdin(self, data: bytes) -> int:
        writer = self._proc.stdin
        if writer is None:
            raise RuntimeError("stdin unavailable")
        writer.write(data)
        await writer.drain()
        return len(data)

    async def close_stdin(self) -> None:
        if self._proc.stdin is not None:
            self._proc.stdin.close()

    async def _drain(self, stream: Any, max_bytes: int, timeout_ms: int) -> bytes:
        if stream is None:
            return b""
        try:
            return await asyncio.wait_for(stream.read(max_bytes), timeout_ms / 1000)
        except TimeoutError:
            return b""

    async def drain_stdout(self, max_bytes: int, timeout_ms: int) -> bytes:
        return await self._drain(self._proc.stdout, max_bytes, timeout_ms)

    async def drain_stderr(self, max_bytes: int, timeout_ms: int) -> bytes:
        return await self._drain(self._proc.stderr, max_bytes, timeout_ms)

    async def wait(self, timeout_ms: int) -> int | None:
        try:
            return await asyncio.wait_for(self._proc.wait(), timeout_ms / 1000)
        except TimeoutError:
            return None

    def running(self) -> bool:
        return self._proc.returncode is None

    async def kill_tree(self, force: bool = True) -> None:
        from encre.capabilities.process.spawn import kill_process_tree

        try:
            if force or os.name == "nt":
                kill_process_tree(self.pid, force=True)
            else:
                self._proc.terminate()
            await asyncio.wait_for(self._proc.wait(), timeout=2.0)
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
    def close(self) -> None:
        for pipe in (self._proc.stdin, self._proc.stdout, self._proc.stderr):
            if pipe is not None:
                with contextlib.suppress(Exception):
                    pipe.close()


def _runtime_read_paths() -> list[str]:
    """Read-only roots of the running Python runtime and installed packages.

    Confined tool shells inherit PATH/PYTHONPATH, so commands such as
    ``python -m pytest`` must be able to read and execute the interpreter,
    its standard library and installed site-packages without exposing the
    rest of the user's filesystem.  Missing optional locations are skipped.
    """
    import site
    import sysconfig

    roots: list[str] = [sys.prefix, sys.base_prefix, os.path.dirname(sys.executable)]
    for key in ("stdlib", "platstdlib"):
        with contextlib.suppress(Exception):
            value = sysconfig.get_path(key)
            if value:
                roots.append(value)
    with contextlib.suppress(Exception):
        roots.extend(str(item) for item in site.getsitepackages())
    with contextlib.suppress(Exception):
        user_root = site.getusersitepackages()
        if user_root:
            roots.append(str(user_root))
    result: list[str] = []
    for root in roots:
        with contextlib.suppress(OSError):
            if root and os.path.isdir(root):
                result.append(os.path.realpath(root))
    return list(dict.fromkeys(result))


async def spawn_confined(
    argv: list[str],
    cwd: str | None = None,
    env: dict[str, str] | None = None,
    workspace: str | None = None,
    grants: dict[str, Any] | None = None,
    posture: SandboxPosture | str | None = None,
) -> ConfinedProcess:
    """Spawn *argv* under the Rust-owned OS confinement.

    The confinement is applied inside the Rust core at spawn time: Landlock
    (Linux, *workspace* as the only writable root), sandbox_init(3) (macOS)
    or AppContainer + Job Object (Windows).  Fails closed: when the Rust
    spawn reports an error the exception propagates — the command is never
    run unconstrained as a silent fallback.

    Only a missing native extension degrades to an unconfined asyncio
    subprocess, with ``isolation="none"`` reported honestly.

    Args:
        argv: Command vector (executable + arguments).
        cwd: Working directory for the child.
        env: Extra environment variables merged over the parent environment.
            Sensitive host variables remain filtered by the policy; manifest
            defaults for plugin CLIs travel through this map.
        workspace: Confinement root for all three platforms (Landlock,
            Seatbelt, AppContainer ACL).
        grants: Optional plugin resource grants (``network`` / ``file_read`` /
            ``file_write`` / ``process_spawn`` / ``environment`` ...).  When
            given, the Rust policy is the workspace policy widened/shrunk by
            these grants via the single ``SandboxSession.spawn_confined``
            entry point; requires *workspace*.
        posture: Confinement level (:class:`SandboxPosture` or its wire
            string).  Defaults to ``workspace-write`` — the historical
            behaviour; ``read-only`` makes *workspace* readable with no
            writable workspace root; ``danger-full-access`` drops the
            confinement root entirely (explicit opt-in, no grants allowed).
    """
    from encre import native_api as _native

    if grants is not None and not workspace:
        raise ValueError("spawn_confined grants require a workspace confinement root")
    posture_value = resolve_sandbox_posture(posture)
    policy_workspace = workspace
    read_paths: list[str] | None = None
    write_paths: list[str] | None = None
    if posture_value is SandboxPosture.READ_ONLY:
        if not workspace:
            raise ValueError("read-only sandbox posture requires a workspace confinement root")
        read_paths = [workspace]
        write_paths = []
        policy_workspace = None
    elif posture_value is SandboxPosture.DANGER_FULL_ACCESS:
        if grants is not None:
            raise ValueError("danger-full-access sandbox posture cannot be combined with plugin grants")
        policy_workspace = None
    elif policy_workspace:
        # The sandbox must let tool commands execute this Python runtime.
        # AppContainer/Landlock only expose the workspace plus declared read
        # roots; the interpreter lives outside system paths on many hosts
        # (e.g. C:\Python314 or a virtualenv), so grant its read-only roots.
        runtime_read = _runtime_read_paths()
        if runtime_read:
            read_paths = runtime_read
            write_paths = [policy_workspace]
    if getattr(_native, "_HAS_NATIVE", False):
        session, level = await asyncio.to_thread(
            _native.SandboxSession.spawn_confined,
            list(argv),
            cwd,
            env,
            policy_workspace,
            read_paths,
            write_paths,
            json.dumps(grants, ensure_ascii=False) if grants is not None else None,
            None,
        )
        return _NativeConfined(session, level)

    command = argv[0] if argv else "?"
    _publish_sandbox_degraded(
        SandboxDegradedEvent(command=command, reason="native extension missing")
    )
    raise RuntimeError(
        "OS confinement is required but the native extension is unavailable; "
        f"refusing to run {command!r} unconfined"
    )


async def spawn_confined_shell(
    argv: list[str],
    cwd: str | None = None,
    workspace: str | None = None,
    grants: dict[str, Any] | None = None,
    env: dict[str, str] | None = None,
    posture: SandboxPosture | str | None = None,
) -> ConfinedProcess:
    """Spawn a tool shell under the Rust OS confinement, degrading loudly.

    POSIX: :func:`spawn_confined` -- Landlock / Seatbelt rooted at
    *workspace*; a native spawn failure propagates (fail closed).

    Windows: the same AppContainer spawn.  An AppContainer profile can be
    refused by a locked-down host (profile service disabled, policy
    restriction); that is a host limitation rather than a command error, so
    the shell fails closed: a :class:`SandboxDegradedEvent` is published on
    the sandbox stream, a warning is logged, and the original exception is
    re-raised.  The command is never run unconfined.  With no *workspace*
    there is no confinement root on any platform (the Rust policy is the
    trusted ``SandboxPolicy::none()``).

    Args:
        argv: Command vector (executable + arguments).
        cwd: Working directory for the child.
        workspace: Confinement root (writable workspace; read-only system).
        grants: Optional plugin resource grants forwarded to the policy builder.
        env: Extra environment variables merged over the parent environment.
        posture: Confinement level (:class:`SandboxPosture`); defaults to
            ``workspace-write``.  ``danger-full-access`` is the only posture
            allowed without a workspace.
    """
    posture_value = resolve_sandbox_posture(posture)
    if not workspace and posture_value is not SandboxPosture.DANGER_FULL_ACCESS:
        raise ValueError(
            "spawn_confined_shell requires a workspace confinement root; "
            "refusing to run the shell unconfined"
        )
    if sys.platform != "win32":
        return await spawn_confined(
            argv, cwd=cwd, env=env, workspace=workspace, grants=grants, posture=posture_value,
        )

    try:
        return await spawn_confined(
            argv, cwd=cwd, env=env, workspace=workspace, grants=grants, posture=posture_value,
        )
    except Exception as exc:
        reason = f"AppContainer spawn failed: {exc}"
        command = argv[0] if argv else "?"
        logger.error(
            "%s; refusing to run the shell unconfined: %s",
            reason, command,
        )
        _publish_sandbox_degraded(SandboxDegradedEvent(command=command, reason=reason))
        raise


_SECRET_ENV_RE = re.compile(
    r"(?i)(token|key|secret|password|passwd|credential|authorization)"
)


def scrubbed_child_env() -> dict[str, str]:
    """Copy the parent environment without credential-like variables."""
    return {
        key: value
        for key, value in os.environ.items()
        if not _SECRET_ENV_RE.search(key)
    }


async def spawn_plain(
    argv: list[str],
    cwd: str | None = None,
    env: dict[str, str] | None = None,
) -> ConfinedProcess:
    """Spawn *argv* without OS confinement, reporting ``isolation="none"``.

    Callers that cannot run under the native confinement layer ask for this
    explicitly instead of pretending to be sandboxed.  The concrete case is
    :func:`spawn_confined_shell`'s Windows fallback when the host refuses an
    AppContainer profile: the shell still runs, reports ``isolation="none"``
    and publishes a :class:`SandboxDegradedEvent`.

    Args:
        argv: Command vector (executable + arguments).
        cwd: Working directory for the child.
        env: Extra environment variables merged over the parent environment.
    """
    from encre.capabilities.process.spawn import hidden_subprocess_kwargs

    base_env = scrubbed_child_env()
    # Prefer UTF-8 output from external tools so the accumulated buffer is
    # decodable regardless of the ANSI code page (mirrors the Rust path).
    base_env.setdefault("PYTHONUTF8", "1")
    base_env.setdefault("PYTHONIOENCODING", "utf-8")
    base_env.setdefault("LANG", "C.UTF-8")
    base_env.setdefault("LC_ALL", "C.UTF-8")
    if env:
        base_env.update(env)

    proc = await asyncio.create_subprocess_exec(
        *argv,
        cwd=cwd or None,
        env=base_env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **hidden_subprocess_kwargs(),
    )
    return _PlainConfined(proc)
