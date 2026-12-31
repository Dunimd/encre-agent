# `core/encre_agent/gateway/hooks.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 429 lines |
| Tag | — |
| `__all__` | — |
| Source | [hooks.py](../../../core/encre_agent/gateway/hooks.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `HookRegistry` | class | `class HookRegistry` | Registry of lifecycle hooks, populated from disk or by registration. | PUBLIC |
| `get_hooks_dir` | function | `def get_hooks_dir() -> Path` | Resolve the user hooks directory against the current data root. | PUBLIC |
| `get_hook_registry` | function | `def get_hook_registry() -> HookRegistry` | Return the shared :class:`HookRegistry` singleton. | PUBLIC |
| `reset_hook_registry` | function | `def reset_hook_registry(hooks_dir: str \| Path \| None=None) -> HookRegistry` | Reset the singleton (for tests / reconfiguration). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_command_event`

## Module constants

| Name | Value |
|---|---|
| `GATEWAY_STARTUP` | `'gateway:startup'` |
| `SESSION_START` | `'session:start'` |
| `SESSION_END` | `'session:end'` |
| `SESSION_RESET` | `'session:reset'` |
| `AGENT_START` | `'agent:start'` |
| `AGENT_STEP` | `'agent:step'` |
| `AGENT_END` | `'agent:end'` |
| `MEMORY_CANDIDATE` | `'memory:candidate'` |
| `MEMORY_VERDICT` | `'memory:verdict'` |
| `SKILL_PROPOSED` | `'skill:proposed'` |
| `SKILL_PROMOTED` | `'skill:promoted'` |
| `SKILL_REJECTED` | `'skill:rejected'` |
| `SKILL_DISABLED` | `'skill:disabled'` |
| `AGENT_AUTONOMY_RUN` | `'agent:autonomy_run'` |
| `COMMAND_WILDCARD` | `'command:*'` |

## Classes

### `HookRegistry`

Visibility: **PUBLIC** · Registry of lifecycle hooks, populated from disk or by registration.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(hooks_dir: str \| Path \| None=None) -> None` | Remember the hooks directory and start with empty handler tables. | PUBLIC |
| `loaded_hooks` | `@property def loaded_hooks() -> list[str]` | Names of the hooks successfully loaded from disk. | PUBLIC |
| `register` | `def register(event_type: str, handler: Callable[..., Any]) -> None` | Register ``handler`` for ``event_type`` programmatically. | PUBLIC |
| `unregister` | `def unregister(event_type: str, handler: Callable[..., Any]) -> None` | Remove a previously-registered handler (no-op if absent). | PUBLIC |
| `discover_and_load` | `def discover_and_load() -> list[str]` | Discover and load hooks from ``self._hooks_dir``. | PUBLIC |
| `_resolve_handlers` | `def _resolve_handlers(event_type: str) -> list[Callable[..., Any]]` | Resolve handlers for an event: exact match first, then ``base:*``. | INTERNAL |
| `emit` | `async def emit(event_type: str, context: dict[str, Any] \| None=None) -> None` | Fire ``event_type`` -- return values are discarded. | PUBLIC |
| `emit_collect` | `async def emit_collect(event_type: str, context: dict[str, Any] \| None=None) -> list[Any]` | Fire ``event_type`` and collect non-None return values. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_hooks_dir` | `def get_hooks_dir() -> Path` | Resolve the user hooks directory against the current data root. | PUBLIC |
| `get_hook_registry` | `def get_hook_registry() -> HookRegistry` | Return the shared :class:`HookRegistry` singleton. | PUBLIC |
| `reset_hook_registry` | `def reset_hook_registry(hooks_dir: str \| Path \| None=None) -> HookRegistry` | Reset the singleton (for tests / reconfiguration). | PUBLIC |
