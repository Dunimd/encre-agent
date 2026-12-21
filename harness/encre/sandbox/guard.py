#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

"""Runtime sandbox guard: the Python-side kernel of the Docker model.

Static rules (``harness/tools/arch_check.py``) stop a bypass from being
*merged*; this module stops one from *running*.  It installs a
:func:`sys.addaudithook` hook -- which cannot be removed once installed --
and decides every raw capability operation the interpreter reports:

===============  ==========================================================
Disk             ``open`` for write, ``os.remove``/``rename``/``replace``/
                 ``link``/``symlink``/``chmod``/``truncate`` outside the
                 mounted writable roots (:mod:`encre.capabilities.fs`).
Network          ``socket.connect``/``connect_ex``/``sendto`` outside the
                 egress policy (:mod:`encre.capabilities.net`).
Process          ``subprocess.Popen``, ``os.system``, ``os.exec*``,
                 ``os.spawn*``, ``os.posix_spawn``, ``pty.spawn``.
Hardware/kernel  ``ctypes.dlopen``/``dlsym``/``call_function``, ``mmap``,
                 ``winreg`` mutations, device-path opens.
===============  ==========================================================

Attribution is by call stack, not by the immediate caller: an operation is
permitted when **any** frame in the stack belongs to a module granted that
capability.  That is what makes the seams hold for library-mediated I/O
(``httpx`` -> ``socket``, ``logging`` -> ``open``): the seam's own frame is
still on the stack.  Plugin code has no granted frame, so its only route is
the SDK -- which delegates to the seams and is therefore allowed.

The guard is off until :func:`activate` runs, so importing the harness for a
test does not change interpreter behaviour.  Once the agent runtime starts,
the policy is process-wide.
"""

from __future__ import annotations

import os
import sys
import threading
from dataclasses import dataclass, field
from typing import Any

from encre.capabilities import fs as _fs
from encre.capabilities import net as _net
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "CAPABILITY_GRANTS",
    "GuardPolicy",
    "SandboxGuard",
    "SandboxViolation",
    "Violation",
    "activate",
    "deactivate",
    "guard",
    "is_active",
]


class SandboxViolation(PermissionError):
    """Raised in the caller when the guard denies a raw operation."""


@dataclass(frozen=True, slots=True)
class Violation:
    """One denied operation, kept for diagnostics and tests."""

    capability: str
    target: str
    module: str
    event: str = ""

    def __str__(self) -> str:
        who = self.module or "<unknown>"
        return f"{self.capability} denied for {who}: {self.target}"


#: Capability grants, by module prefix.  This table is the sandbox's attack
#: surface: every entry is a module that may perform raw I/O without the
#: audit hook stopping it.  Keep it as short as the real seams allow --
#: ``encre.capabilities.*`` is the implementation, plugin-facing and product
#: code must not appear here.
CAPABILITY_GRANTS: dict[str, frozenset[str]] = {
    # The seams themselves.
    "encre.capabilities.fs": frozenset({"disk"}),
    "encre.capabilities.net": frozenset({"net"}),
    "encre.capabilities.process": frozenset({"exec"}),
    "encre.capabilities.host": frozenset({"device"}),
    "encre.sandbox": frozenset({"disk", "exec", "device"}),
    "encre.native_api": frozenset({"disk"}),
    "encre.network_policy_proxy": frozenset({"net"}),
    # Capability-transport implementations: each is the single owner of one
    # wire protocol, so it holds the capability it speaks.
    "encre.plugins.transport": frozenset({"net", "exec"}),
    "encre.plugins.signing": frozenset({"exec"}),
    "encre.tools._mcp_transport": frozenset({"net", "exec"}),
    "encre.computer.cdp": frozenset({"net"}),
    "encre.notebook.session": frozenset({"exec"}),
    "encre.telemetry.otlp": frozenset({"net"}),
    # Hardware probes: the one implementation of their device class.
    "encre.device.context.providers": frozenset({"device", "exec"}),
    "encre.memdir.observe": frozenset({"device"}),
    "encre.improve.evolution.tool_host": frozenset({"device"}),
    "encre.tools._encoding": frozenset({"device"}),
    "encre.gateway.status": frozenset({"device"}),
    # LLM provider transports: the wire layer for model backends.
    "encre.backends": frozenset({"net"}),
    # Bundled connector plugins: the single outbound wire adapter of each
    # messaging platform, so they hold ``net`` (never disk/exec/device).
    "ea_connector_*": frozenset({"net"}),
}

#: File events that mutate the filesystem, with the argument index of the path.
_PATH_EVENTS: dict[str, tuple[int, ...]] = {
    "os.remove": (0,),
    "os.rmdir": (0,),
    "os.mkdir": (0,),
    "os.rename": (0, 1),
    "os.replace": (0, 1),
    "os.link": (0, 1),
    "os.symlink": (0, 1),
    "os.chmod": (0,),
    "os.chown": (0,),
    "os.truncate": (0,),
    "os.utime": (0,),
    "shutil.copyfile": (0, 1),
    "shutil.copymode": (0, 1),
    "shutil.move": (0, 1),
    "shutil.rmtree": (0,),
}

#: Process-creation events.
_EXEC_EVENTS: tuple[str, ...] = (
    "subprocess.Popen",
    "os.system",
    "os.exec",
    "os.posix_spawn",
    "os.spawn",
    "os.startfile",
    "os.kill",
    "os.killpg",
    "pty.spawn",
)

#: Hardware / kernel-surface events.
_DEVICE_EVENTS: tuple[str, ...] = (
    "ctypes.dlopen",
    "ctypes.dlsym",
    "ctypes.call_function",
    "mmap.__new__",
    "winreg.OpenKey",
    "winreg.CreateKey",
    "winreg.SetValue",
)

#: Modules that must never be skipped while attributing a call.
_TRANSPARENT_PREFIXES: tuple[str, ...] = (
    "encre.sandbox.guard",
    "importlib.",
    "_frozen_importlib",
    "encodings.",
)

_WRITE_MODE_CHARS = frozenset("wax+")


@dataclass(frozen=True, slots=True)
class GuardPolicy:
    """The mounted world: writable roots, egress rules, allowed binds."""

    writable_roots: tuple[str, ...] = ()
    network_patterns: tuple[tuple[str, str], ...] = ()
    network_default: str = "deny"
    listen_hosts: tuple[str, ...] = ("127.0.0.1", "::1", "localhost")
    allowed_commands: tuple[str, ...] = ()

    def as_network_map(self) -> dict[str, str]:
        """The domain policy in the mapping form the engine expects."""
        return dict(self.network_patterns)


@dataclass
class _State:
    """Mutable guard state (the audit hook reads it without locks)."""

    policy: GuardPolicy | None = None
    violations: list[Violation] = field(default_factory=list)
    dropped: int = 0


_STATE = _State()
_STATE_LOCK = threading.RLock()
_HOOK_INSTALLED = False
_GRANT_CACHE: dict[str, frozenset[str]] = {}

#: Re-entrancy marker: a decision helper (path resolution, logging output)
#: must not re-enter the audit hook.
_AUDIT_LOCAL = threading.local()

#: Violations retained for diagnostics; older entries are dropped so a
#: misbehaving plugin cannot grow memory without bound.
_MAX_VIOLATIONS = 200


def _grant_for(module: str) -> frozenset[str]:
    """Capabilities granted to *module*, looked up by longest prefix."""
    cached = _GRANT_CACHE.get(module)
    if cached is not None:
        return cached
    grant: frozenset[str] = frozenset()
    best = -1
    for prefix, caps in CAPABILITY_GRANTS.items():
        if prefix.endswith("*"):
            matched = module.startswith(prefix[:-1]) and len(prefix) - 1 > best
        else:
            matched = (module == prefix or module.startswith(prefix + ".")) and len(prefix) > best
        if matched:
            grant, best = caps, len(prefix)
    if len(_GRANT_CACHE) < 4096:
        _GRANT_CACHE[module] = grant
    return grant


def _attributed_module(capability: str, limit: int = 96) -> str:
    """The nearest frame module without *capability*, for violation reports."""
    try:
        frame = sys._getframe(1)
    except ValueError:
        return ""
    depth = 0
    while frame is not None and depth < limit:
        module = str(frame.f_globals.get("__name__", ""))
        if module and not any(module == p or module.startswith(p + ".") for p in _TRANSPARENT_PREFIXES):
            if capability not in _grant_for(module):
                return module
        frame = frame.f_back
        depth += 1
    return ""


def _stack_has(capability: str, limit: int = 96) -> bool:
    """True when any non-transparent frame is granted *capability*."""
    try:
        frame = sys._getframe(1)
    except ValueError:
        return False
    depth = 0
    while frame is not None and depth < limit:
        module = str(frame.f_globals.get("__name__", ""))
        if module and not any(module == p or module.startswith(p + ".") for p in _TRANSPARENT_PREFIXES):
            if capability in _grant_for(module):
                return True
        frame = frame.f_back
        depth += 1
    return False


def _stack_matches(prefixes: tuple[str, ...], limit: int = 96) -> bool:
    """True when any frame belongs to a module with one of *prefixes*."""
    try:
        frame = sys._getframe(1)
    except ValueError:
        return False
    depth = 0
    while frame is not None and depth < limit:
        module = str(frame.f_globals.get("__name__", ""))
        if module and any(module == p or module.startswith(p + ".") for p in prefixes):
            return True
        frame = frame.f_back
        depth += 1
    return False


def _is_import_cache(path: Any) -> bool:
    """True for bytecode-cache writes performed by the import machinery.

    Only the import system may write ``.pyc``/``.pyo`` files, and only while
    it is importing.  A caller writing a ``.pyc`` payload on its own -- the
    obvious way to plant code that a later import would execute -- has no
    import frame and is denied like any other out-of-root write.
    """
    if not isinstance(path, (str, bytes)):
        return False
    text = os.fsdecode(path) if isinstance(path, bytes) else path
    if not text.endswith((".pyc", ".pyo")):
        return False
    return _stack_matches(("importlib", "_frozen_importlib"), limit=48)


def _deny(capability: str, target: str, event: str) -> None:
    """Record a violation and abort the operation."""
    module = _attributed_module(capability)
    violation = Violation(capability=capability, target=target, module=module, event=event)
    with _STATE_LOCK:
        if len(_STATE.violations) < _MAX_VIOLATIONS:
            _STATE.violations.append(violation)
        else:
            _STATE.dropped += 1
    logger.warning("[sandbox.guard] {}", violation)
    raise SandboxViolation(str(violation))


# ----------------------------------------------------------------------
# Decision helpers (also used directly by tests)
# ----------------------------------------------------------------------

def _mode_writes(mode: Any, flags: Any) -> bool:
    """True when an ``open`` event intends to modify the file."""
    if isinstance(mode, str) and any(ch in _WRITE_MODE_CHARS for ch in mode):
        return True
    if isinstance(flags, int):
        write_flags = (
            getattr(os, "O_WRONLY", 0)
            | getattr(os, "O_RDWR", 0)
            | getattr(os, "O_CREAT", 0)
            | getattr(os, "O_TRUNC", 0)
            | getattr(os, "O_APPEND", 0)
        )
        if flags & write_flags:
            return True
    return False


def _check_disk(path: Any, event: str) -> None:
    """Enforce the writable-root mount for one path."""
    if path is None or isinstance(path, int):
        return
    text = path if isinstance(path, (str, bytes)) else os.fspath(path)
    if isinstance(text, bytes):
        text = os.fsdecode(text)
    text = str(text)
    if not text:
        return
    if _stack_has("disk"):
        return
    try:
        _fs.confine(text)
    except _fs.FsDenied as exc:
        _deny("disk", str(exc), event)


def _check_exec(argv: Any, event: str) -> None:
    """Enforce process creation."""
    if _stack_has("exec"):
        return
    policy = _STATE.policy
    text = argv if isinstance(argv, str) else " ".join(str(a) for a in (argv or ()))
    if policy is not None and policy.allowed_commands:
        lowered = text.lower()
        if any(lowered.startswith(cmd.lower()) for cmd in policy.allowed_commands):
            return
    _deny("exec", text, event)


def _check_net(address: Any, event: str) -> None:
    """Enforce the egress policy for a raw socket operation."""
    if _stack_has("net"):
        return
    if isinstance(address, tuple) and address:
        host, port = address[0], address[1] if len(address) > 1 else None
        if _net.egress_allowed(host, port):
            return
        _deny("net", f"{host}:{port}", event)
        return
    _deny("net", str(address), event)


def _check_bind(address: Any, event: str) -> None:
    """Enforce the listener host allowlist for raw ``socket.bind``."""
    if _stack_has("net"):
        return
    host = address[0] if isinstance(address, tuple) and address else address
    if _net.listener_allowed(str(host or "127.0.0.1")):
        return
    _deny("net", f"bind {host}", event)


def _check_device(target: Any, event: str) -> None:
    """Enforce the hardware/kernel-surface deny."""
    if _stack_has("device"):
        return
    _deny("device", str(target), event)


def _audit(event: str, args: tuple[Any, ...]) -> None:
    """The audit hook body: fast no-op while the sandbox is inactive."""
    if _STATE.policy is None:
        return
    depth = getattr(_AUDIT_LOCAL, "depth", 0)
    if depth:
        # A decision helper (path resolution, logging) triggered another
        # audit event: let it through rather than recursing forever.  The
        # outer operation is still judged on its own.
        return
    _AUDIT_LOCAL.depth = depth + 1
    try:
        if event == "open":
            path = args[0] if args else None
            mode = args[1] if len(args) > 1 else "r"
            flags = args[2] if len(args) > 2 else 0
            if _mode_writes(mode, flags) and not _is_import_cache(path):
                _check_disk(path, event)
            return
        if event in _PATH_EVENTS:
            for index in _PATH_EVENTS[event]:
                if index < len(args):
                    _check_disk(args[index], event)
            return
        if event in _EXEC_EVENTS:
            _check_exec(args[1] if event == "subprocess.Popen" and len(args) > 1 else args[0], event)
            return
        if event in ("socket.connect", "socket.connect_ex", "socket.sendto"):
            _check_net(args[1] if len(args) > 1 else None, event)
            return
        if event == "socket.bind":
            _check_bind(args[1] if len(args) > 1 else None, event)
            return
        if event in _DEVICE_EVENTS:
            _check_device(args[0] if args else "", event)
            return
    finally:
        _AUDIT_LOCAL.depth = depth


def _install_hook() -> None:
    """Install the process-wide audit hook exactly once."""
    global _HOOK_INSTALLED
    with _STATE_LOCK:
        if _HOOK_INSTALLED:
            return
        sys.addaudithook(_audit)
        _HOOK_INSTALLED = True
    logger.info("[sandbox.guard] audit hook installed")


# ----------------------------------------------------------------------
# Public control surface
# ----------------------------------------------------------------------

def activate(
    *,
    writable_roots: tuple[str, ...] | list[str] = (),
    network_patterns: dict[str, str] | None = None,
    network_default: str = "deny",
    listen_hosts: tuple[str, ...] | list[str] | None = None,
    allowed_commands: tuple[str, ...] | list[str] = (),
) -> GuardPolicy:
    """Mount the sandbox and start enforcing.

    Args:
        writable_roots: Directories the agent may write.  Empty keeps the
            defaults from :func:`encre.capabilities.fs.writable_roots`.
        network_patterns: Domain policy (glob -> allow/deny).
        network_default: Verdict for unmatched hosts; ``deny`` at runtime.
        listen_hosts: Hosts inbound adapters may bind.
        allowed_commands: Optional argv prefixes for process creation.

    Returns:
        The installed policy.
    """
    roots = tuple(str(p) for p in writable_roots)
    if roots:
        _fs.set_roots(roots)
    else:
        roots = _fs.writable_roots()
    _net.set_egress_policy(network_patterns or {}, network_default)
    if listen_hosts is not None:
        _net.set_listen_hosts({host: True for host in listen_hosts})
    policy = GuardPolicy(
        writable_roots=tuple(roots),
        network_patterns=tuple((network_patterns or {}).items()),
        network_default=network_default,
        listen_hosts=tuple(listen_hosts) if listen_hosts is not None else GuardPolicy.listen_hosts,
        allowed_commands=tuple(str(c) for c in allowed_commands),
    )
    with _STATE_LOCK:
        _STATE.policy = policy
        _STATE.violations.clear()
        _STATE.dropped = 0
    _install_hook()
    logger.info(
        "[sandbox.guard] active: roots={} network={} patterns={}",
        len(roots),
        network_default,
        len(policy.network_patterns),
    )
    return policy


def deactivate() -> None:
    """Stop enforcing.  The audit hook stays installed but becomes a no-op."""
    with _STATE_LOCK:
        _STATE.policy = None
    logger.info("[sandbox.guard] deactivated")


def is_active() -> bool:
    """True while a policy is mounted."""
    return _STATE.policy is not None


class SandboxGuard:
    """Read-only view of the installed sandbox, for status surfaces."""

    @property
    def policy(self) -> GuardPolicy | None:
        return _STATE.policy

    @property
    def active(self) -> bool:
        return _STATE.policy is not None

    def violations(self, limit: int = 50) -> tuple[Violation, ...]:
        """Recent denials, newest last."""
        with _STATE_LOCK:
            items = tuple(_STATE.violations)
        return items[-limit:]

    def dropped(self) -> int:
        """Denials that were not retained because the buffer was full."""
        return _STATE.dropped

    def summary(self) -> dict[str, Any]:
        """Compact status payload for the UI / CLI."""
        policy = _STATE.policy
        return {
            "active": policy is not None,
            "writable_roots": list(policy.writable_roots) if policy else [],
            "network_default": policy.network_default if policy else None,
            "network_patterns": len(policy.network_patterns) if policy else 0,
            "listen_hosts": list(policy.listen_hosts) if policy else [],
            "violations": len(_STATE.violations),
        }


#: Process-wide singleton.
guard = SandboxGuard()
