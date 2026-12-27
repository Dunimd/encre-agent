# `harness/encre/swarm/session.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.swarm` |
| Size | 558 lines |
| Tag | — |
| `__all__` | — |
| Source | [session.py](../../../harness/encre/swarm/session.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SwarmEvent` | class | `class SwarmEvent` | Events emitted during swarm execution. | PUBLIC |
| `ConsensusResult` | class | `class ConsensusResult` | Outcome of the proposal-vote consensus step. | PUBLIC |
| `SwarmResult` | class | `class SwarmResult` | Final result of a swarm execution. | PUBLIC |
| `EncreSwarmSession` | class | `class EncreSwarmSession` | High-level swarm execution session attached to a EncreAgent. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `NODE_MAX_TURNS` | `30` |

## Classes

### `SwarmEvent`

Visibility: **PUBLIC** · Events emitted during swarm execution.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `` |
| `task_id` | `str` | `''` |
| `task_name` | `str` | `''` |
| `role` | `str` | `''` |
| `result` | `str` | `''` |
| `error` | `str` | `''` |
| `progress` | `float` | `0.0` |
| `consensus` | `Any` | `None` |
| `timestamp` | `float` | `field(default_factory=time.time)` |

### `ConsensusResult`

Visibility: **PUBLIC** · Outcome of the proposal-vote consensus step.

| Field | Type | Default |
|---|---|---|
| `outcome` | `str` | `` |
| `selected_task_id` | `str` | `''` |
| `vote_counts` | `dict[str, int]` | `field(default_factory=dict)` |
| `rationale` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |

### `SwarmResult`

Visibility: **PUBLIC** · Final result of a swarm execution.

| Field | Type | Default |
|---|---|---|
| `goal` | `str` | `` |
| `task_tree` | `TaskTree \| None` | `None` |
| `results` | `dict[str, str]` | `field(default_factory=dict)` |
| `blackboard` | `dict[str, Any]` | `field(default_factory=dict)` |
| `total_tasks` | `int` | `0` |
| `completed_tasks` | `int` | `0` |
| `failed_tasks` | `int` | `0` |
| `skipped_tasks` | `int` | `0` |
| `elapsed_seconds` | `float` | `0.0` |
| `summary` | `str` | `''` |
| `consensus` | `ConsensusResult \| None` | `None` |

### `EncreSwarmSession`

Visibility: **PUBLIC** · High-level swarm execution session attached to a EncreAgent.

| Field | Type | Default |
|---|---|---|
| `DEFAULT_ROLES` | `ClassVar[list]` | `[ROLE_ARCHITECT, ROLE_CODER, ROLE_REVIEWER, ROLE_TESTER, ROLE_DEBUGGER]` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(agent: Any, goal: str='', max_concurrent: int=5, enable_reviewer: bool=True, timeout_seconds: float=3600.0, delegate: Callable \| None=None) -> None` |  | PUBLIC |
| `execute` | `async def execute(goal: str='', max_concurrent: int=0, on_event: Callable[[SwarmEvent], None] \| None=None, node_progress_factory: Callable[[TaskNode], Any] \| None=None) -> SwarmResult` | Run the full swarm workflow for *goal*. | PUBLIC |
| `execute_streaming` | `async def execute_streaming(goal: str='') -> AsyncGenerator[SwarmEvent]` | Execute swarm and yield events as they happen. | PUBLIC |
| `_run_consensus` | `async def _run_consensus(proposals: list[tuple[str, str, str]], role_registry: RoleRegistry) -> ConsensusResult` | Run the proposal-vote consensus over completed task outputs. | INTERNAL |
| `_run_agent` | `async def _run_agent(node: TaskNode, role: Any, context: str, progress_callback: Any=None) -> str` | Execute a single node's prompt. | INTERNAL |
| `_reviewer_check` | `async def _reviewer_check(coder_node: TaskNode, result: str, role_registry: RoleRegistry) -> bool` | Run the reviewer role over a coder node's output. | INTERNAL |
| `_run_simple_agent` | `async def _run_simple_agent(role: Any, prompt: str) -> str` | Run a brief one-shot agent for the reviewer gate. | INTERNAL |
| `_build_context` | `def _build_context(node: TaskNode, task_tree: TaskTree, blackboard: EncreBlackboard) -> str` | Build the prompt context: goal, dependency outputs, blackboard. | INTERNAL |
