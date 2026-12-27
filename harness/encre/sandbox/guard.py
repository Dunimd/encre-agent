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
import functools
import ipaddress
import os
import sys
import threading
import time
import types
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from encre.capabilities import fs as _fs
from encre.capabilities import net as _net
from encre.logging_config import get_logger
from encre.native_api import GuardScope as _native_guard_scope
from encre.native_api import sandbox_guard_arm_runtime as _native_guard_arm_runtime
from encre.native_api import sandbox_guard_bind_thread as _native_guard_bind_thread
from encre.native_api import sandbox_guard_bind_view as _native_guard_bind_view
from encre.native_api import sandbox_guard_check_listen as _native_guard_check_listen
from encre.native_api import sandbox_guard_check_net as _native_guard_check_net
from encre.native_api import sandbox_guard_create_task as _native_guard_create_task
from encre.native_api import sandbox_guard_current_fields as _native_guard_current_fields
from encre.native_api import sandbox_guard_current_view as _native_guard_current_view
from encre.native_api import sandbox_guard_deactivate as _native_guard_deactivate
from encre.native_api import sandbox_guard_pool_submit as _native_guard_pool_submit
from encre.native_api import sandbox_guard_pop as _native_guard_pop
from encre.native_api import sandbox_guard_push as _native_guard_push
from encre.native_api import sandbox_guard_reset_vacant as _native_guard_reset_vacant
from encre.native_api import sandbox_guard_resume_host as _native_guard_resume_host
from encre.native_api import sandbox_guard_suspend_host as _native_guard_suspend_host
from encre.native_api import sandbox_guard_thread_start as _native_guard_thread_start
from encre.native_api import sandbox_guard_trust_arm as _native_guard_trust_arm
from encre.native_api import sandbox_guard_trust_lookup as _native_guard_trust_lookup
from encre.native_api import sandbox_guard_trust_record as _native_guard_trust_record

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
    "host_scope",
    "is_active",
    "use_policy",
    "wrap_scoped_callback",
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
    # Standard-library / third-party import-time probes that load system
    # libraries or query the Windows console before any user code runs:
    # ``ctypes.util`` initialises kernel32/psapi while discovering
    # ``find_library``; ``click._winconsole`` / ``colorama.win32`` bind
    # ``GetStdHandle`` on import; ``discord.opus`` only uses
    # ``ctypes.util.find_library`` to probe libopus.  They hold ``device``
    # strictly for those helpers.
    "ctypes.util": frozenset({"device"}),
    "click._winconsole": frozenset({"device"}),
    "colorama.win32": frozenset({"device"}),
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

#: Native guard policy control plane: the active scope stack lives in a hidden
#: ContextVar owned exclusively by the Rust extension (``sandbox_guard_*``).
#: Python receives only an immutable :class:`GuardPolicy` view; there is no
#: mutable module-level ContextVar an in-process plugin could reset.  Nested
#: scopes are intersected in Rust and can only tighten, never widen.
def _current_policy(_current: Any = _native_guard_current_view) -> GuardPolicy | None:
    """Return the active immutable policy view in the current context."""
    return _current()

#: Frame local/global marker declaring a hard plugin-call boundary.
_BOUNDARY_MARKER = "__encre_sandbox_boundary__"

#: In-process plugin-callback trampolines: neither their own module grants nor
#: host callers above them may be attributed to the invoked plugin code.
_TRANSPORT_PREFIXES: tuple[str, ...] = (
    "encre.plugins.transport",
    "encre.plugins._transport_part",
    "encre.plugins._worker",
)
#: Verified in-tree plugin loader modules whose runtime registration calls are
#: accepted by the native trust registry.
_VERIFIED_LOADER_PREFIXES: tuple[str, ...] = (
    "encre.plugins._ea_loader",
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

#: Propagated hooks installed once; original entry points live in Rust.
_THREAD_HOOK_INSTALLED = False
_THREAD_WRAP_FLAG = "_encre_sandbox_policy_bound"

#: ``ThreadPoolExecutor.submit`` wrapper covering pre-warmed worker pools,
#: ``loop.run_in_executor`` and ``asyncio.to_thread``.
_LOOP_TASK_HOOKED = False
_POOL_HOOK_INSTALLED = False
_POOL_WRAP_FLAG = "_encre_sandbox_policy_pool_bound"

#: Verified frame-module attribution caches (code -> (globals, module)).
_FRAME_MOD_CACHE: dict[Any, tuple[Any, str]] = {}
_REALPATH_CACHE: dict[str, str] = {}
#: Genuine code objects per module (``(name, real_file) -> (module, ids, codes)``).
#: A frame earns its module's grants only when its code object is one of the
#: module's own loaded code objects -- a forged module whose ``__dict__`` holds
#: freshly ``compile(...)``-d code gets no attribution at all.
_TRUSTED_MODULE_CODES: dict[tuple[str, str], tuple[Any, frozenset[int], list[Any]]] = {}
#: Canonical genuine module object per security-sensitive module name.
#: Populated from ``sys.modules`` when the hook installs, and for later imports
#: by the guarded meta-path loader below.  A forged replacement object never
#: enters this map: once a name is bound to a genuine module, a different
#: object under the same name gets no capability attribution.
_TRUSTED_MODULE_OBJECTS: dict[str, Any] = {}
#: Guarded meta-path finder installed once at hook-install time.
_TRUSTED_IMPORT_FINDER: Any = None
#: Frozen modules already imported when the guard is first installed.  Fake
#: ``<frozen ...>`` modules cannot enter this identity snapshot.
_GENUINE_FROZEN_MODULES: dict[int, Any] = {}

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
#: Short TTL for hardlink-triggered inode refresh (only runs when a file has
#: st_nlink > 1, so ordinary reads never pay directory scans).
_SECRET_SCAN_TTL_SECONDS = 2.0
_SECRET_MAX_INDEX_ENTRIES = 50000
_SECRET_SCAN_ENTRY_BUDGET = 20000
_SECRET_SCAN_MAX_DEPTH = 4
#: Shared mutable credential-index state.  Module-level attribute access is
#: provided by ``_GuardModule`` properties at the bottom of this module, so
#: ``monkeypatch.setattr(guard, "_SECRET_INODES", ...)`` updates the same state
#: the sealed native-side audit hook reads.
_SECRET_STATE: dict[str, Any] = {
    "inodes": set(),
    "realpaths": set(),
    "scanned": False,
    "last": 0.0,
}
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


def _collect_code_tree(code: types.CodeType, out: list[types.CodeType], seen: set[int]) -> None:
    """Append *code* and every nested code object (functions, lambdas, comprehensions)."""
    if id(code) in seen:
        return
    seen.add(id(code))
    out.append(code)
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            _collect_code_tree(const, out, seen)


def _collect_module_code_objects(mod: Any, name: str | None = None) -> list[types.CodeType]:
    """Collect code objects reachable from *mod*'s live namespace."""
    module_name = name if name is not None else str(getattr(mod, "__name__", "") or "")
    codes: list[types.CodeType] = []
    seen_codes: set[int] = set()
    visited: set[int] = set()

    def visit(obj: Any, depth: int) -> None:
        if depth > 5:
            return
        oid = id(obj)
        if oid in visited:
            return
        visited.add(oid)
        if isinstance(obj, types.CodeType):
            _collect_code_tree(obj, codes, seen_codes)
            return
        if isinstance(obj, types.FunctionType):
            if getattr(obj, "__module__", None) == module_name:
                _collect_code_tree(obj.__code__, codes, seen_codes)
            wrapped = getattr(obj, "__wrapped__", None)
            if wrapped is not None:
                visit(wrapped, depth + 1)
            return
        if isinstance(obj, (staticmethod, classmethod)):
            visit(obj.__func__, depth + 1)
            return
        if isinstance(obj, property):
            for accessor in (obj.fget, obj.fset, obj.fdel):
                if accessor is not None:
                    visit(accessor, depth + 1)
            return
        if isinstance(obj, types.MethodType):
            visit(obj.__func__, depth + 1)
            return
        if isinstance(obj, functools.partial):
            visit(obj.func, depth + 1)
            return
        if isinstance(obj, type):
            if getattr(obj, "__module__", None) == module_name:
                try:
                    members = list(vars(obj).values())
                except TypeError:
                    members = []
                for member in members:
                    visit(member, depth + 1)
            return
        if isinstance(obj, (dict, list, tuple, set, frozenset)):
            items = obj.values() if isinstance(obj, dict) else obj
            for item in list(items):
                if isinstance(
                    item,
                    (
                        types.FunctionType,
                        types.CodeType,
                        types.MethodType,
                        type,
                        staticmethod,
                        classmethod,
                        property,
                        functools.partial,
                    ),
                ):
                    visit(item, depth + 1)
            return
        wrapped = getattr(obj, "__wrapped__", None)
        if wrapped is not None and callable(obj):
            visit(wrapped, depth + 1)

    try:
        members = list(vars(mod).values())
    except TypeError:
        members = []
    for value in members:
        visit(value, 0)
    return codes


def _module_origin(mod: Any, name: str) -> str:
    """Return the exact origin key used by :func:`_module_for_frame`."""
    mod_file = getattr(mod, "__file__", None)
    if mod_file and not str(mod_file).startswith("<"):
        return _cached_realpath(str(mod_file))
    return f"<frozen {name}>"


def _requires_verified_identity(name: str) -> bool:
    """Whether *name* must resolve to a snapshotted/imported module object."""
    if _grant_for(name):
        return True
    prefixes = (
        _TRANSPORT_PREFIXES
        + _VERIFIED_LOADER_PREFIXES
        + (_BRIDGE_MODULE_PREFIX,)
        + _TRANSPARENT_PREFIXES
    )
    for prefix in prefixes:
        bare = prefix.rstrip(".")
        if name == bare or name.startswith(bare + "."):
            return True
    return False


def _record_trusted_module(
    name: str,
    mod: Any,
    *,
    code: types.CodeType | None = None,
) -> None:
    """Bind *name* to a genuine module object and freeze its code identities.

    The authoritative registry lives in the Rust extension; this Python view
    mirrors it for diagnostics and backwards compatibility.  Registrations are
    accepted only from the verified import loader / snapshot frames.
    """
    if not name or mod is None or getattr(mod, "__name__", None) != name:
        return
    if sys.modules.get(name) is not mod:
        return
    existing = _TRUSTED_MODULE_OBJECTS.get(name)
    if existing is not None and existing is not mod:
        return
    origin = _module_origin(mod, name)
    key = (name, origin)
    cached = _TRUSTED_MODULE_CODES.get(key)
    if cached is not None and cached[0] is mod:
        return
    if code is not None:
        codes: list[types.CodeType] = []
        _collect_code_tree(code, codes, set())
    else:
        codes = _collect_module_code_objects(mod)
    if not _native_guard_trust_record(name, mod, origin, codes):
        return
    _TRUSTED_MODULE_OBJECTS[name] = mod
    _TRUSTED_MODULE_CODES[key] = (mod, frozenset(id(c) for c in codes), codes)

def _register_verified_module(mod: Any, *, code: types.CodeType | None = None) -> None:
    """Register a module loaded by a verified in-tree loader (e.g. EA loader).

    The caller must have verified package integrity/SDK and read the source
    bytes itself; the optional module *code* freezes every nested code object
    before execution begins.
    """
    name = getattr(mod, "__name__", "")
    if isinstance(name, str) and name:
        _record_trusted_module(name, mod, code=code)


def _trusted_module_codes(name: str, mod: Any, origin: str) -> frozenset[int]:
    """Identity set of code objects loaded from *mod*'s own module definition.

    Security-sensitive module names (capability grants, transport/bridge
    boundaries, import machinery) are trusted only through the native Rust
    registry, which binds each name to one genuine module object and its
    loaded code identities.  Python-side mirrors can never grant trust.
    """
    if _requires_verified_identity(name):
        trusted = _native_guard_trust_lookup(name, mod, origin)
        if trusted is None:
            return frozenset()
        return trusted
    key = (name, origin)
    cached = _TRUSTED_MODULE_CODES.get(key)
    if cached is not None:
        if cached[0] is mod:
            return cached[1]
        return frozenset()
    codes = _collect_module_code_objects(mod)
    trusted = frozenset(id(code) for code in codes)
    if len(_TRUSTED_MODULE_CODES) < 8192:
        _TRUSTED_MODULE_CODES[key] = (mod, trusted, codes)
    return trusted

def _arm_native_trust() -> None:
    """Hand the already-loaded trusted-module snapshot to the Rust registry."""
    entries: list[tuple[str, Any, str, list[types.CodeType]]] = []
    seen: set[str] = set()
    for name, mod in list(_TRUSTED_MODULE_OBJECTS.items()):
        if mod is None:
            continue
        origin = _module_origin(mod, name)
        entries.append((name, mod, origin, _collect_module_code_objects(mod)))
        seen.add(name)
    for (name, origin), entry in list(_TRUSTED_MODULE_CODES.items()):
        if name in seen:
            continue
        mod = entry[0]
        if mod is not None and getattr(mod, "__name__", None) == name:
            entries.append((name, mod, origin, list(entry[2])))
            seen.add(name)
    _native_guard_trust_arm(sys.modules[__name__], entries)


def _snapshot_frozen_modules() -> None:
    """Remember the genuine frozen module objects loaded at interpreter startup."""
    for name, mod in list(sys.modules.items()):
        if mod is None or id(mod) in _GENUINE_FROZEN_MODULES:
            continue
        spec = getattr(mod, "__spec__", None)
        loader = getattr(mod, "__loader__", None)
        if getattr(spec, "origin", None) == "frozen" or type(loader).__name__ in (
            "FrozenImporter",
            "frozen",
        ):
            _GENUINE_FROZEN_MODULES[id(mod)] = mod
            _record_trusted_module(name, mod)


def _snapshot_trusted_modules() -> None:
    """Bind every already-loaded security-sensitive module object to its name."""
    for name, mod in list(sys.modules.items()):
        if mod is None or not isinstance(name, str):
            continue
        if _requires_verified_identity(name):
            _record_trusted_module(name, mod)


class _TrustedLoaderProxy:
    """Wrap a real loader for sensitive modules and record import provenance.

    The wrapped loader executes the genuine import (unchanged); immediately
    after ``exec_module`` succeeds, the exact module object now present in
    ``sys.modules`` is bound to its code identities.  A module forged before
    the real import wins no grant, and names imported lazily keep working.
    """

    __slots__ = ("_loader", "_fullname")

    def __init__(self, loader: Any, fullname: str) -> None:
        self._loader = loader
        self._fullname = fullname

    def create_module(self, spec: Any) -> Any:
        creator = getattr(self._loader, "create_module", None)
        if creator is None:
            return None
        return creator(spec)

    def exec_module(self, module: Any) -> None:
        self._loader.exec_module(module)
        if sys.modules.get(self._fullname) is module:
            _record_trusted_module(self._fullname, module)

    def __getattr__(self, item: str) -> Any:
        return getattr(self._loader, item)


class _TrustedImportFinder:
    """Meta-path finder guarding sensitive modules while delegating discovery."""

    __slots__ = ()

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        if not isinstance(fullname, str) or not _requires_verified_identity(fullname):
            return None
        spec = None
        for finder in tuple(sys.meta_path):
            if finder is self or isinstance(finder, _TrustedImportFinder):
                continue
            find_spec = getattr(finder, "find_spec", None)
            if find_spec is None:
                continue
            spec = find_spec(fullname, path, target)
            if spec is not None:
                break
        if spec is None:
            return None
        loader = getattr(spec, "loader", None)
        if (
            loader is not None
            and not isinstance(loader, _TrustedLoaderProxy)
            and hasattr(loader, "exec_module")
        ):
            spec.loader = _TrustedLoaderProxy(loader, fullname)
        return spec


def _install_trusted_import_finder() -> None:
    """Install the sensitive-module provenance finder exactly once."""
    global _TRUSTED_IMPORT_FINDER
    if _TRUSTED_IMPORT_FINDER is not None:
        return
    finder = _TrustedImportFinder()
    sys.meta_path.insert(0, finder)
    _TRUSTED_IMPORT_FINDER = finder


def _module_for_frame(frame: Any) -> str:
    """Verified module name for *frame* (``""`` when unverifiable).

    ``f_globals["__name__"]``, ``co_filename`` and even ``sys.modules[name]``
    can all be forged with ``exec``/``compile``.  A frame earns its module's
    capability grants only when:

    * ``sys.modules[name].__dict__ is frame.f_globals`` and the module's
      ``__file__`` matches ``co_filename``, and
    * the frame's **code object identity** is one of the code objects collected
      from that module's live namespace (a forged module executing freshly
      compiled code -- or ``exec`` of copied code with a forged globals dict --
      is rejected), and the module carries a genuine loader/spec.

    Frozen modules must additionally be one of the genuine frozen module
    objects snapshotted when the guard was installed.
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
                    _GENUINE_FROZEN_MODULES.get(id(mod)) is mod
                    and co_file == f"<frozen {getattr(mod, '__name__', '')}>"
                    and id(code) in _trusted_module_codes(name, mod, co_file)
                ):
                    result = name
            elif mod_file and not co_file.startswith("<"):
                mod_file_str = str(mod_file)
                real_mod = _cached_realpath(mod_file_str)
                if not mod_file_str.startswith("<") and real_mod and real_mod == _cached_realpath(co_file):
                    spec = getattr(mod, "__spec__", None)
                    if (
                        spec is not None
                        and getattr(spec, "name", None) == name
                        # CPython's import machinery stamps ``_initializing``
                        # on the spec and clears it to False after loading.
                        # Hand-built ModuleType objects (even with a forged
                        # spec/loader and exec'd code collecting their own
                        # code identity) lack this import-completion marker.
                        and getattr(spec, "_initializing", None) is False
                        and "_initializing" in getattr(spec, "__dict__", {})
                        and getattr(mod, "__loader__", None) is not None
                        and id(code) in _trusted_module_codes(name, mod, real_mod)
                    ):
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
    basename = text.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
    if text.endswith((".pyc", ".pyo")):
        pass
    else:
        # CPython writes bytecode atomically through
        # ``<name>.pyc.<pid>`` / ``<name>.pyo.<pid>`` and then renames it
        # into place; both the temp write and the rename source must be
        # recognised as import-cache traffic.
        stem, dot, suffix = basename.rpartition(".")
        if not (
            dot
            and suffix.isdigit()
            and (stem.endswith(".pyc") or stem.endswith(".pyo"))
        ):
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


def _check_disk(
    path: Any,
    event: str,
    _fields: Any = _native_guard_current_fields,
    _confine: Any = _fs.confine,
    _protected_reason: Any = _fs.protected_plugin_write_reason,
    _FsDenied: Any = _fs.FsDenied,
    _writable_roots: Any = _fs.writable_roots,
) -> None:
    """Enforce the writable-root mount for one path from native policy fields."""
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
    fields = _fields()
    if fields is not None:
        reason = _protected_reason(text)
        if reason:
            _deny("disk", f"{reason}: {text}", event)
    try:
        if fields is not None:
            _confine(text, root=fields[5] or None, roots=fields[0])
        else:
            _confine(text, roots=_writable_roots())
    except _FsDenied as exc:
        _deny("disk", str(exc), event)


def _check_exec(
    argv: Any,
    event: str,
    _fields: Any = _native_guard_current_fields,
) -> None:
    """Enforce process creation from native policy fields."""
    if _stack_has("exec"):
        return
    fields = _fields()
    text = argv if isinstance(argv, str) else " ".join(str(a) for a in (argv or ()))
    allowed_commands = fields[4] if fields is not None else ()
    if "*" in allowed_commands:
        return
    if allowed_commands:
        lowered = text.lower()
        if any(lowered.startswith(str(cmd).lower()) for cmd in allowed_commands):
            return
    _deny("exec", text, event)


def _check_net(
    address: Any,
    event: str,
    _verdict: Any = _native_guard_check_net,
) -> None:
    """Enforce egress for a raw socket operation from native policy fields."""
    if _is_local_ipc_address(address):
        return
    host, port = address[0], address[1]
    # Host loopback and local IPC never fall victim to plugin egress policy.
    if _is_loopback_host(host):
        return
    if _stack_has("net"):
        return
    numeric_port = int(port) if isinstance(port, int) and not isinstance(port, bool) else 0
    if _verdict(str(host), numeric_port):
        return
    _deny("net", f"{host}:{port}", event)


def _check_bind(
    address: Any,
    event: str,
    _verdict: Any = _native_guard_check_listen,
) -> None:
    """Enforce the listener host allowlist for raw ``socket.bind``."""
    if _is_local_ipc_address(address):
        return
    host = address[0]
    if _is_loopback_host(host):
        return
    if _stack_has("net"):
        return
    if _verdict(str(host)):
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


def _index_secret_inodes(*, force: bool = False) -> None:
    """Index host credential inodes for hardlink alias defence.

    Recursively scans ``_SECRET_DIR_NAMES`` and ``.docker`` (bounded depth and
    entry budget, never following symlinks) plus sensitive top-level files in
    ``home`` and ``cwd`` (``.env``, ``.npmrc``, private keys, ...).  Refreshes at
    most once per ``_SECRET_SCAN_TTL_SECONDS`` unless *force* is set (read-time
    hardlink checks force a rescan so the TTL never opens an alias window).
    Prior inodes are never dropped.
    """
    now = time.monotonic()
    if (
        not force
        and _SECRET_STATE["scanned"]
        and (now - _SECRET_STATE["last"]) < _SECRET_SCAN_TTL_SECONDS
    ):
        return
    _SECRET_STATE["scanned"] = True
    _SECRET_STATE["last"] = now
    home = Path.home()

    def _record(path: str | os.PathLike[str]) -> None:
        if len(_SECRET_STATE["inodes"]) >= _SECRET_MAX_INDEX_ENTRIES:
            return
        try:
            st = os.stat(path)
        except OSError:
            return
        if st.st_ino:
            _SECRET_STATE["inodes"].add((st.st_dev, st.st_ino))
        try:
            _SECRET_STATE["realpaths"].add(_fs._normcase(os.path.realpath(path)))
        except (OSError, ValueError):
            return

    budget = [0]

    def _scan_tree(folder: Path, depth: int) -> None:
        if depth < 0 or budget[0] >= _SECRET_SCAN_ENTRY_BUDGET:
            return
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    budget[0] += 1
                    if budget[0] >= _SECRET_SCAN_ENTRY_BUDGET:
                        return
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            _scan_tree(Path(entry.path), depth - 1)
                        elif entry.is_file(follow_symlinks=False):
                            _record(entry.path)
                    except OSError:
                        continue
        except OSError:
            return

    for dirname in sorted(_SECRET_DIR_NAMES | {".docker"}):
        _scan_tree(home / dirname, _SECRET_SCAN_MAX_DEPTH)

    for folder in (home, Path.cwd()):
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                            continue
                    except OSError:
                        continue
                    if _is_sensitive_secret_path(entry.path):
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
    """Deny plugin-scope reads of host credential files anywhere on disk."""
    if path is None or isinstance(path, int):
        return
    # Host trust store is never a plugin's own credential, even if a caller
    # mistakenly pointed plugin_root at the host data directory.
    if _is_trust_store_path(path):
        _deny("read", _path_text(path), event)
        return
    text = _path_text(path)
    # Credential-named files are never plugin-owned: a hardlink or `.env`
    # placed inside plugin_root still aliases host credential material.
    if _is_sensitive_secret_path(text):
        _deny("read", text, event)
        return
    try:
        st = os.stat(path)
    except (OSError, ValueError, TypeError):
        st = None
    if st is not None and st.st_ino:
        if st.st_nlink > 1 and (st.st_dev, st.st_ino) not in _SECRET_STATE["inodes"]:
            # Multi-linked file not yet indexed: force a rescan (bypassing the
            # TTL) so a hardlink created moments ago cannot hide behind the
            # cached index.
            _index_secret_inodes(force=True)
        if (st.st_dev, st.st_ino) in _SECRET_STATE["inodes"]:
            # A hardlink inside plugin_root still aliases the host secret inode.
            _deny("read", text, event)
    if _SECRET_STATE["realpaths"]:
        try:
            resolved = _fs._normcase(os.path.realpath(text))
        except (OSError, ValueError):
            return
        if resolved in _SECRET_STATE["realpaths"]:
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
    _deny("read", _path_text(path), event)


def _run_fields_in_scope(
    fields: tuple[Any, ...],
    fn: Any,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    _scope_cls: Any = _native_guard_scope,
) -> Any:
    """Run *fn* inside a fresh native policy scope built from *fields*."""
    scope = _scope_cls(*fields)
    with scope:
        return fn(*args, **kwargs)


async def _await_fields_in_scope(
    fields: tuple[Any, ...],
    coro: Any,
    _scope_cls: Any = _native_guard_scope,
) -> Any:
    """Await *coro* inside a fresh native policy scope built from *fields*."""
    scope = _scope_cls(*fields)
    with scope:
        return await coro


def _handle_thread_audit(
    event: str,
    args: tuple[Any, ...],
    _bind: Any = _native_guard_bind_thread,
    _deny: Any = _deny,
) -> None:
    """Fail closed unless a low-level thread start is a managed Thread."""
    target = args[0] if args else None
    owner = getattr(target, "__self__", None)
    name = getattr(target, "__name__", "")
    if owner is not None and name == "_bootstrap" and hasattr(owner, "run"):
        if _bind(owner):
            return
    _deny("exec", f"unmanaged thread {event}", event)


def _guarded_thread_start(
    self: threading.Thread,
    *args: Any,
    _start: Any = _native_guard_thread_start,
    **kwargs: Any,
) -> Any:
    """``Thread.start`` wrapper delegated to the native propagation runtime."""
    return _start(self, args, kwargs)


def _guarded_pool_submit(
    self: ThreadPoolExecutor,
    fn: Any = None,
    *args: Any,
    _submit: Any = _native_guard_pool_submit,
    **kwargs: Any,
) -> Any:
    """``ThreadPoolExecutor.submit`` wrapper delegated to native runtime."""
    return _submit(self, fn, args, kwargs)


def _guarded_loop_create_task(
    self: Any,
    coro: Any,
    _create: Any = _native_guard_create_task,
    **kwargs: Any,
) -> Any:
    """``BaseEventLoop.create_task`` wrapper delegated to native runtime."""
    return _create(self, coro, kwargs)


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


def _audit(
    event: str,
    args: tuple[Any, ...],
    _current: Any = _native_guard_current_view,
    _AUDIT_LOCAL: Any = _AUDIT_LOCAL,
    _mode_writes: Any = _mode_writes,
    _is_import_cache: Any = _is_import_cache,
    _check_disk: Any = _check_disk,
    _check_read: Any = _check_read,
    _winapi_createfile_writes: Any = _winapi_createfile_writes,
    _check_read_dir: Any = _check_read_dir,
    _is_sensitive_secret_path: Any = _is_sensitive_secret_path,
    _path_text: Any = _path_text,
    _deny: Any = _deny,
    _PATH_EVENTS: Any = _PATH_EVENTS,
    _check_exec: Any = _check_exec,
    _check_net: Any = _check_net,
    _check_bind: Any = _check_bind,
    _DEVICE_EVENTS: Any = _DEVICE_EVENTS,
    _check_device: Any = _check_device,
    _handle_thread_audit: Any = _handle_thread_audit,
) -> None:
    """The audit hook body: fast no-op unless a policy is active in this context."""
    if _current() is None:
        return
    depth = getattr(_AUDIT_LOCAL, "depth", 0)
    if depth:
        # A decision helper (path resolution, logging) triggered another
        # audit event: let it through rather than recursing forever.  The
        # outer operation is still judged on its own.
        return
    _AUDIT_LOCAL.depth = depth + 1
    try:
        if event in ("_thread.start_new_thread", "_thread.start_joinable_thread"):
            _handle_thread_audit(event, args)
            return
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
        if event == "os.link":
            # os.link raises no ``open`` event on src and realpath of the alias
            # never points back to src: linking a secret is a secret read and
            # must never be laundered into a non-secret destination filename.
            src = args[0] if args else None
            dst = args[1] if len(args) > 1 else None
            _check_read(src, event)
            if _is_sensitive_secret_path(src):
                _deny("read", _path_text(src), event)
            _check_disk(src, event)
            _check_disk(dst, event)
            return
        if event in _PATH_EVENTS:
            for index in _PATH_EVENTS[event]:
                if index < len(args) and not _is_import_cache(args[index]):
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


def _build_private_guard_env() -> dict[str, Any]:
    """Build a self-contained audit hook snapshot sealed from module mutation.

    In-process code can reach ``sys.modules['encre.sandbox.guard']`` and rebind
    any module global.  The audit hook that CPython actually invokes therefore
    runs cloned functions over a private globals snapshot (with their own
    policy tables, caches and re-entrancy marker).  Mutating the public module
    attributes cannot disable or loosen enforcement.
    """
    pg: dict[str, Any] = dict(globals())
    pg["CAPABILITY_GRANTS"] = types.MappingProxyType(
        {name: frozenset(caps) for name, caps in CAPABILITY_GRANTS.items()}
    )
    pg["_PATH_EVENTS"] = types.MappingProxyType(
        {name: tuple(indices) for name, indices in _PATH_EVENTS.items()}
    )
    pg["_GRANT_CACHE"] = {}
    pg["_MRO_NAMES_CACHE"] = {}
    pg["_REALPATH_CACHE"] = {}
    pg["_FRAME_MOD_CACHE"] = {}
    pg["_AUDIT_LOCAL"] = threading.local()
    pg["_TRUSTED_MODULE_CODES"] = {}
    pg["_GENUINE_FROZEN_MODULES"] = dict(_GENUINE_FROZEN_MODULES)

    clone_map: dict[int, Any] = {}
    for name, value in list(pg.items()):
        if (
            isinstance(value, types.FunctionType)
            and getattr(value, "__module__", None) == __name__
            and value.__closure__ is None
        ):
            clone = types.FunctionType(
                value.__code__, pg, value.__name__, value.__defaults__
            )
            clone_map[id(value)] = clone
            pg[name] = clone

    value_map: dict[int, Any] = {id(_AUDIT_LOCAL): pg["_AUDIT_LOCAL"]}

    def remap(value: Any) -> Any:
        mapped = value_map.get(id(value))
        if mapped is not None:
            return mapped
        mapped = clone_map.get(id(value))
        if mapped is not None:
            return mapped
        if isinstance(value, tuple):
            items = tuple(remap(item) for item in value)
            return items if any(a is not b for a, b in zip(items, value)) else value
        return value

    for clone in clone_map.values():
        if clone.__defaults__ is not None:
            clone.__defaults__ = remap(clone.__defaults__)

    return pg


def _build_private_audit_hook(env: dict[str, Any] | None = None) -> Any:
    """Return the sealed audit-hook callable from a private guard snapshot."""
    if env is None:
        env = _build_private_guard_env()
    return env["_audit"]


class _GuardTaskMeta(type):
    """Metaclass hiding the raw Task base from casual introspection."""

    @property
    def __bases__(cls) -> tuple[type, ...]:
        return ()

    @property
    def __base__(cls) -> type | None:
        return None

    @property
    def __mro__(cls) -> tuple[type, ...]:
        return (cls,)


def _make_guarded_task(orig_cls: type) -> type:
    """Create the policy-propagating Task subclass for *orig_cls*."""

    class _GuardedTask(orig_cls, metaclass=_GuardTaskMeta):  # type: ignore[misc, valid-type]
        __slots__ = ()

        def __init__(
            self: Any,
            coro: Any,
            *args: Any,
            _fields: Any = _native_guard_current_fields,
            _await: Any = _await_fields_in_scope,
            **kwargs: Any,
        ) -> None:
            fields = _fields()
            if fields is not None:
                coro = _await(fields, coro)
            super().__init__(coro, *args, **kwargs)

    _GuardedTask.__name__ = "Task"
    _GuardedTask.__qualname__ = "Task"
    _GuardedTask.__module__ = "asyncio.tasks"
    return _GuardedTask


def _install_hook() -> None:
    """Install the native propagation runtime, safety wrappers and audit hook."""
    global _HOOK_INSTALLED, _THREAD_HOOK_INSTALLED, _POOL_HOOK_INSTALLED, _LOOP_TASK_HOOKED
    with _STATE_LOCK:
        if _HOOK_INSTALLED:
            return
        import _asyncio
        import asyncio
        import asyncio.tasks
        from asyncio import base_events as _base_events

        orig_task_cls = asyncio.tasks.Task
        try:
            orig_create_task: Any = _base_events.BaseEventLoop.create_task
        except Exception:
            orig_create_task = None
            _base_events = None  # type: ignore[assignment]
        orig_thread_start = threading.Thread.start
        orig_pool_submit = ThreadPoolExecutor.submit
        env = _build_private_guard_env()
        guarded_task = _make_guarded_task(orig_task_cls)
        preexisting_refs: list[object] = []
        try:
            import gc as _gc
            import weakref as _weakref

            found: dict[int, Any] = {}
            with contextlib.suppress(RuntimeError):
                for task in asyncio.all_tasks(asyncio.get_running_loop()):
                    if isinstance(task, orig_task_cls):
                        found[id(task)] = task
            # Guard may be imported lazily from a worker thread while another
            # thread's event loop already created tasks; snapshot every live
            # Task instance across loops so those host tasks stay trusted.
            for obj in _gc.get_objects():
                if isinstance(obj, orig_task_cls):
                    found.setdefault(id(obj), obj)
            preexisting_refs = [_weakref.ref(task) for task in found.values()]
        except Exception:
            preexisting_refs = []
        _native_guard_arm_runtime(
            orig_thread_start,
            orig_pool_submit,
            orig_create_task,
            env["_run_fields_in_scope"],
            env["_await_fields_in_scope"],
            guarded_task,
            SandboxViolation,
            preexisting_refs,
        )
        if not _SECRET_STATE["scanned"]:
            prev_depth = getattr(_AUDIT_LOCAL, "depth", 0)
            _AUDIT_LOCAL.depth = prev_depth + 1
            try:
                _index_secret_inodes()
            finally:
                _AUDIT_LOCAL.depth = prev_depth
        _snapshot_frozen_modules()
        _snapshot_trusted_modules()
        _install_trusted_import_finder()
        _arm_native_trust()
        threading.Thread.start = _guarded_thread_start  # type: ignore[method-assign]
        _THREAD_HOOK_INSTALLED = True
        ThreadPoolExecutor.submit = _guarded_pool_submit  # type: ignore[method-assign]
        _POOL_HOOK_INSTALLED = True
        if _base_events is not None and orig_create_task is not None:
            _base_events.BaseEventLoop.create_task = _guarded_loop_create_task  # type: ignore[method-assign]
        _LOOP_TASK_HOOKED = True
        for _mod in (_asyncio, asyncio, asyncio.tasks):
            if getattr(_mod, "Task", None) is orig_task_cls:
                setattr(_mod, "Task", guarded_task)
        if getattr(asyncio.tasks, "_CTask", None) is orig_task_cls:
            asyncio.tasks._CTask = guarded_task
        sys.addaudithook(env["_audit"])
        _HOOK_INSTALLED = True
    logger.debug("[sandbox.guard] audit hook installed")


# ----------------------------------------------------------------------
# Public control surface
# ----------------------------------------------------------------------

def _policy_request(
    *,
    writable_roots: tuple[str, ...] | list[str] = (),
    network_patterns: Mapping[str, str] | None = None,
    network_default: str = "deny",
    listen_hosts: tuple[str, ...] | list[str] | None = None,
    allowed_commands: tuple[str, ...] | list[str] = (),
    plugin_root: str = "",
) -> tuple[list[str], list[tuple[str, str]], str, list[str], list[str], str]:
    """Normalize raw scope arguments; narrowing/intersection happens in Rust."""
    roots = [str(p) for p in writable_roots]
    patterns = [(str(k), str(v)) for k, v in (network_patterns or {}).items()]
    listen = list(listen_hosts) if listen_hosts is not None else list(_DEFAULT_LISTEN_HOSTS)
    default_v = network_default if network_default in ("allow", "deny") else "deny"
    allowed = [str(c) for c in allowed_commands]
    return roots, patterns, default_v, listen, allowed, str(plugin_root or "")


def _policy_from_fields(fields: Mapping[str, Any]) -> GuardPolicy:
    return GuardPolicy(
        writable_roots=tuple(str(p) for p in fields["writable_roots"]),
        network_patterns=tuple(
            (str(k), str(v)) for k, v in fields["network_patterns"]
        ),
        network_default=str(fields["network_default"]),
        listen_hosts=tuple(str(h) for h in fields["listen_hosts"]),
        allowed_commands=tuple(str(c) for c in fields["allowed_commands"]),
        plugin_root=str(fields["plugin_root"]),
    )


def _enter_local_scope(effective: GuardPolicy) -> contextlib.ExitStack:
    """Enter the context-local fs/net scopes for an effective guard policy."""
    stack = contextlib.ExitStack()
    try:
        stack.enter_context(_fs.use_roots(effective.writable_roots))
        stack.enter_context(
            _net.use_egress_policy(effective.as_network_map(), effective.network_default)
        )
        stack.enter_context(_net.use_listen_hosts(effective.listen_hosts))
    except BaseException:
        stack.close()
        raise
    return stack


def _reset_context_state_if_vacant() -> bool:
    """Test cleanup hook: clear hidden state only when no scope is active.

    Calling this from inside an active scope is a no-op (returns ``False``), so
    it cannot be used by in-process plugin code to disable the guard.
    """
    return bool(_native_guard_reset_vacant())


def activate(
    *,
    writable_roots: tuple[str, ...] | list[str] = (),
    network_patterns: Mapping[str, str] | None = None,
    network_default: str = "deny",
    listen_hosts: tuple[str, ...] | list[str] | None = None,
    allowed_commands: tuple[str, ...] | list[str] = (),
    plugin_root: str = "",
) -> GuardPolicy:
    """Activate the sandbox in the **current context** (frame-owned scope).

    Returns the effective (monotonically narrowed) :class:`GuardPolicy`.
    """
    roots, patterns, default_v, listen, allowed, plugin = _policy_request(
        writable_roots=writable_roots,
        network_patterns=network_patterns,
        network_default=network_default,
        listen_hosts=listen_hosts,
        allowed_commands=allowed_commands,
        plugin_root=plugin_root,
    )
    fields = _native_guard_push(
        roots, patterns, default_v, listen, allowed, plugin, True
    )
    token = int(fields["token"])
    effective = _policy_from_fields(fields)
    stack: contextlib.ExitStack | None = None
    try:
        stack = _enter_local_scope(effective)
        _install_hook()
        if not _native_guard_bind_view(token, effective, stack):
            raise RuntimeError("native sandbox guard rejected policy view binding")
    except BaseException:
        if stack is not None:
            stack.close()
        with contextlib.suppress(Exception):
            _native_guard_pop(token)
        raise
    logger.debug(
        "[sandbox.guard] scope active: roots={} network={} patterns={}",
        len(effective.writable_roots),
        effective.network_default,
        len(effective.network_patterns),
    )
    return effective


def use_policy(
    *,
    writable_roots: tuple[str, ...] | list[str] = (),
    network_patterns: Mapping[str, str] | None = None,
    network_default: str = "deny",
    listen_hosts: tuple[str, ...] | list[str] | None = None,
    allowed_commands: tuple[str, ...] | list[str] = (),
    plugin_root: str = "",
) -> Any:
    """Context manager running the block under a narrowed native guard scope."""
    roots, patterns, default_v, listen, allowed, plugin = _policy_request(
        writable_roots=writable_roots,
        network_patterns=network_patterns,
        network_default=network_default,
        listen_hosts=listen_hosts,
        allowed_commands=allowed_commands,
        plugin_root=plugin_root,
    )
    return _native_guard_scope(roots, patterns, default_v, listen, allowed, plugin)


@contextlib.contextmanager
def host_scope() -> Iterator[None]:
    """Suspend the active guard policy for trusted host-owned work.

    Used by host seams that run a delegated agent, background sub-agent
    watcher, or host-managed artifact write on behalf of a plugin.  The
    calling plugin's native scopes, propagation hint, and context-local
    fs/net scopes are suspended for the block so host work runs under the
    host's normal permissions instead of being narrowed by the plugin's
    policy.  Child tasks created inside the block inherit the host context,
    not the plugin policy.

    Security contract: only trusted host modules may call this; plugin
    callbacks passed into host-owned work must re-enter their own guard
    scope via :func:`wrap_scoped_callback`.  Nesting is supported, and the
    previous scopes are restored on exit.
    """
    token = int(_native_guard_suspend_host())
    if not token:
        yield
        return
    try:
        with _fs._use_process_roots(), _net._use_process_egress_policy():
            yield
    finally:
        _native_guard_resume_host(token)


def wrap_scoped_callback(
    handler: Any,
    scope_factory: Any,
) -> Any:
    """Wrap a callback so every invocation re-enters *scope_factory*'s scope.

    Shared by plugin hooks (transport) and host-owned delegation callbacks
    that run while the caller's guard scope is suspended.
    """
    import asyncio
    import inspect

    if not callable(handler):
        return handler

    def _is_async_callable(fn: Any) -> bool:
        return inspect.iscoroutinefunction(fn) or inspect.iscoroutinefunction(
            getattr(fn, "__call__", None)
        )

    def _await_scoped(coro: Any) -> Any:
        async def _drain() -> Any:
            with scope_factory():
                return await coro

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(_drain())
        return _drain()

    if _is_async_callable(handler):
        async def _aguarded(*args: Any, **kwargs: Any) -> Any:
            __encre_sandbox_boundary__ = True
            _ = __encre_sandbox_boundary__
            with scope_factory():
                result = handler(*args, **kwargs)
                if inspect.isawaitable(result):
                    return await result
                return result

        _aguarded.__name__ = getattr(handler, "__name__", "_aguarded")
        _aguarded.__qualname__ = getattr(handler, "__qualname__", _aguarded.__name__)
        return _aguarded

    def _guarded(*args: Any, **kwargs: Any) -> Any:
        __encre_sandbox_boundary__ = True
        _ = __encre_sandbox_boundary__
        with scope_factory():
            result = handler(*args, **kwargs)
            if inspect.isawaitable(result):
                return _await_scoped(result)
            return result

    _guarded.__name__ = getattr(handler, "__name__", "_guarded")
    _guarded.__qualname__ = getattr(handler, "__qualname__", _guarded.__name__)
    return _guarded


# ``deactivate`` is the native C callable itself so its caller frame is the
# frame that called ``activate`` (a Python wrapper would obscure ownership).
deactivate = _native_guard_deactivate


def is_active(_current: Any = _native_guard_current_view) -> bool:
    """True when a native guard policy is active in the current context."""
    return _current() is not None


class SandboxGuard:
    """Read-only view of the sandbox scope in the current context."""

    @property
    def policy(self, _current: Any = _native_guard_current_view) -> GuardPolicy | None:
        return _current()

    @property
    def active(self, _fields: Any = _native_guard_current_fields) -> bool:
        return _fields() is not None

    def violations(self, limit: int = 50) -> tuple[Violation, ...]:
        """Recent denials, newest last."""
        with _STATE_LOCK:
            items = tuple(_STATE.violations)
        return items[-limit:]

    def dropped(self) -> int:
        """Denials that were not retained because the buffer was full."""
        return _STATE.dropped

    def summary(self, _current: Any = _native_guard_current_view) -> dict[str, Any]:
        """Compact status payload for the UI / CLI (current context)."""
        policy = _current()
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

class _GuardModule(types.ModuleType):
    """Module surface exposing credential-index state through shared holders."""

    @property
    def _SECRET_INODES(self) -> set[tuple[int, int]]:
        return _SECRET_STATE["inodes"]

    @_SECRET_INODES.setter
    def _SECRET_INODES(self, value: Any) -> None:
        _SECRET_STATE["inodes"] = set(value)

    @property
    def _SECRET_REALPATHS(self) -> set[str]:
        return _SECRET_STATE["realpaths"]

    @_SECRET_REALPATHS.setter
    def _SECRET_REALPATHS(self, value: Any) -> None:
        _SECRET_STATE["realpaths"] = set(value)

    @property
    def _SECRET_INODES_SCANNED(self) -> bool:
        return bool(_SECRET_STATE["scanned"])

    @_SECRET_INODES_SCANNED.setter
    def _SECRET_INODES_SCANNED(self, value: Any) -> None:
        _SECRET_STATE["scanned"] = bool(value)

    @property
    def _SECRET_LAST_SCAN(self) -> float:
        return float(_SECRET_STATE["last"])

    @_SECRET_LAST_SCAN.setter
    def _SECRET_LAST_SCAN(self, value: Any) -> None:
        _SECRET_STATE["last"] = float(value)


for _legacy_name in (
    "_SECRET_INODES",
    "_SECRET_REALPATHS",
    "_SECRET_INODES_SCANNED",
    "_SECRET_LAST_SCAN",
):
    globals().pop(_legacy_name, None)
sys.modules[__name__].__class__ = _GuardModule

# Snapshot genuine frozen modules while only interpreter-startup modules exist.
_snapshot_frozen_modules()
# Record security-sensitive modules already loaded (before any plugin code can
# replace them) and guard future sensitive imports through the meta-path
# provenance finder.  Install the audit hook at import time so later in-process
# code can never swap the hook before the first policy activation.
_snapshot_trusted_modules()
_install_trusted_import_finder()
_install_hook()
