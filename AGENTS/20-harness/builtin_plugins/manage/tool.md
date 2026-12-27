# `harness/encre/builtin_plugins/manage/tool.py`

**Purpose** — Builtin manage tool -- the runtime capability gateway and plugin manager.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.manage` |
| Size | 1354 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/manage/tool.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `revert_manage_op` | function | `def revert_manage_op(op: dict[str, Any]) -> bool` | Invert one recorded manage-tool lifecycle operation (rollback support). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_manage_execute`, `_plugin_registry`, `_resolve_plugin_name`, `_evo_engine`, `_evo_status`, `_evo_reflect`, `_evo_veto`, `_firmiana_speak`, `_firmiana_task`, `_record_manage_op`, `_plugin_list`, `_plugin_install`, `_plugin_uninstall`, `_plugin_enable`, `_plugin_disable`, `_plugin_activate`, `_plugin_reload`, `_plugin_restart`, `_session_id`, `_parameter_summary`, `_compact_description`, `_tool_guide_name`, `_WORD_RE`, `_search_terms`, `_match_skills`, `_discover`, `_permission_gate`, `_install_via_pipeline`, `_install_agent`, `_install_skill`, `_install_mcp`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.builtin_plugins.manage')` |
| `_WORD_RE` | `re.compile('[a-z0-9_]+\|[\\u4e00-\\u9fff]+')` |
| `manage_tool` | `build_tool(name='manage', description='Capability gateway for the runtime. The …` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_manage_execute` | `async def _manage_execute(**kwargs: Any) -> str` |  | INTERNAL |
| `_plugin_registry` | `def _plugin_registry() -> Any` | Return the shared plugin registry (lazy import avoids cycles). | INTERNAL |
| `_resolve_plugin_name` | `def _resolve_plugin_name(registry: Any, name: str) -> str \| None` | Resolve a manage-tool name to a real plugin name. | INTERNAL |
| `_evo_engine` | `def _evo_engine(loop: Any) -> Any` | Resolve the shared self-evolution engine bound to this loop. | INTERNAL |
| `_evo_status` | `def _evo_status(loop: Any, kwargs: dict[str, Any]) -> str` | Report the self-evolution system's liveness and open decisions. | INTERNAL |
| `_evo_reflect` | `def _evo_reflect(loop: Any, kwargs: dict[str, Any]) -> str` | Queue a reflect (dream consolidation) duty for the Firmiana governor. | INTERNAL |
| `_evo_veto` | `def _evo_veto(loop: Any, kwargs: dict[str, Any]) -> str` | Apply the user's veto over one evolution decision (real graph op). | INTERNAL |
| `_firmiana_speak` | `def _firmiana_speak(loop: Any, kwargs: dict[str, Any]) -> str` | Let Firmiana initiate a conversation on the ``firmiana-main`` channel. | INTERNAL |
| `_firmiana_task` | `def _firmiana_task(loop: Any, kwargs: dict[str, Any]) -> str` | Let Firmiana create a real scheduled task on the user's behalf. | INTERNAL |
| `_record_manage_op` | `def _record_manage_op(loop: Any, action: str, **fields: Any) -> None` | Append a lifecycle operation to the session's manage-op journal. | INTERNAL |
| `revert_manage_op` | `def revert_manage_op(op: dict[str, Any]) -> bool` | Invert one recorded manage-tool lifecycle operation (rollback support). | PUBLIC |
| `_plugin_list` | `async def _plugin_list(_loop: Any, _kwargs: dict[str, Any]) -> str` | List every plugin with lifecycle state, failures, and pending items. | INTERNAL |
| `_plugin_install` | `async def _plugin_install(loop: Any, kwargs: dict[str, Any]) -> str` | Confirm and activate a PENDING third-party plugin (executes its code). | INTERNAL |
| `_plugin_uninstall` | `async def _plugin_uninstall(_loop: Any, kwargs: dict[str, Any]) -> str` | Deactivate, unregister, and ledger-remove a plugin. | INTERNAL |
| `_plugin_enable` | `async def _plugin_enable(loop: Any, kwargs: dict[str, Any]) -> str` | Enable an installed plugin and activate it live. | INTERNAL |
| `_plugin_disable` | `async def _plugin_disable(_loop: Any, kwargs: dict[str, Any]) -> str` | Disable an installed plugin and deactivate it immediately. | INTERNAL |
| `_plugin_activate` | `async def _plugin_activate(loop: Any, kwargs: dict[str, Any]) -> str` | Explicitly activate a registered but inactive plugin (e.g. a newly written/installed local plugin); returns `already_active` for active plugins and refuses disabled ones (no-op, never re-activates a healthy plugin). | INTERNAL |
| `_plugin_reload` | `async def _plugin_reload(_loop: Any, kwargs: dict[str, Any]) -> str` | Hot-reload one plugin: deactivate, re-import, re-activate. | INTERNAL |
| `_plugin_restart` | `async def _plugin_restart(_loop: Any, _kwargs: dict[str, Any]) -> str` | Rediscover packages and rebuild the live plugin set: auto-eligible enabled plugins activate during discovery, previously-active manual plugins restore, disabled stay off. | INTERNAL |
| `_session_id` | `def _session_id(loop: Any) -> str` | Return the loop's session id ('' when unavailable). | INTERNAL |
| `_search_terms` | `def _search_terms(text: str) -> set[str]` | Tokenise mixed English/Chinese text for keyword discovery. | INTERNAL |
| `_parameter_summary` | `def _parameter_summary(schema: Any) -> list[str]` | Compact argument outline for a discovery card: one bounded line per property (name, type, required, enum, array item type) instead of the full nested JSON schema. | INTERNAL |
| `_compact_description` | `def _compact_description(text: Any, limit: int = 240) -> str` | Collapse a tool description to one bounded line for discovery output. | INTERNAL |
| `_tool_guide_name` | `def _tool_guide_name(loop: Any, tool_name: str) -> str` | Return the `tool-<tool>` usage guide name when one is registered. | INTERNAL |
| `_match_skills` | `def _match_skills(loop: Any, query: str, top_k: int) -> list[dict[str, Any]]` | Keyword-search the skill registry; returns name/description cards. | INTERNAL |
| `_discover` | `async def _discover(loop: Any, kwargs: dict[str, Any]) -> str` | Read-only search over already-active tools, plugins and skills; every tool card is active with compact `parameters` and an optional `guide` (`skill(name='tool-<tool>')`); nothing is installed or activated. | INTERNAL |
| `_permission_gate` | `async def _permission_gate(loop: Any, action: str, payload: dict[str, Any]) -> str \| None` | Arbitrate an install request through the safety engine. | INTERNAL |
| `_install_via_pipeline` | `async def _install_via_pipeline(loop: Any, action: str, spec: Any, extra: dict[str, Any]) -> str` | Run a converted package through the unified install pipeline. | INTERNAL |
| `_install_agent` | `async def _install_agent(loop: Any, kwargs: dict[str, Any]) -> str` | Convert a sub-agent definition into a plugin package and install it. | INTERNAL |
| `_install_skill` | `async def _install_skill(loop: Any, kwargs: dict[str, Any]) -> str` | Convert a skill into a plugin package and install it. | INTERNAL |
| `_install_mcp` | `async def _install_mcp(loop: Any, kwargs: dict[str, Any]) -> str` | Convert an MCP subtype connector config into a unified connector package via `connector_spec("mcp", ...)` and install it; rejects connectors owned by a standard plugin package (`connector_owner_plugin("mcp", name)`) and internal built-in MCP names (`exa`). | INTERNAL |
