# `harness/encre/storage/file_store.py`

**Purpose** — Filesystem-backed store and secret codec for the harness storage seam; relative keys are confined to the product-supplied root (including symlink containment) and validated through `storage_key()`.

| Field | Value |
|---|---|
| Package | `harness.encre.storage` |
| Size | 367 lines |
| Tag | — |
| `__all__` | CryptoSecretCodec, FileStore, install_storage, storage_is_durable |
| Source | [file_store.py](../../../harness/encre/storage/file_store.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CryptoSecretCodec` | class | `class CryptoSecretCodec` | Codec for individual secret values such as provider API keys. | PUBLIC |
| `FileStore` | class | `class FileStore` | Filesystem-backed store implementing ``StorePort``. | PUBLIC |
| `install_storage` | function | `def install_storage(root=None) -> None` | Point the harness at the durable filesystem store and secret codec (root supplied by the host). | PUBLIC |
| `storage_is_durable` | function | `def storage_is_durable() -> bool` | Whether the active store persists beyond the process. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_configure_storage_backend`, `_decrypt_text_or_none`

## Module constants

| Name | Value |
|---|---|
| `_CIPHER` | `None` |
| `_SESSION_DB_FACTORY` | `None` |

## Classes

### `CryptoSecretCodec`

Visibility: **PUBLIC** · Codec for individual secret values such as provider API keys.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `protect` | `def protect(value: str) -> str` |  | PUBLIC |
| `unprotect` | `def unprotect(value: str) -> str` |  | PUBLIC |

### `FileStore`

Visibility: **PUBLIC** · Filesystem-backed store implementing ``StorePort``.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `read` | `def read(key: str) -> bytes \| None` |  | PUBLIC |
| `write` | `def write(key: str, data: bytes) -> None` |  | PUBLIC |
| `compare_and_swap` | `def compare_and_swap(key: str, expected: bytes \| None, new: bytes) -> bool` |  | PUBLIC |
| `delete` | `def delete(key: str) -> None` |  | PUBLIC |
| `exists` | `def exists(key: str) -> bool` |  | PUBLIC |
| `is_dir` | `def is_dir(key: str) -> bool` |  | PUBLIC |
| `list` | `def list(key: str) -> list[StoreEntry]` |  | PUBLIC |
| `append` | `def append(key: str, record: bytes) -> None` |  | PUBLIC |
| `read_lines` | `def read_lines(key: str) -> list[bytes]` |  | PUBLIC |
| `put_object` | `def put_object(key: str, data: bytes, *, content_type: str='') -> None` |  | PUBLIC |
| `get_object` | `def get_object(key: str) -> bytes \| None` |  | PUBLIC |
| `object_info` | `def object_info(key: str) -> StoreEntry \| None` |  | PUBLIC |
| `local_path` | `def local_path(key: str) -> str \| None` |  | PUBLIC |
| `prepare_dir` | `def prepare_dir(key: str) -> str \| None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `install_storage` | `def install_storage() -> None` | Point the harness at the durable filesystem store and secret codec. | PUBLIC |

## Core hardening (2026-12-27)

- FileStore remains the single encrypted/plaintext-tolerant store implementation and continues to use `encre.capabilities.fs` primitives (`atomic_write`, `file_lock`, `open_append`, read/write/remove/exists) rather than raw file I/O.
