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

"""Characterization tests for commitment scheduling in memdir models.

Locks the CURRENT pure-arithmetic behavior of `iter_due_commitments` and
`_commitment_fire_time` in `memdir/_memdir_models.py` -- the single source
of truth for "does this commitment need a wake right now".
"""

from encre.memdir._memdir_models import (
    COMMITMENT_DEADLINE_KEY,
    COMMITMENT_MAX_REMINDS_KEY,
    COMMITMENT_REMIND_BEFORE_KEY,
    COMMITMENT_REMIND_REPEAT_KEY,
    COMMITMENT_STAGE_KEY,
    COMMITMENT_STATUS_ACTIVE,
    COMMITMENT_STATUS_DONE,
    MemoryEntry,
    MemoryType,
    _commitment_fire_time,
    iter_due_commitments,
)


def _commitment(deadline, *, stage=0, max_reminds=2, remind_before=86400.0,
                remind_repeat=86400.0, status=COMMITMENT_STATUS_ACTIVE,
                superseded_by=""):
    return MemoryEntry(
        content="follow up",
        type=MemoryType.COMMITMENT.value,
        id="m1",
        superseded_by=superseded_by,
        metadata={
            COMMITMENT_DEADLINE_KEY: deadline,
            COMMITMENT_STAGE_KEY: stage,
            COMMITMENT_MAX_REMINDS_KEY: max_reminds,
            COMMITMENT_REMIND_BEFORE_KEY: remind_before,
            COMMITMENT_REMIND_REPEAT_KEY: remind_repeat,
            "commitment_status": status,
        },
    )


def test_fire_time_stage_one_is_deadline_minus_remind_before():
    entry = _commitment(1000.0, remind_before=100.0)
    assert _commitment_fire_time(entry, 1) == 900.0


def test_fire_time_later_stage_anchors_at_deadline():
    entry = _commitment(1000.0, remind_repeat=50.0)
    assert _commitment_fire_time(entry, 2) == 1000.0
    assert _commitment_fire_time(entry, 3) == 1050.0


def test_fire_time_malformed_deadline_is_none():
    entry = MemoryEntry(content="c", type=MemoryType.COMMITMENT.value, metadata={})
    assert _commitment_fire_time(entry, 1) is None


def test_iter_skips_non_commitment_entries():
    ep = MemoryEntry(content="note", type=MemoryType.EPISODE.value, metadata={
        COMMITMENT_DEADLINE_KEY: 1000.0})
    due, expired = iter_due_commitments([ep], now=9999.0)
    assert due == [] and expired == []


def test_iter_marks_due_when_next_fire_arrived():
    entry = _commitment(1000.0, remind_before=100.0, stage=0)  # fire(1)=900
    due, expired = iter_due_commitments([entry], now=950.0)
    assert len(due) == 1 and due[0][1] == 1
    assert expired == []


def test_iter_marks_expired_when_budget_exhausted():
    # stage == max_reminds -> next_stage(3) > 2; last_fire = fire(2) = deadline
    entry = _commitment(1000.0, stage=2, max_reminds=2, remind_repeat=0.0)
    due, expired = iter_due_commitments([entry], now=1001.0)
    assert due == [] and expired == ["m1"]


def test_iter_skips_superseded():
    entry = _commitment(1000.0, remind_before=100.0, superseded_by="m2")
    due, expired = iter_due_commitments([entry], now=9999.0)
    assert due == [] and expired == []


def test_iter_skips_terminal_status():
    entry = _commitment(1000.0, remind_before=100.0, status=COMMITMENT_STATUS_DONE)
    due, expired = iter_due_commitments([entry], now=9999.0)
    assert due == [] and expired == []
