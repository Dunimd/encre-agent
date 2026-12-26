#!/usr/bin/env python3
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""E.3 / B.4 flagship convergence guarantees (SPEC 2.B.4 and 2.E.3)."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
ENC_RE = REPO_ROOT / "harness" / "encre"


def test_b4_tools_validation_is_sole_module_and_executor_gone():
    from encre.tools import validation

    assert (ENC_RE / "tools" / "validation.py").is_file()
    assert not (ENC_RE / "tools" / "executor.py").exists()
    assert callable(getattr(validation, "validate_tool_args", None)) or len(
        [n for n in dir(validation) if not n.startswith("_")]
    ) > 0

    offenders: list[str] = []
    for base in ("harness", "core", "backend"):
        root = REPO_ROOT / base
        if not root.is_dir():
            continue
        for path in root.rglob("*.py"):
            if any(part in ("node_modules", ".git", "build", "dist") for part in path.parts):
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("encre.tools.executor"):
                    offenders.append(f"{path}:{node.lineno}")
    assert offenders == [], f"imports of removed tools.executor remain: {offenders}"


def test_b4_turn_context_is_single_source_of_truth():
    from encre.loop.turn_ctx import TurnContext

    assert inspect.isclass(TurnContext)
    defs: list[str] = []
    for base in ("harness/encre", "core/encre_agent"):
        for p in (REPO_ROOT / base).rglob("*.py"):
            try:
                tree = ast.parse(p.read_text(encoding="utf-8-sig"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and node.name in ("RunContext", "_TurnContext", "TurnContext"):
                    defs.append(f"{node.name}@{p.relative_to(REPO_ROOT)}:{node.lineno}")
    turn_like = [d for d in defs if d.startswith(("_TurnContext@", "TurnContext@"))]
    assert len(turn_like) == 1 and turn_like[0].startswith("TurnContext@"), turn_like


def test_e3_hooksystem_alias_is_single_hook_bus():
    from encre.hooks import EncreHookSystem, HookSystem
    from encre.hooks.system import HookSystem as HookSystemFromModule

    assert HookSystem is EncreHookSystem is HookSystemFromModule
    hs = HookSystem()
    events: list[str] = []

    def handler(payload):
        events.append("hit")
        return None

    hs.register_handler("pre_tool_exec", handler)
    assert len(events) == 0


@pytest.mark.asyncio
async def test_e3_pre_tool_runs_through_hook_system_only():
    from encre.hooks import HookSystem

    hs = HookSystem()
    seen: list[tuple[str, dict]] = []

    async def record(name, context, extra=None):
        seen.append((name, dict(context or {})))
        return None

    hs.register_handler("pre_tool_exec", record)
    out = await hs.emit_pre_tool("read_file", {"path": "a.txt"})
    assert out is None or isinstance(out, dict)
    assert seen == [("read_file", {"path": "a.txt"})]


def test_e3_delegation_engine_is_sole_subagent_dispatch():
    from encre.contracts.ports import DelegationPort
    from encre.delegation import DelegationEngine

    engine = DelegationEngine(None)
    assert isinstance(engine, DelegationPort)

    # SubAgentRunner.run must be called only from DelegationEngine, never directly by loop/agent.
    direct_runner_calls: list[str] = []
    runner_instantiations: list[str] = []
    for p in (ENC_RE / "loop").rglob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "SubAgentRunner":
                runner_instantiations.append(f"{p.relative_to(ENC_RE)}:{node.lineno}")
            if isinstance(node, ast.Attribute) and node.attr == "run" and isinstance(node.value, ast.Attribute):
                if node.value.attr == "_agent_runner":
                    direct_runner_calls.append(f"{p.relative_to(ENC_RE)}:{node.lineno}")

    assert len(runner_instantiations) == 1, f"SubAgentRunner instantiated in multiple places: {runner_instantiations}"
    assert runner_instantiations[0].startswith("loop\\wiring.py:") or runner_instantiations[0].startswith("loop/wiring.py:")
    assert direct_runner_calls == [], f"loop bypasses DelegationEngine to call runner directly: {direct_runner_calls}"
