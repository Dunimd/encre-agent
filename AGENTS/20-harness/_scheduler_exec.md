# `harness/encre/_scheduler_exec.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 584 lines |
| Tag | — |
| `__all__` | — |
| Source | [_scheduler_exec.py](../../harness/encre/_scheduler_exec.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_SchedulerExecMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.scheduler')` |

## Classes

### `_SchedulerExecMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `start` | `async def start(agent_factory: Callable[[dict[str, Any] \| None], Any]) -> None` | Start the background scheduler loop. | PUBLIC |
| `stop` | `async def stop() -> None` | Stop the scheduler loop. | PUBLIC |
| `_loop` | `async def _loop() -> None` | Main scheduler loop -- polls for due jobs. | INTERNAL |
| `_spawn_job` | `def _spawn_job(job: ScheduledJob) -> None` | Launch a job as an independent, unrestricted background task. | INTERNAL |
| `_execute_job` | `async def _execute_job(job: ScheduledJob) -> None` | Claim one firing and own its durable execution lifecycle. A non-DAG run's sub-agent session id is prefixed with the sanitized `job.metadata["session_prefix"]` when present, so jobs can route their runs into a host session namespace. | INTERNAL |
| `_notify_finished` | `async def _notify_finished(job: ScheduledJob, execution: JobExecution) -> None` | Broadcast the settled terminal projection to transport listeners. | INTERNAL |
| `_publish_completion` | `def _publish_completion(job: ScheduledJob, execution: JobExecution) -> None` | Publish the terminal event, honouring the job's notify policy. | INTERNAL |
| `_settle_schedule_claim` | `def _settle_schedule_claim(claim: Any, status: ExecutionStatus, error: str) -> None` | Close the per-job scheduler mutex under its current fence. | INTERNAL |
| `_settle_run_claim` | `def _settle_run_claim(claim: Any, status: ExecutionStatus, execution: JobExecution, error: str) -> None` | Persist the final history projection on the firing record. | INTERNAL |
| `_heartbeat_claims` | `async def _heartbeat_claims(claims: list[Any]) -> None` | Keep the schedule mutex and current firing leases alive. | INTERNAL |
| `_execute_claimed_job` | `async def _execute_claimed_job(job: ScheduledJob, exec_entry: JobExecution) -> ExecutionStatus` | Execute a single scheduled job; non-DAG delegations forward `job.metadata` as `origin_metadata`. | INTERNAL |
