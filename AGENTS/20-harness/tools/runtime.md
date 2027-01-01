# `harness/encre/tools/runtime.py`

**Purpose** — Shared runtime context for tools.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 622 lines |
| Tag | — |
| `__all__` | — |
| Source | [runtime.py](../../../harness/encre/tools/runtime.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `set_parent_loop` | function | `def set_parent_loop(loop: Any) -> None` | Set the fallback parent loop reference for tool resolution. | PUBLIC |
| `set_active_loop` | function | `def set_active_loop(loop: Any) -> contextvars.Token` | Bind *loop* as the active loop for this turn; returns a reset token. | PUBLIC |
| `reset_active_loop` | function | `def reset_active_loop(token: contextvars.Token) -> None` | Restore the active loop to its previous value using *token*. | PUBLIC |
| `resolve_loop` | function | `def resolve_loop() -> Any` | Public SDK alias for loop resolution used by plugin tool modules. | PUBLIC |
| `list_sub_agents` | function | `def list_sub_agents() -> list[Any]` | Return the active session's sub-agent roster (user roles + built-ins). | PUBLIC |
| `is_team_leader` | `def is_team_leader() -> bool` | Return True when the active loop is a persistent Team Leader. | PUBLIC |
| `get_sub_agent_depth` | function | `def get_sub_agent_depth() -> int` | Return the active loop's delegation depth (0 for a top-level agent). | PUBLIC |
| `get_parent_cache_context` | function | `def get_parent_cache_context() -> Any \| None` | Build the parent prompt-cache context for an inline sub-agent run. | PUBLIC |
| `submit_delegation` | function | `async def submit_delegation(request: Any) -> Any` | Run *request* through the active loop's `submit_delegation` (the single delegation entry). When a plugin guard policy is active, plugin-supplied `progress_callback` / `event_callback` are wrapped with `guard.wrap_scoped_callback` to re-enter that policy while the delegated run itself executes host-side. | PUBLIC |
| `spawn_background_sub_agent` | function | `def spawn_background_sub_agent(prompt: str, *, system_prompt: str='', tool_policy: str='all', agent_name: str='', session_id: str \| None=None, resume_session_id: str \| None=None, cache_context: Any=None, isolated: bool=False, timeout_seconds: float \| None=None, permission_mode: str='', model_index: int \| None=None, origin_metadata: dict[str, Any] \| None=None) -> Any \| None` | Start one detached sub-agent on the active loop's background manager. | PUBLIC |
| `get_loop_cancel_event` | function | `def get_loop_cancel_event() -> Any` | Return the active loop's cancel event, or ``None`` when unset. | PUBLIC |
| `get_session_id` | function | `def get_session_id() -> str` | Return the active loop's session id, or `""` when unavailable. | PUBLIC |
| `get_bash_abort_event` | function | `def get_bash_abort_event(session_id: str) -> asyncio.Event \| None` |  | PUBLIC |
| `set_bash_abort_event` | function | `def set_bash_abort_event(session_id: str, event: asyncio.Event) -> None` |  | PUBLIC |
| `clear_bash_abort_event` | function | `def clear_bash_abort_event(session_id: str) -> None` |  | PUBLIC |
| `set_workspace` | function | `def set_workspace(ws: str \| None) -> contextvars.Token` | Set the sandbox workspace path for the current turn; returns a token. | PUBLIC |
| `reset_workspace` | function | `def reset_workspace(token: contextvars.Token) -> None` | Restore the workspace path to its previous value using *token*. | PUBLIC |
| `get_workspace` | function | `def get_workspace() -> str \| None` | Return the current sandbox workspace path (set by the loop per turn). | PUBLIC |
| `set_progress_emitter` | function | `def set_progress_emitter(emitter: Any) -> contextvars.Token` | Bind *emitter* (``str -> None``) as this turn's tool-progress emitter. | PUBLIC |
| `reset_progress_emitter` | function | `def reset_progress_emitter(token: contextvars.Token) -> None` | Restore the previous progress emitter using *token*. | PUBLIC |
| `set_scheduler` | function | `def set_scheduler(scheduler: Any) -> None` | Set the cron scheduler used by the cron tools. | PUBLIC |
| `get_scheduler` | function | `def get_scheduler() -> Any` | Return the cron scheduler, or ``None`` when not started. | PUBLIC |
| `set_engine_requester` | function | `def set_engine_requester(requester: Any) -> None` | Set the engine-install requester shared by browser-style tools. | PUBLIC |
| `get_engine_requester` | function | `def get_engine_requester() -> Any` | Return the engine-install requester, or ``None`` when unset. | PUBLIC |
| `set_current_tool_call_id` | function | `def set_current_tool_call_id(tool_call_id: str) -> contextvars.Token` | Set the tool_call_id for the in-flight tool execution. | PUBLIC |
| `reset_current_tool_call_id` | function | `def reset_current_tool_call_id(token: contextvars.Token) -> None` | Restore the previous tool_call_id contextvar value. | PUBLIC |
| `get_current_tool_call_id` | function | `def get_current_tool_call_id() -> str` | Return the tool_call_id of the currently executing tool (may be ''). | PUBLIC |
| `set_pending_tool_images` | function | `def set_pending_tool_images(session_id: str, tool_call_id: str, images: list[dict[str, str]]) -> None` | Store screenshot payloads produced by one tool execution. | PUBLIC |
| `pop_pending_tool_images` | function | `def pop_pending_tool_images(session_id: str, tool_call_id: str) -> list[dict[str, str]]` | Take (and clear) the pending images for one tool execution. | PUBLIC |
| `get_lsp_manager` | function | `def get_lsp_manager() -> Any` | Return the process-wide LSP manager, or ``None`` when none is installed. | PUBLIC |
| `set_lsp_manager` | function | `def set_lsp_manager(manager: Any) -> None` | Override the LSP manager (used for teardown/reset). | PUBLIC |
| `set_browser_session_id` | function | `def set_browser_session_id(sid: str) -> None` | Set the session id used to key the current browser session. | PUBLIC |
| `get_browser_session_id` | function | `def get_browser_session_id() -> str` | Return the session id used to key the current browser session. | PUBLIC |
| `get_browser_search_engine_url` | function | `def get_browser_search_engine_url() -> str \| None` | Return the currently configured search-engine URL template. | PUBLIC |
| `set_cdp_url` | function | `def set_cdp_url(url: str) -> None` | Record the CDP websocket URL for the current (or default) session. | PUBLIC |
| `clear_cdp_url` | function | `def clear_cdp_url() -> None` | Drop the stored CDP websocket URL for the current (or default) session. | PUBLIC |
| `set_search_engine_url` | function | `def set_search_engine_url(url: str) -> None` | Set the search-engine URL template used to rewrite search queries. | PUBLIC |
| `configure_browser_engine_requester` | function | `def configure_browser_engine_requester(requester: Any) -> None` | Install an engine-install requester on existing and future sessions. | PUBLIC |
| `get_browser_session` | function | `def get_browser_session() -> Any` | Get or create the browser session for the current session id. | PUBLIC |
| `get_cdp_url` | function | `def get_cdp_url() -> str \| None` | Return the CDP URL for the current session, falling back to default. | PUBLIC |
| `get_search_manager` | function | `def get_search_manager() -> Any` | Return the process-wide web-search manager, lazily creating it. | PUBLIC |
| `set_search_manager` | function | `def set_search_manager(manager: Any) -> None` | Override the web-search manager (used for teardown/reset). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_get_progress_emitter`, `_tool_images_key`, `_enforce_tool_policy`

## Module constants

| Name | Value |
|---|---|
| `BROWSER_DEFAULT_KEY` | `'__default__'` |
| `MAX_SUB_AGENT_DEPTH` | `1` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_parent_loop` | `def set_parent_loop(loop: Any) -> None` | Set the fallback parent loop reference for tool resolution. | PUBLIC |
| `set_active_loop` | `def set_active_loop(loop: Any) -> contextvars.Token` | Bind *loop* as the active loop for this turn; returns a reset token. | PUBLIC |
| `reset_active_loop` | `def reset_active_loop(token: contextvars.Token) -> None` | Restore the active loop to its previous value using *token*. | PUBLIC |
| `resolve_loop` | `def resolve_loop() -> Any` | Public SDK alias for loop resolution used by plugin tool modules. | PUBLIC |
| `list_sub_agents` | `def list_sub_agents() -> list[Any]` | Return the active session's sub-agent roster (user roles + built-ins). | PUBLIC |
| `is_team_leader` | `def is_team_leader() -> bool` | Return True when the active loop is a persistent Team Leader. | PUBLIC |
| `get_sub_agent_depth` | `def get_sub_agent_depth() -> int` | Return the active loop's delegation depth (0 for a top-level agent). | PUBLIC |
| `get_parent_cache_context` | `def get_parent_cache_context() -> Any \| None` | Build the parent prompt-cache context for an inline sub-agent run. | PUBLIC |
| `submit_delegation` | `async def submit_delegation(request: Any) -> Any` | Run *request* through the active loop's `submit_delegation` (single delegation entry). | PUBLIC |
| `spawn_background_sub_agent` | `def spawn_background_sub_agent(prompt: str, *, system_prompt: str='', tool_policy: str='all', agent_name: str='', session_id: str \| None=None, resume_session_id: str \| None=None, cache_context: Any=None, isolated: bool=False, timeout_seconds: float \| None=None, permission_mode: str='', model_index: int \| None=None, origin_metadata: dict[str, Any] \| None=None) -> Any \| None` | Start one detached sub-agent on the active loop's background manager. | PUBLIC |
| `get_loop_cancel_event` | `def get_loop_cancel_event() -> Any` | Return the active loop's cancel event, or ``None`` when unset. | PUBLIC |
| `get_session_id` | `def get_session_id() -> str` | Return the active loop's session id, or `""` when unavailable. | PUBLIC |
| `get_bash_abort_event` | `def get_bash_abort_event(session_id: str) -> asyncio.Event \| None` |  | PUBLIC |
| `set_bash_abort_event` | `def set_bash_abort_event(session_id: str, event: asyncio.Event) -> None` |  | PUBLIC |
| `clear_bash_abort_event` | `def clear_bash_abort_event(session_id: str) -> None` |  | PUBLIC |
| `set_workspace` | `def set_workspace(ws: str \| None) -> contextvars.Token` | Set the sandbox workspace path for the current turn; returns a token. | PUBLIC |
| `reset_workspace` | `def reset_workspace(token: contextvars.Token) -> None` | Restore the workspace path to its previous value using *token*. | PUBLIC |
| `get_workspace` | `def get_workspace() -> str \| None` | Return the current sandbox workspace path (set by the loop per turn). | PUBLIC |
| `set_progress_emitter` | `def set_progress_emitter(emitter: Any) -> contextvars.Token` | Bind *emitter* (``str -> None``) as this turn's tool-progress emitter. | PUBLIC |
| `reset_progress_emitter` | `def reset_progress_emitter(token: contextvars.Token) -> None` | Restore the previous progress emitter using *token*. | PUBLIC |
| `_get_progress_emitter` | `def _get_progress_emitter() -> Any` | Return the active tool-progress emitter, or ``None`` when unset. | INTERNAL |
| `set_scheduler` | `def set_scheduler(scheduler: Any) -> None` | Set the cron scheduler used by the cron tools. | PUBLIC |
| `get_scheduler` | `def get_scheduler() -> Any` | Return the cron scheduler, or ``None`` when not started. | PUBLIC |
| `set_engine_requester` | `def set_engine_requester(requester: Any) -> None` | Set the engine-install requester shared by browser-style tools. | PUBLIC |
| `get_engine_requester` | `def get_engine_requester() -> Any` | Return the engine-install requester, or ``None`` when unset. | PUBLIC |
| `_tool_images_key` | `def _tool_images_key(session_id: str, tool_call_id: str) -> str` |  | INTERNAL |
| `set_current_tool_call_id` | `def set_current_tool_call_id(tool_call_id: str) -> contextvars.Token` | Set the tool_call_id for the in-flight tool execution. | PUBLIC |
| `reset_current_tool_call_id` | `def reset_current_tool_call_id(token: contextvars.Token) -> None` | Restore the previous tool_call_id contextvar value. | PUBLIC |
| `get_current_tool_call_id` | `def get_current_tool_call_id() -> str` | Return the tool_call_id of the currently executing tool (may be ''). | PUBLIC |
| `set_pending_tool_images` | `def set_pending_tool_images(session_id: str, tool_call_id: str, images: list[dict[str, str]]) -> None` | Store screenshot payloads produced by one tool execution. | PUBLIC |
| `pop_pending_tool_images` | `def pop_pending_tool_images(session_id: str, tool_call_id: str) -> list[dict[str, str]]` | Take (and clear) the pending images for one tool execution. | PUBLIC |
| `get_lsp_manager` | `def get_lsp_manager() -> Any` | Return the process-wide LSP manager, or ``None`` when none is installed. | PUBLIC |
| `set_lsp_manager` | `def set_lsp_manager(manager: Any) -> None` | Override the LSP manager (used for teardown/reset). | PUBLIC |
| `set_browser_session_id` | `def set_browser_session_id(sid: str) -> None` | Set the session id used to key the current browser session. | PUBLIC |
| `get_browser_session_id` | `def get_browser_session_id() -> str` | Return the session id used to key the current browser session. | PUBLIC |
| `get_browser_search_engine_url` | `def get_browser_search_engine_url() -> str \| None` | Return the currently configured search-engine URL template. | PUBLIC |
| `set_cdp_url` | `def set_cdp_url(url: str) -> None` | Record the CDP websocket URL for the current (or default) session. | PUBLIC |
| `clear_cdp_url` | `def clear_cdp_url() -> None` | Drop the stored CDP websocket URL for the current (or default) session. | PUBLIC |
| `set_search_engine_url` | `def set_search_engine_url(url: str) -> None` | Set the search-engine URL template used to rewrite search queries. | PUBLIC |
| `configure_browser_engine_requester` | `def configure_browser_engine_requester(requester: Any) -> None` | Install an engine-install requester on existing and future sessions. | PUBLIC |
| `get_browser_session` | `def get_browser_session() -> Any` | Get or create the browser session for the current session id. | PUBLIC |
| `get_cdp_url` | `def get_cdp_url() -> str \| None` | Return the CDP URL for the current session, falling back to default. | PUBLIC |
| `_enforce_tool_policy` | `def _enforce_tool_policy(tool_name: str, tool_input: dict[str, Any] \| None=None) -> str \| None` | Return an error string if the active sub-agent's policy forbids the tool. Policies: `all` (no restriction), `memory` (only `memory_*` tools — Firmiana's memory-review runs), `readonly` (read-only tools only; blocks write tools, docker, deploy, cron, task, agent) and `no_writes`. Sub-agents (depth > 0) can never spawn `agent`. | INTERNAL |
| `get_search_manager` | `def get_search_manager() -> Any` | Return the process-wide web-search manager, lazily creating it. | PUBLIC |
| `set_search_manager` | `def set_search_manager(manager: Any) -> None` | Override the web-search manager (used for teardown/reset). | PUBLIC |
