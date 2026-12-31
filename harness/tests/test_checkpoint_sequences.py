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

"""Characterization tests for checkpoint combo sequences (B2 stability).

Extends the single-call coverage in
``test_session_checkpoint_snapshot_characterization.py`` with *sequences*:
the mutation patterns that occur across a real turn loop (checkpoint ->
mutate -> checkpoint -> evict -> list).  These pin the LRU eviction and
snapshot-isolation invariants that rollback correctness depends on.
"""

from collections import OrderedDict

from encre.session.checkpoints import SessionCheckpoints


class _FakeSession:
    """Minimal duck-typed host exposing the attrs the mixin reads."""

    def __init__(self, max_checkpoints: int = 5):
        self.messages = [{"role": "user", "content": "hi"}]
        self.metadata = {}
        self.plan_items = []
        self.artifacts = []
        self.references = []
        self.file_snapshots = {}
        self.tool_call_count = 0
        self.turn_count = 0
        self.active_branch_id = "main"
        self._branch_counter = 0
        self.branches = {}
        self._checkpoints = OrderedDict()
        self._max_checkpoints = max_checkpoints


def test_sequential_checkpoints_each_isolated():
    sess = _FakeSession()
    c1 = SessionCheckpoints.checkpoint(sess, "t0")
    sess.messages.append({"role": "assistant", "content": "a"})
    c2 = SessionCheckpoints.checkpoint(sess, "t1")
    sess.messages.append({"role": "assistant", "content": "b"})
    c3 = SessionCheckpoints.checkpoint(sess, "t2")
    assert len(sess._checkpoints[c1].messages) == 1
    assert len(sess._checkpoints[c2].messages) == 2
    assert len(sess._checkpoints[c3].messages) == 3


def test_checkpoint_ids_unique_across_sequence():
    sess = _FakeSession()
    ids = [SessionCheckpoints.checkpoint(sess) for _ in range(8)]
    assert len(set(ids)) == len(ids)


def test_lru_eviction_drops_oldest_first():
    sess = _FakeSession(max_checkpoints=3)
    ids = [SessionCheckpoints.checkpoint(sess, f"c{i}") for i in range(5)]
    # the two oldest are evicted, the newest three survive
    assert ids[0] not in sess._checkpoints
    assert ids[1] not in sess._checkpoints
    assert [ids[2], ids[3], ids[4]] == list(sess._checkpoints.keys())


def test_evicted_snapshot_does_not_resurrect():
    sess = _FakeSession(max_checkpoints=2)
    old = SessionCheckpoints.checkpoint(sess, "old")
    sess.messages.append({"role": "assistant", "content": "x"})
    SessionCheckpoints.checkpoint(sess, "new1")
    SessionCheckpoints.checkpoint(sess, "new2")  # evicts `old`
    assert old not in sess._checkpoints
    # mutating the session must not bring the evicted snapshot back
    sess.messages.append({"role": "assistant", "content": "y"})
    assert old not in sess._checkpoints


def test_checkpoint_after_mutation_reflects_current_state():
    sess = _FakeSession()
    SessionCheckpoints.checkpoint(sess, "before")
    sess.messages[0]["content"] = "mutated-in-place"
    sess.tool_call_count = 7
    snap = SessionCheckpoints.checkpoint(sess, "after")
    stored = sess._checkpoints[snap]
    assert stored.messages[0]["content"] == "mutated-in-place"
    assert stored.tool_call_count == 7
