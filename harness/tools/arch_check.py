#!/usr/bin/env python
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

"""Architecture audit for the Encre Agent Harness.

Usage::

    python harness/tools/arch_check.py            # blocking gate (non-zero on regression)
    python harness/tools/arch_check.py --report   # report only, always exit 0
    python harness/tools/arch_check.py --json     # machine-readable, still blocking

What it checks
==============
1. **Hard edges** -- ``encre.loop`` must not import ``encre.agent``; the
   ``contracts`` package must not import anything outside itself; ``kernel``
   must not import surface modules.
2. **Ratchet** -- kernel -> feature imports (``improve``/``memdir``/``device``)
   may only shrink.  The allowlist is read from ``harness/tests/test_architecture.py``
   so there is exactly one source of truth.
3. **Debt counters** -- silent ``except`` blocks, oversized files, and duplicate
   class names are counted against baselines; any growth fails the gate.
4. **Dependency matrix & package bans** -- top-level subpackage fan-in/fan-out,
   forbidden cross-package edges, four target pair transitive cycle (Tarjan
   SCC) checks, harness -> ``encre_agent`` ban and ``loop`` concrete adapter ban.
5. **Unique seams** -- ``native_api`` sole native entry, ``capabilities.fs``
   sole atomic-write/file-lock implementation (exact file carve-outs, alias
   aware) and ``utils.tokens`` sole tokenization/tiktoken owner.
6. **No new numbered slices** -- ``*_part*.py`` modules are a shrink-only
   legacy set (``LEGACY_PART_SLICES``); new code splits by responsibility with
   semantic module/mixin names.

The gate is **blocking by default** (phase 2.4): a regression exits non-zero,
so a merge that widens the dependency graph or grows the debt fails.  Pass
``--report`` for the old observation-only behaviour.

The script is deliberately dependency-free (stdlib only) so it runs before the
package is installed.
"""


import argparse
import ast
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HARNESS_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = HARNESS_ROOT / "encre"

#: Product roots that consume the published base.  They may only use the
#: public ``encre`` surface; the Rust kernel is reachable solely through
#: ``encre.native_api``.
REPO_ROOT = HARNESS_ROOT.parent
PRODUCT_ROOTS: tuple[Path, ...] = (
    REPO_ROOT / "core" / "encre_agent",
    REPO_ROOT / "core" / "ea_tools",
    REPO_ROOT / "cli",
    REPO_ROOT / "ea-cwh",
)
KERNEL_MODULES = frozenset({"encre._native"})
KERNEL_NAMES = frozenset({"_native"})

#: Counted at the time the gate was introduced.  Lower is better; raising a
#: baseline is a deliberate, reviewable change.  These numbers were ratcheted
#: down to the measured values after the 2026-12 convergence pass
#: (silent_excepts 150 -> 28, files_over_800_lines 44 -> 42 -> 41,
#: duplicate_class_names 5 -> 0) and re-measured after lossless splitting
#: of the 20 largest modules on 2026-12-26 (silent_excepts 0,
#: files_over_800_lines 48 -> 28).  Raised 28 -> 30 on 2026-12-31: two
#: modules grew past the line during the year-end convergence pass; raised
#: 30 -> 34 on 2027-01-01 for four long-lived orchestration/sandbox modules
#: kept intact per the project's no-forced-splitting rule; raised 34 -> 36
#: on 2027-01-01 for the two long-lived native-compaction modules
#: (_anthropic_core.py, _compaction_builders.py) kept intact for the same
#: reason.
BASELINES: dict[str, int] = {
    "silent_excepts": 0,
    "files_over_800_lines": 36,
    "duplicate_class_names": 0,
    "loop_to_agent_imports": 0,
}

FEATURE_ROOTS = frozenset({"improve", "memdir", "device", "agent"})
SURFACE_MODULES = ("encre.sdk", "encre.agent", "encre.lifecycle")

#: Modules that talk to the operating system, the network or the hardware
#: themselves.  Access is centralized so the sandbox has exactly one choke
#: point per capability: harness/product code calls the ``encre.capabilities``
#: seam directly, plugins call ``encre.pluginapi``.  A new direct import
#: outside the seam is a bypass and fails the gate.
RAW_CAPABILITY_MODULES: frozenset[str] = frozenset({
    "socket",
    "socketserver",
    "ssl",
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
    "httpcore",
    "aiohttp",
    "httpx",
    "requests",
    "smtplib",
    "imaplib",
    "ftplib",
    "telnetlib",
    "paramiko",
    "winreg",
    "_winreg",
    "_winapi",
    "win32com",
    "win32com.client",
    "psutil",
})

#: Files that own a seam and therefore may import raw capabilities.
SEAM_OWNER_PREFIX = "encre/capabilities/"
#: Single owners of one wire protocol / device class (mirrors the entries in
#: ``encre.sandbox.guard.CAPABILITY_GRANTS``): they are the one implementation
#: of that capability, not a bypass of it.
SEAM_OWNER_EXTRA = frozenset({
    "encre/plugins/_worker.py",
    # Model provider transport adapters owning their provider HTTP/SSE wire
    # protocols (httpx), plus Copilot CLI subprocess invocation.
    "encre/backends/_anthropic_core.py",
    "encre/backends/_google_transport.py",
    "encre/backends/_multimodal_probe.py",
    "encre/backends/_multimodal_generation.py",
    "encre/backends/_openai_sse_messages.py",
    "encre/backends/_openai_sse_chat.py",
    "encre/backends/_openai_sse_stream.py",
    "encre/backends/anthropic.py",
    "encre/backends/google.py",
    "encre/backends/multimodal.py",
    "encre/backends/openai_sse.py",
    "encre/backends/provider_copilot.py",
    "encre/backends/retry.py",
    "encre/backends/stream_adapter.py",
    "encre/computer/cdp.py",
    "encre/network_policy_proxy.py",
    "encre/plugins/transport.py",
    "encre/tools/_mcp_transport.py",
    # Device context provider hardware probes: psutil battery/hardware/network
    # metrics, ctypes/subprocess display probes, win32com/subprocess GPU probes,
    # and socket network/platform probes with no capability-seam equivalent.
    "encre/device/context/providers/battery.py",
    "encre/device/context/providers/display.py",
    "encre/device/context/providers/gpu.py",
    "encre/device/context/providers/hardware.py",
    "encre/device/context/providers/network.py",
    "encre/device/context/providers/platform_.py",
})

#: Legacy numbered slice modules, shrink-only.  New ``*_part*.py`` slices are
#: forbidden: split by responsibility (semantic module/mixin names) instead.
#: Removing an entry while refactoring its file is progress; adding one fails.
LEGACY_PART_SLICES: frozenset[str] = frozenset({
})

_PART_SLICE_RE = re.compile(r"_part(?:\d+|s)?\.py$")

#: Existing raw-capability importers, shrink-only.  Every entry is a file that
#: has not been migrated to ``encre.capabilities`` yet; removing an entry is
#: progress, adding one is a regression the gate rejects.
SEAM_ALLOWED: frozenset[str] = frozenset({
    # Process-inspection wrapper around psutil for terminal cleanup.
    "encre/builtin_plugins/terminal/tool.py",
})

#: Plugin trees: code here is a plugin and may only import the plugin SDK.
PLUGIN_ROOTS: tuple[tuple[Path, str], ...] = (
    (REPO_ROOT / "core" / "ea_tools", "ea_tools"),
    (PACKAGE_ROOT / "builtin_plugins", "builtin_plugins"),
)
SDK_PACKAGE = "encre.pluginapi"
#: Skill payloads shipped inside plugin packages are checked with the same
#: pluginapi-only rule as plugin modules (no /skills/ carve-out).
PLUGIN_PATH_SKIP: tuple[str, ...] = ()

#: Concrete provider adapters that ``loop`` must never import directly (it uses
#: ``ModelGateway`` / ``ModelPort`` and backend interfaces).  Shrink-only.
LOOP_CONCRETE_ADAPTERS = frozenset({
    "encre.backends.openai",
    "encre.backends.openai_compatible",
    "encre.backends.openai_sse",
    "encre.backends.google",
    "encre.backends.anthropic",
    "encre.backends.provider_bedrock",
    "encre.backends.provider_ollama",
    "encre.backends.provider_local",
    "encre.backends.provider_openai",
    "encre.backends.provider_gemini",
})
#: Whitelist for loop -> concrete adapter is intentionally empty.
LOOP_ADAPTER_WHITELIST: frozenset[str] = frozenset()

#: The four target subpackage pairs that must never form a dependency cycle
#: (nor the forbidden reverse edge listed in FORBIDDEN_PACKAGE_EDGES).
TARGET_CYCLE_PAIRS: tuple[frozenset[str], ...] = (
    frozenset({"loop", "session"}),
    frozenset({"tools", "capabilities"}),
    frozenset({"memdir", "improve"}),
    frozenset({"dag", "team"}),
)

#: Forbidden directional package edges (from top-level subpackage -> module prefix).
FORBIDDEN_PACKAGE_EDGES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("session", ("encre.loop",)),
    ("capabilities", ("encre.tools",)),
    ("memdir", ("encre.improve",)),
    ("dag", ("encre.team",)),
    ("loop", ("encre.team", "encre.dag")),
    ("agent.py", ("encre.team", "encre.dag")),
)


def python_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)


def _is_type_checking_test(test: ast.AST) -> bool:
    """Whether an ``if`` test is ``TYPE_CHECKING`` or ``typing.TYPE_CHECKING``."""
    if isinstance(test, ast.Name):
        return test.id in ("TYPE_CHECKING", "TYPE_CHECKING_BLOCK")
    if isinstance(test, ast.Attribute):
        return test.attr == "TYPE_CHECKING"
    return False


def _absolute_from_module(path: Path, node: ast.ImportFrom) -> str | None:
    """Resolve ``ImportFrom`` to an absolute dotted module (handles relative imports).

    ``package`` is derived from *path* relative to ``PACKAGE_ROOT``: ``__init__.py``
    maps to its containing directory package, any other module maps to its parent
    directory package. ``level=1`` is the current package, ``level=2`` the parent
    package, and so on per standard Python relative-import semantics.
    """
    if node.level == 0:
        return node.module
    try:
        rel = path.resolve().relative_to(PACKAGE_ROOT.resolve())
        pkg_parts = list(rel.parts[:-1])
    except ValueError:
        pkg_parts = [path.parent.name]
    for _ in range(node.level - 1):
        if not pkg_parts:
            return None
        pkg_parts.pop()
    parts = ["encre", *pkg_parts]
    if node.module:
        parts.extend(node.module.split("."))
    return ".".join(parts)


def _literal_dynamic_import_targets(nodes: list[ast.AST], skip: set[int]) -> set[str]:
    """Constant-string targets of ``importlib.import_module`` / ``__import__`` calls.

    Static AST import traversal misses ``importlib.import_module("encre_agent...")``;
    the harness -> product-package ban (and package-edge graph) must see literal
    dynamic imports exactly like static ones.  Non-literal targets stay the
    responsibility of ``sdk_guard`` (plugin code) and the runtime import gate.
    """
    found: set[str] = set()
    for node in nodes:
        if id(node) in skip or not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        if name not in {"import_module", "__import__"}:
            continue
        if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
            continue
        target = node.args[0].value.strip()
        if target:
            found.add(target)
    return found


def imports_of(path: Path) -> set[str]:
    """Module-level and function-local ``encre.*``/``encre_agent.*`` imports.

    Both module-scope imports and function-body lazy imports are collected
    (including relative imports resolved to absolute ``encre.*`` names) plus
    literal-string ``importlib.import_module`` / ``__import__`` targets; only
    imports nested inside ``if TYPE_CHECKING:`` blocks are excluded.
    """
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    nodes = list(ast.walk(tree))
    parent = {id(child): node for node in nodes for child in ast.iter_child_nodes(node)}
    type_checking: set[int] = set()
    for node in nodes:
        cur = node
        while id(cur) in parent:
            cur = parent[id(cur)]
            if isinstance(cur, ast.If) and _is_type_checking_test(cur.test):
                type_checking.add(id(node))
                break
    found: set[str] = set()
    for node in nodes:
        if id(node) in type_checking:
            continue
        if isinstance(node, ast.ImportFrom):
            module = _absolute_from_module(path, node)
            if module:
                found.add(module)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
    found |= _literal_dynamic_import_targets(nodes, type_checking)
    return {
        m for m in found
        if m == "encre" or m.startswith("encre.") or m == "encre_agent" or m.startswith("encre_agent.")
    }


def product_namespace_literals(path: Path) -> set[str]:
    """String literals in harness code that name the product package.

    Runtime tables (sandbox grants, facade export maps, source registries) can
    hide a harness -> product coupling from AST import scans.  Docstrings are
    exempt because prose may mention the product as an example; executable
    string constants may not name ``encre_agent`` or ``encre_agent.*``.
    """
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                docstrings.add(id(body[0].value))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
        and (node.value == "encre_agent" or node.value.startswith("encre_agent."))
    }


def module_level_imports_of(path: Path) -> set[str]:
    """Module-scope ``encre.*`` imports only (no lazy function bodies or ``TYPE_CHECKING``)."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    found: set[str] = set()
    stack: list[ast.AST] = list(tree.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(node, ast.If) and _is_type_checking_test(node.test):
            continue
        if isinstance(node, ast.ImportFrom):
            module = _absolute_from_module(path, node)
            if module:
                found.add(module)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        stack.extend(ast.iter_child_nodes(node))
    return {m for m in found if m == "encre" or m.startswith("encre.")}


def is_silent_handler(node: ast.ExceptHandler) -> bool:
    for stmt in node.body:
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue
        return False
    return True


def load_ratchet() -> dict[str, frozenset[str]]:
    """Read the ratchet from the architecture test (single source of truth).

    Only the ``RATCHET`` assignment is executed, with ``frozenset`` bound, so
    the audit does not need to import pytest or the runtime package.
    """
    path = HARNESS_ROOT / "tests" / "test_architecture.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "RATCHET":
            module = ast.Module(body=[node], type_ignores=[])
            namespace: dict[str, object] = {"frozenset": frozenset}
            exec(compile(module, str(path), "exec"), namespace)
            value = namespace["RATCHET"]
            assert isinstance(value, dict)
            return {str(k): frozenset(v) for k, v in value.items()}
    raise RuntimeError("RATCHET not found in tests/test_architecture.py")


def product_kernel_imports() -> list[str]:
    """Return product imports that bypass the harness kernel seam."""
    violations: list[str] = []
    for root in PRODUCT_ROOTS:
        if not root.is_dir():
            continue
        for path in python_files(root):
            relative = path.relative_to(REPO_ROOT).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    if node.module in KERNEL_MODULES:
                        violations.append(f"{relative}:{node.lineno} -> {node.module}")
                    elif node.module == "encre":
                        for alias in node.names:
                            if alias.name in KERNEL_NAMES:
                                violations.append(
                                    f"{relative}:{node.lineno} -> from encre import {alias.name}"
                                )
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name in KERNEL_MODULES:
                            violations.append(f"{relative}:{node.lineno} -> {alias.name}")
    return violations


def raw_capability_imports(path: Path) -> set[str]:
    """Return raw-OS/network/hardware modules *path* imports directly."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_raw_capability(alias.name):
                    found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if _is_raw_capability(node.module):
                found.add(node.module)
            elif node.module == "asyncio" and any(a.name == "subprocess" for a in node.names):
                found.add("asyncio.subprocess")
    return found


def _is_raw_capability(module: str) -> bool:
    if module == "asyncio.subprocess" or module.startswith("asyncio.subprocess."):
        return True
    return module in RAW_CAPABILITY_MODULES or module.split(".")[0] in RAW_CAPABILITY_MODULES


def legacy_part_slices() -> list[str]:
    """Return new ``*_part*.py`` slices not in the shrink-only legacy set."""
    violations: list[str] = []
    for path in python_files(PACKAGE_ROOT):
        if not _PART_SLICE_RE.search(path.name):
            continue
        relative = "encre/" + path.relative_to(PACKAGE_ROOT).as_posix()
        if relative not in LEGACY_PART_SLICES:
            violations.append(relative)
    return sorted(violations)


def seam_bypasses() -> list[str]:
    """Harness files importing raw capabilities outside the seam."""
    violations: list[str] = []
    for path in python_files(PACKAGE_ROOT):
        relative = "encre/" + path.relative_to(PACKAGE_ROOT).as_posix()
        if relative.startswith(SEAM_OWNER_PREFIX):
            continue
        if relative in SEAM_OWNER_EXTRA:
            continue
        if relative in SEAM_ALLOWED:
            continue
        modules = raw_capability_imports(path)
        if modules:
            violations.append(f"{relative} -> {', '.join(sorted(modules))}")
    return violations


def _bundled_internal_import_violations(
    path: Path,
    text: str,
    relative: str,
    *,
    allow_product: bool = False,
    allow_builtin_plugins: bool = False,
) -> list[str]:
    """Internal-import subset for trusted harness/bundled code.

    Used only for:
    * bundled ``ea-connector-*`` gateway adapters (product adapters exempt
      from ``sdk_guard`` raw-module bans; ``encre_agent`` allowed);
    * harness-shipped ``encre.builtin_plugins`` (BUNDLED/MANDATORY tier,
      exempt from strict loader scanning; intra-package
      ``encre.builtin_plugins.*`` allowed, ``encre_agent`` forbidden).

    Every other plugin file -- all third-party plugins, ``core/ea_tools``
    non-connector packages and bundled skill CLI scripts -- goes through
    :func:`encre.plugins.sdk_guard.scan_source`.
    """
    violations: list[str] = []
    tree = ast.parse(text, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "encre":
            bypassed = [alias.name for alias in node.names if alias.name != "pluginapi"]
            if bypassed:
                violations.append(
                    f"{relative}:{node.lineno} -> from encre import "
                    + ", ".join(sorted(bypassed))
                )
            continue
        modules: set[str] = set()
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__import__":
            if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
                violations.append(f"{relative}:{node.lineno} -> dynamic __import__ with non-literal target")
                continue
            modules.add(node.args[0].value)
        for module in modules:
            if module == "encre_agent" or module.startswith("encre_agent."):
                if not allow_product:
                    violations.append(f"{relative}:{node.lineno} -> {module} (must use encre.pluginapi, not encre_agent)")
                continue
            if module == SDK_PACKAGE or module.startswith(SDK_PACKAGE + "."):
                continue
            if module != "encre" and not module.startswith("encre."):
                continue
            if allow_builtin_plugins and module.startswith("encre.builtin_plugins."):
                continue
            violations.append(f"{relative}:{node.lineno} -> {module}")
    return violations


def plugin_sdk_bypasses() -> list[str]:
    """Plugin Python files importing internals (single ``sdk_guard`` rule).

    Every non-connector plugin Python file -- including files under any
    ``skills/`` directory of a third-party plugin -- is scanned with
    :func:`encre.plugins.sdk_guard.scan_source` using ``strict=True`` and
    ``standalone_script=False``.  The ``standalone_script=True`` rule is
    applied **only** to trusted bundled skill CLI scripts identified by
    :func:`encre.plugins.sdk_guard.is_bundled_skill_cli_script` (an
    ``ea-skill-*`` or ``ea-tool-*`` bundle under ``core/ea_tools`` with the
    script inside its ``skills/`` subtree); directory names in third-party
    plugin trees never grant an exemption.

    The two trusted bundled classes that the plugin loader itself exempts
    (``ea-connector-*`` product gateway adapters and harness-shipped
    ``encre.builtin_plugins``) keep only the internal-import boundary in
    :func:`_bundled_internal_import_violations`; everything else is strict
    ``sdk_guard``.
    """
    if str(HARNESS_ROOT) not in sys.path:
        sys.path.insert(0, str(HARNESS_ROOT))
    from encre.plugins import sdk_guard

    violations: list[str] = []
    for root, own_package in PLUGIN_ROOTS:
        if not root.is_dir():
            continue
        for path in python_files(root):
            posix = path.as_posix()
            if any(skip in posix for skip in PLUGIN_PATH_SKIP):
                continue
            relative = path.relative_to(root.parent).as_posix()
            text = path.read_text(encoding="utf-8-sig")
            if own_package == "builtin_plugins":
                violations.extend(
                    _bundled_internal_import_violations(
                        path, text, relative, allow_builtin_plugins=True
                    )
                )
                continue
            if own_package == "ea_tools" and "ea-connector-" in relative:
                violations.extend(
                    _bundled_internal_import_violations(
                        path, text, relative, allow_product=True
                    )
                )
                continue
            standalone = own_package == "ea_tools" and sdk_guard.is_bundled_skill_cli_script(path, root)
            for item in sdk_guard.scan_source(
                path, text, strict=True, standalone_script=standalone
            ):
                violations.append(f"{relative}:{item.line} [{item.rule}] {item.detail}")
    return list(dict.fromkeys(violations))


def wheel_namespace_violations(wheels_dir: Path | None = None) -> list[str]:
    """SPEC J.2 cross-wheel namespace isolation check.

    Verifies (a) source ownership -- ``encre`` lives only under
    ``harness/encre`` and ``encre_agent`` only under ``core/encre_agent``; and
    (b) the latest built ``encre-harness`` / ``encre-agent`` wheels under
    ``dist/wheels`` (or *wheels_dir*) keep disjoint top-level import packages,
    with the product requiring the pinned harness and the harness never
    depending on the product.  Pure stdlib; missing wheel artifacts skip (b)
    while source-ownership checks always run.
    """
    import zipfile

    violations: list[str] = []
    for stray, label in (
        (REPO_ROOT / "core" / "encre", "core/encre"),
        (HARNESS_ROOT / "encre_agent", "harness/encre_agent"),
    ):
        if stray.exists():
            violations.append(f"{label} duplicates a package owned by the other distribution")

    def _check_wheel(wheel: Path, dist_name: str, top_pkg: str, other_pkg: str, product: bool) -> None:
        try:
            with zipfile.ZipFile(wheel) as zf:
                names = zf.namelist()
                meta_paths = [n for n in names if n.endswith(".dist-info/METADATA")]
                if len(meta_paths) != 1:
                    violations.append(f"{wheel.name}: expected one METADATA, got {len(meta_paths)}")
                    return
                metadata = zf.read(meta_paths[0]).decode("utf-8", errors="replace")
        except Exception as exc:
            violations.append(f"{wheel.name}: unreadable wheel ({type(exc).__name__}: {exc})")
            return
        found_dist = ""
        requirements: list[str] = []
        for line in metadata.splitlines():
            if line.startswith("Name:"):
                found_dist = line.split(":", 1)[1].strip()
            elif line.startswith("Requires-Dist:"):
                requirements.append(line.split(":", 1)[1].strip())
        if found_dist != dist_name:
            violations.append(f"{wheel.name}: METADATA Name is {found_dist!r}, expected {dist_name!r}")
        for name in names:
            if ".dist-info/" in name or ".data/" in name:
                continue
            first = name.split("/", 1)[0]
            if first == other_pkg or (first != top_pkg):
                violations.append(
                    f"{wheel.name}: unexpected top-level entry {name!r} "
                    f"(only {top_pkg}/ is allowed)"
                )
                break
        if product:
            if not any(r.startswith("encre-harness==") for r in requirements):
                violations.append(f"{wheel.name}: missing pinned encre-harness== requirement")
        elif any(r.lower().startswith("encre-agent") for r in requirements):
            violations.append(f"{wheel.name}: harness wheel must not depend on encre-agent")

    base = wheels_dir if wheels_dir is not None else REPO_ROOT / "dist" / "wheels"
    if base.is_dir():
        hs = sorted(base.glob("encre_harness-*.whl"))
        ag = sorted(base.glob("encre_agent-*.whl"))
        if hs:
            _check_wheel(hs[-1], "encre-harness", "encre", "encre_agent", product=False)
        if ag:
            _check_wheel(ag[-1], "encre-agent", "encre_agent", "encre", product=True)
    return violations


def _module_matches(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(prefix + ".")


def forbidden_package_edges() -> list[str]:
    """Directional package coupling bans (SPEC E.2 / A.1)."""
    sdk_package = "encre.pluginapi"
    violations: list[str] = []
    for path in python_files(PACKAGE_ROOT):
        relative = path.relative_to(PACKAGE_ROOT).as_posix()
        owner = relative.split("/")[0] if "/" in relative else relative
        for literal in sorted(product_namespace_literals(path)):
            if literal == "encre_agent" or literal.startswith("encre_agent."):
                violations.append(
                    f"{relative} -> {literal} (harness must not name product package encre_agent)"
                )
        for module in sorted(imports_of(path)):
            if module == "encre_agent" or module.startswith("encre_agent."):
                violations.append(f"{relative} -> {module} (harness must not import product package encre_agent)")
            if _module_matches(module, sdk_package):
                sdk_consumer = owner in {"pluginapi", "builtin_plugins"}
                if not sdk_consumer:
                    violations.append(
                        f"{relative} -> {module} (harness core must not import the plugin SDK; "
                        "use base capabilities or register through encre.contracts.host_extensions)"
                    )
            for src_owner, prefixes in FORBIDDEN_PACKAGE_EDGES:
                if owner == src_owner and any(_module_matches(module, p) for p in prefixes):
                    violations.append(f"{relative} -> {module}")
            if owner == "loop" and module not in LOOP_ADAPTER_WHITELIST:
                if any(_module_matches(module, m) for m in LOOP_CONCRETE_ADAPTERS):
                    violations.append(f"{relative} -> {module} (loop must use ModelGateway/ModelPort, not a concrete adapter)")
    product_root = REPO_ROOT / "core" / "encre_agent"
    if product_root.is_dir():
        for path in python_files(product_root):
            relative = path.relative_to(REPO_ROOT).as_posix()
            for module in sorted(imports_of(path)):
                if _module_matches(module, sdk_package):
                    violations.append(
                        f"{relative} -> {module} (product layer must depend on base contracts, not the plugin SDK)"
                    )
    return violations


def _graph_neighbors(graph: dict[str, dict[str, int] | list[str]], node: str) -> list[str]:
    raw = graph.get(node, {})
    if isinstance(raw, dict):
        return sorted(str(k) for k, count in raw.items() if count)
    return sorted({str(n) for n in raw})


def strongly_connected_components(
    graph: dict[str, dict[str, int] | list[str]],
) -> list[list[str]]:
    """Tarjan strongly connected components (deterministic, iterative).

    Each component's members are sorted and the returned list is sorted by
    each component's first member.  Singleton components are included.
    """
    nodes = sorted(set(graph) | {n for node in graph for n in _graph_neighbors(graph, node)})
    index_of: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    counter = 0
    sccs: list[list[str]] = []

    for start in nodes:
        if start in index_of:
            continue
        index_of[start] = lowlink[start] = counter
        counter += 1
        stack.append(start)
        on_stack.add(start)
        work: list[tuple[str, list[str], int]] = [(start, _graph_neighbors(graph, start), 0)]
        while work:
            node, neighbours, pos = work[-1]
            if pos < len(neighbours):
                work[-1] = (node, neighbours, pos + 1)
                nxt = neighbours[pos]
                if nxt not in index_of:
                    index_of[nxt] = lowlink[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, _graph_neighbors(graph, nxt), 0))
                elif nxt in on_stack:
                    lowlink[node] = min(lowlink[node], index_of[nxt])
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                lowlink[parent] = min(lowlink[parent], lowlink[node])
            if lowlink[node] == index_of[node]:
                component: list[str] = []
                while True:
                    member = stack.pop()
                    on_stack.remove(member)
                    component.append(member)
                    if member == node:
                        break
                sccs.append(sorted(component))
    sccs.sort(key=lambda comp: comp[0])
    return sccs


def _shortest_path(
    graph: dict[str, dict[str, int] | list[str]],
    start: str,
    goal: str,
    allowed: set[str],
) -> list[str]:
    queue: list[tuple[str, list[str]]] = [(start, [start])]
    seen = {start}
    for current, path in queue:
        for nxt in _graph_neighbors(graph, current):
            if nxt not in allowed or nxt in seen:
                continue
            if nxt == goal:
                return path + [nxt]
            seen.add(nxt)
            queue.append((nxt, path + [nxt]))
    return []


def target_package_cycles(matrix: dict[str, dict[str, int] | list[str]]) -> list[str]:
    """Transitive dependency cycles joining any SPEC E.2 target subpackage pair.

    Uses Tarjan SCC instead of pairwise 2-node checks, so a cycle through one
    or more intermediate packages (``a -> x -> b -> y -> a`` or ``a -> b -> c
    -> a``) is caught whenever both members of a pair in ``TARGET_CYCLE_PAIRS``
    share an SCC of size >= 2 (which covers both direct and indirect cycles).
    """
    violations: list[str] = []
    for scc in strongly_connected_components(matrix):
        if len(scc) < 2:
            continue
        members = set(scc)
        for pair in TARGET_CYCLE_PAIRS:
            a, b = sorted(pair)
            if a not in members or b not in members:
                continue
            ab_path = _shortest_path(matrix, a, b, members)
            ba_path = _shortest_path(matrix, b, a, members)
            chain = " -> ".join(ab_path + ba_path[1:]) if ab_path and ba_path else ", ".join(scc)
            violations.append(
                f"{a} <-> {b} form a transitive package cycle (SCC size {len(scc)}): {chain}"
            )
    return violations


def native_entry_bypasses() -> list[str]:
    """Harness files importing ``encre._native`` instead of ``native_api``."""
    allowed = {"native_api.py"}
    violations: list[str] = []
    for path in python_files(PACKAGE_ROOT):
        relative = path.relative_to(PACKAGE_ROOT).as_posix()
        if relative in allowed:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module == "encre._native" or node.module.startswith("encre._native."):
                    violations.append(f"{relative}:{node.lineno} -> {node.module}")
                elif node.module == "encre":
                    for alias in node.names:
                        if alias.name == "_native":
                            violations.append(f"{relative}:{node.lineno} -> from encre import {alias.name}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "encre._native" or alias.name.startswith("encre._native."):
                        violations.append(f"{relative}:{node.lineno} -> {alias.name}")
    return violations


#: Low-level storage primitives outside ``encre/capabilities/`` allowed to do raw
#: atomic file replacement.  Currently empty: every business/persistence module
#: must use ``encre.capabilities.fs`` (``atomic_write``/``write_text``/``file_lock``).
ATOMIC_WRITE_OWNERS: frozenset[str] = frozenset()

#: Exact filesystem-seam implementation files (relative to ``encre/``) where
#: ``open``/``os.open``/file-lock primitives ARE the seam implementation rather
#: than a bypass: ``fs_dir.py`` is split verbatim out of ``fs.py`` and re-exported
#: by it (``open_append`` returns a live append handle, ``write_exclusive`` uses
#: ``O_EXCL``).  Exact filenames only -- never a directory prefix exemption.
ATOMIC_WRITE_SEAM_FILES: frozenset[str] = frozenset({
    "capabilities/fs.py",
    "capabilities/fs_dir.py",
})

#: Sole token counting / tokenization owner (relative to ``encre/``).
TOKENIZATION_OWNER = "utils/tokens.py"


def _is_path_ctor(node: ast.AST) -> bool:
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Name) and f.id == "Path":
            return True
        if isinstance(f, ast.Attribute) and f.attr == "Path":
            return True
    return False


_WRITE_MODE_CHARS = "wax+"


def _is_write_mode(node: ast.AST | None, bindings: dict[str, set[str]] | None = None) -> bool:
    """Whether an ``open`` mode argument is (or may be) a write/update mode.

    ``w``, ``a``, ``x`` and ``+`` (update modes such as ``"r+"``/``"r+b"``) all
    write. ``None`` (omitted mode, default ``"r"``) is read-only. Non-literal
    variable modes are folded against known string constant *bindings*; a mode
    is treated as read-only only when every folded value is read-only, and
    otherwise conservatively as write-capable.
    """
    if node is None:
        return False
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str):
            return any(ch in node.value for ch in _WRITE_MODE_CHARS)
        return True
    if isinstance(node, ast.Name) and bindings and node.id in bindings and bindings[node.id]:
        return any(any(ch in val for ch in _WRITE_MODE_CHARS) for val in bindings[node.id])
    return True


def _write_mode_arg(node: ast.Call, position: int) -> ast.AST | None:
    if len(node.args) >= position + 1:
        return node.args[position]
    return next((kw.value for kw in node.keywords if kw.arg == "mode"), None)


def _string_assignments(stmts: list[ast.stmt]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for stmt in stmts:
        if isinstance(stmt, ast.Assign):
            targets, value = list(stmt.targets), stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            targets, value = [stmt.target], stmt.value
        else:
            continue
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                out.setdefault(target.id, set()).add(value.value)
    return out


def atomic_write_bypasses(root: Path | None = None) -> list[str]:
    """Direct write-mode ``open``/``io.open``, ``os.replace``/``os.rename``, ``Path.write_*``/``Path.open`` or lock imports outside the seam (alias-aware)."""
    base = root if root is not None else PACKAGE_ROOT
    violations: list[str] = []
    for path in python_files(base):
        relative = path.relative_to(base).as_posix()
        if relative in ATOMIC_WRITE_SEAM_FILES or relative in ATOMIC_WRITE_OWNERS:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent

        path_vars: set[str] = set()
        path_names: set[str] = {"Path"}
        pathlib_modules: set[str] = {"pathlib"}
        os_modules: set[str] = set()
        os_funcs: dict[str, str] = {}
        io_modules: set[str] = set()
        builtins_modules: set[str] = set()
        fs_module_names: set[str] = set()
        open_funcs: dict[str, str] = {"open": "open"}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "os":
                        os_modules.add(alias.asname or "os")
                    elif alias.name.startswith("os.") and alias.asname is None:
                        os_modules.add("os")
                    if alias.name == "io":
                        io_modules.add(alias.asname or "io")
                    elif alias.name.startswith("io.") and alias.asname is None:
                        io_modules.add("io")
                    if alias.name == "builtins":
                        builtins_modules.add(alias.asname or "builtins")
                    if alias.name == "pathlib":
                        pathlib_modules.add(alias.asname or "pathlib")
                    if alias.name == "encre.capabilities.fs" and alias.asname:
                        fs_module_names.add(alias.asname)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                if node.module == "os":
                    for alias in node.names:
                        if alias.name in ("replace", "rename"):
                            os_funcs[alias.asname or alias.name] = f"os.{alias.name}"
                elif node.module in ("io", "builtins"):
                    for alias in node.names:
                        if alias.name == "open":
                            open_funcs[alias.asname or "open"] = f"{node.module}.open"
                elif node.module == "pathlib":
                    for alias in node.names:
                        if alias.name in ("Path", "PosixPath", "WindowsPath"):
                            path_names.add(alias.asname or alias.name)
                elif node.module == "encre.capabilities":
                    for alias in node.names:
                        if alias.name == "fs":
                            fs_module_names.add(alias.asname or "fs")

        def _is_path_call(val: ast.AST) -> bool:
            if _is_path_ctor(val):
                return True
            return isinstance(val, ast.Call) and isinstance(val.func, ast.Name) and val.func.id in path_names

        def _is_path_expr(val: ast.AST) -> bool:
            if _is_path_call(val):
                return True
            if isinstance(val, ast.BinOp) and isinstance(val.op, ast.Div):
                return _is_path_expr(val.left) or _is_path_expr(val.right)
            return isinstance(val, ast.Name) and val.id in path_vars

        assign_nodes = [n for n in ast.walk(tree) if isinstance(n, (ast.Assign, ast.AnnAssign))]
        for node in assign_nodes:
            if isinstance(node, ast.AnnAssign) and isinstance(node.annotation, (ast.Name, ast.Attribute)):
                ann = ast.unparse(node.annotation)
                if ann == "Path" or ann.endswith(".Path") or ann in path_names:
                    if isinstance(node.target, ast.Name):
                        path_vars.add(node.target.id)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
                for a in args:
                    if a.annotation is not None and ("Path" in ast.unparse(a.annotation) or ast.unparse(a.annotation) in path_names):
                        path_vars.add(a.arg)

        changed = True
        while changed:
            changed = False
            for node in assign_nodes:
                value = node.value if isinstance(node.value, ast.AST) else None
                if value is not None and _is_path_expr(value):
                    targets = list(node.targets) if isinstance(node, ast.Assign) else [node.target]
                    for t in targets:
                        if isinstance(t, ast.Name) and t.id not in path_vars:
                            path_vars.add(t.id)
                            changed = True

        callable_aliases: dict[str, str] = {**open_funcs, **os_funcs}

        def _callable_target(val: ast.AST) -> str | None:
            if isinstance(val, ast.Name):
                return callable_aliases.get(val.id)
            if isinstance(val, ast.Attribute):
                if isinstance(val.value, ast.Name):
                    vid = val.value.id
                    if val.attr in ("replace", "rename") and vid in os_modules:
                        return f"os.{val.attr}"
                    if val.attr == "open" and vid in io_modules:
                        return "io.open"
                    if val.attr == "open" and vid in builtins_modules:
                        return "builtins.open"
                on_fs = isinstance(val.value, ast.Name) and val.value.id in fs_module_names
                if val.attr == "write_text" and not on_fs:
                    return "Path.write_text"
                if val.attr == "write_bytes" and _is_path_expr(val.value):
                    return "Path.write_bytes"
                if val.attr == "open" and _is_path_expr(val.value):
                    return "Path.open"
            return None

        changed = True
        while changed:
            changed = False
            for node in assign_nodes:
                value = node.value if isinstance(node.value, ast.AST) else None
                if value is None:
                    continue
                label = _callable_target(value)
                if label is None:
                    continue
                targets = list(node.targets) if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if isinstance(t, ast.Name) and callable_aliases.get(t.id) != label:
                        callable_aliases[t.id] = label
                        changed = True

        # Module-level string bindings come from statements outside functions/classes.
        module_only_stmts: list[ast.stmt] = []
        stack: list[ast.AST] = list(tree.body)
        while stack:
            item = stack.pop()
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(item, ast.stmt):
                module_only_stmts.append(item)
            stack.extend(ast.iter_child_nodes(item))
        global_bindings = _string_assignments(module_only_stmts)

        func_bindings: dict[int, dict[str, set[str]]] = {}
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                local = _string_assignments([n for n in ast.walk(fn) if isinstance(n, ast.stmt)])
                func_bindings[id(fn)] = local

        def _mode_bindings(mode_node: ast.AST | None) -> dict[str, set[str]]:
            if mode_node is None:
                return global_bindings
            cur: ast.AST | None = mode_node
            while cur is not None and cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    merged = dict(global_bindings)
                    for k, vals in func_bindings.get(id(cur), {}).items():
                        merged[k] = set(vals)
                    return merged
            return global_bindings

        def _mode_writes(mode_node: ast.AST | None) -> bool:
            return _is_write_mode(mode_node, _mode_bindings(mode_node))

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            loc = f"{relative}:{node.lineno}"
            if isinstance(f, ast.Name):
                label = callable_aliases.get(f.id)
                if label in ("open", "io.open", "builtins.open"):
                    if _mode_writes(_write_mode_arg(node, 1)):
                        violations.append(f"{loc} -> {label}(..., write mode)")
                elif label in ("os.replace", "os.rename"):
                    violations.append(f"{loc} -> {label}")
                elif label in ("Path.write_text", "Path.write_bytes"):
                    violations.append(f"{loc} -> {label}")
                elif label == "Path.open":
                    if _mode_writes(_write_mode_arg(node, 0)):
                        violations.append(f"{loc} -> Path.open(..., write mode)")
            elif isinstance(f, ast.Attribute):
                if f.attr in ("replace", "rename") and isinstance(f.value, ast.Name) and f.value.id in os_modules:
                    violations.append(f"{loc} -> os.{f.attr}")
                elif f.attr == "open" and isinstance(f.value, ast.Name) and (
                    f.value.id in io_modules or f.value.id in builtins_modules
                ):
                    if _mode_writes(_write_mode_arg(node, 1)):
                        label = "io.open" if f.value.id in io_modules else "builtins.open"
                        violations.append(f"{loc} -> {label}(..., write mode)")
                elif f.attr == "write_text":
                    receiver = f.value
                    if not (isinstance(receiver, ast.Name) and receiver.id in fs_module_names):
                        violations.append(f"{loc} -> Path.{f.attr}")
                elif f.attr == "write_bytes":
                    receiver = f.value
                    if _is_path_expr(receiver):
                        violations.append(f"{loc} -> Path.{f.attr}")
                elif f.attr == "open":
                    mode = _write_mode_arg(node, 0)
                    receiver = f.value
                    explicit_write = (
                        isinstance(mode, ast.Constant)
                        and isinstance(mode.value, str)
                        and any(ch in mode.value for ch in _WRITE_MODE_CHARS)
                    )
                    if (_is_path_expr(receiver) or explicit_write) and _mode_writes(mode):
                        violations.append(f"{loc} -> Path.open(..., write mode)")

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in ("msvcrt", "fcntl"):
                if relative not in ATOMIC_WRITE_SEAM_FILES:
                    violations.append(f"{relative}:{node.lineno} -> file lock import {node.module}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in ("msvcrt", "fcntl") and relative not in ATOMIC_WRITE_SEAM_FILES:
                        violations.append(f"{relative}:{node.lineno} -> file lock import {alias.name}")
    return violations


def _is_len_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    return (isinstance(f, ast.Name) and f.id == "len") or (
        isinstance(f, ast.Attribute) and f.attr == "len" and isinstance(f.value, ast.Name) and f.value.id == "builtins"
    )


def _target_names(targets: list[ast.AST]) -> list[str]:
    names: list[str] = []
    for target in targets:
        for sub in ast.walk(target):
            if isinstance(sub, ast.Name):
                names.append(sub.id.lower())
            elif isinstance(sub, ast.Attribute):
                names.append(sub.attr.lower())
    return names


def tokenization_bypasses(root: Path | None = None) -> list[str]:
    """Token counting/estimation bypasses outside ``utils/tokens.py`` (SPEC 0.4).

    Flags direct ``tiktoken`` imports or ``tiktoken.get_encoding`` /
    ``tiktoken.encoding_for_model`` calls (including via import aliases), and
    ``len(...) // 4`` / ``len(...) / 4`` heuristics only when the enclosing
    assignment target or enclosing function name mentions ``token`` (so float
    byte-count math such as ``count = len(decoded) // 4`` is never flagged).
    """
    base = root if root is not None else PACKAGE_ROOT
    violations: list[str] = []
    for path in python_files(base):
        relative = path.relative_to(base).as_posix()
        if relative == TOKENIZATION_OWNER:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent

        tiktoken_modules: set[str] = set()
        tiktoken_funcs: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "tiktoken" or alias.name.startswith("tiktoken."):
                        if alias.name == "tiktoken":
                            tiktoken_modules.add(alias.asname or "tiktoken")
                        violations.append(
                            f"{relative}:{node.lineno} -> import {alias.name} (use encre.{TOKENIZATION_OWNER[:-3].replace('/', '.')})"
                        )
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module == "tiktoken" or node.module.startswith("tiktoken."):
                    violations.append(
                        f"{relative}:{node.lineno} -> from {node.module} import ... (tokenization seam bypass)"
                    )
                    for alias in node.names:
                        if alias.name in ("get_encoding", "encoding_for_model"):
                            tiktoken_funcs[alias.asname or alias.name] = f"tiktoken.{alias.name}"

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                f = node.func
                if isinstance(f, ast.Name) and f.id in tiktoken_funcs:
                    violations.append(f"{relative}:{node.lineno} -> {tiktoken_funcs[f.id]}() call outside token seam")
                elif (
                    isinstance(f, ast.Attribute)
                    and f.attr in ("get_encoding", "encoding_for_model")
                    and isinstance(f.value, ast.Name)
                    and f.value.id in tiktoken_modules
                ):
                    violations.append(f"{relative}:{node.lineno} -> tiktoken.{f.attr}() call outside token seam")
            elif (
                isinstance(node, ast.BinOp)
                and isinstance(node.op, (ast.FloorDiv, ast.Div))
                and isinstance(node.right, ast.Constant)
                and node.right.value == 4
                and isinstance(node.right.value, (int, float))
                and _is_len_call(node.left)
            ):
                assign_token = False
                func_token = False
                assign_checked = False
                cur: ast.AST = node
                while cur in parents:
                    cur = parents[cur]
                    if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        func_token = "token" in cur.name.lower()
                        break
                    if isinstance(cur, ast.Lambda):
                        break
                    if not assign_checked and isinstance(cur, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                        targets = list(cur.targets) if isinstance(cur, ast.Assign) else [cur.target]
                        assign_token = any("token" in name for name in _target_names(targets))
                        assign_checked = True
                if assign_token or func_token:
                    op_label = "//" if isinstance(node.op, ast.FloorDiv) else "/"
                    violations.append(
                        f"{relative}:{node.lineno} -> heuristic token estimate len(...) {op_label} 4 outside {TOKENIZATION_OWNER}"
                    )
    return violations



def _accumulate_imports(matrix: dict[str, Counter[str]], owner: str, module_imports: set[str]) -> None:
    for module in module_imports:
        target_parts = module.split(".")
        if len(target_parts) > 1:
            target = target_parts[1]
            if target != owner:
                matrix[owner][target] += 1


def audit() -> dict[str, object]:
    ratchet = load_ratchet()

    matrix: dict[str, Counter[str]] = defaultdict(Counter)
    module_matrix: dict[str, Counter[str]] = defaultdict(Counter)
    loop_to_agent: list[str] = []
    feature_violations: dict[str, list[str]] = {}
    contract_violations: list[str] = []
    surface_violations: list[str] = []
    silent: list[str] = []
    oversized: list[tuple[int, str]] = []
    class_locations: dict[str, list[str]] = defaultdict(list)

    for path in python_files(PACKAGE_ROOT):
        relative = path.relative_to(PACKAGE_ROOT).as_posix()
        parts = relative.split("/")
        owner = parts[0] if len(parts) > 1 else "<top-level>"
        module_imports = imports_of(path)
        _accumulate_imports(matrix, owner, module_imports)
        _accumulate_imports(module_matrix, owner, module_level_imports_of(path))

        if owner == "loop":
            for module in module_imports:
                if module == "encre.agent" or module.startswith("encre.agent."):
                    loop_to_agent.append(f"{relative} -> {module}")
            allowed = ratchet.get(relative, frozenset())
            extra = {
                m
                for m in module_imports
                if len(m.split(".")) > 1 and m.split(".")[1] in FEATURE_ROOTS
            } - allowed
            if extra:
                feature_violations[relative] = sorted(extra)

        if owner == "contracts":
            for module in module_imports:
                if not (module == "encre.contracts" or module.startswith("encre.contracts.")):
                    contract_violations.append(f"{relative} -> {module}")

        if owner == "kernel":
            for module in module_imports:
                if any(module == s or module.startswith(s + ".") for s in SURFACE_MODULES):
                    surface_violations.append(f"{relative} -> {module}")

        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and is_silent_handler(node):
                silent.append(f"{relative}:{node.lineno}")
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                class_locations[node.name].append(relative)

        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > 800:
            oversized.append((lines, relative))

    duplicates = {name: files for name, files in class_locations.items() if len(files) > 1}
    oversized.sort(reverse=True)
    product_kernel = product_kernel_imports()
    token_bypasses = tokenization_bypasses()
    seam = seam_bypasses() + token_bypasses
    part_slices = legacy_part_slices()
    plugin_sdk = plugin_sdk_bypasses()
    pkg_bans = forbidden_package_edges()
    module_graph = {k: dict(v) for k, v in sorted(module_matrix.items())}
    full_graph = {k: dict(v) for k, v in sorted(matrix.items())}
    # SPEC E.2 / J.2 zero-cycle hard ratchet on the full import graph (all
    # non-TYPE_CHECKING imports from imports_of(), including function-level
    # lazy imports), so multi-hop lazy cycles joining any SPEC target pair
    # cannot hide behind deferred imports.
    pkg_cycles = target_package_cycles(full_graph)
    module_sccs = [scc for scc in strongly_connected_components(module_graph) if len(scc) >= 2]
    non_target_sccs = [
        scc for scc in module_sccs
        if not any(pair <= set(scc) for pair in TARGET_CYCLE_PAIRS)
    ]
    full_sccs = [scc for scc in strongly_connected_components(full_graph) if len(scc) >= 2]
    native_bypasses = native_entry_bypasses()
    atomic_bypasses = atomic_write_bypasses()
    wheel_namespace = wheel_namespace_violations()

    return {
        "matrix": {k: dict(v) for k, v in sorted(matrix.items())},
        "module_matrix": module_graph,
        "loop_to_agent": loop_to_agent,
        "feature_violations": feature_violations,
        "contract_violations": contract_violations,
        "surface_violations": surface_violations,
        "product_kernel": product_kernel,
        "seam_bypasses": seam,
        "tokenization_bypasses": token_bypasses,
        "plugin_sdk_bypasses": plugin_sdk,
        "forbidden_package_edges": pkg_bans,
        "legacy_part_slices": part_slices,
        "package_cycles": pkg_cycles,
        "non_target_package_sccs": non_target_sccs,
        "full_package_sccs": full_sccs,
        "native_entry_bypasses": native_bypasses,
        "atomic_write_bypasses": atomic_bypasses,
        "wheel_namespace": wheel_namespace,
        "silent_excepts": silent,
        "oversized": oversized,
        "duplicates": duplicates,
        "counts": {
            "silent_excepts": len(silent),
            "files_over_800_lines": len(oversized),
            "duplicate_class_names": len(duplicates),
            "loop_to_agent_imports": len(loop_to_agent),
            "product_kernel_imports": len(product_kernel),
            "seam_bypasses": len(seam),
            "tokenization_bypasses": len(token_bypasses),
            "plugin_sdk_bypasses": len(plugin_sdk),
            "forbidden_package_edges": len(pkg_bans),
            "legacy_part_slices": len(part_slices),
            "package_cycles": len(pkg_cycles),
            "non_target_package_sccs": len(non_target_sccs),
            "full_package_sccs": len(full_sccs),
            "native_entry_bypasses": len(native_bypasses),
            "atomic_write_bypasses": len(atomic_bypasses),
            "wheel_namespace": len(wheel_namespace),
        },
    }


def _print_report(report: dict[str, object]) -> None:
    counts = report["counts"]
    assert isinstance(counts, dict)

    print("Encre Agent Harness — architecture audit")
    print("=" * 44)
    print(f"package root: {PACKAGE_ROOT}")
    print()
    print("Dependency matrix (importer -> imported, reference count)")
    matrix = report["matrix"]
    assert isinstance(matrix, dict)
    for owner, targets in matrix.items():
        rendered = ", ".join(f"{t}={n}" for t, n in sorted(targets.items()))
        print(f"  {owner:<16} {rendered}")
    print()

    print("Hard rules")
    for label, key in (
        ("loop -> agent", "loop_to_agent"),
        ("kernel -> feature (new)", "feature_violations"),
        ("contracts -> outside contracts", "contract_violations"),
        ("kernel -> surface", "surface_violations"),
        ("product -> raw kernel", "product_kernel"),
        ("capability/token outside seam", "seam_bypasses"),
        ("plugin -> internal (SDK only)", "plugin_sdk_bypasses"),
        ("forbidden package edges", "forbidden_package_edges"),
        ("new numbered part slices", "legacy_part_slices"),
        ("target package cycles (full graph)", "package_cycles"),
        ("native_api single entry", "native_entry_bypasses"),
        ("atomic write/lock seam", "atomic_write_bypasses"),
        ("wheel namespace isolation (J.2)", "wheel_namespace"),
    ):
        violations = report[key]
        assert isinstance(violations, list | dict)
        status = "OK" if not violations else f"FAIL ({len(violations)})"
        print(f"  {label:<32} {status}")
        if violations:
            if isinstance(violations, dict):
                for file, mods in violations.items():
                    print(f"      {file}: {', '.join(mods)}")
            else:
                for item in violations:
                    print(f"      {item}")
    print()

    print("Debt counters (baseline -> current)")
    for key, baseline in BASELINES.items():
        current = counts[key]
        arrow = "OK" if current <= baseline else "REGRESSED"
        print(f"  {key:<28} {baseline:>4} -> {current:<4} {arrow}")
    print()

    oversized = report["oversized"]
    assert isinstance(oversized, list)
    print("Largest modules")
    for lines, relative in oversized[:15]:
        print(f"  {lines:>5}  {relative}")
    print()

    duplicates = report["duplicates"]
    assert isinstance(duplicates, dict)
    print(f"Duplicate top-level class names: {len(duplicates)}")
    for name, files in sorted(duplicates.items()):
        print(f"  {name}: {', '.join(files)}")
    print()
    non_target_sccs = report.get("non_target_package_sccs", [])
    full_sccs = report.get("full_package_sccs", [])
    print(f"Module-level non-target SCCs (non-blocking): {non_target_sccs}")
    sizes = sorted((len(s) for s in full_sccs), reverse=True)
    print(f"Lazy-inclusive package SCCs (non-blocking): {len(sizes)} component(s), sizes {sizes}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        action="store_true",
        help="report only; never fail (the gate is blocking by default)",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args(argv)

    report = audit()
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        _print_report(report)

    if args.report:
        return 0

    counts = report["counts"]
    assert isinstance(counts, dict)
    failures: list[str] = []
    for key in (
        "loop_to_agent_imports",
        "silent_excepts",
        "files_over_800_lines",
        "duplicate_class_names",
    ):
        if counts[key] > BASELINES[key]:
            failures.append(f"{key}: {counts[key]} > baseline {BASELINES[key]}")
    for key in (
        "feature_violations",
        "contract_violations",
        "surface_violations",
        "product_kernel",
        "seam_bypasses",
        "plugin_sdk_bypasses",
        "forbidden_package_edges",
        "legacy_part_slices",
        "package_cycles",
        "native_entry_bypasses",
        "atomic_write_bypasses",
        "wheel_namespace",
    ):
        if report[key]:
            failures.append(f"{key}: {report[key]}")

    if failures:
        print("\nGATE FAILURES:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1
    print("\ngate: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
