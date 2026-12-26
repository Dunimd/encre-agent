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

"""Filesystem policy helpers for the subprocess worker audit hook.

Kept separate from ``_worker.py`` so both the startup/import window (where
only ``sys.addaudithook`` is active) and the RPC guard scopes enforce the same
host control-plane write protection and credential-read floor without
inflating ``_worker.py`` past the module line budget.
"""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable
from typing import Any

from encre.capabilities import fs as _fs

#: Audit events mutating filesystem entries -> positional path arguments to
#: check as writes.  Catches ``os.replace`` ledger overwrites and ``os.link``
#: aliasing that plain ``open`` interception alone never sees.  Copy sources
#: are checked by their read ``open`` event (``copy2`` via CopyFile2 below).
PATH_WRITE_EVENTS: dict[str, tuple[int, ...]] = {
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

#: Native module loading / registry surface never exposed to plugin workers.
KERNEL_DENY_EVENTS = frozenset({
    "ctypes.dlopen",
    "ctypes.dlsym",
    "ctypes.call_function",
    "winreg.OpenKey",
    "winreg.CreateKey",
    "winreg.SetValue",
    "winreg.DeleteKey",
    "winreg.DeleteValue",
})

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

_TLS = threading.local()


def hook_enter() -> bool:
    """Reentrancy guard so path checks inside the audit hook never recurse."""
    if getattr(_TLS, "busy", False):
        return False
    _TLS.busy = True
    return True


def hook_exit() -> None:
    """Release the audit-hook reentrancy guard."""
    _TLS.busy = False


def open_writes(mode: Any, flags: Any) -> bool:
    """True when an ``open`` audit event (``mode`` str or ``None`` + flags) writes."""
    if isinstance(mode, str) and any(c in mode for c in "wax+"):
        return True
    if isinstance(flags, int):
        write_flags = (
            getattr(os, "O_WRONLY", 0)
            | getattr(os, "O_RDWR", 0)
            | getattr(os, "O_CREAT", 0)
            | getattr(os, "O_APPEND", 0)
            | getattr(os, "O_TRUNC", 0)
        )
        return bool(flags & write_flags)
    return False


def winapi_createfile_writes(access: Any, disposition: Any) -> bool:
    """True when ``_winapi.CreateFile`` access/disposition requests write/create."""
    acc = access if isinstance(access, int) else 0
    disp = disposition if isinstance(disposition, int) else 0
    return bool(acc & _WINAPI_WRITE_ACCESS) or disp in (1, 2, 4, 5)


def is_secret_path(absolute: str, guard: Any = None) -> bool:
    """True for host credential stores / private keys, using the guard's single rule."""
    mod = guard if guard is not None else sys.modules.get("encre.sandbox.guard")
    if mod is None:
        return False
    check = getattr(mod, "_is_sensitive_secret_path", None)
    return bool(callable(check) and check(absolute))


def is_secret_dir(absolute: str, guard: Any = None) -> bool:
    """True when *absolute* names a credential or host trust-store directory."""
    mod = guard if guard is not None else sys.modules.get("encre.sandbox.guard")
    if mod is None:
        return False
    check = getattr(mod, "_is_sensitive_secret_dir", None)
    return bool(callable(check) and check(absolute))


def check_file(
    path: str,
    write: bool,
    *,
    static_roots: tuple[str, ...],
    enforce: Callable[[str, str], None],
    guard: Any = None,
) -> None:
    """Arbitrate one file operation in the worker (import-time or RPC-time)."""
    absolute = os.path.abspath(path)
    if write:
        reason = _fs.protected_plugin_write_reason(absolute)
        if reason:
            raise PermissionError(f"protected path write denied ({reason}): {absolute}")
    else:
        if is_secret_path(absolute, guard) or is_secret_dir(absolute, guard):
            raise PermissionError(f"credential file read denied for plugin: {absolute}")
        if os.path.normcase(absolute).startswith(static_roots):
            return
    # The engine compares globs literally, so hand it the real casing.
    enforce("file_write" if write else "file_read", absolute)


def handle_worker_event(
    event: str,
    args: tuple,
    *,
    check_file: Callable[[str, bool], None],
    enforce: Callable[[str, str], None],
    guard: Any = None,
) -> bool:
    """Handle non-socket audit events for the worker hook.

    Returns True when the event was arbitrated (or ignored as non-file),
    False for ``socket.connect``/``socket.bind`` so the caller can apply its
    socket-type guard without this helper importing ``socket``.
    """
    if event in ("socket.connect", "socket.bind"):
        return False
    if event in KERNEL_DENY_EVENTS:
        raise PermissionError(f"kernel/registry operation not allowed in worker: {event}")
    if event == "open":
        path = args[0] if args else None
        mode = args[1] if len(args) > 1 else "r"
        flags = args[2] if len(args) > 2 else 0
        if isinstance(path, (str, bytes)):
            check_file(os.fsdecode(path), open_writes(mode, flags))
        return True
    if event == "_winapi.CopyFile2":
        src = args[0] if args else None
        dst = args[1] if len(args) > 1 else None
        if isinstance(src, (str, bytes, os.PathLike)):
            check_file(os.fsdecode(os.fspath(src)), False)
        if isinstance(dst, (str, bytes, os.PathLike)):
            check_file(os.fsdecode(os.fspath(dst)), True)
        return True
    if event == "_winapi.CreateFile":
        path = args[0] if args else None
        access = args[1] if len(args) > 1 else 0
        disp = args[3] if len(args) > 3 else 0
        if isinstance(path, (str, bytes, os.PathLike)):
            check_file(os.fsdecode(os.fspath(path)), winapi_createfile_writes(access, disp))
        return True
    if event == "_winapi.CreateJunction":
        # _winapi.CreateJunction(target_dir, junction_path): arg0 is the
        # existing target directory (read), arg1 is the new link (write).
        if args and isinstance(args[0], (str, bytes, os.PathLike)):
            target_dir = os.path.abspath(os.fsdecode(os.fspath(args[0])))
            if is_secret_path(target_dir, guard) or is_secret_dir(target_dir, guard):
                raise PermissionError(f"credential/trust junction target denied: {target_dir}")
            check_file(target_dir, False)
        if len(args) > 1 and isinstance(args[1], (str, bytes, os.PathLike)):
            check_file(os.fsdecode(os.fspath(args[1])), True)
        return True
    if event in PATH_WRITE_EVENTS:
        for index in PATH_WRITE_EVENTS[event]:
            if index < len(args) and isinstance(args[index], (str, bytes, os.PathLike)):
                check_file(os.fsdecode(os.fspath(args[index])), True)
        return True
    if event in ("os.listdir", "os.scandir"):
        target = args[0] if args else None
        if isinstance(target, (str, bytes, os.PathLike)):
            text = os.path.abspath(os.fsdecode(os.fspath(target)))
            if is_secret_path(text, guard) or is_secret_dir(text, guard):
                raise PermissionError(f"credential/trust directory listing denied: {text}")
        return True
    if event == "subprocess.Popen":
        # Audit args are ``(executable, args, cwd, env)``; ``executable`` is
        # usually None so read the program from the argv sequence/string.
        program = args[0] if args else None
        if program is None and len(args) > 1:
            argv = args[1]
            if isinstance(argv, (list, tuple)) and argv:
                program = argv[0]
            elif isinstance(argv, (str, bytes)):
                text = os.fsdecode(argv).strip()
                program = text.split()[0] if text else None
        if isinstance(program, (str, bytes)):
            enforce("process_spawn", os.fsdecode(program))
        return True
    if event in ("os.exec", "os.posix_spawn", "os.spawn", "os.startfile"):
        program = args[0] if args else None
        if isinstance(program, (str, bytes)):
            enforce("process_spawn", os.fsdecode(program))
        return True
    if event == "os.system":
        command = str(args[0]).strip() if args else ""
        tokens = command.split()
        if tokens:
            enforce("process_spawn", tokens[0])
        return True
    return False
