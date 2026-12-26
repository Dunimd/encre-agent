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

"""Tests for associative recall and the forgetting pipeline.

The engine under test is the real :class:`RecallEngine` running on the real
:class:`MemoryLayerStore`, with the real local :class:`SemanticMemorySearch`,
the real encrypted :mod:`encre.secure_io` persistence, and -- when the compiled
extension is available -- the real native embedding backend.  No mock store,
searcher or embedder is substituted.

The suite locks down spreading activation over the four link relations with
traceable provenance, the hop and activation boundaries and graceful
degradation to pure similarity when no links exist, decay and archival of stale
low-importance memories, the guarantee that archival never physically deletes
a record, the local-by-default embedding fallback that keeps recall usable
offline, and the feedback loop in which a recall hit records an access and
promotes a buffered candidate.
"""

import time

import pytest

import encre.native_api as native_backend
from encre.memdir.judgment import MemoryCandidate
from encre.memdir.layers import (
    LinkRelation,
    MemoryEntry,
    MemoryLayerStore,
    MemoryType,
)
from encre.memdir.recall import EmbeddingBackend, RecallEngine, RecallHit
from encre_agent.secure_io import read_jsonl

# An entry that is never retrieved or referenced, created this far in the past.
_LONG_AGO = time.time() - 400 * 24 * 3600.0


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Layer store rooted in a temp tree, with the data directory isolated."""
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    return MemoryLayerStore(root=tmp_path / "memory")


def _file_backed_store() -> bool:
    """Whether the active store actually writes to disk.

    The harness default keeps documents in an in-memory store; the product's
    ``FileStore`` is what adds encryption at rest.  Tests that assert on-disk
    records therefore only apply when the file store is installed.
    """
    from encre.kernel.services import get_store

    return type(get_store()).__name__ == "FileStore"


def _entry(
    store: MemoryLayerStore,
    content: str,
    *,
    memory_type: str = MemoryType.FACT.value,
    importance: float = 0.7,
    confidence: float = 0.5,
    created_at: float | None = None,
) -> MemoryEntry:
    """Persist a fully-formed long-term memory and return the stored entry.

    ``confidence`` is explicit because spreading activation damps reception by
    the target's belief strength -- a hop through a barely-believed node
    legitimately dies at the activation floor, so tests that exercise hop
    *depth* must state the belief they intend to traverse.
    """
    entry = MemoryEntry(
        content=content,
        type=memory_type,
        importance=importance,
        confidence=confidence,
        source="test",
    )
    if created_at is not None:
        entry.created_at = created_at
        entry.decay.last_access = created_at
        entry.decay.last_confirmed = created_at
    store.store(entry)
    return entry


# ----------------------------------------------------------------------
# 1. Spreading activation over explicit links (traceable)
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "relation",
    [
        LinkRelation.CAUSES,
        LinkRelation.CONTRADICTS,
        LinkRelation.REFINES,
        LinkRelation.SUPERSEDES,
        LinkRelation.SUPPORTS,
        LinkRelation.MENTIONS,
        LinkRelation.CO_OCCURS,
    ],
)
def test_spreading_activation_recalls_linked_memories(store, relation):
    """A seed pulls in the memory it is linked to, with full provenance."""
    seed = _entry(store, "alpha deploy pipeline orchestrator", importance=0.9)
    linked = _entry(store, "zeta unrelated maintenance mechanism", importance=0.8)
    store.link(seed.id, linked.id, relation)

    engine = RecallEngine(store, record_access=False)
    hits = engine.recall("alpha deploy pipeline orchestrator")
    by_id = {hit.entry_id: hit for hit in hits}

    # The seed itself is a pure similarity hit.
    assert seed.id in by_id
    assert by_id[seed.id].is_seed
    assert by_id[seed.id].hops == 0
    assert by_id[seed.id].via_links == []

    # The linked memory arrives through the link, not through similarity.
    assert linked.id in by_id
    spread = by_id[linked.id]
    assert not spread.is_seed
    assert spread.hops == 1
    assert spread.origin_id == seed.id
    assert spread.via_links[0]["relation"] == relation.value
    assert spread.via_links[0]["source_id"] == seed.id
    assert spread.via_links[0]["target_id"] == linked.id
    assert spread.score > 0.0


def test_spread_hit_is_traceable_through_multiple_hops(store):
    """A two-hop hit carries the complete link path back to its seed."""
    seed = _entry(store, "alpha deploy pipeline orchestrator", importance=0.9)
    middle = _entry(store, "beta caching subsystem internal", importance=0.8, confidence=0.9)
    far = _entry(store, "gamma telemetry collector endpoint", importance=0.8, confidence=0.9)
    store.link(seed.id, middle.id, LinkRelation.CAUSES)
    store.link(middle.id, far.id, LinkRelation.SUPPORTS)

    engine = RecallEngine(store, record_access=False, max_hops=3)
    hits = engine.recall("alpha deploy pipeline orchestrator")
    far_hit = next(hit for hit in hits if hit.entry_id == far.id)

    assert far_hit.hops == 2
    assert far_hit.origin_id == seed.id
    assert [edge["relation"] for edge in far_hit.via_links] == ["causes", "supports"]
    assert far_hit.score < 0.45  # decayed below the one-hop activation level


# ----------------------------------------------------------------------
# 2. Boundaries: max hops, min activation, no links
# ----------------------------------------------------------------------


def test_max_hops_boundary_stops_spreading(store):
    """Nothing beyond ``max_hops`` is recalled."""
    a = _entry(store, "alpha deploy pipeline orchestrator", importance=0.9)
    b = _entry(store, "beta caching subsystem internal", importance=0.8, confidence=0.9)
    c = _entry(store, "gamma telemetry collector endpoint", importance=0.8, confidence=0.9)
    d = _entry(store, "delta retention compaction schedule", importance=0.8, confidence=0.9)
    store.link(a.id, b.id, LinkRelation.CAUSES)
    store.link(b.id, c.id, LinkRelation.CAUSES)
    store.link(c.id, d.id, LinkRelation.CAUSES)

    engine = RecallEngine(store, record_access=False, max_hops=2)
    hops = {hit.entry_id: hit.hops for hit in engine.recall("alpha deploy pipeline orchestrator")}

    assert hops[b.id] == 1
    assert hops[c.id] == 2
    assert d.id not in hops


def test_min_activation_boundary_blocks_weak_links(store):
    """A link too weak to clear the activation floor is never traversed."""
    seed = _entry(store, "alpha deploy pipeline orchestrator", importance=0.9)
    weak = _entry(store, "zeta unrelated maintenance mechanism", importance=0.8)
    store.link(seed.id, weak.id, LinkRelation.MENTIONS, weight=0.05)

    engine = RecallEngine(store, record_access=False, min_activation=0.05)
    hits = engine.recall("alpha deploy pipeline orchestrator")

    assert {hit.entry_id for hit in hits} == {seed.id}


def test_no_links_degrades_to_pure_similarity(store):
    """Without links, recall returns only similarity seeds at hop zero."""
    match = _entry(store, "the deploy pipeline uses blue environment", importance=0.9)
    _entry(store, "an entirely different observation about tea", importance=0.5)

    engine = RecallEngine(store, record_access=False)
    hits = engine.recall("deploy pipeline blue environment")

    assert hits
    assert hits[0].entry_id == match.id
    assert all(hit.is_seed and hit.hops == 0 and hit.via_links == [] for hit in hits)


def test_blank_query_returns_nothing(store):
    """A blank query never recalls anything."""
    _entry(store, "the deploy pipeline uses blue environment")
    assert RecallEngine(store, record_access=False).recall("   ") == []


# ----------------------------------------------------------------------
# 3. Decay: freshness + importance -> archived
# ----------------------------------------------------------------------


def test_decay_archives_stale_low_importance_episode(store):
    """A long-unreferenced, low-importance episode decays and may be archived."""
    fresh = _entry(
        store, "fresh important memory", importance=0.9, memory_type=MemoryType.EPISODE.value
    )
    stale = _entry(
        store,
        "stale low value memory",
        importance=0.2,
        created_at=_LONG_AGO,
        memory_type=MemoryType.EPISODE.value,
    )

    engine = RecallEngine(store, record_access=False)
    # Background decay only refreshes scores; fading is an explicit action.
    summary = store.apply_decay(archive=True)

    assert summary["archived"] == [stale.id]
    assert stale.decay.archived is True
    assert stale.decay.decay_score < 0.05
    assert fresh.decay.archived is False
    assert fresh.decay.decay_score > 0.5
    assert [entry.id for entry in engine.archived()] == [stale.id]


def test_decay_never_auto_archives_durable_types(store):
    """Durable kinds are flagged as fade candidates, never auto-archived by math."""
    fact = _entry(
        store,
        "durable user preference about deploy windows",
        importance=0.2,
        created_at=_LONG_AGO,
    )

    summary = store.apply_decay(archive=True)

    assert summary["archived"] == []
    assert summary["durable_skipped"] == 1
    assert fact.decay.archived is False
    candidate_ids = {item["id"] for item in summary["fade_candidates"]}
    assert fact.id in candidate_ids
    assert all(
        item["durable"] is True
        for item in summary["fade_candidates"]
        if item["id"] == fact.id
    )
    # The typed half-life is reported and is longer than an episode's.
    record = next(item for item in summary["fade_candidates"] if item["id"] == fact.id)
    assert record["half_life_days"] == 180.0


def test_retrieval_does_not_refresh_retention_clock(store):
    """Being surfaced is relevance, not evidence: retrieval never renews freshness."""
    old = _entry(
        store,
        "durable architectural fact worth keeping",
        importance=0.8,
        created_at=_LONG_AGO,
    )
    now = time.time()
    expected = store._decay_score(old, now)

    store.record_access(old.id, kind="retrieve", now=now)

    assert old.decay.retrieval_hits == 1
    assert old.decay.last_confirmed == _LONG_AGO
    assert old.decay.decay_score == pytest.approx(expected)
    assert old.decay.decay_score < 0.25  # aged, never refreshed by retrieval


def test_confirmation_refreshes_retention_clock(store):
    """A user confirmation renews retention and raises the score."""
    old = _entry(
        store,
        "durable architectural fact worth keeping",
        importance=0.8,
        created_at=_LONG_AGO,
    )
    stale_score = store._decay_score(old, time.time())
    now = time.time()

    store.record_access(old.id, kind="confirm", now=now)

    assert old.decay.last_confirmed == now
    assert old.decay.decay_score > stale_score
    assert old.decay.decay_score == store._decay_score(old, now)


def test_recently_confirmed_memory_survives_decay(store):
    """Recording a confirming outcome refreshes retention so the memory stays active."""
    stale = _entry(
        store,
        "stale but recently used memory",
        importance=0.2,
        created_at=_LONG_AGO,
        memory_type=MemoryType.EPISODE.value,
    )
    store.record_access(stale.id, kind="confirm")

    store.apply_decay(archive=True)

    assert stale.decay.archived is False
    assert store.archived() == []


# ----------------------------------------------------------------------
# 4. Archived memories: invisible by default, auditable, never deleted
# ----------------------------------------------------------------------


def test_archived_memory_invisible_but_auditable_and_persisted(store):
    """Archiving hides a memory from recall without deleting any record."""
    if not _file_backed_store():
        pytest.skip("the active store is memory-backed; on-disk audit needs a FileStore")
    stale = _entry(
        store,
        "obsolete deployment convention",
        importance=0.1,
        created_at=_LONG_AGO,
        memory_type=MemoryType.EPISODE.value,
    )
    layer_file = store.layers_dir / f"{MemoryType.EPISODE.value}.jsonl"
    records_before = len(read_jsonl(layer_file))
    assert records_before >= 1

    summary = store.apply_decay(archive=True)
    assert stale.id in summary["archived"]

    engine = RecallEngine(store, record_access=False)

    # Default recall: an archived memory is invisible.
    assert engine.recall("obsolete deployment convention") == []

    # Audit surface: the memory is still readable, and include_archived
    # brings it back into recall explicitly.
    assert [entry.id for entry in engine.archived()] == [stale.id]
    revived = engine.recall(
        "obsolete deployment convention", include_archived=True,
    )
    assert stale.id in {hit.entry_id for hit in revived}

    # No physical deletion: the JSONL only ever grows and the record stays.
    records_after = read_jsonl(layer_file)
    assert len(records_after) >= records_before
    assert any(record.get("id") == stale.id for record in records_after)

    # Archival also survives a reload, so it is persisted and not in-memory only.
    store.reload()
    assert [entry.id for entry in store.archived()] == [stale.id]


# ----------------------------------------------------------------------
# 5. Local default; native optional; silent fallback
# ----------------------------------------------------------------------


def test_local_is_default_and_offline_usable(store):
    """With no embedding configuration at all, recall runs on the local backend."""
    _entry(store, "the deploy pipeline uses blue environment", importance=0.9)

    engine = RecallEngine(store, record_access=False)
    assert engine.backend == EmbeddingBackend.LOCAL.value

    hits = engine.recall("deploy pipeline blue environment")
    assert hits
    assert all(hit.backend == EmbeddingBackend.LOCAL.value for hit in hits)


def test_native_unavailable_falls_back_to_local(store, monkeypatch):
    """When native is missing, an explicit native request degrades silently."""
    _entry(store, "the deploy pipeline uses blue environment", importance=0.9)
    monkeypatch.setattr(native_backend, "_HAS_NATIVE", False)

    engine = RecallEngine(
        store,
        backend=EmbeddingBackend.NATIVE.value,
        embedding_fn=lambda _text: [1.0, 0.0],
        embedding_index={"anything": [1.0, 0.0]},
        record_access=False,
    )

    assert engine.backend == EmbeddingBackend.LOCAL.value
    assert engine.recall("deploy pipeline blue environment")


def test_native_without_embeddings_falls_back_to_local(store):
    """Native is enabled only when an embedder and an index are supplied."""
    _entry(store, "the deploy pipeline uses blue environment", importance=0.9)

    engine = RecallEngine(store, backend="auto", record_access=False)

    assert engine.backend == EmbeddingBackend.LOCAL.value
    assert engine.recall("deploy pipeline blue environment")


def test_explicit_native_backend_scores_with_native(store):
    """With embeddings configured, native cosine similarity drives the seeds."""
    if not native_backend._HAS_NATIVE:
        pytest.skip("native extension is not built")

    target = _entry(store, "target memory about caching", importance=0.9)
    other = _entry(store, "unrelated memory about tea", importance=0.9)

    def embed(text: str) -> list[float]:
        """Deterministic embedder: caching text maps to the x axis, else y."""
        return [1.0, 0.0] if "cach" in text else [0.0, 1.0]

    engine = RecallEngine(
        store,
        backend=EmbeddingBackend.NATIVE.value,
        embedding_fn=embed,
        embedding_index={target.id: [1.0, 0.0], other.id: [0.0, 1.0]},
        seed_min_score=0.5,
        record_access=False,
    )

    assert engine.backend == EmbeddingBackend.NATIVE.value
    hits = engine.recall("anything about caching")
    assert hits
    assert hits[0].entry_id == target.id
    assert hits[0].backend == EmbeddingBackend.NATIVE.value


def test_invalid_backend_is_rejected(store):
    """An unknown backend name is a caller error, not a silent fallback."""
    with pytest.raises(ValueError):
        RecallEngine(store, backend="quantum")


# ----------------------------------------------------------------------
# 6. Recall records retrieval; outcomes decide promotion
# ----------------------------------------------------------------------


def test_recall_hit_records_retrieval_and_does_not_promote(store):
    """Recalling a buffered candidate is relevance, never evidence."""
    candidate = MemoryCandidate(
        content="the cache layer uses redis",
        significance=0.7,
        reasons=["repeated_pattern"],
        suggested_type=MemoryType.FACT.value,
        session_id="sess-1",
    )
    buffered = store.intake(candidate)
    assert store.long_term() == []
    assert [entry.id for entry in store.buffer()] == [buffered.id]

    engine = RecallEngine(store)
    hits = engine.recall("the cache layer uses redis")

    assert buffered.id in {hit.entry_id for hit in hits}
    # The hit is still short-term: retrieval cannot promote.
    assert [entry.id for entry in store.buffer()] == [buffered.id]
    stored = store.buffer()[0]
    assert stored.decay.retrieval_hits >= 1
    assert stored.decay.access_count == 0
    assert stored.decay.confirmations == 0

    # The engine retained what it delivered so the outcome binder can score it.
    drained = engine.drain_recalled()
    assert buffered.id in {entry_id for entry_id, _seed in drained}
    assert engine.drain_recalled() == []


def test_recall_records_retrieval_on_long_term_memory(store):
    """A long-term hit bumps the retrieval counter, not the evidence counter."""
    entry = _entry(store, "the deploy pipeline uses blue environment", importance=0.9)
    assert entry.decay.retrieval_hits == 0

    RecallEngine(store).recall("deploy pipeline blue environment")

    stored = store.get(entry.id)
    assert stored.decay.retrieval_hits == 1
    assert stored.decay.access_count == 0
    assert stored.confidence == entry.confidence


def test_recall_hit_serialises_for_auditing(store):
    """RecallHit exposes a JSON-friendly view for the audit path."""
    seed = _entry(store, "alpha deploy pipeline orchestrator", importance=0.9)
    linked = _entry(store, "zeta unrelated maintenance mechanism", importance=0.8)
    store.link(seed.id, linked.id, LinkRelation.CAUSES)

    hit = next(
        h for h in RecallEngine(store, record_access=False).recall(
            "alpha deploy pipeline orchestrator"
        )
        if h.entry_id == linked.id
    )
    payload = hit.to_dict()

    assert isinstance(hit, RecallHit)
    assert payload["entry_id"] == linked.id
    assert payload["hops"] == 1
    assert payload["is_seed"] is False
    assert payload["origin_id"] == seed.id
    assert payload["via_links"][0]["relation"] == "causes"
    assert payload["detail_text"] == linked.content
    assert payload["source"] == linked.source
    assert payload["source_refs"] == list(linked.source_refs)
    assert payload["detail_ref"] == linked.detail_ref
    assert payload["project"] == linked.project
