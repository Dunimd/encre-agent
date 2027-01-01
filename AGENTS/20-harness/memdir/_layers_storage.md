# `harness/encre/memdir/_layers_storage.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 608 lines |
| Tag | — |
| `__all__` | — |
| Source | [_layers_storage.py](../../../harness/encre/memdir/_layers_storage.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MemorySearchHit` | class | `class MemorySearchHit` | One lexical hit over the memory graph. | PUBLIC |
| `project_scope` | function | `@contextlib.contextmanager def project_scope(project: str) -> Iterator[None]` | Scope memory recall and intake to ``project`` for the current task. | PUBLIC |
| `decay_half_life_seconds` | function | `def decay_half_life_seconds(entry_or_type: Any) -> float` | Return the retention half-life in seconds for an entry or a type. | PUBLIC |
| `retention_reference` | function | `def retention_reference(entry: MemoryEntry) -> float` | The wall-clock anchor retention age is measured from. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_is_machine_metadata`, `_is_machine_entry`, `_MemoryLayerStorageMixin`

## Classes

### `MemorySearchHit`

Visibility: **PUBLIC** · One lexical hit over the memory graph.

| Field | Type | Default |
|---|---|---|
| `entry` | `MemoryEntry` | ```` |
| `score` | `float` | ```` |
| `snippet` | `str` | `''` |

### `_MemoryLayerStorageMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(root: str \| Path \| None=None, *, consolidator: MemoryConsolidator \| None=None, buffer_capacity: int=DEFAULT_BUFFER_CAPACITY, buffer_ttl: float=DEFAULT_BUFFER_TTL_SECONDS, project: str='') -> None` |  | INTERNAL |
| `root` | `@property def root() -> Path` | The data root the store persists under. | PUBLIC |
| `layers_dir` | `@property def layers_dir() -> Path` | The directory holding the per-layer files. | PUBLIC |
| `project` | `@property def project() -> str` | Workspace scope stamped onto newly learned memories (may be empty). | PUBLIC |
| `set_project` | `def set_project(project: str) -> None` | Set the durable default workspace scope for this store. | PUBLIC |
| `_current_project` | `def _current_project() -> str` | Workspace scope of the current run, falling back to the default. | INTERNAL |
| `consolidator` | `@property def consolidator() -> MemoryConsolidator` | The consolidator reused for entry-level deduplication. | PUBLIC |
| `_type_path` | `def _type_path(memory_type: Any) -> Path` | Path of the JSONL file backing one durable layer. | INTERNAL |
| `_buffer_path` | `@property def _buffer_path() -> Path` |  | INTERNAL |
| `_working_path` | `@property def _working_path() -> Path` |  | INTERNAL |
| `_detail_path` | `def _detail_path(memory_type: Any) -> Path` | Path of the detail markdown file backing one durable layer. | INTERNAL |
| `_split_sections` | `@staticmethod def _split_sections(document: str) -> dict[str, str]` | Split a detail file into ``{anchor: body}`` markdown sections. | INTERNAL |
| `_sync_detail` | `def _sync_detail(entry: MemoryEntry) -> None` | Persist the entry's verbatim detail text and stamp ``detail_ref``. | INTERNAL |
| `load_detail` | `def load_detail(entry: MemoryEntry) -> str` | Load the verbatim detail text for ``entry``. | PUBLIC |
| `load_details` | `def load_details(entries: list[MemoryEntry]) -> dict[str, str]` | Load verbatim detail for many entries with one read per detail file. | PUBLIC |
| `_coerce_type` | `@staticmethod def _coerce_type(memory_type: Any) -> MemoryType` | Coerce a type value (or a legacy name) to the canonical enum. | INTERNAL |
| `reload` | `def reload() -> None` | (Re)load every layer from disk, replacing the in-memory state. | PUBLIC |
| `unreadable_layers` | `def unreadable_layers() -> list[str]` | Names whose file holds bytes but yielded no readable record. | PUBLIC |
| `_read_buffer` | `def _read_buffer() -> list[MemoryEntry]` | Read the short-term buffer back from disk (empty when absent). | INTERNAL |
| `_persist_buffer` | `def _persist_buffer() -> None` | Rewrite the short-term buffer file (encrypted, atomic overwrite). | INTERNAL |
| `_persist_entry` | `def _persist_entry(entry: MemoryEntry) -> None` | Append an entry revision to its layer file and compact when bloated. | INTERNAL |
| `_layer_needs_compaction` | `def _layer_needs_compaction(memory_type: MemoryType) -> bool` | True when a layer's revision log has outgrown its live node count. | INTERNAL |
| `_compact_layer` | `def _compact_layer(memory_type: MemoryType) -> bool` | Collapse one layer's revision log to a single line per live node. | INTERNAL |
| `_migrate_legacy_files` | `def _migrate_legacy_files() -> None` | Physically migrate legacy per-kind layer files to the graph kinds. | INTERNAL |
| `commit` | `def commit(candidate: MemoryCandidate) -> MemoryEntry` | Write a manually-submitted candidate straight into long-term memory. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `project_scope` | `@contextlib.contextmanager def project_scope(project: str) -> Iterator[None]` | Scope memory recall and intake to ``project`` for the current task. | PUBLIC |
| `decay_half_life_seconds` | `def decay_half_life_seconds(entry_or_type: Any) -> float` | Return the retention half-life in seconds for an entry or a type. | PUBLIC |
| `retention_reference` | `def retention_reference(entry: MemoryEntry) -> float` | The wall-clock anchor retention age is measured from. | PUBLIC |
