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
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

"""Wire-protocol snapshot gate (C4 stability).

Pins the frame vocabulary projected by ``events/wire.py`` — the single
source of truth both the desktop bridge and the headless JSONL transport
dispatch on.  A frame name added, removed, or renamed here changes what
consumers receive; this test turns that change from silent drift into a
reviewed diff.  When the vocabulary legitimately changes, update
``_SNAPSHOT`` and bump ``WIRE_PROTOCOL_VERSION`` in the same change.
"""

import ast
import re
from pathlib import Path

from encre.events.wire import WIRE_PROTOCOL_VERSION

WIRE_PATH = Path(__file__).resolve().parents[1] / "encre" / "events" / "wire.py"

#: Frozen frame vocabulary at WIRE_PROTOCOL_VERSION 3.
_SNAPSHOT = frozenset({
    "artifacts_update",
    "assistant_boundary",
    "compact",
    "compact_failed",
    "compact_starting",
    "engine_install_progress",
    "engine_install_request",
    "error",
    "finish",
    "permission_request",
    "plan_update",
    "prompt_cache",
    "question_request",
    "references_update",
    "retry",
    "review",
    "spec_update",
    "system_message",
    "text_delta",
    "thinking_delta",
    "tool_call_delta",
    "tool_call_end",
    "tool_call_start",
    "tool_progress",
    "tool_result",
    "workflow_completed",
    "workflow_started",
    "workflow_task",
})


def _vocabulary() -> frozenset[str]:
    """Frame names literally constructed in wire.py's projection code."""
    tree = ast.parse(WIRE_PATH.read_text(encoding="utf-8", errors="ignore"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "WireFrame"):
            continue
        if node.args and isinstance(node.args[0], ast.Constant):
            value = node.args[0].value
            if isinstance(value, str) and re.fullmatch(r"[a-z_]+", value):
                names.add(value)
    return frozenset(names)


def test_wire_version_stamped():
    assert isinstance(WIRE_PROTOCOL_VERSION, int)
    assert WIRE_PROTOCOL_VERSION >= 1


def test_frame_vocabulary_matches_snapshot():
    live = _vocabulary()
    added = live - _SNAPSHOT
    removed = _SNAPSHOT - live
    assert not added, (
        f"new wire frame(s) {sorted(added)}: update _SNAPSHOT and bump "
        "WIRE_PROTOCOL_VERSION in events/wire.py"
    )
    assert not removed, (
        f"wire frame(s) {sorted(removed)} vanished: this breaks consumers; "
        "restore them or review a major version bump"
    )


def test_vocabulary_extraction_finds_frames():
    # guard the extractor itself: it must never silently return empty
    live = _vocabulary()
    assert len(live) >= 20, "frame extraction regressed — snapshot gate is blind"
