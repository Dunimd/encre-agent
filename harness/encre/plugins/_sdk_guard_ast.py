# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# See the LICENSE file in the project root for license information.

from __future__ import annotations

__doc__ = """Pure rule tables, data types and helpers for :mod:`encre.plugins.sdk_guard`.

Split out from ``sdk_guard.py`` so the AST policy tables and pure predicates
have no loader/IO dependencies and both modules stay below 800 lines.
"""

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from encre.logging_config import get_logger

logger = get_logger("encre.plugins.sdk_guard")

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
    "imaplib",
    "ftplib",
    "telnetlib",
    "paramiko",
    "winreg",
    "_winreg",
    "_winapi",
    "asyncio.subprocess",
    "importlib.machinery",
    "importlib.util",
    "httpx",
    "aiohttp",
    "requests",
    "websockets",
    "httpcore",
    "ssl",
})

#: The public SDK package a plugin may import (only explicit public facades).
SDK_PACKAGE = "encre.pluginapi"

#: Internal package roots a plugin must not import directly.  The base package
#: is implicit; host layers register their own packages through
#: :func:`register_internal_packages` instead of the base naming product code.
_INTERNAL_PACKAGE_ROOTS: set[str] = {"encre"}


def register_internal_packages(packages: Iterable[str]) -> None:
    """Register host-owned package roots that plugins must never import."""
    for package in packages:
        root = package.strip().split(".", 1)[0]
        if root and root.isidentifier():
            _INTERNAL_PACKAGE_ROOTS.add(root)

#: Dynamic-import literal targets that are never allowed even with a literal
#: string argument (plus ``FORBIDDEN_MODULES`` and internal ``encre.*`` roots).
_DYNAMIC_IMPORT_EXTRA_DENY: frozenset[str] = frozenset({
    "builtins",
    "__builtin__",
    "importlib",
    "os",
    "sys",
    "shutil",
})

#: Dangerous module names that must never come from ``encre.pluginapi``.
_FORBIDDEN_SDK_NAMES: frozenset[str] = frozenset({
    "os", "sys", "subprocess", "socket", "socketserver", "shutil", "httpx",
    "pathlib", "importlib", "builtins", "__builtins__", "sys.modules",
})

#: Raw calls detected by (alias-resolved) dotted name.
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
    "globals",
    "builtins.globals",
    "locals",
    "builtins.locals",
    "vars",
    "builtins.vars",
    "eval",
    "builtins.eval",
    "exec",
    "builtins.exec",
    "compile",
    "builtins.compile",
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

#: Function, frame, cell and module-internal introspection attributes that
#: would let plugin code walk from a facade wrapper back to ``os``/``sys``/
#: ``subprocess`` or ``__builtins__``.  Includes dunder metadata on modules
#: that leaks globals or loader hooks.
FORBIDDEN_ATTRS: frozenset[str] = frozenset({
    "__path__",
    "__globals__",
    "__builtins__",
    "__closure__",
    "__code__",
    "__defaults__",
    "__kwdefaults__",
    "__getattribute__",
    "__getattr__",
    "__dict__",
    "__class__",
    "__subclasses__",
    "__mro__",
    "__base__",
    "__bases__",
    "__subclasshook__",
    "__init_subclass__",
    "__wrapped__",
    "__func__",
    "__loader__",
    "__spec__",
    "gi_frame",
    "gi_code",
    "cr_frame",
    "cr_code",
    "f_globals",
    "f_locals",
    "f_builtins",
    "f_back",
    "f_code",
    "cell_contents",
    "__traceback__",
    "tb_frame",
    "tb_next",
    "attrgetter",
    "methodcaller",
    "__reduce__",
    "__reduce_ex__",
    "ag_frame",
    "ag_code",
    "__import__",
    "gen",
})

#: Interpreter module-system attributes that expose or hook module loading
#: (``sys.modules['subprocess']`` bypasses import checks).  Matched after
#: alias resolution so ``registry.modules`` business attributes never match.
_FORBIDDEN_SYS_ATTRS: tuple[str, ...] = (
    "sys.modules",
    "sys.path_hooks",
    "sys.meta_path",
    "sys.path_importer_cache",
)

_DYNAMIC_IMPORT_NAMES: frozenset[str] = frozenset({
    "__import__",
    "builtins.__import__",
    "importlib.import_module",
})

#: Benign metadata dunders allowed as literal ``getattr`` targets; dangerous
#: introspection dunders (``__globals__``, ``__class__``, ``__dict__``, ...) stay denied.
_BENIGN_GETATTR_DUNDERS: tuple[str, ...] = (
    "__name__",
    "__doc__",
    "__file__",
    "__package__",
    "__self__",
    "__cause__",
    "__context__",
)

#: Root module names that expose the interpreter's builtin namespace directly.
_BUILTINS_MODULES: frozenset[str] = frozenset({"builtins", "__builtin__"})

#: Builtin functions dangerous both when called and when referenced as values
#: (``[eval][0](...)``, ``map(getattr, objs, attrs)``, ``f = __import__``).
#: ``getattr`` is allowed only as the direct callee ``Call.func`` where its
#: arguments are checked; passing it as a callback bypasses literal checks.
_BARE_DANGEROUS_BUILTINS: frozenset[str] = frozenset({
    "__import__",
    "eval",
    "exec",
    "compile",
    "globals",
    "getattr",
})

#: Per-module forbidden ``from module import member`` member names.  Only exact
#: module/member pairs are listed (unlike FORBIDDEN_ATTRS, generic names such as
#: ``gen`` are not banned when imported from unrelated modules).
_FORBIDDEN_FROM_MEMBERS: dict[str, frozenset[str]] = {
    "operator": frozenset({"attrgetter", "methodcaller"}),
}

#: Alias-resolved callables banned in strict mode (plugin and standalone alike).
_INTROSPECTION_CALLS: frozenset[str] = frozenset({
    "operator.attrgetter",
    "operator.methodcaller",
})

#: Literal ``getattr(obj, name)`` member names banned in strict mode even when
#: the base object is unknown (blocks ``getattr(x, 'eval')`` closures).
_DANGEROUS_GETATTR_NAMES: frozenset[str] = frozenset({
    "eval",
    "exec",
    "compile",
    "__import__",
    "globals",
    "attrgetter",
    "methodcaller",
})

#: Raw descriptor/symlink filesystem calls allowed only for ``/skills/`` CLI
#: child scripts (never plugin modules in ``strict=True``).
_STRICT_FS_CALLS: frozenset[str] = frozenset({
    "os.open",
    "posix.open",
    "nt.open",
    "os.symlink",
    "posix.symlink",
    "os.link",
    "posix.link",
    "os.mknod",
    "posix.mknod",
})

_STRICT_FS_FROM_OS: frozenset[str] = frozenset({"open", "symlink", "link", "mknod"})

#: Names that must never appear inside a complex callee expression subtree
#: (``[__builtins__][0]``, ``{'m': __import__}['m']``).  Applied in strict modes.
_CALLEE_FORBIDDEN_NAMES: frozenset[str] = frozenset({
    "__builtins__",
    "__import__",
    "builtins",
})

@dataclass(frozen=True, slots=True)
class SdkViolation:
    """One SDK-conformance violation, with the exact location."""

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


def _is_forbidden_sys_attr(resolved: str) -> bool:
    """True when an alias-resolved dotted name touches ``sys.modules`` & friends."""
    if not resolved:
        return False
    return any(resolved == item or resolved.startswith(item + ".") for item in _FORBIDDEN_SYS_ATTRS)


_SDK_EXPORTS_CACHE: dict[str, frozenset[str]] | None = None
_SDK_DIR = Path(__file__).resolve().parent.parent / "pluginapi"


class _StaticExports(ast.NodeVisitor):
    """Evaluate literal export-table assignments without importing the SDK."""

    def __init__(self) -> None:
        self.env: dict[str, Any] = {}

    def collect(self, tree: ast.Module) -> None:
        for stmt in tree.body:
            target: ast.Name | None = None
            value: ast.expr | None = None
            if isinstance(stmt, ast.Assign):
                if len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    target, value = stmt.targets[0], stmt.value
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                target, value = stmt.target, stmt.value
            if target is None or value is None:
                continue
            try:
                self.env[target.id] = self._eval(value)
            except (KeyError, TypeError, ValueError):
                continue

    def _eval(self, node: ast.expr) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return self.env[node.id]
        if isinstance(node, ast.List):
            return [self._eval(item) for item in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(self._eval(item) for item in node.elts)
        if isinstance(node, ast.Set):
            return {self._eval(item) for item in node.elts}
        if isinstance(node, ast.Dict):
            result: dict[Any, Any] = {}
            for key, value in zip(node.keys, node.values):
                if key is None:
                    expanded = self._eval(value)
                    if isinstance(expanded, dict):
                        result.update(expanded)
                else:
                    result[self._eval(key)] = self._eval(value)
            return result
        if isinstance(node, ast.DictComp):
            result = {}
            generators = node.generators
            if len(generators) != 1 or not isinstance(generators[0].target, ast.Name):
                raise ValueError("unsupported dict comprehension")
            target = generators[0].target
            for item in self._eval(generators[0].iter):
                self.env[target.id] = item
                result[self._eval(node.key)] = self._eval(node.value)
            return result
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "sorted"
            and node.args
        ):
            value = self._eval(node.args[0])
            return sorted(value.keys()) if isinstance(value, dict) else sorted(value)
        raise ValueError(f"unsupported export-table expression: {type(node).__name__}")


def _static_exports_for(path: Path) -> frozenset[str]:
    """Read one SDK module's public export names from source alone."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return frozenset()
    collector = _StaticExports()
    collector.collect(tree)
    names = collector.env.get("__all__")
    if names is None and isinstance(collector.env.get("_EXPORTS"), dict):
        names = sorted(collector.env["_EXPORTS"])
    if not isinstance(names, (list, tuple, set, frozenset)):
        return frozenset()
    return frozenset(
        name for name in names
        if isinstance(name, str) and name and not name.startswith("_")
    )


def _sdk_exports() -> dict[str, frozenset[str]]:
    """Explicit public export sets for ``encre.pluginapi`` and its facades.

    The base guard must not import the plugin SDK: it parses the facade export
    tables as static AST literals, keeping the dependency direction
    ``SDK -> base`` and avoiding product runtime imports during plugin scans.
    """
    global _SDK_EXPORTS_CACHE
    if _SDK_EXPORTS_CACHE is not None:
        return _SDK_EXPORTS_CACHE
    facade_files = sorted(
        path for path in _SDK_DIR.glob("*.py")
        if not path.name.startswith("_") and path.stem != "__init__"
    )
    facade_names = {path.stem for path in facade_files}
    table: dict[str, frozenset[str]] = {
        SDK_PACKAGE: _static_exports_for(_SDK_DIR / "__init__.py") | facade_names,
    }
    for path in facade_files:
        table[f"{SDK_PACKAGE}.{path.stem}"] = _static_exports_for(path)
    _SDK_EXPORTS_CACHE = table
    return table


def _is_sdk_facade_module(module: str) -> bool:
    """True only for ``encre.pluginapi`` or one of its public facade modules."""
    return module in _sdk_exports()


def _is_internal_module(module: str) -> bool:
    """True when *module* is an internal package the SDK does not expose."""
    if module == SDK_PACKAGE or _module_matches(module, SDK_PACKAGE):
        # Only public facades are allowed; ``encre.pluginapi._resolver`` and
        # unknown private submodules are internal.
        return not _is_sdk_facade_module(module)
    if not any(_module_matches(module, root) for root in _INTERNAL_PACKAGE_ROOTS):
        return False
    return True


def _call_name(node: ast.AST) -> str:
    """Dotted name of a simple Name/Attribute chain, or an empty string."""
    parts: list[str] = []
    current: Any = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
    return ".".join(reversed(parts))


def _resolve_alias(dotted: str, aliases: dict[str, str]) -> str:
    if not dotted:
        return ""
    parts = dotted.split(".")
    head = parts[0]
    if head in aliases:
        rest = parts[1:]
        return ".".join([aliases[head], *rest]) if rest else aliases[head]
    return dotted


def _fold_str(node: ast.AST, consts: dict[str, str] | None = None) -> str | None:
    """Fold string literals, concatenation, f-strings and literal ``str.join``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and consts is not None and node.id in consts:
        return consts[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _fold_str(node.left, consts)
        right = _fold_str(node.right, consts)
        if left is not None and right is not None:
            return left + right
        return None
    if isinstance(node, ast.Call) and not node.keywords and len(node.args) == 1:
        fn = node.func
        if isinstance(fn, ast.Attribute) and fn.attr == "join" and isinstance(node.args[0], (ast.List, ast.Tuple)):
            sep = _fold_str(fn.value, consts)
            if sep is not None:
                parts: list[str] = []
                for elt in node.args[0].elts:
                    item = _fold_str(elt, consts)
                    if item is None:
                        return None
                    parts.append(item)
                return sep.join(parts)
        return None
    if isinstance(node, ast.JoinedStr):
        out: list[str] = []
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                out.append(part.value)
            elif (
                isinstance(part, ast.FormattedValue)
                and part.conversion == -1
                and part.format_spec is None
            ):
                inner = _fold_str(part.value, consts)
                if inner is None:
                    return None
                out.append(inner)
            else:
                return None
        return "".join(out)
    return None


def _callee_unsafe_details(
    func: ast.AST,
    aliases: dict[str, str],
    consts: dict[str, str],
    *,
    standalone_script: bool,
) -> list[str]:
    """Inspect a non-trivial ``Call.func`` subtree for hidden dangerous targets.

    ``_call_name`` returns ``""`` for subscripts, calls, lambdas, conditionals and
    container displays used directly as callees; walking the callee subtree
    closes ``[__import__][0](...)`` and similar indirections while leaving plain
    ``mapping[name]()`` table dispatch (variable names, non-dunder keys) alone.
    """
    details: list[str] = []
    if isinstance(func, ast.Subscript) and isinstance(func.value, (ast.List, ast.Tuple)):
        details.append("direct call of subscripted list/tuple literal")
    for sub in ast.walk(func):
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
            resolved_name = _resolve_alias(sub.id, aliases)
            if (
                sub.id in _CALLEE_FORBIDDEN_NAMES
                or sub.id in _BARE_DANGEROUS_BUILTINS
                or resolved_name in _DYNAMIC_IMPORT_NAMES
            ):
                details.append(f"dangerous name {sub.id!r} inside callee")
            elif not standalone_script and (
                sub.id in FORBIDDEN_CALLS
                or resolved_name in FORBIDDEN_CALLS
                or resolved_name in _STRICT_FS_CALLS
            ):
                details.append(f"forbidden call target {resolved_name or sub.id!r} inside callee")
        elif isinstance(sub, ast.Attribute):
            dotted = _call_name(sub)
            resolved_attr = _resolve_alias(dotted, aliases) if dotted else ""
            if resolved_attr in _INTROSPECTION_CALLS:
                details.append(f"forbidden introspection callable {resolved_attr} inside callee")
            elif not standalone_script and resolved_attr and (
                resolved_attr in FORBIDDEN_CALLS or resolved_attr in _STRICT_FS_CALLS
            ):
                details.append(f"forbidden call target {resolved_attr} inside callee")
        elif isinstance(sub, ast.Subscript):
            key = _fold_str(sub.slice, consts)
            if key is not None and (
                key in FORBIDDEN_ATTRS or (key.startswith("__") and key.endswith("__"))
            ):
                details.append(f"dangerous subscript key {key!r} inside callee")
    return details


def _dynamic_target_allowed(target: str) -> bool:
    if _is_forbidden_module(target) or _is_internal_module(target):
        return False
    return not any(
        _module_matches(target, deny) for deny in _DYNAMIC_IMPORT_EXTRA_DENY
    )


_STANDALONE_DYNAMIC_DENY: tuple[str, ...] = (
    "builtins",
    "__builtin__",
    "importlib",
    "sys",
)


def _standalone_dynamic_allowed(target: str) -> bool:
    if _is_internal_module(target):
        return False
    return not any(_module_matches(target, deny) for deny in _STANDALONE_DYNAMIC_DENY)
