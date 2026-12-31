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

__doc__ = """Link, status, profile, fade and merge executors for the memory tools."""

from typing import Any

from encre.builtin_plugins.memory._tool_helpers_part import (
    _apply_entry_update,
    _entry_label,
    _get_memory_dir,
    _layer_store,
    _link_relations,
    _normalise_keywords,
    _resolve_entry,
)


async def _memory_link_execute(**kwargs: Any) -> str:
    """Wire a typed edge between two graph nodes."""
    source = str(kwargs.get("source", "") or "").strip()
    target = str(kwargs.get("target", "") or "").strip()
    if not source or not target:
        return "Error: source and target are required."
    weight = kwargs.get("weight", 1.0)

    from encre.pluginapi.memory import LinkRelation

    raw_relation = str(kwargs.get("relation", "")).strip().lower()
    try:
        relation = LinkRelation(raw_relation).value
    except ValueError:
        return f"Unknown relation '{raw_relation}'. Valid relations: {', '.join(_link_relations())}."
    try:
        weight = max(0.0, min(2.0, float(weight)))
    except (TypeError, ValueError):
        weight = 1.0

    mem_dir = _get_memory_dir()
    try:
        store = _layer_store(mem_dir)
        src = _resolve_entry(store, source)
        if src is None:
            return f"Source memory '{source}' not found in the graph. Use memory_search to locate it."
        tgt = _resolve_entry(store, target)
        if tgt is None:
            return f"Target memory '{target}' not found in the graph. Use memory_search to locate it."

        # Supersede is arbitration, not a plain edge: the loser is faded by
        # lineage (kept for audit, hidden from recall) and the winner gains the
        # supersedes edge, so lineage stays traversable.  The loser also takes
        # a *contradiction* in its evidence ledger: being replaced is exactly
        # the outcome that says the old belief was wrong, and leaving the
        # counter untouched would let a repeatedly-superseded node keep the
        # clean record its predecessors disproved.
        if relation == LinkRelation.SUPERSEDES.value:
            contradicted = store.record_access(tgt.id, kind="contradict") is not None
            if not store.supersede(tgt.id, src.id):
                return f"Error: target memory '{target}' could not be superseded."
            penalty = " (contradiction recorded)" if contradicted else ""
            return (
                f"'{_entry_label(tgt)}' was superseded by '{_entry_label(src)}' "
                f"(faded by lineage, hidden from recall, kept for audit){penalty}."
            )

        store.link(src.id, tgt.id, relation, weight=weight)
        return f"Linked '{_entry_label(src)}' --[{relation}]--> '{_entry_label(tgt)}' (weight: {weight:.2f})."
    except Exception as e:
        return f"Error linking memories: {e}"


async def _memory_status_execute(**kwargs: Any) -> str:
    """Introspect the memory graph."""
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
    awaited = sum(1 for entry in buffered if int(getattr(getattr(entry, "decay", None), "confirmations", 0) or 0) > 0)
    rate = float(evidence.get("confirmation_rate", 0.0) or 0.0)

    lines = [
        "Memory graph status:",
        f"- Active nodes: {len(visible)} (by type: " + (", ".join(f"{k}={v}" for k, v in sorted(by_type.items())) or "none") + ")",
        f"- Buffered candidates (not yet promoted): {len(buffered)} ({awaited} with at least one confirmed outcome)",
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


def _profile_fields(ps: Any) -> list[str]:
    """Read the editable field list advertised by the active profile system."""
    getter = getattr(ps, "available_fields", None)
    if not callable(getter):
        return []
    try:
        return [str(name) for name in getter()]
    except Exception:
        return []


def _format_profile_value(value: Any) -> str:
    """Render a profile value for tool output."""
    if isinstance(value, list | tuple):
        return ", ".join(str(item) for item in value)
    if isinstance(value, dict):
        return ", ".join(f"{key}: {item}" for key, item in value.items())
    return str(value)


def _profile_confidence(data: dict[str, Any], field: str) -> float:
    """Read one field's confidence without trusting stored types."""
    raw = (data.get("confidence") or {}).get(field, 0.0)
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 0.0


async def _memory_profile_execute(**kwargs: Any) -> str:
    """Query or update the structured user profile."""
    field = str(kwargs.get("field", "") or "").strip()
    value = kwargs.get("value")
    try:
        confidence = float(kwargs.get("confidence", 0.7))
    except (TypeError, ValueError):
        return "Error: confidence must be a number between 0.0 and 1.0."
    if not 0.0 <= confidence <= 1.0:
        return "Error: confidence must be a number between 0.0 and 1.0."

    from encre.pluginapi.memory import build_profile_system

    try:
        ps = build_profile_system(_get_memory_dir())
        ps.load()
        valid_fields = _profile_fields(ps)
    except Exception as e:
        return f"Error reading profile: {e}"
    if not valid_fields:
        return "Error: profile system does not expose editable fields."

    if value is not None:
        if not field:
            return "Error: field is required when updating."
        if field not in valid_fields:
            return f"Unknown field '{field}'. Valid fields: {', '.join(valid_fields)}"
        try:
            ps.update_field(field, value, confidence=confidence)
        except Exception as e:
            return f"Error updating profile: {e}"
        display = _format_profile_value(value)
        return f"Profile field '{field}' updated to '{display}' (confidence: {confidence:.2f})."

    try:
        data = ps.get_data()
    except Exception as e:
        return f"Error reading profile: {e}"
    if not isinstance(data, dict):
        return "Error reading profile: invalid profile payload."

    if field:
        if field not in valid_fields:
            return f"Unknown field '{field}'. Valid fields: {', '.join(valid_fields)}"
        if field not in data or not data[field]:
            return f"Profile field '{field}' is not set."
        conf = _profile_confidence(data, field)
        return f"{field}: {_format_profile_value(data[field])} (confidence: {conf:.2f})"

    lines: list[str] = ["## User Profile", ""]
    rendered = 0
    for name in valid_fields:
        val = data.get(name)
        if val is None or val == "" or val == [] or val == {}:
            continue
        lines.append(f"- {name}: {_format_profile_value(val)} (conf: {_profile_confidence(data, name):.2f})")
        rendered += 1
    if not rendered:
        return "User profile is empty. It builds over time as interactions accumulate."
    return "\n".join(lines)


def _ref_list(raw: Any) -> list[str]:
    """Normalise a ref argument (string or sequence) into a flat id list."""
    if isinstance(raw, list | tuple):
        return [str(item).strip() for item in raw if str(item).strip()]
    return [part.strip() for part in str(raw or "").split(",") if part.strip()]


async def _memory_fade_execute(**kwargs: Any) -> str:
    """Fade nodes out of recall without deleting them, or restore them.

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
                return "Error: refusing to fade more than 80% of visible memory in one call; fade selectively or use the memory panel."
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
    """Fold duplicate nodes into one survivor while preserving lineage.

    The target keeps its identity; every source is faded by lineage through
    ``supersede`` (never deleted) so the lineage stays traversable and the
    merge stays auditable.  When ``content`` is given it replaces the target
    statement and the evidence ledger resets, because a merged sentence must
    earn its confidence again instead of inheriting the sources' authority.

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
    keywords = _normalise_keywords(kwargs.get("keywords")) or None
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
        from encre.pluginapi.memory import lexicon_tokenize

        target_tokens = set(lexicon_tokenize(merged_text))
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
            source_tokens = set(lexicon_tokenize(_full_text(source)))
            if source_tokens and target_tokens:
                overlap = len(source_tokens & target_tokens) / len(source_tokens)
                if overlap < 0.7:
                    failed.append(f"{source.id}: carries details not in target; pass content preserving every fact")
                    continue
            if store.supersede(source.id, target.id):
                merged.append(source.id)
            else:
                failed.append(f"{source.id}: protected or already retired")
        reset = " -- merged statement replaced, so the evidence ledger was reset" if rewritten else ""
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
