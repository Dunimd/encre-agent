# `harness/encre/storage/io.py`

**Purpose** — Document helpers on top of the active `StorePort`.

| Field | Value |
|---|---|
| Package | `harness.encre.storage` |
| Size | 147 lines |
| Tag | — |
| `__all__` | append_jsonl, read_bytes, read_json, read_jsonl, read_jsonl_lines, read_text, write_bytes, write_json, write_text |
| Source | [io.py](../../../harness/encre/storage/io.py) |

The harness-facing replacement for `encre_agent.secure_io` inside feature packages. Same call shapes
(text, JSON, JSONL, raw bytes) but every operation goes through
`encre.kernel.services.get_store()`. Encryption, atomicity and legacy plaintext tolerance belong
to the store implementation; the base memory store keeps everything in process memory.

Feature packages import from here instead of `encre_agent.secure_io` so the base never depends on the
product encryption layer (`core/encre_agent/secure_io.py`, `core/encre_agent/crypto.py`).

## Exposed / public API

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `read_text` | `def read_text(path: Any, *, encoding: str='utf-8', default: str='') -> str` | Read one stored document, returning *default* when absent or undecodable. | EXPOSED |
| `write_text` | `def write_text(path: Any, content: str, *, encoding: str='utf-8') -> None` | Store one UTF-8 document. | EXPOSED |
| `read_json` | `def read_json(path: Any, *, default: Any=None) -> Any` | Read and parse a stored JSON document. | EXPOSED |
| `write_json` | `def write_json(path: Any, data: Any, *, indent: int=2) -> None` | Serialise and store one JSON document. | EXPOSED |
| `read_bytes` | `def read_bytes(path: Any, *, default: bytes \| None=None) -> bytes \| None` | Return the binary object at *path*. | EXPOSED |
| `write_bytes` | `def write_bytes(path: Any, data: bytes) -> None` | Store one binary object. | EXPOSED |
| `append_jsonl` | `def append_jsonl(path: Any, record: Any) -> None` | Append one JSON record as a new log line. | EXPOSED |
| `read_jsonl` | `def read_jsonl(path: Any) -> list[Any]` | Parse every log line, skipping unparsable records. | EXPOSED |
| `read_jsonl_lines` | `def read_jsonl_lines(path: Any) -> list[str]` | Return every log line as text for callers with their own parser. | EXPOSED |
