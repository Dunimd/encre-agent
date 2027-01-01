# `harness/encre/scheduler.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 561 lines |
| Tag | — |
| `__all__` | — |
| Source | [scheduler.py](../../harness/encre/scheduler.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CommitmentWatcher` | class | `class CommitmentWatcher` | Pure consumer of the governor's `commitment_due` announcements: wraps one announcement into a WakeIntent and dispatches it. Runs no scan loop of its own (exactly one scanner lives in the Firmiana governor). | PUBLIC |
| `EncreScheduler` | class | `class EncreScheduler` | Persistent cron-based job scheduler for autonomous agent workflows. | PUBLIC |

## Classes

### `CommitmentWatcher`

Visibility: **PUBLIC** · Pure consumer of the governor's `commitment_due`
announcements.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(scheduler: EncreScheduler, push_gateways: list[str] \| Callable[[], list[str]] \| None=None, agent_config: dict[str, Any] \| None=None) -> None` | Bind the scheduler and the push-gateway list/provider. | PUBLIC |
| `on_commitment_due` | `def on_commitment_due(payload: dict[str, Any]) -> WakeIntent \| None` | Handle one `commitment_due` announcement (the governor already wrote the stage metadata): build and dispatch. | PUBLIC |
| `_dispatch` | `def _dispatch(intent: WakeIntent) -> None` | Hand the intent to the scheduler's standard one-shot pipeline. | INTERNAL |

### `EncreScheduler`

Visibility: **PUBLIC** · Persistent cron-based job scheduler for autonomous agent workflows.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(durable_path: str='', poll_interval_seconds: float=30.0, execution_kernel: Any=None) -> None` | Bind durable storage and the execution ownership kernel. | PUBLIC |
| `schedule` | `def schedule(name: str, prompt: str, cron: str='', fire_at: float \| None=None, max_failures: int=3, metadata: dict[str, Any] \| None=None, agent_config: dict[str, Any] \| None=None, model_index: int=-1, push_gateways: list[str] \| None=None) -> str` | Schedule a new job. Returns the job ID. | PUBLIC |
| `schedule_workflow` | `def schedule_workflow(name: str, dag_definition: str, cron: str='', fire_at: float \| None=None, max_failures: int=3, metadata: dict[str, Any] \| None=None) -> str` | Schedule a DAG workflow job. Returns the job ID. | PUBLIC |
| `cancel` | `def cancel(job_id: str) -> bool` | Cancel a pending or recurring job. | PUBLIC |
| `toggle_job` | `def toggle_job(job_id: str) -> bool` | Suspend or resume a job. Returns True if now running (resumed), False if suspended. | PUBLIC |
| `update_job` | `def update_job(job_id: str, *, name: str, prompt: str, cron: str, tag: str, model_index: int=-1, agent_config: dict[str, Any] \| None=None, push_gateways: list[str] \| None=None) -> bool` | Update a job's properties. Returns True on success. | PUBLIC |
| `delete_job` | `def delete_job(job_id: str) -> bool` | Remove a job configuration. Execution history is preserved. | PUBLIC |
| `delete_job_execution_by_session_id` | `def delete_job_execution_by_session_id(session_id: str) -> bool` | Delete every durable firing record whose projection matches the session id. | PUBLIC |
| `delete_job_execution` | `def delete_job_execution(entry_id: str) -> str \| None` | Delete one firing by stable `execution_id` or legacy `job_id_timestamp`; returns its sub-agent session id. | PUBLIC |
| `rename_job_execution` | `def rename_job_execution(entry_id: str, new_name: str) -> bool` | Store a per-entry display name through `ExecutionKernel.update_payload`. | PUBLIC |
| `get_execution_history` | `def get_execution_history() -> list[JobExecution]` | Project every `scheduler_run` record, newest first. | PUBLIC |
| `latest_executions` | `def latest_executions() -> dict[str, JobExecution]` | Newest durable firing projection per job id. | PUBLIC |
| `projected_job_state` | `def projected_job_state(job: ScheduledJob, latest: JobExecution \| None=None) -> JobState` | Overlay durable firing projections on the job definition state. | PUBLIC |
| `cancel_all` | `def cancel_all() -> int` | Cancel all jobs. Returns count of cancelled jobs. | PUBLIC |
| `get_job` | `def get_job(job_id: str) -> ScheduledJob \| None` | Return a detached projected view of one job definition. | PUBLIC |
| `list_jobs` | `def list_jobs(state: JobState \| None=None, include_finished: bool=False) -> list[ScheduledJob]` | List detached projected job views, optionally filtered by runtime state. | PUBLIC |
| `on_job_complete` | `def on_job_complete(callback: Callable[[ScheduledJob], None]) -> None` | Register a callback for job completion. | PUBLIC |
| `on_job_progress` | `def on_job_progress(callback: Callable[[ScheduledJob, str, dict[str, Any]], Awaitable[None]]) -> None` | Register an async callback for real-time job execution progress. | PUBLIC |
| `start` | `async def start(agent_factory: Callable[[dict[str, Any] \| None], Any]) -> None` | Start the background scheduler loop. | PUBLIC |
| `stop` | `async def stop() -> None` | Stop the scheduler loop. | PUBLIC |
| `_emit_execution_snapshot` | `async def _emit_execution_snapshot(job: ScheduledJob, execution: JobExecution, messages: list[dict[str, Any]]) -> None` | Publish the current canonical sub-agent transcript to clients. | INTERNAL |
| `_execute_dag_job` | `async def _execute_dag_job(job: ScheduledJob, parent_agent: Any, event_callback: Any=None, workflow_id: str='') -> tuple[list[str], bool, str]` | Execute a scheduled DAG with a stable workflow id; returns `(session_ids, success, summary)`. | INTERNAL |
| `_run_dag_node_sub_agent` | `async def _run_dag_node_sub_agent(parent_agent: Any, prompt: str, node_name: str, event_callback: Any=None) -> tuple[str \| None, str]` | Run a single DAG node via `EncreLoop.submit_delegation`. | INTERNAL |
| `_recover_interrupted_runs` | `def _recover_interrupted_runs() -> None` | Close expired firings as failed without touching live owners. | INTERNAL |
| `_migrate_history` | `def _migrate_history(entries: dict[tuple[str, float], JobExecution]) -> None` | Import legacy history once, then delete the old document. | INTERNAL |
| `_save` | `def _save() -> None` | Persist job definitions. | INTERNAL |
| `_load` | `def _load() -> None` | Load job definitions and migrate legacy execution history. | INTERNAL |

## Durable ownership

- `scheduler:<job_id>` is a cross-instance mutex that prevents two schedulers from running the same job concurrently.
- Every firing creates its own `scheduler_run:<job_id>:<uuid>` durable record; that record is the single authority for the history entry and live `RUNNING` state.
- A competing Scheduler instance receives `ExecutionConflict` and leaves the existing owner untouched.
- Both claims are renewed while the job runs and settled as completed, failed or cancelled.
- Runtime state, last result, failure streak, session identity and last firing time are projected from durable firing records; only the user-owned `CANCELLED` flag and the recurring `last_fired` schedule cursor persist on the job definition.
- `get_job` / `list_jobs` return detached projected copies; `_notify_finished` broadcasts only after the firing record has been settled.
- Job documents are read and written through `StorePort`; execution history lives only in `ExecutionKernel` records. `automation_history.json` is imported once and then removed.
