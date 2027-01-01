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


import contextlib
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any
from encre.kernel.services import get_store
from encre.memdir._memdir_models import MemoryEntry, MemoryType
from encre.memdir.judgment import MemoryCandidate
from encre.memdir.semantic import MemoryConsolidator, SemanticMemorySearch
from encre.storage.io import (
    append_jsonl,
    delete_stored,
    key_exists,
    local_path,
    read_json,
    read_jsonl,
    read_text,
    rename_stored,
    write_json,
    write_text,
)
from encre.storage.keys import storage_key

from ._layers_common import (
    DECAY_HALF_LIFE_SECONDS as DECAY_HALF_LIFE_SECONDS,
    DECAY_HALF_LIVES as DECAY_HALF_LIVES,
    DEFAULT_BUFFER_CAPACITY as DEFAULT_BUFFER_CAPACITY,
    DEFAULT_BUFFER_TTL_SECONDS as DEFAULT_BUFFER_TTL_SECONDS,
    LAYER_COMPACTION_MIN_LINES as LAYER_COMPACTION_MIN_LINES,
    LAYER_COMPACTION_RATIO as LAYER_COMPACTION_RATIO,
    _MACHINE_ORIGINS as _MACHINE_ORIGINS,
    _active_project as _active_project,
    logger as logger,
)


@contextlib.contextmanager
def project_scope(project: str) -> Iterator[None]:
    """Scope memory recall and intake to ``project`` for the current task."""
    token = _active_project.set(str(project or ""))
    try:
        yield
    finally:
        _active_project.reset(token)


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


def _is_machine_metadata(metadata: dict[str, Any] | None) -> bool:
    data = metadata or {}
    return bool(data.get("machine_generated")) or str(data.get("origin") or "") in _MACHINE_ORIGINS


def _is_machine_entry(entry: Any) -> bool:
    return _is_machine_metadata(getattr(entry, "metadata", None))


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


class _MemoryLayerStorageMixin:
    def __init__(
        self,
        root: str | Path | None = None,
        *,
        consolidator: MemoryConsolidator | None = None,
        buffer_capacity: int = DEFAULT_BUFFER_CAPACITY,
        buffer_ttl: float = DEFAULT_BUFFER_TTL_SECONDS,
        project: str = "",
    ) -> None:
        if root is None:
            self._root_key = "memory"
        else:
            raw = str(root).replace("\\", "/")
            if Path(raw).is_absolute():
                self._root_key = raw.rstrip("/")
            else:
                self._root_key = storage_key(raw)
        self._project = str(project or "")
        self._layers_key = self._join(self._root_key, "layers")
        # Verbatim detail layer (hippocampal-trace analog): the graph nodes
        # carry summaries for lexical math; this namespace carries the full
        # statements as human-editable markdown, one file per type.
        self._details_key = self._join(self._root_key, "details")
        self._consolidator = consolidator or MemoryConsolidator(self._layers_key)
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
        self._reg_subs: dict[int, Any] = {}
        #: One lexical index per recall shape (all entries / episodes only / ...).
        #: The value pairs the pool snapshot with the searcher, so any graph
        #: write invalidates only the shapes whose pool actually changed.
        self._search_cache: dict[tuple[Any, ...], tuple[tuple[Any, ...], SemanticMemorySearch]] = {}
        #: Session-transcript ingestion bookkeeping (signature + throttle).
        self._session_signature: dict[str, list[int | None]] | None = None
        self._session_last_scan = 0.0
        self.reload()

    @staticmethod
    def _join(base: str, *parts: str) -> str:
        raw = str(base).replace("\\", "/")
        if Path(raw).is_absolute():
            return "/".join([raw.rstrip("/"), *parts])
        return storage_key(raw, *parts)

    def _local_or_key_path(self, key: str) -> Path:
        resolved = local_path(key)
        return resolved if resolved is not None else Path(key)

    @property
    def root(self) -> Path:
        """The local backing directory when the host store is local."""
        return self._local_or_key_path(self._root_key)

    @property
    def layers_dir(self) -> Path:
        """The local backing directory holding the per-layer files."""
        return self._local_or_key_path(self._layers_key)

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

    def _type_path(self, memory_type: Any) -> str:
        """Logical key of the JSONL file backing one durable layer."""
        return self._join(self._layers_key, f"{self._coerce_type(memory_type).value}.jsonl")

    @property
    def _buffer_path(self) -> str:
        return self._join(self._layers_key, "_short_term.json")

    @property
    def _working_path(self) -> str:
        return self._join(self._layers_key, "working.json")

    def _detail_path(self, memory_type: Any) -> str:
        """Logical key of the detail markdown file backing one durable layer."""
        return self._join(self._details_key, f"{self._coerce_type(memory_type).value}.md")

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
        entry.detail_ref = f"details/{Path(path).name}#{entry.id}"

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
        document = read_text(self._join(self._details_key, file_name))
        body = ""
        if document:
            body = self._split_sections(document).get(anchor, "") or ""
        source = str(entry.source or "")
        if source.startswith("md:"):
            file_body = self._memory_file_content(
                self._join(self._root_key, source[3:]), None
            )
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
        documents: dict[str, dict[str, str]] = {}
        sources: dict[str, str] = {}
        result: dict[str, str] = {}
        for entry in entries:
            anchor = str(entry.id)
            ref = entry.detail_ref or f"details/{entry.memory_type.value}.md"
            file_name = Path(ref.split("#", 1)[0]).name
            path = self._join(self._details_key, file_name)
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
                    file_body = self._memory_file_content(
                        self._join(self._root_key, source[3:]), None
                    )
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
                        logger.warning("skipping malformed entry", exc_info=True)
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
        store = get_store()
        for memory_type in self.LONG_TERM_TYPES:
            path = self._type_path(memory_type)
            info = store.object_info(path)
            size = int(getattr(info, "size", 0) or 0) if info is not None else 0
            if size > 0 and self._layer_revisions.get(memory_type.value, 0) == 0:
                broken.append(memory_type.value)
        info = store.object_info(self._buffer_path)
        buffer_size = int(getattr(info, "size", 0) or 0) if info is not None else 0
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
                    logger.warning("skipping malformed buffer entry", exc_info=True)
        return entries

    def _persist_buffer(self) -> None:
        """Rewrite the short-term buffer document (encrypted, atomic overwrite)."""
        if not self._buffer and not key_exists(self._buffer_path):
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
        if not key_exists(path):
            return False
        if not entries:
            # An empty in-memory layer next to a non-empty ledger means the load
            # produced nothing (unreadable rows, a partially written file, or a
            # store that has not loaded yet).  Rewriting the file here would
            # replace every persisted revision with an empty document -- the
            # exact way a populated graph turns into an empty one after restart.
            # Keep the ledger until a successful load provides live entries.
            logger.warning(
                "skip compaction of %s: no live nodes loaded",
                Path(path).name,
            )
            return False
        temp_key = f"{path}.compact"
        try:
            if key_exists(temp_key):
                delete_stored(temp_key)
            for entry in entries:
                append_jsonl(temp_key, entry.to_dict())
            rename_stored(temp_key, path)
        except Exception:
            logger.warning(
                "layer compaction failed for %s",
                Path(path).name,
                exc_info=True,
            )
            return False
        self._layer_revisions[memory_type.value] = len(entries)
        logger.info(
            "compacted %s to %d live node(s)",
            Path(path).name,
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
            legacy_path = self._join(self._layers_key, f"{legacy_name}.jsonl")
            if not key_exists(legacy_path):
                continue
            try:
                records = read_jsonl(legacy_path)
            except Exception:
                logger.warning(
                    "failed to read legacy layer file %s",
                    Path(legacy_path).name,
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
                        "skipping malformed legacy entry",
                        exc_info=True,
                    )
                    continue
                append_jsonl(self._type_path(target_type), entry.to_dict())
                migrated += 1
            try:
                delete_stored(legacy_path)
            except Exception:
                logger.warning(
                    "failed to remove legacy layer file %s",
                    Path(legacy_path).name,
                    exc_info=True,
                )
            if migrated:
                logger.info(
                    "migrated %d entries from %s to %s",
                    migrated,
                    Path(legacy_path).name,
                    target_type.value,
                )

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
            logger.debug("ignoring blank commit")
            return MemoryEntry(content="", source="memory_tool")
        with self._lock:
            now = time.time()
            entry = self._entry_from_candidate(candidate, now)
            self._promote(entry, now, reason="manual")
            return entry
