# `harness/encre/a2a/store.py`

**Purpose** — Durable task, event and push-config stores for the A2A adapter.

| Field | Value |
|---|---|
| Package | `harness.encre.a2a` |
| Size | 276 lines |
| Tag | — |
| `__all__` | A2ATaskStore, InMemoryA2ATaskStore, FileA2ATaskStore |
| Source | [store.py](../../../harness/encre/a2a/store.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `A2ATaskStore` | class | `class A2ATaskStore` | Common synchronous store interface. | PUBLIC |
| `InMemoryA2ATaskStore` | class | `class InMemoryA2ATaskStore(A2ATaskStore)` | Process-local default store. | PUBLIC |
| `FileA2ATaskStore` | class | `class FileA2ATaskStore(A2ATaskStore)` | Atomic JSON-per-task store with SHA-256 filenames; persists tasks, event logs and push configs. | PUBLIC |

## Interface methods

`get`, `save`, `list_tasks`, `append_event`, `get_events(after_id)`, `set_push_config`, `get_push_config`, `list_push_configs`, `delete_push_config`.