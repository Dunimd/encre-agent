# `harness/encre/builtin_plugins/manage/tool.py`

**Purpose** — Builtin manage tool -- the runtime capability gateway and plugin manager.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.manage` |
| Size | 1516 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/manage/tool.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `revert_manage_op` | function | `def revert_manage_op(op: dict[str, Any]) -> bool` | Invert one recorded manage-tool lifecycle operation (rollback support). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_manage_execute`, `_plugin_registry`, `_resolve_plugin_name`, `_resolve_local_plugin_path`, `_evo_engine`, `_evo_status`, `_evo_reflect`, `_evo_veto`, `_host_manage_actions`, `_manage_action_names`, `_host_manage_doc`, `_host_manage_params`, `_record_manage_op`, `_plugin_list`, `_plugin_install`, `_plugin_uninstall`, `_plugin_enable`, `_plugin_disable`, `_plugin_activate`, `_plugin_reload`, `_plugin_restart`, `_session_id`, `_parameter_summary`, `_compact_description`, `_tool_guide_name`, `_WORD_RE`, `_SENTENCE_SPLIT_RE`, `_NEGATIVE_CLAUSE_RE`, `_SKILL_INDEX_CACHE`, `_positive_skill_text`, `_skill_search_index`, `_search_terms`, `_match_skills`, `_discover`, `_permission_gate`, `_install_via_pipeline`, `_install_agent`, `_install_skill`, `_install_mcp`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.builtin_plugins.manage')` |
| `_WORD_RE` | `re.compile('[a-z0-9_]+\|[\\u4e00-\\u9fff]+')` |
| `_SENTENCE_SPLIT_RE` | `re.compile('(?<=[.!?;])\\s+\|\\n+')` |
| `_NEGATIVE_CLAUSE_RE` | `re.compile('\\b(?:do\\s+not\\s+use\|don\\'t\\s+use\|never\\s+use\|not\\s+(?:intended\\s+)?for\|avoid\\s+(?:using\\s+)?(?:it\\s+\|this\\s+)?for)\\b', re.IGNORECASE)` |
| `_SKILL_INDEX_CACHE` | `weakref.WeakKeyDictionary()` |
| `manage_tool` | `build_tool(name='manage', description='Capability gateway for the runtime. The …` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_manage_execute` | `async def _manage_execute(**kwargs: Any) -> str` |  | INTERNAL |
| `_dispatch_manage_action` | `async def _dispatch_manage_action(loop: Any, action: str, kwargs: dict[str, Any]) -> str` | Dispatch a manage action to its handler; timeout errors are caught once in `_manage_execute`. | INTERNAL |
| `_host_manage_call` | `def _host_manage_call(fn: Any, *args: Any, **kwargs: Any) -> Any` | Run a host-owned plugin-management mutation through the SDK `host_scoped_call` seam outside the agent guard. | INTERNAL |
| `_plugin_registry` | `def _plugin_registry() -> Any` | Return the shared plugin registry (lazy import avoids cycles). | INTERNAL |
| `_resolve_plugin_name` | `def _resolve_plugin_name(registry: Any, name: str) -> str \| None` | Resolve a manage-tool name to a real plugin name by scanning `registry.list_plugin_summaries()` (accepts canonical name, manifest display name, or stripped prefix match). | INTERNAL |
| `_evo_engine` | `def _evo_engine(loop: Any) -> Any` | Resolve the shared self-evolution engine bound to this loop. | INTERNAL |
| `_evo_status` | `def _evo_status(loop: Any, kwargs: dict[str, Any]) -> str` | Report the self-evolution system's liveness and open decisions. | INTERNAL |
| `_evo_reflect` | `def _evo_reflect(loop: Any, kwargs: dict[str, Any]) -> str` | Queue a reflect (consolidation consolidation) duty for the background driver. | INTERNAL |
| `_evo_veto` | `def _evo_veto(loop: Any, kwargs: dict[str, Any]) -> str` | Apply the user's veto over one evolution decision (real graph op). | INTERNAL |
| `_host_manage_actions` | `def _host_manage_actions() -> dict[str, Any]` | Host-registered extra manage actions via the generic `manage.host_actions` host hook (merged into the action enum, description, params and dispatch). | INTERNAL |
| `_manage_action_names` | `def _manage_action_names() -> list[str]` | Base action names plus sorted host actions. | INTERNAL |
| `_host_manage_doc` | `def _host_manage_doc() -> str` | Host action summary lines appended to the tool description. | INTERNAL |
| `_host_manage_params` | `def _host_manage_params() -> dict[str, Any]` | Host action parameter schema merged into the tool input schema. | INTERNAL |
| `_record_manage_op` | `def _record_manage_op(loop: Any, action: str, **fields: Any) -> None` | Append a lifecycle operation to the session's manage-op journal. | INTERNAL |
| `revert_manage_op` | `def revert_manage_op(op: dict[str, Any]) -> bool` | Invert one recorded manage-tool lifecycle operation (rollback support). | PUBLIC |
| `_plugin_list` | `async def _plugin_list(_loop: Any, _kwargs: dict[str, Any]) -> str` | List plugins from the lightweight `registry.list_plugin_summaries()` view (no external bin/auth probes), filtering hidden/mandatory rows. | INTERNAL |
| `_plugin_install` | `async def _plugin_install(loop: Any, kwargs: dict[str, Any]) -> str` | Install a local package you wrote from `path` (copies into the plugin root, discovers and activates in one call) or confirm and activate a PENDING third-party plugin by `name`. | INTERNAL |
| `_resolve_local_plugin_path` | `def _resolve_local_plugin_path(loop: Any, raw: str) -> str` | Resolve a workspace/session-relative local package path for installation. | INTERNAL |
| `_plugin_uninstall` | `async def _plugin_uninstall(_loop: Any, kwargs: dict[str, Any]) -> str` | Deactivate, unregister, drop the ledger entry and delete the package directory through the canonical `uninstall_package` path. | INTERNAL |
| `_plugin_enable` | `async def _plugin_enable(loop: Any, kwargs: dict[str, Any]) -> str` | Enable an installed plugin and activate it live. | INTERNAL |
| `_plugin_disable` | `async def _plugin_disable(_loop: Any, kwargs: dict[str, Any]) -> str` | Disable an installed plugin and deactivate it immediately. | INTERNAL |
| `_plugin_activate` | `async def _plugin_activate(loop: Any, kwargs: dict[str, Any]) -> str` | Explicitly activate a registered but inactive plugin (e.g. a newly written/installed local plugin); returns `already_active` for active plugins and refuses disabled ones (no-op, never re-activates a healthy plugin). | INTERNAL |
| `_plugin_reload` | `async def _plugin_reload(_loop: Any, kwargs: dict[str, Any]) -> str` | Hot-reload one plugin: deactivate, re-import, re-activate. | INTERNAL |
| `_plugin_restart` | `async def _plugin_restart(_loop: Any, _kwargs: dict[str, Any]) -> str` | Delegate to `registry.restart_plugins` through the shared bounded `run_plugin_operation` runner for one batched deactivate→forget→discover/auto-activate→restore-manual rebuild. | INTERNAL |
| `_session_id` | `def _session_id(loop: Any) -> str` | Return the loop's session id ('' when unavailable). | INTERNAL |
| `_search_terms` | `def _search_terms(text: str) -> set[str]` | Tokenise mixed English/Chinese text for keyword discovery with plural folding and CJK bigrams. | INTERNAL |
| `_parameter_summary` | `def _parameter_summary(schema: Any) -> list[str]` | Compact argument outline for a discovery card: one bounded line per property (name, type, required, enum, array item type) instead of the full nested JSON schema. | INTERNAL |
| `_compact_description` | `def _compact_description(text: Any, limit: int = 240) -> str` | Collapse a tool description to one bounded line for discovery output. | INTERNAL |
| `_tool_guide_name` | `def _tool_guide_name(loop: Any, tool_name: str) -> str` | Return the `tool-<tool>` usage guide name when one is registered. | INTERNAL |
| `_match_skills` | `def _match_skills(loop: Any, query: str, top_k: int) -> list[dict[str, Any]]` | Search visible (non-hidden) skills from a cached index, ignoring negated prose and prioritizing exact name/alias hits. | INTERNAL |
| `_discover` | `async def _discover(loop: Any, kwargs: dict[str, Any]) -> str` | Read-only exploration over installed tools, plugins and skills; cards carry compact `parameters`, non-builtin cards also the full `schema`, and an optional `guide`; matched tools and the `skill` helper are exposed via `discovery.expose_tool` for the next request; nothing is installed or activated. | INTERNAL |
| `_permission_gate` | `async def _permission_gate(loop: Any, action: str, payload: dict[str, Any]) -> str \| None` | Arbitrate an install request through the safety engine. | INTERNAL |
| `_install_via_pipeline` | `async def _install_via_pipeline(loop: Any, action: str, spec: Any, extra: dict[str, Any]) -> str` | Run a converted package through the canonical `install_package` pipeline via the shared bounded `run_plugin_operation` runner. | INTERNAL |
| `_install_agent` | `async def _install_agent(loop: Any, kwargs: dict[str, Any]) -> str` | Convert a sub-agent definition into a plugin package and install it. | INTERNAL |
| `_install_skill` | `async def _install_skill(loop: Any, kwargs: dict[str, Any]) -> str` | Convert a skill into a plugin package and install it. | INTERNAL |
| `_install_mcp` | `async def _install_mcp(loop: Any, kwargs: dict[str, Any]) -> str` | Convert an MCP subtype connector config into a unified connector package via `connector_spec("mcp", ...)` and install it; rejects connectors owned by a standard plugin package (`connector_owner_plugin("mcp", name)`) and internal built-in MCP names (`exa`). | INTERNAL |

## Performance notes (2026-12-31)

- All package install paths (`_plugin_install` local path, `_install_via_pipeline`) run `install_package` / `install_local_package` off-loop; `_plugin_restart` delegates to `registry.restart_plugins` instead of rebuilding inside the tool.
- Discover search reuses `ToolDiscovery`'s revision-checked index/result cache, caches installed-plugin corpora, and builds the per-skill token index once per registry state (hidden tool-guide skills and negated clauses excluded).

## Bounded host operations (2026-12-31)

Every host-managed plugin lifecycle call (install, uninstall, enable/disable, activate, reload, restart, pipeline install, pending confirm) uses the single canonical `encre.pluginapi.plugin_manage.run_plugin_operation(label, _host_manage_call, fn, ...)` runner (re-exported from `encre.plugins.guard`); `_manage_execute` catches `TimeoutError` once and returns `{"status": "failed", "reason": "..."}`. The shared 180s deadline is configurable with `ENCRE_PLUGIN_OP_TIMEOUT` and is also used by the base activation wave and product-layer handlers; there is no manage-local timeout wrapper.
- Non-pending plugin status lookups and `plugin_list` use `list_plugin_summaries()`; only the UI frame path calls the heavier `snapshot_states()`.
- `_host_manage_call(fn, *args, **kwargs)` delegates to the private SDK host bridge (`encre.pluginapi._host_bridge.host_scoped_call`), which suspends the active guard via `encre.kernel.services.host_scoped_call` / `host_scope()` for trusted host-owned plugin lifecycle mutations (local/spec install, pending confirm, uninstall, enable/disable, restart, revert): the agent's tool guard protects the plugin root from agent writes, so the installer must run at the host boundary; plugin SDK callers remain guarded and fail fast via the filesystem precheck.
- `revert_manage_op` distinguishes a local `plugin_install` (`path` recorded) and uninstalls the copied package through `uninstall_package`; a pending-plugin confirmation without `path` deactivates only.
