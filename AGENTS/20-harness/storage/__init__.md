# `harness/encre/storage/__init__.py`

**Purpose** — Base storage implementations.

| Field | Value |
|---|---|
| Package | `harness.encre.storage` |
| Size | 34 lines |
| Tag | — |
| `__all__` | CryptoSecretCodec, FileStore, MemoryStore, install_storage |
| Source | [__init__.py](../../../harness/encre/storage/__init__.py) |

The harness owns no data root and persists nothing by default: the store registered here
keeps everything in process memory, so a bare embedding leaves no files behind. A host
replaces it once at startup through `encre.kernel.services.set_store`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MemoryStore` | class | `class MemoryStore` | Re-exported from `encre.storage.memory`. | EXPOSED |
