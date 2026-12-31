# `harness/encre/contracts/storage.py`

**Purpose** — Storage contract: the shape of one listed store entry.

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 51 lines |
| Tag | — |
| `__all__` | StoreEntry |
| Source | [storage.py](../../../harness/encre/contracts/storage.py) |

Dependency-free so `encre.contracts.ports` can describe `StorePort` without importing a
feature package. `StoreEntry` is what `StorePort.list()` and `StorePort.object_info()` return.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `StoreEntry` | class | `class StoreEntry` | One immediate child of a store directory. | EXPOSED |

## Classes

### `StoreEntry`

Visibility: **EXPOSED** · Immutable dataclass describing one listed entry.

| Field | Type | Default |
|---|---|---|
| `key` | `str` | — (required) |
| `name` | `str` | — (required) |
| `is_dir` | `bool` | `False` |
| `size` | `int` | `0` |
| `mtime` | `float` | `0.0` |
