# `harness/encre/builtin_plugins/memory/_tool_helpers_part.py`

**Purpose** — Shared helpers for the built-in memory-graph tools.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.memory` |
| Size | 259 lines |
| Tag | — |
| `__all__` | — |
| Source | [_tool_helpers_part.py](../../../../harness/encre/builtin_plugins/memory/_tool_helpers_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_get_memory_dir`, `_resolve_session`, `_layer_store`, `_recall_engine`, `_memory_types`, `_default_memory_type`, `_normalise_keywords`, `_link_relations`, `_resolve_entry`, `_apply_entry_update`, `_entry_label`, `_evidence_line`, `_entry_standing`, `_parse_deadline_ts`

## Module constants

| Name | Value |
|---|---|
| `__doc__` | `'Shared helpers for the built-in memory-graph tools.'` |
| `_MAX_MEMORY_KEYWORDS` | `8` |
| `_LAYER_STORES` | `{}` |
| `_RECALL_ENGINES` | `{}` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_get_memory_dir` | `def _get_memory_dir() -> str` | Get the human-editable memory namespace (ingestion target). | INTERNAL |
| `_resolve_session` | `def _resolve_session() -> Any` | Resolve the active loop's session (``None`` when headless). | INTERNAL |
| `_layer_store` | `def _layer_store(mem_dir: str)` | Return the active session's ``MemoryLayerStore`` (fallback: singleton). | INTERNAL |
| `_recall_engine` | `def _recall_engine(mem_dir: str)` | Return the active session's ``RecallEngine`` (fallback: singleton). | INTERNAL |
| `_memory_types` | `def _memory_types() -> list[str]` | Canonical graph node types (the working scratchpad is not writable). | INTERNAL |
| `_default_memory_type` | `def _default_memory_type() -> str` | Default node type for manual memory creation. | INTERNAL |
| `_normalise_keywords` | `def _normalise_keywords(raw: Any) -> list[str]` | Normalise keyword input to a bounded, de-duplicated list. | INTERNAL |
| `_link_relations` | `def _link_relations() -> list[str]` | Canonical typed-edge relations. | INTERNAL |
| `_resolve_entry` | `def _resolve_entry(store: Any, ref: str) -> Any` | Resolve a model-facing reference into a graph node. | INTERNAL |
| `_apply_entry_update` | `def _apply_entry_update(store: Any, entry: Any, *, content: str \| None=None, significance: float \| None=None, keywords: list[str] \| None=None) -> Any` | Update a node, writing md notes through to their file as well. | INTERNAL |
| `_entry_label` | `def _entry_label(entry: Any) -> str` | Human-facing label for a graph node (source file when ingested). | INTERNAL |
| `_evidence_line` | `def _evidence_line(entry: Any) -> str` | Render one node's evidence ledger (retrieval vs. outcome). | INTERNAL |
| `_entry_standing` | `def _entry_standing(entry: Any, long_term_ids: set[str]) -> str` | One-word lifecycle standing for a node (buffered/live/archived/...). | INTERNAL |
| `_parse_deadline_ts` | `def _parse_deadline_ts(raw: Any) -> float \| None` | Parse an ISO 8601 deadline into epoch seconds; ``None`` when invalid. | INTERNAL |
