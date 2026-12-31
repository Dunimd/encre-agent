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

"""Characterization tests for session checkpoint snapshotting.

Locks the CURRENT behavior of `SessionCheckpoints.checkpoint` /
`list_checkpoints` -- deep-copy snapshot isolation and LRU eviction.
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


def test_checkpoint_returns_id_and_stores():
    sess = _FakeSession()
    cid = SessionCheckpoints.checkpoint(sess, "before edit")
    assert cid
    assert cid in sess._checkpoints
    assert sess._checkpoints[cid].label == "before edit"


def test_checkpoint_deep_copies_messages():
    sess = _FakeSession()
    cid = SessionCheckpoints.checkpoint(sess)
    sess.messages.append({"role": "user", "content": "mutated"})
    # the stored snapshot is isolated from later mutation
    assert len(sess._checkpoints[cid].messages) == 1


def test_list_checkpoints_reports_counts():
    sess = _FakeSession()
    sess.messages.append({"role": "assistant", "content": "yo"})
    SessionCheckpoints.checkpoint(sess)
    listing = SessionCheckpoints.list_checkpoints(sess)
    assert len(listing) == 1
    assert listing[0]["message_count"] == 2


def test_max_checkpoints_evicts_oldest():
    sess = _FakeSession(max_checkpoints=2)
    first = SessionCheckpoints.checkpoint(sess)
    SessionCheckpoints.checkpoint(sess)
    SessionCheckpoints.checkpoint(sess)
    assert first not in sess._checkpoints  # oldest evicted
    assert len(sess._checkpoints) == 2


def test_checkpoint_disabled_returns_empty():
    sess = _FakeSession(max_checkpoints=0)
    assert SessionCheckpoints.checkpoint(sess) == ""
