# `ea-tool-cron`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_cron.plugin:create_plugin` |
| Module dir | `ea_tool_cron` |
| Source | [ea-tool-cron/](../../../core/ea_tools/ea-tool-cron) |
| Tools | `cron` (actions: `create`, `list`, `delete`) |
| Skills | `tool-cron` -> `skills/tool-cron.md` (flat tool guide) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_CronPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- PUBLIC constants: `cron_tool` (tool object `cron`; actions `create`, `list`, `delete`)
- INTERNAL symbols: `_ensure_scheduler`, `_cron_create`, `_cron_list`, `_cron_delete`, `_cron_execute`
- Visibility: `create_plugin` and `cron_tool` are **EXPOSED**; everything else is **INTERNAL** outside this package.

## Notes

- `list` timestamps (`next_fire`, `fire_at`, `last_fired`) are rendered with
  `encre.time_format.format_datetime` through the plugin system facade, so they
  follow the user's timezone, date format and 12/24-hour preference. Cron
  schedules themselves also fire in the configured timezone.
