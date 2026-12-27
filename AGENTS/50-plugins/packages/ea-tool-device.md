# `ea-tool-device`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_device.plugin:create_plugin` |
| Module dir | `ea_tool_device` |
| Source | [ea-tool-device/](../../../core/ea_tools/ea-tool-device) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_DevicePlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_device_info`, `_device_battery`, `_device_location`, `_device_network`, `_device_sensor`, `_device_execute`
- Tool: `device` (registered through `build_tool`; `action` selects `info`, `battery`, `location`, `network`, `sensor`; `detail` expands the `info` report).
- Visibility: internal to the package; the `device` tool is exposed through the plugin manifest.

## Notes

The unified `device` tool checks the app-wide device permissions before each
action: `info` needs at least one of `system` / `hardware` / `gpu` (allowed
providers are collected, denied ones omitted), while `battery`, `location`,
`network` and `sensor` map to their matching category. Provider collection is
also guarded in the harness, so a denied category never returns data even when
a provider is instantiated directly.

## Requirements

- No skills directory and no external CLI binary; `requires_bins` / `bootstrap` are empty.
- Reads local system state only (no network); denied categories return a "Permission denied" message pointing at Settings > Device Permissions.
