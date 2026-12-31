# `harness/encre/execution/kernel.py`

**Purpose** - Durable cross-process execution ownership over `StorePort`.

| Field | Value |
|---|---|
| Package | `harness.encre.execution` |
| Source | [kernel.py](../../../harness/encre/execution/kernel.py) |

Every mutation uses `StorePort.compare_and_swap`. A claim contains an owner id,
run id, claim token, monotonic fence and lease deadline. State or effect writers
must present the current fence. Exhausting the attempt budget commits a durable
`QUARANTINED` state before the conflict is raised, and `recover_orphaned()` only
requeues a record whose snapshot is unchanged at CAS time (a fresh claim or
heartbeat wins over a stale recovery sweep). The kernel owns no model, tool,
plugin or UI behavior.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `make_owner_id` | function | `def make_owner_id() -> str` | Return a stable-for-process owner identity with crash-detection data. | PUBLIC |
| `session_execution_id` | function | `def session_execution_id(session_id: str) -> str` | Return the canonical execution id guarding one conversation session. | PUBLIC |
| `get_execution_kernel` | function | `def get_execution_kernel() -> ExecutionKernel` | Return the process-wide kernel bound to the active store. | PUBLIC |
| `reset_execution_kernel` | function | `def reset_execution_kernel() -> None` | Drop the cached kernel after a host changes its StorePort. | PUBLIC |

## Classes

| Symbol | Kind | Purpose | Visibility |
|---|---|---|---|
| `ExecutionStatus` | enum | Durable lifecycle state. | PUBLIC |
| `ExecutionConflict` | exception | Live execution ownership conflict. | PUBLIC |
| `LostExecutionOwnership` | exception | Stale or superseded claim. | PUBLIC |
| `ExecutionClaim` | dataclass | Proof that a worker may mutate an execution. | PUBLIC |
| `ExecutionRecord` | dataclass | Persisted execution record. | PUBLIC |
| `ExecutionKernel` | class | Lease, fencing, settlement and recovery implementation. | PUBLIC |

## `ExecutionKernel` API

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `enqueue` | `def enqueue(execution_id: str, *, kind: str, payload: dict[str, Any] \| None=None) -> ExecutionRecord` | Create a queued record idempotently. | PUBLIC |
| `claim` | `def claim(execution_id: str, *, kind: str='task', payload: dict[str, Any] \| None=None, owner_id: str \| None=None) -> ExecutionClaim` | Acquire ownership or raise `ExecutionConflict`. | PUBLIC |
| `heartbeat` | `def heartbeat(claim: ExecutionClaim) -> ExecutionClaim` | Renew the lease under the current fence. | PUBLIC |
| `settle` | `def settle(claim: ExecutionClaim, status: ExecutionStatus, *, result: dict[str, Any] \| None=None, error: str='') -> ExecutionRecord` | Commit a waiting or terminal state. | PUBLIC |
| `cancel` | `def cancel(execution_id: str, *, reason: str='cancelled') -> ExecutionRecord \| None` | Cancel without a fence for explicit control paths. | PUBLIC |
| `update_payload` | `def update_payload(execution_id: str, values: dict[str, Any]) -> ExecutionRecord` | Merge non-ownership metadata via CAS; never changes status, owner, fence, claim token or result. | PUBLIC |
| `get` | `def get(execution_id: str) -> ExecutionRecord \| None` | Read one record. | PUBLIC |
| `is_record_live` | `def is_record_live(record: ExecutionRecord \| None) -> bool` | Check lease or local owner-process liveness. | PUBLIC |
| `list_records` | `def list_records() -> list[ExecutionRecord]` | Read every record under the root. | PUBLIC |
| `recover_orphaned` | `def recover_orphaned() -> list[ExecutionRecord]` | Requeue claimed records whose local owner died or lease expired. Unclaimed `QUEUED` records are skipped: they are waiting for an owner, not orphaned (recovering them repeatedly bumped `recovery_count` and rewrote the record on every sweep). | PUBLIC |
| `delete` | `def delete(execution_id: str) -> None` | Delete a record for maintenance or tests. | PUBLIC |


| `verify` | `def verify(self, claim: ExecutionClaim, *, now: float \| None=None) -> None` | Assert that ``claim`` is the live owner right now (fail-closed). |## `ExecutionClaim` members

| Member | Signature | Purpose |
|---|---|---|
| `valid` | `def valid(self, now: float \| None=None) -> bool` | — |

## `ExecutionRecord` members

| Member | Signature | Purpose |
|---|---|---|
| `to_dict` | `def to_dict(self) -> dict[str, Any]` | — |
| `to_bytes` | `def to_bytes(self) -> bytes` | — |
| `from_bytes` | `@classmethod def from_bytes(cls, raw: bytes) -> ExecutionRecord` | — |

## `ExecutionStatus` members

| Member | Signature | Purpose |
|---|---|---|
| `active` | `@property def active() -> bool` | — |
