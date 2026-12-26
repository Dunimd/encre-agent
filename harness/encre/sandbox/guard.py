#!/usr/bin/env python3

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

Attribution is by call stack, bounded by plugin-callback and RPC-dispatch
boundary frames: walking outward from the audited operation, a granted frame
(e.g. a capability seam) below the boundary permits the operation, and the
walk **stops** at the first transport / RPC dispatch boundary so plugin code
can never inherit ``net``/``exec`` grants from ``LocalTransport`` or from host
callers further up the stack.  Seam-mediated I/O (``fs.write_text``,
``net.request``) remains confined to the scope's ``use_roots`` /
``use_egress_policy`` ContextVars.

The guard is off until activated for a context.  Policy scopes are
ContextVar-local (:func:`use_policy` context manager, or token-scoped
:func:`activate`/:func:`deactivate`): activating never rewrites process-global
filesystem roots (:func:`encre.capabilities.fs.set_roots`) or process-global
network egress policy.  Host loopback (``127.0.0.1``/``localhost``/``::1``)
and local socketpair/IPC endpoints are never denied by an egress policy.

Child threads spawned while a policy is active are bound to the spawning
policy for their whole lifetime (each thread installs its own independent
``ExitStack`` scope so it can neither escape the sandbox by forking a thread
nor close the parent scope), and tasks submitted to ``ThreadPoolExecutor``
(including pre-warmed pools, ``run_in_executor`` and ``asyncio.to_thread``)
run inside their own per-task policy scope that restores worker state on
completion.  Inside an active policy, reads and directory listings of host
credential stores and private keys (``.ssh``/``.aws``/``.gnupg``/``.kube``/
``.azure``, ``.docker/config.json``, ``.env``, ``id_rsa``/``id_ed25519``,
``*.key``) outside the plugin's own root are denied as ``read`` violations,
including via symlink and hardlink aliases.  Capability attribution trusts
only verified ``sys.modules`` frames, never a spoofed ``__name__`` global.
"""

from __future__ import annotations

import contextlib
import contextvars
import ipaddress
import os
import sys
import threading
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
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
    "use_policy",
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
    # Hardware probes: the one implementation of their device class.
    "encre.device.context.providers": frozenset({"device", "exec"}),
    "encre.memdir.observe": frozenset({"device"}),
    "encre.improve.evolution.tool_host": frozenset({"device"}),
    "encre.capabilities._encoding": frozenset({"device"}),
    "encre_agent.gateway.status": frozenset({"device"}),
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
    "shutil.copyfile": (1,),
    "shutil.copymode": (1,),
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
    "winreg.DeleteKey",
    "winreg.DeleteValue",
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
    plugin_root: str = ""

    def as_network_map(self) -> dict[str, str]:
        """The domain policy in the mapping form the engine expects."""
        return dict(self.network_patterns)


@dataclass
class _State:
    """Mutable guard diagnostics (policy itself lives in ContextVars)."""

    violations: list[Violation] = field(default_factory=list)
    dropped: int = 0


_STATE = _State()
_STATE_LOCK = threading.RLock()
_HOOK_INSTALLED = False
_GRANT_CACHE: dict[str, frozenset[str]] = {}
_MRO_NAMES_CACHE: dict[type[Any], frozenset[str]] = {}

@dataclass(frozen=True, slots=True)
class _ScopeEntry:
    """One active policy scope owned by its ``ExitStack`` (identity-keyed)."""

    policy: GuardPolicy
    stack: contextlib.ExitStack


#: Context-local active policy (None = audit hook is a no-op in this context).
_POLICY_VAR: contextvars.ContextVar[GuardPolicy | None] = contextvars.ContextVar(
    "encre_sandbox_guard_policy", default=None
)
#: All active policy scopes (rebound, never mutated).  ``use_policy`` and
#: ``activate`` track ownership separately so neither can pop the other's scope.
_SCOPE_STACK: contextvars.ContextVar[tuple[_ScopeEntry, ...]] = contextvars.ContextVar(
    "encre_sandbox_guard_scope_stack", default=()
)
_MANUAL_STACKS: contextvars.ContextVar[tuple[contextlib.ExitStack, ...]] = contextvars.ContextVar(
    "encre_sandbox_guard_manual_stacks", default=()
)

#: Frame local/global marker declaring a hard plugin-call boundary.
_BOUNDARY_MARKER = "__encre_sandbox_boundary__"

#: In-process plugin-callback trampolines: neither their own module grants nor
#: host callers above them may be attributed to the invoked plugin code.
_TRANSPORT_PREFIXES: tuple[str, ...] = (
    "encre.plugins.transport",
    "encre.plugins._transport_part",
    "encre.plugins._worker",
)
_CALLBACK_ENTRY_NAMES = frozenset({
    "execute_tool", "get_tool_metas", "get_skill_metas", "get_hook_metas",
    "get_tools", "get_skills", "get_hooks", "_handle_method", "_call_tool",
    "_invoke_tool", "_invoke_plugin", "_dispatch_plugin",
})
_LOCAL_CALLBACK_NAMES = _CALLBACK_ENTRY_NAMES | {"activate", "deactivate"}
_WORKER_CALLBACK_NAMES = _CALLBACK_ENTRY_NAMES | {"main"}

#: Transport wire / RPC dispatch frames: own grants below them still apply,
#: but attribution never walks up to host callers above them.
_RPC_DISPATCH_NAMES = frozenset({
    "_rpc", "_rpc_locked", "call_rpc", "_post", "call_tool", "dispatch",
    "_dispatch", "handle_request", "_handle_message", "_handle_rpc",
})
_BRIDGE_MODULE_PREFIX = "encre.pluginapi"
_BRIDGE_ENTRY_NAMES = frozenset({
    "dispatch", "_dispatch", "bridge_call", "call_plugin", "invoke_plugin", "handle_rpc",
})

_LOOPBACK_HOSTNAMES = frozenset({"127.0.0.1", "::1", "localhost"})
_DEFAULT_LISTEN_HOSTS: tuple[str, ...] = ("127.0.0.1", "::1", "localhost")

#: Re-entrancy marker: a decision helper (path resolution, logging output)
#: must not re-enter the audit hook.
_AUDIT_LOCAL = threading.local()

#: Original ``Thread.start`` captured at import time, wrapped once on install.
_ORIGINAL_THREAD_START = threading.Thread.start
_THREAD_HOOK_INSTALLED = False
_THREAD_WRAP_FLAG = "_encre_sandbox_policy_bound"

#: ``ThreadPoolExecutor.submit`` wrapper covering pre-warmed worker pools,
#: ``loop.run_in_executor`` and ``asyncio.to_thread``.
_ORIGINAL_POOL_SUBMIT = ThreadPoolExecutor.submit
_POOL_HOOK_INSTALLED = False
_POOL_WRAP_FLAG = "_encre_sandbox_policy_pool_bound"

#: Verified frame-module attribution caches (code -> (globals, module)).
_FRAME_MOD_CACHE: dict[Any, tuple[Any, str]] = {}
_REALPATH_CACHE: dict[str, str] = {}

#: Host credential directories and files plugins must not read outside their
#: own plugin root.  Public CA bundles (``cacert.pem``/``cert.pem``) and public
#: ``.pub`` keys are deliberately excluded so TLS and SSH clients still work.
_SECRET_DIR_NAMES = frozenset({".ssh", ".gnupg", ".aws", ".kube", ".azure"})
_SECRET_BASENAMES = frozenset({
    ".env",
    ".netrc",
    "_netrc",
    ".git-credentials",
    ".npmrc",
    ".pypirc",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "privatekey.pem",
    "private_key.pem",
    "privkey.pem",
    "application_default_credentials.json",
    "accesstokens.json",
    "hmac_secret",
})
#: ``(st_dev, st_ino)`` identities of real host credential files, catching
#: hardlinks placed inside otherwise innocuous paths (realpath cannot).
_SECRET_INODES: set[tuple[int, int]] = set()
_SECRET_INODES_SCANNED = False
_ENV_BENIGN_SUFFIXES = (".example", ".sample", ".template", ".dist")
_KEY_FILE_SUFFIXES = (".key", ".p12", ".pfx")
_ID_KEY_PREFIXES = ("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa")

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


def _is_transparent(module: str) -> bool:
    return bool(module) and any(
        module == p or module.startswith(p + ".") for p in _TRANSPARENT_PREFIXES
    )


def _module_matches(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(prefix + ".")


def _mro_class_names(obj: Any) -> frozenset[str]:
    """Return cached class-name set of *obj*'s MRO (mixin-extraction safe)."""
    if obj is None:
        return frozenset()
    cls = type(obj)
    cached = _MRO_NAMES_CACHE.get(cls)
    if cached is None:
        cached = frozenset(c.__name__ for c in cls.__mro__)
        if len(_MRO_NAMES_CACHE) < 2048:
            _MRO_NAMES_CACHE[cls] = cached
    return cached


def _cached_realpath(path: str) -> str:
    if not path:
        return ""
    cached = _REALPATH_CACHE.get(path)
    if cached is not None:
        return cached
    try:
        real = os.path.normcase(os.path.realpath(path))
    except (OSError, ValueError):
        real = ""
    if len(_REALPATH_CACHE) >= 8192:
        _REALPATH_CACHE.clear()
    _REALPATH_CACHE[path] = real
    return real


def _module_for_frame(frame: Any) -> str:
    """Verified module name for *frame* (``""`` when unverifiable).

    ``f_globals["__name__"]`` and ``co_filename`` can both be forged with
    ``exec``/``compile``.  A frame earns its module's capability grants only
    when ``sys.modules[name].__dict__ is frame.f_globals`` and the module's
    ``__file__`` matches ``co_filename``; anonymous ``exec`` namespaces and
    forged filenames get no grant at all.
    """
    code = frame.f_code
    globals_dict = frame.f_globals
    cached = _FRAME_MOD_CACHE.get(code)
    if cached is not None and cached[0] is globals_dict:
        return cached[1]
    name = globals_dict.get("__name__")
    result = ""
    if isinstance(name, str) and name:
        co_file = str(getattr(code, "co_filename", "") or "")
        mod = sys.modules.get(name)
        if co_file and mod is not None and getattr(mod, "__dict__", None) is globals_dict:
            mod_file = getattr(mod, "__file__", None)
            if co_file.startswith("<frozen "):
                if (
                    co_file == f"<frozen {getattr(mod, '__name__', '')}>"
                    and type(getattr(mod, "__loader__", None)).__name__ == "FrozenImporter"
                ):
                    result = name
            elif mod_file and not co_file.startswith("<"):
                mod_file_str = str(mod_file)
                if not mod_file_str.startswith("<") and _cached_realpath(mod_file_str) and _cached_realpath(mod_file_str) == _cached_realpath(co_file):
                    result = name
    if len(_FRAME_MOD_CACHE) >= 4096:
        _FRAME_MOD_CACHE.clear()
    _FRAME_MOD_CACHE[code] = (globals_dict, result)
    return result


def _boundary_kind(frame: Any) -> str:
    """Return ``""`` (ordinary), ``"pre"`` (stop before grant) or ``"post"`` (stop after grant)."""
    if frame.f_locals.get(_BOUNDARY_MARKER) or frame.f_globals.get(_BOUNDARY_MARKER):
        return "post"
    module = _module_for_frame(frame)
    if not module:
        return ""
    code = frame.f_code
    name = code.co_name
    qualname = getattr(code, "co_qualname", name)
    # ``LocalTransport`` methods may live on its private mixin in
    # ``_transport_part`` (mixin split), so identify ``self`` via MRO names as
    # well as module/qualname so callback boundaries never lose recognition.
    self_names = _mro_class_names(frame.f_locals.get("self"))
    is_local_transport = "LocalTransport" in self_names or (
        qualname.startswith("LocalTransport.")
        and any(_module_matches(module, p) for p in _TRANSPORT_PREFIXES)
    )
    if is_local_transport and name in _LOCAL_CALLBACK_NAMES:
        return "pre"
    if any(_module_matches(module, p) for p in _TRANSPORT_PREFIXES):
        if module.startswith("encre.plugins._worker") and name in _WORKER_CALLBACK_NAMES:
            return "pre"
        if name in _RPC_DISPATCH_NAMES or name in _CALLBACK_ENTRY_NAMES:
            return "post"
    if _module_matches(module, _BRIDGE_MODULE_PREFIX) and name in _BRIDGE_ENTRY_NAMES:
        return "post"
    return ""


def _attributed_module(capability: str, limit: int = 96) -> str:
    """The nearest frame module without *capability*, bounded by dispatch boundaries."""
    try:
        frame = sys._getframe(1)
    except ValueError:
        return ""
    depth = 0
    last_module = ""
    while frame is not None and depth < limit:
        kind = _boundary_kind(frame)
        if kind == "pre":
            return last_module
        module = _module_for_frame(frame)
        if module and not _is_transparent(module):
            last_module = module
            if capability not in _grant_for(module):
                return module
        if kind == "post":
            return last_module
        frame = frame.f_back
        depth += 1
    return last_module


def _stack_has(capability: str, limit: int = 96) -> bool:
    """True when a frame below the nearest dispatch boundary grants *capability*."""
    try:
        frame = sys._getframe(1)
    except ValueError:
        return False
    depth = 0
    while frame is not None and depth < limit:
        kind = _boundary_kind(frame)
        if kind == "pre":
            return False
        module = _module_for_frame(frame)
        if module and not _is_transparent(module):
            if capability in _grant_for(module):
                return True
        if kind == "post":
            return False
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
        module = _module_for_frame(frame)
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


def _is_loopback_host(host: Any) -> bool:
    """True for loopback hostnames / IP literals (never killed by egress policy)."""
    text = str(host or "").strip().strip("[]").lower()
    if not text:
        return False
    if text in _LOOPBACK_HOSTNAMES or text.endswith(".localhost"):
        return True
    if text.startswith("::ffff:"):
        text = text[len("::ffff:"):]
    try:
        return ipaddress.ip_address(text).is_loopback
    except ValueError:
        return False


def _is_local_ipc_address(address: Any) -> bool:
    """True for non-(host, port) socket addresses (AF_UNIX / pipes / unnamed socketpair)."""
    if address is None:
        return True
    if isinstance(address, tuple):
        return not (
            len(address) >= 2
            and isinstance(address[0], str)
            and isinstance(address[1], int)
        )
    # AF_UNIX filesystem path or abstract namespace bytes: local IPC, not IP egress.
    return isinstance(address, (str, bytes))


def _check_disk(path: Any, event: str) -> None:
    """Enforce the writable-root mount for one path (scope ContextVar roots)."""
    if path is None or isinstance(path, int):
        return
    text = path if isinstance(path, (str, bytes)) else os.fspath(path)
    if isinstance(text, bytes):
        text = os.fsdecode(text)
    text = str(text)
    if not text:
        return
    # Disk writes always go through the mount-table confinement check; stack
    # membership never bypasses the writable roots / plugin root mount.
    policy = _POLICY_VAR.get()
    if policy is not None:
        reason = _fs.protected_plugin_write_reason(text)
        if reason:
            _deny("disk", f"{reason}: {text}", event)
    try:
        if policy is not None:
            _fs.confine(
                text,
                root=policy.plugin_root or None,
                roots=policy.writable_roots,
            )
        else:
            _fs.confine(text, roots=_fs.writable_roots())
    except _fs.FsDenied as exc:
        _deny("disk", str(exc), event)


def _check_exec(argv: Any, event: str) -> None:
    """Enforce process creation."""
    if _stack_has("exec"):
        return
    policy = _POLICY_VAR.get()
    text = argv if isinstance(argv, str) else " ".join(str(a) for a in (argv or ()))
    if policy is not None and policy.allowed_commands:
        lowered = text.lower()
        if any(lowered.startswith(cmd.lower()) for cmd in policy.allowed_commands):
            return
    _deny("exec", text, event)


def _check_net(address: Any, event: str) -> None:
    """Enforce the egress policy for a raw socket operation (loopback always allowed)."""
    if _is_local_ipc_address(address):
        return
    host, port = address[0], address[1]
    # Host loopback and local IPC never fall victim to plugin egress policy.
    if _is_loopback_host(host):
        return
    if _stack_has("net"):
        return
    if _net.egress_allowed(host, port):
        return
    _deny("net", f"{host}:{port}", event)


def _check_bind(address: Any, event: str) -> None:
    """Enforce the listener host allowlist for raw ``socket.bind``."""
    if _is_local_ipc_address(address):
        return
    host = address[0]
    if _is_loopback_host(host):
        return
    if _stack_has("net"):
        return
    if _net.listener_allowed(str(host)):
        return
    _deny("net", f"bind {host}", event)


def _check_device(target: Any, event: str) -> None:
    """Enforce the hardware/kernel-surface deny."""
    if _stack_has("device"):
        return
    _deny("device", str(target), event)


def _path_text(path: Any) -> str:
    if isinstance(path, bytes):
        return os.fsdecode(path)
    if isinstance(path, str):
        return path
    return os.fsdecode(os.fspath(path))


def _secret_folded_variants(raw: str) -> tuple[str, ...]:
    folded = _fs._normcase(os.path.normpath(raw))
    try:
        real = _fs._normcase(_fs._normalise(raw))
    except (OSError, ValueError):
        real = folded
    return (folded, real) if real != folded else (folded,)


def _matches_secret_folded(folded: str) -> bool:
    parts = [part.lower() for part in folded.split("/") if part]
    if not parts:
        return False
    for parent in parts[:-1]:
        if parent in _SECRET_DIR_NAMES:
            return True
    if len(parts) >= 2 and parts[-2] == ".docker" and parts[-1] == "config.json":
        return True
    name = parts[-1]
    if name in _SECRET_BASENAMES:
        return True
    if name.startswith(".env.") and not name.endswith(_ENV_BENIGN_SUFFIXES):
        return True
    if name.endswith(_KEY_FILE_SUFFIXES):
        return True
    if name.startswith(_ID_KEY_PREFIXES) and not name.endswith(".pub"):
        return True
    return False


#: Resolved real paths of credential files, fallback for filesystems with st_ino == 0.
_SECRET_REALPATHS: set[str] = set()


def _index_secret_inodes() -> None:
    """Snapshot host credential file inodes once (hardlink alias defence)."""
    global _SECRET_INODES_SCANNED
    if _SECRET_INODES_SCANNED:
        return
    _SECRET_INODES_SCANNED = True
    home = Path.home()

    def _record(path: str | os.PathLike[str]) -> None:
        try:
            st = os.stat(path)
        except OSError:
            return
        if st.st_ino:
            _SECRET_INODES.add((st.st_dev, st.st_ino))
        try:
            _SECRET_REALPATHS.add(_fs._normcase(os.path.realpath(path)))
        except (OSError, ValueError):
            return

    for dirname in sorted(_SECRET_DIR_NAMES | {".docker"}):
        try:
            with os.scandir(home / dirname) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                            continue
                    except OSError:
                        continue
                    _record(entry.path)
        except OSError:
            continue
    for filename in (".netrc", "_netrc", ".npmrc", ".git-credentials", ".pypirc"):
        _record(home / filename)


def _is_trust_store_path(path: Any) -> bool:
    """True for anything at or inside ``<data>/plugin_trust`` (resolved realpath)."""
    if path is None or isinstance(path, int) or not isinstance(path, (str, bytes, os.PathLike)):
        return False
    try:
        raw = os.fsdecode(os.fspath(path)).strip()
        if not raw or "\x00" in raw:
            return False
        folded = _fs._normcase(_fs._normalise(raw))
        trust_root = os.path.join(str(_fs.data_root()), "plugin_trust")
        folded_trust = _fs._normcase(_fs._normalise(trust_root))
    except (OSError, ValueError, TypeError):
        return False
    return folded == folded_trust or _fs._within(folded, folded_trust)


def _is_sensitive_secret_path(path: Any) -> bool:
    """True for credential-store paths / private keys (never public CA certs)."""
    if path is None or isinstance(path, int) or not isinstance(path, (str, bytes, os.PathLike)):
        return False
    raw = _path_text(path).strip()
    if not raw or "\x00" in raw:
        return False
    if _is_trust_store_path(raw):
        return True
    return any(_matches_secret_folded(variant) for variant in _secret_folded_variants(raw))


def _is_sensitive_secret_dir(path: Any) -> bool:
    """True when *path* itself names a credential directory (``.ssh`` etc.)."""
    if path is None or isinstance(path, int) or not isinstance(path, (str, bytes, os.PathLike)):
        return False
    raw = _path_text(path).strip()
    if not raw or "\x00" in raw:
        return False
    if _is_trust_store_path(raw):
        return True
    for variant in _secret_folded_variants(raw):
        base = variant.rstrip("/").rsplit("/", 1)[-1]
        if base in _SECRET_DIR_NAMES:
            return True
    return False


def _within_plugin_root(text: str, policy: GuardPolicy) -> bool:
    if not policy.plugin_root:
        return False
    real = _fs._normalise(text)
    return _fs._within(real, _fs._normalise(policy.plugin_root))


def _check_read(path: Any, event: str) -> None:
    """Deny plugin-scope reads of host credential files outside plugin root."""
    if path is None or isinstance(path, int):
        return
    # Host trust store is never a plugin's own credential, even if a caller
    # mistakenly pointed plugin_root at the host data directory.
    if _is_trust_store_path(path):
        _deny("read", _path_text(path), event)
        return
    policy = _POLICY_VAR.get()
    if _is_sensitive_secret_path(path):
        text = _path_text(path)
        if policy is not None and _within_plugin_root(text, policy):
            return
        _deny("read", text, event)
        return
    if _SECRET_INODES or _SECRET_REALPATHS:
        text = _path_text(path)
        try:
            st = os.stat(path)
        except (OSError, ValueError, TypeError):
            st = None
        if st is not None and st.st_ino and (st.st_dev, st.st_ino) in _SECRET_INODES:
            # A hardlink inside plugin_root still aliases the host secret inode.
            _deny("read", text, event)
        if _SECRET_REALPATHS:
            try:
                resolved = _fs._normcase(os.path.realpath(text))
            except (OSError, ValueError):
                return
            if resolved in _SECRET_REALPATHS:
                if policy is not None and _within_plugin_root(text, policy):
                    return
                _deny("read", text, event)


def _check_read_dir(path: Any, event: str) -> None:
    """Deny plugin-scope listing of host credential directories."""
    if path is None or isinstance(path, int):
        return
    if _is_trust_store_path(path):
        _deny("read", _path_text(path), event)
        return
    if not (_is_sensitive_secret_dir(path) or _is_sensitive_secret_path(path)):
        return
    text = _path_text(path)
    policy = _POLICY_VAR.get()
    if policy is not None and _within_plugin_root(text, policy):
        return
    _deny("read", text, event)


def _run_bound_to_policy(
    policy: GuardPolicy,
    run: Any,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> Any:
    """Run *run* inside an independent policy scope installed in this thread."""
    _SCOPE_STACK.set(())
    _MANUAL_STACKS.set(())
    stack = _push_policy(policy)
    try:
        return run(*args, **kwargs)
    finally:
        _pop_entry(stack)


def _guarded_thread_start(self: threading.Thread, *args: Any, **kwargs: Any) -> Any:
    """``Thread.start`` wrapper binding child threads to the active policy.

    CPython emits no audit event on ``Thread.start``, so binding happens here:
    the child thread executes ``run`` under a fresh policy ``ExitStack`` that
    never shares or closes its parent's scope.  A bare ``fs.use_roots`` scope
    without an active guard policy leaves thread behaviour unchanged.
    """
    policy = _POLICY_VAR.get()
    if policy is not None and not getattr(self, _THREAD_WRAP_FLAG, False):
        bound_run = self.run

        def _policy_run(*_args: Any, **_kwargs: Any) -> Any:
            return _run_bound_to_policy(policy, bound_run, _args, _kwargs)

        setattr(self, "run", _policy_run)
        setattr(self, _THREAD_WRAP_FLAG, True)
    return _ORIGINAL_THREAD_START(self, *args, **kwargs)


_WINAPI_WRITE_ACCESS = (
    0x40000000  # GENERIC_WRITE
    | 0x10000000  # GENERIC_ALL
    | 0x0002  # FILE_WRITE_DATA
    | 0x0004  # FILE_APPEND_DATA
    | 0x0100  # FILE_WRITE_ATTRIBUTES
    | 0x00010000  # DELETE
    | 0x00040000  # WRITE_DAC
    | 0x00080000  # WRITE_OWNER
)


def _winapi_createfile_writes(access: Any, disposition: Any) -> bool:
    """True when ``_winapi.CreateFile`` access/disposition writes or creates."""
    acc = access if isinstance(access, int) else 0
    disp = disposition if isinstance(disposition, int) else 0
    return bool(acc & _WINAPI_WRITE_ACCESS) or disp in (1, 2, 4, 5)


def _audit(event: str, args: tuple[Any, ...]) -> None:
    """The audit hook body: fast no-op unless a policy is active in this context."""
    if _POLICY_VAR.get() is None:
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
            if _mode_writes(mode, flags):
                if not _is_import_cache(path):
                    _check_disk(path, event)
            else:
                _check_read(path, event)
            return
        if event == "_winapi.CopyFile2":
            # shutil.copy2/copytree on Windows call CopyFile2 directly without
            # an ``open`` audit event: src is a read, dst is a write.
            _check_read(args[0] if args else None, event)
            _check_disk(args[1] if len(args) > 1 else None, event)
            return
        if event == "_winapi.CreateFile":
            # _winapi.CreateFile emits (path, access, share, disposition, flags)
            # and _winapi.WriteFile emits no audit event at all.
            path = args[0] if args else None
            access = args[1] if len(args) > 1 else 0
            disp = args[3] if len(args) > 3 else 0
            if _winapi_createfile_writes(access, disp):
                if not _is_import_cache(path):
                    _check_disk(path, event)
            else:
                _check_read(path, event)
            return
        if event == "_winapi.CreateJunction":
            # _winapi.CreateJunction(target_dir, junction_path).
            _check_read(args[0] if args else None, event)
            _check_read_dir(args[0] if args else None, event)
            _check_disk(args[1] if len(args) > 1 else None, event)
            return
        if event in _PATH_EVENTS:
            for index in _PATH_EVENTS[event]:
                if index < len(args):
                    _check_disk(args[index], event)
            return
        if event in ("os.listdir", "os.scandir"):
            _check_read_dir(args[0] if args else None, event)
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


def _guarded_pool_submit(
    self: ThreadPoolExecutor, fn: Any = None, *args: Any, **kwargs: Any
) -> Any:
    """``ThreadPoolExecutor.submit`` wrapper binding tasks to the active policy.

    Covers pre-warmed pools (whose worker threads started outside the plugin
    scope), ``loop.run_in_executor`` and ``asyncio.to_thread``.  Each task runs
    in its own independent policy scope and restores the worker's previous
    context on completion so later host tasks never inherit the plugin policy.
    """
    policy = _POLICY_VAR.get()
    if policy is None or not callable(fn) or getattr(fn, _POOL_WRAP_FLAG, False):
        return _ORIGINAL_POOL_SUBMIT(self, fn, *args, **kwargs)

    def _policy_task(*_args: Any, **_kwargs: Any) -> Any:
        return _run_bound_to_policy(policy, fn, _args, _kwargs)

    setattr(_policy_task, _POOL_WRAP_FLAG, True)
    return _ORIGINAL_POOL_SUBMIT(self, _policy_task, *args, **kwargs)


def _install_hook() -> None:
    """Install the process-wide audit hook and thread binder exactly once."""
    global _HOOK_INSTALLED, _THREAD_HOOK_INSTALLED, _POOL_HOOK_INSTALLED
    with _STATE_LOCK:
        if not _THREAD_HOOK_INSTALLED:
            threading.Thread.start = _guarded_thread_start  # type: ignore[method-assign]
            _THREAD_HOOK_INSTALLED = True
        if not _POOL_HOOK_INSTALLED:
            ThreadPoolExecutor.submit = _guarded_pool_submit  # type: ignore[method-assign]
            _POOL_HOOK_INSTALLED = True
        if not _SECRET_INODES_SCANNED:
            prev_depth = getattr(_AUDIT_LOCAL, "depth", 0)
            _AUDIT_LOCAL.depth = prev_depth + 1
            try:
                _index_secret_inodes()
            finally:
                _AUDIT_LOCAL.depth = prev_depth
        if _HOOK_INSTALLED:
            return
        sys.addaudithook(_audit)
        _HOOK_INSTALLED = True
    logger.info("[sandbox.guard] audit hook installed")


# ----------------------------------------------------------------------
# Public control surface
# ----------------------------------------------------------------------

def _make_policy(
    *,
    writable_roots: tuple[str, ...] | list[str] = (),
    network_patterns: Mapping[str, str] | None = None,
    network_default: str = "deny",
    listen_hosts: tuple[str, ...] | list[str] | None = None,
    allowed_commands: tuple[str, ...] | list[str] = (),
    plugin_root: str = "",
) -> GuardPolicy:
    roots = tuple(str(p) for p in writable_roots)
    if not roots:
        # Never fall back to process-global fs.writable_roots(): a plugin with
        # no write grant must not inherit ambient host mounts.  Nested scopes
        # inherit the outer guard scope's mounts (or stay empty).
        outer = _POLICY_VAR.get()
        if outer is not None:
            roots = tuple(outer.writable_roots)
        elif plugin_root:
            roots = (str(plugin_root),)
        else:
            roots = ()
    patterns = {str(k): str(v) for k, v in (network_patterns or {}).items()}
    listen = tuple(listen_hosts) if listen_hosts is not None else _DEFAULT_LISTEN_HOSTS
    default_v = network_default if network_default in ("allow", "deny") else "deny"
    return GuardPolicy(
        writable_roots=roots,
        network_patterns=tuple(patterns.items()),
        network_default=default_v,
        listen_hosts=listen,
        allowed_commands=tuple(str(c) for c in allowed_commands),
        plugin_root=str(plugin_root or ""),
    )


def _push_policy(policy: GuardPolicy) -> contextlib.ExitStack:
    stack = contextlib.ExitStack()
    try:
        stack.enter_context(_fs.use_roots(policy.writable_roots))
        stack.enter_context(
            _net.use_egress_policy(policy.as_network_map(), policy.network_default)
        )
        stack.enter_context(_net.use_listen_hosts(policy.listen_hosts))
        stack.enter_context(_policy_value_scope(policy))
    except BaseException:
        stack.close()
        raise
    _SCOPE_STACK.set((*_SCOPE_STACK.get(), _ScopeEntry(policy=policy, stack=stack)))
    return stack


@contextlib.contextmanager
def _policy_value_scope(policy: GuardPolicy) -> Iterator[None]:
    prev = _POLICY_VAR.get()
    _POLICY_VAR.set(policy)
    try:
        yield
    finally:
        with contextlib.suppress(ValueError):
            _POLICY_VAR.set(prev)


def _pop_entry(target: contextlib.ExitStack) -> None:
    entries = _SCOPE_STACK.get()
    remaining = tuple(entry for entry in entries if entry.stack is not target)
    _SCOPE_STACK.set(remaining)
    with contextlib.suppress(ValueError):
        target.close()
    # Effective policy is the innermost remaining scope (or None), never a
    # stale token left behind by a cross-context close.
    _POLICY_VAR.set(remaining[-1].policy if remaining else None)


def activate(
    *,
    writable_roots: tuple[str, ...] | list[str] = (),
    network_patterns: Mapping[str, str] | None = None,
    network_default: str = "deny",
    listen_hosts: tuple[str, ...] | list[str] | None = None,
    allowed_commands: tuple[str, ...] | list[str] = (),
    plugin_root: str = "",
) -> GuardPolicy:
    """Activate the sandbox in the **current context** (token-scoped).

    Never calls ``fs.set_roots`` or ``net.set_egress_policy``: writable roots
    and egress policy are bound through ContextVars for this context (and
    propagated to child asyncio tasks / ``asyncio.to_thread``), and restored
    by :func:`deactivate`.  For exception-safe scoping prefer :func:`use_policy`.

    Args:
        writable_roots: Directories the agent may write.  When empty, nested
            scopes inherit the outer guard policy's roots, otherwise only
            ``plugin_root`` (if set) is writable; never process-global roots.
        network_patterns: Domain policy (glob -> allow/deny).
        network_default: Verdict for unmatched hosts; ``deny`` at runtime.
        listen_hosts: Hosts inbound adapters may bind.
        allowed_commands: Optional argv prefixes for process creation.
        plugin_root: Optional single plugin root paths must also stay inside.

    Returns:
        The active :class:`GuardPolicy`.
    """
    policy = _make_policy(
        writable_roots=writable_roots,
        network_patterns=network_patterns,
        network_default=network_default,
        listen_hosts=listen_hosts,
        allowed_commands=allowed_commands,
        plugin_root=plugin_root,
    )
    stack = _push_policy(policy)
    _MANUAL_STACKS.set((*_MANUAL_STACKS.get(), stack))
    try:
        _install_hook()
    except BaseException:
        _MANUAL_STACKS.set(_MANUAL_STACKS.get()[:-1])
        _pop_entry(stack)
        raise
    logger.debug(
        "[sandbox.guard] scope active: roots={} network={} patterns={}",
        len(policy.writable_roots),
        policy.network_default,
        len(policy.network_patterns),
    )
    return policy


@contextlib.contextmanager
def use_policy(
    *,
    writable_roots: tuple[str, ...] | list[str] = (),
    network_patterns: Mapping[str, str] | None = None,
    network_default: str = "deny",
    listen_hosts: tuple[str, ...] | list[str] | None = None,
    allowed_commands: tuple[str, ...] | list[str] = (),
    plugin_root: str = "",
) -> Iterator[GuardPolicy]:
    """Context manager wrapping a plugin call boundary in a local sandbox.

    Binds ``fs.use_roots``, ``net.use_egress_policy`` and the audit guard policy
    via ContextVars for the duration of the ``with`` block and restores them
    unconditionally on exit.  Process-global roots and network policy are
    untouched; other threads/tasks are unaffected.  ``deactivate()`` can never
    pop a ``use_policy`` scope.
    """
    policy = _make_policy(
        writable_roots=writable_roots,
        network_patterns=network_patterns,
        network_default=network_default,
        listen_hosts=listen_hosts,
        allowed_commands=allowed_commands,
        plugin_root=plugin_root,
    )
    stack = _push_policy(policy)
    try:
        _install_hook()
        yield policy
    finally:
        _pop_entry(stack)


def deactivate() -> None:
    """Exit the innermost :func:`activate` scope in the current context.

    Only scopes opened by ``activate()`` are affected: ``use_policy`` scopes
    are owned by their context manager and cannot be popped by calling
    ``deactivate()`` from plugin code or a child thread.  The process-wide
    audit hook stays installed (it cannot be removed in CPython) but is a
    no-op whenever no policy is active in the running context.
    """
    manual = _MANUAL_STACKS.get()
    if not manual:
        logger.debug("[sandbox.guard] deactivate ignored: no manual activate() scope active")
        return
    _MANUAL_STACKS.set(manual[:-1])
    _pop_entry(manual[-1])
    logger.debug("[sandbox.guard] scope deactivated")


def is_active() -> bool:
    """True when a guard policy is active in the current context."""
    return _POLICY_VAR.get() is not None


class SandboxGuard:
    """Read-only view of the sandbox scope in the current context."""

    @property
    def policy(self) -> GuardPolicy | None:
        return _POLICY_VAR.get()

    @property
    def active(self) -> bool:
        return _POLICY_VAR.get() is not None

    def violations(self, limit: int = 50) -> tuple[Violation, ...]:
        """Recent denials, newest last."""
        with _STATE_LOCK:
            items = tuple(_STATE.violations)
        return items[-limit:]

    def dropped(self) -> int:
        """Denials that were not retained because the buffer was full."""
        return _STATE.dropped

    def summary(self) -> dict[str, Any]:
        """Compact status payload for the UI / CLI (current context)."""
        policy = _POLICY_VAR.get()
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
