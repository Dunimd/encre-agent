# `core/encre_agent/secure_io.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 264 lines |
| Tag | — |
| `__all__` | append_jsonl, is_encrypted, read_bytes, read_json, read_jsonl, read_text, write_bytes, write_json, write_text |
| Source | [secure_io.py](../../core/encre_agent/secure_io.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_encrypted` | function | `def is_encrypted(raw: str) -> bool` | Return True when *raw* decrypts with the active master key. | EXPOSED |
| `read_text` | function | `def read_text(path: Any, *, encoding: str='utf-8', default: str='') -> str` | Read *path*, decrypting when it holds ciphertext. | EXPOSED |
| `write_text` | function | `def write_text(path: Any, content: str, *, encoding: str='utf-8') -> None` | Encrypt *content* and write it to *path* atomically. | EXPOSED |
| `read_json` | function | `def read_json(path: Any, *, default: Any=None) -> Any` | Read and parse a JSON file, decrypting it first when needed. | EXPOSED |
| `write_json` | function | `def write_json(path: Any, data: Any, *, indent: int=2) -> None` | Serialise *data*, encrypt it and write to *path* atomically. | EXPOSED |
| `read_bytes` | function | `def read_bytes(path: Any, *, default: bytes \| None=None) -> bytes \| None` | Read *path* as bytes, decrypting when it holds our packed ciphertext. | EXPOSED |
| `write_bytes` | function | `def write_bytes(path: Any, data: bytes) -> None` | Encrypt *data* and write it to *path* atomically. | EXPOSED |
| `append_jsonl` | function | `def append_jsonl(path: Any, record: Any) -> None` | Append a single encrypted JSON *record* as a new line. | EXPOSED |
| `read_jsonl` | function | `def read_jsonl(path: Any) -> list[Any]` | Read a JSONL file whose records may each be encrypted. | EXPOSED |
| `read_jsonl_lines` | function | `def read_jsonl_lines(path: Any) -> list[str]` | Read a JSONL file and return each record's decrypted line text. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_decrypt_or_none`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_decrypt_or_none` | `def _decrypt_or_none(raw: str) -> str \| None` | Return the decrypted text, or ``None`` when *raw* is not ciphertext. | INTERNAL |
| `is_encrypted` | `def is_encrypted(raw: str) -> bool` | Return True when *raw* decrypts with the active master key. | EXPOSED |
| `read_text` | `def read_text(path: Any, *, encoding: str='utf-8', default: str='') -> str` | Read *path*, decrypting when it holds ciphertext. | EXPOSED |
| `write_text` | `def write_text(path: Any, content: str, *, encoding: str='utf-8') -> None` | Encrypt *content* and write it to *path* atomically. | EXPOSED |
| `read_json` | `def read_json(path: Any, *, default: Any=None) -> Any` | Read and parse a JSON file, decrypting it first when needed. | EXPOSED |
| `write_json` | `def write_json(path: Any, data: Any, *, indent: int=2) -> None` | Serialise *data*, encrypt it and write to *path* atomically. | EXPOSED |
| `read_bytes` | `def read_bytes(path: Any, *, default: bytes \| None=None) -> bytes \| None` | Read *path* as bytes, decrypting when it holds our packed ciphertext. | EXPOSED |
| `write_bytes` | `def write_bytes(path: Any, data: bytes) -> None` | Encrypt *data* and write it to *path* atomically. | EXPOSED |
| `append_jsonl` | `def append_jsonl(path: Any, record: Any) -> None` | Append a single encrypted JSON *record* as a new line. | EXPOSED |
| `read_jsonl` | `def read_jsonl(path: Any) -> list[Any]` | Read a JSONL file whose records may each be encrypted. | EXPOSED |
| `read_jsonl_lines` | `def read_jsonl_lines(path: Any) -> list[str]` | Read a JSONL file and return each record's decrypted line text. | PUBLIC |
