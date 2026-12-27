# `core/encre_agent/host_tools/async_delegation.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 88 lines |
| Tag | — |
| `__all__` | — |
| Source | [async_delegation.py](../../../core/encre_agent/host_tools/async_delegation.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `increment` | function | `def increment(count: int=1) -> int` | Increase the active delegation count. | PUBLIC |
| `decrement` | function | `def decrement(count: int=1) -> int` | Decrease the active delegation count. | PUBLIC |
| `active_count` | function | `def active_count() -> int` | Return the number of currently active delegated tasks. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_lock` | `threading.Lock()` |
| `_active` | `0` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `increment` | `def increment(count: int=1) -> int` | Increase the active delegation count. | PUBLIC |
| `decrement` | `def decrement(count: int=1) -> int` | Decrease the active delegation count. | PUBLIC |
| `active_count` | `def active_count() -> int` | Return the number of currently active delegated tasks. | PUBLIC |
