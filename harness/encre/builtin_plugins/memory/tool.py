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

"""Builtin memory tools -- native surface of the rewritten memory graph.

These tools speak the graph store's own primitives, nothing else:

- ``MemoryLayerStore.intake`` -- the judged-candidate write path; the only
  shape in which an experience may enter the graph.  A candidate starts in the
  short-term buffer and becomes durable only through confirmed outcomes or a
  second independent observation -- never through recall or a link.
- ``MemoryLayerStore.store`` / ``supersede`` / ``link`` / ``record_access`` --
  the direct write surface (arbitration, typed edges, decay feedback).
- ``RecallEngine.recall`` -- spreading-activation retrieval over the graph.

The human-editable memory directory (``MEMORY.md`` entrypoint plus ingested
``.md`` notes) is wired into the graph by the loop's ingestion pass; node
references are entry ids and ``md:<file>`` notes resolve too.  Unified notes
are writable through ``memory_update`` / ``memory_merge`` (routed through the
memory system's branch-preserving update path) so the model can consolidate
related memories into one detailed note without bypassing the graph.

Store binding: the production loop wires ONE ``MemoryLayerStore`` +
``RecallEngine`` per run (``LoopWiring._wire_memory_layers``), attaches the
store to the event backbone (the significance judge feeds it, the curator
evolves it every turn) and exposes both on the session.  These tools resolve
that session-bound store through the active loop and only fall back to
process-level singletons when no loop is active (headless use) -- a
tool-private store would split the memory graph in two.

Hardcoded builtin: previously shipped as the ``ea-tool-memory`` EA plugin;
inlined into the harness so the memory system prompt's mandated tools are
always present regardless of plugin state.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from encre.pluginapi.tools import build_tool
from encre.pluginapi.ui import ui_dict

# Memory tools are internal graph plumbing: they must never surface as chat
# cards.  Declaring it on the tool itself keeps the hide local to the tool,
# independent of the builtin UI catalog or plugin-ui sync timing.
_MEMORY_UI = ui_dict(icon="database", label="Memory", hidden=True).as_dict()


def _get_memory_dir() -> str:
    """Get the human-editable memory directory (ingestion target)."""
    from encre.pluginapi.memory import get_data_dir

    return str(get_data_dir() / "memory")


def _resolve_session() -> Any:
    """Resolve the active loop's session (``None`` when headless)."""
    try:
        from encre.pluginapi.runtime import _resolve_loop
    except ImportError:
        return None
    loop = _resolve_loop()
    if loop is None:
        return None
    return getattr(loop, "session", None)


# Process-level fallback singletons, used only when no loop (and therefore no
# session-bound store) is active.  Keyed by memory directory.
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
            from encre.improve.evolution.engine import get_shared_evolution_engine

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
            from encre.memdir.system import EncreMemorySystem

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
    return (
        f"- evidence: confirmed {confirmed} | contradicted {contradicted} | "
        f"retrieved {retrieved} (relevance only) | observed {observed}"
    )


def _entry_standing(entry: Any, long_term_ids: set[str]) -> str:
    """One-word lifecycle standing for a node (buffered/live/archived/...)."""
    if str(getattr(entry, "superseded_by", "") or ""):
        return "superseded"
    if bool(getattr(getattr(entry, "decay", None), "archived", False)):
        return "faded"
    if str(getattr(entry, "id", "")) not in long_term_ids:
        return "buffered"
    return "live"


def _new_candidate(
    content: str,
    significance: float,
    node_type: str,
    reason: str,
    keywords: list[str] | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> Any:
    """Build a judged candidate shaped exactly like the judge's output."""
    from encre.pluginapi.memory import MemoryCandidate

    session = _resolve_session()
    session_metadata = getattr(session, "metadata", None) or {}
    # A machine-initiated run (the Firmiana autonomy heartbeat) carries its origin
    # on the session face.  Propagate it so the node is classified
    # machine-generated downstream (protection, arbitration provenance,
    # rollback scoping) instead of masquerading as a user turn.
    machine_origin = str(session_metadata.get("origin") or "")
    metadata: dict[str, Any] = {
        "origin": machine_origin or "agent_tool",
        "full_content": content,
    }
    if machine_origin:
        metadata["machine_generated"] = True
        for _provenance_key in ("origin_run", "origin_plan", "origin_reason", "parent_session_id"):
            _provenance_value = session_metadata.get(_provenance_key)
            if _provenance_value:
                metadata[_provenance_key] = _provenance_value
    # Tag the origin turn so session rollback can purge this node later.
    # ``active_turn`` is the 1-based numbering the end-of-turn judge uses and
    # the rollback boundary compares against: tagging the raw ``turn_count``
    # (still the previous turn's count mid-turn) put these nodes one index
    # early, so the turn being rolled back kept its memory.
    tool_turn = getattr(session, "active_turn", None)
    if isinstance(tool_turn, int) and not isinstance(tool_turn, bool):
        metadata["turn"] = tool_turn
    if keywords:
        # Model-assisted tokenization channel: the curator forwards these to
        # refresh_lexicon, which admits each only after corpus validation.
        metadata["model_keywords"] = keywords
    if extra_metadata:
        metadata.update(extra_metadata)
    return MemoryCandidate(
        content=content,
        significance=significance,
        reasons=[reason] if reason else [],
        suggested_type=node_type,
        session_id=str(getattr(session, "id", "") or ""),
        metadata=metadata,
    )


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


async def _memory_create_execute(**kwargs: Any) -> str:
    """Memory create execute -- intake a candidate into the memory graph.

    Args:
        kwargs: Description of the kwargs parameter.
    """
    content = str(kwargs.get("content", "") or "").strip()
    if not content:
        return "Error: content is required."
    node_type = str(kwargs.get("type", "") or "episode").strip().lower()
    if node_type not in _memory_types():
        return f"Unknown type '{node_type}'. Valid types: {', '.join(_memory_types())}."
    try:
        significance = float(kwargs.get("significance", 0.5))
    except (TypeError, ValueError):
        significance = 0.5
    significance = max(0.0, min(1.0, significance))
    reason = str(kwargs.get("reason", "") or "").strip()
    # Commitment nodes carry a deadline: the resident watcher wakes on it.
    deadline_raw = str(kwargs.get("deadline", "") or "").strip()
    deadline_ts: float | None = None
    if deadline_raw:
        deadline_ts = _parse_deadline_ts(deadline_raw)
        if deadline_ts is None:
            return "Error: deadline must be an ISO 8601 timestamp (e.g. 2026-10-08T18:00:00)."
    if node_type == "commitment" and deadline_ts is None:
        return "Error: type 'commitment' requires a deadline (ISO 8601 timestamp)."
    # Accept keywords as a list OR a comma-separated string; hard-cap the
    # count so a runaway model cannot flood the lexicon.
    raw_keywords = kwargs.get("keywords")
    keywords: list[str] = []
    if isinstance(raw_keywords, str):
        keywords = [k.strip() for k in raw_keywords.split(",") if k.strip()]
    elif isinstance(raw_keywords, list | tuple):
        keywords = [str(k).strip() for k in raw_keywords if str(k).strip()]
    keywords = keywords[:8]

    extra_metadata: dict[str, Any] = {}
    if deadline_ts is not None:
        extra_metadata["deadline_ts"] = deadline_ts
        extra_metadata["commitment_status"] = "active"
        extra_metadata["notify_stage"] = 0

    mem_dir = _get_memory_dir()
    try:
        store = _layer_store(mem_dir)
        # Manual tool write: commit straight to long-term under the requested
        # type.  The intake similarity heuristic deduplicates the automatic
        # conversation stream; an explicit model instruction must never be
        # re-judged by it (no silent re-routing into another node or layer).
        entry = store.commit(
            _new_candidate(content, significance, node_type, reason, keywords, extra_metadata)
        )
        placement = (
            "committed to long-term memory as its own node (manual write skips similarity dedup)"
        )
        suffix = f", deadline: {deadline_raw}" if deadline_ts is not None else ""
        return (
            f"Memory node '{entry.id}' (type: {entry.type}, "
            f"importance: {float(entry.importance):.2f}{suffix}) {placement}."
        )
    except Exception as e:
        return f"Error creating memory: {e}"


async def _memory_read_execute(**kwargs: Any) -> str:
    """Memory read execute -- read one graph node with its full detail.

    Args:
        kwargs: Description of the kwargs parameter.
    """
    ref = str(kwargs.get("ref", "") or "").strip()
    if not ref:
        return "Error: ref is required."

    mem_dir = _get_memory_dir()
    try:
        store = _layer_store(mem_dir)
        entry = _resolve_entry(store, ref)
        if entry is None:
            return f"Memory node '{ref}' not found in the graph. Use memory_search to locate it."
    except Exception as e:
        return f"Error reading memory: {e}"

    try:
        detail = store.load_detail(entry)
    except Exception:
        detail = ""
    body = (detail or str(entry.content or "")).strip()

    long_term_ids = {e.id for e in store.long_term()}
    status = _entry_standing(entry, long_term_ids)
    if entry.superseded_by:
        winner = store.get(entry.superseded_by)
        status = f"superseded by {_entry_label(winner) if winner else entry.superseded_by}"
    elif status == "faded":
        reason = str((getattr(entry, "metadata", {}) or {}).get("archived_reason", "") or "")
        status = f"faded ({reason})" if reason else "faded"

    link_parts: list[str] = []
    for edge in entry.links:
        target = store.get(edge.target_id)
        label = _entry_label(target) if target is not None else edge.target_id
        link_parts.append(f"{edge.relation} -> {label}")

    lines = [
        f"Memory node {_entry_label(entry)} ({entry.id})",
        f"- type: {entry.type} | importance: {float(entry.importance):.2f} | "
        f"confidence: {float(entry.confidence):.2f} | status: {status}",
        _evidence_line(entry),
    ]
    if link_parts:
        lines.append(f"- links: {'; '.join(link_parts)}")
    lines.append("")
    lines.append(body if body else "(empty node)")
    return "\n".join(lines)


async def _memory_update_execute(**kwargs: Any) -> str:
    """Memory update execute -- edit a node in place.

    The graph keeps exactly one mutation path:
    :meth:`MemoryLayerStore.update_entry` rewrites the node (stamping a
    ``previous_content_hash`` audit trail) so a correction is immediate
    instead of paying for a fresh candidate and supersede round-trip.
    Contradiction arbitration stays on ``memory_link(relation="supersedes")``.

    Args:
        kwargs: ``ref`` plus any of ``content`` / ``significance`` /
            ``keywords`` / ``commitment_status``.
    """
    ref = str(kwargs.get("ref", "") or "").strip()
    if not ref:
        return "Error: ref is required."

    mem_dir = _get_memory_dir()
    try:
        store = _layer_store(mem_dir)
        old = _resolve_entry(store, ref)
        if old is None:
            return f"Memory node '{ref}' not found in the graph. Use memory_search to locate it."

        # Lifecycle transitions (commitments): a status flip is metadata, not
        # a content correction -- the node keeps its identity.
        status_update = str(kwargs.get("commitment_status", "") or "").strip().lower()
        if status_update:
            from encre.pluginapi.memory import (
                COMMITMENT_STATUS_DONE,
                COMMITMENT_STATUS_EXPIRED,
                COMMITMENT_STATUS_KEY,
            )

            if status_update not in (COMMITMENT_STATUS_DONE, COMMITMENT_STATUS_EXPIRED):
                return "Error: commitment_status must be 'done' or 'expired'."
            if old.memory_type.value != "commitment":
                return "Error: commitment_status applies only to commitment nodes."
            store.update_metadata(old.id, {COMMITMENT_STATUS_KEY: status_update})
            return f"Commitment '{old.id}' marked {status_update}."

        content = str(kwargs.get("content", "") or "").strip()
        node_type = str(kwargs.get("type", "") or "").strip().lower()
        if node_type:
            if node_type not in _memory_types():
                return f"Unknown type '{node_type}'. Valid types: {', '.join(_memory_types())}."
            if node_type != str(old.type):
                return (
                    "Error: a node's type cannot change in place; "
                    "use memory_create for a node of the new type."
                )

        significance: float | None = None
        if kwargs.get("significance") is not None:
            try:
                significance = float(kwargs.get("significance"))
            except (TypeError, ValueError):
                significance = None
            if significance is not None:
                significance = max(0.0, min(1.0, significance))

        raw_keywords = kwargs.get("keywords")
        keywords: list[str] | None = None
        if isinstance(raw_keywords, str):
            keywords = [k.strip() for k in raw_keywords.split(",") if k.strip()]
        elif isinstance(raw_keywords, list | tuple):
            keywords = [str(k).strip() for k in raw_keywords if str(k).strip()]

        if not content and significance is None and not keywords:
            return "Error: provide content, significance or keywords to update."

        updated = _apply_entry_update(
            store,
            old,
            content=content or None,
            significance=significance,
            keywords=keywords,
        )
        if updated is None:
            return f"Error: node '{old.id}' could not be updated (it may be protected or faded)."
        rewritten = bool(content) and content != str(old.content)
        reset = (
            " -- statement replaced, so the evidence ledger was reset: the new "
            "wording is provisional until outcomes confirm it"
            if rewritten
            else ""
        )
        return (
            f"Node '{updated.id}' updated in place "
            f"(type: {updated.type}, importance: {float(updated.importance):.2f}, "
            f"version: {updated.version}){reset}."
        )
    except Exception as e:
        return f"Error updating memory: {e}"


async def _memory_search_execute(**kwargs: Any) -> str:
    """Memory search execute -- spreading-activation recall over the graph.

    Args:
        kwargs: Description of the kwargs parameter.
    """
    query = kwargs.get("query", "")
    top_k = kwargs.get("top_k", 5)
    type_filter = str(kwargs.get("type", "") or "").strip().lower()
    include_faded = bool(kwargs.get("include_faded", False))

    canonical_type = ""
    if type_filter:
        if type_filter not in _memory_types():
            return f"Unknown type '{type_filter}'. Valid types: {', '.join(_memory_types())}."
        canonical_type = type_filter

    mem_dir = _get_memory_dir()
    try:
        from encre.pluginapi.memory import memory_freshness_text

        store = _layer_store(mem_dir)
        # Re-ingest only on demand: the graph is the index, and re-scanning
        # every call made a simple lookup pay for a full directory walk.
        if bool(kwargs.get("refresh", False)):
            store.ingest_memory_dir(mem_dir)
        limit = max(1, int(top_k))
        types = [canonical_type] if canonical_type else None
        direct = store.search(
            str(query),
            top_k=limit,
            types=types,
            include_archived=include_faded,
        )
        associated = _recall_engine(mem_dir).recall(
            str(query),
            top_k=limit,
            record_access=True,
            include_archived=include_faded,
        )
        hits: list[Any] = []
        seen: set[str] = set()
        for hit in list(direct) + list(associated):
            entry = hit.entry
            if entry.id in seen:
                continue
            if canonical_type and str(entry.type) != canonical_type:
                continue
            seen.add(entry.id)
            hits.append(hit)
            if len(hits) >= limit:
                break
    except Exception as e:
        return f"Error searching memories: {e}"

    if not hits:
        return f"No memories found matching '{query}'."

    lines: list[str] = [f"Memory search results for '{query}':", ""]
    long_term_ids = {e.id for e in _layer_store(mem_dir).long_term()}
    for i, hit in enumerate(hits, 1):
        entry = hit.entry
        freshness = memory_freshness_text(float(entry.created_at) * 1000.0)
        hops = int(getattr(hit, "hops", 0) or 0)
        via_links = getattr(hit, "via_links", None) or []
        spread = f", spread via {len(via_links)} link(s) from a direct match" if hops > 0 else ""
        standing = _entry_standing(entry, long_term_ids)
        decay = getattr(entry, "decay", None)
        contradicted = int(getattr(decay, "contradictions", 0) or 0)
        confirmed = int(getattr(decay, "confirmations", 0) or 0)
        evidence = f", confirmed x{confirmed}" if confirmed else ""
        if contradicted:
            evidence += f", contradicted x{contradicted}"
        lines.append(
            f"{i}. {_entry_label(entry)} [{entry.id}] (type: {entry.type}, "
            f"score: {hit.score:.2f}, confidence: {float(entry.confidence):.2f}, "
            f"{standing}{evidence}, {freshness}{spread})"
        )
        content = (getattr(hit, "detail_text", "") or entry.content or "").strip()
        if content:
            lines.append(f"   {content[:200]}")
        lines.append("")
    return "\n".join(lines)


async def _memory_link_execute(**kwargs: Any) -> str:
    """Memory link execute -- wire a typed edge between two graph nodes.

    Args:
        kwargs: Description of the kwargs parameter.
    """
    source = kwargs.get("source", "")
    target = kwargs.get("target", "")
    weight = kwargs.get("weight", 1.0)

    from encre.pluginapi.memory import LinkRelation

    raw_relation = str(kwargs.get("relation", "")).strip().lower()
    try:
        relation = LinkRelation(raw_relation).value
    except ValueError:
        return (
            f"Unknown relation '{raw_relation}'. Valid relations: {', '.join(_link_relations())}."
        )
    try:
        weight = max(0.0, min(2.0, float(weight)))
    except (TypeError, ValueError):
        weight = 1.0

    mem_dir = _get_memory_dir()
    try:
        store = _layer_store(mem_dir)
        src = _resolve_entry(store, source)
        if src is None:
            return (
                f"Source memory '{source}' not found in the graph. Use memory_search to locate it."
            )
        tgt = _resolve_entry(store, target)
        if tgt is None:
            return (
                f"Target memory '{target}' not found in the graph. Use memory_search to locate it."
            )

        # Supersede is arbitration, not a plain edge: the loser is faded by
        # lineage (kept for audit, hidden from recall) and the winner gains the
        # supersedes edge, so lineage stays traversable.  The loser also takes
        # a *contradiction* in its evidence ledger: being replaced is exactly
        # the outcome that says the old belief was wrong, and leaving the
        # counter untouched would let a repeatedly-superseded node keep the
        # clean record its predecessors disproved.
        if relation == "supersedes":
            contradicted = store.record_access(tgt.id, kind="contradict") is not None
            if not store.supersede(tgt.id, src.id):
                return f"Error: target memory '{target}' could not be superseded."
            penalty = " (contradiction recorded)" if contradicted else ""
            return (
                f"'{_entry_label(tgt)}' was superseded by '{_entry_label(src)}' "
                f"(faded by lineage, hidden from recall, kept for audit){penalty}."
            )

        store.link(src.id, tgt.id, relation, weight=weight)
        return (
            f"Linked '{_entry_label(src)}' --[{relation}]--> "
            f"'{_entry_label(tgt)}' (weight: {weight:.2f})."
        )
    except Exception as e:
        return f"Error linking memories: {e}"


async def _memory_status_execute(**kwargs: Any) -> str:
    """Memory status execute -- introspect the memory graph.

    Args:
        kwargs: Description of the kwargs parameter.
    """
    del kwargs  # no parameters; kept for a uniform execute signature
    mem_dir = _get_memory_dir()
    try:
        store = _layer_store(mem_dir)
        visible = store.visible_entries()
        buffered = [e for e in store.buffer() if not e.decay.archived]
        faded = store.archived()
        all_entries = list(store.long_term()) + list(store.buffer())
    except Exception as e:
        return f"Error reading memory status: {e}"

    by_type: dict[str, int] = {}
    for entry in visible:
        by_type[str(entry.type)] = by_type.get(str(entry.type), 0) + 1
    total_links = sum(len(entry.links) for entry in visible)
    superseded = sum(1 for entry in all_entries if entry.superseded_by)
    confidences = [float(entry.confidence) for entry in visible if entry.confidence]
    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
    evidence = store.evidence()
    awaited = sum(
        1
        for entry in buffered
        if int(getattr(getattr(entry, "decay", None), "confirmations", 0) or 0) > 0
    )
    rate = float(evidence.get("confirmation_rate", 0.0) or 0.0)

    lines = [
        "Memory graph status:",
        f"- Active nodes: {len(visible)} (by type: "
        + (", ".join(f"{k}={v}" for k, v in sorted(by_type.items())) or "none")
        + ")",
        f"- Buffered candidates (not yet promoted): {len(buffered)}"
        f" ({awaited} with at least one confirmed outcome)",
        f"- Faded (hidden from recall, preserved on disk): {len(faded)}",
        f"- Superseded (faded by lineage, audit only): {superseded}",
        f"- Typed edges: {total_links}; mean confidence: {mean_conf:.2f}",
    ]
    lines.append("Outcome evidence (the only signal that moves belief):")
    lines.append(
        f"- confirmed {int(evidence.get('confirmations', 0) or 0)} | "
        f"contradicted {int(evidence.get('contradictions', 0) or 0)} | "
        f"confirmation rate {rate:.2f}"
    )
    lines.append(
        f"- retrievals {int(evidence.get('retrieval_hits', 0) or 0)} "
        "(relevance only -- a high retrieval count against a low confirmation "
        "rate means the graph is being surfaced more than it is being proved)"
    )
    return "\n".join(lines)


async def _memory_profile_execute(**kwargs: Any) -> str:
    """Memory profile execute.

    Args:
        kwargs: Description of the kwargs parameter.
    """
    field = kwargs.get("field", "")
    value = kwargs.get("value")
    confidence = float(kwargs.get("confidence", 0.7))

    from encre.pluginapi.memory import build_profile_system, get_data_dir

    mem_dir = str(get_data_dir() / "memory")
    ps = build_profile_system(mem_dir)
    ps.load()

    if value is not None:
        if not field:
            return "Error: field is required when updating."
        valid_fields = {
            "expertise_level",
            "domain",
            "formality",
            "detail_preference",
            "tone",
            "response_style",
            "testing_preference",
            "learning_style",
            "error_tolerance",
            "os",
            "editor",
            "name",
            "language_preference",
            "timezone",
            "preferred_languages",
            "preferred_frameworks",
            "skill_levels",
            "common_goals",
        }
        if field not in valid_fields:
            return f"Unknown field '{field}'. Valid fields: {', '.join(sorted(valid_fields))}"
        try:
            ps.update_field(field, value, confidence=confidence)
            return f"Profile field '{field}' updated to '{value}' (confidence: {confidence:.2f})."
        except Exception as e:
            return f"Error updating profile: {e}"

    # Query mode
    data = ps.get_data()
    if field:
        if field not in data or not data[field]:
            return f"Profile field '{field}' is not set."
        conf = data.get("confidence", {}).get(field, 0)
        val = data[field]
        if isinstance(val, list):
            val = ", ".join(val)
        elif isinstance(val, dict):
            val = ", ".join(f"{k}: {v}" for k, v in val.items())
        return f"{field}: {val} (confidence: {conf:.2f})"

    # Full profile dump
    lines: list[str] = ["## User Profile", ""]
    sections = {
        "Basic": ["name", "language_preference", "timezone", "expertise_level", "domain"],
        "Communication": ["formality", "detail_preference", "tone", "response_style"],
        "Technical": [
            "preferred_languages",
            "preferred_frameworks",
            "skill_levels",
            "os",
            "editor",
        ],
        "Behavioral": ["testing_preference", "learning_style", "error_tolerance", "common_goals"],
    }
    has_any = False
    for section_name, fields in sections.items():
        section_parts: list[str] = []
        for f in fields:
            val = data.get(f)
            if val and val != "" and val != [] and val != {}:
                conf = data.get("confidence", {}).get(f, 0)
                display = val
                if isinstance(val, list):
                    display = ", ".join(val)
                elif isinstance(val, dict):
                    display = ", ".join(f"{k}: {v}" for k, v in val.items())
                section_parts.append(f"  - {f}: {display} (conf: {conf:.2f})")
                has_any = True
        if section_parts:
            lines.append(f"### {section_name}")
            lines.extend(section_parts)
            lines.append("")
    if not has_any:
        return "User profile is empty. It builds over time as interactions accumulate."
    return "\n".join(lines)


def _ref_list(raw: Any) -> list[str]:
    """Normalise a ref argument (string or sequence) into a flat id list."""
    if isinstance(raw, list | tuple):
        return [str(item).strip() for item in raw if str(item).strip()]
    return [part.strip() for part in str(raw or "").split(",") if part.strip()]


async def _memory_fade_execute(**kwargs: Any) -> str:
    """Memory fade execute -- fade nodes out of recall without deleting them.

    Fading is the graph's only retirement primitive: memory is never deleted,
    only faded.  The record and its lineage stay on disk while the node drops
    out of active recall and graph views, and ``action="restore"`` brings it
    back.

    Args:
        kwargs: ``refs`` (comma separated or list), optional ``action``
            (``fade`` default, or ``restore``) and ``reason``.
    """
    refs = _ref_list(kwargs.get("refs") or kwargs.get("ref"))
    if not refs:
        return "Error: refs is required (comma separated or a list)."
    action = str(kwargs.get("action", "fade") or "fade").strip().lower()
    if action not in ("fade", "restore"):
        return "Error: action must be 'fade' or 'restore'."
    reason = str(kwargs.get("reason", "") or "").strip()
    try:
        store = _layer_store(_get_memory_dir())
        if action == "fade":
            visible_count = len(store.visible_entries())
            if len(refs) > 20:
                return "Error: too many refs for one fade call; fade in smaller batches."
            if visible_count >= 2 and len(refs) > max(1, int(visible_count * 0.8)):
                return (
                    "Error: refusing to fade more than 80% of visible memory in "
                    "one call; fade selectively or use the memory panel."
                )
        lines: list[str] = []
        done = 0
        for ref in refs:
            entry = _resolve_entry(store, ref)
            if entry is None:
                lines.append(f"- {ref}: not found")
                continue
            if action == "fade":
                if store.archive_entry(entry.id, reason or "memory_fade"):
                    done += 1
                    lines.append(f"- {entry.id}: faded (preserved; restore with action=restore)")
                else:
                    lines.append(f"- {entry.id}: protected, not faded")
            elif store.restore_entry(entry.id, reason or "memory_fade"):
                done += 1
                lines.append(f"- {entry.id}: restored")
            else:
                lines.append(f"- {entry.id}: restore failed")
        verb = "faded" if action == "fade" else "restored"
        return f"{done}/{len(refs)} node(s) {verb}.\n" + "\n".join(lines)
    except Exception as e:
        return f"Error fading memory: {e}"


async def _memory_merge_execute(**kwargs: Any) -> str:
    """Memory merge execute -- fold duplicate nodes into one survivor.

    The target keeps its identity; every source is faded by lineage through
    ``supersede`` (never deleted) so the lineage stays traversable and the
    merge stays auditable.  When ``content`` is given it replaces the target statement and
    the evidence ledger resets, because a merged sentence must earn its
    confidence again instead of inheriting the sources' authority.

    Args:
        kwargs: ``target`` ref, ``sources`` refs (comma separated or list),
            optional ``content`` and ``keywords``.
    """
    target_ref = str(kwargs.get("target") or kwargs.get("target_ref") or "").strip()
    source_refs = _ref_list(kwargs.get("sources") or kwargs.get("source_refs"))
    if not target_ref:
        return "Error: target is required."
    if not source_refs:
        return "Error: sources is required (comma separated or a list)."
    content = str(kwargs.get("content", "") or "").strip()
    raw_keywords = kwargs.get("keywords")
    keywords: list[str] | None = None
    if isinstance(raw_keywords, str):
        keywords = [k.strip() for k in raw_keywords.split(",") if k.strip()]
    elif isinstance(raw_keywords, list | tuple):
        keywords = [str(k).strip() for k in raw_keywords if str(k).strip()]
    try:
        store = _layer_store(_get_memory_dir())
        target = _resolve_entry(store, target_ref)
        if target is None:
            return f"Memory node '{target_ref}' not found. Use memory_search to locate it."
        rewritten = False
        if content or keywords:
            updated = _apply_entry_update(
                store,
                target,
                content=content or None,
                keywords=keywords or None,
            )
            if updated is None:
                return f"Error: node '{target.id}' could not be updated (protected or faded)."
            rewritten = bool(content) and content != str(target.content)
        merged: list[str] = []
        failed: list[str] = []
        loader = getattr(store, "load_detail", None)

        def _full_text(entry: Any) -> str:
            text = str(getattr(entry, "content", "") or "")
            if callable(loader):
                try:
                    loaded = str(loader(entry) or "")
                except Exception:
                    loaded = ""
                if loaded.strip():
                    text = loaded
            return text

        merged_text = content or _full_text(target)
        try:
            from encre.memdir.judgment import _lexicon_tokenize
        except Exception:
            def _lexicon_tokenize(text: str) -> list[str]:
                return str(text).split()
        target_tokens = set(_lexicon_tokenize(merged_text))
        for ref in source_refs:
            source = _resolve_entry(store, ref)
            if source is None:
                failed.append(f"{ref}: not found")
                continue
            if source.id == target.id:
                failed.append(f"{source.id}: same as target")
                continue
            # Do not retire a source that carries a detail the survivor lacks:
            # a merge must preserve every fact, not hide the source behind a
            # lossy summary.  The caller can pass `content` covering all facts.
            source_tokens = set(_lexicon_tokenize(_full_text(source)))
            if source_tokens and target_tokens:
                overlap = len(source_tokens & target_tokens) / len(source_tokens)
                if overlap < 0.7:
                    failed.append(
                        f"{source.id}: carries details not in target; "
                        "pass content preserving every fact"
                    )
                    continue
            if store.supersede(source.id, target.id):
                merged.append(source.id)
            else:
                failed.append(f"{source.id}: protected or already retired")
        reset = (
            " -- merged statement replaced, so the evidence ledger was reset" if rewritten else ""
        )
        parts = [
            f"Merged {len(merged)} node(s) into '{target.id}'{reset}.",
        ]
        if merged:
            parts.append("Folded: " + ", ".join(merged))
        if failed:
            parts.append("Skipped: " + "; ".join(failed))
        return "\n".join(parts)
    except Exception as e:
        return f"Error merging memory: {e}"


memory_create_tool = build_tool(
    name="memory_create",
    ui=_MEMORY_UI,
    description=(
        "Create a durable memory node in the persistent memory graph. A manual "
        "write commits straight to long-term memory under the requested type "
        "(it bypasses the intake similarity heuristic, so the node is not "
        "silently re-routed); consolidation may merge it later through the "
        "curator's reviewable path. Memory is never deleted, only faded: use "
        "memory_fade to hide a node from recall while preserving its record. "
        "Use this to record durable facts, user preferences, decisions, "
        "lessons learned, or episodes that future sessions should recall. "
        "Use type=commitment when the user commits to doing something by a "
        "deadline or asks to be reminded -- record WHAT was promised and pass "
        "`deadline` (ISO 8601); the resident watcher wakes on it "
        "automatically. "
        "Do NOT use this for ephemeral scratch data (use todo/task tools) or "
        "to correct an existing memory in place (use memory_update). "
        "To consolidate related memories into a unified detailed note, update "
        "the md:<name>.md ref directly (the note file is rewritten and re-indexed). "
        "Tips: search first (memory_search) to avoid duplicates; `type` "
        "classifies the node for richer recall (fact/preference/decision/"
        "lesson/entity/episode/commitment); `significance` (0.0-1.0) sets how "
        "much this matters and raises its resistance to decay; `reason` "
        "records why this is worth remembering; `keywords` lists the key "
        "terms (full names, fixed phrases) so the tokenizer keeps them whole. "
        "Pitfalls: the store applies its own write-time math (confidence, "
        "decay, dedup, arbitration) to whatever you write; links and recall "
        "never promote or strengthen a node. Node ids are the primary handle "
        "-- use the id echoed in the result for memory_read/memory_link."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "content": {
                "type": "string",
                "description": "The memory statement, written as a refined standalone sentence.",
            },
            "type": {
                "type": "string",
                "enum": [
                    "fact",
                    "preference",
                    "decision",
                    "lesson",
                    "entity",
                    "episode",
                    "commitment",
                ],
                "description": (
                    "Graph node classification; defaults to episode. Use "
                    "commitment for promises/deadlines the user should be "
                    "woken about (requires `deadline`)."
                ),
            },
            "deadline": {
                "type": "string",
                "description": (
                    "ISO 8601 deadline (e.g. 2026-10-08T18:00:00, or with "
                    "timezone 2026-10-08T18:00:00+08:00). Required for "
                    "type=commitment."
                ),
            },
            "significance": {
                "type": "number",
                "description": (
                    "How much this matters, 0.0-1.0; drives decay resistance "
                    "(it does not promote the node -- outcomes do); defaults to 0.5."
                ),
            },
            "reason": {
                "type": "string",
                "description": "Why this memory is worth keeping (stored as provenance).",
            },
            "keywords": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Key terms this memory is about -- names, subjects, fixed "
                    "phrases (e.g. a person's full name that segmentation might "
                    "shred). Each is admitted to the statistical tokenizer only "
                    "after corpus validation; at most 8 are kept."
                ),
            },
        },
        "required": ["content"],
    },
    execute=_memory_create_execute,
    intents=["general", "coding"],
    category="memory",
    semantic_type="write",
    is_destructive=True,
)

memory_read_tool = build_tool(
    name="memory_read",
    ui=_MEMORY_UI,
    description=(
        "Read one memory-graph node in full: metadata (type, importance, "
        "confidence, lifecycle standing, evidence ledger, links) plus its "
        "verbatim detail layer. "
        "Use this when you already have a node id (echoed by every memory "
        "tool) and want the complete node. "
        "Do NOT use this to discover memories by meaning (use memory_search) "
        "or to inspect the user profile (use memory_profile). "
        "Tips: notes the user edited by hand can be referenced as filenames "
        "too -- they enter the graph through ingestion. "
        "Pitfalls: faded and superseded nodes are preserved for audit; use "
        "memory_fade action=restore to bring a faded node back."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "ref": {
                "type": "string",
                "description": "Node id, or a filename of an ingested user note (e.g. 'topic.md').",
            },
        },
        "required": ["ref"],
    },
    execute=_memory_read_execute,
    intents=["general", "coding", "research"],
    category="memory",
    semantic_type="read",
    is_concurrency_safe=lambda _: True,
    is_readonly=True,
)

memory_update_tool = build_tool(
    name="memory_update",
    ui=_MEMORY_UI,
    description=(
        "Edit an existing memory node in place: content, importance and "
        "keywords are rewritten on the same node, with the previous content "
        "hash kept as an audit stamp. The node keeps its id, so every link "
        "that points at it stays valid. Replacing the statement resets the "
        "node's evidence ledger -- the corrected sentence is provisional until "
        "outcomes confirm it, because belief earned by the old wording must not "
        "carry over. "
        "Use this to correct or refresh an existing memory immediately. "
        "For commitment nodes, pass only `ref` + `commitment_status` to "
        "close one out (done/expired) without touching its content. "
        "Do NOT use this to add a new memory (use memory_create) or to "
        "record a relation between two existing nodes (use memory_link); "
        'contradiction arbitration is `memory_link(relation="supersedes")`. '
        "Tips: omit fields you do not want to change; `type` must match the "
        "existing node; pass an ingested note as md:<name>.md to rewrite that "
        "unified note file with consolidated details (the file is rewritten and "
        "re-indexed; old revisions stay in the layer log). "
        "Pitfalls: ordinary protected nodes (human directives) refuse rewrites; "
        "only md: memory notes are writable through this path."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "ref": {
                "type": "string",
                "description": "Node id (or ingested-note filename) of the memory to replace.",
            },
            "content": {
                "type": "string",
                "description": "The corrected memory statement.",
            },
            "commitment_status": {
                "type": "string",
                "enum": ["done", "expired"],
                "description": (
                    "Close a commitment node (mark finished or expired) by id "
                    "without superseding it. When set, `content` is not required."
                ),
            },
            "type": {
                "type": "string",
                "enum": [
                    "fact",
                    "preference",
                    "decision",
                    "lesson",
                    "entity",
                    "episode",
                    "commitment",
                ],
                "description": (
                    "Optional; must match the existing node's type "
                    "(type changes require memory_create)."
                ),
            },
            "significance": {
                "type": "number",
                "description": "New importance, 0.0-1.0; omit to keep the current value.",
            },
            "keywords": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Replacement key terms (at most 8); omit to keep the current ones.",
            },
        },
        "required": ["ref"],
    },
    execute=_memory_update_execute,
    intents=["general", "coding"],
    category="memory",
    semantic_type="write",
    is_destructive=True,
)

memory_search_tool = build_tool(
    name="memory_search",
    ui=_MEMORY_UI,
    description=(
        "Search the persistent memory graph and return the most relevant "
        "nodes for the query. Direct lexical hits are returned first, then "
        "associative activation spreads along the graph's typed links "
        "(causes/contradicts/refines/supersedes/supports/mentions/co_occurs), "
        "so recalling one memory pulls in the cluster it belongs to. "
        "Use this when you need to recall a memory by meaning rather than by "
        "node id, e.g. 'what does the user prefer for testing?' -- and "
        "always before creating a new memory to avoid duplicates. "
        "Do NOT use this when you already know the node id (use memory_read) "
        "or for structured user profile fields (use memory_profile). "
        "Tips: write the query as a natural-language question for best "
        "recall; raise `top_k` to broaden the result set; narrow with `type` "
        "(fact/preference/decision/lesson/entity/episode) or pass "
        "`include_faded` to reach faded nodes; hits are annotated with "
        "freshness, node confidence, lifecycle standing (live/buffered/"
        "faded/superseded), the evidence ledger, and the link path when "
        "they were reached by spreading rather than a direct match. "
        "Pitfalls: a search records a *retrieval* only -- being relevant to "
        "your query neither strengthens a memory nor promotes a buffered "
        "candidate, so spamming queries gains nothing but noise. What makes "
        "a memory durable is a turn outcome: it was used and the user did "
        "not correct it. Very generic queries can surface many similar "
        "memories; narrow the wording or reduce `top_k` to focus results."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Natural-language query used to find relevant memories.",
            },
            "top_k": {
                "type": "integer",
                "description": "Maximum number of results to return; defaults to 5.",
            },
            "type": {
                "type": "string",
                "enum": [
                    "fact",
                    "preference",
                    "decision",
                    "lesson",
                    "entity",
                    "episode",
                    "commitment",
                ],
                "description": "Restrict results to one graph node type; omitted means all types.",
            },
            "include_faded": {
                "type": "boolean",
                "description": (
                    "Include faded nodes (hidden from recall by default but "
                    "preserved on disk); defaults to false."
                ),
            },
            "refresh": {
                "type": "boolean",
                "description": (
                    "Re-ingest the memory directory before searching (picks up "
                    "externally edited user notes); defaults to false because "
                    "the graph is already indexed."
                ),
            },
        },
        "required": ["query"],
    },
    execute=_memory_search_execute,
    intents=["general", "coding", "research"],
    category="memory",
    semantic_type="search",
    is_concurrency_safe=lambda _: True,
    is_readonly=True,
)

memory_link_tool = build_tool(
    name="memory_link",
    ui=_MEMORY_UI,
    description=(
        "Wire a typed edge between two memory-graph nodes, by node id (or "
        "ingested-note filename). This shapes the associative recall "
        "surface: links are the paths spreading activation travels, so a "
        "linked cluster is recalled together. `supersedes` is special -- it "
        "arbitrates contradictions: the target is faded by lineage (kept for "
        "audit, hidden from recall) and the source becomes the live "
        "replacement; nothing is deleted. "
        "Use this to record causal chains (causes), supporting evidence "
        "(supports), refinements (refines), corrections (supersedes), or "
        "plain associations (mentions). "
        "Do NOT use it to duplicate structural links the system already "
        "maintains (co_occurs wiring) or to link memories that do not exist "
        "yet -- create them first. "
        "Tips: node ids are echoed by every memory tool; `weight` (0.0-2.0) "
        "scales edge strength for recall spreading. Links never promote a "
        "buffered node or strengthen belief. "
        "Pitfalls: supersedes hides the loser from normal recall while "
        "keeping it in the lineage, and records a contradiction against it, "
        "so the evidence ledger shows the old belief was wrong; edges are not deduplicated "
        "across relations -- linking the same pair twice with different "
        "relations creates two edges."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "source": {
                "type": "string",
                "description": "Node id (or ingested-note filename) the edge starts from.",
            },
            "relation": {
                "type": "string",
                "enum": [
                    "causes",
                    "contradicts",
                    "refines",
                    "supersedes",
                    "supports",
                    "mentions",
                    "co_occurs",
                ],
                "description": (
                    "Edge relation; 'supersedes' fades the target by lineage (contradiction arbitration, never deleted)."
                ),
            },
            "target": {
                "type": "string",
                "description": "Node id (or ingested-note filename) the edge points to.",
            },
            "weight": {
                "type": "number",
                "description": "Edge strength for recall spreading, 0.0-2.0; defaults to 1.0.",
            },
        },
        "required": ["source", "relation", "target"],
    },
    execute=_memory_link_execute,
    intents=["general", "coding"],
    category="memory",
    semantic_type="write",
    is_destructive=True,
)

memory_status_tool = build_tool(
    name="memory_status",
    ui=_MEMORY_UI,
    description=(
        "Introspect the memory graph: active node counts by type, buffered "
        "candidates awaiting promotion, faded nodes (hidden from recall but "
        "preserved), superseded lineage nodes, edge totals, mean node "
        "confidence, and the outcome evidence ledger (confirmed vs "
        "contradicted vs merely retrieved). "
        "Use this to check memory health before/after large memory work, to "
        "find out whether the buffer is hoarding candidates that never get "
        "confirmed, or to explain why a memory is not being recalled (it may "
        "be faded or superseded). "
        "Do NOT use it to list individual memories (use memory_search) or to "
        "read one memory's content (use memory_read). "
        "Tips: run it once before bulk memory_link sessions to see what "
        "exists; a buffered candidate becomes durable only through confirmed "
        "outcomes or a second independent observation -- linking does not "
        "promote it. "
        "Pitfalls: counts reflect the session-bound graph store; externally "
        "edited user notes appear only after the next ingestion pass."
    ),
    input_schema={"type": "object", "properties": {}},
    execute=_memory_status_execute,
    intents=["general", "coding"],
    category="memory",
    semantic_type="read",
    is_concurrency_safe=lambda _: True,
    is_readonly=True,
)

memory_profile_tool = build_tool(
    name="memory_profile",
    ui=_MEMORY_UI,
    description=(
        "Read or update the user profile -- structured observations about the user "
        "(expertise, communication style, preferences, OS, editor, etc.) stored as "
        "_profile.md inside the unified memory system.\n\n"
        "Use this to tailor responses to the user (query) or to record a new "
        "observation (update).\n"
        "Do NOT use this for free-form memories (use memory_create/update) or for "
        "one-off facts that do not belong in the profile.\n"
        "Tips: query with no args to dump the whole profile; pass field+value to "
        "record an observation, optionally with a confidence score.\n"
        "Pitfalls: profile fields are a fixed enumeration -- see the `field` enum "
        "description for the supported set."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "field": {
                "type": "string",
                "description": (
                    "Profile field to query or update. Valid fields: "
                    "expertise_level, domain, formality, detail_preference, "
                    "tone, response_style, testing_preference, learning_style, "
                    "error_tolerance, os, editor, name, language_preference, "
                    "timezone, preferred_languages, preferred_frameworks, "
                    "skill_levels, common_goals"
                ),
            },
            "value": {
                "type": "string",
                "description": (
                    "If set, updates the field with this value. If omitted, "
                    "queries the field (or all fields if field is also omitted)."
                ),
            },
            "confidence": {
                "type": "number",
                "description": (
                    "Confidence in the observation, from 0.0 to 1.0; only "
                    "used when updating. Defaults to 0.7."
                ),
            },
        },
    },
    execute=_memory_profile_execute,
    intents=["general", "coding", "research"],
    category="memory",
    semantic_type="read",
    is_concurrency_safe=lambda _: True,
    is_readonly=lambda args: args.get("value") is None,
)

memory_fade_tool = build_tool(
    name="memory_fade",
    ui=_MEMORY_UI,
    description=(
        "Fade memory nodes out of active recall, or restore them. Memory is never "
        "deleted, only faded: the record and its lineage stay on disk while the node "
        "drops out of recall and graph views.\n\n"
        "Use this to fade noise, stale candidates or duplicates already folded with "
        "memory_merge. Fading is reversible: action=restore returns the node.\n"
        "Do NOT use it to correct a statement (use memory_update) or to contradict one "
        "(use memory_link with relation=supersedes).\n"
        "Tips: pass several refs at once; human-protected nodes are refused.\n"
        "Pitfalls: fading hides the node from recall immediately, so confirm the ref "
        "with memory_search first."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "refs": {
                "type": "string",
                "description": (
                    "One entry id, or several separated by commas. Sources of ingested "
                    "notes may also be referenced as md:<file>."
                ),
            },
            "action": {
                "type": "string",
                "enum": ["fade", "restore"],
                "description": "fade (default) hides nodes from active recall; restore brings them back.",
            },
            "reason": {
                "type": "string",
                "description": "Optional audit note stored with the fade.",
            },
        },
        "required": ["refs"],
    },
    execute=_memory_fade_execute,
    intents=["general", "coding", "research"],
    category="memory",
    semantic_type="write",
    is_concurrency_safe=lambda _: False,
    is_readonly=False,
)

memory_merge_tool = build_tool(
    name="memory_merge",
    ui=_MEMORY_UI,
    description=(
        "Fold duplicate memory nodes into one surviving node, keeping the lineage.\n\n"
        "The target keeps its identity; every source is faded by lineage with a "
        "supersedes edge (never deleted), so the merge stays auditable and reversible. "
        "Pass content to replace the target statement with a merged wording.\n"
        "Do NOT use it to correct a single node (use memory_update) or to link related "
        "but distinct memories (use memory_link).\n"
        "Tips: prefer the node with the strongest evidence as target; list every "
        "duplicate in sources in one call.\n"
        "Pitfalls: a merged statement resets the target's evidence ledger -- the new "
        "wording is provisional until outcomes confirm it."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "target": {
                "type": "string",
                "description": (
                    "Entry id (or md:<name>.md note) of the node that survives the merge."
                ),
            },
            "sources": {
                "type": "string",
                "description": "Entry ids folded into the target, comma separated.",
            },
            "content": {
                "type": "string",
                "description": "Optional merged wording that replaces the target statement.",
            },
            "keywords": {
                "type": "string",
                "description": "Optional comma-separated keywords for the merged statement.",
            },
        },
        "required": ["target", "sources"],
    },
    execute=_memory_merge_execute,
    intents=["general", "coding", "research"],
    category="memory",
    semantic_type="write",
    is_concurrency_safe=lambda _: False,
    is_readonly=False,
)
