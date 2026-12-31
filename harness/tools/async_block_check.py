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

from __future__ import annotations

"""Blocking-call-in-async gate for the agent harness.

Strengths over the legacy checker:
* Resolves ``import ... as`` and ``from ... import ... as`` aliases to
  canonical module paths (``t.sleep`` -> ``time.sleep``, ``sp.run`` ->
  ``subprocess.run``, ``P(...)`` -> ``pathlib.Path(...)``).
* Flags ``Path(...).read_text()`` / ``Path(...).write_text()`` chained calls
  (not just ``name.read_text()``) and ``Path`` sync I/O methods generally.
* Flags synchronous ``encre.capabilities.fs`` seam calls (``fs.read_text``,
  ``fs.write_text``, ``fs.open``, ...) when imported via any alias.
* Flags ``threading.Thread`` instance ``.join(...)`` calls (tracked via local
  variable / attribute assignments of ``Thread(...)``).
* Correctly skips directly awaited calls and uncalled function references
  passed to ``asyncio.to_thread`` / ``loop.run_in_executor`` (those are
  ``Name``/``Attribute`` nodes rather than ``Call`` nodes), AND nested
  ``def`` / ``async def`` / ``lambda`` bodies. Blocking calls evaluated
  eagerly inside arguments (``await wrapper(time.sleep(5))`` or
  ``to_thread(time.sleep(5))``) are still flagged.

Usage::

    python harness/tools/async_block_check.py            # check harness/encre
    python harness/tools/async_block_check.py <package>  # check another root

Exit code 0 = clean (within shrink-only ratchet), 1 = unapproved blocking call.
"""


import ast
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "encre"

# Shrink-only ratchet for pure metadata calls (os.getcwd is a memory-resident
# process property syscall, not I/O wait).
BASELINE: set[tuple[str, str]] = {
    ("encre/capabilities/process/shell_manager.py", "os.getcwd"),
    ("encre/capabilities/process/terminal_manager.py", "os.getcwd"),
    ("encre/improve/eval/runner.py", "os.getcwd"),
    ("encre/sub_agent/worktree.py", "os.getcwd"),
}

_BLOCKING_DOTTED = {
    "time.sleep",
    "subprocess.run",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
    "subprocess.Popen",
    "os.system",
    "os.popen",
    "os.getcwd",
    "os.remove",
    "os.unlink",
    "os.rmdir",
    "os.makedirs",
    "os.listdir",
    "os.open",
    "os.read",
    "os.write",
    "io.open",
    "builtins.open",
    "open",
}

#: Synchronous functions of the capabilities.fs seam (must go through to_thread
#: or be awaited via an async wrapper).
_FS_SYNC_METHODS = {
    "read_text",
    "write_text",
    "read_bytes",
    "write_bytes",
    "open",
    "append_text",
    "atomic_write",
    "write_text_atomic",
}

#: pathlib sync methods that perform actual file content I/O.
_PATHLIB_IO_METHODS = {
    "read_text",
    "write_text",
    "read_bytes",
    "write_bytes",
    "open",
}


def _collect_aliases(tree: ast.Module) -> dict[str, str]:
    """Map local import names/aliases to canonical dotted targets."""
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                local = a.asname or a.name.split(".")[0]
                target = a.name if a.asname else a.name.split(".")[0]
                aliases[local] = target
        elif isinstance(node, ast.ImportFrom) and node.module:
            mod = node.module
            for a in node.names:
                if a.name == "*":
                    continue
                local = a.asname or a.name
                aliases[local] = f"{mod}.{a.name}"
    return aliases


def _resolve_name_chain(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """Resolve an Attribute/Name chain rooted at an imported symbol.

    Returns canonical dotted name, or ``None`` when root is not an import
    (e.g. ``p.read_text`` where ``p`` is a local variable).
    """
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if not isinstance(cur, ast.Name):
        return None
    parts.append(cur.id)
    parts.reverse()
    root, *rest = parts
    if root in aliases:
        canon_root = aliases[root]
        return ".".join([canon_root, *rest]) if rest else canon_root
    return None


def _is_path_constructor(node: ast.AST, aliases: dict[str, str]) -> bool:
    if not isinstance(node, ast.Call):
        return False
    target = _resolve_name_chain(node.func, aliases)
    if target in ("pathlib.Path", "pathlib.PosixPath", "pathlib.WindowsPath"):
        return True
    # ``P(...)`` where P is unresolvable fallback name 'Path'
    if isinstance(node.func, ast.Name) and node.func.id == "Path":
        return True
    return False


def _is_awaited_or_offloaded(call: ast.Call, parents: dict[ast.AST, ast.AST]) -> bool:
    """True only when this call is directly awaited (``await call(...)``).

    Calls nested inside outer call arguments (``await wrapper(time.sleep(5))``
    or ``asyncio.to_thread(time.sleep(5))``) execute synchronously before the
    outer call or await runs, so they are not offloaded. Uncalled function
    references passed to ``to_thread``/``run_in_executor`` (``time.sleep``) are
    ``Name``/``Attribute`` nodes, not ``Call`` nodes, and never reach here.
    """
    parent = parents.get(call)
    return isinstance(parent, ast.Await) and parent.value is call


def _chain_root(node: ast.AST) -> ast.AST:
    """Walk a method/attribute receiver chain down to its root expression.

    Follows ``Attribute.value`` and method ``Call.func.value`` links only
    (never call arguments), stopping at constructor/direct calls such as
    ``Path(...)`` or ``pl.Path(...)`` and returning that root expression.
    """
    cur = node
    while True:
        if isinstance(cur, ast.Attribute):
            cur = cur.value
            continue
        if isinstance(cur, ast.Call):
            if isinstance(cur.func, ast.Name):
                return cur
            if isinstance(cur.func, ast.Attribute):
                if cur.func.attr in ("Path", "PosixPath", "WindowsPath"):
                    return cur
                cur = cur.func.value
                continue
        return cur


def _collect_thread_vars(tree: ast.Module, aliases: dict[str, str]) -> set[str]:
    """Collect local names and attribute names assigned a ``Thread(...)``."""
    tvars: set[str] = set()

    def _is_thread_ctor(val: ast.AST) -> bool:
        if not isinstance(val, ast.Call):
            return False
        canon = _resolve_name_chain(val.func, aliases)
        return canon in ("threading.Thread",) or (
            isinstance(val.func, ast.Name) and val.func.id == "Thread"
        )

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_thread_ctor(node.value):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    tvars.add(tgt.id)
                elif isinstance(tgt, ast.Attribute):
                    tvars.add("." + tgt.attr)
    return tvars


def _collect_path_vars(tree: ast.Module, aliases: dict[str, str]) -> set[str]:
    """Collect local names assigned ``Path(...)`` or ``Path(...) / ...`` paths."""
    pvars: set[str] = set()

    def _is_path_expr(val: ast.AST) -> bool:
        if _is_path_constructor(val, aliases):
            return True
        if isinstance(val, ast.BinOp) and isinstance(val.op, ast.Div):
            return _is_path_expr(val.left) or _is_path_expr(val.right)
        return False

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_path_expr(node.value):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    pvars.add(tgt.id)
                elif isinstance(tgt, ast.Attribute):
                    pvars.add("." + tgt.attr)
    return pvars


def _flagged(
    call: ast.Call,
    parents: dict[ast.AST, ast.AST],
    aliases: dict[str, str],
    thread_vars: set[str],
    path_vars: set[str],
) -> str | None:
    if _is_awaited_or_offloaded(call, parents):
        return None

    # 1. Chained Path(...).read_text() / Path(...).write_text() or variable .read_text()
    func = call.func
    if isinstance(func, ast.Attribute):
        leaf = func.attr
        if leaf in _PATHLIB_IO_METHODS:
            base = func.value
            # Path(...).read_text() direct chain or Path(...).resolve().read_text()
            root = _chain_root(base)
            if isinstance(root, ast.Call) and _is_path_constructor(root, aliases):
                return f"pathlib.Path().{leaf}"
            # Canonical dotted target via alias (pathlib.Path.read_text)
            canon_attr = _resolve_name_chain(func, aliases)
            if canon_attr and (
                canon_attr.startswith("pathlib.") or canon_attr.startswith("io.")
            ):
                return canon_attr

    canon = _resolve_name_chain(func, aliases)
    if canon in _BLOCKING_DOTTED:
        return canon
    if canon and canon.startswith("subprocess.") and canon.rsplit(".", 1)[-1] in (
        "Popen",
    ):
        # subprocess.Popen(...).communicate()/wait() are common; flag Popen constructor too.
        return canon

    # 2. Synchronous capabilities.fs seam calls (fs.read_text / cap_fs.write_text)
    if canon and canon.startswith("encre.capabilities.fs."):
        fs_leaf = canon.rsplit(".", 1)[-1]
        if fs_leaf in _FS_SYNC_METHODS:
            return canon

    # Fallback module-level open/io.open by alias map not present (bare open builtin)
    dotted_plain = _dotted_plain(func)
    leaf_plain = dotted_plain.rsplit(".", 1)[-1]
    if dotted_plain in ("open", "io.open", "builtins.open"):
        return dotted_plain
    if leaf_plain in _PATHLIB_IO_METHODS and isinstance(func, ast.Attribute):
        root = _chain_root(func.value)
        if isinstance(root, ast.Name) and root.id in path_vars:
            return f"pathlib.Path.{leaf_plain}"
        if isinstance(root, ast.Attribute) and ("." + root.attr) in path_vars:
            return f"pathlib.Path.{leaf_plain}"

    # 3. threading.Thread .join(...)
    if isinstance(func, ast.Attribute) and func.attr == "join":
        base = func.value
        if isinstance(base, ast.Name) and base.id in thread_vars:
            return "threading.Thread.join"
        if isinstance(base, ast.Attribute) and ("." + base.attr) in thread_vars:
            return "threading.Thread.join"

    return None


def _dotted_plain(node: ast.AST) -> str:
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _iter_async_body_calls(func: ast.AsyncFunctionDef):
    """Yield ``Call`` nodes executed directly in ``func``'s coroutine body.

    Does NOT descend into nested ``def`` / ``async def`` / ``lambda`` bodies
    (nested ``async def`` functions are visited as their own AsyncFunctionDef
    by the module walker).
    """
    stack: list[ast.AST] = list(func.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            # Still inspect decorators of nested functions (executed now) --
            # rare enough to ignore; skip bodies completely.
            continue
        if isinstance(node, ast.Call):
            yield node
        for child in ast.iter_child_nodes(node):
            stack.append(child)


def check_file(path: Path, harness_root: Path | None = None) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent

    aliases = _collect_aliases(tree)
    thread_vars = _collect_thread_vars(tree, aliases)
    path_vars = _collect_path_vars(tree, aliases)

    harness_root = harness_root or PACKAGE_ROOT.parent
    try:
        key = path.relative_to(harness_root).as_posix()
    except ValueError:
        key = path.as_posix()

    findings: list[tuple[int, str]] = []
    for func in ast.walk(tree):
        if not isinstance(func, ast.AsyncFunctionDef):
            continue
        for call in _iter_async_body_calls(func):
            reason = _flagged(call, parents, aliases, thread_vars, path_vars)
            if reason and (key, reason) not in BASELINE:
                findings.append((call.lineno, reason))
    findings.sort(key=lambda item: item[0])
    return findings


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else PACKAGE_ROOT
    total = 0
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        base = PACKAGE_ROOT.parent if root == PACKAGE_ROOT else root.parent
        for lineno, reason in check_file(path, base):
            rel = path.relative_to(base) if base in path.parents else path
            print(f"BLOCKING-IN-ASYNC {rel.as_posix()}:{lineno}  {reason}()")
            total += 1
    if total:
        print(
            f"\n{total} blocking call(s) inside async bodies. "
            "Use asyncio.to_thread, an async API, or await the call."
        )
        return 1
    print("async block-check: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
