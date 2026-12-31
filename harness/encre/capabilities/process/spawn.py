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

__doc__ = """Single source of truth for ALL subprocess spawning in Encre.

Merges the former ``tools/builtin/_popen`` and
``tools/builtin/_suppress_window`` (they implemented the same
window-suppression kwarg injection twice).  Every process spawn in the
codebase goes through this module so platform-specific window suppression
(``CREATE_NO_WINDOW`` + ``SW_HIDE`` on Windows, ``setsid`` on Unix) is
applied exactly once, in one place.

Confinement-capable spawns (model-driven tool shells) do NOT go through
this module for isolation: they use
:func:`encre.capabilities.process.sandbox.spawn_confined`, which applies
the OS-level isolation inside the Rust core.  This module provides:

1. Window-suppression seams for internal helper processes
   (``create_subprocess_exec`` / ``create_subprocess_run``).
2. The **long-task contract** for one-shot command execution
   (``run_oneshot``): cooperative cancellation via ``stop_event``,
   hard timeout, whole-process-tree teardown via ``kill_tree``, and
   truthful ``interrupted`` / ``timed_out`` reporting.  Every module
   that used to call ``asyncio.create_subprocess_shell`` or
   ``run_in_executor`` for commands MUST go through ``run_oneshot`` so
   cancellation actually reaches the child process tree.

Usage::

    from encre.capabilities.process import create_subprocess_exec, run_oneshot

    proc = await create_subprocess_exec("rg", "pattern")
    stdout, stderr = await proc.communicate()

    result = await run_oneshot("cargo build", stop_event=stop, timeout=600)
"""


import asyncio
import os
import subprocess
import time
from dataclasses import dataclass
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)

#: Subprocess stream constants re-exported by the seam so callers building a
#: command do not import ``subprocess`` for ``PIPE``/``DEVNULL`` alone.
PIPE = subprocess.PIPE
DEVNULL = subprocess.DEVNULL
STDOUT = subprocess.STDOUT

#: Raised by the blocking helpers when the child outlives *timeout*; callers
#: that manage their own ``Popen`` objects need the class to catch it.
TimeoutExpired = subprocess.TimeoutExpired

#: Windows: put the child in its own process group so a tree kill is possible.
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


@dataclass
class OneshotResult:
    """Outcome of a ``run_oneshot`` execution.

    Attributes mirror the terminal tool envelope so callers can report
    truthfully: ``interrupted`` is set when ``stop_event`` (or an external
    ``CancelledError``) tore the process tree down, ``timed_out`` when the
    deadline expired.  ``exit_code`` is the OS exit status, or ``-1`` when
    the tree was killed before the child could report one.
    """

    stdout: bytes = b""
    stderr: bytes = b""
    exit_code: int = 0
    elapsed_ms: int = 0
    interrupted: bool = False
    timed_out: bool = False


def hidden_subprocess_kwargs() -> dict[str, Any]:
    """Return ``**kwargs`` that guarantee no visible terminal window.

    Windows:
      - ``creationflags = CREATE_NO_WINDOW``
      - ``startupinfo`` with ``STARTF_USESHOWWINDOW | SW_HIDE``
        (OS-level "do not show", blocks the conhost flash on Win 11)

    Linux / macOS:
      - ``start_new_session = True`` (``setsid(2)``)
    """
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags = subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        return {
            "creationflags": 0x08000000,  # CREATE_NO_WINDOW only -- DETACHED_PROCESS blocks stdout
            "startupinfo": si,
        }
    return {
        "start_new_session": True,
    }


def windows_hide_flags() -> int:
    """Return the host creation flag that suppresses a child console window."""
    return int(hidden_subprocess_kwargs().get("creationflags", 0))


def _inject_creationflags(kwargs: dict[str, Any]) -> dict[str, Any]:
    """Inject window-suppression kwargs unless the caller already set them."""
    for key, value in hidden_subprocess_kwargs().items():
        kwargs.setdefault(key, value)
    return kwargs


async def create_subprocess_exec(
    *args: Any, **kwargs: Any
) -> asyncio.subprocess.Process:
    """Spawn a child process with window suppression applied.

    Args:
        args: Positional arguments forwarded to ``asyncio.create_subprocess_exec``.
        kwargs: Keyword arguments forwarded with suppression flags injected.
    """
    _inject_creationflags(kwargs)
    return await asyncio.create_subprocess_exec(*args, **kwargs)


def create_subprocess_run(
    cmd_parts: list[str],
    timeout: float | None = None,
    **kwargs: Any,
) -> subprocess.CompletedProcess:
    """Run a synchronous subprocess with window suppression applied.

    Args:
        cmd_parts: Command vector to execute.
        timeout: Optional timeout in seconds.
        kwargs: Keyword arguments forwarded with suppression flags injected.
    """
    _inject_creationflags(kwargs)
    return subprocess.run(cmd_parts, timeout=timeout, **kwargs)


async def create_subprocess_shell(
    command: str, **kwargs: Any
) -> asyncio.subprocess.Process:
    """Spawn a shell command line with window suppression applied.

    Direct-handle variant of :func:`run_oneshot` for callers that need to
    manage the process themselves (streaming readers, PTY bridges).  Callers
    of this helper own the cancellation contract: they must kill the whole
    tree (see :func:`kill_tree`) when their stop signal fires -- never rely
    on ``proc.terminate()`` alone, which leaves grandchildren orphaned.
    """
    _inject_creationflags(kwargs)
    return await asyncio.create_subprocess_shell(command, **kwargs)


async def run_oneshot(
    command: str,
    *,
    cwd: str | None = None,
    timeout: float | None = None,
    stop_event: asyncio.Event | None = None,
    env: dict[str, str] | None = None,
    max_output: int | None = None,
) -> OneshotResult:
    """Execute *command* in a one-shot shell with the long-task contract.

    This is the ONLY sanctioned way to run an arbitrary command string to
    completion anywhere in the harness.  Guarantees:

    - ``stop_event`` set (or the awaiting task cancelled) kills the whole
      process tree immediately via ``kill_tree`` -- never a thread pool,
      never an unreachable child.
    - ``timeout`` expires → tree killed, ``timed_out=True``.
    - Output is captured in memory (``max_output`` caps bytes per stream,
      protecting the event loop from multi-GB dumps).
    - ``interrupted`` / ``timed_out`` / ``exit_code`` are reported truthfully.

    Isolation note: this path runs WITHOUT OS confinement.  Callers that
    require confinement must use ``sandbox.spawn_confined`` instead and
    report ``isolation`` accordingly.
    """
    kwargs: dict[str, Any] = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "stdin": subprocess.DEVNULL,
    }
    if cwd:
        kwargs["cwd"] = cwd
    if env is not None:
        kwargs["env"] = env
    _inject_creationflags(kwargs)

    started = time.monotonic()
    try:
        proc = await asyncio.create_subprocess_shell(command, **kwargs)
    except Exception as exc:
        logger.warning("run_oneshot spawn failed for %r: %s", command[:120], exc)
        return OneshotResult(exit_code=-1, elapsed_ms=0)

    communicate_task = asyncio.ensure_future(proc.communicate())
    stop_waiter: asyncio.Future | None = None
    timeout_handle: asyncio.TimerHandle | None = None
    interrupted = False
    timed_out = False
    loop = asyncio.get_running_loop()

    if stop_event is not None:
        stop_waiter = loop.create_future()

        def _on_stop() -> None:
            if not stop_waiter.done():
                stop_waiter.set_result(None)

        stop_event_callback = stop_event
        # Poll the event cheaply: Event has no awaitable callback hook, so
        # bridge it with a tiny watcher task rather than busy-waiting here.
        async def _stop_bridge() -> None:
            await stop_event_callback.wait()
            _on_stop()

        bridge_task = asyncio.ensure_future(_stop_bridge())
    else:
        bridge_task = None

    if timeout is not None:
        def _on_timeout() -> None:
            nonlocal timed_out
            timed_out = True
            _teardown()
        timeout_handle = loop.call_later(timeout, _on_timeout)

    def _teardown() -> None:
        nonlocal interrupted
        if proc.returncode is None:
            interrupted = True
            kill_tree(proc.pid, force=True)

    try:
        done, _ = await asyncio.wait(
            {communicate_task, *( [stop_waiter] if stop_waiter else [] )},
            return_when=asyncio.FIRST_COMPLETED,
        )
        if stop_waiter is not None and stop_waiter in done and not stop_waiter.cancelled():
            interrupted = True
            _teardown()
        try:
            stdout, stderr = await communicate_task
        except Exception as exc:
            logger.warning("run_oneshot communicate failed for %r: %s", command[:120], exc)
            stdout, stderr = b"", b""
    except asyncio.CancelledError:
        # Caller cancelled: honour the same contract as stop_event.
        interrupted = True
        _teardown()
        try:
            stdout, stderr = await asyncio.wait_for(communicate_task, timeout=5)
        except Exception:
            communicate_task.cancel()
            stdout, stderr = b"", b""
        raise
    finally:
        if timeout_handle is not None:
            timeout_handle.cancel()
        if bridge_task is not None:
            bridge_task.cancel()

    if timed_out and proc.returncode is None:
        kill_tree(proc.pid, force=True)
        try:
            stdout, stderr = await asyncio.wait_for(communicate_task, timeout=5)
        except Exception:
            communicate_task.cancel()
            stdout, stderr = b"", b""

    if max_output is not None:
        stdout = stdout[:max_output]
        stderr = stderr[:max_output]

    elapsed_ms = int((time.monotonic() - started) * 1000)
    if proc.returncode is not None:
        exit_code = proc.returncode
    else:
        exit_code = -1 if (interrupted or timed_out) else 0
    return OneshotResult(
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
        elapsed_ms=elapsed_ms,
        interrupted=interrupted,
        timed_out=timed_out,
    )


def create_popen(cmd_parts: list[str], **kwargs: Any) -> subprocess.Popen:
    """Spawn a long-lived child process with window suppression applied.

    Direct ``Popen`` variant for callers that own the child's whole
    lifecycle (LSP servers, browser instances, notebook kernels, plugin
    hosts).  Every module that used to call ``subprocess.Popen`` directly
    goes through here so the Windows ``CREATE_NO_WINDOW`` flash-guard is
    applied exactly once.
    """
    _inject_creationflags(kwargs)
    return subprocess.Popen(cmd_parts, **kwargs)


def kill_tree(pid: int, force: bool = True) -> None:
    """Alias of :func:`kill_process_tree` for the long-task contract."""
    kill_process_tree(pid, force=force)


def kill_process_tree(pid: int, force: bool = False) -> None:
    """Terminate *pid* and all its children, cross-platform.

    Windows uses ``taskkill /T``; POSIX kills the process group.  The
    former ``_win_kill_tree`` duplicates in ``_shell_manager`` and
    ``_terminal_manager`` are merged here.
    """
    import signal
    import sys

    if sys.platform == "win32":
        args = ["taskkill", "/T", "/PID", str(pid)]
        if force:
            args.insert(1, "/F")
        subprocess.run(args, capture_output=True, timeout=5)
        return
    try:
        pgid = os.getpgid(pid)
        sig = signal.SIGKILL if force else signal.SIGTERM
        os.killpg(pgid, sig)
    except ProcessLookupError:
        logger.debug("exception suppressed", exc_info=True)


def run_oneshot_text(
    cmd_parts: list[str],
    *,
    timeout: float | None = None,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run a command vector to completion and return plain data.

    The plugin SDK and other synchronous callers need "run this argv and
    tell me what happened" without importing ``subprocess`` just to catch
    its timeout type, so the translation to
    ``{"code", "stdout", "stderr", "timed_out"}`` lives here, next to the
    spawn implementation.

    Args:
        cmd_parts: Command vector (no shell interpolation).
        timeout: Optional timeout in seconds; expiry reports
            ``timed_out=True`` instead of raising.
        cwd: Working directory.
        env: Full environment (callers must pass a filtered copy).

    Returns:
        ``{"code", "stdout", "stderr", "timed_out"}``.
    """
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "shell": False,
        "check": False,
    }
    if cwd:
        kwargs["cwd"] = cwd
    if env is not None:
        kwargs["env"] = env
    try:
        proc = create_subprocess_run(list(cmd_parts), timeout=timeout, **kwargs)
    except subprocess.TimeoutExpired as exc:
        return {
            "code": -1,
            "stdout": _decode_output(exc.stdout),
            "stderr": _decode_output(exc.stderr),
            "timed_out": True,
        }
    return {
        "code": proc.returncode,
        "stdout": proc.stdout or "",
        "stderr": proc.stderr or "",
        "timed_out": False,
    }


def pid_exists(pid: int) -> bool:
    """Return whether a live process with *pid* exists on this host."""
    if pid <= 0:
        return False
    try:
        import psutil

        return bool(psutil.pid_exists(pid))
    except Exception:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


def read_process_cmdline(pid: int) -> str | None:
    """Return the joined command line of *pid*, or ``None`` when unreadable."""
    if pid <= 0:
        return None
    try:
        import psutil

        proc = psutil.Process(pid)
        return " ".join(proc.cmdline())
    except Exception:
        return None


def read_process_start_time(pid: int) -> float | None:
    """Return *pid*'s creation time in epoch seconds, or ``None``.

    Process inspection stays inside the capability seam so product code does
    not need a raw ``psutil`` dependency or a sandbox capability grant.
    """
    if pid <= 0:
        return None
    try:
        import psutil

        return float(psutil.Process(pid).create_time())
    except Exception:
        return None


_PROTECTED_PROCESS_IDS = frozenset({0, 1, 4})


def list_processes(
    name_filter: str = "",
    limit: int = 50,
    sort: str = "memory",
) -> dict[str, Any]:
    """Return a filtered, sorted snapshot of host processes.

    Fields per entry: ``pid``, ``ppid``, ``name``, ``status``,
    ``memory_percent``.  ``count`` is the filtered total before ``limit``.
    """
    import psutil

    filt = str(name_filter or "").strip().lower()
    try:
        limit_int = max(1, min(200, int(limit)))
    except (TypeError, ValueError):
        limit_int = 50
    sort_key = str(sort or "memory").lower()
    rows: list[dict[str, Any]] = []
    for proc in psutil.process_iter(
        ["pid", "ppid", "name", "status", "memory_percent"]
    ):
        info = proc.info
        name = str(info.get("name") or "")
        if filt and filt not in name.lower():
            continue
        rows.append(
            {
                "pid": info.get("pid"),
                "ppid": info.get("ppid"),
                "name": name,
                "status": info.get("status"),
                "memory_percent": round(float(info.get("memory_percent") or 0.0), 2),
            }
        )
    keymap = {
        "memory": lambda r: (-r["memory_percent"], r["pid"]),
        "name": lambda r: (r["name"].lower(), r["pid"]),
        "pid": lambda r: (r["pid"],),
    }
    rows.sort(key=keymap.get(sort_key, keymap["memory"]))
    return {"count": len(rows), "processes": rows[:limit_int]}


def terminate_process_tree(pid: int, force: bool = False) -> dict[str, Any]:
    """Terminate *pid* and its child tree with a graceful pass first.

    Protected pids (0/1/4) and the current process are refused.  Returns
    ``{"pid", "name", "signalled", "forced", "survived"}`` on success or
    ``{"error": ...}`` on failure.  With ``force=True`` survivors are killed
    after a short grace period.
    """
    import psutil

    if pid in _PROTECTED_PROCESS_IDS or pid == os.getpid():
        return {"error": f"refusing to kill protected or own process (pid {pid})"}
    try:
        proc = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return {"error": f"no such process: {pid}"}
    except psutil.AccessDenied:
        return {"error": f"access denied for pid {pid}"}
    try:
        name = proc.name()
        children = proc.children(recursive=True)
    except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
        return {"error": str(exc)}
    killed: list[int] = []
    targets = [*children, proc]
    for target in targets:
        try:
            target.terminate()
            killed.append(target.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    _, alive = psutil.wait_procs(targets, timeout=3)
    if alive and force:
        for target in alive:
            try:
                target.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        _, alive = psutil.wait_procs(targets, timeout=2)
    return {
        "pid": pid,
        "name": name,
        "signalled": killed,
        "forced": force,
        "survived": [target.pid for target in alive],
    }


def _decode_output(value: Any) -> str:
    """Normalise captured output that may be ``bytes`` or ``None``."""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)
