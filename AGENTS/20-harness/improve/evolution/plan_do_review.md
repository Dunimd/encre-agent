# `harness/encre/improve/evolution/plan_do_review.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 574 lines |
| Tag | — |
| `__all__` | PlanDoReviewEngine, ReviewGrade, RuntimePlan, StepNode, StepStatus, decompose_task, decompose_task_with_model, should_plan |
| Source | [plan_do_review.py](../../../../harness/encre/improve/evolution/plan_do_review.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `StepStatus` | class | `class StepStatus` |  | EXPOSED |
| `ReviewGrade` | class | `class ReviewGrade` |  | EXPOSED |
| `StepNode` | class | `class StepNode` |  | EXPOSED |
| `RuntimePlan` | class | `class RuntimePlan` | The live plan for the current session. | EXPOSED |
| `should_plan` | function | `def should_plan(task: str, max_turns: int=0) -> bool` | Plan when estimated complexity reaches the activation threshold. | EXPOSED |
| `decompose_task` | function | `def decompose_task(task: str) -> list[dict[str, str]]` | Turn a free-form task into an ordered list of step dicts. | EXPOSED |
| `decompose_task_with_model` | async function | `async def decompose_task_with_model(task: str, backend: Any, max_steps: int=12) -> list[dict[str, str]] \| None` | Model-assisted task decomposition (the rich path). | EXPOSED |
| `PlanDoReviewEngine` | class | `class PlanDoReviewEngine` | Plan-Do-Review autonomous loop engine. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_ToolCallRecord`, `_LIST_MARKER_RE`, `_SENTENCE_SPLIT_RE`, `_QUESTION_ENDINGS`, `_estimate_complexity`, `_parse_numbered_list`, `_parse_bullet_list`, `_summarize_args`

## Module constants

| Name | Value |
|---|---|
| `_LIST_MARKER_RE` | `re.compile('^\\s*(?:\\d+[.)]\|[-*])\\s+')` |
| `_SENTENCE_SPLIT_RE` | `re.compile('[.!?。！？]+[)」』\\]]*\\s+')` |
| `_QUESTION_ENDINGS` | `('?', '？')` |

## Classes

### `StepStatus` (Enum)

Visibility: **EXPOSED**

### `ReviewGrade` (Enum)

Visibility: **EXPOSED**

### `_ToolCallRecord`

Visibility: **INTERNAL**

| Field | Type | Default |
|---|---|---|
| `turn` | `int` | `` |
| `tool_name` | `str` | `` |
| `args_summary` | `str` | `` |
| `result_summary` | `str` | `` |
| `is_error` | `bool` | `` |
| `latency_ms` | `float` | `0.0` |
| `timestamp` | `float` | `field(default_factory=time.time)` |

### `StepNode`

Visibility: **EXPOSED**

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `description` | `str` | `` |
| `success_criteria` | `str` | `` |
| `status` | `StepStatus` | `StepStatus.PENDING` |
| `tool_calls` | `list[_ToolCallRecord]` | `field(default_factory=list)` |
| `result_summary` | `str` | `''` |
| `error` | `str` | `''` |
| `retry_count` | `int` | `0` |
| `max_retries` | `int` | `2` |
| `depends_on` | `list[str]` | `field(default_factory=list)` |
| `notes` | `list[str]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `summary_line` | `def summary_line() -> str` |  | PUBLIC |

### `RuntimePlan`

Visibility: **EXPOSED** · The live plan for the current session.

| Field | Type | Default |
|---|---|---|
| `original_task` | `str` | `''` |
| `steps` | `list[StepNode]` | `field(default_factory=list)` |
| `current_step_index` | `int` | `-1` |
| `created_at` | `float` | `field(default_factory=time.time)` |
| `completed_steps` | `int` | `0` |
| `failed_steps` | `int` | `0` |
| `total_tool_calls` | `int` | `0` |
| `retry_count` | `int` | `0` |
| `deep_reviews_done` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `current_step` | `@property def current_step() -> StepNode \| None` |  | PUBLIC |
| `is_complete` | `@property def is_complete() -> bool` |  | PUBLIC |
| `to_prompt_context` | `def to_prompt_context() -> str` | Build the progress block injected into the system prompt. | PUBLIC |

### `PlanDoReviewEngine`

Visibility: **EXPOSED** · Plan-Do-Review autonomous loop engine.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `initialize` | `def initialize(task: str, steps: list[dict[str, str]] \| None=None) -> None` | Build the step graph (capped at MAX_STEPS) and activate the engine. | PUBLIC |
| `start_next_step` | `def start_next_step() -> StepNode \| None` |  | PUBLIC |
| `mark_step_complete` | `def mark_step_complete(summary: str='') -> None` |  | PUBLIC |
| `mark_step_failed` | `def mark_step_failed(error: str='') -> None` |  | PUBLIC |
| `skip_current_step` | `def skip_current_step(reason: str='') -> None` |  | PUBLIC |
| `record_tool_call` | `def record_tool_call(turn: int, tool_name: str, args: dict[str, Any], result: str, is_error: bool, latency_ms: float=0.0) -> None` |  | PUBLIC |
| `lightweight_review` | `def lightweight_review() -> ReviewGrade` |  | PUBLIC |
| `needs_deep_review` | `def needs_deep_review() -> bool` |  | PUBLIC |
| `should_plan` | `def should_plan(task: str, max_turns: int=0) -> bool` |  | PUBLIC |
| `get_context` | `def get_context() -> str` |  | PUBLIC |
| `reset` | `def reset() -> None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `should_plan` | `def should_plan(task: str, max_turns: int=0) -> bool` | Plan when estimated complexity reaches the activation threshold. | EXPOSED |
| `decompose_task` | `def decompose_task(task: str) -> list[dict[str, str]]` | Turn a free-form task into an ordered list of step dicts. | EXPOSED |
| `decompose_task_with_model` | `async def decompose_task_with_model(task: str, backend: Any, max_steps: int=12) -> list[dict[str, str]] \| None` | Model-assisted task decomposition (the rich path). | EXPOSED |
