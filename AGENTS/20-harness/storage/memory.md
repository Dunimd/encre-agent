# `harness/encre/storage/memory.py`

**Purpose** — In-memory `StorePort` implementation.

| Field | Value |
|---|---|
| Package | `harness.encre.storage` |
| Size | 216 lines |
| Tag | — |
| `__all__` | MemoryStore |
| Source | [memory.py](../../../harness/encre/storage/memory.py) |

This is the harness default: sessions, checkpoints and memory live in plain dictionaries for
the lifetime of the process and vanish on exit. It exists so the kernel can run without a data
root, not as a cache in front of a durable store. Keys are treated as path-like strings so the
same call sites work against the product file store; directory listing splits on both `/` and
`\`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MemoryStore` | class | `class MemoryStore` | Process-local store: key/value documents, append logs and binary objects. | EXPOSED |

## Classes

### `MemoryStore`

Visibility: **EXPOSED**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `read` | `def read(key: str) -> bytes \| None` | Return the stored document, or `None`. | PUBLIC |
| `write` | `def write(key: str, data: bytes) -> None` | Store one document and stamp its mtime. | PUBLIC |
| `compare_and_swap` | `def compare_and_swap(key: str, expected: bytes \| None, new: bytes) -> bool` | Atomically replace a document under the store lock. | PUBLIC |
| `delete` | `def delete(key: str) -> None` | Remove a document, log or object; missing keys are ignored. | PUBLIC |
| `exists` | `def exists(key: str) -> bool` | True for a stored value or a directory prefix. | PUBLIC |
| `is_dir` | `def is_dir(key: str) -> bool` | True when any stored key lives under `key/`. | PUBLIC |
| `list` | `def list(key: str) -> list[StoreEntry]` | Immediate children of `key`, sorted by name. | PUBLIC |
| `append` | `def append(key: str, record: bytes) -> None` | Append one log record. | PUBLIC |
| `read_lines` | `def read_lines(key: str) -> list[bytes]` | Every log record at `key`. | PUBLIC |
| `put_object` | `def put_object(key: str, data: bytes, *, content_type: str = '') -> None` | Store a binary object. | PUBLIC |
| `get_object` | `def get_object(key: str) -> bytes \| None` | Return a binary object. | PUBLIC |
| `object_info` | `def object_info(key: str) -> StoreEntry \| None` | Metadata for any key (document, log or object). | PUBLIC |
| `local_root` | `def local_root(_key: str) -> str \| None` | Always `None` (no filesystem sidecar). | PUBLIC |

