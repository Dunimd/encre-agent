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
import json
import time
from pathlib import Path
from typing import Any
from encre.kernel.services import get_store
from encre.memdir._memdir_models import DecayState, LinkRelation, MemoryEntry, MemoryType
from encre.memdir.semantic import SemanticMemorySearch
from encre.storage.io import read_json, read_jsonl_lines
from encre.storage.keys import storage_key

from ._layers_common import (
    SESSION_EPISODE_KEY as SESSION_EPISODE_KEY,
    SESSION_EPISODE_SOURCE_PREFIX as SESSION_EPISODE_SOURCE_PREFIX,
    _SESSION_MAX_CHARS as _SESSION_MAX_CHARS,
    _SESSION_MAX_CHARS_PER_MESSAGE as _SESSION_MAX_CHARS_PER_MESSAGE,
    _SESSION_MAX_MESSAGES as _SESSION_MAX_MESSAGES,
    _SESSION_SCAN_INTERVAL_S as _SESSION_SCAN_INTERVAL_S,
)
from ._layers_storage import MemorySearchHit as MemorySearchHit


class _MemoryLayerSearchMixin:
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
                searcher = SemanticMemorySearch(self._layers_key)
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
        if sessions_dir is not None:
            target = str(sessions_dir).replace("\\", "/")
        else:
            root_raw = self._root_key
            if Path(root_raw).is_absolute():
                target = str(Path(root_raw).parent / "sessions")
            else:
                parent = root_raw.rsplit("/", 1)[0] if "/" in root_raw else ""
                target = storage_key(parent, "sessions") if parent else "sessions"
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
        raw = str(session_dir).replace("\\", "/")
        if Path(raw).is_absolute():
            meta_key = f"{raw.rstrip('/')}/meta.json"
            events_key = f"{raw.rstrip('/')}/events.jsonl"
        else:
            meta_key = storage_key(raw, "meta.json")
            events_key = storage_key(raw, "events.jsonl")
        meta = read_json(meta_key, default=None)
        if isinstance(meta, dict):
            for key in ("title", "summary", "name", "description"):
                value = meta.get(key)
                if isinstance(value, str) and value.strip():
                    parts.append(value.strip()[:_SESSION_MAX_CHARS_PER_MESSAGE])
        taken = 0
        for line in read_jsonl_lines(events_key):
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

    def _persist_source(self, entry: MemoryEntry) -> None:
        """Persist an entry back to whichever layer currently holds it."""
        if self._is_buffered(entry.id):
            self._persist_buffer()
        else:
            self._persist_entry(entry)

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

    def buffer(self) -> list[MemoryEntry]:
        """A copy of the current short-term buffer."""
        with self._lock:
            return list(self._buffer)
