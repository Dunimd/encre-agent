# `harness/encre/scheduler_models.py`

**Purpose** — Data models for the Encre Agent Harness scheduler.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 433 lines |
| Tag | — |
| `__all__` | — |
| Source | [scheduler_models.py](../../harness/encre/scheduler_models.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ScheduleType` | class | `class ScheduleType` |  | PUBLIC |
| `JobState` | class | `class JobState` |  | PUBLIC |
| `CronSchedule` | class | `class CronSchedule` | 5-field cron expression: minute hour dom month dow | PUBLIC |
| `JobExecution` | class | `class JobExecution` | Read-only projection of one durable `scheduler_run` record. | PUBLIC |
| `ScheduledJob` | class | `class ScheduledJob` | A job scheduled for future execution. | PUBLIC |
| `WakeIntent` | class | `class WakeIntent` | Core -> Harness contract for a commitment wake. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_EXECUTION_STATE_LABELS`, `_build_wake_prompt`

## Classes

### `ScheduleType` (Enum)

Visibility: **PUBLIC**

### `JobState` (Enum)

Visibility: **PUBLIC**

### `CronSchedule`

Visibility: **PUBLIC** · 5-field cron expression: minute hour dom month dow

| Field | Type | Default |
|---|---|---|
| `minute` | `str` | `'*'` |
| `hour` | `str` | `'*'` |
| `day_of_month` | `str` | `'*'` |
| `month` | `str` | `'*'` |
| `day_of_week` | `str` | `'*'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `parse` | `@classmethod def parse(expr: str) -> CronSchedule` |  | PUBLIC |
| `to_expression` | `def to_expression() -> str` |  | PUBLIC |
| `_match_field` | `def _match_field(value: int, field: str) -> bool` | Check if a numeric value matches a cron field. | INTERNAL |
| `_normalize_dow` | `@staticmethod def _normalize_dow(field: str) -> str` | Convert named days to numbers. Cron: 0=Sun, 1=Mon, ..., 6=Sat, 7=Sun. | INTERNAL |
| `_weekday_cron` | `@staticmethod def _weekday_cron(year: int, month: int, day: int) -> int` | Return cron-style weekday (0=Sun, 1=Mon, ..., 6=Sat). | INTERNAL |
| `next_fire` | `def next_fire(from_ts: float \| None=None) -> float \| None` | Calculate the next fire time from the given timestamp in the configured timezone. | PUBLIC |

### `JobExecution`

Visibility: **PUBLIC** · Read-only projection of one durable `scheduler_run`
record owned by `ExecutionKernel`. The sub-agent transcript stays under
`<data_dir>/sub_agents/<session_id>/`; this value object carries only the
lightweight history fields used by the automation UI.

| Field | Type | Default |
|---|---|---|
| `time` | `float` | `` |
| `state` | `str` | `` |
| `result` | `str` | `` |
| `session_id` | `str \| None` | `None` |
| `fail_count` | `int` | `0` |
| `name` | `str` | `''` |
| `job_id` | `str` | `''` |
| `execution_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `entry_id` | `@property def entry_id() -> str` | Stable history identity (`execution_id`, legacy `job_id_time` fallback). | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialize the projection. | PUBLIC |
| `from_record` | `@classmethod def from_record(record: Any) -> JobExecution` | Project a durable `scheduler_run` record into a history entry. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> JobExecution` | Decode a legacy `automation_history.json` row for one-time migration. | PUBLIC |

### `ScheduledJob`

Visibility: **PUBLIC** · A job scheduled for future execution.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `name` | `str` | `` |
| `prompt` | `str` | `` |
| `schedule_type` | `ScheduleType` | `` |
| `cron` | `CronSchedule \| None` | `None` |
| `fire_at` | `float \| None` | `None` |
| `state` | `JobState` | `JobState.PENDING` |
| `created_at` | `float` | `field(default_factory=time.time)` |
| `last_fired` | `float \| None` | `None` |
| `last_result` | `str \| None` | `None` |
| `fail_count` | `int` | `0` |
| `max_failures` | `int` | `3` |
| `suspended` | `bool` | `False` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |
| `model_index` | `int` | `-1` |
| `session_id` | `str \| None` | `None` |
| `executions` | `list[JobExecution]` | `field(default_factory=list)` |
| `_agent_config` | `dict[str, Any] \| None` | `None` |
| `dag_definition` | `str` | `''` |
| `push_gateways` | `list[str]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> ScheduledJob` |  | PUBLIC |

### `WakeIntent`

Visibility: **PUBLIC** · Core -> Harness contract for a commitment wake.

| Field | Type | Default |
|---|---|---|
| `commitment_id` | `str` | `` |
| `content` | `str` | `` |
| `deadline_ts` | `float` | `` |
| `notify_stage` | `int` | `` |
| `max_reminds` | `int` | `` |
| `prompt` | `str` | `` |
| `push_gateways` | `list[str]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |

