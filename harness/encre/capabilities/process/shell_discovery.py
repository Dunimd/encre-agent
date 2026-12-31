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

__doc__ = """Probed shell discovery for the process capability.

Availability is discovered from the running host (PATH, ``/etc/shells``,
``SHELL``/``COMSPEC`` and environment-derived install roots).  ``_SHELL_SPECS``
only describes shell dialects (launch flags and marker syntax); an entry is
never returned unless its executable actually exists on this machine.
"""

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class _ShellSpec:
    """Dialect metadata for a probed shell executable.

    Availability is never inferred from this table: every entry is returned
    only after its executable is found on the live system.
    """

    name: str
    display_name: str
    executables: tuple[str, ...]
    interactive_args: tuple[str, ...] = ()
    one_shot_args: tuple[str, ...] = ()
    interpreter_flag: str = ""
    marker: str = "echo {} $?"


_SHELL_SPECS: tuple[_ShellSpec, ...] = (
    _ShellSpec(
        "powershell",
        "PowerShell",
        ("powershell",),
        ("-NoProfile", "-Command", "-"),
        ("-NoProfile", "-Command"),
        marker='Write-Output "{} $LASTEXITCODE"',
    ),
    _ShellSpec(
        "pwsh",
        "pwsh",
        ("pwsh",),
        ("-NoProfile", "-Command", "-"),
        ("-NoProfile", "-Command"),
        marker='Write-Output "{} $LASTEXITCODE"',
    ),
    _ShellSpec(
        "cmd",
        "cmd",
        ("cmd",),
        ("/Q",),
        ("/C",),
        marker="echo {} %ERRORLEVEL%",
    ),
    _ShellSpec(
        "wsl",
        "WSL",
        ("wsl",),
        (),
        ("-e", "sh", "-lc"),
    ),
    _ShellSpec(
        "bash",
        "bash",
        ("bash",),
        ("--noediting",),
        ("-lc",),
    ),
    _ShellSpec(
        "zsh",
        "zsh",
        ("zsh",),
        ("--noediting",),
        ("-lc",),
    ),
    _ShellSpec(
        "sh",
        "sh",
        ("sh",),
        (),
        ("-c",),
    ),
    _ShellSpec(
        "python",
        "Python",
        ("python", "python3"),
        ("-u", "-i"),
        interpreter_flag="-c",
        marker='print("{}")',
    ),
    _ShellSpec(
        "node",
        "Node",
        ("node", "nodejs"),
        ("-i",),
        interpreter_flag="-e",
        marker='console.log("{}")',
    ),
    _ShellSpec(
        "irb",
        "IRB",
        ("irb",),
        ("-f", "--noreadline"),
        interpreter_flag="-e",
        marker='puts("{}")',
    ),
    _ShellSpec(
        "julia",
        "Julia",
        ("julia",),
        ("--startup-file=no",),
        interpreter_flag="-e",
        marker='println("{}")',
    ),
    _ShellSpec(
        "lua",
        "Lua",
        ("lua",),
        ("-i",),
        interpreter_flag="-e",
        marker='print("{}")',
    ),
    _ShellSpec(
        "php",
        "PHP",
        ("php",),
        ("-a",),
        interpreter_flag="-r",
        marker='echo "{}";',
    ),
    _ShellSpec(
        "R",
        "R",
        ("R",),
        ("--no-save", "--no-restore", "-q"),
        interpreter_flag="-e",
        marker='cat("{}")',
    ),
)


def _system_shell_paths() -> list[str]:
    """Return executable shell paths declared by the host OS, if any."""
    if sys.platform == "win32":
        return []
    paths: list[str] = []
    try:
        lines = Path("/etc/shells").read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return paths
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        candidate = Path(line)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            paths.append(str(candidate))
    return paths


def _probe_search_dirs() -> list[str]:
    """Collect executable search roots from the live OS environment."""
    dirs: list[str] = []
    seen: set[str] = set()

    def add(value: str | os.PathLike[str]) -> None:
        if not value:
            return
        text = os.fspath(value)
        key = os.path.normcase(os.path.normpath(text))
        if key in seen or not os.path.isdir(text):
            return
        seen.add(key)
        dirs.append(text)

    for entry in os.environ.get("PATH", "").split(os.pathsep):
        add(entry)
    if sys.platform == "win32":
        sysroot = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or ""
        if sysroot:
            add(Path(sysroot) / "System32")
            add(Path(sysroot) / "System32" / "WindowsPowerShell" / "v1.0")
        for env_key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(env_key)
            if not base:
                continue
            ps_dir = Path(base) / "PowerShell"
            if ps_dir.is_dir():
                add(ps_dir)
                for child in ps_dir.iterdir():
                    if child.is_dir():
                        add(child)
        git = shutil.which("git")
        if git:
            git_root = Path(git).resolve().parent.parent
            add(git_root / "bin")
            add(git_root / "usr" / "bin")
    else:
        for shell_path in _system_shell_paths():
            add(Path(shell_path).parent)
    return dirs


def _probe_search_path() -> str:
    return os.pathsep.join(_probe_search_dirs())


def _spec_for(selector: str) -> _ShellSpec | None:
    """Find the dialect spec matching a shell id, executable name, or path."""
    raw = str(selector or "").strip()
    if not raw:
        return None
    lowered = raw.lower()
    base = Path(raw.replace("\\", "/")).name.lower()
    stem = base[:-4] if base.endswith(".exe") else base
    for spec in _SHELL_SPECS:
        names = {spec.name.lower(), *(exe.lower() for exe in spec.executables)}
        if lowered == spec.name.lower() or base in names or stem in names:
            return spec
    return None


def _probe_spec(spec: _ShellSpec) -> str | None:
    """Resolve *spec* against real executables on this host."""
    for declared in _system_shell_paths():
        name = Path(declared).name.lower()
        stem = name[:-4] if name.endswith(".exe") else name
        if name in {e.lower() for e in spec.executables} or stem == spec.name.lower():
            return str(Path(declared).resolve())
    search_path = _probe_search_path()
    for exe in spec.executables:
        found = shutil.which(exe, path=search_path)
        if found:
            return str(Path(found).resolve())
    return None


def discover_shells() -> list[dict[str, Any]]:
    """Probe the live host and return available shells.

    Each entry is ``{"id", "name", "path", "args"}``.  Only executables that
    actually exist on this machine are returned; extras declared by the OS
    (for example ``/etc/shells``) are included after known dialects.
    """
    shells: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    def add_entry(shell_id: str, display: str, path: str) -> None:
        key = os.path.normcase(os.path.realpath(path))
        if key in seen_paths:
            return
        seen_paths.add(key)
        shells.append(
            {
                "id": shell_id,
                "name": display,
                "path": path,
                "args": [],
            }
        )

    for spec in _SHELL_SPECS:
        path = _probe_spec(spec)
        if path:
            add_entry(spec.name, spec.display_name, path)
    for declared in _system_shell_paths():
        stem = Path(declared).stem
        add_entry(stem.lower(), Path(declared).name, str(Path(declared).resolve()))
    return shells


def default_shell_name() -> str:
    """Return the system's preferred shell discovered from the host.

    Honors ``SHELL`` (POSIX login shell) then ``COMSPEC`` (Windows command
    processor) when that executable is present; otherwise picks the first
    shell found by probing.  Returns ``""`` when no shell is available.
    """
    for env_key in ("SHELL", "COMSPEC"):
        selector = os.environ.get(env_key, "")
        if not selector:
            continue
        spec = _spec_for(selector)
        if spec is not None:
            if _probe_spec(spec):
                return spec.name
            continue
        candidate = Path(selector)
        if candidate.is_file():
            return candidate.stem.lower()
    shells = discover_shells()
    return str(shells[0]["id"]) if shells else ""


def default_shell_path() -> str:
    """Return the executable path of the discovered default shell, or ``""``."""
    name = default_shell_name()
    return (shell_executable(name) or "") if name else ""


def shell_executable(name: str) -> str | None:
    """Probe the host for shell *name* and return its executable path."""
    raw = str(name or "").strip()
    if not raw:
        return None
    if raw.lower() == "auto":
        return default_shell_path()
    candidate = Path(raw)
    if candidate.is_absolute() or "/" in raw or "\\" in raw:
        return str(candidate) if candidate.is_file() else None
    spec = _spec_for(raw)
    if spec is not None:
        return _probe_spec(spec)
    found = shutil.which(raw, path=_probe_search_path())
    return str(Path(found).resolve()) if found else None


def shell_available(name: str) -> bool:
    """Return True when shell *name* probes to an executable on this host."""
    return shell_executable(name) is not None


def resolve_shell(terminal: str) -> str:
    """Resolve *terminal* to an available concrete shell name or ``""``.

    ``auto`` uses :func:`default_shell_name`; an explicit shell is accepted
    only when probing finds it on this host.  Unavailable selectors return
    ``""`` so callers can report the real available set instead of silently
    substituting a hardcoded fallback.
    """
    raw = str(terminal or "").strip()
    if not raw or raw.lower() == "auto":
        return default_shell_name()
    spec = _spec_for(raw)
    if spec is not None:
        return spec.name if _probe_spec(spec) else ""
    return raw if shell_executable(raw) else ""


def shell_launch_argv(terminal: str) -> list[str]:
    """Build the interactive launch argv for a probed shell."""
    name = resolve_shell(terminal)
    if not name:
        raise FileNotFoundError(f"no usable shell found on this system for {terminal!r}")
    executable = shell_executable(name)
    if not executable:
        raise FileNotFoundError(f"shell executable not found for {name!r}")
    spec = _spec_for(name)
    return [executable, *(spec.interactive_args if spec is not None else ())]


def shell_one_shot_argv(terminal: str, command: str) -> list[str] | None:
    """Build the one-shot command argv for a probed shell, or ``None``."""
    name = resolve_shell(terminal)
    if not name:
        return None
    executable = shell_executable(name)
    if not executable:
        return None
    spec = _spec_for(name)
    if spec is None:
        return [executable, "-c", command]
    if spec.interpreter_flag:
        return [executable, spec.interpreter_flag, command]
    return [executable, *spec.one_shot_args, command]


def marker_cmd(terminal: str, marker: str) -> str:
    """Return the shell command that prints *marker* (plus exit code)."""
    spec = _spec_for(terminal)
    fmt = spec.marker if spec is not None else "echo {}"
    return fmt.format(marker)
