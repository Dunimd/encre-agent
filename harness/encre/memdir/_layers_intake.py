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


import time
from enum import Enum
from typing import Any
from encre.memdir._memdir_models import (
    COMMITMENT_DEADLINE_KEY,
    COMMITMENT_MAX_REMINDS_KEY,
    COMMITMENT_REMIND_BEFORE_KEY,
    COMMITMENT_REMIND_REPEAT_KEY,
    COMMITMENT_STAGE_KEY,
    COMMITMENT_STATUS_KEY,
    DecayState,
    LinkRelation,
    MemoryEntry,
    MemoryLink,
    MemoryType,
    _as_float,
)
from encre.memdir.judgment import MemoryCandidate

from ._layers_common import (
    CONFIDENCE_BUMP as CONFIDENCE_BUMP,
    CONTRADICTION_PENALTY as CONTRADICTION_PENALTY,
    IMPORTANCE_BUMP as IMPORTANCE_BUMP,
    IMPORTANCE_PENALTY as IMPORTANCE_PENALTY,
    PROMOTION_CONFIRMATION_THRESHOLD as PROMOTION_CONFIRMATION_THRESHOLD,
    PROMOTION_OBSERVATION_SESSIONS as PROMOTION_OBSERVATION_SESSIONS,
    PROVISIONAL_CONFIDENCE as PROVISIONAL_CONFIDENCE,
    RETIRE_CONFIDENCE as RETIRE_CONFIDENCE,
    RETIRE_CONTRADICTIONS as RETIRE_CONTRADICTIONS,
    logger as logger,
)
from ._layers_storage import (
    _is_machine_entry as _is_machine_entry,
    _is_machine_metadata as _is_machine_metadata,
    decay_half_life_seconds as decay_half_life_seconds,
    retention_reference as retention_reference,
)


class _MemoryLayerIntakeMixin:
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
            logger.debug("ignoring blank candidate")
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
        # Commitment scheduling metadata rides through with the candidate so a
        # manually created commitment is visible to the resident watcher.
        for commitment_key in (
            COMMITMENT_DEADLINE_KEY,
            COMMITMENT_STATUS_KEY,
            COMMITMENT_STAGE_KEY,
            COMMITMENT_REMIND_BEFORE_KEY,
            COMMITMENT_REMIND_REPEAT_KEY,
            COMMITMENT_MAX_REMINDS_KEY,
        ):
            if commitment_key in (candidate.metadata or {}):
                metadata[commitment_key] = candidate.metadata[commitment_key]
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
        sentence -- are the host's job through ``memory_merge`` /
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
