# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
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

from __future__ import annotations

"""SPEC E.2 full-import package acyclicity and lazy-import decoupling behavior.

Self-contained: computes its own AST import graph and Kosaraju SCCs without
importing ``harness/tools/arch_check.py`` (which other workstreams edit).
"""


import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "encre"
SPEC_TARGET_PAIRS = (
    ("loop", "session"),
    ("tools", "capabilities"),
    ("memdir", "improve"),
    ("dag", "team"),
)


def _is_type_checking_test(test: ast.AST) -> bool:
    if isinstance(test, ast.Name):
        return test.id in ("TYPE_CHECKING", "TYPE_CHECKING_BLOCK")
    if isinstance(test, ast.Attribute):
        return test.attr == "TYPE_CHECKING"
    return False


def _absolute_from_module(rel_module: str, is_init: bool, level: int, node_module: str | None) -> str | None:
    if level <= 0:
        return node_module
    pkg_parts = (rel_module if is_init else rel_module.rsplit(".", 1)[0]).split(".")
    keep = len(pkg_parts) - (level - 1)
    if keep < 0:
        return None
    base = pkg_parts[:keep]
    if node_module:
        base.extend(node_module.split("."))
    return ".".join(base) if base else None


def collect_runtime_imports(path: Path, module_only: bool = False) -> set[str]:
    """Collect ``encre.*`` imports outside ``TYPE_CHECKING`` (with relative resolution)."""
    rel = path.relative_to(PACKAGE_ROOT.parent).with_suffix("").as_posix().replace("/", ".")
    is_init = rel.endswith(".__init__")
    rel_module = rel[:-9] if is_init else rel
    found: set[str] = set()

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.If) and _is_type_checking_test(node.test):
            for stmt in node.orelse:
                visit(stmt)
            return
        if module_only and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return
        if isinstance(node, ast.ImportFrom):
            mod = _absolute_from_module(rel_module, is_init, node.level, node.module)
            if mod:
                found.add(mod)
            if node.level and node.level > 0 and node.module is None and node.names:
                for alias in node.names:
                    if alias.name != "*":
                        base = _absolute_from_module(rel_module, is_init, node.level, alias.name)
                        if base:
                            found.add(base)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        for child in ast.iter_child_nodes(node):
            visit(child)

    for stmt in ast.parse(path.read_text(encoding="utf-8"), filename=str(path)).body:
        visit(stmt)
    return {m for m in found if m == "encre" or m.startswith("encre.")}


def build_package_graph(module_only: bool = False) -> tuple[dict[str, set[str]], int]:
    graph: dict[str, set[str]] = {}
    edge_count = 0
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        parts = path.relative_to(PACKAGE_ROOT).as_posix().split("/")
        owner = parts[0] if len(parts) > 1 else "<top-level>"
        graph.setdefault(owner, set())
        for module in collect_runtime_imports(path, module_only=module_only):
            mp = module.split(".")
            if len(mp) > 1 and mp[1] != owner:
                graph.setdefault(mp[1], set())
                if mp[1] not in graph[owner]:
                    graph[owner].add(mp[1])
                    edge_count += 1
    return graph, edge_count


def strongly_connected(graph: dict[str, set[str]]) -> list[list[str]]:
    """Iterative Kosaraju SCC decomposition on a set-valued adjacency dict."""
    nodes = sorted(set(graph) | {n for targets in graph.values() for n in targets})
    visited: set[str] = set()
    finish: list[str] = []
    for start in nodes:
        if start in visited:
            continue
        visited.add(start)
        stack: list[tuple[str, Any]] = [(start, iter(sorted(graph.get(start, ()))))]
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                finish.append(node)
                stack.pop()
                continue
            if nxt not in visited:
                visited.add(nxt)
                stack.append((nxt, iter(sorted(graph.get(nxt, ())))))

    reverse: dict[str, list[str]] = {n: [] for n in nodes}
    for u, targets in graph.items():
        for v in targets:
            reverse[v].append(u)

    assigned: set[str] = set()
    sccs: list[list[str]] = []
    for start in reversed(finish):
        if start in assigned:
            continue
        comp: list[str] = []
        assigned.add(start)
        stack2 = [start]
        while stack2:
            cur = stack2.pop()
            comp.append(cur)
            for prev in reverse.get(cur, []):
                if prev not in assigned:
                    assigned.add(prev)
                    stack2.append(prev)
        sccs.append(sorted(comp))
    return sccs


def test_full_import_graph_has_no_spec_target_pair_scc() -> None:
    graph, edge_count = build_package_graph(module_only=False)
    assert edge_count > 200, f"suspiciously small package graph ({edge_count} edges)"
    for pkg in ("loop", "session", "tools", "capabilities", "memdir", "improve", "dag", "team"):
        assert pkg in graph

    sccs = strongly_connected(graph)
    cyclic_sccs = [scc for scc in sccs if len(scc) >= 2]
    for a, b in SPEC_TARGET_PAIRS:
        offenders = [scc for scc in cyclic_sccs if a in scc and b in scc]
        assert not offenders, f"{a} <-> {b} share SCC(s) in full import graph: {offenders}"


def test_module_level_graph_and_scc_helper_sanity() -> None:
    # Non-vacuity proof: helper detects an indirect cycle joining a target pair.
    synthetic = {"loop": {"bridge"}, "bridge": {"session"}, "session": {"loop"}}
    assert any({"loop", "session"} <= set(scc) for scc in strongly_connected(synthetic) if len(scc) >= 2)

    module_graph, module_edges = build_package_graph(module_only=True)
    assert module_edges > 100
    for a, b in SPEC_TARGET_PAIRS:
        assert not any(a in scc and b in scc for scc in strongly_connected(module_graph) if len(scc) >= 2)


def test_session_rollback_rejection_lazy_store_bridge(monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.improve.evolution import answer_lessons
    from encre.session import checkpoints

    # checkpoints must not import improve or plugins at module import time.
    src = (PACKAGE_ROOT / "session" / "checkpoints.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith(("encre.improve", "encre.plugins"))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith(("encre.improve", "encre.plugins"))

    store_calls: list[tuple[str, str, str]] = []
    fake_store = SimpleNamespace(
        record_rejection=lambda req, ans, *, source: store_calls.append((req, ans, source))
    )
    monkeypatch.setattr(answer_lessons, "get_shared_lesson_store", lambda: fake_store)

    stub = SimpleNamespace(messages=[{"role": "user", "content": "earlier question"}])
    removed = [
        {"role": "user", "content": "write poem"},
        {"role": "assistant", "content": "bad v1"},
        {"role": "assistant", "content": "bad v2"},
    ]
    checkpoints.SessionCheckpoints._record_answer_rejection(stub, removed)
    assert store_calls == [("write poem", "bad v1\n\nbad v2", "rollback")]

    # Non-assistant removals never touch the lesson store.
    checkpoints.SessionCheckpoints._record_answer_rejection(stub, [{"role": "user", "content": "only user"}])
    assert len(store_calls) == 1


def test_lsp_diagnostics_explicit_manager_argument() -> None:
    from encre.tools import runtime
    from encre.utils import loop_helpers

    previous_mgr = runtime.get_lsp_manager()

    diag = SimpleNamespace(
        severity=1,
        message="boom\nlong tail",
        range=SimpleNamespace(start=SimpleNamespace(line=3, character=5)),
        source="pyright",
    )
    mgr = SimpleNamespace(_workspace="ws", get_diagnostics=None)

    async def _get_diagnostics(file_path: str) -> list[Any]:
        return [diag]

    mgr.get_diagnostics = _get_diagnostics
    try:
        # No manager passed (or None) -> no diagnostics, no global hidden state.
        assert asyncio.run(loop_helpers._try_lsp_diagnostics("sample.py")) == ""
        assert asyncio.run(loop_helpers._try_lsp_diagnostics("sample.py", None)) == ""

        text = asyncio.run(loop_helpers._try_lsp_diagnostics("sample.py", mgr))
        assert "[LSP Diagnostics for sample.py] (1)" in text
        assert "[Error] line 3:5 (pyright) boom" in text

        runtime.set_lsp_manager(mgr)
        assert "boom" in asyncio.run(
            loop_helpers._try_lsp_diagnostics("sample.py", runtime.get_lsp_manager())
        )
        runtime.set_lsp_manager(None)
        assert asyncio.run(
            loop_helpers._try_lsp_diagnostics("sample.py", runtime.get_lsp_manager())
        ) == ""
    finally:
        runtime.set_lsp_manager(previous_mgr)


def test_cold_start_default_wiring_without_preimport_order(tmp_path: Path) -> None:
    """Fresh interpreters must wire default factories/policies and facades cleanly."""
    import os
    import subprocess
    import sys

    script = r"""
import encre
from encre.kernel import services as k

# Public legacy lazy exports resolve factories on demand without prior imports.
assert encre.shared_plugin_registry_raw() is k.shared_plugin_registry_raw()
assert encre.shared_skill_registry_raw() is k.shared_skill_registry_raw()
k.reset_shared_services()

# Loop package import alone guarantees plugin & skill default factories.
import encre.loop.wiring  # noqa: F401
r = k.shared_plugin_registry_raw()
s = k.shared_skill_registry_raw()
assert r is not None and s is not None

# pluginapi.plugin_manage.get_shared_plugin_registry delegates without ImportError.
import encre.plugins.registry as preg
import encre.pluginapi.plugin_manage as pm
sentinel = object()
preg.get_shared_plugin_registry = lambda: sentinel
assert pm.get_shared_plugin_registry() is sentinel

# With no host layer loaded, the generic host-hook registry answers defaults.
from encre.contracts.host_hooks import call_host_hook, host_hook
assert host_hook("session.prompt_brief") is None
assert call_host_hook("session.prompt_brief", "s", agent_mode="", has_stable_profile=False, default="") == ""
"""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["ENCRE_DATA_DIR"] = str(tmp_path / "data")
    harness_dir = str(PACKAGE_ROOT.parent)
    prev_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = harness_dir + (os.pathsep + prev_pp if prev_pp else "")
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
