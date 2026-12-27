# `harness/encre/utils/store.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 88 lines |
| Tag | — |
| `__all__` | — |
| Source | [store.py](../../../harness/encre/utils/store.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `Store` | class | `class Store` | A minimal pub-sub state container. | PUBLIC |
| `create_store` | function | `def create_store(initial_state: T) -> Store[T]` | Create a :class:`Store` with the given initial state. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `T` | `TypeVar('T')` |

## Classes

### `Store` (Generic[T])

Visibility: **PUBLIC** · A minimal pub-sub state container.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(initial_state: T) -> None` |  | PUBLIC |
| `get_state` | `def get_state() -> T` | Return the current state snapshot. | PUBLIC |
| `set_state` | `def set_state(updater: Callable[[T], T]) -> None` | Apply ``updater`` to the current state and notify listeners on change. | PUBLIC |
| `subscribe` | `def subscribe(listener: Callable[[T, T], None]) -> Callable[[], None]` | Register a listener called as ``listener(new_state, old_state)``. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_store` | `def create_store(initial_state: T) -> Store[T]` | Create a :class:`Store` with the given initial state. | PUBLIC |
