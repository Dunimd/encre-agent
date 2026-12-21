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

"""Plugin SDK conformance: plugins use the SDK, never the internals.

Two layers implement the same rule, so a plugin cannot satisfy one and
bypass the other:

* this module -- the **source** gate.  The plugin loader calls
  :func:`enforce` before executing a plugin module; ``arch_check`` calls
  :func:`scan_tree` over the bundled plugin tree.  A plugin may import
  ``encre.pluginapi.*`` (the frozen SDK) and the standard library, nothing
  else: raw capability modules (``socket``, ``subprocess``, ``ctypes``,
  ``mmap``, registries) and ``encre`` internals are rejected.
* :mod:`encre.sandbox.guard` -- the **runtime** gate.  Even a plugin that
  smuggles a capability in through ``__import__`` has no granted frame, so
  the raw operation is denied at the audit hook.

The SDK is the only sanctioned path because it applies the policy (path
confinement, egress rules, permission checks) on the way through.  A plugin
that re-implements the capability would skip that policy -- which is exactly
the jailbreak this module exists to prevent.  Missing SDK capability is a
base gap: add it to ``encre.pluginapi`` (backed by a seam) rather than
letting the plugin import the internal module.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "PluginRejected",
    "SdkViolation",
    "enforce",
    "scan_source",
    "scan_tree",
]


class PluginRejected(PermissionError):
    """Raised when a plugin bypasses the SDK; the plugin is not loaded."""


#: Modules a plugin must never import: each one hands it a raw capability
#: the sandbox would otherwise mediate (or the machinery to load one).
FORBIDDEN_MODULES: frozenset[str] = frozenset({
    "socket",
    "socketserver",
    "subprocess",
    "multiprocessing",
    "pty",
    "fcntl",
    "termios",
    "resource",
    "ctypes",
    "mmap",
    "http.client",
    "urllib.request",
    "urllib3",
    "smtplib",
    "ftplib",
    "telnetlib",
    "paramiko",
    "winreg",
    "_winreg",
    "_winapi",
    "asyncio.subprocess",
    "importlib.machinery",
    "importlib.util",
})

#: The one internal package a plugin may import.
SDK_PACKAGE = "encre.pluginapi"

#: Internal package roots a plugin must not import directly.
INTERNAL_PACKAGES: tuple[str, ...] = ("encre",)

#: Raw OS calls detected by attribute, even when the module import looked
#: harmless (``from os import system`` is caught by the import check below).
FORBIDDEN_CALLS: frozenset[str] = frozenset({
    "os.system",
    "os.popen",
    "os.fork",
    "os.forkpty",
    "os.execv",
    "os.execve",
    "os.execl",
    "os.execle",
    "os.execlp",
    "os.execlpe",
    "os.execvp",
    "os.execvpe",
    "os.spawnl",
    "os.spawnle",
    "os.spawnlp",
    "os.spawnlpe",
    "os.spawnv",
    "os.spawnve",
    "os.spawnvp",
    "os.spawnvpe",
    "os.posix_spawn",
    "os.posix_spawnp",
    "os.startfile",
    "os.kill",
    "os.killpg",
    "builtins.__import__",
    "importlib.import_module",
})

#: ``from os import system`` style imports of a capability-bearing name.
FORBIDDEN_FROM_OS: frozenset[str] = frozenset({
    "system",
    "popen",
    "fork",
    "forkpty",
    "spawnl",
    "spawnle",
    "spawnlp",
    "spawnlpe",
    "spawnv",
    "spawnve",
    "spawnvp",
    "spawnvpe",
    "posix_spawn",
    "posix_spawnp",
    "startfile",
    "kill",
    "killpg",
})


@dataclass(frozen=True, slots=True)
class SdkViolation:
    """One SDK-conformance SdkViolation, with the exact location."""

    path: str
    line: int
    rule: str
    detail: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.rule} ({self.detail})"


def _module_matches(module: str, forbidden: str) -> bool:
    """True when *module* is *forbidden* or lives under it."""
    return module == forbidden or module.startswith(forbidden + ".")


def _is_forbidden_module(module: str) -> bool:
    """True when importing *module* would hand the plugin a raw capability."""
    return any(_module_matches(module, bad) for bad in FORBIDDEN_MODULES)


def _is_internal_module(module: str) -> bool:
    """True when *module* is an internal package the SDK does not expose."""
    if not any(_module_matches(module, root) for root in INTERNAL_PACKAGES):
        return False
    return not _module_matches(module, SDK_PACKAGE)


def _call_name(node: ast.AST) -> str:
    """Dotted name of a call target (``os.system``), or an empty string."""
    parts: list[str] = []
    current: Any = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
    return ".".join(reversed(parts))


def scan_source(path: str | os.PathLike[str], source: str | None = None) -> list[SdkViolation]:
    """Scan one plugin source file for SDK-conformance violations.

    Args:
        path: File path, used for the report and for a default read.
        source: Optional pre-read source text.

    Returns:
        Violations in line order; empty means the file is conformant.
    """
    text = source
    if text is None:
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except OSError:
            return []
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [SdkViolation(str(path), exc.lineno or 0, "syntax", str(exc.msg))]

    name = str(path)
    out: list[SdkViolation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_forbidden_module(alias.name):
                    out.append(SdkViolation(name, node.lineno, "raw-module", alias.name))
                elif _is_internal_module(alias.name):
                    out.append(SdkViolation(name, node.lineno, "internal-import", alias.name))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            module = node.module
            if _is_forbidden_module(module):
                out.append(SdkViolation(name, node.lineno, "raw-module", module))
            elif _is_internal_module(module):
                out.append(SdkViolation(name, node.lineno, "internal-import", module))
            elif module == "os":
                for alias in node.names:
                    if alias.name in FORBIDDEN_FROM_OS:
                        out.append(SdkViolation(name, node.lineno, "raw-call", f"os.{alias.name}"))
        elif isinstance(node, ast.Call):
            called = _call_name(node.func)
            if called in FORBIDDEN_CALLS:
                out.append(SdkViolation(name, node.lineno, "raw-call", called))
            elif called in ("__import__", "importlib.import_module") and node.args:
                literal = node.args[0]
                if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
                    target = literal.value
                    if _is_forbidden_module(target) or _is_internal_module(target):
                        out.append(SdkViolation(name, node.lineno, "dynamic-import", target))
    return sorted(out, key=lambda item: (item.line, item.rule))


def scan_tree(root: str | os.PathLike[str]) -> list[SdkViolation]:
    """Scan every Python file under *root* (one implementation for the gate)."""
    base = Path(root)
    if not base.exists():
        return []
    out: list[SdkViolation] = []
    for file in sorted(base.rglob("*.py")):
        if "__pycache__" in file.parts:
            continue
        out.extend(scan_source(file))
    return out


def enforce(
    path: str | os.PathLike[str],
    *,
    strict: bool,
    plugin: str = "",
) -> list[SdkViolation]:
    """Check a plugin before it is loaded.

    Args:
        path: Plugin file or package directory.
        strict: Third-party plugins are rejected on any SdkViolation.  Bundled
            plugins are first-party code under the arch-gate ratchet, so the
            violations are returned for reporting instead of aborting the
            product at startup.
        plugin: Plugin name, for the rejection message.

    Returns:
        The violations found (always empty in strict mode; it raises).

    Raises:
        PluginRejected: *strict* and the plugin bypasses the SDK.
    """
    target = Path(path)
    violations = scan_tree(target) if target.is_dir() else scan_source(target)
    if not violations:
        return []
    if strict:
        head = "; ".join(str(item) for item in violations[:5])
        more = "" if len(violations) <= 5 else f" (+{len(violations) - 5} more)"
        raise PluginRejected(
            f"plugin '{plugin or target.name}' bypasses the plugin SDK: {head}{more}. "
            f"Import {SDK_PACKAGE} instead of internal or raw-capability modules."
        )
    logger.debug(
        "[plugins.sdk_guard] {} bundled SdkViolation(s) in {}",
        len(violations),
        plugin or target.name,
    )
    return violations


def summarise(violations: Iterable[SdkViolation]) -> dict[str, int]:
    """Count violations per rule (used by the arch gate report)."""
    counts: dict[str, int] = {}
    for item in violations:
        counts[item.rule] = counts.get(item.rule, 0) + 1
    return counts
