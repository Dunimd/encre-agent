# `harness/encre/execution/__init__.py`

**Purpose** - Public exports for the durable execution ownership kernel.

| Field | Value |
|---|---|
| Package | `harness.encre.execution` |
| Source | [__init__.py](../../../harness/encre/execution/__init__.py) |

## Exposed API

| Symbol | Kind | Purpose | Visibility |
|---|---|---|---|
| `ExecutionClaim` | dataclass | Owner, run, token, fence and lease proof. | PUBLIC |
| `ExecutionConflict` | exception | A live owner already holds the execution. | PUBLIC |
| `ExecutionKernel` | class | Durable execution ownership implementation. | PUBLIC |
| `ExecutionRecord` | dataclass | Persisted execution state. | PUBLIC |
| `ExecutionStatus` | enum | Queued, running, waiting and terminal states. | PUBLIC |
| `LostExecutionOwnership` | exception | A stale fence attempted to mutate state. | PUBLIC |
| `get_execution_kernel` | function | Process-wide kernel bound to the active `StorePort`. | PUBLIC |
| `make_owner_id` | function | Host, PID and nonce owner identity. | PUBLIC |
| `reset_execution_kernel` | function | Drop the cached kernel after a store replacement. | PUBLIC |
| `session_execution_id` | function | Canonical execution id for one session. | PUBLIC |
