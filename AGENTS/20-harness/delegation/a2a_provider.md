# `harness/encre/delegation/a2a_provider.py`

**Purpose** — A2A (Agent-to-Agent) subagent provider for the delegation engine.

| Field | Value |
|---|---|
| Package | `harness.encre.delegation` |
| Size | 236 lines |
| Tag | — |
| `__all__` | A2AProvider |
| Source | [a2a_provider.py](../../../harness/encre/delegation/a2a_provider.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `A2AProvider` | class | `class A2AProvider` | Run one prompt against a remote A2A agent via `A2AClient` (imported lazily). | EXPOSED |

## Classes

### `A2AProvider`

Visibility: **EXPOSED** · Implements `SubagentProvider`. A2A client construction is lazy so core loops do not import `encre.a2a`; transport result states map onto `DelegationResult` (`completed`, `failed`/`rejected`, `canceled`).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(client_factory: Any=None) -> None` | Optional client factory receives `(base_url, timeout=..., auth=...)`; defaults to `A2AClient`. | PUBLIC |
| `_build_client` | `def _build_client(base_url: str, *, timeout: float, auth: Any, http_client: Any=None) -> Any` | Construct the A2A client lazily. | INTERNAL |
| `_close_client` | `async def _close_client(client: Any) -> None` | Close the client after a run, swallowing close failures at debug level. | INTERNAL |
| `_cancel_remote` | `async def _cancel_remote(client: Any) -> None` | Best-effort remote task cancel on local cancellation (`last_task_id` + `cancel_task`). | INTERNAL |
| `normalize` | `def normalize(task: Any) -> DelegationResult` | Map an A2A task payload onto `DelegationResult`. | PUBLIC |
| `run` | `async def run(request: DelegationRequest) -> DelegationResult` | Read `base_url` / `timeout_s` / `provider_options`, call `send_and_wait`, close client. | PUBLIC |
