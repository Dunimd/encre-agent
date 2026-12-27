# `harness/encre/dag/executor.py`

**Purpose** — Async DAG workflow executor that runs `TaskTree` nodes in dependency order. Node
status is a **projection of durable `ExecutionKernel` records** (key
`dag:<run_id>:<node_id>`), not process-local authority: `NodeResult` is rebuilt from the
record via `NodeResult.from_record`, and a restarted process rebuilds the graph view with
`project()`. Independent nodes run concurrently (optionally bounded by a semaphore); failures
propagate downstream by marking dependents `skipped`.

| Field | Value |
|---|---|
| Package | `harness.encre.dag` |
| Size | 703 lines |
| Tag | — |
| Source | [executor.py](../../../harness/encre/dag/executor.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SkipNodeError` | class | `class SkipNodeError` | Raise inside a node runner to skip this node (no error logged). | PUBLIC |
| `NodeResult` | class | `class NodeResult` | Projection of a single DAG node's durable execution record. | PUBLIC |
| `DagExecutionResult` | class | `class DagExecutionResult` | Aggregated result of a full DAG workflow execution. | PUBLIC |
| `DagExecutor` | class | `class DagExecutor` | Async DAG workflow executor. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_STATUS_LABELS` | durable `ExecutionStatus` -> node status label (`completed`/`failed`/`skipped`/`running`/`queued`/`waiting`) |

## Module functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_dependency_skip_reason` | `def _dependency_skip_reason(node: TaskNode, node_results: dict[str, NodeResult]) -> str` | Skip reason when a dependency failed or was skipped; single rule shared by live scheduling and restart rebuild. | INTERNAL |

## Classes

### `SkipNodeError` (Exception)

Visibility: **PUBLIC** · Raise inside a node runner to skip this node (no error logged).

### `NodeResult`

Visibility: **PUBLIC** · Projection of a single DAG node's durable execution record. Never the
fact source; the `ExecutionKernel` record is.

| Field | Type | Default |
|---|---|---|
| `node_id` | `str` | `` |
| `node_name` | `str` | `` |
| `status` | `str` | `` |
| `result` | `str` | `''` |
| `error` | `str` | `''` |
| `started_at` | `float` | `0.0` |
| `finished_at` | `float` | `0.0` |
| `attempts` | `int` | `1` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_record` | `@classmethod def from_record(record: Any) -> NodeResult` | Rebuild the projection from a durable record; the stored `status_label` wins over the coarse durable status. | PUBLIC |

### `DagExecutionResult`

Visibility: **PUBLIC** · Aggregated result of a full DAG workflow execution.

| Field | Type | Default |
|---|---|---|
| `goal` | `str` | `` |
| `success` | `bool` | `` |
| `node_results` | `dict[str, NodeResult]` | `field(default_factory=dict)` |
| `total_duration` | `float` | `0.0` |
| `error` | `str` | `''` |

### `DagExecutor`

Visibility: **PUBLIC** · Async DAG workflow executor. Owns no node-status authority: `_node_results`
is rebuilt from durable records; the queue is only this process's scheduling transport.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(runner: NodeRunner, max_retries: int=2, retry_delay: float=1.0, fail_fast: bool=False, max_concurrent: int=0, blackboard: Any=None, reviewer_gate: ReviewerGate \| None=None, execution_kernel: Any=None) -> None` | Store the runner, retry/cancel policy, collaboration hooks and the execution kernel (defaults to `get_execution_kernel()`). | PUBLIC |
| `cancel` | `def cancel() -> None` | Request cooperative cancellation. | PUBLIC |
| `run` | `async def run(tree: TaskTree, context: dict[str, Any] \| None=None, progress_cb: Callable[[str, NodeResult], Any] \| None=None) -> DagExecutionResult` | Execute a `TaskTree` from root to leaves, excluding already-settled nodes. | PUBLIC |
| `project` | `def project(tree: TaskTree) -> dict[str, NodeResult]` | Rebuild the node view from durable records for this run; only settled records are projected so a restart re-queues the rest. | PUBLIC |
| `_execution_id` | `def _execution_id(nid: str) -> str` | Canonical durable execution id for one node (`dag:<run_id>:<node_id>`). | INTERNAL |
| `_has_failure` | `def _has_failure() -> bool` | Whether any projected node failed. | INTERNAL |
| `_mark_skipped` | `def _mark_skipped(nid: str, node: TaskNode, note: str) -> NodeResult` | Persist a transitively-skipped node (`enqueue` + `cancel`) and return its projection. | INTERNAL |
| `_notify` | `async def _notify(cb: Callable[..., Any] \| None, *args: Any) -> None` | Invoke a sync-or-async callback, swallowing its failures. | INTERNAL |
| `_run_node` | `async def _run_node(nid: str, node: TaskNode) -> NodeResult` | Claim the durable record, run the node, settle it, and project the settled record. | INTERNAL |
| `_heartbeat_claim` | `async def _heartbeat_claim(claim: Any, nid: str) -> None` | Keep one node claim live while its runner is active. | INTERNAL |
| `_settle_claim` | `def _settle_claim(claim: Any, status: ExecutionStatus, error: str='', result: NodeResult \| None=None) -> Any` | Settle one node claim, persisting the full node projection; returns the settled record or `None` on a stale fence. | INTERNAL |
| `_execute_node` | `async def _execute_node(nid: str, node: TaskNode) -> NodeResult` | Run a single node with retry logic, the reviewer gate, and a blackboard write on success. | INTERNAL |
| `_schedule_pass` | `async def _schedule_pass(tree: TaskTree, enqueued: set[str], progress_cb: Callable[[str, NodeResult], Any] \| None) -> bool` | One scheduling pass over unresolved nodes. | INTERNAL |
| `_deps_met` | `def _deps_met(node: TaskNode) -> bool` | Check whether all dependencies of *node* are completed (from the projection). | INTERNAL |
| `_validate` | `def _validate(tree: TaskTree) -> str \| None` | Validate the DAG: check for missing deps and obvious cycles. | INTERNAL |
| `_build_result` | `def _build_result(success: bool, error: str='', duration: float=0.0) -> DagExecutionResult` | Assemble the aggregated result from the node projection. | INTERNAL |
