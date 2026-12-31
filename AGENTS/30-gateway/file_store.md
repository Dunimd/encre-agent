# `core/encre_agent/file_store.py`

**Purpose** — Product-layer encrypted file store.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 1294 lines |
| Tag | — |
| `__all__` | CryptoSecretCodec, FileStore, install_storage |
| Source | [file_store.py](../../core/encre_agent/file_store.py) |

The harness ships an in-memory store and writes nothing to disk. This module supplies the
durable implementation: a filesystem-backed `StorePort` that encrypts every write with
AES-256-GCM and tolerates legacy plaintext on read. `install_storage()` is called once from
the product entry points (`core/encre_agent/gateway/run.py`, `core/encre_agent/server/session_manager.py`)
before any session is loaded.

Text, binary and append-log operations delegate to the base `FileStore` (atomic replace,
host cipher, tolerant decryption); keys are resolved against the product-owned data root.
The thin `encre_agent.secure_io` adapter covers callers that hold explicit file paths. `install_storage()` also injects `<data_root>/commands` as the product-owned user slash-command directory.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `FileStore` | class | `class FileStore` | Encrypted, atomic, filesystem-backed store. | EXPOSED |
| `CryptoSecretCodec` | class | `class CryptoSecretCodec` | AES-256-GCM codec for individual secret values (`protect` / `unprotect`). | EXPOSED |
| `install_storage` | function | `def install_storage() -> None` | Register the file store, secret codec and SQLite summary factory (idempotent). | EXPOSED |

## Classes

### `FileStore`

Visibility: **EXPOSED**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `read` | `def read(key: str) -> bytes \| None` | Decrypted document bytes, or `None`. | PUBLIC |
| `write` | `def write(key: str, data: bytes) -> None` | Encrypt + atomic write of a UTF-8 document. | PUBLIC |
| `compare_and_swap` | `def compare_and_swap(key: str, expected: bytes \| None, new: bytes) -> bool` | Compare and replace under a cross-process OS file lock. | PUBLIC |
| `delete` | `def delete(key: str) -> None` | Remove a file; missing keys are ignored. | PUBLIC |
| `exists` | `def exists(key: str) -> bool` | Filesystem existence (file or directory). | PUBLIC |
| `is_dir` | `def is_dir(key: str) -> bool` | Filesystem directory check. | PUBLIC |
| `list` | `def list(key: str) -> list[StoreEntry]` | Immediate children with size and mtime. | PUBLIC |
| `append` | `def append(key: str, record: bytes) -> None` | Append one encrypted log line. | PUBLIC |
| `read_lines` | `def read_lines(key: str) -> list[bytes]` | Decrypted log lines. | PUBLIC |
| `put_object` | `def put_object(key: str, data: bytes, *, content_type: str = '') -> None` | Encrypted binary write. | PUBLIC |
| `get_object` | `def get_object(key: str) -> bytes \| None` | Decrypted binary read. | PUBLIC |
| `object_info` | `def object_info(key: str) -> StoreEntry \| None` | Stat metadata for one object. | PUBLIC |
| `local_root` | `def local_root(key: str) -> str \| None` | The directory path when it exists (enables the SQLite sidecar). | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `install_storage` | `def install_storage() -> None` | Register the encrypted file store with the harness. | EXPOSED |
