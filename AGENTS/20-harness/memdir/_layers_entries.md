# `harness/encre/memdir/_layers_entries.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 579 lines |
| Tag | — |
| `__all__` | — |
| Source | [_layers_entries.py](../../../harness/encre/memdir/_layers_entries.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_MemoryLayerEntriesMixin`

## Classes

### `_MemoryLayerEntriesMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `purge_session_entries` | `def purge_session_entries(session_id: str, min_turn: int, *, inclusive: bool=False, created_after: float \| None=None) -> int` | Retire memory nodes produced by turns after ``min_turn``. | PUBLIC |
| `get` | `def get(entry_id: str) -> MemoryEntry \| None` | Return a long-term memory by id, or ``None``. | PUBLIC |
| `update_metadata` | `def update_metadata(entry_id: str, patch: dict[str, Any]) -> MemoryEntry \| None` | Merge ``patch`` into an entry's metadata and persist the change. | PUBLIC |
| `update_entry` | `def update_entry(entry_id: str, *, content: str \| None=None, importance: float \| None=None, confidence: float \| None=None, keywords: list[str] \| None=None, metadata_patch: dict[str, Any] \| None=None, force: bool=False) -> MemoryEntry \| None` | Edit an existing entry in place (the single content-update path). | PUBLIC |
| `_find_in_long_term` | `def _find_in_long_term(entry: MemoryEntry) -> MemoryEntry \| None` | Return a long-term duplicate of ``entry`` within its own layer. | INTERNAL |
| `_find_by_id` | `def _find_by_id(entry_id: str) -> MemoryEntry \| None` | Find an entry by id in the buffer or in long-term memory. | INTERNAL |
| `_is_buffered` | `def _is_buffered(entry_id: str) -> bool` | Whether an entry with ``entry_id`` is currently buffered. | INTERNAL |
| `_is_human_protected` | `def _is_human_protected(entry: MemoryEntry) -> bool` | Whether ``entry`` is authored by the user (machine-immutable). | INTERNAL |
| `is_protected` | `def is_protected(entry: MemoryEntry) -> bool` | Whether ``entry`` is a protected (machine-immutable) node. | PUBLIC |
| `_fade_candidate_record` | `def _fade_candidate_record(entry: MemoryEntry, moment: float, score: float \| None=None) -> dict[str, Any]` | Explainable measurement of one fading candidate (read-only). | INTERNAL |
| `fade_candidates` | `def fade_candidates(*, now: float \| None=None, threshold: float=ARCHIVE_DECAY_THRESHOLD, limit: int=FADE_CANDIDATE_CAP) -> list[dict[str, Any]]` | Read-only: long-term entries whose retention score fell below ``threshold``. | PUBLIC |
| `apply_decay` | `def apply_decay(*, now: float \| None=None, threshold: float=ARCHIVE_DECAY_THRESHOLD, force: bool=False, archive: bool=False) -> dict[str, Any]` | Recompute long-term retention scores and surface fade candidates. | PUBLIC |
| `archived` | `def archived() -> list[MemoryEntry]` | Audit view: every archived long-term memory. | PUBLIC |
| `evidence` | `def evidence(*, include_archived: bool=True) -> dict[str, Any]` | Aggregate outcome evidence over the whole stored corpus. | PUBLIC |
| `store` | `def store(entry: MemoryEntry) -> MemoryEntry` | Persist a fully-formed entry into its layer, without filtering. | PUBLIC |
| `save_working` | `def save_working(working: WorkingMemory) -> MemoryEntry` | Persist a :class:`WorkingMemory` snapshot through the shared schema. | PUBLIC |
| `load_working` | `def load_working() -> WorkingMemory` | Rebuild the persisted :class:`WorkingMemory` (empty when absent). | PUBLIC |
| `_ingest_entry_id` | `@staticmethod def _ingest_entry_id(source: str) -> str` | Deterministic entry id for an ingested file, derived from ``source``. | INTERNAL |
| `_find_by_source` | `def _find_by_source(source: str) -> MemoryEntry \| None` | Find an entry by its provenance ``source`` (long-term or buffered). | INTERNAL |
