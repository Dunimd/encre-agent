#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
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

"""Tests for the layered memory store and its consolidation rules.

The store under test is the real :class:`MemoryLayerStore`, backed by the real
entry-level :class:`MemoryConsolidator`, real encrypted
:mod:`encre.secure_io` persistence, the real append-only
:class:`EventSourcedBus`, and the real :class:`SignificanceJudge`.  No mock
store, consolidator or bus is substituted.

The suite pins down that all memory kinds round-trip losslessly through
serialisation, that a repeated pattern consolidates to exactly one long-term
memory, that unreferenced one-off candidates are evicted by capacity or TTL
while re-referenced ones are promoted, that ``attach(bus)`` intakes
``memory_candidate`` events idempotently and swallows malformed payloads, that
layer files are ciphertext at rest and reload identically, and that
below-threshold content never produces a memory at all.
"""

import json
import time

import pytest

from encre.events.ledger import EventSourcedBus
from encre.memdir.judgment import Experience, MemoryCandidate, SignificanceJudge
from encre.memdir.layers import (
    DecayState,
    LinkRelation,
    MemoryEntry,
    MemoryLayerStore,
    MemoryLink,
    MemoryType,
)
from encre.memdir.semantic import WorkingMemory
from encre_agent.secure_io import is_encrypted

#: A one-off, task-irrelevant intermediate output (a directory listing).  The
#: judge must never turn it into a candidate.
_ONE_OFF_LISTING = "\n".join([
    "src/main.py",
    "src/utils.py",
    "src/config.json",
    "README.md",
    "package.json",
    "tests/test_a.py",
])

#: A user correction: high significance, which should become a candidate.
_USER_CORRECTION = "我们项目的端口固定用 8080，不要再用 3000 了"


def _file_backed_store() -> bool:
    """Whether the active store actually writes to disk.

    The harness default keeps documents in an in-memory store; the product's
    ``FileStore`` is what adds encryption at rest.  Tests that assert on-disk
    ciphertext therefore only apply when the file store is installed.
    """
    from encre.kernel.services import get_store

    return type(get_store()).__name__ == "FileStore"


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Layer store rooted in a temp tree, with the data directory isolated."""
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    return MemoryLayerStore(root=tmp_path / "memory")


def _candidate(
    content: str,
    *,
    significance: float = 0.7,
    suggested_type: str = "fact",
    session_id: str = "sess-1",
    refs: list[str] | None = None,
) -> MemoryCandidate:
    """Build a judged candidate in the exact shape the judge publishes."""
    return MemoryCandidate(
        content=content,
        significance=significance,
        reasons=["repeated_pattern (w=0.75, s=1.00)"],
        source_refs=list(refs or []),
        suggested_type=suggested_type,
        session_id=session_id,
    )


# ----------------------------------------------------------------------
# 1. Memory kinds + lossless entry serialisation
# ----------------------------------------------------------------------


def test_memory_kinds_exist():
    """The enum carries exactly the node kinds defined by the spec."""
    assert {m.value for m in MemoryType} == {
        "working", "fact", "preference", "decision", "lesson", "entity", "episode",
        "commitment",
    }


def test_all_layers_write_and_read_back(store):
    """Each long-term kind persists and reloads through a single schema."""
    written: dict[str, MemoryEntry] = {}
    for memory_type in (
        MemoryType.FACT,
        MemoryType.PREFERENCE,
        MemoryType.DECISION,
        MemoryType.LESSON,
        MemoryType.ENTITY,
        MemoryType.EPISODE,
    ):
        entry = MemoryEntry(
            content=f"durable memory of kind {memory_type.value}",
            type=memory_type.value,
            importance=0.6,
            source="test",
        )
        store.store(entry)
        written[memory_type.value] = entry

    working = WorkingMemory()
    working.set_goal("ship the unified memory layers")
    working.add_finding("working memory is reused, not redefined")
    store.save_working(working)

    store.reload()

    for memory_type in (
        MemoryType.FACT,
        MemoryType.PREFERENCE,
        MemoryType.DECISION,
        MemoryType.LESSON,
        MemoryType.ENTITY,
        MemoryType.EPISODE,
    ):
        entries = store.by_type(memory_type)
        assert [e.id for e in entries] == [written[memory_type.value].id]
        assert entries[0].content == written[memory_type.value].content
        assert entries[0].memory_type is memory_type

    assert len(store.long_term()) == 6
    restored_working = store.load_working()
    assert restored_working.current_goal == "ship the unified memory layers"
    assert "reused, not redefined" in " ".join(restored_working.findings)


def test_memory_entry_serialisation_round_trip():
    """MemoryEntry survives a JSON round trip with every field intact."""
    entry = MemoryEntry(
        content="the deploy pipeline is reproducible",
        type=MemoryType.LESSON.value,
        importance=0.83,
        created_at=1700000000.5,
        links=[
            MemoryLink(
                target_id="abc123",
                relation=LinkRelation.SUPPORTS.value,
                weight=0.75,
                created_at=1700000001.0,
            ),
        ],
        decay=DecayState(
            last_access=1700000002.0, access_count=3, archived=True, decay_score=0.42,
        ),
        version=4,
        source="significance_judgment",
        source_refs=["evt-1", "evt-2"],
        metadata={"session_id": "sess-rt", "nested": {"a": 1}},
    )

    restored = MemoryEntry.from_dict(json.loads(json.dumps(entry.to_dict())))

    assert restored == entry
    assert restored.to_dict() == entry.to_dict()
    assert restored.links[0].target_id == "abc123"
    assert restored.decay.archived is True


# ----------------------------------------------------------------------
# 2. Repeated pattern -> exactly one long-term memory
# ----------------------------------------------------------------------


def test_repeated_candidate_consolidates_to_single_long_term(store):
    """Independent repeats yield one long-term memory -- and no belief growth.

    Repetition proves the statement recurs; it does not prove it is right.  The
    promotion path therefore requires the repeats to come from *different*
    sessions, and the merge raises no confidence and no importance.
    """
    text = "deploy always uses the blue environment"
    first = store.intake(_candidate(text, suggested_type="lesson"))
    original_importance = first.importance

    # First sighting is buffered only; no long-term memory exists yet.
    assert [e.id for e in store.buffer()] == [first.id]
    assert store.long_term() == []

    # A repeat inside the *same* session is recurrence, not evidence: it stays
    # buffered and must not promote the candidate.
    same_session = store.intake(_candidate(text, suggested_type="lesson"))
    assert same_session.id == first.id
    assert store.long_term() == []
    assert same_session.decay.observations == 2
    assert same_session.decay.confirmations == 0
    assert same_session.confidence == first.confidence
    assert same_session.importance == original_importance

    # A second, *independent* session promotes it.
    second = store.intake(
        _candidate(text, suggested_type="lesson", session_id="sess-2")
    )
    assert second.id == first.id

    long_term = store.long_term()
    assert len(long_term) == 1
    assert long_term[0].id == first.id
    assert store.buffer() == []
    # Re-observation is still not confirmation: the counters stay apart.
    assert long_term[0].decay.confirmations == 0
    assert long_term[0].decay.access_count == 0
    assert long_term[0].decay.observations == 3
    assert long_term[0].importance == original_importance
    assert long_term[0].confidence == first.confidence

    # A third sighting merges into that same long-term memory.
    third = store.intake(
        _candidate(text, suggested_type="lesson", session_id="sess-3")
    )
    assert third.id == first.id
    assert len(store.long_term()) == 1
    assert store.long_term()[0].decay.access_count == 0
    assert store.long_term()[0].version >= 3

    # Still one logical record after a reload: no duplicate revision survives.
    store.reload()
    assert len(store.long_term()) == 1
    assert store.long_term()[0].content == text


def test_high_similarity_candidate_merges_instead_of_duplicating(store):
    """Near-identical content is deduplicated by the consolidator's similarity."""
    base = "the authentication service issues jwt tokens per request"
    variant = "the authentication service issues jwt tokens per request now"

    kept = store.intake(_candidate(base))
    merged = store.intake(_candidate(variant))

    assert merged.id == kept.id
    # Still one logical record -- held in the buffer until it is confirmed or
    # independently re-observed.  Write-time dedupe counts the sighting but
    # never rewrites the incumbent statement: semantic folding belongs to
    # Firmiana's memory_merge / memory_update, not to token-overlap math.
    assert len(store.buffer()) == 1
    assert store.buffer()[0].content == base
    assert store.buffer()[0].decay.observations == 2
    assert store.long_term() == []


# ----------------------------------------------------------------------
# 3. One-off, low-value candidate is evicted
# ----------------------------------------------------------------------


def test_one_off_candidates_are_evicted_by_capacity(tmp_path, monkeypatch):
    """Unreferenced candidates overflow the buffer capacity and are dropped."""
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    store = MemoryLayerStore(root=tmp_path / "memory", buffer_capacity=2)

    for marker in ("alpha", "beta", "gamma"):
        store.intake(_candidate(
            f"transient observation {marker} marker", significance=0.55,
        ))
    assert len(store.buffer()) == 3

    summary = store.consolidate()

    assert summary["promoted"] == []
    assert summary["long_term"] == 0
    # Memory is never deleted: overflow fades the least important candidate.
    assert len(summary["faded"]) == 1
    assert summary["buffer"] == 2
    assert len(store.buffer()) == 3
    assert len([e for e in store.buffer() if not e.decay.archived]) == 2
    assert store.long_term() == []

    store.reload()
    assert store.long_term() == []
    assert len([e for e in store.buffer() if not e.decay.archived]) == 2


def test_one_off_candidate_expires_by_ttl(tmp_path, monkeypatch):
    """A candidate older than the buffer TTL is evicted on consolidation."""
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    store = MemoryLayerStore(root=tmp_path / "memory", buffer_ttl=0.0)

    store.intake(_candidate("a transient observation that never repeats"))
    summary = store.consolidate(now=time.time() + 10.0)

    assert summary["promoted"] == []
    assert len(summary["faded"]) == 1
    assert [e for e in store.buffer() if not e.decay.archived] == []
    assert store.long_term() == []


# ----------------------------------------------------------------------
# 4. Re-referenced candidate is promoted
# ----------------------------------------------------------------------


def test_retrieval_never_promotes_and_never_builds_belief(store):
    """Being recalled is relevance only: no promotion, no confidence move."""
    entry = store.intake(_candidate("the cache layer uses redis"))
    before_confidence = entry.confidence

    accessed = store.record_access(entry.id)  # default kind="retrieve"

    assert accessed is not None
    assert accessed.decay.retrieval_hits == 1
    assert accessed.decay.access_count == 0
    assert accessed.decay.confirmations == 0
    assert accessed.confidence == before_confidence
    # Still short-term: retrieval is not evidence, so it cannot promote.
    assert [e.id for e in store.buffer()] == [entry.id]
    assert store.long_term() == []
    # ``get`` is the long-term accessor, so the buffered record is read back
    # through the buffer -- which is exactly where it still lives.
    assert store.buffer()[0] is accessed


def test_confirmed_outcomes_promote_buffered_candidate(store):
    """Two confirming outcomes -- real evidence -- promote the candidate."""
    entry = store.intake(_candidate("the cache layer uses redis"))
    before_confidence = entry.confidence

    first = store.record_access(entry.id, kind="confirm")
    assert first is not None
    assert first.decay.confirmations == 1
    assert first.decay.access_count == 1
    assert first.confidence > before_confidence
    assert [e.id for e in store.buffer()] == [entry.id]

    second = store.record_access(entry.id, kind="confirm")
    assert second is not None
    assert second.decay.confirmations == 2
    assert second.decay.access_count == 2
    assert store.buffer() == []
    assert [e.id for e in store.long_term()] == [entry.id]
    assert store.get(entry.id) is second
    # The belief move is auditable, not silent.
    history = store.get(entry.id).metadata["confidence_history"]
    assert [record["reason"] for record in history] == ["confirmed", "confirmed"]


def test_one_contradiction_outweighs_confirmations(store):
    """A correction demotes harder than confirmations can lift."""
    entry = store.store(MemoryEntry(
        content="this project uses npm for everything",
        type=MemoryType.FACT.value,
        importance=0.8,
        confidence=0.8,
        source="test",
    ))

    store.record_access(entry.id, kind="confirm")
    lifted = store.get(entry.id).confidence
    store.record_access(entry.id, kind="contradict")
    dropped = store.get(entry.id).confidence

    assert dropped < 0.8 < lifted
    # One contradiction removes more than one confirmation adds.
    assert (lifted - 0.8) < (0.8 - dropped)
    assert store.get(entry.id).decay.contradictions == 1


def test_repeated_contradiction_retires_a_belief(store):
    """Two contradictions below the confidence floor archive the node."""
    entry = store.store(MemoryEntry(
        content="the build runs on python 3.11",
        type=MemoryType.FACT.value,
        importance=0.4,
        confidence=0.5,
        source="test",
    ))

    store.record_access(entry.id, kind="contradict")
    store.record_access(entry.id, kind="contradict")

    retired = store.get(entry.id)
    assert retired.decay.archived is True
    assert retired.metadata["archived_reason"] == "contradicted"
    assert entry.id not in {e.id for e in store.visible_entries()}
    # Auditable, never physically deleted.
    assert entry.id in {e.id for e in store.visible_entries(include_archived=True)}


def test_unknown_access_kind_is_rejected(store):
    """Only the three evidence signals exist; anything else is a bug."""
    entry = store.intake(_candidate("the queue drains every minute"))
    with pytest.raises(ValueError):
        store.record_access(entry.id, kind="touch")


def test_link_reference_does_not_promote_buffered_candidate(store):
    """A typed edge records relatedness, never belief."""
    source = store.store(MemoryEntry(
        content="project goal: keep deployments reproducible",
        type=MemoryType.EPISODE.value,
        importance=0.9,
    ))
    target = store.intake(_candidate("the release checklist has seven steps"))

    linked = store.link(source.id, target.id, LinkRelation.CO_OCCURS)

    assert linked is source
    assert source.links[0].target_id == target.id
    assert source.links[0].relation == "co_occurs"
    # The target is still a buffered candidate: an edge is not an outcome.
    assert [e.id for e in store.buffer()] == [target.id]
    assert [e.id for e in store.long_term()] == [source.id]
    assert store.buffer()[0].decay.confirmations == 0
    assert store.buffer()[0].decay.access_count == 0


# ----------------------------------------------------------------------
# 5. attach(bus): auto intake, idempotent, failure-isolated
# ----------------------------------------------------------------------


def test_attach_intakes_candidates_and_is_idempotent(store):
    """One subscription per bus: a candidate is intaken exactly once."""
    bus = EventSourcedBus("mem-layers-attach")
    store.attach(bus)
    store.attach(bus)  # a second attach must be a no-op

    candidate = _candidate("our project always uses port 8080", refs=["msg-7"])
    bus.publish(
        "memory_candidate",
        session_id="sess-1",
        payload=candidate.to_dict(),
        refs=candidate.source_refs,
    )

    assert len(store.buffer()) == 1

    bus.publish(
        "memory_candidate",
        session_id="sess-1",
        payload=candidate.to_dict(),
        refs=candidate.source_refs,
    )

    # A duplicated subscription would double the sightings (4); one gives 2.
    assert len(store.buffer()) == 1
    assert store.buffer()[0].decay.observations == 2
    # Two sightings from the same session are recurrence, not evidence.
    assert store.buffer()[0].decay.confirmations == 0
    assert store.long_term() == []


def test_attach_promotes_once_two_sessions_agree(store):
    """Independent sessions observing the same statement promote it."""
    bus = EventSourcedBus("mem-layers-attach-2")
    store.attach(bus)

    for session in ("sess-1", "sess-2"):
        candidate = _candidate("our project always uses port 8080", session_id=session)
        bus.publish(
            "memory_candidate",
            session_id=session,
            payload=candidate.to_dict(),
            refs=candidate.source_refs,
        )

    long_term = store.long_term()
    assert len(long_term) == 1
    assert store.buffer() == []
    assert long_term[0].decay.confirmations == 0
    assert long_term[0].decay.observations == 2


def test_attach_survives_malformed_and_empty_events(store):
    """A malformed payload never raises into the backbone and never writes."""
    bus = EventSourcedBus("mem-layers-bad-payload")
    store.attach(bus)

    bus.publish("memory_candidate", session_id="s", payload={"not_a_candidate": True})
    bus.publish("memory_candidate", session_id="s", payload={})
    bus.publish("memory_candidate", session_id="s", payload={"content": "   "})

    assert store.buffer() == []
    assert store.long_term() == []
    assert bus.count == 3


def test_rewriting_a_statement_resets_earned_belief(store):
    """Replacing the text must not transfer belief to the new wording.

    Confidence, confirmations and retrieval history describe the statement
    that earned them.  A rewrite creates a new claim, so it restarts at the
    provisional baseline and has to be re-confirmed by outcomes.
    """
    entry = store.store(
        MemoryEntry(
            content="deploy with make", type="fact", importance=0.5, source="t",
        )
    )
    store.record_access(entry.id, kind="confirm")
    store.record_access(entry.id, kind="confirm")
    store.record_access(entry.id, kind="retrieve")

    earned = store.get(entry.id)
    assert earned is not None
    assert earned.decay.confirmations == 2
    assert earned.decay.retrieval_hits == 1
    assert earned.confidence > 0.5

    updated = store.update_entry(entry.id, content="deploy with just")
    assert updated is not None
    assert updated.content == "deploy with just"
    assert updated.decay.confirmations == 0
    assert updated.decay.retrieval_hits == 0
    assert updated.decay.observations == 1
    assert updated.confidence == pytest.approx(0.5)
    # The previous wording stays auditable and the reset is in the history.
    assert updated.metadata["previous_content_hash"]
    assert updated.metadata["confidence_history"][-1]["reason"] == "content_rewritten"

    # A no-op edit (same text) must not reset anything.
    store.record_access(entry.id, kind="confirm")
    same = store.update_entry(entry.id, content="deploy with just")
    assert same is not None
    assert same.decay.confirmations == 1


# ----------------------------------------------------------------------
# 6. Encrypted at rest + reload consistency
# ----------------------------------------------------------------------


def test_layers_are_encrypted_at_rest_and_survive_reload(store):
    """Every layer file is ciphertext on disk and reloads to the same content."""
    if not _file_backed_store():
        pytest.skip("the active store is memory-backed; at-rest encryption is a FileStore property")
    text = "the staging database is reset every night"
    store.intake(_candidate(text))
    # A second, independent session promotes it -> long-term file written.
    store.intake(_candidate(text, session_id="sess-2"))

    working = WorkingMemory()
    working.set_goal("verify encryption at rest")
    store.save_working(working)

    store.intake(_candidate("an unrelated buffered observation"))
    assert store.buffer()  # the buffer file is written too

    long_term_raw = (store.layers_dir / "fact.jsonl").read_text(encoding="utf-8")
    long_term_lines = [line for line in long_term_raw.splitlines() if line.strip()]
    assert long_term_lines
    assert all(is_encrypted(line) for line in long_term_lines)
    assert text not in long_term_raw

    working_raw = (store.layers_dir / "working.json").read_text(encoding="utf-8")
    assert is_encrypted(working_raw)
    assert "verify encryption at rest" not in working_raw

    buffer_raw = (store.layers_dir / "_short_term.json").read_text(encoding="utf-8")
    assert is_encrypted(buffer_raw)

    store.reload()

    assert [e.content for e in store.long_term()] == [text]
    assert store.load_working().current_goal == "verify encryption at rest"
    assert [e.content for e in store.buffer()] == ["an unrelated buffered observation"]


# ----------------------------------------------------------------------
# 7. Below-threshold content produces no memory at all
# ----------------------------------------------------------------------


def test_low_significance_content_produces_no_memory(store):
    """A one-off listing never becomes a candidate, so nothing is written."""
    bus = EventSourcedBus("mem-layers-low-sig")
    judge = SignificanceJudge()
    judge.attach(bus)
    store.attach(bus)

    # Direct path: the judge refuses the one-off output outright.
    assert judge.judge(Experience(
        kind="tool_result",
        content=_ONE_OFF_LISTING,
        session_id="sess-1",
        metadata={"tool_name": "file_list", "is_error": False},
    )) is None

    bus.publish(
        "tool_result",
        session_id="sess-1",
        payload={"content": _ONE_OFF_LISTING, "tool_name": "file_list"},
    )

    assert store.buffer() == []
    assert store.long_term() == []

    # Control: a genuine correction does flow through the same pipeline.
    bus.publish(
        "user_message",
        session_id="sess-1",
        payload={"content": _USER_CORRECTION},
    )
    assert len(store.buffer()) == 1
    assert store.long_term() == []
