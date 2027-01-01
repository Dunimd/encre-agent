# `harness/encre/pluginapi/runtime.py`

**Purpose** — Event-loop and workspace context SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 149 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 43 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [runtime.py](../../../harness/encre/pluginapi/runtime.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to a harness module `encre.*`, a facade-local helper, or the `@registered`
`runtime` source group. The product layer registers its runtime bridge modules
through the base contract with `register_host_sources("runtime", (...))`; no product module
path lives in this facade and the product never imports the SDK.

## Exports

| Name | Defined in |
|---|---|
| `BROWSER_DEFAULT_KEY` | `encre.tools.runtime` |
| `MAX_SUB_AGENT_DEPTH` | `encre.tools.runtime` |
| `browser_cdp_ws_urls` | `encre.tools.runtime` |
| `browser_search_engine_url` | `encre.tools.runtime` |
| `browser_session_id` | `encre.tools.runtime` |
| `browser_sessions` | `encre.tools.runtime` |
| `clear_bash_abort_event` | `encre.tools.runtime` |
| `clear_cdp_url` | `encre.tools.runtime` |
| `current_workspace` | `encre.pluginapi.runtime (defined here)` |
| `configure_browser_engine_requester` | `encre.tools.runtime` |
| `get_bash_abort_event` | `encre.tools.runtime` |
| `get_browser_search_engine_url` | `encre.tools.runtime` |
| `get_browser_session` | `encre.tools.runtime` |
| `get_browser_session_id` | `encre.tools.runtime` |
| `get_cdp_url` | `encre.tools.runtime` |
| `get_current_tool_call_id` | `encre.tools.runtime` |
| `get_engine_requester` | `encre.tools.runtime` |
| `get_loop_cancel_event` | `encre.tools.runtime` |
| `get_lsp_manager` | `encre.tools.runtime` |
| `get_progress_emitter` | `encre.tools.base` |
| `get_scheduler` | `encre.tools.runtime` |
| `get_search_manager` | `encre.tools.runtime` |
| `get_session_id` | `encre.tools.runtime` |
| `get_workspace` | `encre.tools.runtime` |
| `pop_pending_tool_images` | `encre.tools.runtime` |
| `reset_current_tool_call_id` | `encre.tools.runtime` |
| `reset_progress_emitter` | `encre.tools.runtime` |
| `resolve_loop` | `encre.tools.runtime` |
| `set_bash_abort_event` | `encre.tools.runtime` |
| `set_browser_session_id` | `encre.tools.runtime` |
| `set_cdp_url` | `encre.tools.runtime` |
| `set_current_tool_call_id` | `encre.tools.runtime` |
| `set_engine_requester` | `encre.tools.runtime` |
| `set_lsp_manager` | `encre.tools.runtime` |
| `set_pending_tool_images` | `encre.tools.runtime` |
| `set_progress_emitter` | `encre.tools.runtime` |
| `set_scheduler` | `encre.tools.runtime` |
| `set_search_engine_url` | `encre.tools.runtime` |
| `set_search_manager` | `encre.tools.runtime` |
| `ensure` | `@registered` group `runtime` |
| `ensure_and_bind` | `@registered` group `runtime` |
| `feature_missing` | `@registered` group `runtime` |
| `register_env_passthrough` | `@registered` group `runtime` |

## Notes

Also re-exports `_current_workspace`, `_get_progress_emitter` and
`_resolve_loop` so the built-in terminal/memory/manage
tools no longer import `encre.tools.runtime` directly. `get_workspace` is the
canonical public reader in `encre.tools.runtime`; `current_workspace` is the
facade-local read-only alias.
