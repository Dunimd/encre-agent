# `harness/encre/swarm/blackboard.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.swarm` |
| Size | 156 lines |
| Tag | — |
| `__all__` | — |
| Source | [blackboard.py](../../../harness/encre/swarm/blackboard.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BlackboardEntry` | class | `class BlackboardEntry` | One stored value on the blackboard. | PUBLIC |
| `EncreBlackboard` | class | `class EncreBlackboard` | Shared knowledge board for multi-agent collaboration. | PUBLIC |

## Classes

### `BlackboardEntry`

Visibility: **PUBLIC** · One stored value on the blackboard.

| Field | Type | Default |
|---|---|---|
| `key` | `str` | `` |
| `value` | `Any` | `` |
| `version` | `int` | `` |
| `namespace` | `str` | `'default'` |
| `timestamp` | `float` | `field(default_factory=time.time)` |
| `owner` | `str` | `''` |

### `EncreBlackboard`

Visibility: **PUBLIC** · Shared knowledge board for multi-agent collaboration.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `put` | `def put(namespace: str, key: str, value: Any, owner: str='') -> int` |  | PUBLIC |
| `get` | `def get(namespace: str, key: str) -> tuple[Any, int] \| None` |  | PUBLIC |
| `get_all` | `def get_all(namespace: str) -> dict[str, Any]` |  | PUBLIC |
| `get_all_visible` | `def get_all_visible() -> str` |  | PUBLIC |
| `delete` | `def delete(namespace: str, key: str) -> bool` |  | PUBLIC |
| `compare_and_swap` | `def compare_and_swap(namespace: str, key: str, expected_version: int, new_value: Any) -> bool` |  | PUBLIC |
| `watch` | `async def watch(namespace: str, key: str, timeout: float=300.0) -> BlackboardEntry \| None` |  | PUBLIC |
| `_notify` | `def _notify(namespace: str, key: str, entry: BlackboardEntry) -> None` |  | INTERNAL |
| `reset` | `def reset() -> None` |  | PUBLIC |
