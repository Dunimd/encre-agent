#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# See the LICENSE file in the project root for license information.

"""Plugin SDK conformance: plugins use the SDK, never the internals.

Three layers enforce the boundary with explicitly distinct scopes:

* this module -- the **source** gate.  The plugin loader calls
  :func:`enforce` before executing a plugin module, and
  :func:`scan_tree` scans every ``.py`` file in the plugin package under the
  full ``strict`` rules when ``strict=True`` (third-party/user plugins): only
  public ``encre.pluginapi`` facades (and names in their explicit ``__all__``
  tables) and non-capability standard library modules may be imported.  Raw
  capability modules/clients (``socket``, ``subprocess``, ``ctypes``,
  ``smtplib``, ``httpx``, ``urllib.request``, ...), internal
  ``encre.*``/``encre_agent.*`` modules, private SDK helper modules
  (``encre.pluginapi._*``), non-exported SDK names
  (``from encre.pluginapi import os as po``), non-literal dynamic imports,
  non-literal or underscore ``getattr`` probing and frame/function
  introspection (``__globals__``, ``__closure__``, ``gi_frame``, ...) are
  rejected.  Directory names never grant an exemption: a third-party plugin
  cannot bypass the gate by placing code under ``skills/``.

  **Bundled skill CLI scripts only**: the trusted bundled skill and tool
  packages (``core/ea_tools/ea-skill-*`` / ``ea-tool-*``) ship helper scripts
  under their ``skills/`` subtree that the Bash tool launches as sandboxed
  child processes (never imported into the host plugin runtime).
  :func:`scan_bundled_skill_scripts`
  is the single place that applies the ``standalone_script=True`` rule to
  those files: raw process/network libraries are permitted for the child
  script, while internal ``encre.*`` (outside public ``encre.pluginapi``
  exports) and ``encre_agent`` imports, private ``encre.pluginapi._*``
  submodules, non-exported pluginapi names, non-literal dynamic imports (in
  ``strict`` mode), dangerous introspection attributes/subscript keys and
  non-literal/underscore ``getattr`` remain forbidden.  Third-party plugin
  trees never qualify for this rule.

  Bundled ``ea-connector-*`` packages are product gateway adapters running in
  the gateway process (exempt from plugin-loader ``sdk_guard`` via
  ``BUNDLED``/``MANDATORY`` source).
* :mod:`encre.sandbox.guard` -- the **runtime** gate.  Even a plugin that
  smuggles a capability in at runtime has no granted frame, so the raw
  operation is denied at the audit hook.
"""

from __future__ import annotations

import ast
import os
import sys
import sysconfig
from pathlib import Path
from typing import Iterable

from encre.logging_config import get_logger

from encre.plugins._sdk_guard_ast import (
    FORBIDDEN_ATTRS,
    FORBIDDEN_CALLS,
    FORBIDDEN_FROM_OS,
    FORBIDDEN_MODULES,
    INTERNAL_PACKAGES,
    SDK_PACKAGE,
    PluginRejected,
    SdkViolation,
)
from encre.plugins._sdk_guard_analyzer import _Analyzer

logger = get_logger(__name__)

__all__ = [
    "FORBIDDEN_ATTRS",
    "FORBIDDEN_CALLS",
    "FORBIDDEN_FROM_OS",
    "FORBIDDEN_MODULES",
    "INTERNAL_PACKAGES",
    "SDK_PACKAGE",
    "PluginRejected",
    "SdkViolation",
    "enforce",
    "is_bundled_skill_cli_script",
    "scan_bundled_skill_scripts",
    "scan_source",
    "scan_tree",
    "summarise",
]


def _dedup(violations: Iterable[SdkViolation]) -> list[SdkViolation]:
    seen: set[tuple[int, str, str]] = set()
    unique: list[SdkViolation] = []
    for item in violations:
        key = (item.line, item.rule, item.detail)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return sorted(unique, key=lambda item: (item.line, item.rule, item.detail))


def scan_source(
    path: str | os.PathLike[str],
    source: str | None = None,
    *,
    strict: bool = True,
    standalone_script: bool = False,
) -> list[SdkViolation]:
    """Scan one Python source file for SDK-conformance violations.

    Args:
        path: File path, used for the report and for a default read.
        source: Optional pre-read source text.
        strict: When ``True`` (default), non-literal dynamic imports
            (``__import__(var)``, ``importlib.import_module(var)``) and
            non-literal/underscore ``getattr`` probing are rejected; literal
            dangerous import/call targets are rejected in both modes.
        standalone_script: When ``True``, raw process/network libraries are
            allowed while internal ``encre.*``/``encre_agent`` imports,
            private/non-exported ``pluginapi`` names, introspection
            attributes/subscript keys and non-literal/underscore ``getattr``
            stay forbidden.  Reserved for :func:`scan_bundled_skill_scripts`
            (trusted ``ea-skill-*`` CLI scripts launched as isolated child
            processes); plugin modules, including files under any
            ``skills/`` directory of a third-party plugin, must use ``False``.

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

    analyzer = _Analyzer(str(path), strict=strict, standalone_script=standalone_script)
    analyzer.visit(tree)
    return _dedup(analyzer.out)


def _iter_python_files(root: Path, *, include_skills: bool) -> Iterable[Path]:
    for file in sorted(root.rglob("*.py")):
        if "__pycache__" in file.parts or ".git" in file.parts:
            continue
        if not include_skills and "skills" in file.relative_to(root).parts:
            continue
        yield file


def is_bundled_skill_cli_script(path: str | os.PathLike[str], root: str | os.PathLike[str] | None = None) -> bool:
    """True only for a CLI script inside a trusted bundled skill/tool bundle.

    The first path component below *root* (default: the repository
    ``core/ea_tools`` checkout) must be an ``ea-skill-*`` or ``ea-tool-*``
    plugin package and the file must live under a ``skills/`` subtree of that
    package.  Third-party plugin trees never qualify.
    """
    p = Path(path)
    if root is None:
        candidate = Path(__file__).resolve().parents[3] / "core" / "ea_tools"
        if not candidate.is_dir():
            return False
        root = candidate
    base = Path(root)
    try:
        rel = p.resolve().relative_to(base.resolve())
    except (ValueError, OSError):
        return False
    parts = rel.parts
    return (
        len(parts) >= 3
        and parts[0].startswith(("ea-skill-", "ea-tool-"))
        and "skills" in parts[1:]
    )


def scan_bundled_skill_scripts(
    root: str | os.PathLike[str],
    *,
    strict: bool = True,
) -> list[SdkViolation]:
    """Scan trusted bundled skill/tool CLI scripts with the standalone rule.

    This is the only scanner that applies ``standalone_script=True`` (see
    :func:`is_bundled_skill_cli_script`).  It is called on the bundled
    ``core/ea_tools`` tree by ``arch_check.plugin_sdk_bypasses``; third-party
    plugins never pass through this exemption because :func:`enforce` and
    :func:`scan_tree` always scan with ``standalone_script=False``.
    """
    base = Path(root)
    if not base.exists():
        return []
    out: list[SdkViolation] = []
    for file in _iter_python_files(base, include_skills=True):
        if not is_bundled_skill_cli_script(file, base):
            continue
        out.extend(scan_source(file, strict=strict, standalone_script=True))
    return out


def scan_tree(
    root: str | os.PathLike[str],
    *,
    strict: bool = True,
    include_skills: bool = True,
) -> list[SdkViolation]:
    """Scan every Python file under *root* with the in-process plugin rules.

    All files -- including anything under a ``skills/`` directory -- are
    scanned with ``standalone_script=False``: directory names grant no
    exemption to third-party plugins.  Pass ``include_skills=False`` only when
    a caller intentionally wants to ignore files under ``skills/`` subtrees
    (the default includes and scans them).
    """
    base = Path(root)
    if not base.exists():
        return []
    out: list[SdkViolation] = []
    for file in _iter_python_files(base, include_skills=include_skills):
        out.extend(scan_source(file, strict=strict))
    return out


def _is_shared_module_dir(parent: Path) -> bool:
    """True for ``site-packages`` / top-level ``sys.path`` roots (not plugin roots)."""
    if parent.name in ("site-packages", "dist-packages"):
        return True
    try:
        resolved = parent.resolve()
    except OSError:
        resolved = parent.absolute()
    for entry in sys.path:
        if not entry or not isinstance(entry, str):
            continue
        try:
            if Path(entry).resolve() == resolved:
                return True
        except OSError:
            continue
    return False


def _is_stdlib_dir(parent: Path) -> bool:
    """True for stdlib directories (excluding third-party ``site-packages``)."""
    try:
        resolved = parent.resolve()
    except OSError:
        resolved = parent.absolute()
    if "site-packages" in resolved.parts or "dist-packages" in resolved.parts:
        return False
    paths = sysconfig.get_paths()
    for key in ("stdlib", "platstdlib"):
        raw = paths.get(key)
        if not raw:
            continue
        base = Path(raw).resolve()
        if resolved == base or base in resolved.parents:
            return True
    return False


def _enforce_file_scan(target: Path, *, strict: bool) -> list[SdkViolation]:
    """Scan *target* and the plugin package/directory it belongs to."""
    parent = target.parent
    try:
        resolved_target = target.resolve()
    except OSError:
        resolved_target = target.absolute()
    harness_pkg = Path(__file__).resolve().parents[1]
    if resolved_target == harness_pkg or harness_pkg in resolved_target.parents:
        # Harness's own source tree (e.g. pluginapi/ itself) is never a plugin
        # package root: only check the requested module file.
        return scan_source(target, strict=strict)
    if _is_stdlib_dir(parent):
        return scan_source(target, strict=strict)

    markers = ("manifest.json", "encre-plugin.json", "__init__.py", "pyproject.toml")
    is_package_root = target.name in ("plugin.py", "__init__.py") or any(
        (parent / name).is_file() for name in markers
    )
    if is_package_root and not _is_shared_module_dir(parent):
        return scan_tree(parent, strict=strict, include_skills=True)

    # Single-file plugin or entry inside a shared ``sys.path``/``site-packages``
    # directory: scan non-recursive sibling ``.py`` files plus a subdirectory
    # matching the module stem (never unrelated subpackages of a shared root),
    # so a clean entry module cannot hide a sibling ``evil.py`` on ``sys.path``.
    candidates = [target]
    seen = {target.name}
    for sibling in sorted(parent.glob("*.py")):
        if sibling.name not in seen and "__pycache__" not in sibling.parts:
            seen.add(sibling.name)
            candidates.append(sibling)
    out: list[SdkViolation] = []
    for file in candidates:
        out.extend(scan_source(file, strict=strict))
    stem_dir = parent / target.stem
    if stem_dir.is_dir() and "__pycache__" not in stem_dir.parts:
        out.extend(scan_tree(stem_dir, strict=strict, include_skills=True))
    return _dedup(out)


def enforce(
    path: str | os.PathLike[str],
    *,
    strict: bool = True,
    plugin: str = "",
) -> list[SdkViolation]:
    """Check a plugin before it is loaded.

    The plugin loader invokes this with ``strict=True`` for third-party/user
    plugins (aborting load on any violation).  Every Python file in the plugin
    package is scanned with ``standalone_script=False``; a ``skills/``
    directory name never exempts third-party code.  Passing a single
    ``plugin.py`` (or any package ``__init__.py``) still scans its whole
    plugin directory so a clean entry file cannot smuggle a sibling
    ``evil.py`` past the gate.

    Args:
        path: Plugin file or package directory.
        strict: When ``True``, raise :class:`PluginRejected` on any violation
            and reject non-literal dynamic imports.  When ``False``, return
            violations for reporting and skip non-literal dynamic-import
            rejections.
        plugin: Plugin name, for the rejection message.

    Returns:
        The violations found (always empty in strict mode; it raises).

    Raises:
        PluginRejected: *strict* and the plugin bypasses the SDK.
    """
    target = Path(path)
    violations = (
        scan_tree(target, strict=strict, include_skills=True)
        if target.is_dir()
        else _enforce_file_scan(target, strict=strict)
    )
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
        "[plugins.sdk_guard] {} bundled SDK violation(s) in {}",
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
