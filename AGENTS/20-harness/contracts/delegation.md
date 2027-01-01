# `harness/encre/contracts/delegation.py`

**Purpose** — Delegation contracts: the data the kernel hands to the delegation engine.

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 195 lines |
| Tag | — |
| `__all__` | DelegationHandle, DelegationKind, DelegationRequest, DelegationResult, DelegationStatus, SubagentProvider |
| Source | [delegation.py](../../../harness/encre/contracts/delegation.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DelegationKind` | class | `class DelegationKind(str, Enum)` | What kind of executor a delegation is routed to. | EXPOSED |
| `DelegationStatus` | class | `class DelegationStatus(str, Enum)` | Lifecycle state of one delegation handle. | EXPOSED |
| `DelegationRequest` | class | `class DelegationRequest` | Everything the delegation engine needs to run one unit of work. | EXPOSED |
| `DelegationResult` | class | `class DelegationResult` | Normalised outcome of one delegation, whatever mechanism ran it. | EXPOSED |
| `DelegationHandle` | class | `class DelegationHandle` | Identity and state of one in-flight (or finished) delegation. | EXPOSED |
| `SubagentProvider` | class | `class SubagentProvider(Protocol)` | Async executor protocol for `PROVIDER` delegations. | EXPOSED |

## Classes

### `DelegationKind` (str, Enum)

Visibility: **EXPOSED** · What kind of executor a delegation is routed to.

| Member | Value | Purpose |
|---|---|---|
| `AGENT` | `"agent"` | In-process child loop (`SubAgentRunner`). |
| `EXTERNAL_CLI` | `"external_cli"` | External agent CLI (`SubAgentBundle`). |
| `PROVIDER` | `"provider"` | Named async provider registered on the engine (`provider`, `provider_options`). |

### `DelegationStatus` (str, Enum)

Visibility: **EXPOSED** · Lifecycle state of one delegation handle.

| Member | Value |
|---|---|
| `PENDING` | `"pending"` |
| `RUNNING` | `"running"` |
| `COMPLETED` | `"completed"` |
| `FAILED` | `"failed"` |
| `CANCELLED` | `"cancelled"` |

### `DelegationRequest`

Visibility: **EXPOSED** · Everything the delegation engine needs to run one unit of work.

| Field | Type | Purpose |
|---|---|---|
| `prompt` | `str` | The delegated task text. |
| `system_prompt` | `str` | Role/system prompt for the child. |
| `max_turns` | `int` | Turn ceiling (0 = backend default). |
| `max_tokens` | `int` | Output-token override (0 = inherit the parent). |
| `model` / `api_key` / `base_url` | `str` | Per-delegation model overrides (empty = inherit). |
| `tool_policy` | `str` | `all` / `readonly` / `no_writes` / `memory` (`memory_*` tools only, used by Firmiana's memory-review runs). |
| `session_id` | `str \| None` | Pre-assigned child session id. |
| `resume_session_id` | `str \| None` | Continue a persisted sub-agent session owned by the parent session; `session_id` is ignored. |
| `cache_context` | `Any` | Prefix-cache handoff (see `CacheContext`). |
| `permission_mode` | `str` | Requested mode; clamped to the parent by Rust. |
| `model_index` | `int \| None` | Pinned provider/model entry. |
| `origin_metadata` | `dict[str, Any] \| None` | Provenance stamp (autonomy/self-runs). |
| `progress_callback` | `Any` | Live transcript snapshots. |
| `event_callback` | `Any` | Raw streaming events. |
| `kind` | `DelegationKind` | Selects the mechanism. |
| `mode` | `Any` | Per-request agent mode override (`None` inherits). |
| `isolated` | `bool` | Run the child in a temporary worktree bound to the child `config.workspace` (no process-wide chdir) and sync changed files back against a baseline. |
| `name` / `command` / `timeout_s` / `env_allowlist` / `cwd` / `max_output_chars` | — | `EXTERNAL_CLI` only. |
| `provider` / `provider_options` | `str` / `dict[str, Any]` | `PROVIDER` only: registered provider name and its settings. |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `agent_kwargs` | `def agent_kwargs() -> dict[str, Any]` | Keyword arguments for `SubAgentRunner.run`. | PUBLIC |

### `DelegationResult`

Visibility: **EXPOSED** · Normalised outcome of one delegation, whatever mechanism ran it.

| Field | Type | Purpose |
|---|---|---|
| `content` | `str` | Final assistant text (or the error message). |
| `messages` | `list[dict[str, Any]]` | Child transcript. |
| `session_id` | `str \| None` | Child session id. |
| `references` | `list[Any]` | Streamed references. |
| `handoff` | `dict[str, Any] \| None` | Structured `<handoff>` block. |
| `status` | `DelegationStatus` | Terminal lifecycle state. |
| `error` | `str` | Failure detail when `status` is `failed`. |
| `cancelled` | `bool` | True when the parent cancelled the run. |
| `exit_code` | `int \| None` | External CLI exit code (when available). |
| `duration_s` | `float` | Wall-clock duration. |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `as_mapping` | `def as_mapping() -> dict[str, Any]` | Return the historical sub-agent result dict shape. A failed result carries `error_message`; when `content` is empty it is filled with `Error: <reason>` so callers never see an empty success. | PUBLIC |

### `DelegationHandle`

Visibility: **EXPOSED** · Identity and state of one in-flight (or finished) delegation.

| Field | Type | Purpose |
|---|---|---|
| `id` | `str` | Generated handle id. |
| `kind` | `DelegationKind` | Mechanism used. |
| `status` | `DelegationStatus` | Current state. |
| `session_id` | `str \| None` | Child session id (filled when known). |
| `created_at` | `float` | Creation timestamp. |
| `error` | `str` | Raw launch/claim failure reason, retained so `wait()` can surface it when no backing task was created. |
| `task` | `Any` | Backing `asyncio.Task` (engine-private). |
| `request` | `DelegationRequest \| None` | Originating request. |

### `SubagentProvider`

Visibility: **EXPOSED** · Async executor for `DelegationKind.PROVIDER` requests.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(request: DelegationRequest) -> DelegationResult` | Execute the request and return a normalized delegation result. | PUBLIC |
