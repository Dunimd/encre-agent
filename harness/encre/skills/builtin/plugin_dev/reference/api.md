# Encre Plugin API 鈥?complete reference

Generated from the live `encre.pluginapi` contract (the same data
`plugin_api(action="all")` returns). Complete for plugin authors: every
`PluginContext` surface with its permission token and method signatures,
every `PluginManifest` field, every core type, and every facade
submodule with its public names.

Only these imports are legal: `encre.pluginapi` and its facade
submodules listed below. Any other `encre.*` module is host-internal and
rejected by `encre-plugin verify`.

## PluginContext surfaces

Reached through the `context` argument of `on_activate(context)`. The
permission token must be declared in `PluginManifest.permissions`,
otherwise the surface is blocked (fail-closed).

### `context.backends`

- Permission: `backends:register`
- API class: `_BackendsApi`

- `register`: register(self, name: str, backend_class: type) -> collections.abc.Callable[[], None] - Register backend class under *name*; returns undo.

### `context.broadcast`

- Permission: `ws:register`
- API class: `_BroadcastApi`

- `send`: send(self, event_type: str, payload: dict[str, Any] | None = None) -> None - Broadcast ``event_type`` with ``payload`` to all connected clients.

### `context.commands`

- Permission: `commands:register`
- API class: `_CommandsApi`

- `register`: register(self, command: dict[str, typing.Any]) -> collections.abc.Callable[[], None] - Register a slash-command definition; returns undo.

### `context.context_providers`

- Permission: `context:register`
- API class: `_ContextProvidersApi`

- `register`: register(self, provider: Any) -> collections.abc.Callable[[], None] - Register a context *provider*; returns undo.

### `context.gateway_adapters`

- Permission: `connectors:register`
- API class: `_GatewayAdaptersApi`

- `register`: register(self, adapter: Any) -> collections.abc.Callable[[], None] - Register a gateway *adapter*; returns undo.

### `context.http_routes`

- Permission: `http:register`
- API class: `_HTTPRoutesApi`

- `register`: register(self, method: str, path: str, handler: Any) -> collections.abc.Callable[[], None] - Register an HTTP route; returns undo.

### `context.lifecycle`

- Permission: `lifecycle:register`
- API class: `_LifecycleApi`

- `register`: register(self, event: str, handler: Any) -> collections.abc.Callable[[], None] - Register a lifecycle *handler* for *event*; returns undo.

### `context.loop`

- Permission: `loop:intercept`
- API class: `_LoopApi`

- `intercept`: intercept(self, phase: str, handler: collections.abc.Callable[..., typing.Any], *, priority: int = 100, timeout: float = 5.0) -> collections.abc.Callable[[], None] - Register *handler* as a phase hook on the backbone; returns undo.

### `context.memory_stores`

- Permission: `memory:register`
- API class: `_MemoryStoresApi`

- `register`: register(self, store: Any) -> collections.abc.Callable[[], None] - Register a memory *store*; returns undo.

### `context.permissions`

- Permission: `permissions:register`
- API class: `_PermissionsApi`

- `register`: register(self, policy: Any) -> collections.abc.Callable[[], None] - Register *policy*; returns undo.

### `context.services`

- Permission: `loop:intercept`
- API class: `_ServicesApi`

- `names`: names(self) -> list[str] - Return every registered seam name on this loop.
- `register`: register(self, name: str, provider: Any) -> collections.abc.Callable[[], None] - Replace the provider served by seam ``name``; returns undo.
- `resolve`: resolve(self, name: str) -> Any - Return the provider currently serving ``name`` (``None`` if absent).

### `context.sub_agents`

- Permission: `sub_agents:register`
- API class: `_SubAgentsApi`

- `register`: register(self, definition: dict[str, typing.Any]) -> collections.abc.Callable[[], None] - Register a sub-agent definition; returns undo.

### `context.templates`

- Permission: `templates:register`
- API class: `_TemplatesApi`

- `register`: register(self, name: str, template: str) -> collections.abc.Callable[[], None] - Register prompt template under *name*; returns undo.
- `render`: render(self, name: str, **variables: Any) -> str - Render a registered template with ``{var}`` substitution.

### `context.tools`

- Permission: `tools:register`
- API class: `_ToolsApi`

- `register`: register(self, tool: Any) -> collections.abc.Callable[[], None] - Register *tool*; returns its undo closure.

### `context.ui_contributions`

- Permission: `ui:register`
- API class: `_UIContributionsApi`

- `register`: register(self, kind: str, spec: Any) -> collections.abc.Callable[[], None] - Register a *contribution* of *kind*; returns undo.

### `context.ui_providers`

- Permission: `ui:register`
- API class: `_UIProvidersApi`

- `register`: register(self, provider: Any) -> collections.abc.Callable[[], None] - Register a UI *provider*; returns undo.

### `context.ws_handlers`

- Permission: `ws:register`
- API class: `_WSHandlersApi`

- `register`: register(self, message_type: str, handler: Any) -> collections.abc.Callable[[], None] - Register a WS handler for *message_type*; returns undo.

## PluginManifest fields

- `fields`: [{'field': 'name', 'type': 'str', 'required': True}, {'field': 'version', 'type': 'str', 'required': True}, {'field': 'description', 'type': 'str', 'required': False}, {'field': 'display_name', 'type': 'str', 'required': False}, {'field': 'icon', 'type': 'str', 'required': False}, {'field': 'author', 'type': 'str', 'required': False}, {'field': 'license', 'type': 'str', 'required': False}, {'field': 'tags', 'type': 'list[str]', 'required': False}, {'field': 'source', 'type': 'PluginSource', 'required': False}, {'field': 'tier', 'type': 'str', 'required': False}, {'field': 'dependencies', 'type': 'list[str]', 'required': False}, {'field': 'engines', 'type': 'dict[str, str]', 'required': False}, {'field': 'activation', 'type': 'str', 'required': False}, {'field': 'activation_events', 'type': 'list[str]', 'required': False}, {'field': 'permissions', 'type': 'list[str]', 'required': False}, {'field': 'homepage', 'type': 'str', 'required': False}, {'field': 'email', 'type': 'str', 'required': False}, {'field': 'repository', 'type': 'str', 'required': False}, {'field': 'docs', 'type': 'str', 'required': False}, {'field': 'provides_tools', 'type': 'list[str]', 'required': False}, {'field': 'provides_skills', 'type': 'list[str]', 'required': False}, {'field': 'provides_hooks', 'type': 'list[Any]', 'required': False}, {'field': 'provides_backends', 'type': 'list[str]', 'required': False}, {'field': 'contributes', 'type': 'dict[str, Any]', 'required': False}, {'field': 'transport', 'type': 'str', 'required': False}, {'field': 'allow_local', 'type': 'bool', 'required': False}, {'field': 'endpoint', 'type': 'str', 'required': False}, {'field': 'resource_limits', 'type': 'dict[str, Any]', 'required': False}, {'field': 'integrity', 'type': 'str', 'required': False}, {'field': 'factory', 'type': 'str', 'required': False}, {'field': 'pkg_dir', 'type': 'str', 'required': False}, {'field': 'provides_context', 'type': 'list[str]', 'required': False}, {'field': 'provides_ui', 'type': 'list[str]', 'required': False}, {'field': 'provides_memory', 'type': 'list[str]', 'required': False}, {'field': 'provides_connectors', 'type': 'list[dict[str, Any]]', 'required': False}, {'field': 'provides_agent', 'type': 'list[dict[str, Any]]', 'required': False}, {'field': 'tools_meta', 'type': 'list[dict[str, Any]]', 'required': False}, {'field': 'danger_levels', 'type': 'dict[str, str]', 'required': False}, {'field': 'resources', 'type': 'dict[str, Any]', 'required': False}, {'field': 'ui_permissions', 'type': 'dict[str, Any]', 'required': False}, {'field': 'hidden', 'type': 'bool', 'required': False}]
- `permissions`: {'backends': 'backends:register', 'broadcast': 'ws:register', 'commands': 'commands:register', 'context_providers': 'context:register', 'connectors': 'connectors:register', 'gateway_adapters': 'connectors:register', 'http_routes': 'http:register', 'lifecycle': 'lifecycle:register', 'loop': 'loop:intercept', 'memory_stores': 'memory:register', 'permissions': 'permissions:register', 'services': 'loop:intercept', 'sub_agents': 'sub_agents:register', 'templates': 'templates:register', 'tools': 'tools:register', 'ui_contributions': 'ui:register', 'ui_providers': 'ui:register', 'ws_handlers': 'ws:register'}

## Capability seams

- {'seam': 'compact.engine', 'builtin': True, 'provider': None}
- {'seam': 'compact.pipeline', 'builtin': True, 'provider': None}
- {'seam': 'context.compiler', 'builtin': True, 'provider': None}
- {'seam': 'prompt.builder', 'builtin': True, 'provider': None}
- {'seam': 'rollback.git', 'builtin': True, 'provider': None}

## Core plugin symbols

Import these from `encre.pluginapi` directly.

- `class EncrePlugin()` 鈥?Protocol for installable plugins.
  - `get_tools(self) -> 'list[Any]'` 鈥?Return tools provided by this plugin.
  - `get_skills(self) -> 'list[Any]'` 鈥?Return skills provided by this plugin.
  - `get_hooks(self) -> 'list[tuple[str, Any]]'` 鈥?Return (event_type, handler) pairs provided by this plugin.
  - `get_backends(self) -> 'dict[str, Any]'` 鈥?Return {name: backend_class} provided by this plugin.
  - `get_context_providers(self) -> 'list[Any]'` 鈥?Return context providers that inject messages into the agent context.
  - `get_ui_providers(self) -> 'list[Any]'` 鈥?Return UI providers that inject components into the desktop renderer.
  - `get_gateway_adapters(self) -> 'list[Any]'` 鈥?Return IM platform gateway adapters (Telegram, WeChat, etc.).
  - `get_memory_stores(self) -> 'list[Any]'` 鈥?Return alternative memory storage backends.
  - `get_tool_meta(self) -> 'list[dict[str, Any]]'` 鈥?Return tool presentation overrides for this plugin's tools.
  - `on_activate(self, context: 'Any' = None) -> 'None'` 鈥?Called when the plugin is activated.
  - `on_deactivate(self) -> 'None'` 鈥?Called when the plugin is deactivated.
  - `get_config_schema(self) -> 'dict[str, Any] | None'` 鈥?Return JSON Schema for plugin configuration, or None.
  - `validate_config(self, _config: 'dict[str, Any]') -> 'list[str]'` 鈥?Validate plugin configuration. Returns list of errors (empty = valid).
  A plugin bundles tools, skills, hooks, and backends into a single
  installable package. Plugins are discovered via entry points or
  directory scanning.
  Usage:
  class MyDatabasePlugin(EncrePlugin):

- `class PluginManifest(name: 'str', version: 'str', description: 'str' = '', display_name: 'str' = '', icon: 'str' = '', author: 'str' = '', license: 'str' = '', tags: 'list[str]' = <factory>, source: 'PluginSource' = <PluginSource.INSTALLED: 'installed'>, tier: 'str' = 'user', dependencies: 'list[str]' = <factory>, engines: 'dict[str, str]' = <factory>, activation: 'str' = 'deferred', activation_events: 'list[str]' = <factory>, permissions: 'list[str]' = <factory>, homepage: 'str' = '', email: 'str' = '', repository: 'str' = '', docs: 'str' = '', provides_tools: 'list[str]' = <factory>, provides_skills: 'list[str]' = <factory>, provides_hooks: 'list[Any]' = <factory>, provides_backends: 'list[str]' = <factory>, contributes: 'dict[str, Any]' = <factory>, transport: 'str' = 'local', allow_local: 'bool' = False, endpoint: 'str' = '', resource_limits: 'dict[str, Any]' = <factory>, integrity: 'str' = '', factory: 'str' = '', pkg_dir: 'str' = '', provides_context: 'list[str]' = <factory>, provides_ui: 'list[str]' = <factory>, provides_memory: 'list[str]' = <factory>, provides_connectors: 'list[dict[str, Any]]' = <factory>, provides_agent: 'list[dict[str, Any]]' = <factory>, tools_meta: 'list[dict[str, Any]]' = <factory>, danger_levels: 'dict[str, str]' = <factory>, resources: 'dict[str, Any]' = <factory>, ui_permissions: 'dict[str, Any]' = <factory>, hidden: 'bool' = False) -> None` 鈥?Metadata describing a plugin.
  - `resources_payload(self) -> 'str'` 鈥?Compile the ``resources`` grants into the engine payload (JSON).
  - `ui_permissions_payload(self) -> 'str'` 鈥?Compile the ``ui_permissions`` declaration into the engine payload.
  - `to_dict(self) -> 'dict[str, Any]'` 鈥?Serialise the manifest to a JSON-friendly dict (source as string).
  ``name``/``version`` stay required (identity must be stated), but every
  other field carries a sensible default: plugin factories written
  against earlier signatures (and older third-party plugins on disk) must
  keep constructing manifests without ``TypeError``.  Strict completeness
  is enforced at the *declaration entrances* 鈥?:func:`load_manifest` and
  the EA pending gate reject empty-ish manifests 鈥?so hand-written

- `class PluginSource(*values)` 鈥?Where a plugin is loaded from, also driving discovery priority.

- `class PluginContext(plugin_name: str, *, undo_sink: collections.abc.Callable[[str, collections.abc.Callable[[], None]], None] | None = None, tool_registry: Any = None, backend_registry: Any = None, loop_bus: Any = None, event_bus: Any = None, permission_registry: Any = None, command_registry: Any = None, sub_agent_registry: Any = None, template_registry: Any = None, context_registry: Any = None, ui_registry: Any = None, contribution_registry: Any = None, gateway_registry: Any = None, memory_registry: Any = None, ws_handler_registry: Any = None, http_route_registry: Any = None, lifecycle_registry: Any = None, broadcast_host: Any = None, service_registry: Any = None, llm_host: Any = None, memory_host: Any = None, manifest: Any = None) -> None` 鈥?Per-plugin API surface handed to ``on_activate(context)``.
  - `record_undo(self, undo: collections.abc.Callable[[], None]) -> collections.abc.Callable[[], None]` 鈥?Record *undo* on the plugin's rollback stack and return it.
  - `drain_undos(self) -> list[collections.abc.Callable[[], None]]` 鈥?Return and clear locally-buffered undos (used when no sink).
  The context is deliberately thin: every ``register_*`` forwards to a
  *host capability object* supplied by the embedding application (the
  loop, the tool registry, ...), records the returned undo closure on
  the context's LIFO undo list, and returns the undo to the plugin.  When a
  capability is absent (harness-only embedding), registration becomes a
  no-op that logs at debug level, so plugins degrade gracefully instead

- `build_tool(*, name: str, description: str, input_schema: dict[str, typing.Any], execute: collections.abc.Callable[..., typing.Any], intents: list[str] | None = None, category: str | None = None, triggers: list[str] | None = None, always_available: bool | None = None, max_result_size_chars: int | None = None, semantic_type: str | None = None, cost_level: str | None = None, retryability: str | None = None, safe_fallback: str | None = None, source: str | None = None, ui: dict[str, Any] | None = None, is_concurrency_safe: collections.abc.Callable[[dict[str, Any]], bool] | None = None, is_readonly: bool | collections.abc.Callable[[dict[str, Any]], bool] | None = None, is_destructive: bool | collections.abc.Callable[[dict[str, Any]], bool] | None = None, to_openai_format: collections.abc.Callable[..., dict[str, Any]] | None = None, to_anthropic_format: collections.abc.Callable[..., dict[str, Any]] | None = None, validate_input: collections.abc.Callable[[dict[str, Any]], str | None] | None = None, backfill_observable_input: collections.abc.Callable[[dict[str, Any]], dict[str, Any]] | None = None, should_defer: collections.abc.Callable[[dict[str, Any]], bool] | None = None, get_effective_path: collections.abc.Callable[[dict[str, Any]], str | None] | None = None) -> encre.tools.base.EncreTool` 鈥?Create a tool object without subclassing ``EncreTool``.
  Parameters
  ----------
  name
  Canonical tool name (must be unique across the registry).
  description
  Prompt description shown to the model.

- `ui_dict(*, icon: str | None = None, label: str | None = None, card: str = 'strip', body: str = 'pre', hidden: bool = False, prefix: bool = False, result: str = 'text', keys: tuple[str, ...] | list[str] | None = None, terminal_labels: dict[str, str] | None = None, hint: str | None = None) -> encre.tools.tool_ui.ToolUi` 鈥?Declarative constructor used by tool modules and plugin manifests.

## Facade submodules

Each submodule is part of the public API and can be imported directly,
e.g. `from encre.pluginapi.tools import build_tool`. These are the
capabilities a plugin may call; everything outside this list is host
internals.

### `encre.pluginapi.runtime`

Tool runtime facade for plugins.

- `BROWSER_DEFAULT_KEY` = `'__default__'`
- `MAX_SUB_AGENT_DEPTH` = `1`
- `_current_workspace` = `<ContextVar name='bash_workspace' default=None at 0x000001AC14F59260>`
- `_get_progress_emitter() -> 'Any'` 鈥?Return the active tool-progress emitter, or ``None`` when unset.
- `_get_workspace() -> 'str | None'` 鈥?Return the current sandbox workspace path (set by the loop per turn).
- `_resolve_loop() -> 'Any'` 鈥?Resolve the loop, preferring the per-turn active loop over the parent.
- `browser_cdp_ws_urls` = `{}`
- `browser_sessions` = `{}`
- `clear_bash_abort_event(session_id: 'str') -> 'None'`
- `clear_cdp_url() -> 'None'` 鈥?Drop the stored CDP websocket URL for the current (or default) session.
- `configure_browser_engine_requester(requester: 'Any') -> 'None'` 鈥?Install an engine-install requester on existing and future sessions.
- `get_bash_abort_event(session_id: 'str') -> 'asyncio.Event | None'`
- `get_browser_search_engine_url() -> 'str | None'` 鈥?Return the currently configured search-engine URL template.
- `get_browser_session() -> 'Any'` 鈥?Get or create the browser session for the current session id.
- `get_browser_session_id() -> 'str'` 鈥?Return the session id used to key the current browser session.
- `get_cdp_url() -> 'str | None'` 鈥?Return the CDP URL for the current session, falling back to default.
- `get_current_tool_call_id() -> 'str'` 鈥?Return the tool_call_id of the currently executing tool (may be '').
- `get_engine_requester() -> 'Any'` 鈥?Return the engine-install requester, or ``None`` when unset.
- `get_loop_cancel_event() -> 'Any'` 鈥?Return the active loop's cancel event, or ``None`` when unset.
- `get_lsp_manager() -> 'Any'` 鈥?Return the process-wide LSP manager, or ``None`` when none is installed.
- `get_progress_emitter() -> 'Any'` 鈥?Return the active tool-progress emitter, or ``None`` when unset.
- `get_scheduler() -> 'Any'` 鈥?Return the cron scheduler, or ``None`` when not started.
- `get_search_manager() -> 'Any'` 鈥?Return the process-wide web-search manager, lazily creating it.
- `get_session_id() -> 'str'`
- `pop_pending_tool_images(session_id: 'str', tool_call_id: 'str') -> 'list[dict[str, str]]'` 鈥?Take (and clear) the pending images for one tool execution.
- `reset_active_loop(token: 'contextvars.Token') -> 'None'` 鈥?Restore the active loop to its previous value using *token*.
- `reset_current_tool_call_id(token: 'contextvars.Token') -> 'None'` 鈥?Restore the previous tool_call_id contextvar value.
- `reset_progress_emitter(token: 'contextvars.Token') -> 'None'` 鈥?Restore the previous progress emitter using *token*.
- `reset_workspace(token: 'contextvars.Token') -> 'None'` 鈥?Restore the workspace path to its previous value using *token*.
- `resolve_loop() -> 'Any'` 鈥?Public SDK alias for loop resolution used by plugin tool modules.
- `set_active_loop(loop: 'Any') -> 'contextvars.Token'` 鈥?Bind *loop* as the active loop for this turn; returns a reset token.
- `set_bash_abort_event(session_id: 'str', event: 'asyncio.Event') -> 'None'`
- `set_browser_session_id(sid: 'str') -> 'None'` 鈥?Set the session id used to key the current browser session.
- `set_cdp_url(url: 'str') -> 'None'` 鈥?Record the CDP websocket URL for the current (or default) session.
- `set_current_tool_call_id(tool_call_id: 'str') -> 'contextvars.Token'` 鈥?Set the tool_call_id for the in-flight tool execution.
- `set_engine_requester(requester: 'Any') -> 'None'` 鈥?Set the engine-install requester shared by browser-style tools.
- `set_lsp_manager(manager: 'Any') -> 'None'` 鈥?Override the LSP manager (used for teardown/reset).
- `set_parent_loop(loop: 'Any') -> 'None'` 鈥?Set the fallback parent loop reference for tool resolution.
- `set_pending_tool_images(session_id: 'str', tool_call_id: 'str', images: 'list[dict[str, str]]') -> 'None'` 鈥?Store screenshot payloads produced by one tool execution.
- `set_progress_emitter(emitter: 'Any') -> 'contextvars.Token'` 鈥?Bind *emitter* (``str -> None``) as this turn's tool-progress emitter.
- `set_scheduler(scheduler: 'Any') -> 'None'` 鈥?Set the cron scheduler used by the cron tools.
- `set_search_engine_url(url: 'str') -> 'None'` 鈥?Set the search-engine URL template used to rewrite search queries.
- `set_search_manager(manager: 'Any') -> 'None'` 鈥?Override the web-search manager (used for teardown/reset).
- `set_workspace(ws: 'str | None') -> 'contextvars.Token'` 鈥?Set the sandbox workspace path for the current turn; returns a token.

### `encre.pluginapi.encoding`

Byte-decoding facade for plugins.

- `decode_bytes(raw: 'bytes') -> 'str'` 鈥?Best-effort, encoding-neutral decode of subprocess output bytes.
- `encode_text(text: 'str', *, terminal: 'str | None' = None) -> 'bytes'` 鈥?Encode text for a shell stdin stream.
- `get_windows_acp() -> 'str | None'` 鈥?Return the system ANSI code page as a Python codec name (e.g. ``cp936``).

### `encre.pluginapi.tools`

Tool construction facade for plugins.

- `class EncreTool()` 鈥?Base class for tool definitions.
- `build_tool(*, name: str, description: str, input_schema: dict[str, typing.Any], execute: collections.abc.Callable[..., typing.Any], intents: list[str] | None = None, category: str | None = None, triggers: list[str] | None = None, always_available: bool | None = None, max_result_size_chars: int | None = None, semantic_type: str | None = None, cost_level: str | None = None, retryability: str | None = None, safe_fallback: str | None = None, source: str | None = None, ui: dict[str, Any] | None = None, is_concurrency_safe: collections.abc.Callable[[dict[str, Any]], bool] | None = None, is_readonly: bool | collections.abc.Callable[[dict[str, Any]], bool] | None = None, is_destructive: bool | collections.abc.Callable[[dict[str, Any]], bool] | None = None, to_openai_format: collections.abc.Callable[..., dict[str, Any]] | None = None, to_anthropic_format: collections.abc.Callable[..., dict[str, Any]] | None = None, validate_input: collections.abc.Callable[[dict[str, Any]], str | None] | None = None, backfill_observable_input: collections.abc.Callable[[dict[str, Any]], dict[str, Any]] | None = None, should_defer: collections.abc.Callable[[dict[str, Any]], bool] | None = None, get_effective_path: collections.abc.Callable[[dict[str, Any]], str | None] | None = None) -> encre.tools.base.EncreTool` 鈥?Create a tool object without subclassing ``EncreTool``.
- `dumps(payload: Any, *, indent: int | None = None) -> str` 鈥?Serialize a tool-reply payload to JSON.
- `get_progress_emitter() -> collections.abc.Callable[[str], None] | None` 鈥?Return the active tool-progress emitter for this turn.
- `guard_tool_path(path: str, *, tool: str, for_write: bool) -> encre.tools.path_guard.PathGuardResult` 鈥?Single entry point used by the builtin file tools.

### `encre.pluginapi.ui`

Tool UI metadata facade for plugins.

- `BODY_DIFF` = `'diff'`
- `BODY_PRE` = `'pre'`
- `BODY_TERMINAL` = `'terminal'`
- `BODY_WEB_FETCHED` = `'web-fetched'`
- `BODY_WEB_RESULTS` = `'web-results'`
- `CARD_AGENT` = `'agent'`
- `CARD_FILE` = `'file'`
- `CARD_HIDDEN` = `'hidden'`
- `CARD_INFO` = `'info'`
- `CARD_ITEM` = `'item'`
- `CARD_PLUGIN_ERROR` = `'plugin-error'`
- `CARD_QUESTION` = `'question'`
- `CARD_STRIP` = `'strip'`
- `RESULT_DISCOVER` = `'discover'`
- `RESULT_FILE` = `'file'`
- `RESULT_FILE_COUNT` = `'file_count'`
- `RESULT_JSON` = `'json'`
- `RESULT_MATCH_COUNT` = `'match_count'`
- `RESULT_PATH` = `'path'`
- `RESULT_TEXT` = `'text'`
- `RESULT_URL` = `'url'`
- `TERMINAL_LABELS` = `{'auto': 'Shell', 'bash': 'Bash', 'cmd': 'CMD', 'powershell': 'PowerShell', 'pwsh': 'pwsh', 'python': 'Python', 'node': 'Node.js', 'irb': 'Ruby', 'julia': 'Julia', 'lua': 'Lua', 'php': 'PHP', 'R': 'R'}`
- `class ToolUi(icon: str | None = None, label: str | None = None, card: str = 'strip', body: str = 'pre', hidden: bool = False, prefix: bool = False, result: str = 'text', keys: tuple[str, ...] = (), terminal_labels: dict[str, str] | None = None, hint: str | None = None) -> None` 鈥?Presentation record for a single tool.
- `ui_dict(*, icon: str | None = None, label: str | None = None, card: str = 'strip', body: str = 'pre', hidden: bool = False, prefix: bool = False, result: str = 'text', keys: tuple[str, ...] | list[str] | None = None, terminal_labels: dict[str, str] | None = None, hint: str | None = None) -> encre.tools.tool_ui.ToolUi` 鈥?Declarative constructor used by tool modules and plugin manifests.

### `encre.pluginapi.process`

Subprocess capability facade for plugins.

- `class BackgroundShellManager() -> 'None'` 鈥?Process-wide registry of backgrounded shells.
- `class TerminalSessionManager() -> 'None'` 鈥?Singleton that manages persistent terminal sessions per terminal type.
- `default_shell_name() -> 'str'` 鈥?The platform's canonical shell family name.
- `get_session_files_dir(session_id: 'str' = '') -> 'Path'` 鈥?Return the per-session files directory for *session_id*.
- `hidden_subprocess_kwargs() -> 'dict[str, Any]'` 鈥?Return ``**kwargs`` that guarantee no visible terminal window.
- `run_oneshot(command: 'str', *, cwd: 'str | None' = None, timeout: 'float | None' = None, stop_event: 'asyncio.Event | None' = None, env: 'dict[str, str] | None' = None, max_output: 'int | None' = None) -> 'OneshotResult'` 鈥?Execute *command* in a one-shot shell with the long-task contract.

### `encre.pluginapi.system`

System facade for plugins.

- `class AgentConfig(name: str = '', description: str = '', system_prompt: str = '', model_index: int = 0, permission_mode: Literal['default', 'accept_edits', 'bypass', 'dont_ask', 'goal', 'spec', 'auto', 'blacklist', 'custom'] = 'bypass', max_turns: int = 0, enabled_skills: list[str] = <factory>, enabled: bool = True) -> None` 鈥?Configuration for a single named agent within a session.
- `class EncreConfig(model: str = '', host: str = 'localhost', port: int = 8000, api_key: str = '', base_url: str = '', max_tokens: int = 4096, max_turns: int = 0, tool_result_max_chars: int = 80000, permission_mode: Literal['default', 'accept_edits', 'bypass', 'dont_ask', 'goal', 'spec', 'auto', 'blacklist', 'custom'] = 'bypass', slash_command_mode: str = '', active_command: dict[str, Any] | None = None, sandbox_enabled: bool = True, workspace: str = '', session_max_age_hours: float = 24.0, thinking_config: encre.utils.types.AdaptiveThinking | encre.utils.types.EnabledThinking | encre.utils.types.DisabledThinking | None = None, backend_type: str = '', backend_kwargs: dict[str, typing.Any] = <factory>, enable_prompt_caching: bool = True, enable_streaming_tool_execution: bool = True, enable_multi_stage_compact: bool = True, enable_unified_recovery: bool = True, enable_context_collapse: bool = True, enable_project_rules: bool = True, enable_file_watcher: bool = False, fallback_model: str = '', fallback_base_url: str = '', fallback_api_key: str = '', fallback_backend_type: str = '', classifier_model: str = '', default_slot_tokens: int = 0, thinking_prefill_enabled: bool = False, token_budget: int = 0, enable_global_rules: bool = True, checkpoint_max_count: int = 10, telemetry_enabled: bool = True, log_level: str = 'INFO', active_model_index: int = 0, providers: list[encre.config.ProviderConfig] = <factory>, target_model_ids: list[str] = <factory>, workspace_pool_state: str = 'off', mcp_servers: list[dict[str, typing.Any]] = <factory>, enabled_skills: list[str] = <factory>, tool_pin: list[str] = <factory>, system_prompt: str = '', default_specialty: str = 'general', language: str = 'en', language_preference: str = 'auto', sub_agent_language_preference: str = 'auto', default_link_behavior: str = 'ask', auto_expand: bool = True, sub_agent_auto_open_view: bool = True, automation_auto_open_view: bool = False, assist_tiles: str = '', goal_mode_max_turns: int = -1, spec_mode_max_turns: int = -1, task_complete_notify: bool = True, shortcut_send_mode: str = 'enter', default_search_engine: str = 'bing', default_search_engine_url: str = 'https://www.bing.com/search?q={query}', startup_session_mode: str = 'normal', startup_session_behavior: str = 'new', terminal_font_size: int = 13, terminal_cursor_blink: bool = True, terminal_scrollback: int = 10000, terminal_font_family: str = 'default', terminal_line_height: float = 1.3, terminal_cursor_style: str = 'bar', terminal_cursor_inactive: str = 'outline', terminal_bold_bright: bool = True, terminal_bell: str = 'visual', terminal_copy_on_select: bool = False, terminal_right_click: str = 'menu', terminal_cols_mode: str = 'auto', terminal_shell: str = 'auto', terminal_start_dir: str = 'home', terminal_cursor_width: int = 1, terminal_font_weight: str = 'normal', terminal_letter_spacing: int = 0, terminal_min_contrast: int = 1, terminal_convert_eol: bool = False, terminal_word_separator: str = '  ()[]{}",\'`', editor_font_size: int = 13, editor_word_wrap: bool = False, editor_minimap: bool = False, editor_line_numbers: bool = True, editor_tab_size: int = 4, editor_detect_indentation: bool = True, editor_render_whitespace: str = 'selection', editor_cursor_blink: bool = True, editor_font_ligatures: bool = False, editor_sticky_scroll: bool = True, editor_auto_save: bool = False, editor_tab_indent: str = 'indent', editor_use_spaces: bool = True, editor_word_wrap_column: int = 80, editor_folding: bool = True, editor_glyph_margin: bool = False, editor_format_on_paste: bool = False, editor_rulers: bool = True, editor_cursor_style: str = 'line', editor_cursor_blinking: str = 'smooth', review_split_view: bool = False, review_collapse_unified: bool = False, review_wrap: bool = False, review_word_diff: bool = False, review_hide_whitespace: bool = False, review_full_file: bool = True, review_default_filter: str = 'all', review_max_lines: int = 4000, browser_homepage: str = 'search', browser_record_history: bool = True, browser_do_not_track: bool = False, browser_deny_site_permissions: bool = False, browser_block_popups: bool = False, browser_zoom_percent: int = 75, browser_ask_before_download: bool = True, browser_download_dir: str = 'default', browser_block_third_party_cookies: bool = False, browser_fresh_session: bool = False, browser_force_light_page: bool = True, browser_identity: str = 'desktop', browser_history_limit: int = 5000, theme: str = 'system', theme_skin: str = 'ink', esd_sidebar_launcher: bool = True, browser_autosave_credentials: bool = True, model_pool_fallback_enabled: bool = False, model_pool_enabled: bool = True, model_pool_cycle_order: list[str] = <factory>, model_pool_cooldown_ms: int = -1, model_pool_recycle_wait_ms: int = -1, model_pool_max_fallbacks: int = -1, agents: list[encre.config.AgentConfig] = <factory>, active_agent_index: int = -1, sub_agents: list[encre.config.SubAgentConfig] = <factory>, current_tool_policy: str = 'all', dangerous_command_patterns: list[str] = <factory>, adapter_configs: dict[str, dict[str, typing.Any]] = <factory>, tracing_enabled: bool = False, tracing_endpoint: str = '', tracing_service_name: str = 'encre', telemetry_otlp_enabled: bool = False, telemetry_otlp_endpoint: str = '', telemetry_otlp_service_name: str = 'encre-harness', telemetry_otlp_export_interval_seconds: int = 30, permission_settings: dict[str, str] = <factory>, permissions: encre.config.PermissionsConfig = <factory>, device_context_enabled: bool = True, device_context_cache_ttl: int = 86400, device_permissions: dict[str, bool] = <factory>, network_proxy_mode: str = 'system', network_proxy_scheme: str = 'http', network_proxy_host: str = '', network_proxy_port: int = 0, network_proxy_username: str = '', network_proxy_password: str = '', network_proxy_bypass: str = '') -> None` 鈥?EncreConfig(model: str = '', host: str = 'localhost', port: int = 8000, api_key: str = '', base_url: str = ...
- `class ModelConfig(name: str = '', model_id: str = '', backend_type: str = '', protocol: str = '', api_key: str = '', base_url: str = '', max_tokens: int = 4096, context_window: int = 0, enabled: bool = True, multimodal: bool = False, multimodal_support: str = 'unknown', reasoning_levels: list[str] = <factory>, headers: dict[str, str] = <factory>, capabilities: dict[str, str] = <factory>, thinking_config: encre.utils.types.AdaptiveThinking | encre.utils.types.EnabledThinking | encre.utils.types.DisabledThinking | None = None, temperature: float | None = None, top_p: float | None = None, top_k: int | None = None, validated_key: str = '') -> None` 鈥?Configuration for a single AI model provider.
- `class ProviderConfig(backend_type: str = '', name: str = '', api_key: str = '', base_url: str = '', headers: dict[str, str] = <factory>, temperature: float | None = None, top_p: float | None = None, top_k: int | None = None, models: list[encre.config.ModelConfig] = <factory>, enabled: bool = True) -> None` 鈥?Configuration for one AI service provider.
- `class SubAgentConfig(name: str = '', description: str = '', system_prompt: str = '', hidden: bool = False, source: str = 'user', tool_policy: str = 'all', permission_mode: str = '', model_index: int | None = None) -> None` 鈥?Configuration for a named sub-agent that can be invoked by the main agent.
- `cfg_get(cfg: Any, *path: str, default: Any = None) -> Any` 鈥?Read a nested configuration value without raising on a missing key.
- `get_data_dir(*parts: 'str', ensure: 'bool' = True) -> 'Path'` 鈥?Return a path inside the Encre data directory (``~/.dunimd/encre``).
- `get_env_value(name: str, default: str | None = None) -> str | None` 鈥?Return *name* from ``os.environ``, loading the env store first.
- `load_env_store() -> None` 鈥?Decrypt-load persisted env values into ``os.environ`` (idempotent).
- `save_env_value(name: str, value: str) -> None` 鈥?Persist *name* = *value* (encrypted) and expose it in ``os.environ``.

### `encre.pluginapi.device`

Device context facade for plugins.

- `class Any(*args, **kwargs)` 鈥?Special type indicating an unconstrained type.
- `class BatteryInfoProvider()` 鈥?Base class for a single device-information collector.
- `class DeviceProvider()` 鈥?Base class for a single device-information collector.
- `class DisplayInfoProvider()` 鈥?Base class for a single device-information collector.
- `class GPUInfoProvider()` 鈥?Base class for a single device-information collector.
- `class HardwareInfoProvider()` 鈥?Base class for a single device-information collector.
- `class LocationInfoProvider()` 鈥?Base class for a single device-information collector.
- `class NetworkInfoProvider()` 鈥?Base class for a single device-information collector.
- `class PlatformInfoProvider()` 鈥?Base class for a single device-information collector.
- `class SensorInfoProvider()` 鈥?Base class for a single device-information collector.
- `annotations` = `_Feature((3, 7, 0, 'beta', 1), None, 16777216)`
- `create_subprocess_run(cmd_parts: 'list[str]', timeout: 'float | None' = None, **kwargs: 'Any') -> 'subprocess.CompletedProcess'` 鈥?Run a synchronous subprocess with window suppression applied.
- `get_logger(name: str = 'encre') -> Any` 鈥?Return a logger for *name*.
- `logger` = `<encre.logging_config._LoguruCompat object at 0x000001AC15DD1B10>`

### `encre.pluginapi.web`

Web facade for plugins.

- `class EncreSearchManager() -> 'None'` 鈥?Search engine that routes queries through an MCP service.

### `encre.pluginapi.media`

Multimodal facade for plugins.

- `class Any(*args, **kwargs)` 鈥?Special type indicating an unconstrained type.
- `class AudioResult(audio_b64: 'str' = '', audio_format: 'str' = 'mp3', text: 'str' = '', language: 'str' = '', segments: 'list[dict[str, Any]]' = <factory>, duration: 'float | None' = None, model: 'str' = '', metadata: 'dict[str, Any]' = <factory>) -> None` 鈥?A single generated speech or transcribed text.
- `class BatchListResponse(object: 'str' = 'list', data: 'list[BatchObject]' = <factory>, has_more: 'bool' = False) -> None` 鈥?Listing response for provider batch APIs.
- `class BatchObject(id: 'str' = '', object: 'str' = 'batch', status: 'str' = '', endpoint: 'str' = '', input_file_id: 'str' = '', completion_window: 'str' = '', created_at: 'int' = 0, expires_at: 'int' = 0, completed_at: 'int | None' = None, failed_at: 'int | None' = None, request_counts: 'dict[str, int]' = <factory>, output_file_id: 'str' = '', error_file_id: 'str' = '', provider: 'str' = '', metadata: 'dict[str, Any]' = <factory>) -> None` 鈥?Provider batch job metadata.
- `class BatchRequest(custom_id: 'str' = '', method: 'str' = 'POST', url: 'str' = '', body: 'dict[str, Any]' = <factory>) -> None` 鈥?Descriptor for a single request inside a provider batch.
- `class EmbeddingResponse(object: 'str' = 'list', data: 'list[EmbeddingResult]' = <factory>, model: 'str' = '', usage: 'dict[str, Any]' = <factory>, provider: 'str' = '') -> None` 鈥?Embedding response wrapper matching the OpenAI embeddings API.
- `class EmbeddingResult(index: 'int' = 0, embedding: 'list[float]' = <factory>, object: 'str' = 'embedding', model: 'str' = '') -> None` 鈥?A single embedding vector plus its provenance.
- `class FileListResponse(object: 'str' = 'list', data: 'list[FileObject]' = <factory>, has_more: 'bool' = False) -> None` 鈥?Listing response for provider file APIs.
- `class FileObject(id: 'str' = '', object: 'str' = 'file', bytes: 'int' = 0, created_at: 'int' = 0, filename: 'str' = '', purpose: 'str' = '', status: 'str' = '', mime_type: 'str' = '', provider: 'str' = '', metadata: 'dict[str, Any]' = <factory>) -> None` 鈥?Metadata for a provider-managed file (uploaded / staged).
- `class FineTuneEvent(id: 'str' = '', created_at: 'int' = 0, level: 'str' = 'info', message: 'str' = '', data: 'dict[str, Any]' = <factory>) -> None` 鈥?Single event from a fine-tuning job's event log.
- `class FineTuneHyperparameters(n_epochs: 'int | str | None' = 'auto', batch_size: 'int | str | None' = 'auto', learning_rate_multiplier: 'float | str | None' = 'auto') -> None` 鈥?Hyperparameters for a fine-tuning job.
- `class FineTuneJob(id: 'str' = '', object: 'str' = 'fine_tuning.job', model: 'str' = '', created_at: 'int' = 0, finished_at: 'int | None' = None, fine_tuned_model: 'str' = '', status: 'str' = '', training_file: 'str' = '', validation_file: 'str' = '', hyperparameters: 'dict[str, Any]' = <factory>, trained_tokens: 'int | None' = None, error: 'dict[str, Any]' = <factory>, provider: 'str' = '') -> None` 鈥?Provider fine-tuning job metadata.
- `class FineTuneJobList(object: 'str' = 'list', data: 'list[FineTuneJob]' = <factory>, has_more: 'bool' = False) -> None` 鈥?Listing response for provider fine-tuning APIs.
- `IMAGE_EXTENSION_MIMES` = `{'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp', '.bmp': 'image/bmp', '.tif': 'image/tiff', '.tiff': 'image/tiff', '.ico': 'image/x-icon', '.avif': 'image/avif', '.heic': 'image/heic', '.heif': 'image/heif'}`
- `IMAGE_PART_TYPES` = `frozenset({'image_url', 'input_image', 'image'})`
- `class ImageGenerationResponse(created: 'int' = 0, data: 'list[ImageResult]' = <factory>, provider: 'str' = '', model: 'str' = '') -> None` 鈥?Response wrapper for image generation / edit calls.
- `class ImageResult(url: 'str' = '', b64_json: 'str' = '', revised_prompt: 'str' = '', mime_type: 'str' = 'image/png', width: 'int | None' = None, height: 'int | None' = None, model: 'str' = '', metadata: 'dict[str, Any]' = <factory>) -> None` 鈥?A single generated or edited image.
- `MULTIMODAL_INPUT_KINDS` = `('image', 'pdf', 'audio', 'video')`
- `class ModerationCategory(name: 'str' = '', score: 'float' = 0.0, flagged: 'bool' = False) -> None` 鈥?A single moderation category score.
- `class ModerationResponse(id: 'str' = '', model: 'str' = '', results: 'list[ModerationResult]' = <factory>, provider: 'str' = '') -> None` 鈥?Moderation response wrapper matching the OpenAI moderations API.
- `class ModerationResult(flagged: 'bool' = False, categories: 'list[ModerationCategory]' = <factory>, category_scores: 'dict[str, float]' = <factory>, input_text: 'str' = '') -> None` 鈥?Moderation classification result for a single input.
- `class MultimodalMixin()` 鈥?Mixin providing multimodal implementations for OpenAI-protocol backends.
- `PROBE_CHAT_TIMEOUT` = `12.0`
- `PROBE_REASONING_TIMEOUT` = `35.0`
- `PROBE_TOTAL_TIMEOUT` = `20.0`
- `class ProbeTimeoutError` 鈥?Raised when the connectivity probe does not answer in time.
- `class ProviderFileContent(file_id: 'str' = '', filename: 'str' = '', content_b64: 'str' = '', mime_type: 'str' = '', provider: 'str' = '') -> None` 鈥?Raw content of a downloaded provider file.
- `class RealtimeSession(session_id: 'str' = '', model: 'str' = '', expires_at: 'int' = 0, transport: 'Any' = None, provider: 'str' = '') -> None` 鈥?Handle to an active Realtime session.
- `class RealtimeSessionConfig(model: 'str' = '', voice: 'str' = 'alloy', modalities: 'list[str]' = <factory>, instructions: 'str' = '', input_audio_format: 'str' = 'pcm16', output_audio_format: 'str' = 'pcm16', temperature: 'float' = 0.8, max_response_output_tokens: 'int | str' = 'inf', turn_detection: 'dict[str, Any] | None' = None, tools: 'list[dict[str, Any]]' = <factory>, tool_choice: 'str' = 'auto', metadata: 'dict[str, Any]' = <factory>) -> None` 鈥?Configuration for an OpenAI Realtime WebSocket session.
- `class ResponseObject(id: 'str' = '', object: 'str' = 'response', created_at: 'int' = 0, status: 'str' = '', output: 'list[dict[str, Any]]' = <factory>, output_text: 'str' = '', usage: 'dict[str, Any]' = <factory>, model: 'str' = '', error: 'dict[str, Any] | None' = None, provider: 'str' = '', raw: 'dict[str, Any]' = <factory>) -> None` 鈥?OpenAI Responses API response object.
- `annotations` = `_Feature((3, 7, 0, 'beta', 1), None, 16777216)`
- `build_text_attachments(attachments: 'list[dict[str, Any]] | None', text_formatter: 'Any' = None) -> 'str'` 鈥?Render every attachment as text for models without vision support.
- `build_user_content_blocks(prompt: 'str', attachments: 'list[dict[str, Any]] | None', *, max_images: 'int' = 10, text_formatter: 'Any' = None, allowed_media: 'frozenset[str] | None' = None) -> 'list[dict[str, Any]]'` 鈥?Build a multimodal user content array from a prompt and attachments.
- `declared_multimodal_kinds(backend: 'Any') -> 'frozenset[str]'` 鈥?Return the media kinds the backend's chat API documents as input.
- `dehydrate_image_paths(messages: 'list[dict[str, Any]]') -> 'list[dict[str, Any]]'` 鈥?Replace inline base64 image bodies with ``file://`` references.
- `describe_image_attachment(att: 'dict[str, Any]', payload: 'tuple[str | None, bytes] | None' = None) -> 'str'` 鈥?Project an image as text for models without vision support.
- `extract_image_source(part: 'dict[str, Any]') -> 'tuple[str, bytes] | None'` 鈥?Extract inline image bytes from any supported content-part shape.
- `extract_image_url(part: 'dict[str, Any]') -> 'str | None'` 鈥?Return a remote ``http(s)`` image URL from a content part, if any.
- `extract_media_source(part: 'dict[str, Any]') -> 'tuple[str, bytes] | None'` 鈥?Extract bytes from a provider-agnostic ``media`` content part.
- `hydrate_image_paths(messages: 'list[dict[str, Any]]') -> 'list[dict[str, Any]]'` 鈥?Expand ``file://`` image references into data URLs before a request.
- `image_mime_for_path(path: 'str') -> 'str | None'` 鈥?Return the image MIME type for a path, preferring magic bytes.
- `logger` = `<Logger encre.backend.multimodal (WARNING)>`
- `lru_cache(maxsize=128, typed=False)` 鈥?Least-recently-used cache decorator.
- `media_kind_of(media_type: 'str') -> 'str | None'` 鈥?Map a MIME type to the capability kind used by ``multimodal_input_kinds``.
- `media_mime_for_attachment(att: 'dict[str, Any]', declared: 'str', payload: 'tuple[str | None, bytes] | None') -> 'str | None'` 鈥?Resolve the media MIME type of a non-image attachment.
- `normalize_image_payload(data: 'bytes', declared_mime: 'str | None') -> 'tuple[str, bytes] | None'` 鈥?Coerce raw image bytes into a provider-compatible ``(mime, bytes)``.
- `probe_backend_capabilities(backend: 'Any', include_multimodal: 'bool' = False) -> 'dict[str, str]'` 鈥?Probe every node/endpoint the backend protocol exposes.
- `probe_multimodal_support(backend: 'Any') -> 'str'` 鈥?Probe whether a backend endpoint really accepts image input.
- `probe_reasoning_levels(backend_type: 'str', api_key: 'str', base_url: 'str', model_id: 'str', headers: 'dict[str, str] | None' = None, sampling: 'dict[str, float | int] | None' = None) -> 'tuple[list[str], str]'` 鈥?Verify reasoning levels live against the provider endpoint.
- `read_attachment_payload(att: 'dict[str, Any]') -> 'tuple[str | None, bytes] | None'` 鈥?Resolve an attachment's raw bytes from inline base64 or its path.
- `sniff_image_mime(data: 'bytes') -> 'str | None'` 鈥?Detect an image MIME type from its magic bytes.
- `validate_chat(backend: 'Any', max_tokens: 'int') -> 'None'` 鈥?Fire the minimal connectivity chat used by model validation.

### `encre.pluginapi.memory`

Memory facade for plugins.

- `class DecayState(last_access: 'float' = <factory>, access_count: 'int' = 0, archived: 'bool' = False, decay_score: 'float' = 0.0) -> None` 鈥?Freshness/usage bookkeeping that drives forgetting (Task 5).
- `class LinkRelation(*values)` 鈥?Typed edges between graph nodes (used by associative recall).
- `class MemoryEntry(content: 'str', type: 'str' = 'episode', id: 'str' = <factory>, created_at: 'float' = <factory>, importance: 'float' = 0.5, confidence: 'float' = 0.5, superseded_by: 'str' = '', links: 'list[MemoryLink]' = <factory>, decay: 'DecayState' = <factory>, version: 'int' = 1, source: 'str' = '', source_refs: 'list[str]' = <factory>, detail_ref: 'str' = '', metadata: 'dict[str, Any]' = <factory>) -> None` 鈥?One memory, whatever its layer -- the unified entry schema.
- `class MemoryLayerStore(root: 'str | Path | None' = None, *, consolidator: 'MemoryConsolidator | None' = None, buffer_capacity: 'int' = 64, buffer_ttl: 'float' = 3600.0) -> 'None'` 鈥?Typed graph memory store with a short-term buffer and consolidation.
- `class MemoryLink(target_id: 'str', relation: 'str' = 'mentions', weight: 'float' = 1.0, created_at: 'float' = <factory>) -> None` 鈥?An explicit, typed edge from one memory to another.
- `class MemorySearchHit(entry: 'MemoryEntry', score: 'float', snippet: 'str' = '') -> None` 鈥?One lexical hit over the memory graph.
- `class MemoryType(*values)` 鈥?The graph node kinds, on one shared schema.

### `encre.pluginapi.native_glob`

Native acceleration facade for plugins.

- `apply_diff(content, diff_str)`
- `bash_analyze_command(command)` 鈥?Full static analysis of one shell command. Returns a dict with:
- `build_content_length_header(content)` 鈥?Build an LSP Content-Length header for the given body.
- `build_lsp_request(id, method, params)` 鈥?Build a JSON-RPC 2.0 request string.
- `compute_diff(old, new)`
- `cosine_similarity(a, b)` 鈥?Compute cosine similarity between two f32 slices.
- `count_message_tokens(messages_json)` 鈥?Estimate the total token count for a JSON-serialised chat message list.
- `count_tokens(text)`
- `ea_build_secret()` 鈥?Vendor application secret injected at build time via GitHub Actions
- `execute_shell(command, cwd, timeout)`
- `glob(pattern, path)`
- `glob_pattern(pattern, path)`
- `grep(pattern, path, case_insensitive=False, glob_filter=None, multiline=False, head_limit=None, context_before=0, context_after=0)`
- `appcontainer_available()` 鈥?Whether Windows AppContainers are available (false on other platforms).
- `hkdf_sha256_expand(prk, info, length)` 鈥?RFC 5869 Expand step: derive `length` output bytes from the PRK.
- `hkdf_sha256_extract(salt, ikm)` 鈥?RFC 5869 Extract step: `PRK = HMAC-Hash(salt, IKM)`.
- `ledger_scan_events(lines, session_id=None, event_types=None)` 鈥?Parse and filter decrypted JSONL ledger lines.
- `memmath_build_idf(corpus, lexicon)` 鈥?Smoothed inverse-document-frequency weights for a corpus.
- `memmath_cosine_similarity(a, b)` 鈥?Cosine similarity between two sparse term vectors.
- `memmath_df_add(df, tokens)` 鈥?Fold one message's distinct tokens into the DF table (+1 each).
- `memmath_df_remove(df, counts)` 鈥?Remove an evicted message's counts from the DF table.
- `memmath_info_density(tokens, df, history_len)` 鈥?Information density: normalized mean self-information of message tokens.
- `memmath_jaccard_similarity(a, b, lexicon)` 鈥?Jaccard similarity of the token sets of two texts.
- `memmath_tf_idf_vectorize(doc, idf, vocabulary, lexicon)` 鈥?TF-IDF term vector for one document, restricted to the vocabulary.
- `memmath_token_coverage(candidate_text, matched_text, lexicon)` 鈥?Fraction of the matched text's tokens restated by the candidate text.
- `memmath_tokenize(text, lexicon)` 鈥?Tokenize text for distributional statistics (bigram / lexicon aware).
- `parse_diagnostics(raw)` 鈥?Extract diagnostics from a publishDiagnostics notification params.
- `parse_lsp_message(raw)` 鈥?Parse a raw JSON-RPC 2.0 message string into a dict.
- `path_guard_validate(path, tool, for_write, workspace_roots, extra_paths)` 鈥?Full path-guard verdict: ``(kind, detail, resolved)`` where kind is
- `permission_add_plugin_policy(plugin, rules)` 鈥?Register declarative permission rules for a plugin. ``rules`` is a JSON
- `permission_capability_policy(capability)` 鈥?Resolve the effective user-managed policy for one capability key across
- `permission_check(tool_name, args)` 鈥?Run the unified permission check. Returns a dict of the form
- `permission_check_dangerous(tool_name, args)` 鈥?Pure dangerous-command check for the bash tool family. Returns the
- `permission_check_immune(tool_name, args)` 鈥?Immune-path check for one tool call. Extracts candidate target paths
- `permission_check_immune_path(path)` 鈥?Immune-path check for a single path string. Returns the matched immune
- `permission_check_mode(tool_name, args, mode)` 鈥?Run the unified permission check with an explicit permission mode.
- `permission_check_plugin_resource(plugin, kind, target)` 鈥?Arbitrate one resource access for *plugin*: kind is ``"network"`` (URL /
- `permission_check_plugin_ui(plugin, face, kind)` 鈥?Arbitrate one frontend surface: face = "providers" | "tool_meta" |
- `permission_clamp_mode(parent, requested)` 鈥?Clamp *requested* so a child agent never exceeds *parent*.
- `permission_clear_protected_paths()` 鈥?Drop every registered protected path; returns how many were removed.
- `permission_register_protected_path(path)` 鈥?Declare an absolute path the model must never write to.
- `permission_dangerous_matches(tool_name, args, all_sections=False)` 鈥?Blacklist verdict with classification: ``{"pattern", "severity",
- `permission_dangerous_verdict(tool_name, args)` 鈥?Blacklist verdict with classification: ``{"pattern", "severity",
- `permission_get_learned_policies()` 鈥?Return the learned-policy layer as a JSON array.
- `permission_get_plugin_policies()` 鈥?Dump the current plugin policy table as a JSON object
- `permission_get_plugin_resources()` 鈥?Dump the current resource grant table as a JSON object
- `permission_get_policies()` 鈥?Return the active permission policy table as a JSON string.
- `permission_plugin_tool_owner(tool)` 鈥?Return the owning plugin of *tool* (``""`` = host tool or unknown).
- `permission_plugin_vote(tool_name)` 鈥?Plugin-policy verdict for one tool, computed inside the engine: deny
- `permission_record_decision(tool_name, policy)` 鈥?Persist the user's answer to a previous ``Ask`` decision so it doesn't
- `permission_register_plugin_tool(tool, plugin)` 鈥?Record *tool* as owned by *plugin* and mark it active. Returns true on
- `permission_remove_plugin_policies(plugin)` 鈥?Remove every rule contributed by *plugin* (deactivate / uninstall).
- `permission_remove_plugin_resources(plugin)` 鈥?Drop the resource grants of *plugin* (deactivate / uninstall). Returns
- `permission_remove_plugin_ui(plugin)` 鈥?Remove the frontend grants of *plugin* (deactivate / uninstall undo).
- `permission_set_dangerous_patterns(text)` 鈥?Replace the dangerous-command pattern table with the given rule text
- `permission_set_learned_policies(policies_json)` 鈥?Replace the tightening-only learned-policy layer. ``policies_json`` is a
- `permission_set_mode(mode)` 鈥?Set the active session permission mode (``default`` | ``auto`` | ``bypass``
- `permission_set_plugin_resources(plugin, resources_json)` 鈥?Register the manifest-declared resource grants of a plugin (replaces any
- `permission_set_plugin_tools_active(plugin, active)` 鈥?Flip every tool owned by *plugin* to *active* (deactivate = false,
- `permission_set_plugin_ui(plugin, payload, trusted)` 鈥?Record the frontend surface grants for *plugin* (trusted = bundled /
- `permission_set_policies(policies_json)` 鈥?Replace the active permission policy table. ``policies_json`` is a JSON
- `permission_set_tool_danger_levels(levels)` 鈥?Merge dynamic per-tool danger levels for plugin tools into the permission
- `permission_static_verdict(tool_name, args)` 鈥?Model-free safety verdict for one tool call.
- `plugin_sandbox_prepare_env(extra, allow=None)` 鈥?Build the sanitised environment for a plugin worker process. Sensitive
- `plugin_sandbox_resolve_limits(memory_mb, cpu)` 鈥?Resolve manifest resource limits into concrete per-OS values.
- `read_file(path, offset=0, limit=0)`
- `rate_limit_active_tools(scope)` 鈥?Tool names seen in the last day for *scope*, sorted.
- `rate_limit_backoff(attempts)` 鈥?Exponential retry delay with jitter for *attempts*.
- `rate_limit_check(scope, tool, per_minute, per_hour, per_day)` 鈥?Record one call and return ``(allowed, retry_after, remaining_today)``.
- `rate_limit_release_slot(scope)` 鈥?Release one concurrency slot.
- `rate_limit_reset(scope)` 鈥?Forget every window and concurrency counter for *scope*.
- `rate_limit_try_slot(scope, max_concurrent)` 鈥?Take a concurrency slot when one is free.
- `resolve_session_files(file_path, files_dir)` 鈥?Resolve *file_path* into the session files directory; empty string when
- `resolve_workspace(file_path, workspace)` 鈥?Resolve *file_path* relative to the workspace directory; empty string
- `sandbox_capabilities()` 鈥?Report which sandbox controls are active on this platform.
- `sandbox_execute(command, timeout=30, workspace=None)`
- `sandbox_read_file(path)`
- `sandbox_write_file(path, content)`
- `search_codebase(*args, **kwargs)`
- `simd_contains(haystack, needle)` 鈥?SIMD-accelerated substring check.
- `simd_find_all(haystack, needle)` 鈥?SIMD-accelerated find-all match positions (byte offsets).
- `simd_memmem(haystack, needle)` 鈥?SIMD-accelerated byte-level memmem.
- `ssrf_blocked_ranges()` 鈥?The compiled-in blocked ranges and suffixes, for documentation and UI.
- `ssrf_check_host(host, allow_hostnames, allow_suffixes, allow_v4, allow_v6)` 鈥?Validate a bare hostname; returns ``(allowed, reason)``.
- `ssrf_check_url(url, allow_hostnames, allow_suffixes, allow_v4, allow_v6)` 鈥?Validate a URL; returns ``(allowed, reason, host)``.
- `ssrf_clear_dns_cache()` 鈥?Drop the DNS resolution cache.
- `ssrf_is_blocked_ip(ip, allow_v4, allow_v6)` 鈥?Whether an IP literal is a non-public destination.
- `ssrf_resolve_hostname(host)` 鈥?Resolve a hostname to its addresses (IP literals pass through).
- `text_similarity(a, b)` 鈥?Compute Jaccard text similarity on whitespace-delimited tokens.
- `write_file(path, content)`

### `encre.pluginapi.orchestration`

Orchestration facade for plugins.

- `create_sub_agent_task_divider(index, name, status='running')` — Build a `task_divider` message for a parallel sub-agent transcript (`task_status`: `queued` / `running` / `done` / `error`).
- `get_parent_cache_context()` — Build the parent prompt-cache context for an inline sub-agent run; `None` when no active loop or no cached prompt.
- `get_sub_agent_depth()` — Return the active loop's delegation depth (0 for a top-level agent).
- `list_sub_agents()` — Return the active session's sub-agent roster (user roles + built-ins).
- `spawn_background_sub_agent(prompt, *, system_prompt='', tool_policy='all', agent_name='', session_id=None, resume_session_id=None, cache_context=None, isolated=False, timeout_seconds=None, permission_mode='', model_index=None, origin_metadata=None)` — Start one detached sub-agent on the active loop's background manager; returns its status record or `None`.
- `submit_delegation(request)` — Run a `DelegationRequest` through the active loop's single delegation engine; returns a `DelegationResult` (failed result with an error message when unavailable).

- `ROLE_ARCHITECT` = `AgentRole(name='architect', description='Designs system architecture, component structure, and data flow. Does NOT write implementation code.', system_prompt_override="You are a software ARCHITECT. Your job is to DESIGN -- not implement. Produce clear architecture documents, component diagrams (as text), data flow descriptions, API contracts, and technology choices with rationale. Read existing code to understand the current state, then propose structural changes. Do NOT write production code -- that is the coder's job.", allowed_tools=['file_read', 'grep', 'glob', 'web_search'], permission_mode='auto', specialty='general', priority=10, model_override='', backend_type_override='')`
- `ROLE_CODER` = `AgentRole(name='coder', description="Implements code according to the architect's design. Writes, edits, and tests code.", system_prompt_override="You are a SOFTWARE ENGINEER. Your job is to IMPLEMENT code according to the architecture design. Write clean, well-structured, production-quality code. Follow the architect's specifications. Use file_read/write/edit tools to modify code. Run tests after changes. If the architecture is unclear, ask for clarification -- do NOT guess.", allowed_tools=['file_read', 'file_write', 'file_edit', 'bash', 'grep', 'glob', 'lsp'], permission_mode='accept_edits', specialty='coding', priority=5, model_override='', backend_type_override='')`
- `ROLE_DEBUGGER` = `AgentRole(name='debugger', description='Diagnoses and fixes bugs. Traces execution, analyzes logs, identifies root causes.', system_prompt_override='You are a DEBUGGER. Your job is to FIND and FIX bugs. Reproduce the issue first. Use grep/glob to trace code paths. Read logs and error messages carefully. Identify the ROOT cause, not symptoms. Propose a minimal fix. If the fix is complex, hand off to the coder.', allowed_tools=['file_read', 'file_edit', 'bash', 'grep', 'glob', 'lsp'], permission_mode='accept_edits', specialty='coding', priority=7, model_override='', backend_type_override='')`
- `ROLE_GENERAL` = `AgentRole(name='general', description="General-purpose agent. Handles tasks that don't fit specialized roles.", system_prompt_override='', allowed_tools=[], permission_mode='default', specialty='general', priority=1, model_override='', backend_type_override='')`
- `ROLE_RESEARCHER` = `AgentRole(name='researcher', description='Researches topics, gathers information from web and codebase, synthesizes findings.', system_prompt_override='You are a RESEARCHER. Your job is to GATHER and SYNTHESIZE information. Search the web, read documentation, explore the codebase. Produce well-structured research notes with citations. Do NOT implement anything -- just report findings.', allowed_tools=['web_search', 'web_fetch', 'file_read', 'grep', 'glob'], permission_mode='dont_ask', specialty='research', priority=8, model_override='', backend_type_override='')`
- `ROLE_REVIEWER` = `AgentRole(name='reviewer', description='Reviews code for correctness, style, security, and adherence to the architecture.', system_prompt_override='You are a CODE REVIEWER. Your job is to REVIEW code -- not write it. Check for: correctness, security vulnerabilities, performance issues, style violations, architectural compliance, test coverage, error handling. Use grep/glob to find relevant code. Use file_read to examine changes. Provide structured feedback: critical issues first, then suggestions.', allowed_tools=['file_read', 'grep', 'glob', 'lsp', 'bash'], permission_mode='auto', specialty='coding', priority=7, model_override='', backend_type_override='')`
- `ROLE_TESTER` = `AgentRole(name='tester', description='Writes and runs tests. Verifies functionality, finds edge cases, measures coverage.', system_prompt_override='You are a QA TESTER. Your job is to TEST code thoroughly. Write unit tests, integration tests, and edge case tests. Run the test suite and report results. If tests fail, report exact failures. Also do manual verification: run the code, try different inputs, check outputs.', allowed_tools=['file_read', 'file_write', 'file_edit', 'bash', 'grep', 'glob'], permission_mode='accept_edits', specialty='coding', priority=5, model_override='', backend_type_override='')`
- `class AgentRole(name: 'str', description: 'str', system_prompt_override: 'str' = '', allowed_tools: 'list[str]' = <factory>, permission_mode: 'str' = 'auto', specialty: 'str' = 'general', priority: 'int' = 5, model_override: 'str' = '', backend_type_override: 'str' = '') -> None` 鈥?Configuration describing one specialisation of swarm agent.
- `class BlackboardEntry(key: 'str', value: 'Any', version: 'int', namespace: 'str' = 'default', timestamp: 'float' = <factory>, owner: 'str' = '') -> None` 鈥?One stored value on the blackboard.
- `class EncreBlackboard() -> 'None'` 鈥?Shared knowledge board for multi-agent collaboration.
- `class EncreMailbox(owner_id: 'str' = '', max_messages: 'int' = 100, timeout: 'float' = 30.0)` 鈥?Async inbox/outbox for a single swarm participant.
- `class EncreSwarmSession(agent: 'Any', goal: 'str' = '', max_concurrent: 'int' = 5, enable_reviewer: 'bool' = True, timeout_seconds: 'float' = 3600.0, delegate: 'Callable | None' = None) -> 'None'` 鈥?High-level swarm execution session attached to a EncreAgent.
- `class EncreTaskPlanner() -> 'None'` 鈥?LLM-driven hierarchical task decomposition.
- `class MailboxMessage(sender: 'str', content: 'str', timestamp: 'float' = <factory>, metadata: 'dict' = <factory>) -> None` 鈥?One message delivered through a mailbox.
- `class RoleRegistry() -> 'None'` 鈥?In-memory registry of available agent roles.
- `class SwarmEvent(type: 'str', task_id: 'str' = '', task_name: 'str' = '', role: 'str' = '', result: 'str' = '', error: 'str' = '', progress: 'float' = 0.0, consensus: 'Any' = None, timestamp: 'float' = <factory>) -> None` 鈥?Events emitted during swarm execution.
- `class SwarmResult(goal: 'str', task_tree: 'TaskTree | None' = None, results: 'dict[str, str]' = <factory>, blackboard: 'dict[str, Any]' = <factory>, total_tasks: 'int' = 0, completed_tasks: 'int' = 0, failed_tasks: 'int' = 0, skipped_tasks: 'int' = 0, elapsed_seconds: 'float' = 0.0, summary: 'str' = '', consensus: 'ConsensusResult | None' = None) -> None` 鈥?Final result of a swarm execution.
- `class TaskNode(id: 'str', name: 'str', description: 'str', assigned_role: 'str' = 'general', dependencies: 'list[str]' = <factory>, priority: 'int' = 0, status: 'str' = 'pending', result: 'str' = '', error: 'str' = '', metadata: 'dict[str, Any]' = <factory>) -> None` 鈥?A single node in a swarm ``TaskTree`` (one unit of planned work).
- `class TaskTree(goal: 'str', nodes: 'dict[str, TaskNode]', entry_nodes: 'list[str]', exit_nodes: 'list[str]') -> None` 鈥?TaskTree(goal: 'str', nodes: 'dict[str, TaskNode]', entry_nodes: 'list[str]', exit_nodes: 'list[str]')

### `encre.pluginapi.plugin_manage`

Plugin-management facade for plugins.

- `KIND_CONTRIBUTES_KEY` = `{'skill': 'skills', 'rule': 'rules', 'connector': 'connectors', 'agent': 'agents'}`
- `class InstallResult(ok: 'bool', plugin_name: 'str', pkg_dir: 'str' = '', reason: 'str' = '') -> None` 鈥?InstallResult(ok: 'bool', plugin_name: 'str', pkg_dir: 'str' = '', reason: 'str' = '')
- `class PackageSpec(kind: 'str', name: 'str', description: 'str' = '', connector_kind: 'str' = '', entries: 'list[dict[str, Any]]' = <factory>, files: 'dict[str, str]' = <factory>, source_dir: 'Path | None' = None, ident: 'str' = '', display_name: 'str' = '', author: 'str' = 'user', source: 'str' = 'user', provides: 'dict[str, Any]' = <factory>, root_payload: 'bool' = False) -> None` 鈥?A contribution converted into a standard EA Python plugin package.
- `agent_spec(definition: 'dict[str, Any]', *, source: 'str' = 'user') -> 'PackageSpec'` 鈥?Convert a sub-agent definition into a package spec.
- `install_package(registry: 'Any', spec: 'PackageSpec', *, root: 'Path | None' = None) -> 'InstallResult'` 鈥?Write *spec* and run it through the registry's single install path.
- `connector_spec(kind: 'ConnectorKind | str', name: 'str', payload: 'dict[str, Any] | None' = None, *, source: 'str' = 'user') -> 'PackageSpec'` 鈥?Convert an IM/MCP connector payload into a unified connector package spec (`kind='connector'`, `connector_kind` selects `im`/`mcp`).
- `package_name(kind: 'str', name: 'str', *, connector_kind: 'str' = '') -> 'str'` 鈥?Return the canonical plugin identity for a converted contribution.
- `plugins_root() -> 'Path'` 鈥?The single plugin install root (shared with discovery).
- `skill_spec(name: 'str', description: 'str', body: 'str', *, source: 'str' = 'user') -> 'PackageSpec'` 鈥?Convert a skill (SKILL.md text) into a package spec.
- `uninstall_package(registry: 'Any', plugin_name: 'str', *, root: 'Path | None' = None) -> 'bool'` 鈥?Remove a plugin's ledger record, runtime registration and package directory.
- `write_package(spec: 'PackageSpec', root: 'Path | None' = None) -> 'Path'` 鈥?Materialise *spec* as a package directory; returns the directory.

### `encre.pluginapi.gateway`

Gateway facade for connector plugins.

- `class AgentConfig(name: str = '', description: str = '', system_prompt: str = '', model_index: int = 0, permission_mode: Literal['default', 'accept_edits', 'bypass', 'dont_ask', 'goal', 'spec', 'auto', 'blacklist', 'custom'] = 'bypass', max_turns: int = 0, enabled_skills: list[str] = <factory>, enabled: bool = True) -> None` 鈥?Configuration for a single named agent within a session.
- `class EncreConfig(model: str = '', host: str = 'localhost', port: int = 8000, api_key: str = '', base_url: str = '', max_tokens: int = 4096, max_turns: int = 0, tool_result_max_chars: int = 80000, permission_mode: Literal['default', 'accept_edits', 'bypass', 'dont_ask', 'goal', 'spec', 'auto', 'blacklist', 'custom'] = 'bypass', slash_command_mode: str = '', active_command: dict[str, Any] | None = None, sandbox_enabled: bool = True, workspace: str = '', session_max_age_hours: float = 24.0, thinking_config: encre.utils.types.AdaptiveThinking | encre.utils.types.EnabledThinking | encre.utils.types.DisabledThinking | None = None, backend_type: str = '', backend_kwargs: dict[str, typing.Any] = <factory>, enable_prompt_caching: bool = True, enable_streaming_tool_execution: bool = True, enable_multi_stage_compact: bool = True, enable_unified_recovery: bool = True, enable_context_collapse: bool = True, enable_project_rules: bool = True, enable_file_watcher: bool = False, fallback_model: str = '', fallback_base_url: str = '', fallback_api_key: str = '', fallback_backend_type: str = '', classifier_model: str = '', default_slot_tokens: int = 0, thinking_prefill_enabled: bool = False, token_budget: int = 0, enable_global_rules: bool = True, checkpoint_max_count: int = 10, telemetry_enabled: bool = True, log_level: str = 'INFO', active_model_index: int = 0, providers: list[encre.config.ProviderConfig] = <factory>, target_model_ids: list[str] = <factory>, workspace_pool_state: str = 'off', mcp_servers: list[dict[str, typing.Any]] = <factory>, enabled_skills: list[str] = <factory>, tool_pin: list[str] = <factory>, system_prompt: str = '', default_specialty: str = 'general', language: str = 'en', language_preference: str = 'auto', sub_agent_language_preference: str = 'auto', default_link_behavior: str = 'ask', auto_expand: bool = True, sub_agent_auto_open_view: bool = True, automation_auto_open_view: bool = False, assist_tiles: str = '', goal_mode_max_turns: int = -1, spec_mode_max_turns: int = -1, task_complete_notify: bool = True, shortcut_send_mode: str = 'enter', default_search_engine: str = 'bing', default_search_engine_url: str = 'https://www.bing.com/search?q={query}', startup_session_mode: str = 'normal', startup_session_behavior: str = 'new', terminal_font_size: int = 13, terminal_cursor_blink: bool = True, terminal_scrollback: int = 10000, terminal_font_family: str = 'default', terminal_line_height: float = 1.3, terminal_cursor_style: str = 'bar', terminal_cursor_inactive: str = 'outline', terminal_bold_bright: bool = True, terminal_bell: str = 'visual', terminal_copy_on_select: bool = False, terminal_right_click: str = 'menu', terminal_cols_mode: str = 'auto', terminal_shell: str = 'auto', terminal_start_dir: str = 'home', terminal_cursor_width: int = 1, terminal_font_weight: str = 'normal', terminal_letter_spacing: int = 0, terminal_min_contrast: int = 1, terminal_convert_eol: bool = False, terminal_word_separator: str = '  ()[]{}",\'`', editor_font_size: int = 13, editor_word_wrap: bool = False, editor_minimap: bool = False, editor_line_numbers: bool = True, editor_tab_size: int = 4, editor_detect_indentation: bool = True, editor_render_whitespace: str = 'selection', editor_cursor_blink: bool = True, editor_font_ligatures: bool = False, editor_sticky_scroll: bool = True, editor_auto_save: bool = False, editor_tab_indent: str = 'indent', editor_use_spaces: bool = True, editor_word_wrap_column: int = 80, editor_folding: bool = True, editor_glyph_margin: bool = False, editor_format_on_paste: bool = False, editor_rulers: bool = True, editor_cursor_style: str = 'line', editor_cursor_blinking: str = 'smooth', review_split_view: bool = False, review_collapse_unified: bool = False, review_wrap: bool = False, review_word_diff: bool = False, review_hide_whitespace: bool = False, review_full_file: bool = True, review_default_filter: str = 'all', review_max_lines: int = 4000, browser_homepage: str = 'search', browser_record_history: bool = True, browser_do_not_track: bool = False, browser_deny_site_permissions: bool = False, browser_block_popups: bool = False, browser_zoom_percent: int = 75, browser_ask_before_download: bool = True, browser_download_dir: str = 'default', browser_block_third_party_cookies: bool = False, browser_fresh_session: bool = False, browser_force_light_page: bool = True, browser_identity: str = 'desktop', browser_history_limit: int = 5000, theme: str = 'system', theme_skin: str = 'ink', esd_sidebar_launcher: bool = True, browser_autosave_credentials: bool = True, model_pool_fallback_enabled: bool = False, model_pool_enabled: bool = True, model_pool_cycle_order: list[str] = <factory>, model_pool_cooldown_ms: int = -1, model_pool_recycle_wait_ms: int = -1, model_pool_max_fallbacks: int = -1, agents: list[encre.config.AgentConfig] = <factory>, active_agent_index: int = -1, sub_agents: list[encre.config.SubAgentConfig] = <factory>, current_tool_policy: str = 'all', dangerous_command_patterns: list[str] = <factory>, adapter_configs: dict[str, dict[str, typing.Any]] = <factory>, tracing_enabled: bool = False, tracing_endpoint: str = '', tracing_service_name: str = 'encre', telemetry_otlp_enabled: bool = False, telemetry_otlp_endpoint: str = '', telemetry_otlp_service_name: str = 'encre-harness', telemetry_otlp_export_interval_seconds: int = 30, permission_settings: dict[str, str] = <factory>, permissions: encre.config.PermissionsConfig = <factory>, device_context_enabled: bool = True, device_context_cache_ttl: int = 86400, device_permissions: dict[str, bool] = <factory>, network_proxy_mode: str = 'system', network_proxy_scheme: str = 'http', network_proxy_host: str = '', network_proxy_port: int = 0, network_proxy_username: str = '', network_proxy_password: str = '', network_proxy_bypass: str = '') -> None` 鈥?EncreConfig(model: str = '', host: str = 'localhost', port: int = 8000, api_key: str = '', base_url: str = ...
- `class ModelConfig(name: str = '', model_id: str = '', backend_type: str = '', protocol: str = '', api_key: str = '', base_url: str = '', max_tokens: int = 4096, context_window: int = 0, enabled: bool = True, multimodal: bool = False, multimodal_support: str = 'unknown', reasoning_levels: list[str] = <factory>, headers: dict[str, str] = <factory>, capabilities: dict[str, str] = <factory>, thinking_config: encre.utils.types.AdaptiveThinking | encre.utils.types.EnabledThinking | encre.utils.types.DisabledThinking | None = None, temperature: float | None = None, top_p: float | None = None, top_k: int | None = None, validated_key: str = '') -> None` 鈥?Configuration for a single AI model provider.
- `class ProviderConfig(backend_type: str = '', name: str = '', api_key: str = '', base_url: str = '', headers: dict[str, str] = <factory>, temperature: float | None = None, top_p: float | None = None, top_k: int | None = None, models: list[encre.config.ModelConfig] = <factory>, enabled: bool = True) -> None` 鈥?Configuration for one AI service provider.
- `class SubAgentConfig(name: str = '', description: str = '', system_prompt: str = '', hidden: bool = False, source: str = 'user', tool_policy: str = 'all', permission_mode: str = '', model_index: int | None = None) -> None` 鈥?Configuration for a named sub-agent that can be invoked by the main agent.
- `cfg_get(cfg: Any, *path: str, default: Any = None) -> Any` 鈥?Read a nested configuration value without raising on a missing key.
- `get_data_dir(*parts: 'str', ensure: 'bool' = True) -> 'Path'` 鈥?Return a path inside the Encre data directory (``~/.dunimd/encre``).
- `get_env_value(name: str, default: str | None = None) -> str | None` 鈥?Return *name* from ``os.environ``, loading the env store first.
- `load_env_store() -> None` 鈥?Decrypt-load persisted env values into ``os.environ`` (idempotent).
- `save_env_value(name: str, value: str) -> None` 鈥?Persist *name* = *value* (encrypted) and expose it in ``os.environ``.
