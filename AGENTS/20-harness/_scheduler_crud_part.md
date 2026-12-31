# `harness/encre/_scheduler_crud_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 456 lines |
| Tag | — |
| `__all__` | — |
| Source | [_scheduler_crud_part.py](../../harness/encre/_scheduler_crud_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_SchedulerCrudMixin`

## Classes

### `_SchedulerCrudMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `schedule` | `def schedule(name: str, prompt: str, cron: str='', fire_at: float \| None=None, max_failures: int=3, metadata: dict[str, Any] \| None=None, agent_config: dict[str, Any] \| None=None, model_index: int=-1, push_gateways: list[str] \| None=None, notify_policy: str='on_change') -> str` | Schedule a new job. Returns the job ID. | PUBLIC |
| `schedule_workflow` | `def schedule_workflow(name: str, dag_definition: str, cron: str='', fire_at: float \| None=None, max_failures: int=3, metadata: dict[str, Any] \| None=None) -> str` | Schedule a DAG workflow job. Returns the job ID. | PUBLIC |
| `cancel` | `def cancel(job_id: str) -> bool` | Cancel a pending or recurring job. | PUBLIC |
| `toggle_job` | `def toggle_job(job_id: str) -> bool` | Suspend or resume a job. Returns True if now running (resumed), False if suspended. | PUBLIC |
| `update_job` | `def update_job(job_id: str, *, name: str, prompt: str, cron: str, tag: str, model_index: int=-1, agent_config: dict[str, Any] \| None=None, push_gateways: list[str] \| None=None) -> bool` | Update a job's properties. Returns True on success. | PUBLIC |
| `delete_job` | `def delete_job(job_id: str) -> bool` | Remove a job configuration. Execution history is preserved. | PUBLIC |
| `_scheduler_records` | `def _scheduler_records() -> list[Any]` | Return durable records owned by the scheduler history surface. | INTERNAL |
| `_find_execution_record` | `def _find_execution_record(entry_id: str) -> Any \| None` | Resolve a stable execution id or a legacy ``job_id_timestamp`` id. | INTERNAL |
| `delete_job_execution_by_session_id` | `def delete_job_execution_by_session_id(session_id: str) -> bool` | Delete every durable execution projection for ``session_id``. | PUBLIC |
| `delete_job_execution` | `def delete_job_execution(entry_id: str) -> str \| None` | Delete one execution record and return its sub-agent session id. | PUBLIC |
| `rename_job_execution` | `def rename_job_execution(entry_id: str, new_name: str) -> bool` | Store a per-entry display name on the durable record. | PUBLIC |
| `_invalidate_execution_cache` | `def _invalidate_execution_cache() -> None` | Drop memoised projections after any local execution mutation. | INTERNAL |
| `get_execution_history` | `def get_execution_history() -> list[JobExecution]` | Project all durable firings, newest first. | PUBLIC |
| `latest_executions` | `def latest_executions() -> dict[str, JobExecution]` | Return the newest durable firing projection for each job. | PUBLIC |
| `_failure_streak` | `def _failure_streak(job_id: str, *, ignore_active: bool=True) -> int` | Count consecutive failed terminal firings for ``job_id``. | INTERNAL |
| `_project_job` | `def _project_job(job: ScheduledJob, history: list[JobExecution] \| None=None) -> ScheduledJob` | Build the read-only runtime view of one job definition. | INTERNAL |
| `projected_job_state` | `def projected_job_state(job: ScheduledJob, latest: JobExecution \| None=None) -> JobState` | Overlay durable firing projections on the job definition state. | PUBLIC |
| `cancel_all` | `def cancel_all() -> int` | Cancel all jobs. Returns count of cancelled jobs. | PUBLIC |
| `get_job` | `def get_job(job_id: str) -> ScheduledJob \| None` | Return a projected view of one job definition. | PUBLIC |
| `list_jobs` | `def list_jobs(state: JobState \| None=None, include_finished: bool=False) -> list[ScheduledJob]` | List projected job views, optionally filtered by runtime state. | PUBLIC |
| `on_job_complete` | `def on_job_complete(callback: Callable[[ScheduledJob], None]) -> None` | Register a callback for job completion. | PUBLIC |
| `on_job_progress` | `def on_job_progress(callback: Callable[[ScheduledJob, str, dict[str, Any]], Awaitable[None]]) -> None` | Register an async callback for real-time job execution progress. | PUBLIC |
