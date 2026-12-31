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

__doc__ = """Layered memory: five kinds of memory on one unified entry schema.

Core principle (project-wide, non-negotiable): **context != memory**.

This module is the storage half of that principle.  The significance judge
(:mod:`encre.memdir.judgment`) decides *whether* something is meaningful and
emits a :class:`~encre.memdir.judgment.MemoryCandidate`.  This module decides
*how long* it lives:

* A candidate first lands in the **short-term buffer** -- it is a proposal,
  not yet a memory.
* A candidate that *recurs* (same content / high similarity) or is *re-used*
  (referenced by a link, hit by retrieval) is deduplicated and **promoted to
  long-term memory**.
* A one-off, unreferenced candidate is **faded** when the buffer overflows or
  its time-to-live expires: it is marked archived (hidden from recall) and
  stays on disk.  Memory is never deleted, only faded; nothing is written to
  long-term memory.

The graph node kinds (``working`` / ``fact`` / ``preference`` / ``decision`` /
``lesson`` / ``entity`` / ``episode``) all share one :class:`MemoryEntry`
schema, so retrieval (Task 5) and the skill-promotion bridge (Task 7.4) speak
a single language.  Nodes carry a ``confidence`` (belief strength, moved by
outcome feedback) and a ``superseded_by`` tombstone pointer (contradiction
arbitration never deletes history, it supersedes it); typed edges
(:class:`LinkRelation`: causes / contradicts / refines / supersedes /
supports / mentions / co_occurs) make the store a genuine cross-linked
memory graph rather than a pile of records.

Working memory is **not** re-implemented here: the canonical
:class:`~encre.memdir.semantic.WorkingMemory` scratchpad is the working layer's
view, and :meth:`MemoryLayerStore.save_working` /
:meth:`MemoryLayerStore.load_working` persist it through the shared entry
schema.  There is exactly one working-memory implementation in the tree.

Forgetting (Task 5.3) is owned here too, for exactly the same reason: there is
one :meth:`MemoryLayerStore._decay_score`, used by merging, promotion, access
recording and the decay sweep alike.  :meth:`MemoryLayerStore.apply_decay`
recomputes every long-term entry's freshness and marks stale ones
``archived`` -- invisible to recall, still auditable, and **never physically
deleted** (the JSONL files are append-only revision logs, compacted down to the
live nodes by :meth:`MemoryLayerStore._compact_layer`).

Human-editable ``.md`` memory files are **ingested into this store** rather
than being searched by a second store: :meth:`MemoryLayerStore.ingest_memory_dir`
reads the memory directory through the existing file facade (reusing its
entrypoint-skip rules and its front-matter parser) and turns every memory file
into one :class:`MemoryEntry`, so retrieval goes only through
:class:`~encre.memdir.recall.RecallEngine`.

Everything is written through the storage seam ``encre.storage.io``, so every layer file is
AES-256-GCM ciphertext at rest, and the store is fully offline-capable.
"""


import contextlib
import contextvars
import hashlib
import json
import re
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, ClassVar
from encre.kernel.services import get_store
from encre.logging_config import get_logger
from encre.memdir._memdir_models import (  # noqa: F401
    _LINK_RELATION_LEGACY,
    _MEMORY_TYPE_LEGACY,
    _TERMINAL_COMMITMENT_STATUSES,
    COMMITMENT_DEADLINE_KEY,
    COMMITMENT_MAX_REMINDS_DEFAULT,
    COMMITMENT_MAX_REMINDS_KEY,
    COMMITMENT_REMIND_BEFORE_DEFAULT,
    COMMITMENT_REMIND_BEFORE_KEY,
    COMMITMENT_REMIND_REPEAT_DEFAULT,
    COMMITMENT_REMIND_REPEAT_KEY,
    COMMITMENT_STAGE_KEY,
    COMMITMENT_STATUS_ACTIVE,
    COMMITMENT_STATUS_DONE,
    COMMITMENT_STATUS_EXPIRED,
    COMMITMENT_STATUS_KEY,
    DecayState,
    LinkRelation,
    MemoryEntry,
    MemoryLink,
    MemoryType,
    _as_float,
    _as_int,
    _commitment_fire_time,
    iter_due_commitments,
)
from encre.memdir.judgment import MemoryCandidate
from encre.memdir.semantic import MemoryConsolidator, SemanticMemorySearch, WorkingMemory
from encre.storage.keys import storage_key
from encre.storage.io import (
    append_jsonl,
    read_json,
    read_jsonl,
    read_jsonl_lines,
    read_text,
    write_json,
    write_text,
)

from ._layers_common import (
    ARCHIVE_DECAY_THRESHOLD as ARCHIVE_DECAY_THRESHOLD,
    CONFIDENCE_BUMP as CONFIDENCE_BUMP,
    CONTRADICTION_PENALTY as CONTRADICTION_PENALTY,
    DECAY_HALF_LIFE_SECONDS as DECAY_HALF_LIFE_SECONDS,
    DECAY_HALF_LIVES as DECAY_HALF_LIVES,
    DEFAULT_BUFFER_CAPACITY as DEFAULT_BUFFER_CAPACITY,
    DEFAULT_BUFFER_TTL_SECONDS as DEFAULT_BUFFER_TTL_SECONDS,
    DURABLE_MEMORY_TYPES as DURABLE_MEMORY_TYPES,
    FADE_CANDIDATE_CAP as FADE_CANDIDATE_CAP,
    IMPORTANCE_BUMP as IMPORTANCE_BUMP,
    IMPORTANCE_PENALTY as IMPORTANCE_PENALTY,
    INGESTED_MEMORY_IMPORTANCE as INGESTED_MEMORY_IMPORTANCE,
    INGEST_CONTENT_HASH_KEY as INGEST_CONTENT_HASH_KEY,
    LAYER_COMPACTION_MIN_LINES as LAYER_COMPACTION_MIN_LINES,
    LAYER_COMPACTION_RATIO as LAYER_COMPACTION_RATIO,
    PROMOTION_CONFIRMATION_THRESHOLD as PROMOTION_CONFIRMATION_THRESHOLD,
    PROMOTION_OBSERVATION_SESSIONS as PROMOTION_OBSERVATION_SESSIONS,
    PROVISIONAL_CONFIDENCE as PROVISIONAL_CONFIDENCE,
    RETIRE_CONFIDENCE as RETIRE_CONFIDENCE,
    RETIRE_CONTRADICTIONS as RETIRE_CONTRADICTIONS,
    SESSION_EPISODE_KEY as SESSION_EPISODE_KEY,
    SESSION_EPISODE_SOURCE_PREFIX as SESSION_EPISODE_SOURCE_PREFIX,
    _DAY_SECONDS as _DAY_SECONDS,
    _FRONTMATTER_BLOCK_RE as _FRONTMATTER_BLOCK_RE,
    _MACHINE_ORIGINS as _MACHINE_ORIGINS,
    _PROTECTED_MIN_CONFIDENCE as _PROTECTED_MIN_CONFIDENCE,
    _PROTECTED_MIN_CONFIRMATIONS as _PROTECTED_MIN_CONFIRMATIONS,
    _PROTECTED_ORIGINS as _PROTECTED_ORIGINS,
    _SESSION_MAX_CHARS as _SESSION_MAX_CHARS,
    _SESSION_MAX_CHARS_PER_MESSAGE as _SESSION_MAX_CHARS_PER_MESSAGE,
    _SESSION_MAX_MESSAGES as _SESSION_MAX_MESSAGES,
    _SESSION_SCAN_INTERVAL_S as _SESSION_SCAN_INTERVAL_S,
    _active_project as _active_project,
    logger as logger,
)

from ._layers_part1 import (
    MemorySearchHit as MemorySearchHit,
    _MemoryLayerStore_Part1 as _MemoryLayerStore_Part1,
    _is_machine_entry as _is_machine_entry,
    _is_machine_metadata as _is_machine_metadata,
    decay_half_life_seconds as decay_half_life_seconds,
    project_scope as project_scope,
    retention_reference as retention_reference,
)

from ._layers_part2 import _MemoryLayerStore_Part2 as _MemoryLayerStore_Part2

from ._layers_part3 import _MemoryLayerStore_Part3 as _MemoryLayerStore_Part3

from ._layers_part4 import _MemoryLayerStore_Part4 as _MemoryLayerStore_Part4

from ._layers_part5 import _MemoryLayerStore_Part5 as _MemoryLayerStore_Part5

project_scope.__module__ = 'encre.memdir.layers'
decay_half_life_seconds.__module__ = 'encre.memdir.layers'
retention_reference.__module__ = 'encre.memdir.layers'
_is_machine_metadata.__module__ = 'encre.memdir.layers'
_is_machine_entry.__module__ = 'encre.memdir.layers'
MemorySearchHit.__module__ = 'encre.memdir.layers'

__all__ = [
    "ARCHIVE_DECAY_THRESHOLD",
    "DECAY_HALF_LIFE_SECONDS",
    "DECAY_HALF_LIVES",
    "DURABLE_MEMORY_TYPES",
    "DecayState",
    "LinkRelation",
    "MemoryEntry",
    "MemoryLayerStore",
    "MemoryLink",
    "MemorySearchHit",
    "MemoryType",
    "decay_half_life_seconds",
    "project_scope",
    "retention_reference",
]

class MemoryLayerStore(
    _MemoryLayerStore_Part1,
    _MemoryLayerStore_Part2,
    _MemoryLayerStore_Part3,
    _MemoryLayerStore_Part4,
    _MemoryLayerStore_Part5,
):
    """Typed graph memory store with a short-term buffer and consolidation.

    Candidates enter through :meth:`intake` (short-term buffer).  They become
    long-term graph nodes only when repeated or referenced (:meth:`link` /
    :meth:`record_access`), or during a :meth:`consolidate` sweep; otherwise
    they are evicted.  All persistence goes through the storage seam ``encre.storage.io``.

    Args:
        root: Logical data namespace; defaults to ``memory``.  Layer files
            live under ``<root>/layers/`` in the active host store.
        consolidator: Optional :class:`MemoryConsolidator`; one bound to the
            layers directory is created when omitted.
        buffer_capacity: Maximum short-term buffer size.
        buffer_ttl: Short-term buffer time-to-live in seconds.
    """

    LONG_TERM_TYPES = (
        MemoryType.FACT,
        MemoryType.PREFERENCE,
        MemoryType.DECISION,
        MemoryType.LESSON,
        MemoryType.ENTITY,
        MemoryType.EPISODE,
        MemoryType.COMMITMENT,
    )

    LEGACY_TYPE_FILES: ClassVar[dict[str, MemoryType]] = {
        "episodic": MemoryType.EPISODE,
        "semantic": MemoryType.FACT,
        "procedural": MemoryType.LESSON,
        "autobiographical": MemoryType.EPISODE,
    }

    @staticmethod
    def _reset_earned_belief(entry: MemoryEntry, *, reason: str) -> None:
        """Return a rewritten node to provisional status.

        Belief belongs to the statement that earned it.  When the statement is
        replaced, the confidence, confirmations and retrieval history describe
        a claim that no longer exists; carrying them over would let a rewrite
        inherit the authority of the text it replaced, which is exactly how a
        memory graph rots while still looking healthy.  The node keeps its
        identity (id, links, importance, source) and starts a fresh evidence
        slate that outcomes must earn again.
        """
        before = float(entry.confidence)
        decay = entry.decay
        decay.confirmations = 0
        decay.user_confirmations = 0
        decay.autonomy_confirmations = 0
        decay.contradictions = 0
        decay.retrieval_hits = 0
        decay.access_count = 0
        # The new sentence has been seen exactly once -- by the caller that
        # wrote it -- so it cannot count as an independent second observation.
        decay.observations = 1
        entry.confidence = min(before, PROVISIONAL_CONFIDENCE)
        MemoryLayerStore._note_belief_history(
            entry,
            entry.confidence - before,
            reason,
        )


_REEXPORTED_IMPORTS = (
    Any,
    ClassVar,
    Enum,
    Iterator,
    MemoryCandidate,
    MemoryConsolidator,
    Path,
    SemanticMemorySearch,
    WorkingMemory,
    append_jsonl,
    contextlib,
    contextvars,
    dataclass,
    get_logger,
    get_store,
    hashlib,
    json,
    re,
    read_json,
    read_jsonl,
    read_jsonl_lines,
    read_text,
    storage_key,
    threading,
    time,
    write_json,
    write_text,
)
