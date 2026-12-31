#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# See the LICENSE file in the project root for license information.

from __future__ import annotations

__doc__ = """AST analyzer implementing the plugin SDK source rules.

Split out of :mod:`encre.plugins.sdk_guard` so the public source gate and the
stateful AST visitor each stay cohesive; the rule tables live in
:mod:`encre.plugins._sdk_guard_ast`.
"""


import ast

from encre.plugins._sdk_guard_ast import (
    FORBIDDEN_ATTRS,
    FORBIDDEN_CALLS,
    FORBIDDEN_FROM_OS,
    SDK_PACKAGE,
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

__all__ = ["_Analyzer"]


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

    def _visit_relative_import_from(self, node: ast.ImportFrom) -> None:
        """Apply the same module/alias rules to ``from . import X`` forms."""
        dots = "." * node.level
        module = node.module or ""
        if module:
            label = f"{dots}{module}"
            root = module.split(".")[0]
            if self.strict and root in _BUILTINS_MODULES:
                self.add(node.lineno, "raw-module", label)
                for alias in node.names:
                    local = alias.asname or alias.name
                    self.aliases[local] = f"{module}.{alias.name}" if alias.name != "*" else module
                    self.raw_module_aliases.add(local)
                return
            if _is_forbidden_module(module) and not self.standalone_script:
                self.add(node.lineno, "raw-module", label)
                for alias in node.names:
                    local = alias.asname or alias.name
                    self.aliases[local] = f"{module}.{alias.name}" if alias.name != "*" else module
                    self.module_aliases[local] = module
                    self.raw_module_aliases.add(local)
                return
            if _is_internal_module(module) or _module_matches(module, SDK_PACKAGE):
                self.add(node.lineno, "internal-import", label)
                for alias in node.names:
                    local = alias.asname or alias.name
                    self.aliases[local] = f"{module}.{alias.name}"
                    self.raw_module_aliases.add(local)
                return
        for alias in node.names:
            name = alias.name
            local = alias.asname or name
            label = f"{dots}{module + '.' if module else ''}{name}"
            if self.strict and name in _BUILTINS_MODULES:
                self.add(node.lineno, "raw-module", label)
                self.aliases[local] = name
                self.raw_module_aliases.add(local)
            elif _is_forbidden_module(name) and not self.standalone_script:
                self.add(node.lineno, "raw-module", label)
                self.aliases[local] = name
                self.module_aliases[local] = name
                self.raw_module_aliases.add(local)
            elif _is_internal_module(name) or _module_matches(name, SDK_PACKAGE):
                self.add(node.lineno, "internal-import", label)
                self.aliases[local] = name
                self.raw_module_aliases.add(local)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level and node.level > 0:
            self._visit_relative_import_from(node)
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
