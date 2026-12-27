# `ea-tool-deploy`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_deploy.plugin:create_plugin` |
| Module dir | `ea_tool_deploy` |
| Source | [ea-tool-deploy/](../../../core/ea_tools/ea-tool-deploy) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_DeployPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_build_command`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Tools

- `deploy` — parameters `target` (`docker`, `kubernetes`, `cloud_run`, `vercel`, `netlify`), `action` (`build`, `deploy`, `rollback`, `status`), `config_file`, `project_name`. `_build_command` maps each supported pair to a fixed CLI invocation; unsupported pairs return an `echo "Unknown target/action: ..."` command.
- `resources.process_spawn` allows `docker`, `kubectl`, `gcloud`, `vercel`, `netlify`, `echo`.

## Skills

- `tool-deploy` -> `skills/tool-deploy.md`

## Requirements

- No `requires_bins` / `bootstrap`: the target platform CLIs (`docker`, `kubectl`, `gcloud`, `vercel`, `netlify`) must already be installed and authenticated; a missing binary surfaces as "Required CLI tool not found in PATH".
- Each invocation runs with a 600-second timeout.
