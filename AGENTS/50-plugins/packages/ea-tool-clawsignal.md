# `ea-tool-clawsignal`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_clawsignal.plugin:create_plugin` |
| Module dir | `ea_tool_clawsignal` |
| Source | [ea-tool-clawsignal/](../../../core/ea_tools/ea-tool-clawsignal) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `clawsignal` -> `skills/clawsignal/SKILL.md` (guidance only; calls the ClawSignal HTTP/WebSocket API with `curl` or `rest_client`)

## Requirements

- No bundled script or CLI binary; the plugin declares no `requires_bins`/`bootstrap`.
- `CLAWSIGNAL_API_KEY` (`clawsig_xxx`) from the user's ClawSignal account; `curl` on PATH or the `rest_client` tool.
