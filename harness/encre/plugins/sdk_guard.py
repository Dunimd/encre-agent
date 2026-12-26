#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# See the LICENSE file in the project root for license information.

"""Plugin SDK conformance: plugins use the SDK, never the internals.

Three layers enforce the boundary with explicitly distinct scopes:

* this module -- the **source** gate.  The plugin loader calls
  :func:`enforce` before executing a plugin module.  Non-``/skills/`` plugin
  modules are scanned under the full ``strict`` rules when ``strict=True``
  (third-party/user plugins): only public ``encre.pluginapi`` facades (and
  names in their explicit ``__all__`` tables) and non-capability standard
  library modules may be imported.  Raw capability modules/clients
  (``socket``, ``subprocess``, ``ctypes``, ``smtplib``, ``httpx``,
  ``urllib.request``, ...), internal ``encre.*``/``encre_agent.*`` modules,
  private SDK helper modules (``encre.pluginapi._*``), non-exported SDK names
  (``from encre.pluginapi import os as po``), non-literal dynamic imports,
  non-literal or underscore ``getattr`` probing and frame/function
  introspection (``__globals__``, ``__closure__``, ``gi_frame``, ...) are
  rejected.

  ``/skills/`` scripts are standalone CLI scripts launched as child processes
  by the Bash tool under command approvals and the sandbox -- they are not
  imported into the host process.  Bundled and third-party ``/skills/`` Python
  scripts are held to the **exact same** unified rule
  (``standalone_script=True``, applied by :func:`scan_tree` and
  ``arch_check.plugin_sdk_bypasses`` alike): raw process/network libraries are
  permitted for the child script, while internal ``encre.*`` (outside public
  ``encre.pluginapi`` exports) and ``encre_agent`` imports, private
  ``encre.pluginapi._*`` submodules, non-exported pluginapi names,
  non-literal dynamic imports (in ``strict`` mode), dangerous introspection
  attributes/subscript keys and non-literal/underscore ``getattr`` remain
  forbidden.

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

logger = get_logger(__name__)
from encre.plugins._sdk_guard_ast import (
    FORBIDDEN_ATTRS,
    FORBIDDEN_CALLS,
    FORBIDDEN_FROM_OS,
    FORBIDDEN_MODULES,
    INTERNAL_PACKAGES,
    SDK_PACKAGE,
    PluginRejected,
    SdkViolation,
    _BARE_DANGEROUS_BUILTINS,
    _BENIGN_GETATTR_DUNDERS,
    _BUILTINS_MODULES,
    _DANGEROUS_GETATTR_NAMES,
    _DYNAMIC_IMPORT_NAMES,
    _FORBIDDEN_FROM_MEMBERS,
    _FORBIDDEN_SDK_NAMES,
    _INTROSPECTION_CALLS,
    _STRICT_FS_CALLS,
    _STRICT_FS_FROM_OS,
    _call_name,
    _callee_unsafe_details,
    _dynamic_target_allowed,
    _fold_str,
    _is_forbidden_module,
    _is_forbidden_sys_attr,
    _is_internal_module,
    _is_sdk_facade_module,
    _module_matches,
    _resolve_alias,
    _sdk_exports,
    _standalone_dynamic_allowed,
)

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
    "scan_skill_scripts",
    "scan_source",
    "scan_tree",
    "summarise",
]


class _Analyzer(ast.NodeVisitor):
    """Stateful AST walker tracking import aliases and scope-independent bindings."""

    def __init__(self, filename: str, *, strict: bool, standalone_script: bool = False) -> None:
        self.filename = filename
        self.strict = strict
        self.standalone_script = standalone_script
        self.out: list[SdkViolation] = []
        self.aliases: dict[str, str] = {}
        self.module_aliases: dict[str, str] = {}
        self.raw_module_aliases: set[str] = set()
        self.star_imports: list[str] = []
        self.direct_call_funcs: set[int] = set()
        self.consts: dict[str, str] = {}
        self.exports = _sdk_exports()
        self.facade_modules = set(self.exports)

    def add(self, line: int, rule: str, detail: str) -> None:
        self.out.append(SdkViolation(self.filename, int(line or 0), rule, detail))

    # -- Imports -----------------------------------------------------

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            mod = alias.name
            local = alias.asname or mod.split(".")[0]
            bound_mod = mod if alias.asname else mod.split(".")[0]
            self.aliases[local] = mod if alias.asname else bound_mod
            self.module_aliases[local] = bound_mod
            if self.strict and mod.split(".")[0] in _BUILTINS_MODULES:
                self.raw_module_aliases.add(local)
                self.add(node.lineno, "raw-module", mod)
            elif _is_forbidden_module(mod):
                if not self.standalone_script:
                    self.raw_module_aliases.add(local)
                    self.add(node.lineno, "raw-module", mod)
            elif _is_internal_module(mod):
                # ``import urllib.request`` binds the package root ``urllib``
                # to the package itself; internal ``encre.*`` roots bind the
                # root package too, so raw-marking is only for local bindings
                # that actually denote the raw submodule.
                if alias.asname or "." not in mod:
                    self.raw_module_aliases.add(local)
                self.add(node.lineno, "internal-import", mod)
            elif mod != SDK_PACKAGE and _module_matches(mod, SDK_PACKAGE) and not _is_sdk_facade_module(mod):
                self.add(node.lineno, "internal-import", mod)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level and node.level > 0:
            self.generic_visit(node)
            return
        module = node.module or ""
        if self.strict and module.split(".")[0] in _BUILTINS_MODULES:
            self.add(node.lineno, "raw-module", module)
            for alias in node.names:
                local = alias.asname or alias.name
                self.aliases[local] = f"{module}.{alias.name}" if alias.name != "*" else module
                self.raw_module_aliases.add(local)
            self.generic_visit(node)
            return
        if module == "encre" and all(a.name == "pluginapi" for a in node.names) and node.names:
            for alias in node.names:
                local = alias.asname or alias.name
                self.aliases[local] = SDK_PACKAGE
                self.module_aliases[local] = SDK_PACKAGE
            self.generic_visit(node)
            return
        if _is_forbidden_module(module) and not self.standalone_script:
            self.add(node.lineno, "raw-module", module)
            for alias in node.names:
                local = alias.asname or alias.name
                self.aliases[local] = f"{module}.{alias.name}" if alias.name != "*" else module
                self.module_aliases[local] = module
                self.raw_module_aliases.add(local)
            if any(a.name == "*" for a in node.names):
                self.star_imports.append(module)
            self.generic_visit(node)
            return
        if _module_matches(module, SDK_PACKAGE):
            if not _is_sdk_facade_module(module):
                self.add(node.lineno, "internal-import", module)
                for alias in node.names:
                    local = alias.asname or alias.name
                    self.aliases[local] = f"{module}.{alias.name}"
                    self.raw_module_aliases.add(local)
            else:
                allowed = self.exports[module]
                for alias in node.names:
                    local = alias.asname or alias.name
                    name = alias.name
                    if name == "*":
                        self.add(node.lineno, "sdk-export", f"wildcard import from {module}")
                        continue
                    if name not in allowed or name.startswith("_") or name in _FORBIDDEN_SDK_NAMES:
                        self.add(node.lineno, "sdk-export", f"{module}.{name}")
                    # Track alias bindings even for rejected imports so calls
                    # like ``po.open(...)`` are resolved back to ``os.open``.
                    if module == SDK_PACKAGE and f"{SDK_PACKAGE}.{name}" in self.facade_modules:
                        full = f"{SDK_PACKAGE}.{name}"
                        self.aliases[local] = full
                        self.module_aliases[local] = full
                    elif module == SDK_PACKAGE and name in _FORBIDDEN_SDK_NAMES:
                        self.aliases[local] = name
                        self.module_aliases[local] = name
                        self.raw_module_aliases.add(local)
                    else:
                        self.aliases[local] = f"{module}.{name}"
            self.generic_visit(node)
            return
        if _is_internal_module(module):
            self.add(node.lineno, "internal-import", module)
            for alias in node.names:
                local = alias.asname or alias.name
                self.aliases[local] = f"{module}.{alias.name}"
            self.generic_visit(node)
            return
        if module == "os":
            for alias in node.names:
                local = alias.asname or alias.name
                self.aliases[local] = f"os.{alias.name}"
                if alias.name in FORBIDDEN_FROM_OS and not self.standalone_script:
                    self.add(node.lineno, "raw-call", f"os.{alias.name}")
                    self.raw_module_aliases.add(local)
                elif self.strict and not self.standalone_script and alias.name in _STRICT_FS_FROM_OS:
                    self.add(node.lineno, "raw-call", f"os.{alias.name}")
                    self.raw_module_aliases.add(local)
        else:
            forbidden_members = _FORBIDDEN_FROM_MEMBERS.get(module, frozenset())
            for alias in node.names:
                local = alias.asname or alias.name
                self.aliases[local] = f"{module}.{alias.name}" if module else alias.name
                if self.strict and alias.name in forbidden_members:
                    self.add(node.lineno, "forbidden-import", f"{module}.{alias.name}")
                if (
                    self.strict
                    and not self.standalone_script
                    and module in ("posix", "nt")
                    and alias.name in _STRICT_FS_FROM_OS
                ):
                    self.add(node.lineno, "raw-call", f"{module}.{alias.name}")
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        self._track_value_binding(node.value, node.targets, node.lineno)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self._track_value_binding(node.value, [node.target], node.lineno)
        self.generic_visit(node)

    def _is_module_reference(self, node: ast.AST, resolved: str) -> bool:
        if resolved in self.facade_modules:
            return True
        dotted = _call_name(node)
        head = dotted.split(".")[0] if dotted else ""
        return bool(dotted) and resolved == self.module_aliases.get(head)

    def _track_value_binding(self, value: ast.AST, targets: list[ast.AST], lineno: int) -> None:
        for target in targets:
            if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)):
                t_elts = target.elts
                v_elts = value.elts
                if len(t_elts) == len(v_elts) and not any(
                    isinstance(e, ast.Starred) for e in (*t_elts, *v_elts)
                ):
                    for t_elt, v_elt in zip(t_elts, v_elts):
                        self._track_value_binding(v_elt, [t_elt], lineno)
                    continue
            if isinstance(target, ast.Name):
                folded_const = _fold_str(value, self.consts)
                if folded_const is not None:
                    self.consts[target.id] = folded_const
                else:
                    self.consts.pop(target.id, None)
            self._bind_one_value(value, target, lineno)

    def _bind_one_value(self, value: ast.AST, target: ast.AST, lineno: int) -> None:
        if not isinstance(target, ast.Name):
            return
        tid = target.id
        target_expr: str | None = None
        rhs_dotted = _call_name(value)
        if rhs_dotted:
            target_expr = _resolve_alias(rhs_dotted, self.aliases)
        elif isinstance(value, ast.Subscript):
            key = _fold_str(value.slice)
            base_dotted = _call_name(value.value)
            base_resolved = _resolve_alias(base_dotted, self.aliases) if base_dotted else ""
            if key == "__import__":
                target_expr = "builtins.__import__"
            elif (
                key is not None
                and base_resolved
                and self._is_module_reference(value.value, base_resolved)
            ):
                target_expr = f"{base_resolved}.{key}"
        elif isinstance(value, ast.Call):
            fn_dotted = _call_name(value.func)
            fn_resolved = _resolve_alias(fn_dotted, self.aliases) if fn_dotted else ""
            if (fn_resolved in ("getattr", "builtins.getattr") or fn_dotted == "getattr") and len(value.args) >= 2:
                arg0_dotted = _call_name(value.args[0])
                arg0_res = _resolve_alias(arg0_dotted, self.aliases) if arg0_dotted else ""
                key = _fold_str(value.args[1])
                if key is not None and arg0_res:
                    target_expr = f"{arg0_res}.{key}"
            elif fn_resolved in _DYNAMIC_IMPORT_NAMES or fn_dotted in _DYNAMIC_IMPORT_NAMES:
                if value.args:
                    lit = _fold_str(value.args[0])
                    if lit is not None and (_is_forbidden_module(lit) or _is_internal_module(lit)):
                        target_expr = lit

        if target_expr is None:
            return
        if target_expr in _DYNAMIC_IMPORT_NAMES or (
            target_expr.endswith(".import_module") and "importlib" in target_expr
        ):
            self.aliases[tid] = target_expr if target_expr in _DYNAMIC_IMPORT_NAMES else "importlib.import_module"
            self.raw_module_aliases.add(tid)
            if self.strict and not self.standalone_script:
                self.add(lineno, "dynamic-import", f"alias of dynamic import {target_expr}")
            return
        self.aliases[tid] = target_expr
        if target_expr in self.facade_modules or target_expr in self.module_aliases.values():
            self.module_aliases[tid] = target_expr
        if target_expr in FORBIDDEN_CALLS and not self.standalone_script:
            self.raw_module_aliases.add(tid)

    # -- Attribute access & calls ------------------------------------

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if node.attr in FORBIDDEN_ATTRS:
            self.add(node.lineno, "forbidden-attr", node.attr)
        dotted = _call_name(node)
        resolved = _resolve_alias(dotted, self.aliases) if dotted else ""
        if _is_forbidden_sys_attr(resolved):
            self.add(node.lineno, "forbidden-attr", resolved)
        if self.strict and not self.standalone_script and resolved:
            if (resolved in FORBIDDEN_CALLS and resolved not in _DYNAMIC_IMPORT_NAMES) or resolved in _STRICT_FS_CALLS:
                self.add(node.lineno, "raw-call", resolved)
        self._check_facade_attribute(node)
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        key = _fold_str(node.slice, self.consts)
        base_dotted = _call_name(node.value)
        base_resolved = _resolve_alias(base_dotted, self.aliases) if base_dotted else ""
        if _is_forbidden_sys_attr(base_resolved):
            self.add(node.lineno, "forbidden-attr", base_resolved)
        if self.strict and key is not None and (
            key in FORBIDDEN_ATTRS or (key.startswith("__") and key.endswith("__"))
        ):
            self.add(node.lineno, "forbidden-attr", f"subscript key {key!r}")
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if self.strict and isinstance(node.ctx, ast.Load):
            if node.id in ("__builtins__", "__loader__", "__path__"):
                self.add(node.lineno, "forbidden-name", f"{node.id} reference")
            elif node.id in _BARE_DANGEROUS_BUILTINS and id(node) not in self.direct_call_funcs:
                self.add(node.lineno, "forbidden-name", f"bare reference to {node.id}")
        self.generic_visit(node)

    def _check_facade_attribute(self, node: ast.Attribute) -> None:
        dotted = _call_name(node)
        if not dotted:
            return
        resolved = _resolve_alias(dotted, self.aliases)
        if not _module_matches(resolved, SDK_PACKAGE):
            return
        if resolved in self.facade_modules:
            # Reference to the facade module object itself (e.g. ``return tools``).
            return
        rest = resolved[len(SDK_PACKAGE) + 1:]
        parts = rest.split(".")
        first = parts[0]
        if first and f"{SDK_PACKAGE}.{first}" in self.facade_modules:
            if len(parts) == 1:
                return
            sub_module = f"{SDK_PACKAGE}.{first}"
            attr = parts[1]
            if attr not in self.exports[sub_module] or attr in _FORBIDDEN_SDK_NAMES:
                self.add(node.lineno, "sdk-export", f"{sub_module}.{attr}")
            return
        # Attribute on root ``encre.pluginapi`` or private helper module.
        if first.startswith("_") or first not in self.exports[SDK_PACKAGE]:
            self.add(node.lineno, "sdk-export", f"{SDK_PACKAGE}.{first}")

    def visit_Call(self, node: ast.Call) -> None:
        self.direct_call_funcs.add(id(node.func))
        called = _call_name(node.func)
        resolved = _resolve_alias(called, self.aliases) if called else ""

        if self.strict:
            if resolved in _INTROSPECTION_CALLS:
                self.add(node.lineno, "forbidden-call", resolved)
            if not self.standalone_script and (
                resolved in _STRICT_FS_CALLS or called in _STRICT_FS_CALLS
            ):
                self.add(node.lineno, "raw-call", resolved or called)
            if not called:
                for detail in _callee_unsafe_details(
                    node.func,
                    self.aliases,
                    self.consts,
                    standalone_script=self.standalone_script,
                ):
                    self.add(node.lineno, "forbidden-callee", detail)

        if resolved in _DYNAMIC_IMPORT_NAMES or called in _DYNAMIC_IMPORT_NAMES:
            self._check_dynamic_import(node, resolved or called)
        elif not self.standalone_script and (resolved in FORBIDDEN_CALLS or called in FORBIDDEN_CALLS):
            self.add(node.lineno, "raw-call", resolved or called)
        elif not self.standalone_script and called:
            head = called.split(".")[0]
            # Star-imported raw functions (e.g. ``from os import *; system(...)``).
            for star in self.star_imports:
                candidate = f"{star}.{called}"
                if candidate in FORBIDDEN_CALLS and "." not in called:
                    self.add(node.lineno, "raw-call", candidate)
                    break
            # Calls into raw capability modules or bound raw-module aliases
            # (``urllib.request.urlopen(...)``, ``sp.run(...)``, ``po.open(...)``).
            if "." in resolved and not resolved.endswith("."):
                last_attr = resolved.rsplit(".", 1)[1]
                # Only treat a dotted call target as a forbidden module call
                # when its root name is actually bound by an import (or
                # resolved from ``from X import Y``), so a local list named
                # ``requests`` is not mistaken for the ``requests`` package.
                from_import = head in self.module_aliases or resolved != called
                if from_import and _is_forbidden_module(resolved):
                    self.add(node.lineno, "raw-call", resolved)
                elif (
                    head in self.raw_module_aliases
                    and last_attr not in FORBIDDEN_ATTRS
                    and not resolved.startswith("urllib.parse.")
                ):
                    self.add(node.lineno, "raw-call", resolved)

        # ``getattr`` constant-folded target checks; strict/standalone also
        # reject non-literal targets and any underscore-prefixed attribute.
        if resolved in ("getattr", "builtins.getattr") or called in ("getattr", "builtins.getattr"):
            if len(node.args) >= 2:
                arg0_dotted = _call_name(node.args[0])
                arg0_resolved = _resolve_alias(arg0_dotted, self.aliases) if arg0_dotted else ""
                folded = _fold_str(node.args[1], self.consts)
                introspection_strict = self.strict or self.standalone_script
                if folded is None:
                    if introspection_strict:
                        self.add(node.lineno, "forbidden-attr", "non-literal getattr target")
                else:
                    attr_name = folded
                    if attr_name in FORBIDDEN_ATTRS:
                        self.add(node.lineno, "forbidden-attr", f"getattr(..., {attr_name!r})")
                    if self.strict and attr_name in _DANGEROUS_GETATTR_NAMES:
                        self.add(node.lineno, "forbidden-attr", f"getattr(..., {attr_name!r})")
                    if _is_sdk_facade_module(arg0_resolved):
                        if attr_name not in self.exports[arg0_resolved] or attr_name.startswith("_"):
                            self.add(node.lineno, "sdk-export", f"{arg0_resolved}.{attr_name}")
                    elif introspection_strict:
                        if attr_name.startswith("_"):
                            self.add(node.lineno, "forbidden-attr", f"getattr(..., {attr_name!r})")
                        joined = f"{arg0_resolved}.{attr_name}" if arg0_resolved else ""
                        if joined and _is_forbidden_sys_attr(joined):
                            self.add(node.lineno, "forbidden-attr", joined)
                        if (
                            self.strict
                            and not self.standalone_script
                            and joined
                            and (joined in FORBIDDEN_CALLS or joined in _DYNAMIC_IMPORT_NAMES)
                        ):
                            self.add(node.lineno, "raw-call", joined)
                    elif (
                        attr_name.startswith("__")
                        and attr_name.endswith("__")
                        and attr_name not in _BENIGN_GETATTR_DUNDERS
                    ):
                        self.add(node.lineno, "forbidden-attr", f"getattr(..., {attr_name!r})")

        self.generic_visit(node)

    def _check_dynamic_import(self, node: ast.Call, label: str) -> None:
        if not node.args:
            if self.strict:
                self.add(node.lineno, "dynamic-import", f"{label}() with no literal target")
            return
        folded = _fold_str(node.args[0], self.consts)
        if folded is None:
            if self.strict:
                self.add(node.lineno, "dynamic-import", f"non-literal argument to {label}")
            return
        allowed = (
            _standalone_dynamic_allowed(folded)
            if self.standalone_script
            else _dynamic_target_allowed(folded)
        )
        if not allowed:
            self.add(node.lineno, "dynamic-import", folded)

    def generic_visit(self, node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            self.visit(child)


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
        standalone_script: When ``True`` (``/skills/`` child-process CLI
            scripts, bundled and third-party alike), raw process/network
            libraries are allowed while internal ``encre.*``/``encre_agent``
            imports, private/non-exported ``pluginapi`` names, introspection
            attributes/subscript keys and non-literal/underscore ``getattr``
            stay forbidden.  Non-``/skills/`` plugin modules must use the
            default ``False``.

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


def _is_skills_script(file: Path, base: Path) -> bool:
    rel_parts = file.relative_to(base).parts if file.is_relative_to(base) else ()
    return "skills" in rel_parts or "/skills/" in file.as_posix()


def scan_tree(
    root: str | os.PathLike[str],
    *,
    strict: bool = True,
    include_skills: bool = True,
) -> list[SdkViolation]:
    """Scan Python files under *root*, including ``/skills/`` scripts by default.

    Non-``/skills/`` modules use the ``strict`` plugin-module rules; files under
    ``/skills/`` use ``standalone_script=True`` so bundled and third-party skill
    scripts obey identical static rules.
    """
    base = Path(root)
    if not base.exists():
        return []
    out: list[SdkViolation] = []
    for file in _iter_python_files(base, include_skills=include_skills):
        out.extend(
            scan_source(
                file,
                strict=strict,
                standalone_script=_is_skills_script(file, base),
            )
        )
    return out


def scan_skill_scripts(
    root: str | os.PathLike[str],
    *,
    strict: bool = True,
) -> list[SdkViolation]:
    """Scan Python scripts located under any ``skills/`` directory below *root*.

    Applies the unified ``standalone_script=True`` rules to every skill script
    (``core/ea_tools/**/skills/**/*.py`` and third-party equivalents alike).
    """
    base = Path(root)
    if not base.exists():
        return []
    out: list[SdkViolation] = []
    for file in _iter_python_files(base, include_skills=True):
        if not _is_skills_script(file, base):
            continue
        out.extend(scan_source(file, strict=strict, standalone_script=True))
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
        out.extend(
            scan_source(
                file,
                strict=strict,
                standalone_script="/skills/" in file.as_posix(),
            )
        )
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
    plugins (aborting load on any violation).  Non-``/skills/`` modules follow
    ``strict`` rules; ``/skills/`` scripts follow ``standalone_script=True``
    rules identical to bundled skill scripts.  Passing a single ``plugin.py``
    (or any package ``__init__.py``) still scans its whole plugin directory so
    a clean entry file cannot smuggle a sibling ``evil.py`` past the gate.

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
