# `ea-tool-ssh`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_ssh.plugin:create_plugin` |
| Module dir | `ea_tool_ssh` |
| Source | [ea-tool-ssh/](../../../core/ea_tools/ea-tool-ssh) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SshPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: -
- PUBLIC functions: -
- INTERNAL symbols: `_connection_kwargs`, `_dump`, `_ssh_execute`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
- Tool `ssh` actions: `exec`, `script`, `ping`, `upload`, `download`, `ls`, `stat`, `mkdir`, `remove`, `rename`, `scan`, `hosts`.
