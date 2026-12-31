#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

"""Concurrency-model audit for the agent harness.

The unified policy:

* **State protection** — ``threading.Lock``/``RLock``/``Event`` anywhere
  they guard shared state, including inside async functions.  Never
  converted blindly: an async function holding a threading lock is a
  policy decision, not an accident.
* **Async-first work** — new background *work* must be
  ``asyncio.to_thread``/tasks, not raw ``threading.Thread``.
* **Raw ``threading.Thread``** is approved only for the daemon
  infrastructure classes in ``APPROVED_THREADS`` below: long-lived relay
  loops, subprocess/stdio pumps, fire-and-forget exporters.  A new spawn
  site outside the baseline fails this audit; add it there only with a
  review justification.  The list may only shrink in intent — approved
  sites whose file disappears are cleaned on the next run.

Usage::

    python tools/concurrency_audit.py
"""


import ast
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "encre"

# Approved raw-Thread spawn sites: (module_path_posix, daemon_expected).
# Shrink only — a site that stops spawning threads should leave a comment
# here or the entry removed, never silently.
APPROVED_THREADS: dict[str, str] = {
    "encre/memdir/curator.py": "background idle-time curation worker",
    "encre/network_policy_proxy.py": "socket relay loops for the policy proxy",
    "encre/plugins/activation.py": "background plugin activation worker",
    "encre/plugins/transport.py": "subprocess/stdio pump + native sandbox spawn",
    # Approved transport.py stdio pump (_LineReader, 1 site) moved verbatim into
    # transport.py's private mixin during the 800-line split; no new Thread site.
    "encre/plugins/_transport_part.py": "subprocess stdio pump (_LineReader split from transport.py)",
    # Bounded native sandbox spawn helper moved out of transport.py: one worker
    # thread enforces the spawn timeout and kills an abandoned confined child.
    "encre/plugins/_transport_native.py": "bounded native sandbox spawn with timeout (split from transport.py)",
    # Synchronous HF generate producer paired with TextIteratorStreamer (1 site).
    "encre/backends/provider_local.py": "local HF generate stream producer thread paired with TextIteratorStreamer",
    # Daemon "ea-auto-activate" worker: streams auto-discovered EA plugins into
    # the registry after discover_all(wait=False) returns (same infra class as
    # activation.py's background activation worker).
    "encre/plugins/_discovery_ea_part.py": "background EA auto-activation worker",
}


def _is_getattr_thread(node: ast.AST, thread_modules: set[str]) -> bool:
    """True for ``getattr(threading, "Thread")`` (module aliases supported)."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "getattr"
        and len(node.args) >= 2
        and isinstance(node.args[0], ast.Name)
        and node.args[0].id in thread_modules
        and isinstance(node.args[1], ast.Constant)
        and node.args[1].value == "Thread"
    )


def _is_thread_base(base: ast.AST, thread_modules: set[str], thread_names: set[str]) -> bool:
    """True when a class base expression refers to ``threading.Thread``."""
    if isinstance(base, ast.Name):
        return base.id in thread_names
    return (
        isinstance(base, ast.Attribute)
        and base.attr == "Thread"
        and isinstance(base.value, ast.Name)
        and base.value.id in thread_modules
    )


def _thread_aliases(tree: ast.AST) -> tuple[set[str], set[str]]:
    """Collect module-local names bound to ``threading`` and ``threading.Thread`` (including Thread subclasses)."""
    thread_modules: set[str] = {"threading"}
    thread_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "threading":
                    thread_modules.add(alias.asname or "threading")
                elif alias.name.startswith("threading.") and alias.asname is None:
                    thread_modules.add("threading")
        elif isinstance(node, ast.ImportFrom) and node.module == "threading" and node.level == 0:
            for alias in node.names:
                if alias.name == "Thread":
                    thread_names.add(alias.asname or "Thread")
                elif alias.name == "*":
                    thread_names.add("Thread")

    # Propagate simple assignment aliases (``T2 = T1``, ``th = threading``,
    # ``Cls = threading.Thread``) and Thread subclasses to a fixed point.
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name not in thread_names:
                if any(_is_thread_base(b, thread_modules, thread_names) for b in node.bases):
                    thread_names.add(node.name)
                    changed = True
            targets: list[ast.AST] = []
            value: ast.AST | None = None
            if isinstance(node, ast.Assign):
                targets, value = list(node.targets), node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            if value is None:
                continue
            for target in targets:
                if not isinstance(target, ast.Name):
                    continue
                tid = target.id
                if isinstance(value, ast.Name):
                    if value.id in thread_names and tid not in thread_names:
                        thread_names.add(tid)
                        changed = True
                    if value.id in thread_modules and tid not in thread_modules:
                        thread_modules.add(tid)
                        changed = True
                elif (
                    isinstance(value, ast.Attribute)
                    and value.attr == "Thread"
                    and isinstance(value.value, ast.Name)
                    and value.value.id in thread_modules
                    and tid not in thread_names
                ):
                    thread_names.add(tid)
                    changed = True
                elif _is_getattr_thread(value, thread_modules) and tid not in thread_names:
                    thread_names.add(tid)
                    changed = True
    return thread_modules, thread_names


def _thread_calls(source: str) -> list[int]:
    """Return line numbers of ``Thread(...)`` spawn calls in *source* (alias/subclass/getattr aware)."""
    tree = ast.parse(source)
    thread_modules, thread_names = _thread_aliases(tree)
    lines: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "Thread"
            and isinstance(func.value, ast.Name)
            and func.value.id in thread_modules
        ):
            lines.append(node.lineno)
        elif isinstance(func, ast.Name) and func.id in thread_names:
            lines.append(node.lineno)
        elif _is_getattr_thread(func, thread_modules):
            lines.append(node.lineno)
    return sorted(lines)


def _module_key(path: Path, base: Path = PACKAGE_ROOT) -> str:
    return path.relative_to(base.parent).as_posix()


def audit(root: Path | None = None) -> tuple[list[str], list[str]]:
    """Return (unapproved_sites, stale_baseline_entries)."""
    base = root if root is not None else PACKAGE_ROOT
    seen: dict[str, int] = {}
    for path in sorted(base.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        key = _module_key(path, base)
        count = len(_thread_calls(path.read_text(encoding="utf-8", errors="ignore")))
        if count:
            seen[key] = count

    problems: list[str] = []
    for key in sorted(seen):
        if key not in APPROVED_THREADS:
            problems.append(f"UNAPPROVED {key} ({seen[key]} spawn site(s))")
    for key in APPROVED_THREADS:
        if key not in seen:
            problems.append(f"STALE-BASELINE {key}: approved but no Thread spawns remain")
    return problems, sorted(APPROVED_THREADS)


def main(argv: list[str]) -> int:
    problems, approved = audit()
    print(f"concurrency audit: {len(approved)} approved Thread-spawn modules")
    if problems:
        for p in problems:
            print("  " + p)
        print("\nRaw threading.Thread outside the approved infra classes is "
              "forbidden: use asyncio.to_thread/tasks, or justify an entry "
              "in APPROVED_THREADS.")
        return 1
    print("concurrency audit: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
