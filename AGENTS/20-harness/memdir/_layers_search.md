# `harness/encre/memdir/_layers_search.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 603 lines |
| Tag | — |
| `__all__` | — |
| Source | [_layers_search.py](../../../harness/encre/memdir/_layers_search.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_MemoryLayerSearchMixin`

## Classes

### `_MemoryLayerSearchMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_note_belief_history` | `@staticmethod def _note_belief_history(entry: MemoryEntry, delta: float, reason: str) -> None` | Append one belief move to the node's audit history. | INTERNAL |
| `adjust_confidence` | `def adjust_confidence(entry_id: str, delta: float, *, reason: str='', force: bool=False) -> MemoryEntry \| None` | Move a node's belief strength by ``delta`` (outcome feedback). | PUBLIC |
| `supersede` | `def supersede(old_id: str, new_id: str, *, force: bool=False) -> bool` | Tombstone ``old_id`` in favour of ``new_id`` (contradiction win). | PUBLIC |
| `_lineage_alive` | `def _lineage_alive(successor_id: str, by_id: dict[str, MemoryEntry], seen: frozenset[str]) -> bool` | Whether a tombstone's replacement chain still ends at a live node. | INTERNAL |
| `visible_entries` | `def visible_entries(include_archived: bool=False) -> list[MemoryEntry]` | Long-term + buffer entries that recall and graph views may show. | PUBLIC |
| `visible_for_project` | `def visible_for_project(include_archived: bool=False) -> list[MemoryEntry]` | Visible entries scoped to this store's workspace. | PUBLIC |
| `search` | `def search(query: str, *, top_k: int=10, min_score: float=0.0, types: Any=None, exclude_session: str='', include_archived: bool=False) -> list[MemorySearchHit]` | Lexically search the memory graph through the one shared index. | PUBLIC |
| `_normalise_types` | `@staticmethod def _normalise_types(types: Any) -> set[str]` | Normalise a ``types`` filter into a set of canonical type values. | INTERNAL |
| `ingest_sessions` | `def ingest_sessions(sessions_dir: str \| Path \| None=None, *, exclude: str='', force: bool=False) -> int` | Mirror past session transcripts into the graph as episode nodes. | PUBLIC |
| `_invalidate_search` | `def _invalidate_search() -> None` | Drop every cached lexical index (called after a pool write). | INTERNAL |
| `_session_signature_of` | `@staticmethod def _session_signature_of(sessions_dir: str) -> dict[str, list[int \| None]]` | Return ``{session_id: [events_mtime, events_size, meta_mtime, meta_size]}``. | INTERNAL |
| `_session_document` | `@staticmethod def _session_document(session_dir: str) -> str` | Assemble one session's retrievable document from stored sources. | INTERNAL |
| `archive_entry` | `def archive_entry(entry_id: str, reason: str='', *, force: bool=False) -> bool` | Archive one entry by id (structural retirement, not deletion). | PUBLIC |
| `restore_entry` | `def restore_entry(entry_id: str, reason: str='') -> bool` | Reverse the machine-side hiding of one node (user veto support). | PUBLIC |
| `_persist_source` | `def _persist_source(entry: MemoryEntry) -> None` | Persist an entry back to whichever layer currently holds it. | INTERNAL |
| `long_term` | `def long_term() -> list[MemoryEntry]` | All long-term memories across the four durable layers. | PUBLIC |
| `by_type` | `def by_type(memory_type: Any) -> list[MemoryEntry]` | Long-term memories of one type (accepts a :class:`MemoryType`). | PUBLIC |
| `buffer` | `def buffer() -> list[MemoryEntry]` | A copy of the current short-term buffer. | PUBLIC |
