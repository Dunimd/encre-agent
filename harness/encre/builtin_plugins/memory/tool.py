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


from pathlib import Path  # noqa: F401


from typing import Any  # noqa: F401


from encre.pluginapi.tools import build_tool


from encre.pluginapi.ui import ui_dict


from ._tool_helpers_part import _get_memory_dir as _get_memory_dir, _resolve_session as _resolve_session, _layer_store as _layer_store, _memory_types as _memory_types, _parse_deadline_ts as _parse_deadline_ts
from ._tool_helpers_part import _LAYER_STORES as _LAYER_STORES  # noqa: F401
from ._tool_helpers_part import _RECALL_ENGINES as _RECALL_ENGINES  # noqa: F401
from ._tool_helpers_part import _recall_engine as _recall_engine  # noqa: F401
from ._tool_helpers_part import _link_relations as _link_relations  # noqa: F401
from ._tool_helpers_part import _resolve_entry as _resolve_entry  # noqa: F401
from ._tool_helpers_part import _apply_entry_update as _apply_entry_update  # noqa: F401
from ._tool_helpers_part import _entry_label as _entry_label  # noqa: F401
from ._tool_helpers_part import _evidence_line as _evidence_line  # noqa: F401
from ._tool_helpers_part import _entry_standing as _entry_standing  # noqa: F401

from ._tool_exec_a_part import _memory_read_execute as _memory_read_execute, _memory_update_execute as _memory_update_execute, _memory_search_execute as _memory_search_execute

from ._tool_exec_b_part import _memory_link_execute as _memory_link_execute, _memory_status_execute as _memory_status_execute, _memory_profile_execute as _memory_profile_execute, _memory_fade_execute as _memory_fade_execute, _memory_merge_execute as _memory_merge_execute
from ._tool_exec_b_part import _ref_list as _ref_list  # noqa: F401


_MEMORY_UI = ui_dict(icon="database", label="Memory", hidden=True).as_dict()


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
