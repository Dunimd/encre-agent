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


import hashlib
import time
from typing import Any
from encre.memdir._memdir_models import DecayState, MemoryEntry, MemoryType
from encre.memdir.semantic import WorkingMemory
from encre.storage.io import write_json

from ._layers_common import (
    ARCHIVE_DECAY_THRESHOLD as ARCHIVE_DECAY_THRESHOLD,
    DURABLE_MEMORY_TYPES as DURABLE_MEMORY_TYPES,
    FADE_CANDIDATE_CAP as FADE_CANDIDATE_CAP,
    SESSION_EPISODE_KEY as SESSION_EPISODE_KEY,
    _DAY_SECONDS as _DAY_SECONDS,
    _PROTECTED_MIN_CONFIDENCE as _PROTECTED_MIN_CONFIDENCE,
    _PROTECTED_MIN_CONFIRMATIONS as _PROTECTED_MIN_CONFIRMATIONS,
    _PROTECTED_ORIGINS as _PROTECTED_ORIGINS,
)
from ._layers_storage import decay_half_life_seconds as decay_half_life_seconds, retention_reference as retention_reference


class _MemoryLayerEntriesMixin:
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
        :meth:`_decay_score`, never a mutation.  Fading itself is the host's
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
        half-life, protected, durable) so the host can decide what to fade.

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

    @staticmethod
    def _ingest_entry_id(source: str) -> str:
        """Deterministic entry id for an ingested file, derived from ``source``."""
        return hashlib.sha256(source.encode("utf-8")).hexdigest()[:32]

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
