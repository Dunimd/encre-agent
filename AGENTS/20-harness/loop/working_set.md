# `harness/encre/loop/working_set.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 371 lines |
| Tag | — |
| `__all__` | — |
| Source | [working_set.py](../../../harness/encre/loop/working_set.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `WorkingSetManager` | class | `class WorkingSetManager` | Task stage, working set, and turn-summary management. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_WORKING_SET_PLAN_LIMIT`, `_plan_marker`

## Module constants

| Name | Value |
|---|---|
| `_WORKING_SET_PLAN_LIMIT` | `12` |

## Classes

### `WorkingSetManager`

Visibility: **PUBLIC** · Task stage, working set, and turn-summary management.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session: Any, state_mgr: Any, config: Any) -> None` |  | PUBLIC |
| `set_task_stage` | `def set_task_stage(stage: str, reason: str='') -> None` |  | PUBLIC |
| `infer_task_stage` | `def infer_task_stage(prompt: str, prepared: list[dict[str, Any]] \| None=None) -> str` |  | PUBLIC |
| `build_working_set` | `def build_working_set() -> dict[str, Any]` |  | PUBLIC |
| `_goal_header` | `def _goal_header() -> list[str]` | Title and progress lines for a live standing goal (empty otherwise). | INTERNAL |
| `_plans_snapshot` | `def _plans_snapshot() -> list[dict[str, Any]]` | Checklist snapshot for the working set. | INTERNAL |
| `_todo_row` | `@staticmethod def _todo_row(entry: Any) -> tuple[str, str, str]` |  | INTERNAL |
| `_summarize_args` | `def _summarize_args(args: dict[str, Any]) -> str` |  | INTERNAL |
| `refresh_working_set` | `def refresh_working_set(prompt: str, prepared: list[dict[str, Any]] \| None=None) -> None` |  | PUBLIC |
| `build_working_set_prompt` | `def build_working_set_prompt() -> str` |  | PUBLIC |
| `build_turn_summary` | `def build_turn_summary(turn_num: int, outcome: str, detail: str='') -> dict[str, Any]` |  | PUBLIC |
| `maybe_write_turn_summary` | `def maybe_write_turn_summary(outcome: str, detail: str='') -> None` |  | PUBLIC |
| `maybe_record_turn_summary` | `def maybe_record_turn_summary(prompt: str, prepared: list[dict[str, Any]], tool_outcomes: list[dict[str, Any]]) -> None` |  | PUBLIC |
| `get_turn_summaries` | `def get_turn_summaries() -> list[dict[str, Any]]` |  | PUBLIC |
| `build_turn_summary_prompt` | `def build_turn_summary_prompt() -> str` |  | PUBLIC |
| `build_stage_prompt` | `def build_stage_prompt() -> str` |  | PUBLIC |
| `record_delegate` | `def record_delegate(sub_agent_id: str, task: str) -> None` |  | PUBLIC |
| `record_sub_agent_handoff` | `def record_sub_agent_handoff(sub_agent_id: str, handoff: dict[str, Any]) -> None` | Record the structured handoff returned by a finished sub-agent. | PUBLIC |
| `get_sub_agent_next_actions` | `def get_sub_agent_next_actions() -> list[dict[str, Any]]` |  | PUBLIC |
| `clear_transient_state` | `def clear_transient_state() -> None` | Reset in-memory-only working-set state after a history rewrite. | PUBLIC |
| `record_stuck_event` | `def record_stuck_event(event: dict[str, Any]) -> None` |  | PUBLIC |
| `get_stuck_events` | `def get_stuck_events() -> list[dict[str, Any]]` |  | PUBLIC |
| `get_tool_semantics` | `def get_tool_semantics() -> dict[str, Any]` |  | PUBLIC |
| `set_tool_semantics` | `def set_tool_semantics(semantics: dict[str, Any]) -> None` |  | PUBLIC |

