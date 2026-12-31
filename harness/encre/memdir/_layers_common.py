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

import contextvars
import re
from encre.logging_config import get_logger
from encre.memdir._memdir_models import MemoryType
logger = get_logger('encre.memdir.layers')


#: Workspace scope of the run currently executing in this context.  The store
#: is process-wide, so a mutable store-level project would let the newest
#: binding hijack recall for every concurrent session; a context variable
#: keeps scope per task while the store value stays the durable default.
_active_project: contextvars.ContextVar[str] = contextvars.ContextVar(
    "encre_memory_project",
    default="",
)


#: Default short-term buffer capacity (entries).
DEFAULT_BUFFER_CAPACITY = 64


#: Default short-term buffer time-to-live in seconds (entries not repeated or
#: referenced within this window are evicted).
DEFAULT_BUFFER_TTL_SECONDS = 3600.0


#: Fallback half-life (30 days) for a memory type that has no dedicated entry
#: in :data:`DECAY_HALF_LIVES`.
DECAY_HALF_LIFE_SECONDS = 30 * 24 * 3600.0


#: Per-type retention half-lives (seconds).  One half-life fits nothing: a
#: preference or a person note stays true for a year, a decision or lesson for
#: half a year, a fact for half a year, a commitment for a quarter, and a
#: lived episode for two weeks.  The table is the single source of the math;
#: :func:`decay_half_life_seconds` is the only lookup.
DECAY_HALF_LIVES: dict[str, float] = {
    MemoryType.PREFERENCE.value: 365 * 24 * 3600.0,
    MemoryType.ENTITY.value: 365 * 24 * 3600.0,
    MemoryType.FACT.value: 180 * 24 * 3600.0,
    MemoryType.DECISION.value: 180 * 24 * 3600.0,
    MemoryType.LESSON.value: 180 * 24 * 3600.0,
    MemoryType.COMMITMENT.value: 90 * 24 * 3600.0,
    MemoryType.EPISODE.value: 14 * 24 * 3600.0,
}


#: Durable node kinds that decay may *flag* for review but never auto-archive:
#: retiring a durable belief is a semantic judgement reserved for the host
#: (``memory_fade``).  Episodes are the only kind an explicit archival sweep
#: may still retire.
DURABLE_MEMORY_TYPES = frozenset(
    {
        MemoryType.FACT.value,
        MemoryType.PREFERENCE.value,
        MemoryType.DECISION.value,
        MemoryType.LESSON.value,
        MemoryType.ENTITY.value,
        MemoryType.COMMITMENT.value,
    }
)


#: Maximum fade candidates returned in one measurement batch.
FADE_CANDIDATE_CAP = 20


#: Seconds in one day (readability for the tables above and reports below).
_DAY_SECONDS = 24 * 3600.0


#: Confidence added by one *confirming* outcome (a turn that used the memory
#: and was not corrected).  Confirmation is thin evidence, so the bump is small;
#: only repeat confirmation across sessions can promote a belief.
CONFIDENCE_BUMP = 0.03


#: memory).  Deliberately asymmetric: one contradiction outweighs four
#: confirmations, because silence is weak evidence and a correction is strong.
CONTRADICTION_PENALTY = 0.15


IMPORTANCE_BUMP = 0.05


IMPORTANCE_PENALTY = 0.1


#: Confidence a rewritten statement starts from.  Replacement text is a new
#: claim: it may not inherit the belief the old wording earned.
PROVISIONAL_CONFIDENCE = 0.5


#: Confirmed uses at which a buffered entry is consolidated into long-term
#: memory.  Retrieval alone never promotes: being *recalled* is relevance, not
#: evidence, and treating the two as one is what let noise become belief.
PROMOTION_CONFIRMATION_THRESHOLD = 2


#: Contradictions after which an unpromoted belief is retired outright.
RETIRE_CONTRADICTIONS = 2


RETIRE_CONFIDENCE = 0.4


#: Distinct sessions that must have observed a candidate before a repeated
#: sighting alone may promote it.  Repeat observation is evidence of stability,
#: so it may promote -- but only when the repeats are genuinely independent.
PROMOTION_OBSERVATION_SESSIONS = 2


#: Decay score below which a long-term memory is archived (forgetting).
#: Archiving is *invisible but auditable*: the entry disappears from recall but
#: its records stay on disk and remain reachable through the audit surface.
ARCHIVE_DECAY_THRESHOLD = 0.05


#: A layer file is a revision log: every merge or update appends one full copy
#: of the entry, which is what makes a write crash-safe.  Unbounded it becomes
#: write amplification -- a live ledger measured 38 revisions per entity and
#: 166 MB of ciphertext for ~13 KB of live content.  A layer is compacted back
#: to one line per live node once its line count passes this multiple of the
#: live node count.
LAYER_COMPACTION_RATIO = 2


LAYER_COMPACTION_MIN_LINES = 64


#: Importance given to an ingested human-curated ``.md`` memory file.  Such a
#: file was deliberately written and kept by the user, so it ranks slightly
#: above the ``0.5`` a judged candidate gets by default.  Human-authored nodes
#: are also *protected* (see :meth:`MemoryLayerStore.is_protected`): the
#: machine may read them, but it may not rewrite or fade them.
INGESTED_MEMORY_IMPORTANCE = 0.6


#: Provenance origins whose nodes are never a legal machine write target.
_PROTECTED_ORIGINS = frozenset({"directive"})


_MACHINE_ORIGINS = frozenset(
    {
        "autonomy",
        "insight_distill",
        "insight_curate",
        "deep_learning",
        "environment",
        "viola",
        "study_user",
        "memory_groom",
    }
)


#: A committed node this confident and this heavily *confirmed* is protected
#: from forgetting too: it earned its place through evidence.  The bar is high
#: (eight confirmed uses, never contradicted) so protection cannot be farmed by
#: recalling a node repeatedly.
_PROTECTED_MIN_CONFIDENCE = 0.9


_PROTECTED_MIN_CONFIRMATIONS = 8


#: Metadata key holding the sha256 of an ingested file's stored content.  It is
#: the idempotency signal of :meth:`MemoryLayerStore.ingest_memory_dir`.
INGEST_CONTENT_HASH_KEY = "content_hash"


#: A front-matter block delimited by ``---`` lines -- the same shape the memory
#: file facade parses.  Used here only to *strip* the block from the body; the
#: parsing itself stays in the facade (one parser, never two).
_FRONTMATTER_BLOCK_RE = re.compile(r"^---\s*\n.*?\n---\s*\n?", re.DOTALL)


#: Provenance prefix of a node that mirrors one past session transcript.
SESSION_EPISODE_SOURCE_PREFIX = "session:"


#: Metadata key marking a session-transcript node (see :meth:`ingest_sessions`).
SESSION_EPISODE_KEY = "session_episode"


#: Re-scanning every session directory on each turn would turn recall into a
#: per-turn disk walk.  Session ingestion is signature-checked and rate-limited;
#: a short window of staleness costs nothing for history recall.
_SESSION_SCAN_INTERVAL_S = 30.0


#: Bounds on one session document (keeps the graph and the index small).
_SESSION_MAX_MESSAGES = 60


_SESSION_MAX_CHARS_PER_MESSAGE = 1200


_SESSION_MAX_CHARS = 20_000
