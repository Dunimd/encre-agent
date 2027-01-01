# `harness/encre/agent.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 1398 lines |
| Tag | — |
| `__all__` | — |
| Source | [agent.py](../../harness/encre/agent.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreAgent` | class | `class EncreAgent` | The top-level agent facade: configuration, subsystems, and the loop. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_BUNDLED_SKILLS_LOADED`, `_ensure_bundled_skills_loaded`, `_PluginBackendAdapter`, `_get_shared_skill_registry`

## Module constants

| Name | Value |
|---|---|
| `_BUNDLED_SKILLS_LOADED` | `False` |

## Classes

### `_PluginBackendAdapter`

Visibility: **INTERNAL** · Expose a plugin-provided backend class through the adapter registry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str, backend_cls: type) -> None` |  | PUBLIC |
| `matches` | `def matches(config: Any) -> bool` |  | PUBLIC |
| `create` | `def create(config: Any) -> Any` |  | PUBLIC |
| `model_info` | `def model_info(model_name: str, config: Any=None) -> None` |  | PUBLIC |

### `EncreAgent`

Visibility: **PUBLIC** · The top-level agent facade: configuration, subsystems, and the loop.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: EncreConfig \| None=None, tool_registry: ToolRegistry \| None=None, hook_system: EncreHookSystem \| None=None, memory_system: EncreMemorySystem \| None=None, profile_system: Any=None, soul_system: Any=None, skill_registry: EncreSkillRegistry \| None=None, command_registry: EncreCommandRegistry \| None=None, safety: EncreSafetyEngine \| None=None, recovery: RecoveryEngine \| None=None, plugin_registry: PluginRegistry \| None=None, feedback: EncreFeedbackLearner \| None=None, mode: Any=None, defer_plugins: bool=False) -> None` | Persona systems are host-injected via `create_persona`; both stay `None` when no provider is registered. | PUBLIC |
| `plugin_host` | `@property def plugin_host() -> PluginHost` | The plugin host (surface accumulators for server/frontend). | PUBLIC |
| `_install_engine_requester` | `def _install_engine_requester() -> None` | Propagate the engine-install requester to all tools that | INTERNAL |
| `set_engine_emit` | `def set_engine_emit(emit: Any) -> None` | Install the immediate-emit hook on the engine requester. | PUBLIC |
| `resolve_engine_install` | `def resolve_engine_install(request_id: str, choice: str) -> bool` | Called by the WebSocket layer when the user picks an | PUBLIC |
| `run` | `async def run(prompt: str, system_prompt: str \| None=None, custom_instructions: str='', *, output_schema: dict \| type \| None=None) -> AsyncGenerator[AgentEvent]` | Execute one user turn and yield the resulting agent events. | PUBLIC |
| `_deep_learn_user` | `async def _deep_learn_user(prompt: str) -> None` | Model-driven deep user learning for the normal chat path. | INTERNAL |
| `run_with_tools` | `async def run_with_tools(prompt: str, tools: list[Any], system_prompt: str \| None=None) -> AsyncGenerator[AgentEvent]` | Run a single turn with an additional set of tools registered first. | PUBLIC |
| `add_message` | `def add_message(role: str, content: str, **kwargs: Any) -> None` | Append a message directly to the session transcript. | PUBLIC |
| `rebuild_backend` | `def rebuild_backend() -> None` | Recreate the loop's backend from current config. | PUBLIC |
| `load_plugins` | `def load_plugins(discover: bool=True) -> int` | Load and activate all plugins. Returns count of activated plugins; reconciles MCP-subtype connector descriptors from `plugin_registry.get_all_connectors("mcp")` (stripping the descriptor `kind`) into `config.mcp_servers` and drops stale internal MCP names such as `exa`. | PUBLIC |
| `reload_plugins` | `def reload_plugins() -> int` | Re-sync plugin contributions after an activation change. | PUBLIC |
| `_on_plugins_changed` | `def _on_plugins_changed() -> None` | Resync live contributions after a registry plugin-set change (reload, then schedule MCP reconnect when the server set changed; re-entrant calls dropped). | INTERNAL |
| `_load_plugins` | `def _load_plugins() -> None` | Auto-load plugins during agent initialization. | INTERNAL |
| `aload_plugins` | `async def aload_plugins(discover: bool=True) -> int` | Load and activate plugins without blocking the event loop through the shared bounded `run_plugin_operation` runner. | PUBLIC |
| `ensure_plugins_loaded` | `async def ensure_plugins_loaded() -> None` | Ensure plugins (and bundled skills) are loaded once, off the loop through the shared bounded `run_plugin_operation` runner. | PUBLIC |
| `_wire_tools` | `def _wire_tools() -> None` | Wire parent loop reference to tools that need it. | INTERNAL |
| `_init_mcp` | `async def _init_mcp() -> None` | Connect configured MCP servers and register their tools; each server's handshake is bounded by `_MCP_CONNECT_TIMEOUT`, and a timeout logs, disconnects that server and continues with the rest. Skips internal MCP names (`exa`) that belong to built-in tool implementations such as `EncreSearchManager`. | INTERNAL |
| `_disconnect_mcp` | `async def _disconnect_mcp() -> None` | Disconnect all MCP servers and remove their tools from the registry. | INTERNAL |
| `reconnect_mcp` | `async def reconnect_mcp() -> None` | Disconnect old MCP connections and reconnect with current config. | PUBLIC |
| `set_scheduler` | `def set_scheduler(scheduler: Any) -> None` | Wire a scheduler instance to the cron tools. | PUBLIC |
| `reset` | `def reset() -> None` | Reset the agent to a fresh state, rebuilding the loop. | PUBLIC |
| `aclose` | `async def aclose() -> None` | Release all resources held by this agent and clear its fallback parent-loop binding. | PUBLIC |
| `activate_skill` | `def activate_skill(name: str, args: str \| None=None) -> str` | Activate a skill by name and return its rendered output. | PUBLIC |
| `respond_permission` | `def respond_permission(decision: bool, remember: bool=False) -> None` | Approve or deny the pending permission request from the current turn. | PUBLIC |
| `goal` | `def goal(description: str, success_criteria: str, max_attempts: int=20, timeout_seconds: int=3600) -> EncreGoalLoop` | Create a goal-driven autonomous loop for this agent. | PUBLIC |
| `evolution_port` | `@property def evolution_port() -> Any` | The kernel's self-evolution seam (read-only surface view). | PUBLIC |
| `resolve_permission` | `def resolve_permission(decision: bool \| None=None, remember: bool=False, *, rule: str='', approve: bool \| None=None) -> None` | Resolve a pending permission prompt (``True``/``approve=True`` = allow). | PUBLIC |
| `resume_approval` | `async def resume_approval(run_state_or_session_id: Any=None, decisions: dict[str, bool] \| None=None, *, approve: bool \| None=None, remember: bool=False)` | Resume a suspended approval in-process or from a persisted ``RunState``. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `stream` | `async def stream(prompt: str, *, config: EncreConfig \| None=None, system_prompt: str \| None=None, custom_instructions: str='', output_schema: dict \| type \| None=None, **agent_options: Any) -> AsyncGenerator[AgentEvent]` | Run one turn on a fresh agent and yield its event stream. | EXPOSED |
| `run` | `async def run(prompt: str, system_prompt: str \| None=None, custom_instructions: str='', *, output_schema: dict \| type \| None=None) -> AsyncGenerator[AgentEvent]` | Run one turn on a fresh agent and return the concatenated text. | EXPOSED |

## Phase 6.1 additions

- `_wire_tools()` registers only the loop control tools (`register_control_tools`); capability tools arrive from `encre.builtin_plugins` through `load_plugins()`.
- `load_plugins()` excludes built-in plugin tools from the `<untrusted_tool_result>` wrapping set because they ship inside the harness.
- `load_plugins()` reconciles plugin skills like tools/hooks: skills owned by the previous plugin pass are unregistered first (identity-checked, so a user override is never removed), so deactivated or uninstalled plugins cannot leave stale skills behind.

## Plugin-only contributions (sync)

- User-facing skills are plugin-only: `_get_shared_skill_registry()` registers built-in internal skills then reconciles with activated plugins via `sync_shared_plugin_skills()`. Removed: EA-package/user/project skill directory scans, project sub-agent file scans, config `sub_agents` hydration.
- `reload_plugins()` clears the rules loader cache and memoised system prompt after reconciling plugin contributions.
- `EncreLoop._rules_loader.set_plugin_registry(self.plugin_registry)` is bound at agent construction.

## Module-level functions

| Function | Signature | Purpose |
|---|---|---|
| `sync_shared_plugin_skills` | `def sync_shared_plugin_skills() -> None` | Reconcile the shared skill registry with activated plugins' skills. |

## Core hardening (2026-12-27)

- `resume_approval` / permission resolution use strict boolean validation and reject unknown `call_id` values without side effects (see `loop/control.py`).

## Workspace skills

`sync_workspace_skills(registry, workspace="", *, force=False) -> int` (canonical implementation in `harness/encre/skills/registry.py`, re-exported by `encre.agent`) loads
repository-level skills from `<workspace>/.encre/skills` and
`<workspace>/.agents/skills` as `SkillSource.PROJECT`, with `.encre` taking
precedence. It tracks loaded project skills per registry, restores any shadowed
registry entries when the workspace changes, and is the single implementation
also used by `loop/hot_reload.py`.
