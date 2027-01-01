# `harness/encre/delegation/engine.py`

**Purpose** — The single delegation engine.

| Field | Value |
|---|---|
| Package | `harness.encre.delegation` |
| Size | 505 lines |
| Tag | — |
| `__all__` | DelegationEngine |
| Source | [engine.py](../../../harness/encre/delegation/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DelegationEngine` | class | `class DelegationEngine` | Spawn, track and collect delegated work through the agent, external-CLI and provider mechanisms. | EXPOSED |

## Module constants

| Name | Value |
|---|---|
| `_TERMINAL_STATUSES` | `frozenset({COMPLETED, FAILED, CANCELLED})` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_delegation_status` | `def _delegation_status(record: Any) -> DelegationStatus` | Map one durable execution record to the delegation status contract. | INTERNAL |

## Classes

### `DelegationEngine`

Visibility: **EXPOSED** · Implements `DelegationPort`.  Mechanism vs engine:
`SubAgentRunner` (in-process child loop), `SubAgentBundle` (external agent
CLI) and named `SubagentProvider`s (built-in `a2a` / `acp`) are the mechanisms; this
class is the only owner of spawn, handles, status, cancellation and result
normalisation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(agent_runner: Any, *, session: Any=None, event_bus: Any=None, execution_kernel: Any=None, providers: Mapping[str, Any] \| None=None) -> None` | Inject the mechanism, optional session/bus and the durable execution kernel; cancel queued orphaned delegations once per process/kernel via `_recover_orphaned_delegations` (WeakSet `_RECOVERED_KERNELS`), so constructing one engine per resumed session does not rescan/rewrite the execution store. | PUBLIC |
| `delegate` | `async def delegate(request: DelegationRequest) -> DelegationResult` | Run ``request`` to completion and return its result. | PUBLIC |
| `spawn` | `def spawn(request: DelegationRequest) -> DelegationHandle` | Start ``request`` in the background and return its handle. | PUBLIC |
| `wait` | `async def wait(handle: DelegationHandle) -> DelegationResult` | Await ``handle`` (cancellation tolerated). | PUBLIC |
| `cancel` | `def cancel(handle: DelegationHandle) -> None` | Request cancellation (idempotent). | PUBLIC |
| `status` | `def status(handle: DelegationHandle) -> DelegationStatus` | Current lifecycle state. | PUBLIC |
| `active` | `def active() -> list[DelegationHandle]` | Handles that are not terminal. | PUBLIC |
| `_execute` | `async def _execute(handle: DelegationHandle, claim: ExecutionClaim) -> DelegationResult` | Run one handle under its durable fence and settle the same record. | INTERNAL |
| `_run_agent` | `async def _run_agent(request: DelegationRequest) -> DelegationResult` | Route to `SubAgentRunner`. | INTERNAL |
| `_run_external_cli` | `async def _run_external_cli(request: DelegationRequest) -> DelegationResult` | Route to `SubAgentBundle`. | INTERNAL |
| `register_provider` | `def register_provider(name: str, provider: Any) -> None` | Register an async provider for `DelegationKind.PROVIDER` (non-empty name, callable `run`). | PUBLIC |
| `unregister_provider` | `def unregister_provider(name: str) -> bool` | Remove a registered provider; return whether it existed. | PUBLIC |
| `_resolve_provider` | `def _resolve_provider(name: str) -> Any` | Look up a registered provider; lazily instantiate the built-in `a2a` / `acp` providers. | INTERNAL |
| `_run_provider` | `async def _run_provider(request: DelegationRequest) -> DelegationResult` | Dispatch to the named provider and require a `DelegationResult`. | INTERNAL |
| `_request_evolution_reflect` | `def _request_evolution_reflect(request: DelegationRequest, result: DelegationResult) -> None` | Delegation closure: a finished delegation queues a reflect duty (`engine.request_reflect(scope="buffer")`) so the Firmiana governor consolidates the fresh memory candidates and reports on `firmiana-main`. Best effort; `COMPLETED` only. | INTERNAL |
| `cancel_by_id` | `def cancel_by_id(handle_id: str) -> DelegationStatus` | Cancel a delegation through its durable id (idempotent). | PUBLIC |

## Durable ownership

- `spawn()` claims a `delegation:<kind>` record in `ExecutionKernel` before creating a task. The claim, task creation, and heartbeat/task spawning run inside `guard.host_scope()`: a delegation started from an in-process plugin tool executes as host-owned work and does not inherit the plugin's in-process guard policy; plugin callbacks are rewrapped by `tools.runtime.submit_delegation` to re-enter the plugin scope.
- If claiming the record raises, `spawn()` keeps the failure on `handle.status = FAILED` and stores the raw `Type: message` on `handle.error`; no task is created. `wait()` on such a handle returns that stored error (and `content="Error: <error>"`) instead of the generic "no durable record" message, so sync callers surface the real launch failure.
- `status()`, `active()` and `wait()` read durable records; local task handles are execution carriers, not state authority.
- A long-running delegation renews its lease. Completion, failure and cancellation settle through the same fence.
- Orphaned delegation records are recovered at engine construction and cancelled because their runtime callbacks cannot be reconstructed safely.
