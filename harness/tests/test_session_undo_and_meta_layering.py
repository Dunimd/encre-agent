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

"""SPEC E.2: session layer must never import loop; UndoStack and metadata keys
live in session and are shared by the loop through one-way imports."""


import ast
from pathlib import Path

import pytest

ENCRE_ROOT = Path(__file__).resolve().parents[1] / "encre"


def test_session_package_has_zero_loop_imports() -> None:
    violations: list[str] = []
    for py in sorted((ENCRE_ROOT / "session").rglob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "encre.loop" or alias.name.startswith("encre.loop."):
                        violations.append(f"{py.relative_to(ENCRE_ROOT)}:{node.lineno} import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module == "encre.loop" or node.module.startswith("encre.loop."):
                    violations.append(f"{py.relative_to(ENCRE_ROOT)}:{node.lineno} from {node.module}")
    assert violations == [], f"session -> loop imports forbidden: {violations}"


@pytest.mark.asyncio
async def test_undo_stack_single_class_shared_and_functional(tmp_path: Path) -> None:
    from encre.capabilities import fs
    from encre.loop.phases.execute import UndoStack as LoopUndoStack
    from encre.session.undo import UndoStack as SessionUndoStack
    from encre.session.runtime import EncreSession

    assert LoopUndoStack is SessionUndoStack  # one implementation, re-export only

    target = tmp_path / "doc.txt"
    fs.write_text(target, "before")
    s = EncreSession.__new__(EncreSession)
    s._undo_stack = None
    s.store_key = str(tmp_path / "sess")
    s.id = "undo-test-session"
    s.metadata = {}
    stack = s.ensure_undo_stack()
    assert isinstance(stack, SessionUndoStack)

    tok = stack.capture("file_write", str(target))
    assert tok is not None
    fs.write_text(target, "after")
    rec = stack.commit(tok)
    assert rec is not None and rec["action"] == "modified"

    # New instance loads persisted stack from disk (cross-restart durability).
    stack2 = SessionUndoStack(str(tmp_path / "sess"))
    assert len(stack2._records) >= 1
    undone = stack2.pop_and_undo() if hasattr(stack2, "pop_and_undo") else None
    if undone is None:
        # Use EncreSession.undo() real API if stack method differs.
        await s.undo()
    assert fs.read_text(target) == "before"


def test_turn_meta_keys_single_source_and_shared() -> None:
    from encre.loop.turn_state import manager as tm
    from encre.session import turn_meta

    expected = {
        "META_TASK_STAGE_HISTORY": "task_stage_history",
        "META_WORKING_SET": "working_set",
        "META_TURN_SUMMARIES": "turn_summaries",
        "META_STUCK_EVENTS": "stuck_events",
        "META_DELEGATE_HISTORY": "delegate_history",
    }
    for name, value in expected.items():
        assert getattr(turn_meta, name) == value
        assert getattr(tm, name) == value
