# `ea-tool-browser`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_browser.plugin:create_plugin` |
| Module dir | `ea_tool_browser` |
| Source | [ea-tool-browser/](../../../core/ea_tools/ea-tool-browser) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_BrowserPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: `set_session_id`, `set_engine_requester`, `set_cdp_url`, `clear_cdp_url`, `set_search_engine_url`
- INTERNAL symbols: `_ensure_connected`, `_browser_execute`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `tool-browser` -> `skills/tool-browser.md` (inline guide for the `browser` tool: prerequisites, `action`-field reference covering navigation, DOM interaction, extraction, tabs, keyboard, dialogs, accessibility, raw CDP, control handoff, plus when-to-use / when-not-to-use and anti-patterns)
