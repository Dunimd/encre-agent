# `core/encre_agent/host_tools/process_registry.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 95 lines |
| Tag | — |
| `__all__` | — |
| Source | [process_registry.py](../../../core/encre_agent/host_tools/process_registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ProcessRegistry` | class | `class ProcessRegistry` | Registry of completed background processes, process-wide. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `process_registry` | `ProcessRegistry()` |

## Classes

### `ProcessRegistry`

Visibility: **PUBLIC** · Registry of completed background processes, process-wide.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | INTERNAL |
| `register` | `def register(process_id: str, handle: object) -> None` | Record a newly started process. | PUBLIC |
| `complete` | `def complete(process_id: str, result: object=None) -> None` | Move a process to finished and enqueue its completion. | PUBLIC |
| `drain` | `def drain() -> list[object]` | Remove and return all queued completions. | PUBLIC |
