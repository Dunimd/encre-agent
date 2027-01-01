# `harness/encre/goal.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 529 lines |
| Tag | — |
| `__all__` | — |
| Source | [goal.py](../../harness/encre/goal.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GoalStatus` | class | `class GoalStatus` | Lifecycle states of a goal-driven execution run. | PUBLIC |
| `GoalDefinition` | class | `class GoalDefinition` | A verifiable goal for autonomous execution. | PUBLIC |
| `GoalResult` | class | `class GoalResult` |  | PUBLIC |
| `GoalEvent` | class | `class GoalEvent` | Events emitted during goal-driven execution. | PUBLIC |
| `GoalTurn` | class | `class GoalTurn` | One attempt's output plus the evidence the evaluator judges. | PUBLIC |
| `DelegationGoalExecutor` | class | `class DelegationGoalExecutor` | Execute one goal attempt through the loop's single delegation entry. | PUBLIC |
| `EncreGoalLoop` | class | `class EncreGoalLoop` | Single goal entry point: evaluator policy loop and agent-facing wrapper. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_VERIFY_EVIDENCE_TOOLS` | `frozenset({'test_run', 'lint_format', 'lsp', 'bash', 'powershell'})` |
| `logger` | `get_logger('encre.goal')` |
| `_loader` | `PromptLoader()` |

## Classes

### `GoalStatus` (Enum)

Visibility: **PUBLIC** · Lifecycle states of a goal-driven execution run.

### `GoalDefinition`

Visibility: **PUBLIC** · A verifiable goal for autonomous execution.

| Field | Type | Default |
|---|---|---|
| `description` | `str` | ```` |
| `success_criteria` | `str` | ```` |
| `max_attempts` | `int` | `20` |
| `timeout_seconds` | `int` | `3600` |
| `evaluator_model` | `str` | `''` |
| `evaluator_provider` | `str` | `''` |

### `GoalResult`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `status` | `GoalStatus` | ```` |
| `summary` | `str` | `''` |
| `attempts` | `int` | `0` |
| `elapsed_seconds` | `float` | `0.0` |
| `final_output` | `str` | `''` |
| `milestones` | `list[str]` | `field(default_factory=list)` |

### `GoalEvent`

Visibility: **PUBLIC** · Events emitted during goal-driven execution.

| Field | Type | Default |
|---|---|---|
| `status` | `GoalStatus` | ```` |
| `attempt` | `int` | `0` |
| `message` | `str` | `''` |

### `GoalTurn`

Visibility: **PUBLIC** · One attempt's output plus the evidence the evaluator judges.

| Field | Type | Default |
|---|---|---|
| `output` | `str` | `''` |
| `evidence` | `list[tuple[str, bool, str]]` | `field(default_factory=list)` |
| `error` | `str` | `''` |

### `DelegationGoalExecutor`

Visibility: **PUBLIC** · Execute one goal attempt through the loop's single delegation entry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(loop: Any) -> None` | Store the agent loop exposing ``submit_delegation``. | INTERNAL |
| `run_turn` | `async def run_turn(prompt: str, *, mode: AgentMode \| str \| None=None) -> GoalTurn` | Run ``prompt`` as one delegated attempt and fold its events. | PUBLIC |

### `EncreGoalLoop`

Visibility: **PUBLIC** · Single goal entry point: evaluator policy loop and agent-facing wrapper.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(agent: Any=None, description: str='', success_criteria: str='', max_attempts: int=20, timeout_seconds: int=3600, executor: Any=None, *, config: EncreConfig \| None=None) -> None` |  | INTERNAL |
| `_make_evaluator_backend` | `def _make_evaluator_backend(goal: GoalDefinition) -> BaseBackend` | Build the backend used for goal evaluation. | INTERNAL |
| `run` | `async def run(goal: GoalDefinition, on_attempt: Callable[[GoalEvent], None] \| None=None, mode: AgentMode \| str \| None=None, executor: Any=None) -> GoalResult` | Drive ``goal`` to a verdict through an injected turn executor. | PUBLIC |
| `_build_goal_prompt` | `def _build_goal_prompt(goal: GoalDefinition) -> str` | Render the initial goal prompt from the goal's template. | INTERNAL |
| `_evaluate` | `async def _evaluate(evaluator: BaseBackend, goal: GoalDefinition, trace: list[str], verify_evidence: list[tuple[str, bool, str]] \| None=None) -> dict[str, Any]` | Ask the evaluator model to check if the goal has been met. | INTERNAL |
| `runner` | `@property def runner() -> 'EncreGoalLoop'` | Return this single policy loop (no separate runner object). | PUBLIC |
| `_delegation_loop` | `def _delegation_loop() -> Any` | Return the agent loop exposing the single delegation entry. | INTERNAL |
| `execute` | `async def execute(description: str='', success_criteria: str='', max_attempts: int=20, timeout_seconds: int=3600, evaluator_model: str='', evaluator_provider: str='', on_progress: Callable[[GoalEvent], None] \| None=None) -> GoalResult` |  | PUBLIC |
