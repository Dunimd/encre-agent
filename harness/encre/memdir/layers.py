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

"""Layered memory: five kinds of memory on one unified entry schema.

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

Everything is written through :mod:`encre.secure_io`, so every layer file is
AES-256-GCM ciphertext at rest, and the store is fully offline-capable.
"""

from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import os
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
from encre.paths import get_data_dir
from encre.storage.io import (
    append_jsonl,
    read_json,
    read_jsonl,
    read_jsonl_lines,
    read_text,
    write_json,
    write_text,
)

logger = get_logger(__name__)

#: Workspace scope of the run currently executing in this context.  The store
#: is process-wide, so a mutable store-level project would let the newest
#: binding hijack recall for every concurrent session; a context variable
#: keeps scope per task while the store value stays the durable default.
_active_project: contextvars.ContextVar[str] = contextvars.ContextVar(
    "encre_memory_project",
    default="",
)


@contextlib.contextmanager
def project_scope(project: str) -> Iterator[None]:
    """Scope memory recall and intake to ``project`` for the current task."""
    token = _active_project.set(str(project or ""))
    try:
        yield
    finally:
        _active_project.reset(token)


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
#: retiring a durable belief is a semantic judgement reserved for Firmiana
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


def decay_half_life_seconds(entry_or_type: Any) -> float:
    """Return the retention half-life in seconds for an entry or a type."""
    raw = getattr(entry_or_type, "type", entry_or_type)
    key = raw.value if isinstance(raw, Enum) else str(raw or "")
    return DECAY_HALF_LIVES.get(key.strip().lower(), DECAY_HALF_LIFE_SECONDS)


def retention_reference(entry: MemoryEntry) -> float:
    """The wall-clock anchor retention age is measured from.

    Reinforcement time (``last_confirmed``) is the anchor: creation, promotion,
    explicit rewrite and user confirmation all set it.  Bare retrieval never
    does, so being surfaced cannot keep a memory fresh.  Legacy records with no
    ``last_confirmed`` fall back to ``last_access`` / ``created_at``.
    """
    confirmed = float(getattr(entry.decay, "last_confirmed", 0.0) or 0.0)
    if confirmed > 0.0:
        return confirmed
    return float(entry.decay.last_access or entry.created_at or 0.0)

#: Confidence added by one *confirming* outcome (a turn that used the memory
#: and was not corrected).  Confirmation is thin evidence, so the bump is small;
#: only repeat confirmation across sessions can promote a belief.
CONFIDENCE_BUMP = 0.03
#: Confidence removed by one contradiction (a corrected turn that used the
#: memory).  Deliberately asymmetric: one contradiction outweighs four
#: confirmations, because silence is weak evidence and a correction is strong.
CONTRADICTION_PENALTY = 0.15
#: Importance added by one confirming outcome (never by a bare re-observation).
IMPORTANCE_BUMP = 0.05
#: Importance removed by one contradiction.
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
#: Confidence floor under which a contradicted belief is retired.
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
#: Floor for that trigger, so a small layer is not rewritten on every write.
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
        "dream_distill",
        "dream_curate",
        "deep_learning",
        "environment",
        "viola",
        "study_user",
        "memory_groom",
    }
)


def _is_machine_metadata(metadata: dict[str, Any] | None) -> bool:
    data = metadata or {}
    return bool(data.get("machine_generated")) or str(data.get("origin") or "") in _MACHINE_ORIGINS


def _is_machine_entry(entry: Any) -> bool:
    return _is_machine_metadata(getattr(entry, "metadata", None))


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


@dataclass(frozen=True)
class MemorySearchHit:
    """One lexical hit over the memory graph.

    Args:
        entry: The matched graph node.
        score: Normalised relevance in ``[0.0, 1.0]`` from the shared index.
        snippet: Query-hit-centred excerpt of the node content.
    """

    entry: MemoryEntry
    score: float
    snippet: str = ""


class MemoryLayerStore:
    """Typed graph memory store with a short-term buffer and consolidation.

    Candidates enter through :meth:`intake` (short-term buffer).  They become
    long-term graph nodes only when repeated or referenced (:meth:`link` /
    :meth:`record_access`), or during a :meth:`consolidate` sweep; otherwise
    they are evicted.  All persistence goes through :mod:`encre.secure_io`.

    Args:
        root: Data root; defaults to ``get_data_dir("memory")``.  Layer files
            live under ``<root>/layers/``.
        consolidator: Optional :class:`MemoryConsolidator`; one bound to the
            layers directory is created when omitted.
        buffer_capacity: Maximum short-term buffer size.
        buffer_ttl: Short-term buffer time-to-live in seconds.
    """

    #: Durable graph node kinds (``working`` is handled separately as a
    #: snapshot).
    LONG_TERM_TYPES = (
        MemoryType.FACT,
        MemoryType.PREFERENCE,
        MemoryType.DECISION,
        MemoryType.LESSON,
        MemoryType.ENTITY,
        MemoryType.EPISODE,
        MemoryType.COMMITMENT,
    )

    #: Legacy per-kind layer files migrated physically on first load.
    LEGACY_TYPE_FILES: ClassVar[dict[str, MemoryType]] = {
        "episodic": MemoryType.EPISODE,
        "semantic": MemoryType.FACT,
        "procedural": MemoryType.LESSON,
        "autobiographical": MemoryType.EPISODE,
    }

    def __init__(
        self,
        root: str | Path | None = None,
        *,
        consolidator: MemoryConsolidator | None = None,
        buffer_capacity: int = DEFAULT_BUFFER_CAPACITY,
        buffer_ttl: float = DEFAULT_BUFFER_TTL_SECONDS,
        project: str = "",
    ) -> None:
        self._root = Path(root) if root is not None else get_data_dir("memory", ensure=False)
        self._project = str(project or "")
        self._layers_dir = self._root / "layers"
        # Verbatim detail layer (hippocampal-trace analog): the graph nodes
        # carry summaries for lexical math; this directory carries the full
        # statements as human-editable markdown, one file per type.
        self._details_dir = self._root / "details"
        # Create both roots up front.  The storage helpers deliberately no-op
        # when a parent directory is missing, so without this a store rooted at
        # a not-yet-created tree would accept writes, report success, and lose
        # every one of them on reload -- silent data loss is the one failure
        # mode a memory substrate must never have.
        self._layers_dir.mkdir(parents=True, exist_ok=True)
        self._details_dir.mkdir(parents=True, exist_ok=True)
        self._consolidator = consolidator or MemoryConsolidator(str(self._layers_dir))
        self._buffer_capacity = max(1, int(buffer_capacity))
        self._buffer_ttl = float(buffer_ttl)
        self._lock = threading.RLock()
        self._buffer: list[MemoryEntry] = []
        self._long_term: dict[str, list[MemoryEntry]] = {
            memory_type.value: [] for memory_type in self.LONG_TERM_TYPES
        }
        #: Lines currently on disk per layer (revision-log length).  Drives the
        #: compaction trigger; reset on every reload and after each rewrite.
        self._layer_revisions: dict[str, int] = {}
        self._working_entry: MemoryEntry | None = None
        self._attached: set[int] = set()
        #: One lexical index per recall shape (all entries / episodes only / ...).
        #: The value pairs the pool snapshot with the searcher, so any graph
        #: write invalidates only the shapes whose pool actually changed.
        self._search_cache: dict[tuple[Any, ...], tuple[tuple[Any, ...], SemanticMemorySearch]] = {}
        #: Session-transcript ingestion bookkeeping (signature + throttle).
        self._session_signature: dict[str, list[int | None]] | None = None
        self._session_last_scan = 0.0
        self.reload()

    # ------------------------------------------------------------------
    # Paths and introspection
    # ------------------------------------------------------------------

    @property
    def root(self) -> Path:
        """The data root the store persists under."""
        return self._root

    @property
    def layers_dir(self) -> Path:
        """The directory holding the per-layer files."""
        return self._layers_dir

    @property
    def project(self) -> str:
        """Workspace scope stamped onto newly learned memories (may be empty)."""
        return self._project

    def set_project(self, project: str) -> None:
        """Set the durable default workspace scope for this store.

        A run overrides this default through :func:`project_scope`, so
        concurrent sessions in different workspaces never overwrite each
        other's recall scope.  Already-stored nodes keep the scope they were
        learned in.
        """
        self._project = str(project or "")

    def _current_project(self) -> str:
        """Workspace scope of the current run, falling back to the default."""
        return _active_project.get() or self._project

    @property
    def consolidator(self) -> MemoryConsolidator:
        """The consolidator reused for entry-level deduplication."""
        return self._consolidator

    def _type_path(self, memory_type: Any) -> Path:
        """Path of the JSONL file backing one durable layer."""
        return self._layers_dir / f"{self._coerce_type(memory_type).value}.jsonl"

    @property
    def _buffer_path(self) -> Path:
        return self._layers_dir / "_short_term.json"

    @property
    def _working_path(self) -> Path:
        return self._layers_dir / "working.json"

    def _detail_path(self, memory_type: Any) -> Path:
        """Path of the detail markdown file backing one durable layer."""
        return self._details_dir / f"{self._coerce_type(memory_type).value}.md"

    # ------------------------------------------------------------------
    # Verbatim detail layer (markdown, per type, sectioned by entry id)
    # ------------------------------------------------------------------

    @staticmethod
    def _split_sections(document: str) -> dict[str, str]:
        """Split a detail file into ``{anchor: body}`` markdown sections.

        A section starts at a ``## <anchor>`` header and runs to the next
        header.  Content before the first header is ignored, so the files
        stay round-trippable and forward-compatible.
        """
        sections: dict[str, str] = {}
        anchor = ""
        body: list[str] = []
        for line in document.split("\n"):
            if line.startswith("## "):
                if anchor:
                    sections[anchor] = "\n".join(body).strip()
                anchor = line[3:].strip()
                body = []
            elif anchor:
                body.append(line)
        if anchor:
            sections[anchor] = "\n".join(body).strip()
        return sections

    def _sync_detail(self, entry: MemoryEntry) -> None:
        """Persist the entry's verbatim detail text and stamp ``detail_ref``.

        The full statement rides in from the judge via the candidate's
        ``full_content`` metadata when the node summary was truncated;
        otherwise the node content *is* the detail.  The payload is popped
        from the node metadata once materialised, so the graph never stores
        the verbatim text twice.  A re-observation refreshes the section
        body in place -- the append-only ledger keeps the revision history,
        the detail file keeps the current truth.

        Args:
            entry: The entry whose detail should be materialised.  Its
                ``detail_ref`` is stamped on success.
        """
        full = str((entry.metadata or {}).pop("full_content", "") or "")
        if not full.strip():
            full = entry.content
        full = full.strip()
        if not full:
            return
        path = self._detail_path(entry.type)
        document = read_text(path)
        sections = self._split_sections(document)
        sections[entry.id] = full
        rebuilt = "\n\n".join(f"## {anchor}\n\n{body}" for anchor, body in sections.items())
        write_text(path, rebuilt)
        entry.detail_ref = f"details/{path.name}#{entry.id}"

    def load_detail(self, entry: MemoryEntry) -> str:
        """Load the verbatim detail text for ``entry``.

        This is the read half of the two-layer design: the graph decides
        *which* memory is relevant (fast, statistical), this method returns
        *the whole memory* (verbatim, human-readable).

        The return is the longest of the three verbatim sources, so a
        polluted or truncated detail section can never make the caller see
        less than what is stored elsewhere: (1) the entry's detail section,
        (2) the ingested source file for ``md:`` nodes (read through the
        secure-io facade, so encrypted files decrypt transparently), (3) the
        node content itself.  This also repairs legacy nodes whose detail
        section was clobbered by a merge before the monotonic guard existed.

        Args:
            entry: The node whose detail to load.

        Returns:
            The full detail text, or the node content as the fallback.
        """
        anchor = str(entry.id)
        ref = entry.detail_ref or f"details/{entry.memory_type.value}.md"
        file_name = Path(ref.split("#", 1)[0]).name
        document = read_text(self._details_dir / file_name)
        body = ""
        if document:
            body = self._split_sections(document).get(anchor, "") or ""
        source = str(entry.source or "")
        if source.startswith("md:"):
            file_body = self._memory_file_content(str(self._root / source[3:]), None)
            if len(file_body) > len(body):
                body = file_body
        if len(entry.content or "") > len(body):
            body = str(entry.content)
        return body

    def load_details(self, entries: list[MemoryEntry]) -> dict[str, str]:
        """Load verbatim detail for many entries with one read per detail file.

        Applies the same precedence as :meth:`load_detail` (detail section,
        ingested source file, node content) but caches each detail document
        and ingested source file for the whole batch, so a caller processing
        the entire corpus does not re-read the same file once per entry.

        Args:
            entries: Nodes whose verbatim detail to load.

        Returns:
            Mapping of entry id to its full detail text.
        """
        documents: dict[Path, dict[str, str]] = {}
        sources: dict[str, str] = {}
        result: dict[str, str] = {}
        for entry in entries:
            anchor = str(entry.id)
            ref = entry.detail_ref or f"details/{entry.memory_type.value}.md"
            file_name = Path(ref.split("#", 1)[0]).name
            path = self._details_dir / file_name
            sections = documents.get(path)
            if sections is None:
                document = read_text(path)
                sections = self._split_sections(document) if document else {}
                documents[path] = sections
            body = sections.get(anchor, "") or ""
            source = str(entry.source or "")
            if source.startswith("md:"):
                file_body = sources.get(source)
                if file_body is None:
                    file_body = self._memory_file_content(str(self._root / source[3:]), None)
                    sources[source] = file_body
                if len(file_body) > len(body):
                    body = file_body
            if len(entry.content or "") > len(body):
                body = str(entry.content)
            result[anchor] = body
        return result

    @staticmethod
    def _coerce_type(memory_type: Any) -> MemoryType:
        """Coerce a type value (or a legacy name) to the canonical enum."""
        return MemoryType.canonical(memory_type)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def reload(self) -> None:
        """(Re)load every layer from disk, replacing the in-memory state.

        Long-term files are append-only revision logs: when the same id appears
        several times the last record wins, so a merge/promotion never leaves a
        stale duplicate visible.  Legacy per-kind files from before the graph
        taxonomy are migrated physically on first load (:meth:
        `_migrate_legacy_files`), so exactly one set of layer files remains.
        """
        with self._lock:
            self._migrate_legacy_files()
            self._long_term = {memory_type.value: [] for memory_type in self.LONG_TERM_TYPES}
            self._layer_revisions = {}
            for memory_type in self.LONG_TERM_TYPES:
                by_id: dict[str, MemoryEntry] = {}
                order: list[str] = []
                records = read_jsonl(self._type_path(memory_type))
                for record in records:
                    if not isinstance(record, dict):
                        continue
                    try:
                        entry = MemoryEntry.from_dict(record)
                    except Exception:
                        logger.warning("[memdir.layers] skipping malformed entry", exc_info=True)
                        continue
                    if entry.id not in by_id:
                        order.append(entry.id)
                    by_id[entry.id] = entry
                self._long_term[memory_type.value] = [by_id[eid] for eid in order]
                self._layer_revisions[memory_type.value] = len(records)
                if self._layer_needs_compaction(memory_type):
                    self._compact_layer(memory_type)

            self._buffer = self._read_buffer()
            raw_working = read_json(self._working_path, default=None)
            if isinstance(raw_working, dict):
                try:
                    self._working_entry = MemoryEntry.from_dict(raw_working)
                except Exception:
                    self._working_entry = None
            else:
                self._working_entry = None

    def unreadable_layers(self) -> list[str]:
        """Names whose file holds bytes but yielded no readable record.

        Layer files are encrypted at rest, so a missing ciphertext key (or a
        corrupt payload) makes every line fail to parse and the store loads
        empty.  A bare count cannot tell "the user has no memories" from "the
        memories could not be read"; callers surface the difference instead of
        a silent zero.  The short-term buffer reports as ``buffer``.
        """
        broken: list[str] = []
        for memory_type in self.LONG_TERM_TYPES:
            path = self._type_path(memory_type)
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > 0 and self._layer_revisions.get(memory_type.value, 0) == 0:
                broken.append(memory_type.value)
        try:
            buffer_size = self._buffer_path.stat().st_size
        except OSError:
            buffer_size = 0
        if buffer_size > 0 and not self._buffer:
            broken.append("buffer")
        return broken

    def _read_buffer(self) -> list[MemoryEntry]:
        """Read the short-term buffer back from disk (empty when absent)."""
        raw = read_json(self._buffer_path, default=[])
        entries: list[MemoryEntry] = []
        if isinstance(raw, list):
            for record in raw:
                if not isinstance(record, dict):
                    continue
                try:
                    entries.append(MemoryEntry.from_dict(record))
                except Exception:
                    logger.warning("[memdir.layers] skipping malformed buffer entry", exc_info=True)
        return entries

    def _persist_buffer(self) -> None:
        """Rewrite the short-term buffer file (encrypted, atomic overwrite)."""
        if not self._buffer and not self._buffer_path.exists():
            return
        write_json(self._buffer_path, [entry.to_dict() for entry in self._buffer])

    def _persist_entry(self, entry: MemoryEntry) -> None:
        """Append an entry revision to its layer file and compact when bloated.

        The append is the crash-safe write; :meth:`_compact_layer` then
        collapses the revision log once it has grown past
        :data:`LAYER_COMPACTION_RATIO` times the live node count, so an
        update-heavy graph cannot inflate its ledger without bound.
        """
        ledger_type = self._coerce_type(entry.type)
        append_jsonl(self._type_path(ledger_type), entry.to_dict())
        key = ledger_type.value
        self._layer_revisions[key] = self._layer_revisions.get(key, 0) + 1
        if self._layer_needs_compaction(ledger_type):
            self._compact_layer(ledger_type)

    def _layer_needs_compaction(self, memory_type: MemoryType) -> bool:
        """True when a layer's revision log has outgrown its live node count."""
        live = len(self._long_term.get(memory_type.value, ()))
        on_disk = self._layer_revisions.get(memory_type.value, 0)
        return on_disk > max(LAYER_COMPACTION_RATIO * live, LAYER_COMPACTION_MIN_LINES)

    def _compact_layer(self, memory_type: MemoryType) -> bool:
        """Collapse one layer's revision log to a single line per live node.

        Every layer file is an append-only revision log (the last record for an
        id wins on load), which is what makes each write crash-safe; the price
        is one full copy of the entry per update.  This rewrites the file with
        exactly the live entries, encrypted line by line like any other append,
        through a sibling temp file plus an atomic replace -- a crash during
        compaction therefore leaves the original log untouched.

        The in-memory store has no file to compact, so it is skipped.

        Args:
            memory_type: The layer to compact.

        Returns:
            ``True`` when the on-disk file was replaced.
        """
        path = self._type_path(memory_type)
        entries = self._long_term.get(memory_type.value, ())
        if not path.exists():
            return False
        if not entries:
            # An empty in-memory layer next to a non-empty ledger means the load
            # produced nothing (unreadable rows, a partially written file, or a
            # store that has not loaded yet).  Rewriting the file here would
            # replace every persisted revision with an empty file -- the exact
            # way a populated graph turns into an empty one after a restart.
            # Keep the ledger until a successful load provides live entries.
            logger.warning(
                "[memdir.layers] skip compaction of %s: no live nodes loaded",
                path.name,
            )
            return False
        temp = path.with_name(path.name + ".compacting")
        try:
            get_store().delete(str(temp))
            for entry in entries:
                append_jsonl(temp, entry.to_dict())
            os.replace(temp, path)
        except OSError:
            logger.warning(
                "[memdir.layers] layer compaction failed for %s",
                path.name,
                exc_info=True,
            )
            try:
                get_store().delete(str(temp))
            except Exception:
                logger.debug("[memdir.layers] compaction temp cleanup failed", exc_info=True)
            return False
        self._layer_revisions[memory_type.value] = len(entries)
        logger.info(
            "[memdir.layers] compacted %s to %d live node(s)",
            path.name,
            len(entries),
        )
        return True

    def _migrate_legacy_files(self) -> None:
        """Physically migrate legacy per-kind layer files to the graph kinds.

        Reads each legacy file (``episodic`` / ``semantic`` / ``procedural`` /
        ``autobiographical``), appends every record -- re-typed by the schema
        canonicalisation in :class:`MemoryEntry` -- to its canonical layer
        file, then deletes the legacy file.  One-time, idempotent: after the
        first pass no legacy file exists, so every later load is a no-op.
        """
        for legacy_name, target_type in self.LEGACY_TYPE_FILES.items():
            legacy_path = self._layers_dir / f"{legacy_name}.jsonl"
            if not get_store().exists(str(legacy_path)):
                continue
            try:
                records = read_jsonl(legacy_path)
            except Exception:
                logger.warning(
                    "[memdir.layers] failed to read legacy layer file %s",
                    legacy_path.name,
                    exc_info=True,
                )
                continue
            migrated = 0
            for record in records:
                if not isinstance(record, dict):
                    continue
                try:
                    entry = MemoryEntry.from_dict(record)
                except Exception:
                    logger.warning(
                        "[memdir.layers] skipping malformed legacy entry",
                        exc_info=True,
                    )
                    continue
                append_jsonl(self._type_path(target_type), entry.to_dict())
                migrated += 1
            try:
                get_store().delete(str(legacy_path))
            except Exception:
                logger.warning(
                    "[memdir.layers] failed to remove legacy layer file %s",
                    legacy_path.name,
                    exc_info=True,
                )
            if migrated:
                logger.info(
                    "[memdir.layers] migrated %d entries from %s to %s",
                    migrated,
                    legacy_path.name,
                    target_type.value,
                )

    # ------------------------------------------------------------------
    # Intake: candidates -> short-term buffer
    # ------------------------------------------------------------------

    def intake(self, candidate: MemoryCandidate) -> MemoryEntry:
        """Take a judged candidate into short-term memory.

        A candidate never goes straight to long-term memory.  It is buffered,
        and only *merges* into an existing memory when it duplicates one:

        * duplicates a long-term memory -> merged there (deduplicated);
        * duplicates a buffered candidate -> merged and promoted;
        * otherwise -> appended to the short-term buffer.

        Args:
            candidate: A candidate emitted by the significance judge.

        Returns:
            The entry that now holds the candidate (long-term or buffered).
            A blank candidate yields a detached entry that is **not** persisted
            (the judge never emits one; this only hardens the bus path).
        """
        if not str(candidate.content or "").strip():
            logger.debug("[memdir.layers] ignoring blank candidate")
            return MemoryEntry(content="", source="significance_judgment")

        with self._lock:
            now = time.time()
            entry = self._entry_from_candidate(candidate, now)

            existing = self._find_in_long_term(entry)
            if existing is not None:
                self._hand_over_detail(existing, entry)
                self._merge(existing, entry, now)
                self._sync_detail(existing)
                self._persist_entry(existing)
                return existing

            # Buffer matching is type-scoped for the same reason long-term
            # matching is: a repeat sighting of a different judged type is a
            # new candidate for its own layer, not a promotion of another.
            buffered = self._consolidator.find_entry_match(
                entry,
                [
                    b
                    for b in self._buffer
                    if str(b.type) == str(entry.type) and not b.decay.archived
                ],
            )
            if buffered is not None:
                self._hand_over_detail(buffered, entry)
                self._merge(buffered, entry, now)
                self._sync_detail(buffered)
                # A repeat sighting promotes only when it is genuinely
                # independent (another session observed the same statement).
                # Repetition inside one conversation stays buffered: it proves
                # recurrence, not correctness.
                if self._distinct_observations(buffered) >= PROMOTION_OBSERVATION_SESSIONS:
                    self._promote(buffered, now, reason="repeated")
                else:
                    self._persist_buffer()
                return buffered

            self._sync_detail(entry)
            self._buffer.append(entry)
            self._persist_buffer()
            return entry

    def commit(self, candidate: MemoryCandidate) -> MemoryEntry:
        """Write a manually-submitted candidate straight into long-term memory.

        This is the tool path -- the model explicitly saving a memory through
        ``memory_create`` -- not the conversation-intake path.  The similarity
        heuristic exists to deduplicate the constant stream of judged
        observations; an explicit instruction must never be re-judged by it.
        The candidate lands as its own node in the layer its requested type
        names, exactly where the model asked it to go.  Later consolidation
        may still merge it, but only through the curator's reviewable path.

        Args:
            candidate: The candidate built by the memory tool.

        Returns:
            The committed long-term entry.
        """
        if not str(candidate.content or "").strip():
            logger.debug("[memdir.layers] ignoring blank commit")
            return MemoryEntry(content="", source="memory_tool")
        with self._lock:
            now = time.time()
            entry = self._entry_from_candidate(candidate, now)
            self._promote(entry, now, reason="manual")
            return entry

    @staticmethod
    def _hand_over_detail(target: MemoryEntry, incoming: MemoryEntry) -> None:
        """Move an incoming re-observation's full detail onto ``target``.

        Merging keeps the target node (identity, confidence history); only
        the verbatim detail of the newest observation is fresher, so it is
        handed over before the incoming entry is discarded.
        """
        full = str((incoming.metadata or {}).pop("full_content", "") or "")
        if full.strip():
            target.metadata["full_content"] = full

    def _entry_from_candidate(self, candidate: MemoryCandidate, now: float) -> MemoryEntry:
        """Build a buffered :class:`MemoryEntry` from a judged candidate."""
        created_at = _as_float(candidate.created_at, now)
        metadata: dict[str, Any] = {
            "reasons": list(candidate.reasons),
            "session_id": candidate.session_id,
        }
        # The judge ships the verbatim statement alongside the truncated
        # node summary; carry it through so the detail layer receives it.
        full_content = str((candidate.metadata or {}).get("full_content") or "")
        if full_content.strip():
            metadata["full_content"] = full_content
        # Model-assisted tokenization channel: memory_create keywords ride
        # through to entry.metadata, where the curator collects them for
        # refresh_lexicon (which corpus-validates each term).
        raw_keywords = (candidate.metadata or {}).get("model_keywords")
        if isinstance(raw_keywords, list | tuple) and raw_keywords:
            keywords = [str(k).strip() for k in raw_keywords if str(k).strip()]
            if keywords:
                metadata["model_keywords"] = keywords[:8]
        # Origin turn rides through so session rollback can purge this node.
        cand_turn = (candidate.metadata or {}).get("turn")
        if isinstance(cand_turn, int) and not isinstance(cand_turn, bool):
            metadata["turn"] = cand_turn
        # Provenance keys ride through verbatim: machine-initiated (autonomy)
        # runs stamp their origin at the engine's intake door, and the node
        # keeps it so the evolution graph can trace 产生 -> 仲裁 -> 巩固 ->
        # 被引用 back to the originating self-run.
        for prov_key in (
            "origin",
            "origin_run",
            "origin_plan",
            "origin_reason",
            "parent_session_id",
        ):
            prov_val = (candidate.metadata or {}).get(prov_key)
            if isinstance(prov_val, str) and prov_val.strip():
                metadata[prov_key] = prov_val
        if _is_machine_metadata(candidate.metadata):
            metadata["machine_generated"] = True
        # The first sighting is itself an observation, and its session counts.
        # Without this the corpus could never tell "seen twice in one chat"
        # from "seen independently in two", which is the whole promotion rule.
        session = str(getattr(candidate, "session_id", "") or "")
        metadata["observed_sessions"] = (
            [session] if session and not _is_machine_metadata(candidate.metadata) else []
        )
        return MemoryEntry(
            content=str(candidate.content or ""),
            type=MemoryType.from_suggestion(candidate.suggested_type).value,
            created_at=created_at,
            importance=_as_float(candidate.significance, 0.5),
            confidence=(
                PROVISIONAL_CONFIDENCE
                if getattr(candidate, "confidence", None) is None
                else max(0.0, min(PROVISIONAL_CONFIDENCE, float(candidate.confidence)))
            ),
            source="significance_judgment",
            source_refs=list(candidate.source_refs),
            decay=DecayState(
                last_access=created_at, last_confirmed=created_at, observations=1
            ),
            metadata=metadata,
            project=self._current_project(),
        )

    # ------------------------------------------------------------------
    # Consolidation: promote or evict
    # ------------------------------------------------------------------

    def consolidate(
        self,
        *,
        now: float | None = None,
        evict_expired: bool = True,
        enforce_capacity: bool = True,
    ) -> dict[str, Any]:
        """Run one consolidation cycle over the short-term buffer.

        Referenced/repeated entries are promoted to long-term memory; entries
        that expired (time-to-live) or overflowed the buffer capacity are
        faded: marked archived so they leave active recall while their record
        stays in the buffer on disk.  Memory is never deleted, only faded.

        This is the *buffer* half of memory maintenance: it only ever touches
        short-term proposals.  Long-term forgetting (freshness decay +
        archival) is the other half and lives in :meth:`apply_decay`, which
        reuses the same :meth:`_decay_score` -- there is exactly one forgetting
        implementation per storage tier, never two.

        Args:
            now: Optional clock override (tests).
            evict_expired: When ``False`` only promotion runs; unconfirmed
                entries stay in the buffer (model-driven grooming must never
                silently discard candidate memories).
            enforce_capacity: When ``False`` buffer overflow is not dropped.

        Returns:
            A summary dict with ``promoted`` / ``faded`` id lists plus the
            resulting ``buffer`` and ``long_term`` counts.
        """
        moment = time.time() if now is None else float(now)
        with self._lock:
            promoted: list[str] = []
            faded: list[str] = []
            active: list[MemoryEntry] = []

            for entry in list(self._buffer):
                if entry.decay.archived:
                    continue
                if entry.decay.user_confirmations >= PROMOTION_CONFIRMATION_THRESHOLD:
                    self._promote(entry, moment, reason="referenced")
                    promoted.append(entry.id)
                elif evict_expired and (moment - entry.decay.last_access) > self._buffer_ttl:
                    entry.decay.archived = True
                    entry.version += 1
                    entry.metadata["archived_reason"] = "buffer_expired"
                    faded.append(entry.id)
                else:
                    active.append(entry)

            if enforce_capacity and len(active) > self._buffer_capacity:
                # Fade the least important first, oldest as the tie-break.
                active.sort(key=lambda e: (e.importance, e.decay.last_access))
                overflow = len(active) - self._buffer_capacity
                for entry in active[:overflow]:
                    entry.decay.archived = True
                    entry.version += 1
                    entry.metadata["archived_reason"] = "buffer_overflow"
                    faded.append(entry.id)

            if faded or promoted:
                self._persist_buffer()
                self.export_markdown()
            return {
                "promoted": promoted,
                "faded": faded,
                "buffer": len([e for e in self._buffer if not e.decay.archived]),
                "long_term": sum(len(entries) for entries in self._long_term.values()),
            }

    def _merge(self, target: MemoryEntry, incoming: MemoryEntry, now: float) -> None:
        """Fold ``incoming`` into ``target`` (dedupe): count the sighting, keep
        the first timestamp and the incumbent statement.

        Evidence discipline is the whole point of this method.  A re-observation
        proves the statement *recurs*; it does not prove it is *right*, so a
        merge never raises ``confidence`` and never inflates ``importance``
        beyond the stronger of the two observations.  Only an outcome -- a
        confirming or contradicting turn (see :meth:`record_access`) -- may
        move belief.

        A merge is also never a rewrite: the incumbent wording stays untouched
        and the absorbed sighting is recorded in provenance (``merged_from``).
        Semantic rewrites -- folding several statements into one better
        sentence -- are Firmiana's job through ``memory_merge`` /
        ``memory_update``, never an arithmetic side effect of token overlap.
        """
        if self.is_protected(target):
            # Human-authored content and its belief strength belong to the
            # user: a re-observation may refresh usage counters only, never the
            # text, importance or confidence.
            target.decay.observations += 1
            target.decay.last_access = now
            target.decay.last_confirmed = max(target.decay.last_confirmed, now)
            target.decay.decay_score = self._decay_score(target, now)
            target.version += 1
            self._note_observation(target, incoming)
            for ref in incoming.source_refs:
                if ref not in target.source_refs:
                    target.source_refs.append(ref)
            return
        target.importance = min(1.0, max(target.importance, incoming.importance))
        target.decay.observations += 1
        target.decay.last_access = now
        # An independent re-sighting is recurrence evidence: it refreshes the
        # retention anchor (never the confidence -- only outcomes move belief).
        target.decay.last_confirmed = max(target.decay.last_confirmed, now)
        target.decay.decay_score = self._decay_score(target, now)
        target.version += 1
        target.created_at = min(target.created_at, incoming.created_at)
        self._note_observation(target, incoming)
        for ref in incoming.source_refs:
            if ref not in target.source_refs:
                target.source_refs.append(ref)
        target_meta = dict(target.metadata or {})
        # Merge provenance: the absorbed observation's identity rides in the
        # target's metadata, so the evolution surface can show real merge
        # activity ("this belief absorbed N re-observations") instead of a
        # branch-only lineage.  Deduped and capped -- a hot node observed
        # hundreds of times must not bloat every persisted write.
        merged_from = target_meta.get("merged_from")
        absorbed = [str(x) for x in merged_from] if isinstance(merged_from, list) else []
        incoming_id = str(incoming.id or "")
        if incoming_id and incoming_id not in absorbed:
            absorbed.append(incoming_id)
        target_meta["merged_from"] = absorbed[-16:]
        target.metadata = target_meta

    @staticmethod
    def _note_observation(target: MemoryEntry, incoming: MemoryEntry) -> None:
        """Record the session a sighting came from.

        Repeat sightings only count as independent evidence when they come from
        different sessions; counting the same conversation twice would let one
        chat promote its own noise.
        """
        sessions = (target.metadata or {}).get("observed_sessions")
        seen = [str(x) for x in sessions] if isinstance(sessions, list) else []
        session = str((incoming.metadata or {}).get("session_id") or "")
        if session and not _is_machine_entry(incoming) and session not in seen:
            seen.append(session)
        target.metadata["observed_sessions"] = seen[-8:]

    def _distinct_observations(self, entry: MemoryEntry) -> int:
        """Number of independent sessions that have observed ``entry``."""
        sessions = (entry.metadata or {}).get("observed_sessions")
        return len(sessions) if isinstance(sessions, list) else 0

    def _promote(self, entry: MemoryEntry, now: float, *, reason: str) -> None:
        """Move a buffered entry into its long-term layer."""
        self._buffer = [buffered for buffered in self._buffer if buffered.id != entry.id]
        entry.decay.last_access = now
        entry.decay.last_confirmed = max(entry.decay.last_confirmed, now)
        entry.decay.decay_score = self._decay_score(entry, now)
        entry.version += 1
        entry.metadata["promoted_by"] = reason
        entry.metadata["promoted_at"] = now
        try:
            layer = self._coerce_type(entry.type)
        except ValueError:
            layer = MemoryType.EPISODE
            entry.type = layer.value
        self._long_term[layer.value].append(entry)
        self._persist_entry(entry)
        self._persist_buffer()

    def _decay_score(self, entry: MemoryEntry, now: float) -> float:
        """Cached retention score: ``importance * 0.5 ** (age / half_life)``.

        ``age`` is measured from :func:`retention_reference` (last
        reinforcement -- creation, rewrite, promotion, user confirmation), not
        from bare retrieval: being surfaced is relevance, not evidence.
        ``half_life`` is type-aware (:data:`DECAY_HALF_LIVES`): preferences and
        entities keep their freshness for a year, facts/decisions/lessons for
        half a year, commitments for a quarter and episodes for two weeks.
        Importance is a stable property of the node and never decays itself.
        """
        reference = retention_reference(entry)
        age = max(0.0, now - reference)
        freshness = 0.5 ** (age / decay_half_life_seconds(entry))
        return round(float(entry.importance) * freshness, 6)

    # ------------------------------------------------------------------
    # Reference / retrieval signals
    # ------------------------------------------------------------------

    def link(
        self,
        source_id: str,
        target_id: str,
        relation: Any = LinkRelation.MENTIONS.value,
        *,
        weight: float = 1.0,
    ) -> MemoryEntry | None:
        """Add a typed edge ``source -> target``; referencing promotes target.

        Args:
            source_id: Id of the entry the edge starts from (long-term or
                buffered).
            target_id: Id of the referenced entry.
            relation: A :class:`LinkRelation` (or free-form string).
            weight: Edge strength.

        Returns:
            The source entry, or ``None`` when the source does not exist.
        """
        with self._lock:
            source = self._find_by_id(source_id)
            if source is None:
                return None
            relation_value = relation.value if isinstance(relation, Enum) else str(relation)
            if not any(
                edge.target_id == target_id and edge.relation == relation_value
                for edge in source.links
            ):
                source.links.append(
                    MemoryLink(
                        target_id=target_id,
                        relation=relation_value,
                        weight=weight,
                    )
                )
                source.version += 1
                self._persist_source(source)

            # A structural edge is not evidence: linking two memories says they
            # are related, not that either is true, so it never promotes a
            # buffered node and never raises its belief.
            return source

    def unlink(
        self,
        source_id: str,
        target_id: str,
        relation: Any = LinkRelation.MENTIONS.value,
    ) -> bool:
        """Remove one typed edge ``source -> target``.

        Used by the curator's statistical passes when an edge falls below
        the quality threshold that defines the relation (e.g. a ``co_occurs``
        edge whose endpoint contents no longer share a subject).  Structural
        bookkeeping only: content, confidence and lineage are untouched.

        Args:
            source_id: Id of the entry the edge starts from.
            target_id: Id of the entry the edge points to.
            relation: The relation value to remove.

        Returns:
            ``True`` when an edge was found and removed, ``False`` otherwise.
        """
        with self._lock:
            source = self._find_by_id(source_id)
            if source is None:
                return False
            relation_value = relation.value if isinstance(relation, Enum) else str(relation)
            kept = [
                edge
                for edge in source.links
                if not (edge.target_id == target_id and edge.relation == relation_value)
            ]
            if len(kept) == len(source.links):
                return False
            source.links = kept
            source.version += 1
            self._persist_source(source)
            return True

    def record_access(
        self,
        entry_id: str,
        *,
        kind: str = "retrieve",
        source: str = "user",
        now: float | None = None,
    ) -> MemoryEntry | None:
        """Record one signal about an entry: retrieval, confirmation or doubt.

        The three signals are deliberately *not* interchangeable:

        * ``retrieve`` -- recall surfaced the node.  Relevance only: it bumps
          ``retrieval_hits`` and ``last_access`` (diagnostic), never ``last_confirmed``,
          never the retention anchor, never belief and never promotion.
          Treating a recall as evidence is what turned noise into conviction.
        * ``confirm`` -- a turn that used the node ended without a correction
          (or an outcome otherwise confirmed it).  This is real, if thin,
          evidence: it may promote a buffered node, move confidence and
          refresh the retention anchor (``last_confirmed``).
        * ``contradict`` -- the user corrected a turn that used the node.  One
          contradiction outweighs several confirmations; two of them retire a
          belief that has fallen below the confidence floor.
        * ``source`` -- ``"user"`` outcomes may move belief; ``"autonomy"``
          outcomes are audit-only and can never promote or strengthen.

        Human-authored nodes (ingested ``.md`` files, directives, explicitly
        stamped entries) are never moved by machine evidence -- only their
        audit counters change.  Nodes that merely *earned* protection through
        use are demotable: evidence that contradicts them outranks the
        protection their past earned.

        Args:
            entry_id: The node receiving the signal.
            kind: ``"retrieve"``, ``"confirm"`` or ``"contradict"``.
            source: Evidence producer; only real user outcomes may move belief.
            now: Optional clock override (tests).

        Returns:
            The updated entry, or ``None`` when it does not exist.
        """
        signal = str(kind or "retrieve").strip().lower()
        if signal not in ("retrieve", "confirm", "contradict"):
            raise ValueError(f"unknown access kind: {kind!r}")
        producer = str(source or "user").strip().lower()
        if producer not in ("user", "autonomy"):
            raise ValueError(f"unknown evidence source: {source!r}")
        is_user_outcome = producer == "user"
        with self._lock:
            entry = self._find_by_id(entry_id)
            if entry is None:
                return None
            moment = time.time() if now is None else float(now)
            entry.decay.last_access = moment
            if signal == "retrieve":
                entry.decay.decay_score = self._decay_score(entry, moment)
                entry.decay.retrieval_hits += 1
                entry.version += 1
                if self._is_buffered(entry_id):
                    self._persist_buffer()
                else:
                    self._persist_entry(entry)
                return entry

            if signal == "confirm":
                entry.decay.confirmations += 1
                if is_user_outcome:
                    entry.decay.user_confirmations += 1
                    entry.decay.access_count += 1
                    entry.decay.last_confirmed = max(entry.decay.last_confirmed, moment)
                    if not self._is_human_protected(entry):
                        entry.confidence = min(0.95, entry.confidence + CONFIDENCE_BUMP)
                        entry.importance = min(1.0, entry.importance + IMPORTANCE_BUMP)
                    self._note_belief_history(entry, CONFIDENCE_BUMP, "confirmed")
                else:
                    entry.decay.autonomy_confirmations += 1
                entry.decay.decay_score = self._decay_score(entry, moment)
                entry.version += 1
                if (
                    is_user_outcome
                    and self._is_buffered(entry_id)
                    and entry.decay.user_confirmations >= PROMOTION_CONFIRMATION_THRESHOLD
                ):
                    self._promote(entry, moment, reason="confirmed")
                elif self._is_buffered(entry_id):
                    self._persist_buffer()
                else:
                    self._persist_entry(entry)
                return entry

            # Machine-run doubt is not user correction evidence.
            if not is_user_outcome:
                entry.version += 1
                self._persist_source(entry)
                return entry

            # contradict
            entry.decay.contradictions += 1
            moved = 0.0
            if not self._is_human_protected(entry):
                before = entry.confidence
                entry.confidence = max(0.0, entry.confidence - CONTRADICTION_PENALTY)
                entry.importance = max(0.05, entry.importance - IMPORTANCE_PENALTY)
                moved = entry.confidence - before
            self._note_belief_history(entry, moved, "contradicted")
            entry.decay.decay_score = self._decay_score(entry, moment)
            entry.version += 1
            if (
                not self._is_human_protected(entry)
                and entry.decay.contradictions >= RETIRE_CONTRADICTIONS
                and entry.confidence < RETIRE_CONFIDENCE
            ):
                entry.decay.archived = True
                entry.metadata["archived_reason"] = "contradicted"
                self._persist_entry(entry)
                self._persist_buffer()
                return entry
            if self._is_buffered(entry_id):
                self._persist_buffer()
            else:
                self._persist_entry(entry)
            return entry

    @staticmethod
    def _note_belief_history(entry: MemoryEntry, delta: float, reason: str) -> None:
        """Append one belief move to the node's audit history."""
        history = entry.metadata.setdefault("confidence_history", [])
        if not isinstance(history, list):
            entry.metadata["confidence_history"] = history = []
        history.append(
            {
                "delta": round(float(delta), 6),
                "confidence": round(float(entry.confidence), 6),
                "reason": reason,
                "at": time.time(),
            }
        )
        entry.metadata["confidence_history"] = history[-24:]

    def adjust_confidence(
        self,
        entry_id: str,
        delta: float,
        *,
        reason: str = "",
        force: bool = False,
    ) -> MemoryEntry | None:
        """Move a node's belief strength by ``delta`` (outcome feedback).

        This is the evolution half of the memory graph: outcomes reinforce the
        nodes that participated in a success and weaken the ones implicated in
        a failure, so confidence tracks evidence rather than staying frozen.

        Protected nodes (human-authored files, the user's evolution
        directives, high-utility committed beliefs) are not a legal machine
        write target; ``force`` is reserved for system rollback.

        Args:
            entry_id: The node whose confidence moves.
            delta: Signed shift in ``[-1.0, 1.0]``; the result is clamped to
                ``[0.0, 1.0]``.
            reason: Free-form provenance recorded in ``metadata``.
            force: Bypass the protection rule (system rollback only).

        Returns:
            The updated entry, or ``None`` when it does not exist or is
            protected.
        """
        with self._lock:
            entry = self._find_by_id(entry_id)
            if entry is None:
                return None
            if not force and self._is_human_protected(entry):
                return None
            shift = max(-1.0, min(1.0, float(delta)))
            entry.confidence = min(1.0, max(0.0, entry.confidence + shift))
            entry.version += 1
            if reason:
                history = entry.metadata.setdefault("confidence_history", [])
                if isinstance(history, list):
                    history.append(
                        {
                            "delta": round(shift, 6),
                            "confidence": round(entry.confidence, 6),
                            "reason": str(reason),
                            "at": time.time(),
                        }
                    )
            self._persist_source(entry)
            return entry

    def supersede(self, old_id: str, new_id: str, *, force: bool = False) -> bool:
        """Tombstone ``old_id`` in favour of ``new_id`` (contradiction win).

        The loser keeps its records (append-only audit trail) but gains a
        ``superseded_by`` pointer that hides it from recall, and the winner
        gains a ``supersedes`` edge back to it so the lineage stays traversable.

        Hardening: a tombstone is only ever written toward a live successor.
        When ``new_id`` does not resolve to a stored entry (or the successor
        is archived), the tombstone is refused -- hiding the loser without a
        live replacement would orphan the only copy of the content.  A
        winner still sitting in the short-term buffer is promoted to
        long-term first, so a later buffer eviction can never leave the
        tombstone pointing at a vanished node.

        Protected nodes cannot be superseded by the machine (``force`` is
        reserved for system rollback): a human-authored belief outranks any
        inferred contradiction.

        Args:
            old_id: Id of the node that lost the arbitration.
            new_id: Id of the node that replaces it.
            force: Bypass the protection rule (system rollback only).

        Returns:
            ``True`` when the old node was found and tombstoned.
        """
        with self._lock:
            old = self._find_by_id(old_id)
            if old is None or not str(new_id):
                return False
            if not force and self.is_protected(old):
                return False
            new = self._find_by_id(str(new_id))
            if new is None or new.decay.archived:
                return False
            if any(buffered.id == new.id for buffered in self._buffer):
                self._promote(new, time.time(), reason="supersede")
            old.superseded_by = str(new_id)
            old.version += 1
            old.metadata["superseded_at"] = time.time()
            self._persist_source(old)
            self.link(str(new_id), old_id, LinkRelation.SUPERSEDES.value)
            return True

    def _lineage_alive(
        self,
        successor_id: str,
        by_id: dict[str, MemoryEntry],
        seen: frozenset[str],
    ) -> bool:
        """Whether a tombstone's replacement chain still ends at a live node.

        Follows ``superseded_by`` pointers until a terminal node; the chain
        is alive only when it reaches a non-archived entry with no further
        replacement.  A dangling id, an archived endpoint or a cycle makes
        the lineage dead -- the tombstoned entry is then the last surviving
        copy and must become visible again.

        Args:
            successor_id: The ``superseded_by`` pointer to resolve.
            by_id: All persisted entries (long-term + buffer) keyed by id.
            seen: Ids already visited on this chain (cycle guard).

        Returns:
            ``True`` when the chain terminates at a live entry.
        """
        current = by_id.get(successor_id)
        if current is None or current.id in seen:
            return False
        if current.decay.archived:
            return False
        if not current.superseded_by:
            return True
        return self._lineage_alive(current.superseded_by, by_id, seen | {current.id})

    def visible_entries(self, include_archived: bool = False) -> list[MemoryEntry]:
        """Long-term + buffer entries that recall and graph views may show.

        This is the single canonical visibility rule for every reader
        (recall engine, curator, settings panel, graph projection).  A
        tombstone hides a node only while its replacement lineage is alive;
        when ``superseded_by`` points at an id that no longer exists, or the
        chain dead-ends in an archived node, the entry is healed back into
        visibility -- an interrupted or partial arbitration must never make
        stored content vanish from retrieval.

        Args:
            include_archived: When ``True``, archived entries are also
                returned (the audit view).

        Returns:
            The visible entries: long-term first, then buffered.
        """
        entries = self.long_term() + self.buffer()
        by_id = {entry.id: entry for entry in entries}
        memo: dict[str, bool] = {}

        def lineage_alive(entry_id: str, seen: frozenset[str]) -> bool:
            if entry_id in memo:
                return memo[entry_id]
            if entry_id in seen:
                return False
            target = by_id.get(entry_id)
            if target is None or target.decay.archived:
                memo[entry_id] = False
                return False
            successor = str(getattr(target, "superseded_by", "") or "")
            if not successor:
                memo[entry_id] = True
                return True
            result = lineage_alive(successor, seen | {entry_id})
            memo[entry_id] = result
            return result

        return [
            entry
            for entry in entries
            if (include_archived or not entry.decay.archived)
            and (
                not entry.superseded_by
                or not lineage_alive(entry.superseded_by, frozenset({entry.id}))
            )
        ]

    def _in_scope(self, entry: MemoryEntry) -> bool:
        """Whether this store's workspace may recall ``entry``.

        An empty ``project`` on either side means portable: legacy corpora and
        the user's own durable beliefs are visible everywhere.  A memory
        stamped with another workspace's id is invisible here, which is what
        stops one repository's conventions from leaking into another.
        """
        project = str(getattr(entry, "project", "") or "")
        scope = self._current_project()
        return not project or not scope or project == scope

    def visible_for_project(self, include_archived: bool = False) -> list[MemoryEntry]:
        """Visible entries scoped to this store's workspace.

        The graph and audit views use :meth:`visible_entries` (the whole
        corpus); recall and the prompt surfaces use this project-scoped view.
        """
        return [entry for entry in self.visible_entries(include_archived) if self._in_scope(entry)]

    def search(
        self,
        query: str,
        *,
        top_k: int = 10,
        min_score: float = 0.0,
        types: Any = None,
        exclude_session: str = "",
        include_archived: bool = False,
    ) -> list[MemorySearchHit]:
        """Lexically search the memory graph through the one shared index.

        Every retrieval entry point (associative recall seeds, session-history
        recall, tools) goes through this method, so there is exactly one index
        over the graph.  The index is cached per recall shape and rebuilt only
        when the matching entry pool changes (ids or versions), which keeps a
        turn's recall off the rebuild path.

        Args:
            query: Free-text query.
            top_k: Maximum number of hits.
            min_score: Minimum cosine/jaccard relevance.
            types: Optional ``MemoryType`` value, enum, or iterable of them;
                only matching node kinds are searched.
            exclude_session: Session id whose nodes are hidden (the live
                session's own transcript).
            include_archived: Include archived (forgotten) nodes.

        Returns:
            Hits ordered by descending relevance.
        """
        text = str(query or "")
        if not text.strip():
            return []
        wanted = self._normalise_types(types)
        shape = (
            tuple(sorted(wanted)) if wanted else (),
            str(exclude_session or ""),
            bool(include_archived),
        )
        pool = [
            entry
            for entry in self.visible_for_project(include_archived)
            if (not wanted or entry.type in wanted)
            and not (
                exclude_session
                and str((entry.metadata or {}).get("session_id") or "") == exclude_session
            )
        ]
        if not pool:
            return []
        snapshot = tuple(sorted((entry.id, int(entry.version or 0)) for entry in pool))
        with self._lock:
            cached = self._search_cache.get(shape)
            if cached is None or cached[0] != snapshot:
                searcher = SemanticMemorySearch(str(self._layers_dir))
                searcher.index({entry.id: str(entry.content or "") for entry in pool})
                if len(self._search_cache) >= 4:
                    self._search_cache.clear()
                cached = (snapshot, searcher)
                self._search_cache[shape] = cached
            searcher = cached[1]
        by_id = {entry.id: entry for entry in pool}
        hits: list[MemorySearchHit] = []
        for result in searcher.search(text, top_k=top_k, min_score=min_score):
            entry = by_id.get(result.file_name)
            if entry is None:
                continue
            hits.append(
                MemorySearchHit(entry=entry, score=float(result.score), snippet=result.snippet)
            )
        return hits

    @staticmethod
    def _normalise_types(types: Any) -> set[str]:
        """Normalise a ``types`` filter into a set of canonical type values."""
        if types is None:
            return set()
        if isinstance(types, str | MemoryType):
            raw = [types]
        else:
            try:
                raw = list(types)
            except TypeError:
                raw = [types]
        normalised: set[str] = set()
        for value in raw:
            try:
                normalised.add(MemoryType.canonical(value).value)
            except Exception:
                continue
        return normalised

    def ingest_sessions(
        self,
        sessions_dir: str | Path | None = None,
        *,
        exclude: str = "",
        force: bool = False,
    ) -> int:
        """Mirror past session transcripts into the graph as episode nodes.

        This is the ingestion half of session-history recall: each session
        directory becomes one ``episode`` node whose content is assembled from
        real on-disk sources (``meta.json`` title/summary plus the
        ``message.appended`` events of ``events.jsonl``).  Session-history
        retrieval then asks :meth:`search` with ``types=("episode",)`` -- the
        graph's single index -- instead of a second BM25 implementation.

        Ingestion is idempotent: a session whose document hash is unchanged is
        left alone.  The live session is excluded by the caller (``exclude``)
        so its continuously rewritten transcript does not append a revision on
        every scan.

        Args:
            sessions_dir: Sessions tree; defaults to ``<data>/sessions`` (the
                store root is ``<data>/memory``).
            exclude: Session id to skip (the live session).
            force: Bypass the rate limit (explicit refresh).

        Returns:
            Number of episode nodes created or updated.
        """
        target = Path(sessions_dir) if sessions_dir is not None else self._root.parent / "sessions"
        store = get_store()
        if not store.is_dir(str(target)):
            return 0
        now = time.monotonic()
        with self._lock:
            if (
                not force
                and self._session_signature is not None
                and now - self._session_last_scan < _SESSION_SCAN_INTERVAL_S
            ):
                return 0
            self._session_last_scan = now
        # Scan and read outside the store lock: the first pass over a large
        # session tree must never stall a concurrent recall on the event loop.
        signature = self._session_signature_of(str(target))
        with self._lock:
            if not force and signature == self._session_signature:
                return 0
        documents: list[tuple[str, str, str]] = []
        for entry in sorted(store.list(str(target)), key=lambda item: item.name):
            if not entry.is_dir or entry.name == exclude:
                continue
            content = self._session_document(entry.key)
            if content:
                documents.append((entry.name, entry.key, content))
        changed = 0
        with self._lock:
            for session_id, session_path, content in documents:
                source = f"{SESSION_EPISODE_SOURCE_PREFIX}{session_id}"
                digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
                metadata = {
                    "session_id": session_id,
                    SESSION_EPISODE_KEY: True,
                    "path": session_path,
                    "session_doc_hash": digest,
                }
                existing = self._find_by_source(source)
                if existing is not None:
                    if existing.metadata.get("session_doc_hash") == digest:
                        continue
                    existing.content = content
                    existing.metadata.update(metadata)
                    existing.version += 1
                    self._persist_entry(existing)
                    self._invalidate_search()
                    changed += 1
                    continue
                now = time.time()
                node = MemoryEntry(
                    id=self._ingest_entry_id(source),
                    content=content,
                    type=MemoryType.EPISODE.value,
                    importance=0.5,
                    confidence=0.5,
                    source=source,
                    metadata=metadata,
                    decay=DecayState(last_access=now, last_confirmed=now, observations=1),
                    project=self._current_project(),
                )
                # The transcript *is* the whole memory: skip the detail layer so
                # a thousand sessions do not bloat one markdown file.
                self._long_term[MemoryType.EPISODE.value].append(node)
                self._persist_entry(node)
                self._invalidate_search()
                changed += 1
            self._session_signature = signature
        return changed

    def _invalidate_search(self) -> None:
        """Drop every cached lexical index (called after a pool write)."""
        self._search_cache.clear()

    @staticmethod
    def _session_signature_of(sessions_dir: str) -> dict[str, list[int | None]]:
        """Return ``{session_id: [events_mtime, events_size, meta_mtime, meta_size]}``."""
        signature: dict[str, list[int | None]] = {}
        store = get_store()
        for entry in sorted(store.list(sessions_dir), key=lambda item: item.name):
            if not entry.is_dir:
                continue
            row: list[int | None] = []
            children = {child.name: child for child in store.list(entry.key)}
            for name in ("events.jsonl", "meta.json"):
                child = children.get(name)
                if child is not None and not child.is_dir:
                    row.extend([int(child.mtime * 1_000_000_000), child.size])
                else:
                    row.extend([None, None])
            signature[entry.name] = row
        return signature

    @staticmethod
    def _session_document(session_dir: str) -> str:
        """Assemble one session's retrievable document from stored sources."""
        parts: list[str] = []
        meta = read_json(Path(session_dir) / "meta.json", default=None)
        if isinstance(meta, dict):
            for key in ("title", "summary", "name", "description"):
                value = meta.get(key)
                if isinstance(value, str) and value.strip():
                    parts.append(value.strip()[:_SESSION_MAX_CHARS_PER_MESSAGE])
        taken = 0
        for line in read_jsonl_lines(Path(session_dir) / "events.jsonl"):
            if taken >= _SESSION_MAX_MESSAGES:
                break
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except Exception:
                continue
            if event.get("type") != "message.appended":
                continue
            if event.get("role") not in ("user", "assistant"):
                continue
            content = event.get("content")
            if not isinstance(content, str) or not content.strip():
                continue
            parts.append(content.strip()[:_SESSION_MAX_CHARS_PER_MESSAGE])
            taken += 1
        return "\n".join(parts)[:_SESSION_MAX_CHARS]

    def archive_entry(self, entry_id: str, reason: str = "", *, force: bool = False) -> bool:
        """Archive one entry by id (structural retirement, not deletion).

        The record stays in the append-only log; archiving only hides the
        node from recall and graph views.  Used for statistical index nodes
        (entity hubs) whose token no longer exists in the corpus lexicon --
        the index is derived state, so retiring it is bookkeeping, not
        information destruction.

        Protected nodes survive machine archival; ``force`` is reserved for
        system rollback.

        Args:
            entry_id: Id of the entry to archive.
            reason: Optional audit stamp written into metadata.
            force: Bypass the protection rule (system rollback only).

        Returns:
            ``True`` when the entry was found and archived.
        """
        with self._lock:
            entry = self._find_by_id(entry_id)
            if entry is None:
                return False
            if not force and self.is_protected(entry):
                return False
            entry.decay.archived = True
            entry.version += 1
            if reason:
                entry.metadata["archived_reason"] = reason
            self._persist_source(entry)
            return True

    def restore_entry(self, entry_id: str, reason: str = "") -> bool:
        """Reverse the machine-side hiding of one node (user veto support).

        Clears ``decay.archived`` and the ``superseded_by`` tombstone so the
        node becomes visible to recall and graph views again.  This is the
        undo primitive behind a user veto of a landed destructive verdict:
        the *caller* is responsible for retiring whatever replacement the
        vetoed decision produced (a restored belief and its replacement
        must never both be alive at once).  A human decision outranks the
        machine's, so no protection rule blocks the restore.

        Args:
            entry_id: Id of the node to restore.
            reason: Optional audit stamp written into metadata.

        Returns:
            ``True`` when the entry was found and restored.
        """
        with self._lock:
            entry = self._find_by_id(entry_id)
            if entry is None:
                return False
            entry.decay.archived = False
            entry.superseded_by = ""
            entry.version += 1
            entry.metadata["restored_at"] = time.time()
            entry.metadata.pop("archived_reason", None)
            entry.metadata.pop("superseded_at", None)
            if reason:
                entry.metadata["restore_reason"] = str(reason)[:300]
            self._persist_source(entry)
            return True

    def purge_session_entries(
        self,
        session_id: str,
        min_turn: int,
        *,
        inclusive: bool = False,
        created_after: float | None = None,
    ) -> int:
        """Retire memory nodes produced by turns after ``min_turn``.

        Rollback support (git semantics: a rollback rewinds to an old
        commit, so everything derived after that commit belongs to the
        discarded future): entries belonging to ``session_id`` are retired
        when EITHER their ``turn`` tag is strictly greater than ``min_turn``
        (or equal to it when ``inclusive``), OR -- for legacy nodes created
        before turn tagging existed -- ``created_after`` is given and the
        node was ingested after that timestamp (the target commit's time).
        Tagged entries take precedence: a tagged entry is never judged by
        the timestamp rule.

        Long-term entries are faded (archived; the append-only audit trail is
        preserved); short-term buffer entries are faded in place.  Nothing is
        deleted -- memory is only faded.  Entries with neither a turn tag nor
        a passing timestamp are never touched.

        Args:
            session_id: Session whose nodes are eligible.
            min_turn: Turn boundary; turns after it are purged.
            inclusive: Also purge entries tagged exactly ``min_turn``.
            created_after: Optional ingestion-time cutoff for untagged
                legacy nodes (pass the rollback target commit's timestamp).

        Returns:
            Number of entries retired (archived or buffer-dropped).
        """

        def _matches(entry: MemoryEntry) -> bool:
            meta = entry.metadata or {}
            if str(meta.get("session_id") or "") != str(session_id or ""):
                return False
            turn = meta.get("turn")
            if isinstance(turn, int) and not isinstance(turn, bool):
                return turn > min_turn or (inclusive and turn == min_turn)
            # Legacy node without a turn tag: fall back to the rollback
            # commit's timestamp -- anything ingested after that commit
            # was derived from the discarded turns.
            if created_after is not None:
                created = getattr(entry, "created_at", None)
                if (
                    isinstance(created, int | float)
                    and not isinstance(created, bool)
                    and float(created) > float(created_after)
                ):
                    return True
            return False

        purged = 0
        with self._lock:
            for entries in self._long_term.values():
                for entry in entries:
                    if entry.decay.archived or not _matches(entry):
                        continue
                    entry.decay.archived = True
                    entry.version += 1
                    entry.metadata["archived_reason"] = "session_rollback"
                    self._persist_entry(entry)
                    purged += 1
            changed = False
            for entry in self._buffer:
                if entry.decay.archived or not _matches(entry):
                    continue
                entry.decay.archived = True
                entry.version += 1
                entry.metadata["archived_reason"] = "session_rollback"
                purged += 1
                changed = True
            if changed:
                self._persist_buffer()
        return purged

    def _persist_source(self, entry: MemoryEntry) -> None:
        """Persist an entry back to whichever layer currently holds it."""
        if self._is_buffered(entry.id):
            self._persist_buffer()
        else:
            self._persist_entry(entry)

    # ------------------------------------------------------------------
    # Queries (for retrieval, Task 5)
    # ------------------------------------------------------------------

    def long_term(self) -> list[MemoryEntry]:
        """All long-term memories across the four durable layers."""
        with self._lock:
            return [
                entry
                for memory_type in self.LONG_TERM_TYPES
                for entry in self._long_term[memory_type.value]
            ]

    def by_type(self, memory_type: Any) -> list[MemoryEntry]:
        """Long-term memories of one type (accepts a :class:`MemoryType`)."""
        with self._lock:
            return list(self._long_term.get(self._coerce_type(memory_type).value, []))

    def get(self, entry_id: str) -> MemoryEntry | None:
        """Return a long-term memory by id, or ``None``."""
        with self._lock:
            for entries in self._long_term.values():
                for entry in entries:
                    if entry.id == entry_id:
                        return entry
            return None

    def update_metadata(self, entry_id: str, patch: dict[str, Any]) -> MemoryEntry | None:
        """Merge ``patch`` into an entry's metadata and persist the change.

        Long-term updates append to the revision log (last record wins on
        reload); short-term buffer updates rewrite the buffer snapshot. Both
        are safe for out-of-process writers such as the commitment watcher.
        """
        with self._lock:
            entry = self.get(entry_id)
            if entry is not None:
                entry.metadata.update(dict(patch))
                entry.version += 1
                self._persist_entry(entry)
                return entry
            for index, buffered in enumerate(self._buffer):
                if buffered.id == entry_id:
                    buffered.metadata.update(dict(patch))
                    buffered.version += 1
                    self._buffer[index] = buffered
                    self._persist_buffer()
                    return buffered
            return None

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

    def update_entry(
        self,
        entry_id: str,
        *,
        content: str | None = None,
        importance: float | None = None,
        confidence: float | None = None,
        keywords: list[str] | None = None,
        metadata_patch: dict[str, Any] | None = None,
        force: bool = False,
    ) -> MemoryEntry | None:
        """Edit an existing entry in place (the single content-update path).

        Both layers are editable: a long-term edit appends a revision (last
        record wins on reload) and a buffer edit rewrites the buffer snapshot,
        so the audit trail survives without a second update implementation.
        Protected nodes refuse the edit unless ``force`` is set.

        Replacing the statement also resets the node's evidence ledger to a
        provisional slate: belief earned by the old wording must not flow into
        new wording (see :meth:`_reset_earned_belief`).  The node keeps its id,
        links and importance, so callers do not need a re-link round-trip.

        Args:
            entry_id: The node to update.
            content: Replacement statement; ``None`` leaves it unchanged.
            importance: New importance score; ``None`` leaves it unchanged.
            confidence: New belief strength; ``None`` leaves it unchanged.
            keywords: Replacement model keywords (stored in metadata).
            metadata_patch: Extra metadata merged into the node.
            force: Bypass the protection rule (system rollback only).

        Returns:
            The updated entry, or ``None`` when the id is unknown or the node
            is protected and ``force`` is not set.
        """
        with self._lock:
            entry = self._find_by_id(entry_id)
            if entry is None:
                return None
            if self.is_protected(entry) and not force:
                return None
            if content is not None and str(content) != str(entry.content):
                entry.metadata["previous_content_hash"] = hashlib.sha256(
                    str(entry.content).encode("utf-8")
                ).hexdigest()
                entry.content = str(content)
                self._sync_detail(entry)
                self._reset_earned_belief(entry, reason="content_rewritten")
            if importance is not None:
                entry.importance = float(importance)
            if confidence is not None:
                entry.confidence = float(confidence)
            if keywords is not None:
                cleaned = [str(k).strip() for k in keywords if str(k).strip()]
                if cleaned:
                    entry.metadata["model_keywords"] = cleaned[:8]
            if metadata_patch:
                entry.metadata.update(dict(metadata_patch))
            now = time.time()
            entry.metadata["updated_at"] = now
            # An explicit rewrite is reinforcement: the new statement starts
            # its retention clock now instead of inheriting the old one.
            entry.decay.last_confirmed = max(entry.decay.last_confirmed, now)
            entry.decay.decay_score = self._decay_score(entry, now)
            entry.version += 1
            self._persist_source(entry)
            self._invalidate_search()
            return entry

    def buffer(self) -> list[MemoryEntry]:
        """A copy of the current short-term buffer."""
        with self._lock:
            return list(self._buffer)

    def _find_in_long_term(self, entry: MemoryEntry) -> MemoryEntry | None:
        """Return a long-term duplicate of ``entry`` within its own layer.

        Matching is type-scoped on purpose.  The judge already decided which
        layer the candidate belongs to, and a cross-layer match would graft the
        incoming statement onto a node of another type -- the merge keeps the
        *target's* identity, so a person note could silently land inside a
        fact node or a preference rewrite swallow an episode.  Cross-layer
        duplicates are consolidation work, not intake work.

        Args:
            entry: The candidate entry being taken in.

        Returns:
            The same-layer long-term duplicate, or ``None``.
        """
        pool = self._long_term.get(str(entry.type), [])
        if not pool:
            return None
        return self._consolidator.find_entry_match(entry, pool)

    def _find_by_id(self, entry_id: str) -> MemoryEntry | None:
        """Find an entry by id in the buffer or in long-term memory."""
        for entry in self._buffer:
            if entry.id == entry_id:
                return entry
        return self.get(entry_id)

    def _is_buffered(self, entry_id: str) -> bool:
        """Whether an entry with ``entry_id`` is currently buffered."""
        return any(entry.id == entry_id for entry in self._buffer)

    # ------------------------------------------------------------------
    # Forgetting (archival semantics; no physical deletion, ever)
    # ------------------------------------------------------------------

    def _is_human_protected(self, entry: MemoryEntry) -> bool:
        """Whether ``entry`` is authored by the user (machine-immutable)."""
        meta = getattr(entry, "metadata", {}) or {}
        if bool(meta.get("protected")):
            return True
        if str(getattr(entry, "source", "") or "").startswith("md:"):
            return True
        return str(meta.get("origin", "") or "") in _PROTECTED_ORIGINS

    def is_protected(self, entry: MemoryEntry) -> bool:
        """Whether ``entry`` is a protected (machine-immutable) node.

        Protection is the memory side of the evolution safety rule: the agent
        may read a human-authored belief and build on it, but it may not
        rewrite, fade or supersede it.  Two sources qualify:

        * a human-authored node (ingested ``.md`` file, the user's evolution
          directives, an explicitly stamped ``metadata.protected``);
        * a heavily evidenced committed belief (high confidence, eight
          confirmed uses, never contradicted).

        Earned protection guards against forgetting, not against evidence: a
        contradiction may still demote such a node (see :meth:`record_access`),
        because the user's correction outranks the node's past record.

        Args:
            entry: The node to classify.

        Returns:
            ``True`` when the machine must leave the node alone.
        """
        if self._is_human_protected(entry):
            return True
        confidence = float(getattr(entry, "confidence", 0.0) or 0.0)
        decay = getattr(entry, "decay", None)
        confirmations = int(getattr(decay, "user_confirmations", 0) or 0)
        contradictions = int(getattr(decay, "contradictions", 0) or 0)
        return (
            confidence >= _PROTECTED_MIN_CONFIDENCE
            and confirmations >= _PROTECTED_MIN_CONFIRMATIONS
            and contradictions == 0
        )

    def _fade_candidate_record(
        self,
        entry: MemoryEntry,
        moment: float,
        score: float | None = None,
    ) -> dict[str, Any]:
        """Explainable measurement of one fading candidate (read-only)."""
        value = self._decay_score(entry, moment) if score is None else float(score)
        reference = retention_reference(entry)
        age_days = max(0.0, moment - reference) / _DAY_SECONDS
        half_life = decay_half_life_seconds(entry)
        return {
            "id": entry.id,
            "type": str(entry.type),
            "content": str(entry.content or "")[:160],
            "importance": round(float(entry.importance), 3),
            "confidence": round(float(entry.confidence), 3),
            "decay_score": round(value, 6),
            "age_days": round(age_days, 1),
            "half_life_days": round(half_life / _DAY_SECONDS, 1),
            "protected": bool(self.is_protected(entry)),
            "durable": str(entry.type) in DURABLE_MEMORY_TYPES,
        }

    def fade_candidates(
        self,
        *,
        now: float | None = None,
        threshold: float = ARCHIVE_DECAY_THRESHOLD,
        limit: int = FADE_CANDIDATE_CAP,
    ) -> list[dict[str, Any]]:
        """Read-only: long-term entries whose retention score fell below ``threshold``.

        This is the measurement half of forgetting -- pure math over
        :meth:`_decay_score`, never a mutation.  Fading itself is Firmiana's
        call through ``memory_fade``; durable kinds are reported with
        ``durable=True`` as review hints, never as instructions.
        """
        moment = time.time() if now is None else float(now)
        with self._lock:
            records: list[dict[str, Any]] = []
            for memory_type in self.LONG_TERM_TYPES:
                for entry in self._long_term[memory_type.value]:
                    if entry.decay.archived:
                        continue
                    if (entry.metadata or {}).get(SESSION_EPISODE_KEY):
                        continue
                    score = self._decay_score(entry, moment)
                    if score < threshold:
                        records.append(self._fade_candidate_record(entry, moment, score))
            records.sort(key=lambda item: (item["decay_score"], item["id"]))
            return records[: max(0, int(limit))]

    def apply_decay(
        self,
        *,
        now: float | None = None,
        threshold: float = ARCHIVE_DECAY_THRESHOLD,
        force: bool = False,
        archive: bool = False,
    ) -> dict[str, Any]:
        """Recompute long-term retention scores and surface fade candidates.

        The score is ``importance * 0.5 ** (age / half_life(type))`` with the
        age anchored at last reinforcement (see :func:`retention_reference`).
        This pass is the math half of forgetting: it refreshes scores and
        returns an explainable ``fade_candidates`` list (id, type, score, age,
        half-life, protected, durable) so Firmiana can decide what to fade.

        ``archive`` defaults to ``False`` -- no memory is hidden automatically.
        Even with ``archive=True`` (explicit system sweep) durable kinds
        (:data:`DURABLE_MEMORY_TYPES`) and protected nodes are never retired;
        only unprotected ephemeral kinds (episodes) may be archived.  ``force``
        bypasses that guard for system rollback only.

        Nothing is ever removed: updated entries are appended as a new revision
        to their layer file, so the audit trail survives.

        Returns:
            ``scanned`` / ``archived`` / ``already_archived`` / ``protected`` /
            ``durable_skipped`` / ``long_term`` / ``fade_candidate_count`` and
            the capped ``fade_candidates`` records.
        """
        moment = time.time() if now is None else float(now)
        with self._lock:
            newly_archived: list[str] = []
            already_archived = 0
            protected = 0
            durable_skipped = 0
            scanned = 0
            candidates: list[dict[str, Any]] = []
            for memory_type in self.LONG_TERM_TYPES:
                for entry in self._long_term[memory_type.value]:
                    scanned += 1
                    # Session transcripts are append-only history, not derived
                    # beliefs: forgetting never retires a past session.
                    if (entry.metadata or {}).get(SESSION_EPISODE_KEY):
                        continue
                    score = self._decay_score(entry, moment)
                    changed = abs(score - entry.decay.decay_score) > 1e-9
                    entry.decay.decay_score = score
                    if entry.decay.archived:
                        already_archived += 1
                    elif score < threshold:
                        record = self._fade_candidate_record(entry, moment, score)
                        candidates.append(record)
                        if archive:
                            if not force and record["protected"]:
                                protected += 1
                            elif not force and record["durable"]:
                                durable_skipped += 1
                            else:
                                entry.decay.archived = True
                                entry.metadata["archived_reason"] = "decay_threshold"
                                newly_archived.append(entry.id)
                                changed = True
                    if changed:
                        entry.version += 1
                        self._persist_entry(entry)
            candidates.sort(key=lambda item: (item["decay_score"], item["id"]))
            return {
                "scanned": scanned,
                "archived": newly_archived,
                "already_archived": already_archived,
                "protected": protected,
                "durable_skipped": durable_skipped,
                "long_term": sum(len(entries) for entries in self._long_term.values()),
                "fade_candidate_count": len(candidates),
                "fade_candidates": candidates[:FADE_CANDIDATE_CAP],
            }

    def archived(self) -> list[MemoryEntry]:
        """Audit view: every archived long-term memory.

        Archived memories are hidden from recall by default but never deleted,
        so this is the explicit surface that reads them back for inspection.
        """
        with self._lock:
            return [
                entry
                for memory_type in self.LONG_TERM_TYPES
                for entry in self._long_term[memory_type.value]
                if entry.decay.archived
            ]

    # ------------------------------------------------------------------
    # Direct writes and working memory (the working layer's view)
    # ------------------------------------------------------------------

    def evidence(self, *, include_archived: bool = True) -> dict[str, Any]:  # noqa: ARG002
        """Aggregate outcome evidence over the whole stored corpus.

        This is the quality half of the evolution metrics: confirmations and
        contradictions are the only signals that move belief, so their ratio
        is the one honest answer to "is what we believe actually working".
        Retrieval hits are reported alongside for comparison -- a high hit
        count with a low confirmation rate is exactly the noise-to-belief leak
        the split counters exist to expose.

        Unlike :meth:`visible_entries`, this deliberately counts *every*
        stored node, tombstoned and archived included: an audit aggregate that
        silently dropped the nodes the system got wrong would report a better
        record than the corpus has.

        Args:
            include_archived: Keep the parameter for call-site symmetry; the
                audit aggregate always counts archived nodes.

        Returns:
            ``entries``, ``confirmations``, ``user_confirmations``,
            ``autonomy_confirmations``, ``contradictions``, ``retrieval_hits``
            and ``confirmation_rate`` (``0.0`` when no user outcome has been
            observed yet).
        """
        with self._lock:
            entries = [entry for layer in self._long_term.values() for entry in layer] + list(
                self._buffer
            )
        confirmations = sum(int(e.decay.confirmations) for e in entries)
        user_confirmations = sum(int(e.decay.user_confirmations) for e in entries)
        autonomy_confirmations = sum(int(e.decay.autonomy_confirmations) for e in entries)
        contradictions = sum(int(e.decay.contradictions) for e in entries)
        retrievals = sum(int(e.decay.retrieval_hits) for e in entries)
        outcome_total = user_confirmations + contradictions
        return {
            "entries": len(entries),
            "confirmations": confirmations,
            "user_confirmations": user_confirmations,
            "autonomy_confirmations": autonomy_confirmations,
            "contradictions": contradictions,
            "retrieval_hits": retrievals,
            "confirmation_rate": (
                round(user_confirmations / outcome_total, 4) if outcome_total else 0.0
            ),
        }

    def store(self, entry: MemoryEntry) -> MemoryEntry:
        """Persist a fully-formed entry into its layer, without filtering.

        This is the direct-write surface for callers that already hold a
        :class:`MemoryEntry` (e.g. the skill verifier promoting a procedure, or
        a working-memory snapshot).  Candidates from the significance judge go
        through :meth:`intake` instead.

        Args:
            entry: The entry to persist.

        Returns:
            The persisted entry.
        """
        with self._lock:
            if entry.type == MemoryType.WORKING.value:
                write_json(self._working_path, entry.to_dict())
                self._working_entry = entry
                return entry
            layer = self._coerce_type(entry.type)
            layer_list = self._long_term[layer.value]
            # An entry may already be resident (e.g. the curator re-writing a
            # stamped skill candidate): update in place, never duplicate.
            for index, resident in enumerate(layer_list):
                if resident.id == entry.id:
                    layer_list[index] = entry
                    break
            else:
                layer_list.append(entry)
            # Uniform detail-layer invariant: every durable node gets a
            # verbatim section (for direct writes the node content *is* the
            # detail), so `load_detail` works across the whole graph.
            self._sync_detail(entry)
            self._persist_entry(entry)
            return entry

    def save_working(self, working: WorkingMemory) -> MemoryEntry:
        """Persist a :class:`WorkingMemory` snapshot through the shared schema.

        The working layer is *not* a second store: this simply wraps the
        canonical scratchpad in a ``working``-typed :class:`MemoryEntry`.
        """
        with self._lock:
            now = time.time()
            entry = MemoryEntry(
                content=working.summarize(),
                type=MemoryType.WORKING.value,
                created_at=now,
                importance=0.5,
                source="working_memory",
                decay=DecayState(last_access=now, last_confirmed=now, observations=1),
                metadata={"working": working.to_dict()},
                project=self._current_project(),
            )
            self._working_entry = entry
            write_json(self._working_path, entry.to_dict())
            return entry

    def load_working(self) -> WorkingMemory:
        """Rebuild the persisted :class:`WorkingMemory` (empty when absent)."""
        with self._lock:
            if self._working_entry is None:
                return WorkingMemory()
            payload = self._working_entry.metadata.get("working")
            if isinstance(payload, dict):
                return WorkingMemory.from_dict(payload)
            return WorkingMemory()

    # ------------------------------------------------------------------
    # Markdown projection (the graph rendered for humans)
    # ------------------------------------------------------------------

    def export_markdown(self) -> str:
        """Render the visible graph to ``<root>/_graph.md`` (projection view).

        The markdown is a *rendering*, not a second store: the graph stays
        the single source of truth and this file is regenerated from it.  It
        is underscore-prefixed, so the facade's scan rules skip it during
        ingestion -- the projection can never be re-ingested as a memory of
        itself.  Returns the rendered text; failures are logged, never raised.

        Visible nodes only: archived (forgotten) and superseded (arbitrated)
        nodes are excluded, keeping the view equal to what recall can see.
        """
        try:
            sections: list[str] = [
                "# Memory Graph (auto-generated projection)",
                "",
                "Rendered from the memory graph; edits here are NOT persisted.",
                "Authoritative data lives in the encrypted layer files.",
                "",
            ]
            with self._lock:
                # Healed visibility: tombstones hide a node only while its
                # replacement lineage is alive, keeping the projection equal
                # to what recall can see.
                by_id: dict[str, MemoryEntry] = {}
                for layer in self._long_term.values():
                    for indexed in layer:
                        by_id[indexed.id] = indexed
                for buffered in self._buffer:
                    by_id[buffered.id] = buffered
                for memory_type in self.LONG_TERM_TYPES:
                    entries = [
                        entry
                        for entry in self._long_term[memory_type.value]
                        if not entry.decay.archived
                        and (
                            not entry.superseded_by
                            or not self._lineage_alive(
                                entry.superseded_by, by_id, frozenset({entry.id})
                            )
                        )
                    ]
                    if not entries:
                        continue
                    sections.append(f"## {memory_type.value} ({len(entries)})")
                    sections.append("")
                    for entry in entries:
                        sections.append(
                            f"- [conf {entry.confidence:.2f}, "
                            f"uses {entry.decay.access_count}] "
                            f"{' '.join(entry.content.split())[:300]}"
                        )
                        for edge in entry.links:
                            sections.append(f"  - {edge.relation} -> {edge.target_id}")
                    sections.append("")
            text = "\n".join(sections).rstrip() + "\n"
            target = self._root / "_graph.md"
            if text != read_text(target, default=""):
                write_text(target, text)
            return text
        except Exception:
            logger.warning(
                "[memdir.layers] markdown projection failed",
                exc_info=True,
            )
            return ""

    # ------------------------------------------------------------------
    # ``.md`` memory-file ingestion (the single store's file front door)
    # ------------------------------------------------------------------

    def ingest_memory_dir(self, directory: str | Path | None = None) -> int:
        """Ingest every memory ``.md`` file of ``directory`` as an entry.

        The memory directory stays human-editable: this reads it through the
        existing file facade (:class:`~encre.memdir.system.EncreMemorySystem`),
        so the skip rules (``MEMORY.md`` entrypoint, dotfiles, underscore-
        prefixed internals, non-markdown) and the front-matter parser are the
        ones the facade already owns -- there is no second parser here.  The
        facade's header also supplies the front-matter ``description`` /
        ``type`` / ``tags``, which are mapped onto the unified entry schema.

        Each file becomes one :class:`MemoryEntry` whose ``source`` is
        ``md:<filename>``: filename-only, so the identity is stable across
        machines (the full path lives in ``metadata`` for provenance).  The
        entry's ``id`` is derived from that same source, so re-ingesting after
        a wiped store re-creates the *same* entry rather than a new one.

        Ingestion is idempotent.  An entry whose stored content is unchanged
        (same sha256, kept in ``metadata``) is left completely alone -- no
        record is appended and no counter moves.  A file whose content changed
        appends a **new revision of the same entry**, following the store's
        established append-only, last-record-wins pattern (:meth:`apply_decay`
        / :meth:`_promote`): the live entry is updated in place and re-persisted,
        never duplicated.  The entry keeps the layer it was first classified
        into, exactly as every other revision path in this store does.

        Args:
            directory: Directory to scan; defaults to the store's own root.

        Returns:
            The number of entries created or updated (unchanged files excluded).
        """
        from encre.memdir.system import EncreMemorySystem

        target = Path(directory) if directory is not None else self._root
        if not target.is_dir():
            return 0

        facade = EncreMemorySystem(str(target))
        changed = 0
        with self._lock:
            for header in facade.scan():
                content = self._memory_file_content(header.file_path, header.description)
                if not content:
                    continue
                source = f"md:{header.filename}"
                digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
                metadata = {
                    "description": header.description or "",
                    "tags": list(header.tags),
                    "path": header.file_path,
                    "branch_of": header.branch_of,
                    "branch_index": header.branch_index,
                    INGEST_CONTENT_HASH_KEY: digest,
                    # Human-authored: the machine may read it, never rewrite it.
                    "protected": True,
                }

                existing = self._find_by_source(source)
                if existing is not None:
                    if (
                        existing.content == content
                        and existing.metadata.get(INGEST_CONTENT_HASH_KEY) == digest
                    ):
                        continue
                    existing.content = content
                    existing.importance = max(existing.importance, INGESTED_MEMORY_IMPORTANCE)
                    existing.metadata.update(metadata)
                    existing.version += 1
                    self._persist_source(existing)
                    changed += 1
                    continue

                self.store(
                    MemoryEntry(
                        id=self._ingest_entry_id(source),
                        content=content,
                        type=MemoryType.from_suggestion(header.memory_type).value,
                        importance=INGESTED_MEMORY_IMPORTANCE,
                        source=source,
                        metadata=metadata,
                    )
                )
                changed += 1
        return changed

    @staticmethod
    def _ingest_entry_id(source: str) -> str:
        """Deterministic entry id for an ingested file, derived from ``source``."""
        return hashlib.sha256(source.encode("utf-8")).hexdigest()[:32]

    @staticmethod
    def _memory_file_content(file_path: str, description: str | None) -> str:
        """Return the retrievable content of one memory file.

        The file is read through :mod:`encre.secure_io`, so an encrypted memory
        file is decrypted transparently while legacy plaintext is kept as-is.
        The front-matter block is stripped (it is metadata, not memory) and the
        human-written ``description`` is prepended: :class:`RecallEngine` scores
        :attr:`MemoryEntry.content` alone, so folding the summary into the
        content is what makes a file findable by its own summary.
        """
        text = read_text(file_path)
        if not text.strip():
            return ""
        body = _FRONTMATTER_BLOCK_RE.sub("", text, count=1).strip()
        summary = str(description or "").strip()
        if summary and summary not in body:
            return f"{summary}\n\n{body}".strip()
        return body

    def _find_by_source(self, source: str) -> MemoryEntry | None:
        """Find an entry by its provenance ``source`` (long-term or buffered)."""
        for entries in self._long_term.values():
            for entry in entries:
                if entry.source == source:
                    return entry
        for entry in self._buffer:
            if entry.source == source:
                return entry
        return None

    # ------------------------------------------------------------------
    # Event backbone integration
    # ------------------------------------------------------------------

    def attach(self, bus: Any) -> None:
        """Subscribe to ``memory_candidate`` events and intake them.

        Idempotent per bus instance, and defensive: a malformed payload or a
        failing intake is logged, never raised into the publisher.

        Args:
            bus: The event backbone (``subscribe(kind, handler)`` semantics).
        """
        if bus is None or id(bus) in self._attached:
            return
        self._attached.add(id(bus))
        try:
            bus.subscribe("memory_candidate", self._on_candidate_event)
        except Exception:
            logger.warning("[memdir.layers] failed to subscribe to bus", exc_info=True)

    def _on_candidate_event(self, event: Any) -> None:
        """Bus observer: convert a ``memory_candidate`` event into an intake."""
        try:
            payload = getattr(event, "payload", None)
            if not isinstance(payload, dict):
                return
            self.intake(MemoryCandidate.from_dict(payload))
        except Exception:
            logger.warning("[memdir.layers] candidate intake failed", exc_info=True)
