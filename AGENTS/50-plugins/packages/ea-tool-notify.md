# `ea-tool-notify`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_notify.plugin:create_plugin` |
| Module dir | `ea_tool_notify` |
| Source | [ea-tool-notify/](../../../core/ea_tools/ea-tool-notify) |

## Responsibility

Delivery tool for out-of-band notifications. One `notify` tool exposes three
backends through the `action` field: `connector`, `webhook`, and `desktop`.

- `connector` uses the unified SDK gateway facade (`deliver_to_connectors` /
  `list_connectors`) so every connected connector — QQ (`qqbot`), Telegram,
  WeChat, Slack, Discord, etc. — shares one push path. Omitting `targets`
  notifies all connected connectors; a bare connector name uses its home
  channel or most recent inbound chat; `name:<chat_id>` is explicit.
- `webhook` uses the SDK network facade (`request_sync`).
- `desktop` runs platform helpers exclusively through the SDK process facade
  (`create_subprocess_run`): `notify-send`, `osascript`, and `powershell`.
- Manifest declarations: `permissions` = `tools:register`, `skills:register`;
  `resources` = `network: ["*"]` (both connector delivery and arbitrary
  webhook hosts are checked against the active egress policy) and
  `process_spawn: ["notify-send", "osascript", "powershell"]`. No third-party
  notification package is imported.

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_NotifyPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC symbols: `notify_tool`
- Visibility: `notify_tool` is **INTERNAL**; exposed to the host only through `get_tools()`.
- Contract only: tool name, description, input schema, and `build_tool` registration.

### `handlers.py`

- PUBLIC functions: `execute_notify`
- INTERNAL symbols: `_SYNC_BACKENDS`
- Dispatches `connector` directly (async SDK call) and runs `webhook` / `desktop` through `asyncio.to_thread`.

### `constants.py`

- INTERNAL constants: `SUPPORTED_ACTIONS`, `DEFAULT_TITLE`, timeout and truncation limits.

### `backends/`

- `connector.py`: `send_connector` plus private target normalization/result formatting helpers
- `webhook.py`: `send_webhook`
- `desktop.py`: `send_desktop` plus private platform helpers
- `common.py`: `status_suffix`, `decode_body`