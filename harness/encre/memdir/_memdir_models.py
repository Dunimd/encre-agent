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

__doc__ = """Data models for the Encre Agent Harness memory layer store.

A pure leaf: it imports nothing from :mod:`encre.memdir.layers`, so the
dependency arrow stays one-way (``layers -> _memdir_models``).  Owns the
persistent value types the store reads and writes -- the ``MemoryType``
and ``LinkRelation`` taxonomies (with legacy-name canonicalisation), the
``DecayState`` / ``MemoryLink`` / ``MemoryEntry`` records with their
``to_dict``/``from_dict`` contracts, the commitment-deadline helpers, and
the ``_as_float``/``_as_int`` coercion primitives they share.
"""


import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class MemoryType(str, Enum):
    """The graph node kinds, on one shared schema.

    ``working`` is the transient reasoning scratchpad; the others are the
    durable graph nodes.  The string values match the ``suggested_type``
    produced by the significance judge, and legacy names from earlier store
    revisions (``episodic`` / ``semantic`` / ``procedural`` /
    ``autobiographical``) are canonicalised on load -- one taxonomy, never two.

    ``commitment`` carries a deadline in its metadata (``deadline_ts``) and is
    the node kind the resident watcher wakes on (see
    :func:`iter_due_commitments`).
    """

    WORKING = "working"
    FACT = "fact"
    PREFERENCE = "preference"
    DECISION = "decision"
    LESSON = "lesson"
    ENTITY = "entity"
    EPISODE = "episode"
    COMMITMENT = "commitment"

    #: Legacy kind -> canonical kind.  Applied on every load and write so
    #: the migration is a property of the schema, not a one-off script.
    #: The map itself lives at module level (``_MEMORY_TYPE_LEGACY``) because
    #: enum class attributes must not be resolved through the enum metaclass.

    @classmethod
    def canonical(cls, value: Any) -> MemoryType:
        """Canonicalise a type value (legacy names remapped, unknown kept)."""
        if isinstance(value, cls):
            return value
        text = str(value).strip().lower()
        try:
            return cls(text)
        except ValueError:
            return _MEMORY_TYPE_LEGACY.get(text, cls.EPISODE)

    @classmethod
    def from_suggestion(cls, value: Any) -> MemoryType:
        """Map a judge ``suggested_type`` (or any string) to a memory type.

        Unknown values fall back to ``EPISODE`` (a lived event), never raise:
        the judge is the gate, this is only a classification hint.
        """
        return cls.canonical(value)


class LinkRelation(str, Enum):
    """Typed edges between graph nodes (used by associative recall)."""

    CAUSES = "causes"
    CONTRADICTS = "contradicts"
    REFINES = "refines"
    SUPERSEDES = "supersedes"
    SUPPORTS = "supports"
    MENTIONS = "mentions"
    CO_OCCURS = "co_occurs"

    #: Legacy relation -> canonical relation.  Normalised on every load and
    #: write so old edges read as their new semantic counterparts.
    #: The map itself lives at module level (``_LINK_RELATION_LEGACY``).

    @classmethod
    def canonical(cls, value: Any) -> LinkRelation | None:
        """Canonicalise a relation value; ``None`` when it is not one."""
        if isinstance(value, cls):
            return value
        text = str(value).strip().lower()
        try:
            return cls(text)
        except ValueError:
            return _LINK_RELATION_LEGACY.get(text)


#: Module-level legacy maps: enum class bodies must not carry plain dicts
#: because the enum metaclass resolves class attributes before instance
#: attribute lookup, which breaks ``cls._LEGACY``-style access on members.
_MEMORY_TYPE_LEGACY: dict[str, MemoryType] = {
    "episodic": MemoryType.EPISODE,
    "semantic": MemoryType.FACT,
    "procedural": MemoryType.LESSON,
    "autobiographical": MemoryType.EPISODE,
}

_LINK_RELATION_LEGACY: dict[str, LinkRelation] = {
    "causal": LinkRelation.CAUSES,
    "dependency": LinkRelation.SUPPORTS,
    "same_goal": LinkRelation.CO_OCCURS,
    "reference": LinkRelation.MENTIONS,
}


def _as_float(value: Any, default: float) -> float:
    """Coerce ``value`` to float, returning ``default`` when absent/invalid."""
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int) -> int:
    """Coerce ``value`` to int, returning ``default`` when absent/invalid."""
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class DecayState:
    """Freshness/usage bookkeeping that drives forgetting (Task 5).

    Args:
        last_access: Wall-clock time of the most recent access or reference
            (retrieval included -- diagnostic only, never a retention clock).
        last_confirmed: Wall-clock time of the last *reinforcement* (creation,
            explicit rewrite, promotion or a user confirmation).  Retention
            decay is anchored here; ``0.0`` marks a legacy record whose anchor
            falls back to ``last_access``.
        access_count: Confirmed uses -- how many *verified* outcomes this
            memory took part in.  Promotion, the stable-profile gate and the
            protection rule all read it, so retrieval alone never raises it.
        observations: Independent sightings (judge re-statements).  Recurrence
            is evidence of stability but never of correctness, so a sighting
            cannot raise confidence.
        retrieval_hits: How many times the memory was surfaced by recall.
            Relevance, not evidence: it is recorded for diagnostics and never
            promotes or strengthens a belief.
        confirmations: Outcomes that confirmed the memory (the turn that used
            it ended without a correction).  The promotion trigger.
        user_confirmations: Confirmations attributable to a real user outcome.
            Machine-run acceptance is audited separately and cannot promote a
            candidate or admit it to the stable profile.
        autonomy_confirmations: Confirmations produced by machine-initiated runs.
        contradictions: Outcomes that contradicted the memory (the user
            corrected the turn that used it).  One contradiction outweighs
            several confirmations by design.
        archived: Whether the memory has been archived (invisible to recall
            but still auditable).  Physical deletion is never performed.
        decay_score: Cached ``importance * freshness`` score.
    """

    last_access: float = field(default_factory=time.time)
    last_confirmed: float = 0.0
    access_count: int = 0
    observations: int = 0
    retrieval_hits: int = 0
    confirmations: int = 0
    user_confirmations: int = 0
    autonomy_confirmations: int = 0
    contradictions: int = 0
    archived: bool = False
    decay_score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict representation."""
        return {
            "last_access": self.last_access,
            "last_confirmed": self.last_confirmed,
            "access_count": self.access_count,
            "observations": self.observations,
            "retrieval_hits": self.retrieval_hits,
            "confirmations": self.confirmations,
            "user_confirmations": self.user_confirmations,
            "autonomy_confirmations": self.autonomy_confirmations,
            "contradictions": self.contradictions,
            "archived": self.archived,
            "decay_score": self.decay_score,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> DecayState:
        """Build a :class:`DecayState` from a dict (see :meth:`to_dict`).

        Legacy records carry a single ``access_count`` counter that conflated
        retrieval with evidence.  It is read as *confirmed uses* only when the
        split fields are absent, so older corpora keep their promotion history
        instead of silently resetting to zero.
        """
        data = data or {}
        has_split = any(
            key in data for key in ("retrieval_hits", "confirmations", "contradictions")
        )
        legacy_access = _as_int(data.get("access_count"), 0)
        confirmations = _as_int(
            data.get("confirmations"), legacy_access if not has_split else 0
        )
        return cls(
            last_access=_as_float(data.get("last_access"), time.time()),
            last_confirmed=_as_float(data.get("last_confirmed"), 0.0),
            access_count=legacy_access,
            observations=_as_int(data.get("observations"), 0),
            retrieval_hits=_as_int(data.get("retrieval_hits"), 0),
            confirmations=confirmations,
            user_confirmations=_as_int(
                data.get("user_confirmations"), confirmations
            ),
            autonomy_confirmations=_as_int(data.get("autonomy_confirmations"), 0),
            contradictions=_as_int(data.get("contradictions"), 0),
            archived=bool(data.get("archived", False)),
            decay_score=_as_float(data.get("decay_score"), 0.0),
        )


@dataclass
class MemoryLink:
    """An explicit, typed edge from one memory to another.

    Args:
        target_id: Id of the memory this edge points at.
        relation: One of :class:`LinkRelation` (``causes`` / ``contradicts``
            / ``refines`` / ``supersedes`` / ``supports`` / ``mentions`` /
            ``co_occurs``); free-form strings are tolerated.
        weight: Edge strength in ``[0.0, 1.0]`` (used by spreading activation).
        created_at: Wall-clock time the edge was created.
    """

    target_id: str
    relation: str = LinkRelation.MENTIONS.value
    weight: float = 1.0
    created_at: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        if isinstance(self.relation, Enum):
            self.relation = str(self.relation.value)
        else:
            self.relation = str(self.relation)
        # Canonicalise legacy relations at the schema boundary: every edge
        # that enters the store -- whatever its source -- reads as its new
        # semantic counterpart, so old and new edges are one graph.
        canonical = LinkRelation.canonical(self.relation)
        self.relation = canonical.value if canonical is not None else self.relation
        self.target_id = str(self.target_id)
        self.weight = _as_float(self.weight, 1.0)
        self.created_at = _as_float(self.created_at, time.time())

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict representation."""
        return {
            "target_id": self.target_id,
            "relation": self.relation,
            "weight": self.weight,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MemoryLink:
        """Build a :class:`MemoryLink` from a dict (see :meth:`to_dict`)."""
        return cls(
            target_id=str(data.get("target_id", "")),
            relation=data.get("relation", LinkRelation.MENTIONS.value),
            weight=_as_float(data.get("weight"), 1.0),
            created_at=_as_float(data.get("created_at"), time.time()),
        )


@dataclass
class MemoryEntry:
    """One memory, whatever its layer -- the unified entry schema.

    Args:
        content: The remembered statement.
        type: One of :class:`MemoryType` (stored as its string value).
        id: Stable unique id.
        created_at: Wall-clock time the memory was first seen.
        importance: Significance in ``[0.0, 1.0]``; raised on re-observation.
        confidence: Belief strength in ``[0.0, 1.0]``; raised by supportive
            outcomes and lowered by failures or contradictions.  Unlike
            ``importance`` it answers "how much do we believe this", not
            "how much does this matter".
        superseded_by: Id of the node that replaced this one (tombstone).
            Non-empty means the node lost a contradiction arbitration: it is
            invisible to recall but never physically deleted.
        links: Explicit typed edges to other memories.
        decay: Freshness/usage state (see :class:`DecayState`).
        version: Monotonic revision counter (bumped on every merge/promotion).
        source: Where the entry came from (``significance_judgment``,
            ``working_memory``, ...).
        source_refs: Provenance references (event ids, tool call ids, ...).
        detail_ref: Pointer into the verbatim detail layer, shaped as
            ``details/<type>.md#<id>``.  The node's ``content`` may be a
            truncated summary used for lexical math; the detail file carries
            the complete statement.  Empty means the node *is* the whole
            memory (legacy entries before the detail layer existed).
        metadata: Free-form extras (judge reasons, promotion reason, ...).
        project: Workspace scope the memory was learned in.  Empty means the
            belief is portable (user-level) and may be recalled everywhere;
            a non-empty value restricts recall to the matching workspace so a
            project convention cannot leak into another project.
    """

    content: str
    type: str = MemoryType.EPISODE.value
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created_at: float = field(default_factory=time.time)
    importance: float = 0.5
    confidence: float = 0.5
    superseded_by: str = ""
    links: list[MemoryLink] = field(default_factory=list)
    decay: DecayState = field(default_factory=DecayState)
    version: int = 1
    source: str = ""
    source_refs: list[str] = field(default_factory=list)
    detail_ref: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    project: str = ""

    def __post_init__(self) -> None:
        """Normalise loosely-typed inputs so the entry is always JSON-clean."""
        self.type = MemoryType.canonical(self.type).value
        if isinstance(self.decay, dict):
            self.decay = DecayState.from_dict(self.decay)
        elif not isinstance(self.decay, DecayState):
            self.decay = DecayState()
        normalised: list[MemoryLink] = []
        for link in self.links or []:
            if isinstance(link, MemoryLink):
                normalised.append(link)
            elif isinstance(link, dict):
                normalised.append(MemoryLink.from_dict(link))
        self.links = normalised
        self.id = str(self.id)
        self.created_at = _as_float(self.created_at, time.time())
        self.importance = _as_float(self.importance, 0.5)
        self.confidence = min(1.0, max(0.0, _as_float(self.confidence, 0.5)))
        self.superseded_by = str(self.superseded_by or "")
        self.version = _as_int(self.version, 1)
        self.source = str(self.source)
        self.source_refs = [str(r) for r in (self.source_refs or [])]
        self.detail_ref = str(self.detail_ref or "")
        self.metadata = dict(self.metadata or {})
        self.project = str(self.project or "")

    @property
    def memory_type(self) -> MemoryType:
        """The entry's layer as a :class:`MemoryType` (canonicalised)."""
        return MemoryType.canonical(self.type)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict representation."""
        return {
            "id": self.id,
            "type": self.type,
            "content": self.content,
            "created_at": self.created_at,
            "importance": self.importance,
            "confidence": self.confidence,
            "superseded_by": self.superseded_by,
            "links": [link.to_dict() for link in self.links],
            "decay": self.decay.to_dict(),
            "version": self.version,
            "source": self.source,
            "source_refs": list(self.source_refs),
            "detail_ref": self.detail_ref,
            "metadata": dict(self.metadata),
            "project": self.project,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MemoryEntry:
        """Build a :class:`MemoryEntry` from a dict (see :meth:`to_dict`)."""
        return cls(
            content=str(data.get("content", "")),
            type=data.get("type", MemoryType.EPISODE.value),
            id=str(data.get("id", "") or uuid.uuid4().hex),
            created_at=_as_float(data.get("created_at"), time.time()),
            importance=_as_float(data.get("importance"), 0.5),
            confidence=_as_float(data.get("confidence"), 0.5),
            superseded_by=str(data.get("superseded_by", "") or ""),
            links=list(data.get("links") or []),
            decay=data.get("decay") or DecayState(),
            version=_as_int(data.get("version"), 1),
            source=str(data.get("source", "")),
            source_refs=[str(r) for r in (data.get("source_refs") or [])],
            detail_ref=str(data.get("detail_ref", "") or ""),
            metadata=dict(data.get("metadata", {}) or {}),
            project=str(data.get("project", "") or ""),
        )


#: ---------------------------------------------------------------------
#: Commitment nodes (``MemoryType.COMMITMENT``) -- deadline metadata keys
#: and the pure-math notification schedule.  All arithmetic lives here so
#: the resident watcher only consumes decisions, never computes them.
#: ---------------------------------------------------------------------

#: Epoch-seconds deadline.  The only required commitment metadata key.
COMMITMENT_DEADLINE_KEY = "deadline_ts"
#: Lifecycle status: ``active`` until the user (or the agent) closes it out,
#: ``done`` / ``expired`` are terminal.  Repetition is tracked by the stage
#: counter, not by flipping the status back and forth.
COMMITMENT_STATUS_KEY = "commitment_status"
COMMITMENT_STATUS_ACTIVE = "active"
COMMITMENT_STATUS_DONE = "done"
COMMITMENT_STATUS_EXPIRED = "expired"
#: How many notifications have already fired (0 = none yet).
COMMITMENT_STAGE_KEY = "notify_stage"
#: Warn this many seconds before the deadline (notification #1).
COMMITMENT_REMIND_BEFORE_KEY = "remind_before"
#: Re-remind every this many seconds once the deadline has passed.
COMMITMENT_REMIND_REPEAT_KEY = "remind_repeat"
#: Total notification budget (default: one pre-deadline + one at deadline).
COMMITMENT_MAX_REMINDS_KEY = "max_reminds"

COMMITMENT_REMIND_BEFORE_DEFAULT = 86400.0
COMMITMENT_REMIND_REPEAT_DEFAULT = 86400.0
COMMITMENT_MAX_REMINDS_DEFAULT = 2

#: Terminal statuses -- a closed commitment never wakes again.
_TERMINAL_COMMITMENT_STATUSES = frozenset({COMMITMENT_STATUS_DONE, COMMITMENT_STATUS_EXPIRED})


def _commitment_fire_time(entry: MemoryEntry, stage: int) -> float | None:
    """Epoch time of the ``stage``-th notification (1-based); ``None`` if malformed.

    Notification #1 fires ``remind_before`` seconds ahead of the deadline;
    every later notification fires ``remind_repeat`` seconds after the
    previous one, anchored at the deadline.  Pure arithmetic on metadata.
    """
    meta = entry.metadata or {}
    deadline = _as_float(meta.get(COMMITMENT_DEADLINE_KEY), -1.0)
    if deadline <= 0.0:
        return None
    remind_before = max(0.0, _as_float(meta.get(COMMITMENT_REMIND_BEFORE_KEY), COMMITMENT_REMIND_BEFORE_DEFAULT))
    remind_repeat = max(0.0, _as_float(meta.get(COMMITMENT_REMIND_REPEAT_KEY), COMMITMENT_REMIND_REPEAT_DEFAULT))
    if stage <= 1:
        return deadline - remind_before
    return deadline + (stage - 2) * remind_repeat


def iter_due_commitments(
    entries: list[MemoryEntry] | tuple[MemoryEntry, ...],
    now: float,
) -> tuple[list[tuple[MemoryEntry, int]], list[str]]:
    """Split commitment entries into due-for-notification and expired.

    The single source of truth for "does this commitment need a wake right
    now" -- the watcher calls this, it never re-derives the schedule.

    Args:
        entries: Candidate memory entries (any types; non-commitments and
            superseded nodes are skipped).
        now: Current epoch seconds.

    Returns:
        ``(due, expired)`` where ``due`` is a list of ``(entry, next_stage)``
        pairs whose next notification time has arrived, and ``expired`` lists
        the ids of commitments whose notification budget is exhausted and
        whose last fire time has passed (candidates for terminal marking).
    """
    due: list[tuple[MemoryEntry, int]] = []
    expired: list[str] = []
    for entry in entries:
        if entry.memory_type is not MemoryType.COMMITMENT:
            continue
        if entry.superseded_by:
            continue
        meta = entry.metadata or {}
        status = str(meta.get(COMMITMENT_STATUS_KEY) or COMMITMENT_STATUS_ACTIVE)
        if status in _TERMINAL_COMMITMENT_STATUSES:
            continue
        stage = max(0, _as_int(meta.get(COMMITMENT_STAGE_KEY), 0))
        max_reminds = max(1, _as_int(meta.get(COMMITMENT_MAX_REMINDS_KEY), COMMITMENT_MAX_REMINDS_DEFAULT))
        last_fire = _commitment_fire_time(entry, max_reminds)
        if last_fire is None:
            continue
        next_stage = stage + 1
        if next_stage > max_reminds:
            if now >= last_fire:
                expired.append(entry.id)
            continue
        fire = _commitment_fire_time(entry, next_stage)
        if fire is not None and now >= fire:
            due.append((entry, next_stage))
    return due, expired
