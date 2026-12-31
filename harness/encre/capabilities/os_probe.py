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

__doc__ = """Read-only desktop metadata probes (single owner for ``ctypes`` calls).

Two Windows-only OS metadata primitives live here so no business module needs
to import ``ctypes`` directly:

* :func:`foreground_window_title` -- active window title via ``user32``
  (``GetForegroundWindow`` / ``GetWindowTextW``).
* :func:`resolve_shortcut_target` -- target path of a Windows ``.lnk``
  shortcut via the shell's ``IShellLinkW`` COM interface.

Every probe is best-effort and degrades to an empty string on failure or on
non-Windows platforms; callers treat an empty result as "unknown" and never
guess.  Both are read-only and never touch file contents.
"""


import os
import sys
from typing import Any
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "foreground_window_title",
    "resolve_shortcut_target",
    "windows_persisted_path_entries",
]


def windows_persisted_path_entries() -> list[str]:
    """Return the persisted Windows ``PATH`` entries from the registry.

    Reads both the machine-wide environment key and the per-user
    ``Environment`` key through ``winreg`` (this module owns that seam).
    Non-Windows platforms, missing keys, and unreadable values all degrade to
    an empty list.
    """
    if os.name != "nt":
        return []
    import winreg

    entries: list[str] = []
    for hive, subkey in (
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
        (winreg.HKEY_CURRENT_USER, "Environment"),
    ):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                value, _ = winreg.QueryValueEx(key, "Path")
                entries.extend(str(value).split(os.pathsep))
        except OSError as exc:
            logger.debug("Windows PATH registry read failed (%s): %s", subkey, exc)
            continue
    return entries


def foreground_window_title() -> str:
    """Return the stripped title of the active foreground window ("" if none)."""
    if sys.platform != "win32":
        return ""
    try:
        import ctypes

        user32: Any = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return str(buf.value or "").strip()
    except Exception:
        return ""


def resolve_shortcut_target(lnk_path: str) -> str:
    """Resolve a Windows ``.lnk`` shortcut to its existing target path.

    Uses the shell's ``IShellLinkW`` COM interface through ``ctypes`` -- the
    same mechanism Explorer itself uses.  Any failure (non-Windows, missing
    interface, dangling target) degrades to an empty string: the caller treats
    an unresolvable shortcut as uninspectable instead of guessing.
    """
    if sys.platform != "win32" or not lnk_path:
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        clsid_shell_link = ctypes.c_wchar_p("{00021401-0000-0000-C000-000000000046}")
        iid_ishell_link_w = ctypes.c_wchar_p("{000214F9-0000-0000-C000-000000000046}")
        ole32: Any = ctypes.windll.ole32
        ole32.CoInitialize(None)
        punk = ctypes.c_void_p()
        try:
            hr = ole32.CoCreateInstance(
                ctypes.byref(clsid_shell_link),
                None,
                1,  # CLSCTX_INPROC_SERVER
                ctypes.byref(iid_ishell_link_w),
                ctypes.byref(punk),
            )
            if hr != 0 or not punk:
                return ""
            # IShellLinkW derives from IPersistFile: vtable slots after IUnknown
            # are GetPath(3), ... and IPersistFile::Load(5).  SLGP_RAWPATH(4)
            # on GetPath returns the raw target stored in the .lnk file.
            vtbl = ctypes.cast(
                ctypes.cast(punk, ctypes.POINTER(ctypes.c_void_p)).contents,
                ctypes.POINTER(ctypes.c_void_p),
            )
            load_fn = ctypes.WINFUNCTYPE(
                wintypes.HRESULT,
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                wintypes.DWORD,
            )(vtbl[5])
            if load_fn(punk, lnk_path, 0) != 0:  # STGM_READ
                return ""
            get_path_fn = ctypes.WINFUNCTYPE(
                wintypes.HRESULT,
                ctypes.c_void_p,
                wintypes.LPWSTR,
                ctypes.c_int,
                ctypes.c_void_p,
                wintypes.DWORD,
            )(vtbl[3])
            buf = ctypes.create_unicode_buffer(1024)
            if get_path_fn(punk, buf, 1024, None, 4) != 0:
                return ""
            target = str(buf.value or "").strip()
            return target if (target and os.path.isfile(target)) else ""
        finally:
            try:
                ole32.CoUninitialize()
            except Exception as exc:
                logger.debug("CoUninitialize failed: %s", exc)
    except Exception:
        return ""