# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

__doc__ = """Shared helpers for the built-in memory-graph tools."""

from pathlib import Path
from typing import Any


_MAX_MEMORY_KEYWORDS = 8


def _get_memory_dir() -> str:
    """Get the human-editable memory namespace (ingestion target)."""
    from encre.pluginapi.storage import storage_key

    return storage_key("memory")


def _resolve_session() -> Any:
    """Resolve the active loop's session (``None`` when headless)."""
    from encre.pluginapi.runtime import resolve_loop

    loop = resolve_loop()
    if loop is None:
        return None
    return getattr(loop, "session", None)


_LAYER_STORES: dict[str, Any] = {}


_RECALL_ENGINES: dict[str, Any] = {}


def _layer_store(mem_dir: str):
    """Return the active session's ``MemoryLayerStore`` (fallback: singleton).

    The session-bound store is the one the loop's curator evolves and the
    significance judge feeds -- using anything else would fork the memory
    graph, so it always wins when present.
    """
    store = getattr(_resolve_session(), "memory_layers", None)
    if store is not None:
        return store
    store = _LAYER_STORES.get(mem_dir)
    if store is None:
        try:
            from encre.pluginapi.memory import get_shared_evolution_engine

            store = get_shared_evolution_engine().memory_layers
            if mem_dir:
                store.ingest_memory_dir(mem_dir)
        except Exception:
            from encre.pluginapi.memory import MemoryLayerStore

            store = MemoryLayerStore()
            store.ingest_memory_dir(mem_dir)
        _LAYER_STORES[mem_dir] = store
    return store


def _recall_engine(mem_dir: str):
    """Return the active session's ``RecallEngine`` (fallback: singleton)."""
    engine = getattr(_resolve_session(), "recall_engine", None)
    if engine is not None:
        return engine
    engine = _RECALL_ENGINES.get(mem_dir)
    if engine is None:
        from encre.pluginapi.memory import RecallEngine

        # record_access=True records a *retrieval* only.  A search proves the
        # node is relevant to the query, not that it is right: it bumps the
        # retrieval counter and never promotes a buffered candidate or moves
        # belief.  Promotion and confidence come from turn outcomes alone.
        engine = RecallEngine(_layer_store(mem_dir), record_access=True)
        _RECALL_ENGINES[mem_dir] = engine
    return engine


def _memory_types() -> list[str]:
    """Canonical graph node types (the working scratchpad is not writable)."""
    from encre.pluginapi.memory import MemoryType

    return [t.value for t in MemoryType if t.value != "working"]


def _default_memory_type() -> str:
    """Default node type for manual memory creation."""
    from encre.pluginapi.memory import MemoryType

    return MemoryType.EPISODE.value


def _normalise_keywords(raw: Any) -> list[str]:
    """Normalise keyword input to a bounded, de-duplicated list.

    Accepts a comma-separated string or a sequence. Case-insensitive
    duplicates are removed while preserving the caller's order.
    """
    if isinstance(raw, str):
        parts = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, list | tuple | set):
        parts = [str(item).strip() for item in raw]
    else:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for part in parts:
        if not part:
            continue
        key = part.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(part)
        if len(result) >= _MAX_MEMORY_KEYWORDS:
            break
    return result


def _link_relations() -> list[str]:
    """Canonical typed-edge relations."""
    from encre.pluginapi.memory import LinkRelation

    return [r.value for r in LinkRelation]


def _resolve_entry(store: Any, ref: str) -> Any:
    """Resolve a model-facing reference into a graph node.

    Node ids are the primary handle (every write result echoes one).  Sources
    of ingested user notes (``md:<filename>`` or the bare filename) resolve
    as well, since those notes are part of the graph after ingestion.
    """
    ref = str(ref or "").strip()
    if not ref:
        return None
    direct = store.get(ref)
    if direct is None:
        # Tool-created nodes may still sit in the short-term buffer; the
        # long-term-only ``get`` never sees them.
        direct = next((e for e in store.buffer() if e.id == ref), None)
    if direct is not None:
        return direct
    source = ref if ref.startswith("md:") else f"md:{ref}"
    for pool in (store.long_term(), store.buffer()):
        for entry in pool:
            if entry.source == source or entry.source == f"md:{ref}.md":
                return entry
    return None


def _apply_entry_update(
    store: Any,
    entry: Any,
    *,
    content: str | None = None,
    significance: float | None = None,
    keywords: list[str] | None = None,
) -> Any:
    """Update a node, writing md notes through to their file as well.

    Human notes (``source="md:<file>"``) are protected from automatic decay
    but the model may still consolidate related memories into the unified
    note via memory_update/memory_merge; the file is rewritten through the
    secure store and the layer entry is updated with force so the change is
    both visible in the note and indexed in the graph.
    """
    source = str(getattr(entry, "source", "") or "")
    if source.startswith("md:"):
        path = str((getattr(entry, "metadata", None) or {}).get("path") or "")
        if content is not None:
            if not path:
                return None
            from encre.pluginapi.memory import EncreMemorySystem

            memory_dir = str(Path(path).parent)
            system = EncreMemorySystem(memory_dir)
            system.update_memory(Path(path).name, content)
        return store.update_entry(
            entry.id,
            content=content,
            importance=significance,
            keywords=keywords,
            force=True,
        )
    return store.update_entry(
        entry.id,
        content=content,
        importance=significance,
        keywords=keywords,
    )


def _entry_label(entry: Any) -> str:
    """Human-facing label for a graph node (source file when ingested)."""
    source = str(entry.source or "")
    if source.startswith("md:"):
        return source[3:]
    return entry.id


def _evidence_line(entry: Any) -> str:
    """Render one node's evidence ledger (retrieval vs. outcome)."""
    decay = getattr(entry, "decay", None)
    confirmed = int(getattr(decay, "confirmations", 0) or 0)
    contradicted = int(getattr(decay, "contradictions", 0) or 0)
    retrieved = int(getattr(decay, "retrieval_hits", 0) or 0)
    observed = int(getattr(decay, "observations", 0) or 0)
    return f"- evidence: confirmed {confirmed} | contradicted {contradicted} | retrieved {retrieved} (relevance only) | observed {observed}"


def _entry_standing(entry: Any, long_term_ids: set[str]) -> str:
    """One-word lifecycle standing for a node (buffered/live/archived/...)."""
    if str(getattr(entry, "superseded_by", "") or ""):
        return "superseded"
    if bool(getattr(getattr(entry, "decay", None), "archived", False)):
        return "faded"
    if str(getattr(entry, "id", "")) not in long_term_ids:
        return "buffered"
    return "live"


def _parse_deadline_ts(raw: Any) -> float | None:
    """Parse an ISO 8601 deadline into epoch seconds; ``None`` when invalid.

    Naive datetimes are interpreted in the local timezone; a trailing ``Z``
    is normalised for pre-3.11 ``datetime.fromisoformat``.
    """
    from datetime import datetime

    text = str(raw or "").strip().replace("Z", "+00:00")
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed.timestamp()
