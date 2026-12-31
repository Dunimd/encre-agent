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

"""Characterization tests for memdir layer data-model contracts.

Locks the CURRENT behavior of `MemoryType`, `DecayState`, `MemoryLink` and
`MemoryEntry` in `memdir/layers.py` before any refactor, so a model-layer
split is guarded by a green suite.
"""

from encre.memdir.layers import (
    DecayState,
    MemoryEntry,
    MemoryLink,
    MemoryType,
)

# ── MemoryType ────────────────────────────────────────────────────────

def test_memory_type_members():
    assert {t.value for t in MemoryType} == {
        "working", "fact", "preference", "decision",
        "lesson", "entity", "episode", "commitment",
    }


def test_memory_type_canonical_known_value():
    assert MemoryType.canonical("fact") is MemoryType.FACT
    assert MemoryType.canonical("  DECISION ") is MemoryType.DECISION


def test_memory_type_canonical_passthrough_enum():
    assert MemoryType.canonical(MemoryType.LESSON) is MemoryType.LESSON


def test_memory_type_canonical_unknown_falls_back_to_episode():
    assert MemoryType.canonical("totally-unknown") is MemoryType.EPISODE


def test_memory_type_canonical_legacy_name_remapped():
    # a pre-revision taxonomy name maps onto its canonical kind
    assert MemoryType.canonical("episodic") is MemoryType.EPISODE


def test_memory_type_from_suggestion_never_raises():
    assert MemoryType.from_suggestion(None) is MemoryType.EPISODE
    assert MemoryType.from_suggestion("preference") is MemoryType.PREFERENCE


# ── DecayState ────────────────────────────────────────────────────────

def test_decay_state_roundtrip():
    d = DecayState(last_access=100.0, access_count=3, archived=True, decay_score=0.75)
    back = DecayState.from_dict(d.to_dict())
    assert back.last_access == 100.0
    assert back.access_count == 3
    assert back.archived is True
    assert back.decay_score == 0.75


def test_decay_state_from_dict_defaults():
    d = DecayState.from_dict(None)
    assert d.access_count == 0
    assert d.archived is False
    assert d.decay_score == 0.0


# ── MemoryLink ────────────────────────────────────────────────────────

def test_memory_link_roundtrip():
    link = MemoryLink(target_id="m2", relation="causes", weight=0.8)
    back = MemoryLink.from_dict(link.to_dict())
    assert back.target_id == "m2"
    assert back.weight == 0.8


def test_memory_link_relation_stringified():
    link = MemoryLink(target_id="m3")
    assert isinstance(link.relation, str)


# ── MemoryEntry ───────────────────────────────────────────────────────

def test_memory_entry_roundtrip():
    entry = MemoryEntry(content="remember this", type="fact", importance=0.9)
    back = MemoryEntry.from_dict(entry.to_dict())
    assert back.content == "remember this"
    assert back.type == "fact"
    assert back.importance == 0.9
    assert back.id == entry.id


def test_memory_entry_defaults():
    entry = MemoryEntry(content="x")
    assert entry.type == MemoryType.EPISODE.value
    assert entry.version == 1
    assert entry.links == []
