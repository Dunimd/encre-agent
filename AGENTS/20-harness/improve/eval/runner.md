# `harness/encre/improve/eval/runner.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.eval` |
| Size | 404 lines |
| Tag | — |
| `__all__` | — |
| Source | [runner.py](../../../../harness/encre/improve/eval/runner.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EvalTask` | class | `class EvalTask` | A single evaluation task for the agent. | PUBLIC |
| `EvalResult` | class | `class EvalResult` | Result of a single evaluation task. | PUBLIC |
| `EvalSummary` | class | `class EvalSummary` | Aggregated results across multiple tasks. | PUBLIC |
| `EvalRunner` | class | `class EvalRunner` | Runs evaluation tasks against an Encre agent. | PUBLIC |

## Classes

### `EvalTask`

Visibility: **PUBLIC** · A single evaluation task for the agent.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `prompt` | `str` | `` |
| `success_criteria` | `str` | `` |
| `evaluator_template` | `str` | `''` |
| `timeout` | `int` | `120` |
| `required_tools` | `list[str]` | `field(default_factory=list)` |
| `expected_output_patterns` | `list[str]` | `field(default_factory=list)` |
| `verify_commands` | `list[str]` | `field(default_factory=list)` |
| `verify_cwd` | `str` | `''` |
| `file_assertions` | `dict[str, str]` | `field(default_factory=dict)` |

### `EvalResult`

Visibility: **PUBLIC** · Result of a single evaluation task.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `passed` | `bool` | `` |
| `score` | `float` | `` |
| `output` | `str` | `` |
| `error` | `str` | `''` |
| `latency_ms` | `float` | `0.0` |
| `tool_calls` | `int` | `0` |
| `turns` | `int` | `0` |

### `EvalSummary`

Visibility: **PUBLIC** · Aggregated results across multiple tasks.

| Field | Type | Default |
|---|---|---|
| `total` | `int` | `0` |
| `passed` | `int` | `0` |
| `failed` | `int` | `0` |
| `total_score` | `float` | `0.0` |
| `tasks` | `list[EvalResult]` | `field(default_factory=list)` |
| `started_at` | `str` | `''` |
| `duration_ms` | `float` | `0.0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `pass_rate` | `@property def pass_rate() -> float` | Fraction of tasks that passed (``passed / total``). | PUBLIC |
| `average_score` | `@property def average_score() -> float` | Mean score across all tasks (``total_score / total``). | PUBLIC |

### `EvalRunner`

Visibility: **PUBLIC** · Runs evaluation tasks against an Encre agent.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: EncreConfig, keep_session: bool=False) -> None` |  | PUBLIC |
| `_get_agent` | `async def _get_agent() -> EncreAgent` | Return a (possibly reused) agent instance for the next task. | INTERNAL |
| `run` | `async def run(task: EvalTask) -> EvalResult` | Run a single evaluation task and return the result. | PUBLIC |
| `_score_evidence` | `async def _score_evidence(task: EvalTask) -> tuple[bool, str]` | Run evidence checks for a task. | INTERNAL |
| `_score_output` | `def _score_output(output: str, task: EvalTask) -> float` | Score the agent output against success criteria. | INTERNAL |
| `run_batch` | `async def run_batch(tasks: list[EvalTask], parallel: bool=False) -> EvalSummary` | Run multiple evaluation tasks and return aggregated results. | PUBLIC |
| `run_curve` | `async def run_curve(tasks: list[EvalTask], rounds: int, *, curve_path: str='') -> list[dict]` | Run the fixed suite per round and append pass-rate + effort metrics to `eval_curve.jsonl`. | PUBLIC |
| `summary_to_json` | `def summary_to_json(summary: EvalSummary) -> str` | Serialize evaluation summary to JSON. | PUBLIC |
