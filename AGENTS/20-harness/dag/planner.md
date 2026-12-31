# `harness/encre/dag/planner.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.team` |
| Size | 301 lines |
| Tag | — |
| `__all__` | — |
| Source | [planner.py](../../../harness/encre/dag/planner.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TaskNode` | class | `class TaskNode` | A single node in a team ``TaskTree`` (one unit of planned work). | PUBLIC |
| `TaskTree` | class | `class TaskTree` |  | PUBLIC |
| `EncreTaskPlanner` | class | `class EncreTaskPlanner` | LLM-driven hierarchical task decomposition. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_detect_pattern`, `_loader`, `_DEFAULT_PLAN_PROMPT`

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_PLAN_PROMPT` | `_loader.load('planner', category='team')` |

## Classes

### `TaskNode`

Visibility: **PUBLIC** · A single node in a team ``TaskTree`` (one unit of planned work).

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `name` | `str` | `` |
| `description` | `str` | `` |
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
| `goal` | `str` | `` |
| `nodes` | `dict[str, TaskNode]` | `` |
| `entry_nodes` | `list[str]` | `` |
| `exit_nodes` | `list[str]` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_ready_nodes` | `def get_ready_nodes() -> list[TaskNode]` |  | PUBLIC |
| `all_done` | `def all_done() -> bool` |  | PUBLIC |
| `has_failure` | `def has_failure() -> bool` |  | PUBLIC |

### `EncreTaskPlanner`

Visibility: **PUBLIC** · LLM-driven hierarchical task decomposition.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `decompose` | `async def decompose(goal: str, backend: Any=None, context: str='') -> TaskTree` | Decompose a goal into a task tree (async). | PUBLIC |
| `plan_with_backend` | `async def plan_with_backend(goal: str, backend: Any, context: str='') -> TaskTree \| None` | Model-driven planning: one bounded thinking-off LLM call. | PUBLIC |
| `plan` | `def plan(goal: str, _context: str='') -> TaskTree` | No-backend fallback: recognise a known workflow pattern or wrap | PUBLIC |
| `plan_with_llm` | `def plan_with_llm(goal: str, context: str, plan_prompt: str \| None=None) -> str` | Returns a structured prompt for an LLM to generate a task plan. | PUBLIC |
| `plan_from_json` | `@staticmethod def plan_from_json(goal: str, json_str: str) -> TaskTree` |  | PUBLIC |
| `_build_from_pattern` | `def _build_from_pattern(goal: str, pattern_key: str) -> TaskTree` |  | INTERNAL |
| `_simple_decompose` | `@staticmethod def _simple_decompose(goal: str) -> TaskTree` | Fallback: wrap the whole goal in one ``general`` role task node. | INTERNAL |

