# `harness/encre/dag/model.py`

**Purpose** — Task graph data model shared by ``dag`` and ``swarm`` (no swarm dependency).

| Field | Value |
|---|---|
| Package | `harness.encre.dag` |
| Size | 87 lines |
| Tag | — |
| `__all__` | — |
| Source | [model.py](../../../harness/encre/dag/model.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TaskNode` | class | `class TaskNode` | A single node in a swarm ``TaskTree`` (one unit of planned work). | PUBLIC |
| `TaskTree` | class | `class TaskTree` |  | PUBLIC |

## Classes

### `TaskNode`

Visibility: **PUBLIC** · A single node in a swarm ``TaskTree`` (one unit of planned work).

| Field | Type | Default |
|---|---|---|
| `id` | `str` | ```` |
| `name` | `str` | ```` |
| `description` | `str` | ```` |
| `assigned_role` | `str` | `'general'` |
| `dependencies` | `list[str]` | `field(default_factory=list)` |
| `priority` | `int` | `0` |
| `status` | `str` | `'pending'` |
| `result` | `str` | `''` |
| `error` | `str` | `''` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

### `TaskTree`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `goal` | `str` | ```` |
| `nodes` | `dict[str, TaskNode]` | ```` |
| `entry_nodes` | `list[str]` | ```` |
| `exit_nodes` | `list[str]` | ```` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_ready_nodes` | `def get_ready_nodes() -> list[TaskNode]` |  | PUBLIC |
| `all_done` | `def all_done() -> bool` |  | PUBLIC |
| `has_failure` | `def has_failure() -> bool` |  | PUBLIC |
