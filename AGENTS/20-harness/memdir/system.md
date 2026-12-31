# `harness/encre/memdir/system.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 509 lines |
| Tag | — |
| `__all__` | — |
| Source | [system.py](../../../harness/encre/memdir/system.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MemoryHeader` | class | `class MemoryHeader` | Metadata extracted from a memory file's front matter and mtime. | PUBLIC |
| `EntrypointResult` | class | `class EntrypointResult` | Holds the loaded MEMORY.md entrypoint plus size/truncation metadata. | PUBLIC |
| `EncreMemorySystem` | class | `class EncreMemorySystem` | File-I/O facade over the memory directory (no retrieval of its own). | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `FRONTMATTER_MAX_LINES` | `30` |
| `MAX_MEMORY_FILES` | `200` |
| `ENTRYPOINT_NAME` | `'MEMORY.md'` |
| `MAX_ENTRYPOINT_LINES` | `200` |
| `MAX_ENTRYPOINT_BYTES` | `25000` |
| `MAX_MEMORY_FILE_CHARS` | `8192` |
| `BRANCH_SUFFIX_RE` | `re.compile('^(?P<base>.+)__(?P<idx>\\d+)\\.md$')` |

## Classes

### `MemoryHeader`

Visibility: **PUBLIC** · Metadata extracted from a memory file's front matter and mtime.

| Field | Type | Default |
|---|---|---|
| `filename` | `str` | `` |
| `file_path` | `str` | `` |
| `mtime_ms` | `float` | `` |
| `description` | `str \| None` | `None` |
| `memory_type` | `str \| None` | `None` |
| `tags` | `list[str]` | `field(default_factory=list)` |
| `age_text` | `str` | `''` |
| `branch_of` | `str \| None` | `None` |
| `branch_index` | `int \| None` | `None` |

### `EntrypointResult`

Visibility: **PUBLIC** · Holds the loaded MEMORY.md entrypoint plus size/truncation metadata.

| Field | Type | Default |
|---|---|---|
| `content` | `str` | `` |
| `line_count` | `int` | `` |
| `byte_count` | `int` | `` |
| `was_line_truncated` | `bool` | `` |
| `was_byte_truncated` | `bool` | `` |

### `EncreMemorySystem`

Visibility: **PUBLIC** · File-I/O facade over the memory directory (no retrieval of its own).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(auto_memory_path: str, layer_store: Any=None)` |  | PUBLIC |
| `scan` | `def scan() -> list[MemoryHeader]` | Enumerate memory files and extract their headers. | PUBLIC |
| `_parse_frontmatter` | `def _parse_frontmatter(content: str) -> dict[str, Any] \| None` | Extract a YAML front-matter block delimited by ``---`` lines. | INTERNAL |
| `_parse_simple_yaml` | `def _parse_simple_yaml(yaml_block: str) -> dict[str, Any]` | Parse a minimal subset of YAML used in memory front matter. | INTERNAL |
| `load_entrypoint` | `def load_entrypoint() -> EntrypointResult` | Load and size-limit the MEMORY.md entrypoint for prompts. | PUBLIC |
| `write_entrypoint` | `def write_entrypoint(content: str) -> None` | Encrypt and persist the MEMORY.md entrypoint (fail closed). | PUBLIC |
| `_get_file_age` | `def _get_file_age(mtime_ms: float) -> str` | Return the human-readable age string for a timestamp. | INTERNAL |
| `_get_freshness_text` | `def _get_freshness_text(mtime_ms: float) -> str` | Return the staleness reminder snippet for a timestamp. | INTERNAL |
| `get_memory_path` | `def get_memory_path() -> str` | Return the underlying memory directory path. | PUBLIC |
| `_mem_path` | `def _mem_path(filename: str) -> str` | Resolve a memory name into a sanitized ``.md`` path in the memory dir. | INTERNAL |
| `_read_decrypted` | `def _read_decrypted(file_path: str) -> str \| None` | Read one memory file: decrypt ciphertext, keep legacy plaintext. | INTERNAL |
| `_write_encrypted_file` | `def _write_encrypted_file(filename: str, content: str) -> None` | Encrypt and persist a single memory file (no branching here). | INTERNAL |
| `_list_branches` | `def _list_branches(base: str) -> list[tuple[int, str]]` | List continuation branch files of ``base`` (stem, no ``.md``). | INTERNAL |
| `_write_with_branches` | `def _write_with_branches(base_filename: str, content: str) -> list[str]` | Write ``content`` bounded by ``MAX_MEMORY_FILE_CHARS`` via branching. | INTERNAL |
| `_summarize_written` | `@staticmethod def _summarize_written(written: list[str]) -> str` | Human-readable summary of the files one write produced. | INTERNAL |
| `create_memory` | `def create_memory(filename: str, content: str) -> str` | Create a new memory file, branching it when it exceeds the cap. | PUBLIC |
| `read_memory` | `def read_memory(filename: str) -> str` | Return the decrypted content of one memory file, branches included. | PUBLIC |
| `_strip_branch_frontmatter` | `@staticmethod def _strip_branch_frontmatter(text: str) -> str` | Drop the machine-injected frontmatter block from a branch chunk. | INTERNAL |
| `update_memory` | `def update_memory(filename: str, content: str) -> str` | Replace a memory file's content, rewriting its branch chain. | PUBLIC |
| `fade_memory` | `def fade_memory(filename: str) -> list[str]` | Fade a memory file and its branch chain: preserve encrypted bytes under `.faded/`, remove only the active copy (memory is never deleted). | PUBLIC |
| `_sync_store` | `def _sync_store() -> None` | Ingest the memory directory into the attached layer store. | INTERNAL |
| `refresh` | `def refresh() -> None` | Trigger ingestion of the memory directory into the layer store. | PUBLIC |
