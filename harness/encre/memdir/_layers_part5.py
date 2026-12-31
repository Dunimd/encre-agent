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
from pathlib import Path
from typing import Any
from encre.memdir._memdir_models import MemoryEntry, MemoryType
from encre.memdir.judgment import MemoryCandidate
from encre.storage.io import local_path, read_text, write_text
from encre.storage.keys import storage_key

from ._layers_common import (
    INGESTED_MEMORY_IMPORTANCE as INGESTED_MEMORY_IMPORTANCE,
    INGEST_CONTENT_HASH_KEY as INGEST_CONTENT_HASH_KEY,
    _FRONTMATTER_BLOCK_RE as _FRONTMATTER_BLOCK_RE,
    logger as logger,
)


class _MemoryLayerStore_Part5:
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
            target = self._join(self._root_key, "_graph.md")
            if text != read_text(target, default=""):
                write_text(target, text)
            return text
        except Exception:
            logger.warning(
                "markdown projection failed",
                exc_info=True,
            )
            return ""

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

        if directory is not None:
            raw = str(directory).replace("\\", "/")
            target_key = raw.rstrip("/") if Path(raw).is_absolute() else storage_key(raw)
        else:
            target_key = self._root_key
        local = local_path(target_key)
        if local is None or not local.is_dir():
            return 0

        facade = EncreMemorySystem(str(local))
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
    def _memory_file_content(file_path: str, description: str | None) -> str:
        """Return the retrievable content of one memory file.

        The file is read through the storage seam ``encre.storage.io``, so an encrypted memory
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

    def attach(self, bus: Any) -> None:
        """Subscribe to ``memory_candidate`` events and intake them.

        Wired through ``SubscriptionRegistry`` (``Action.OBSERVE``) and bound
        strictly to *bus*.  Idempotent per bus instance, and defensive: a
        malformed payload or a failing intake is logged, never raised into
        the publisher.
        """
        if bus is None or id(bus) in self._attached:
            return
        from encre.triggers import get_shared_registry

        try:
            registry = get_shared_registry()
            token = registry.subscribe_kinds(
                owner="memdir.layers",
                kinds="memory_candidate",
                handler=self._on_candidate_event,
                bus=bus,
                name=f"memory_layer_store:{id(self):x}:{id(bus):x}",
            )
            self._reg_subs[id(bus)] = token
            self._attached.add(id(bus))
        except Exception:
            logger.warning("failed to subscribe to bus", exc_info=True)

    def detach(self, bus: Any | None = None) -> None:
        """Detach from one bus (or all attached buses) via SubscriptionRegistry."""
        from encre.triggers import get_shared_registry

        registry = get_shared_registry()
        targets = list(self._attached) if bus is None else [id(bus)]
        for bid in targets:
            token = self._reg_subs.pop(bid, None)
            if token is not None:
                registry.unregister(token)
            self._attached.discard(bid)

    def _on_candidate_event(self, event: Any) -> None:
        """Bus observer: convert a ``memory_candidate`` event into an intake."""
        try:
            payload = getattr(event, "payload", None)
            if not isinstance(payload, dict):
                return
            self.intake(MemoryCandidate.from_dict(payload))
        except Exception:
            logger.warning("candidate intake failed", exc_info=True)
