# `harness/encre/utils/backend_clone.py`

**Purpose** — Thinking-disabled backend cloning for side-channel model calls.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 92 lines |
| Tag | — |
| `__all__` | thinking_off_clone |
| Source | [backend_clone.py](../../../harness/encre/utils/backend_clone.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `thinking_off_clone` | function | `def thinking_off_clone(backend: Any, _depth: int=0, model: str \| None=None) -> Any` | Return a shallow copy of ``backend`` with thinking force-disabled. | EXPOSED |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `thinking_off_clone` | `def thinking_off_clone(backend: Any, _depth: int=0, model: str \| None=None) -> Any` | Return a shallow copy of ``backend`` with thinking force-disabled. | EXPOSED |
