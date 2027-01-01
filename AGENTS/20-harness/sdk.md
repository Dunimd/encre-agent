# `harness/encre/sdk.py`

**Purpose** — The Encre embedding SDK: one object that owns a fully wired agent runtime.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 514 lines |
| Tag | — |
| `__all__` | EncreSDK, SDKRunResult |
| Source | [sdk.py](../../harness/encre/sdk.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SDKRunResult` | class | `class SDKRunResult` | The drained outcome of one :meth:`EncreSDK.collect` call. | EXPOSED |
| `EncreSDK` | class | `class EncreSDK(..., store=None, storage_root=None)` | A fully wired agent runtime with a minimal embedding surface. Host injects durable storage via `store` (StorePort) or `storage_root` (host-chosen directory); with neither and no prior host install it runs in-memory, sets `sdk.durable_storage = False` and logs a warning. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_coerce_tool_registry`

## Classes

### `SDKRunResult`

Visibility: **EXPOSED** · The drained outcome of one :meth:`EncreSDK.collect` call.

| Field | Type | Default |
|---|---|---|
| `text` | `str` | `''` |
| `thinking` | `str` | `''` |
| `finish_reason` | `str` | `''` |
| `usage` | `dict[str, Any] \| None` | `None` |
| `tool_calls` | `list[str]` | `field(default_factory=list)` |
| `error` | `str \| None` | `None` |
| `compacted` | `bool` | `False` |

### `EncreSDK`

Visibility: **EXPOSED** · A fully wired agent runtime with a minimal embedding surface.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session: EncreSession, tools: ToolRegistry \| Iterable[EncreTool] \| None=None, *, mode: AgentMode \| str \| None=None, register_builtins: bool=True, hook_system: Any=None, safety: Any=None, memory_system: Any=None, profile_system: Any=None, soul_system: Any=None, skill_registry: Any=None, telemetry: Any=None, evolution: Any=None, recovery: Any=None, feedback: Any=None) -> None` | Assemble the runtime around ``session``. | PUBLIC |
| `from_config` | `@classmethod def from_config(config: EncreConfig \| None=None, tools: ToolRegistry \| Iterable[EncreTool] \| None=None, **kwargs: Any) -> EncreSDK` | Build an SDK around a fresh session for ``config``. | PUBLIC |
| `event_bus` | `@property def event_bus() -> EventSourcedBus` | The loop's single append-only event backbone. | PUBLIC |
| `submit_delegation` | `async def submit_delegation(request: DelegationRequest) -> DelegationResult` | Forward one `DelegationRequest` to `EncreLoop.submit_delegation` (the loop's single request entry, supporting built-in `a2a`/`acp` and registered providers). | PUBLIC |
| `run` | `def run(prompt: str, system_prompt: str \| None=None, *, custom_instructions: str='', slash_command_mode: str \| None=None, slash_commands: list[dict[str, Any]] \| None=None, output_schema: dict \| type \| None=None) -> AsyncGenerator[AgentEvent]` | Stream one agent turn. | PUBLIC |
| `collect` | `async def collect(prompt: str, system_prompt: str \| None=None, *, custom_instructions: str='', slash_command_mode: str \| None=None, slash_commands: list[dict[str, Any]] \| None=None, output_schema: dict \| type \| None=None) -> SDKRunResult` | Drain one turn into a :class:`SDKRunResult`. | PUBLIC |
| `cancel` | `def cancel() -> None` | Ask the running turn to stop at its next checkpoint. | PUBLIC |
| `aclose` | `async def aclose() -> None` | Release the backend's resources (HTTP clients, model memory, ...) and clear its fallback parent-loop binding. | PUBLIC |
| `resolve_permission` | `def resolve_permission(decision: bool \| None=None, remember: bool=False, *, rule: str='', approve: bool \| None=None) -> None` | Resolve a pending in-process permission prompt (``True`` = allow). | PUBLIC |
| `resume_approval` | `async def resume_approval(run_state_or_session_id: Any=None, decisions: dict[str, bool] \| None=None, *, approve: bool \| None=None, remember: bool=False) -> AsyncGenerator[AgentEvent]` | Resume a suspended approval in-process or from persisted ``RunState``. | PUBLIC |

## Phase 6.1 additions

- The embedded runtime registers only the loop control tools (`register_control_tools`); capability tools come from the built-in plugins.

## Core hardening (2026-12-27)

- `resume_approval` inherits the strict control hardening: non-boolean decisions are rejected and unknown `call_id` entries raise `ValueError` before any state mutation.
