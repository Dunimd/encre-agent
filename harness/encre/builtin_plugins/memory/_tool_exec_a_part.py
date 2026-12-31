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

__doc__ = """Read, update and search executors for the memory tools."""

from typing import Any

from encre.builtin_plugins.memory._tool_helpers_part import (
    _apply_entry_update,
    _entry_label,
    _entry_standing,
    _evidence_line,
    _get_memory_dir,
    _layer_store,
    _memory_types,
    _normalise_keywords,
    _recall_engine,
    _resolve_entry,
)


async def _memory_read_execute(**kwargs: Any) -> str:
    """Read one graph node with its full detail layer and metadata."""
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
        f"- type: {entry.type} | importance: {float(entry.importance):.2f} | confidence: {float(entry.confidence):.2f} | status: {status}",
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
                MemoryType,
            )

            if status_update not in (COMMITMENT_STATUS_DONE, COMMITMENT_STATUS_EXPIRED):
                return "Error: commitment_status must be 'done' or 'expired'."
            if str(old.type) != MemoryType.COMMITMENT.value:
                return "Error: commitment_status applies only to commitment nodes."
            store.update_metadata(old.id, {COMMITMENT_STATUS_KEY: status_update})
            return f"Commitment '{old.id}' marked {status_update}."

        content = str(kwargs.get("content", "") or "").strip()
        node_type = str(kwargs.get("type", "") or "").strip().lower()
        if node_type:
            valid_types = _memory_types()
            if node_type not in valid_types:
                return f"Unknown type '{node_type}'. Valid types: {', '.join(valid_types)}."
            if node_type != str(old.type):
                return "Error: a node's type cannot change in place; use memory_create for a node of the new type."

        significance: float | None = None
        if kwargs.get("significance") is not None:
            try:
                significance = max(0.0, min(1.0, float(kwargs.get("significance"))))
            except (TypeError, ValueError):
                return "Error: significance must be a number between 0.0 and 1.0."

        keywords: list[str] | None = None
        if kwargs.get("keywords") is not None:
            keywords = _normalise_keywords(kwargs.get("keywords")) or None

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
            " -- statement replaced, so the evidence ledger was reset: the new wording is provisional until outcomes confirm it"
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
    """Search the graph with lexical hits first and spreading activation second."""
    query = str(kwargs.get("query", "") or "").strip()
    if not query:
        return "Error: query is required."
    try:
        limit = max(1, int(kwargs.get("top_k", 5)))
    except (TypeError, ValueError):
        return "Error: top_k must be a positive integer."
    type_filter = str(kwargs.get("type", "") or "").strip().lower()
    include_faded = bool(kwargs.get("include_faded", False))

    canonical_type = ""
    if type_filter:
        valid_types = _memory_types()
        if type_filter not in valid_types:
            return f"Unknown type '{type_filter}'. Valid types: {', '.join(valid_types)}."
        canonical_type = type_filter

    mem_dir = _get_memory_dir()
    try:
        from encre.pluginapi.memory import memory_freshness_text

        store = _layer_store(mem_dir)
        # Re-ingest only on demand: the graph is the index, and re-scanning
        # every call made a simple lookup pay for a full directory walk.
        if bool(kwargs.get("refresh", False)):
            store.ingest_memory_dir(mem_dir)
        types = [canonical_type] if canonical_type else None
        direct = store.search(
            query,
            top_k=limit,
            types=types,
            include_archived=include_faded,
        )
        associated = _recall_engine(mem_dir).recall(
            query,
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
