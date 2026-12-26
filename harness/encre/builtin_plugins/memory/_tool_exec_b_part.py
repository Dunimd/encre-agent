from __future__ import annotations
from typing import Any
from ._tool_helpers_part import (
    _apply_entry_update,
    _entry_label,
    _get_memory_dir,
    _layer_store,
    _link_relations,
    _resolve_entry,
)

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
